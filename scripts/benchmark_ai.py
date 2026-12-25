"""Run against installed local models. Cloud speech requires --groq."""
import argparse
import json
import sys
import threading
import time
import wave
from pathlib import Path

import psutil

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from chirp import ai, local_llm, local_transcribe
from chirp.refine import generate_text
from chirp.transcribe import transcribe_audio

SAMPLE = ("um we agreed to move the demo to Friday because two tests failed "
          "Priya will rerun both tests on Thursday the budget is still 500 dollars "
          "we did not approve a launch date")


def measure(op,name,audio=None,cloud=False):
    settings = ai.Settings()
    choice = getattr(settings,op)
    choice.allow_local_fallback = False
    if not cloud:
        choice.provider = "local" if audio else "ollama"
        choice.local_model = name
    job = ai.Job(settings)
    token = ai.current.set(job)
    peak = [0,0]
    stop = threading.Event()
    def sample():
        proc = psutil.Process()
        runners = {}
        while not stop.is_set():
            rss = proc.memory_info().rss
            cpu = proc.cpu_percent()
            if not audio:
                for p in psutil.process_iter(["name"]):
                    if (p.info["name"] or "").lower().startswith(("ollama","llama-server")):
                        try:
                            r = runners.setdefault(p.pid,p)
                            rss += r.memory_info().rss
                            cpu += r.cpu_percent()
                        except psutil.Error:
                            pass
            peak[0] = max(peak[0],rss)
            peak[1] = max(peak[1],cpu)
            stop.wait(.25)
    worker = threading.Thread(target=sample)
    worker.start()
    t = time.monotonic()
    try:
        result = transcribe_audio(audio) if audio else generate_text(SAMPLE,"magic" if op=="magify" else "refined")
        total = time.monotonic()-t
        first = job.first.get("speech" if audio else "text",t+total)-t
        row = dict(operation=op,model=name,seconds=round(total,3),load=round(job.load,3),
                   first=round(first,3),peak_MiB=round(peak[0]/2**20),peak_cpu=peak[1])
        if audio:
            from jiwer import wer
            with wave.open(str(audio)) as f:
                row["rtf"] = round(total*f.getframerate()/f.getnframes(),3)
            ref = audio.with_suffix(".txt")
            reference = ref.read_text(encoding="utf8").strip() if ref.exists() else None
            manifest = audio.parent/"trans.txt"
            if not reference and manifest.exists():
                reference = dict(line.split(maxsplit=1) for line in manifest.read_text().splitlines() if line.strip()).get(audio.name)
            import re
            normalize = lambda t: re.sub(r"[^\w\s]","",t.lower()).strip()
            row["wer"] = wer(normalize(reference),normalize(result)) if reference else None
            row["bytes"] = None if cloud else sum(p.stat().st_size for p in local_transcribe.path(name).glob("*") if p.is_file())
        else:
            row["tokens_s"] = round(job.tokens/max(.001,total-first),2)
            row["output"] = result
        print(json.dumps(row),flush=True)
    except Exception as exc:
        print(json.dumps(dict(operation=op,model=name,error=type(exc).__name__)),flush=True)
    finally:
        stop.set()
        worker.join()
        ai.current.reset(token)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--audio",nargs="+",type=Path)
    parser.add_argument("--groq",action="store_true")
    parser.add_argument("--model",action="append")
    args=parser.parse_args()
    if args.audio:
        for audio in args.audio:
            for model in ai.WHISPER:
                if local_transcribe.installed(model):
                    local_transcribe.release()
                    for _ in range(2):
                        measure("transcription",model,audio)
            if args.groq:
                from chirp.config import load_config
                load_config()
                measure("transcription",ai.VOICE[0],audio,True)
    else:
        for model in local_llm.models():
            if args.model and model not in args.model:
                continue
            for operation in ("refinement","magify"):
                measure(operation,model)
