from pathlib import Path
from chirp.recorder import AudioRecorder
from chirp.transcribe import transcribe_audio
from chirp.refine import refine_text
from chirp.storage import save_transcript, save_recording
from chirp.long_transcription import (
    transcribe_long_audio,
    format_segments
)
import pyperclip


def pipeline(
    audio_path,
    source="microphone",
    mode="dictation",
    keyword=""
):
    audio_path = Path(audio_path)

    try:
        if mode == "recording":
            return save_recording(audio_path, source, keyword)
        if mode == "transcription":

            result = transcribe_long_audio(audio_path)

            raw_text = result["text"]

            final_text = format_segments(
                result["segments"]
            ) or raw_text

        elif mode == "dictation":

            raw_text = transcribe_audio(audio_path)

            if not raw_text.strip():
                print("No speech detected.")
                return None

            try:
                final_text = refine_text(raw_text)

            except Exception as error:
                print("Refinement failed:", error)
                final_text = raw_text

        else:
            raise ValueError(f"Unknown mode: {mode}")

        if not raw_text.strip():
            print("No speech detected.")
            return None

        saved_path = save_transcript(
            raw_text,
            final_text,
            source=source
        )

        print("\nTranscript:")
        print(final_text)

        print("\nSaved to:", saved_path)

        if mode == "dictation":
            pyperclip.copy(final_text)
            print("Copied to clipboard.")

        return final_text

    finally:
        audio_path.unlink(missing_ok=True)
        print("Temporary audio deleted.")
