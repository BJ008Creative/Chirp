"""Validated preferences, job snapshots and per-operation routing."""
import json
import os
import threading
import time
from contextvars import ContextVar
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, model_validator

ROOT = Path(os.getenv("XDG_DATA_HOME") or Path.home() / ".local/share") / "Chirp"
PREFS = ROOT / "ai.json"
VOICE = ["whisper-large-v3-turbo", "whisper-large-v3"]
TEXT = ["openai/gpt-oss-20b", "openai/gpt-oss-120b"]
WHISPER = {"tiny": 76, "base": 148, "small": 490, "medium": 1530, "large-v3-turbo": 1620}
SUGGESTED = {"gemma3:1b": 815, "qwen3:1.7b": 1400, "llama3.2:3b": 2000,
             "qwen3:4b": 2500, "gemma3:4b": 3300, "qwen3:8b": 5200}
NAME = r"^[a-zA-Z0-9][a-zA-Z0-9_.-]*(/[a-zA-Z0-9][a-zA-Z0-9_.-]*)?(:[a-zA-Z0-9][a-zA-Z0-9_.-]*)?$"
LOCK = threading.RLock()
HEAVY = threading.Lock()


class Choice(BaseModel):
    provider: Literal["groq", "local", "ollama"] = "groq"
    groq_model: str
    local_model: str = Field(pattern=NAME, max_length=160)
    allow_local_fallback: bool = True


class Settings(BaseModel):
    transcription: Choice = Choice(groq_model=VOICE[0], local_model="base")
    refinement: Choice = Choice(groq_model=TEXT[0], local_model="llama3:latest")
    magify: Choice = Choice(groq_model=TEXT[1], local_model="llama3:latest")
    threads: int = Field(4, ge=1, le=16)
    beam: int = Field(3, ge=1, le=10)
    context: int = Field(4096, ge=2048, le=32768)
    language: str = Field("", pattern=r"^([a-z]{2,3})?$")
    mode: Literal["Off","Verbatim","Clean","Professional","Casual","Custom"] = "Clean"
    format: Literal["Study","Quick Summary","Revision","Meeting","Custom"] = "Study"
    refine_prompt: str = Field("", max_length=1500)
    notes_prompt: str = Field("", max_length=1500)
    references: bool = False

    @model_validator(mode="after")
    def validate_choices(self):
        for op in ("transcription", "refinement", "magify"):
            c = getattr(self, op)
            speech = op == "transcription"
            if c.groq_model not in (VOICE if speech else TEXT):
                raise ValueError("Unsupported cloud model")
            if c.provider not in ("groq", "local" if speech else "ollama"):
                raise ValueError("Unsupported provider")
            if speech and c.local_model not in WHISPER:
                raise ValueError("Unsupported Whisper model")
            if "cloud" in c.local_model.lower() or ".." in c.local_model:
                raise ValueError("Local models only")
        return self


class Problem(Exception):
    pass


class Cancelled(Problem):
    pass


def preferences():
    with LOCK:
        defaults = Settings().model_dump()
        if PREFS.exists():
            try:
                for k, v in json.loads(PREFS.read_text(encoding="utf8")).items():
                    if k in defaults:
                        if isinstance(defaults[k], dict):
                            defaults[k].update(v)
                        else:
                            defaults[k] = v
            except Exception:
                raise Problem("Repair AI preferences in Settings.") from None
        try:
            return Settings(**defaults)
        except ValueError:
            raise Problem("Repair AI preferences in Settings.") from None


def save(settings):
    with LOCK:
        ROOT.mkdir(parents=True, exist_ok=True)
        temp = PREFS.with_suffix(".tmp")
        temp.write_text(settings.model_dump_json(indent=2), encoding="utf8")
        temp.replace(PREFS)


class Job:
    def __init__(self, settings=None):
        self.settings = (settings or preferences()).model_copy(deep=True)
        self.cancel = threading.Event()
        self.stage = "Queued"
        self.raw = self.text = self.notice = self.error = ""
        self.done = False
        self.segments = []
        self.drafts = []
        self.models = {}
        self.offset = 0
        self.tokens = 0
        self.load = 0
        self.first = {}

    def check(self):
        if self.cancel.is_set():
            raise Cancelled("Cancelled")

    def emit(self, text):
        self.check()
        if text:
            self.first.setdefault("text",time.monotonic())
            self.text += text

    def segment(self, start, end, text):
        self.check()
        if text.strip():
            self.first.setdefault("speech",time.monotonic())
            self.raw = (self.raw + " " + text.strip()).strip()
            self.segments.append(dict(start=start+self.offset,end=end+self.offset,text=text.strip()))

    def status(self):
        return dict(stage=self.stage,raw=self.raw,text=self.text,notice=self.notice,
                    error=self.error,done=self.done,models=self.models.copy(),
                    segments=self.segments.copy(),drafts=self.drafts.copy())


current = ContextVar("ai_job", default=None)
cooldowns = {}


def route(job, op, cloud, local):
    choice = getattr(job.settings, op)
    label = {"transcription":"Transcribing", "refinement":"Refining","magify":"Magifying"}[op]
    start = len(job.segments)
    prior = job.raw
    job.check()

    def run(provider, model, fn):
        job.models[op] = f"{provider} · {model}"
        job.stage = f"{label} with {job.models[op]}"
        return fn(model)

    if choice.provider == "groq":
        key = (op,choice.groq_model)
        reason = "Groq cooling down"
        if not os.getenv("GROQ_API_KEY","").strip():
            reason = "Missing Groq key"
        elif time.monotonic() >= cooldowns.get(key,0):
            try:
                return run("Groq",choice.groq_model,cloud)
            except Cancelled:
                raise
            except Exception as exc:
                job.check()
                code = getattr(exc,"status_code",None)
                if code in (401,403):
                    reason = "Groq credentials rejected"
                elif code == 429:
                    reason = "Groq rate limit"
                else:
                    reason = "Groq unavailable"
                cooldowns[key] = time.monotonic() + (300 if code in (401,403) else 45)
        if not choice.allow_local_fallback:
            raise Problem(reason + ". Check Settings or retry later.")
        job.notice += f"{reason}. Trying local {op}. "
        if job.text:
            job.drafts.append(job.text)
            job.text = ""
        if len(job.segments)>start:
            job.drafts.append(job.raw)
            job.raw = prior
            del job.segments[start:]
    job.stage = f"Waiting for local {choice.local_model}"
    with HEAVY:
        job.check()
        try:
            return run("Whisper" if op=="transcription" else "Ollama",choice.local_model,local)
        except Problem:
            raise
        except MemoryError:
            raise Problem("Insufficient RAM. Choose a smaller model.") from None
        except Exception:
            raise Problem("Local inference failed. Check the model, RAM and runtime in AI Models.") from None
