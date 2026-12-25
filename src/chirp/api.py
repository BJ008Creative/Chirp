import os
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from fastapi.responses import FileResponse
from typing import Literal

from chirp.controller import ChirpController
from chirp.refine import generate_text
from chirp.playback import playback_response
from chirp.storage import (
    delete_recording,
    delete_transcript,
    edit_transcript,
    save_version,
    get_transcripts,
    get_recordings, recording_path, rename_title,
    search_transcripts
)


from .ai_api import router
app = FastAPI(title="Chirp Local API")
app.include_router(router)

controller = ChirpController()


class RecordingRequest(BaseModel):
    source: Literal[
        "microphone", "system_audio"
    ] = "microphone"

    mode: Literal[
        "dictation", "transcription", "recording"
    ] = "dictation"
    keyword: str = Field(default="", max_length=80)


@app.get("/health")
def health():
    return {"status": "running", "pid": os.getpid()}


@app.get("/status")
def status():
    return controller.get_status()


@app.post("/recording/start")
def start_recording(request: RecordingRequest):

    if request.mode == "recording" and request.source != "microphone":
        raise HTTPException(422, "Saved recordings use the microphone")
    if request.keyword and request.mode != "recording":
        raise HTTPException(422, "Stop phrases only apply to saved recordings")
    try:
        controller.start(
            source=request.source,
            mode=request.mode,
            keyword=" ".join(request.keyword.split())
        )

        return {"status": "recording"}

    except RuntimeError as error:
        raise HTTPException(
            status_code=409,
            detail=str(error)
        )


@app.post("/recording/stop")
def stop_recording():

    try:
        controller.stop()
        return controller.get_status()

    except RuntimeError as error:
        raise HTTPException(
            status_code=409,
            detail=str(error)
        )


@app.get("/transcripts")
def transcripts():
    return get_transcripts()


@app.get("/transcripts/search")
def search(q: str):
    return search_transcripts(q)


class TranscriptId(BaseModel):
    id: str = Field(pattern="^[0-9a-f]{32}$")


class VersionRequest(TranscriptId):
    kind: Literal["refined", "magic"]
    content: str = Field(min_length=1, max_length=500000)


@app.post("/transcripts/generate")
def generate_note(request: VersionRequest):
    if not request.content.strip():
        raise HTTPException(422, "Empty transcript")
    try:
        return {"content": generate_text(request.content, request.kind)}
    except Exception:
        raise HTTPException(502, "Generation failed") from None


@app.post("/transcripts/version")
def save_note_version(request: VersionRequest):
    if not request.content.strip():
        raise HTTPException(422, "Empty note")
    try:
        return save_version(request.id, request.kind, request.content)
    except KeyError:
        raise HTTPException(404, "Transcript not found")


class EditRequest(TranscriptId):
    refined_text: str = Field(min_length=1)


@app.post("/transcripts/edit")
def edit_note(request: EditRequest):
    try:
        return edit_transcript(request.id, request.refined_text)
    except KeyError:
        raise HTTPException(404, "Transcript not found")
    except ValueError as error:
        raise HTTPException(422, str(error))
    except OSError:
        raise HTTPException(409, "Cannot update the transcript file")


@app.post("/transcripts/delete")
def remove_transcript(request: TranscriptId):
    try:
        delete_transcript(request.id)
    except KeyError:
        raise HTTPException(404, "Transcript not found")
    except OSError:
        raise HTTPException(409, "Cannot remove the transcript file")
    return {"id": request.id}


class RenameRequest(TranscriptId):
    title: str = Field(min_length=1, max_length=200)


@app.post("/titles/rename")
def rename(request: RenameRequest):
    try:
        return rename_title(request.id, request.title)
    except KeyError:
        raise HTTPException(404, "Note or recording not found")
    except ValueError as error:
        raise HTTPException(422, str(error))
    except OSError:
        raise HTTPException(409, "Cannot update the vault file")


@app.get("/recordings")
def recordings():
    return get_recordings()


@app.post("/recordings/delete")
def remove_recording(request: TranscriptId):
    try:
        delete_recording(request.id)
    except KeyError:
        raise HTTPException(404, "Recording not found")
    except OSError:
        raise HTTPException(409, "Cannot remove the recording file")
    return {"id": request.id}


@app.get("/recordings/{uid}/audio")
def audio(uid: str, boost: bool = False):
    try:
        path = recording_path(uid)
    except ValueError:
        raise HTTPException(404, "Recording not found")
    if not path.is_file() or path.is_symlink():
        raise HTTPException(404, "Recording not found")
    if boost:
        return playback_response(path)
    return FileResponse(path, media_type="audio/wav")
