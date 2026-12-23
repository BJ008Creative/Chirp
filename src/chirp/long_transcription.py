from tempfile import TemporaryDirectory
from chirp.audio_processor import split_audio
from chirp.transcribe import transcribe_audio


def transcribe_long_audio(audio_path):
    all_text = []
    all_segments = []

    with TemporaryDirectory(prefix="chirp_chunks_") as temp_dir:

        chunks = split_audio(audio_path, temp_dir)

        for index, chunk in enumerate(chunks):

            print(
                f"Transcribing chunk "
                f"{index + 1}/{len(chunks)}"
            )

            result = transcribe_audio(
                chunk["path"],
                timestamps=True
            )

            all_text.append(result["text"])

            for segment in result["segments"]:
                all_segments.append({
                    "start": segment["start"] + chunk["start"],
                    "end": segment["end"] + chunk["start"],
                    "text": segment["text"]
                })

    return {
        "text": "\n".join(all_text),
        "segments": all_segments
    }


def format_timestamp(seconds):
    seconds = int(seconds)

    hours, remainder = divmod(seconds, 3600)
    minutes, seconds = divmod(remainder, 60)

    return f"{hours:02d}:{minutes:02d}:{seconds:02d}"


def format_segments(segments):
    lines = []

    for segment in segments:
        timestamp = format_timestamp(segment["start"])

        lines.append(
            f"[{timestamp}] {segment['text'].strip()}"
        )

    return "\n\n".join(lines)
