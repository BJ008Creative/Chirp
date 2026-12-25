from pathlib import Path
from .ai import current, Problem
from chirp.transcribe import transcribe_audio
from chirp.storage import save_transcript, save_recording
from chirp.long_transcription import transcribe_long_audio
from chirp.refine import refine_text
import pyperclip


def pipeline(
    audio_path,
    source="microphone",
    mode="dictation",
    keyword=""
):
    audio_path = Path(audio_path)

    job = current.get()
    cleanup = False
    try:
        if mode == "recording":
            result = save_recording(audio_path, source, keyword)
            cleanup = True
            return result
        if mode == "transcription" or audio_path.exists() and audio_path.stat().st_size > 23_000_000:
            raw_text = transcribe_long_audio(audio_path)["text"]
        elif mode == "dictation":
            raw_text = transcribe_audio(audio_path)
        else:
            raise ValueError(f"Unknown mode: {mode}")

        if not raw_text.strip():
            cleanup = True
            return None

        if job:
            job.raw = raw_text
        try:
            final_text = refine_text(raw_text)
        except Exception as exc:
            if job:
                if job.text:
                    job.drafts.append(job.text)
                    job.text = ""
                job.models.pop("refinement",None)
                job.notice += (str(exc) if isinstance(exc,Problem) else "Refinement failed.") + " Raw text saved."
            final_text = raw_text

        save_transcript(
            raw_text,
            final_text,
            source=source
        )

        cleanup = True
        if mode == "dictation" and not (job and job.cancel.is_set()):
            try:
                pyperclip.copy(final_text)
            except Exception:
                if job:
                    job.notice += " Clipboard unavailable."
        return final_text
    finally:
        if cleanup:
            audio_path.unlink(missing_ok=True)
