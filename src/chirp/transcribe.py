from pathlib import Path
from dotenv import load_dotenv
from groq import Groq
from chirp.providers import run_with_fallback

project_root = Path(__file__).resolve().parents[2]
load_dotenv(project_root / ".env")

client = Groq(timeout=30.0, max_retries=0)

STT_MODELS = [
    "whisper-large-v3-turbo",
    "whisper-large-v3"
]


def transcribe_audio(audio_path, timestamps=False):
    audio_path = Path(audio_path)
    audio_data = audio_path.read_bytes()

    def operation(model):
        transcription = client.audio.transcriptions.create(
            file=(audio_path.name, audio_data),
            model=model,
            response_format=(
                "verbose_json" if timestamps else "json"
            )
        )

        if not timestamps:
            return transcription.text

        return {
            "text": transcription.text,
            "segments": [
                {
                    "start": segment["start"],
                    "end": segment["end"],
                    "text": segment["text"]
                }
                for segment in (transcription.segments or [])
            ]
        }

    return run_with_fallback(operation, STT_MODELS)
