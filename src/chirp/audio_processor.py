from pathlib import Path
from scipy.io.wavfile import read, write


def split_audio(audio_path, output_dir, chunk_seconds=300):
    sample_rate, audio = read(audio_path)

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    samples_per_chunk = sample_rate * chunk_seconds

    chunks = []

    for index, start in enumerate(
        range(0, len(audio), samples_per_chunk)
    ):
        end = min(start + samples_per_chunk, len(audio))

        chunk_audio = audio[start:end]

        chunk_path = output_dir / f"chunk_{index:04d}.wav"

        write(chunk_path, sample_rate, chunk_audio)

        chunks.append({
            "path": chunk_path,
            "start": start / sample_rate,
            "end": end / sample_rate
        })

    return chunks
