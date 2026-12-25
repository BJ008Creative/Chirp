"""Stage private copies only. Never give the pipeline a vault or user file."""
from pathlib import Path
import shutil
import tempfile
import wave

import av

from . import storage
from .ai import Problem

MAX_BYTES = 1024 ** 3


def normalized(source, job):
    """Stream into the same mono 16 kHz PCM format as capture."""
    job.stage = "Preparing audio…"
    with tempfile.NamedTemporaryFile(prefix="chirp_import_",suffix=".wav",delete=False) as tmp:
        path = Path(tmp.name)
    try:
        with source.open("rb") as file, av.open(file, options={
            "protocol_whitelist": "pipe",
            "format_whitelist": "wav,mp3,mov,flac,ogg,matroska,aac,asf"
        }) as media, wave.open(str(path),"wb") as output:
            if not media.streams.audio:
                raise Problem("This file has no audio track.")
            output.setparams((1,2,16000,0,"NONE","NONE"))
            resampler = av.AudioResampler(format="s16", layout="mono", rate=16000)
            def write(frame):
                for pcm in resampler.resample(frame):
                    output.writeframesraw(pcm.to_ndarray().tobytes())
                    if output.getnframes()>16000*60*60*8:
                        raise Problem("Choose a recording shorter than eight hours.")
            for frame in media.decode(audio=0):
                job.check()
                write(frame)
            write(None)
            if not output.getnframes():
                raise Problem("This recording is empty.")
        return path
    except Exception as exc:
        path.unlink(missing_ok=True)
        if isinstance(exc,Problem):
            raise
        raise Problem("Couldn’t read the audio. Check the file format and free disk space.") from None


def copy_saved(uid):
    source = storage.recording_path(uid)
    if source.is_symlink() or not source.is_file() or not any(row["id"]==uid for row in storage.get_recordings()):
        raise Problem("Saved recording unavailable.")
    with tempfile.NamedTemporaryFile(prefix="chirp_saved_",suffix=".wav",delete=False) as tmp:
        path=Path(tmp.name)
    try:
        shutil.copyfile(source,path)
        return path
    except Exception:
        path.unlink(missing_ok=True)
        raise
