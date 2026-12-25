from .ai import current
from tempfile import TemporaryDirectory
from chirp.audio_processor import split_audio
from chirp.transcribe import transcribe_audio


def transcribe_long_audio(audio_path):
    all_text = []

    with TemporaryDirectory(prefix="chirp_chunks_") as temp_dir:

        chunks = split_audio(audio_path, temp_dir)

        for index, chunk in enumerate(chunks):

            print(
                f"Transcribing chunk "
                f"{index + 1}/{len(chunks)}"
            )

            if current.get():
                current.get().offset = chunk["start"]
            all_text.append(transcribe_audio(chunk["path"]))

    return {"text": " ".join(chunk.strip() for chunk in all_text if chunk.strip())}
