"""Install the pinned English Zipformer KWS archive outside the checkout."""
from hashlib import sha256
from pathlib import Path
import os
import shutil
import tarfile
import tempfile
import urllib.request

NAME = "sherpa-onnx-kws-zipformer-gigaspeech-3.3M-2024-01-01"
URL = f"https://github.com/k2-fsa/sherpa-onnx/releases/download/kws-models/{NAME}.tar.bz2"
DIGEST = "f170013b4716e41b62b9bfd809687c207cef798ef9bc6534d524e17af9b6561a"


def install():
    base = Path(os.getenv("XDG_DATA_HOME") or Path.home() / ".local/share")
    target = Path(os.getenv("CHIRP_KWS_MODEL", base / "Chirp" / "models" / NAME)).resolve()
    if target.is_relative_to(Path(__file__).resolve().parents[1]):
        raise ValueError("Choose a model directory outside the Git checkout")
    if target.exists():
        if all((target / name).is_file() for name in ("tokens.txt", "bpe.model")) and all(
            any(target.glob(f"{part}-*.onnx")) for part in ("encoder", "decoder", "joiner")
        ):
            print("Already installed:", target)
            return
        raise FileExistsError(f"Choose an unused directory instead of {target}")
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as work:
        archive = Path(work) / "model.tar.bz2"
        with urllib.request.urlopen(URL, timeout=120) as response, archive.open("wb") as out:
            shutil.copyfileobj(response, out)
        if sha256(archive.read_bytes()).hexdigest() != DIGEST:
            raise ValueError("Unexpected model archive checksum")
        with tarfile.open(archive, "r:bz2") as model:
            model.extractall(work, filter="data")
        (Path(work) / NAME).rename(target)
    print("Installed:", target)


if __name__ == "__main__":
    install()
