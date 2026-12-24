"""Offline English KWS on the existing 16 kHz mono microphone callback."""
import logging
import math
import os
import re
import tempfile
import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from queue import Empty, Full, Queue
from threading import Event, Lock, Thread
from typing import Protocol

import numpy as np

MODEL_NAME = "sherpa-onnx-kws-zipformer-gigaspeech-3.3M-2024-01-01"
_LOG = logging.getLogger(__name__)
_LOAD_LOCK = Lock()


class Detector(Protocol):
    def accept(self, chunk: np.ndarray) -> bool: ...
    def check(self) -> bool: ...
    def close(self) -> None: ...


@dataclass(frozen=True)
class Config:
    directory: Path
    threshold: float = 0.25
    score: float = 1.0
    blanks: int = 1
    confidence: float = 0.52

    @classmethod
    def environment(cls):
        base = Path(os.getenv("LOCALAPPDATA", Path.home() / ".cache"))
        return cls(
            Path(os.getenv("CHIRP_KWS_MODEL", base / "Chirp" / "models" / MODEL_NAME)),
            float(os.getenv("CHIRP_KWS_THRESHOLD", "0.25")),
            float(os.getenv("CHIRP_KWS_SCORE", "1.0")),
            int(os.getenv("CHIRP_KWS_BLANKS", "1")),
            float(os.getenv("CHIRP_SPEECH_CONFIDENCE", "0.52")),
        )

    def __post_init__(self):
        if not (0 <= self.threshold <= 1 and 0 <= self.confidence <= 1
                and math.isfinite(self.score) and self.score > 0 and self.blanks >= 0):
            raise ValueError("Invalid keyword detector settings")


def encode_phrase(phrase, tokenizer, vocabulary):
    text = unicodedata.normalize("NFKC", phrase).upper().replace("’", "'")
    text = " ".join(re.sub("[^A-Z' ]", " ", text).split())
    if not re.search("[A-Z]", text) or any(c.isdigit() for c in phrase):
        raise ValueError("Spell out numbers and use English words")
    pieces = tokenizer.encode(text, out_type=str)
    if not pieces or any(p not in vocabulary or p.startswith("<") for p in pieces):
        raise ValueError("Unsupported keyword tokens")
    return " ".join(pieces)


@lru_cache(maxsize=1)
def _model(config):
    root = config.directory
    if not (root / "bpe.model").is_file():
        raise FileNotFoundError(f"Missing KWS model in {root}")
    import sentencepiece
    import sherpa_onnx

    tokenizer = sentencepiece.SentencePieceProcessor(model_file=str(root / "bpe.model"))
    tokens = root / "tokens.txt"
    vocabulary = {line.split()[0] for line in tokens.read_text(encoding="utf8").splitlines() if line}
    for suffix in (".int8", ""):
        paths = {part: str(root / f"{part}-epoch-12-avg-2-chunk-16-left-64{suffix}.onnx")
                 for part in ("encoder", "decoder", "joiner")}
        if not all(Path(path).is_file() for path in paths.values()):
            continue
        try:
            # A stream adds its own keyword to the global set. Keep that set
            # empty so a previous session can never trigger a later session.
            with tempfile.TemporaryDirectory() as tmp:
                empty = Path(tmp) / "empty.txt"
                empty.touch()
                spotter = sherpa_onnx.KeywordSpotter(
                    **paths, tokens=str(tokens), keywords_file=str(empty),
                    provider="cpu", num_threads=1, keywords_score=config.score,
                    keywords_threshold=config.threshold, num_trailing_blanks=config.blanks,
                )
            return spotter, tokenizer, vocabulary, suffix or ".fp32"
        except Exception:
            if not suffix:
                raise
            _LOG.warning("INT8 unavailable; trying FP32", exc_info=True)
    raise FileNotFoundError("Missing Zipformer ONNX files")


class SherpaDetector:
    def __init__(self, phrase, config):
        with _LOAD_LOCK:
            self.model, tokenizer, vocabulary, self.variant = _model(config)
            tokens = encode_phrase(phrase, tokenizer, vocabulary)
            self.stream = self.model.create_stream(tokens + " @stop")
        self.matched = False

    def accept(self, chunk):
        self.stream.accept_waveform(16000, np.ascontiguousarray(chunk, dtype=np.float32).ravel())
        while self.model.is_ready(self.stream):
            self.model.decode_stream(self.stream)
            if self.model.get_result(self.stream) == "stop":
                self.matched = True
                break
        return self.matched

    def check(self):
        return self.matched

    def close(self):
        self.stream = None


def detector(engine, phrase, config) -> Detector:
    if engine == "sherpa":
        return SherpaDetector(phrase, config)
    if engine == "windows":
        from chirp.windows_keyword import WindowsDetector
        return WindowsDetector(phrase, config.confidence)
    raise ValueError("Expected auto, sherpa or windows")


class KeywordListener:
    """One worker per recording. Never wait for it under the controller lock."""

    def __init__(self, phrase, finished, engine=None, factory=detector):
        self.phrase = phrase
        self.finished = finished
        self.engine = engine or os.getenv("CHIRP_KWS_ENGINE", "auto")
        self.factory = factory
        self.queue = Queue(maxsize=512)
        self.cancelled = Event()
        self.overflow = Event()
        self.worker = Thread(target=self._run, daemon=True, name="chirp-keyword")
        self.worker.start()

    def feed(self, chunk):
        if not self.cancelled.is_set():
            try:
                self.queue.put_nowait(chunk)
            except Full:
                self.overflow.set()

    def close(self):
        self.cancelled.set()

    def _run(self):
        matched = False
        try:
            config = Config.environment()
            engines = ("sherpa", "windows") if self.engine == "auto" else (self.engine,)
            for engine in engines:
                if self.cancelled.is_set() or self.overflow.is_set():
                    break
                current = None
                try:
                    current = self.factory(engine, self.phrase, config)
                    while not self.cancelled.is_set() and not self.overflow.is_set():
                        try:
                            chunk = self.queue.get(timeout=0.025)
                        except Empty:
                            matched = current.check()
                        else:
                            matched = current.accept(chunk)
                        if matched:
                            break
                    break
                except Exception:
                    _LOG.warning("%s keyword engine failed", engine, exc_info=True)
                finally:
                    if current is not None:
                        current.close()
        except Exception:
            _LOG.exception("Keyword worker failed")
        if not self.cancelled.is_set():
            self.finished(self, matched)
