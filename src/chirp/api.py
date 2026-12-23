from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from typing import Literal

from chirp.controller import ChirpController
from chirp.storage import (
    get_transcripts,
    search_transcripts
)


app = FastAPI(title="Chirp Local API")

controller = ChirpController()


class RecordingRequest(BaseModel):
    source: Literal[
        "microphone", "system_audio"
    ] = "microphone"

    mode: Literal[
        "dictation", "transcription"
    ] = "dictation"


@app.get("/health")
def health():
    return {"status": "running"}


@app.get("/status")
def status():
    return controller.get_status()


@app.post("/recording/start")
def start_recording(request: RecordingRequest):

    try:
        controller.start(
            source=request.source,
            mode=request.mode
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
