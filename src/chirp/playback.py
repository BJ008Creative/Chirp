"""Playback-only gain for Chirp's 16-bit PCM WAVs."""
from pathlib import Path
import tempfile
import wave

import numpy as np
from fastapi.responses import FileResponse


class _TemporaryWav(FileResponse):
    async def __call__(self, scope, receive, send):
        try:
            await super().__call__(scope, receive, send)
        finally:
            Path(self.path).unlink(missing_ok=True)


def _blocks(reader):
    while data := reader.readframes(65536):
        yield np.frombuffer(data, dtype="<i2").astype(np.float32)


def playback_response(path: Path):
    # Keep memory bounded for long recordings. FileResponse supports seeking.
    with wave.open(str(path), "rb") as reader:
        if reader.getsampwidth() != 2:
            return FileResponse(path, media_type="audio/wav")
        peak = max((float(np.abs(block).max()) for block in _blocks(reader)), default=0)
        if peak == 0 or peak >= 16384:
            return FileResponse(path, media_type="audio/wav")
        gain = min(400, 24576 / peak)
        reader.rewind()
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as temp:
            output = Path(temp.name)
        try:
            with wave.open(str(output), "wb") as writer:
                writer.setparams(reader.getparams())
                for block in _blocks(reader):
                    writer.writeframesraw(np.rint(block * gain).astype("<i2").tobytes())
            return _TemporaryWav(
                output, media_type="audio/wav",
                headers={"Cache-Control": "no-store"},
            )
        except Exception:
            output.unlink(missing_ok=True)
            raise
