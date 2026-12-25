import os
from pathlib import Path
from dotenv import load_dotenv

CONFIG_DIR = Path(os.getenv("XDG_DATA_HOME") or Path.home() / ".local/share") / "Chirp"
CONFIG_DIR.mkdir(parents=True, exist_ok=True)

ENV_PATH = CONFIG_DIR / ".env"


def load_config():
    load_dotenv(ENV_PATH)
