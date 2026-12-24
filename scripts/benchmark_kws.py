"""Replay a labeled WAV manifest at real-time speed in isolated engine processes."""
import argparse
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
from threading import Event
import time
import wave

import numpy as np
import psutil

from chirp.keyword import Config, KeywordListener


def load(path):
    with wave.open(str(path), "rb") as f:
        if (f.getframerate(), f.getnchannels(), f.getsampwidth()) != (16000, 1, 2):
            raise ValueError(f"{path}: expected 16 kHz mono signed PCM16")
        return np.frombuffer(f.readframes(f.getnframes()), "<i2").astype(np.float32) / 32768


def fixtures(folder):
    """Create the WAVs once, before either backend is timed."""
    folder.mkdir(parents=True, exist_ok=True)
    cases = []
    examples = [
        ("banana", "banana", True),
        ("stop recording", "stop recording", True),
        ("purple elephant", "purple elephant", True),
        ("finish now", "finish now", True),
        ("banana", "bandana", False),
        ("stop recording", "start recording", False),
        ("purple elephant", "the weather is nice today", False),
        ("finish now", "we have finished our work", False),
    ]
    for i, (phrase, speech, positive) in enumerate(examples):
        path = folder / f"voice-{i}.wav"
        subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", r"""
            $ErrorActionPreference = 'Stop'
            Add-Type -AssemblyName System.Speech
            $s = New-Object System.Speech.Synthesis.SpeechSynthesizer
            $fmt = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(
                16000, [System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen,
                [System.Speech.AudioFormat.AudioChannel]::Mono)
            $s.SetOutputToWaveFile($env:CHIRP_WAV, $fmt)
            $s.Speak($env:CHIRP_TEXT)
            $s.Dispose()
        """], check=True, env={**os.environ, "CHIRP_WAV": str(path), "CHIRP_TEXT": speech})
        samples = load(path)
        last = int(np.flatnonzero(abs(samples) > 0.003)[-1]) + 1
        cases.append(dict(wav=path.name, keyword=phrase, positive=positive,
                          end_s=last / 16000 if positive else None))
    for i, phrase in enumerate(("light up", "lovely child")):
        path = Config.environment().directory / "test_wavs" / f"{i}.wav"
        for keyword in (phrase, "banana"):
            cases.append(dict(wav=str(path.resolve()), keyword=keyword, positive=keyword == phrase))
    manifest = folder / "cases.json"
    manifest.write_text(json.dumps(cases, indent=2), encoding="utf8")
    return manifest


def trial(engine, case, folder):
    audio = load(folder / case["wav"])
    done = Event()
    result = {}

    def finished(listener, match):
        result.update(hit=match, elapsed=time.perf_counter() - start)
        done.set()

    start = time.perf_counter()
    listener = KeywordListener(case["keyword"], finished, engine=engine)
    try:
        # Pad with silence to allow endpointing. Feed 20 ms blocks at capture time.
        for i in range(0, len(audio) + 48000, 320):
            if done.wait(max(0, start + (i + 320) / 16000 - time.perf_counter())):
                break
            listener.feed(audio[i:i + 320] if i < len(audio) else np.zeros(320, np.float32))
        done.wait(0.15)
    finally:
        listener.close()
        listener.worker.join(5)
    if listener.worker.is_alive() or result.get("hit") is False:
        raise RuntimeError(f"{engine} failed on {case['wav']}")
    hit = result.get("hit", False)
    when = result.get("elapsed")
    onset = case.get("start_s", 0)
    false = hit and (not case["positive"] or when < onset)
    latency = (when - case["end_s"]) * 1000 if hit and not false and case.get("end_s") is not None else None
    return {**case, "detected_s": when, "latency_ms": latency,
            "miss": case["positive"] and (not hit or false), "false_activation": false}


def measure(engine, manifest):
    # Do not let an unread stdout pipe stall long manifests.
    with tempfile.TemporaryFile(mode="w+", encoding="utf8") as output:
        return _measure(engine, manifest, output)


def _measure(engine, manifest, output):
    cmd = [sys.executable, __file__, "--worker", engine, "--manifest", str(manifest)]
    child = subprocess.Popen(cmd, stdout=output)
    root = psutil.Process(child.pid)
    cpu = {}
    peak = 0
    start = time.perf_counter()
    while child.poll() is None:
        rss = 0
        try:
            for p in [root, *root.children(recursive=True)]:
                try:
                    t = p.cpu_times()
                    cpu[p.pid] = t.user + t.system
                    rss += p.memory_info().rss
                except psutil.NoSuchProcess:
                    continue
        except psutil.NoSuchProcess:
            pass
        peak = max(peak, rss)
        time.sleep(0.05)
    wall = time.perf_counter() - start
    if child.returncode:
        raise RuntimeError(f"{engine} benchmark failed")
    output.seek(0)
    rows = [json.loads(line) for line in output]
    times = [r["latency_ms"] for r in rows if r["latency_ms"] is not None]
    summary = dict(engine=engine, clips=len(rows), positives=sum(r["positive"] for r in rows),
                   misses=sum(r["miss"] for r in rows), false_activations=sum(r["false_activation"] for r in rows),
                   timed_hits=len(times), median_ms=round(statistics.median(times)) if times else None,
                   cpu_percent=round(100 * sum(cpu.values()) / wall, 2),
                   peak_rss_mib=round(peak / 2**20, 1), wall_s=round(wall, 2))
    print(json.dumps(summary), flush=True)
    return dict(summary=summary, trials=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--output", type=Path, default=Path.home() / "chirp-kws-benchmark")
    parser.add_argument("--worker", choices=["sherpa", "windows"], help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.worker:
        for item in json.loads(args.manifest.read_text(encoding="utf8")):
            print(json.dumps(trial(args.worker, item, args.manifest.parent)), flush=True)
    else:
        args.output.mkdir(parents=True, exist_ok=True)
        manifest = args.manifest or fixtures(args.output)
        for name in ("sherpa", "windows"):
            report = measure(name, manifest)
            (args.output / (name + ".json")).write_text(json.dumps(report, indent=2), encoding="utf8")
