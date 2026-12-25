"""Narrow desktop-only API for model preferences and background work."""
import threading
import time
import uuid
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from . import ai, model_manager, storage
from .refine import generate_text


def desktop(request: Request):
    if (request.headers.get("x-chirp-desktop")!="1" or "origin" in request.headers
            or request.headers.get("host")!="127.0.0.1:8765"):
        raise HTTPException(403,"Desktop only")


router = APIRouter(prefix="/ai",dependencies=[Depends(desktop)])
jobs = {}


@router.get("/models")
def inventory():
    return model_manager.inventory()


@router.post("/settings")
def preferences(settings:ai.Settings):
    ai.save(settings)
    return settings


class Task(BaseModel):
    action: Literal["refined","magic","test","download","remove"]
    kind: Literal["speech","llm"]="speech"
    name: str = Field(default="tiny",pattern=ai.NAME,max_length=160)
    id: str | None = Field(None,pattern="^[0-9a-f]{32}$")
    content: str = Field("",max_length=500000)
    confirmed: bool = False


def run(job,task):
    token = ai.current.set(job)
    try:
        if task.action in ("refined","magic"):
            source = task.content
            if task.action=="magic" and job.settings.references:
                note = next((n for n in storage.get_transcripts() if n["id"]==task.id),None)
                segments = note["metadata"].get("source",{}).get("segments",[]) if note else []
                if segments:
                    def stamp(s):
                        t=int(s["start"])
                        return f"[{t//3600:02}:{t//60%60:02}:{t%60:02}] {s['text']}"
                    source = "\n".join(map(stamp,segments))
            result = generate_text(source,task.action)
            job.check()
            model = job.models.get("refinement" if task.action=="refined" else "magify")
            storage.save_version(task.id,task.action,result,model)
            job.text = result
        else:
            model_manager.manage(job,task.action,task.kind,task.name)
        job.stage = "Complete"
    except ai.Problem as e:
        job.error = str(e)
    except Exception:
        job.error = "Could not complete request. Check runtime, storage and selected model."
    finally:
        ai.current.reset(token)
        job.finished = time.monotonic()
        job.done = True


@router.post("/start")
def start(task:Task):
    if task.action in ("magic","refined") and (not task.id or not task.content.strip()):
        raise HTTPException(422,"Missing note")
    if task.action in ("remove","download") and not task.confirmed:
        raise HTTPException(422,"Confirm first")
    group = "text" if task.action in ("magic","refined") else "models"
    with ai.LOCK:
        for key,old in list(jobs.items()):
            if old.done and time.monotonic()-old.finished>1800:
                del jobs[key]
            elif not old.done and old.group==group:
                raise HTTPException(409,"Busy")
        job = ai.Job()
        job.group = group
        key = uuid.uuid4().hex
        jobs[key] = job
        threading.Thread(target=run,args=(job,task),daemon=True).start()
        return {"key":key}


class Handle(BaseModel):
    key:str = Field(pattern="^[0-9a-f]{32}$|^audio$")
    cancel:bool=False


@router.post("/poll")
def poll(request:Handle):
    from .api import controller
    job = controller.job if request.key=="audio" else jobs.get(request.key)
    if not job:
        raise HTTPException(404,"Unknown job")
    if request.cancel:
        job.cancel.set()
    return job.status()


@router.post("/retry")
def retry():
    from .api import controller
    controller.retry()
    return True


class SavedAudio(BaseModel):
    id: str = Field(pattern="^[0-9a-f]{32}$")


def submit_audio(path,source):
    from .api import controller
    try:
        controller.transcribe_file(path,source)
        return {"started":True}
    except Exception as exc:
        path.unlink(missing_ok=True)
        raise HTTPException(409,"Cannot start transcription") from exc


@router.post("/saved-audio")
def saved_audio(request:SavedAudio):
    from .audio_import import copy_saved
    try:
        path = copy_saved(request.id)
    except (ai.Problem,OSError):
        raise HTTPException(404,"Recording unavailable") from None
    return submit_audio(path,"saved_recording")


@router.post("/import")
async def import_audio(request:Request):
    import tempfile
    from pathlib import Path
    from .audio_import import MAX_BYTES
    total = 0
    with tempfile.NamedTemporaryFile(prefix="chirp_upload_",suffix=".audio",delete=False) as tmp:
        path = Path(tmp.name)
    try:
        with path.open("wb") as out:
            async for data in request.stream():
                total += len(data)
                if total>MAX_BYTES:
                    raise HTTPException(413,"File exceeds 1 GiB")
                out.write(data)
        if not total:
            raise HTTPException(422,"Empty recording")
        return submit_audio(path,"import")
    except BaseException:
        path.unlink(missing_ok=True)
        raise
