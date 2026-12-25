"""One multilingual CTranslate2 CPU model at a time."""
import threading
import time
from .ai import HEAVY, ROOT, WHISPER, Problem

HOME = ROOT / "models" / "whisper"
_cached = _key = _timer = None


def path(name):
    if name not in WHISPER:
        raise Problem("Unknown Whisper model")
    folder = HOME / name
    if folder.resolve().parent != HOME.resolve():
        raise Problem("Invalid Whisper directory")
    return folder


def installed(name):
    folder = path(name)
    return all((folder/f).is_file() and (folder/f).stat().st_size
               for f in ("config.json","model.bin","tokenizer.json"))


def release():
    global _cached, _key, _timer
    if _timer:
        _timer.cancel()
    _timer = _cached = _key = None


def _expire():
    with HEAVY:
        if _timer is threading.current_thread():
            release()


def load(job, name):
    global _cached, _key, _timer
    if not installed(name):
        raise Problem(f"Download Whisper {name} in Manage Local Models.")
    key = (name,job.settings.threads)
    if _key != key:
        release()
        job.stage = "Loading local Whisper " + name
        started = time.monotonic()
        try:
            from faster_whisper import WhisperModel
            _cached = WhisperModel(str(path(name)), device="cpu", compute_type="int8",
                                   cpu_threads=job.settings.threads,local_files_only=True)
            _key = key
        except MemoryError:
            raise
        except Exception:
            raise Problem("Cannot load Whisper. Check installation, memory or redownload the model.") from None
        job.load += time.monotonic()-started
    if _timer:
        _timer.cancel()
    _timer = threading.Timer(180,_expire)
    _timer.daemon = True
    _timer.start()
    return _cached


def decode(job, name, audio, words=False):
    model = load(job,name)
    job.check()
    job.stage = "Transcribing locally · Whisper " + name
    # Chirp writes PCM WAV. Decode directly to avoid FFmpeg version differences.
    from scipy.io.wavfile import read
    from scipy.signal import resample_poly
    import numpy as np
    from math import gcd
    rate, pcm = read(audio)
    samples = pcm.astype("float32")
    if pcm.dtype.kind == "i":
        samples /= float(-np.iinfo(pcm.dtype).min)
    elif pcm.dtype.kind == "u":
        samples = (samples-128)/128
    if samples.ndim>1:
        samples = samples.mean(axis=1)
    if rate!=16000:
        divisor = gcd(rate,16000)
        samples = resample_poly(samples,16000//divisor,rate//divisor)
    segments, info = model.transcribe(samples, language=job.settings.language or None,
                                      beam_size=job.settings.beam, vad_filter=True,
                                      word_timestamps=words, without_timestamps=False)
    first = len(job.segments)
    for segment in segments:
        job.check()
        job.segment(segment.start,segment.end,segment.text)
        if words and segment.words and segment.text.strip():
            job.segments[-1]["words"] = [dict(start=w.start+job.offset,end=w.end+job.offset,
                                              word=w.word) for w in segment.words]
    items = job.segments[first:]
    return dict(text=" ".join(s["text"] for s in items),segments=items,language=info.language)
