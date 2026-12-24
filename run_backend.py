import uvicorn
from chirp.config import load_config


def main():
    load_config()

    from chirp.api import app

    uvicorn.run(
        app,
        host="127.0.0.1",
        port=8765,
        log_level="info"
    )


if __name__ == "__main__":
    main()
