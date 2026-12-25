import multiprocessing
import os
import sys
from threading import Thread
import uvicorn
from chirp.config import load_config


def supervise(server, controller, reply):
    # Only the parent has the write end. EOF also covers a crashed desktop.
    for command in sys.stdin:
        if command.strip() != "quit":
            continue
        with controller.lock:
            if controller.state != "idle":
                print("busy", file=reply, flush=True)
                continue
            controller.closing = True
            server.should_exit = True
            print("closing", file=reply, flush=True)
            return
    with controller.lock:
        controller.closing = True
        if controller.state == "recording":
            controller._stop_locked()
    server.should_exit = True


def main():
    load_config()
    if "--check-package" in sys.argv:
        import sounddevice, pyaudiowpatch, ctranslate2, faster_whisper, av
        from faster_whisper.vad import get_speech_timestamps
        import numpy as np
        if "int8" not in ctranslate2.get_supported_compute_types("cpu"):
            raise RuntimeError("INT8 unavailable")
        get_speech_timestamps(np.zeros(16000,dtype="float32"))
        from chirp import ai, local_transcribe
        print("CTranslate2, Faster Whisper and VAD ready")
        from chirp.keyword import Config, SherpaDetector
        from scipy.io.wavfile import read
        config = Config.environment()
        detector = SherpaDetector("light up", config)
        sample = config.directory / "test_wavs" / "0.wav"
        if sample.exists():
            _, pcm = read(sample)
            if not detector.accept(pcm.astype("float32") / 32768):
                raise RuntimeError("Keyword test failed")
        if sample.exists() and local_transcribe.installed("tiny"):
            job = ai.Job(ai.Settings())
            if not local_transcribe.decode(job,"tiny",sample)["text"]:
                raise RuntimeError("Tiny speech test failed")
            print("Whisper Tiny CPU decoded test audio")
        print("Loaded audio libraries and Sherpa", detector.variant)
        from chirp.api import app
        import httpx, socket, time
        with socket.socket() as sock:
            sock.bind(("127.0.0.1",0))
            port = sock.getsockname()[1]
            server = uvicorn.Server(uvicorn.Config(app,log_level="warning",access_log=False))
            worker = Thread(target=server.run,kwargs={"sockets":[sock]},daemon=True)
            worker.start()
            try:
                for _ in range(100):
                    if server.started:
                        break
                    time.sleep(.1)
                with httpx.Client(trust_env=False) as client:
                    response = client.get(f"http://127.0.0.1:{port}/health").raise_for_status()
                    if response.json()["pid"]!=os.getpid():
                        raise RuntimeError("Unexpected backend")
                    print("Packaged HTTP health verified")
            finally:
                server.should_exit = True
                worker.join(5)
        return
    managed = "--desktop" in sys.argv
    if managed:
        reply = sys.stdout
        sys.stdout = open(os.devnull, "w")
    from chirp.api import app, controller
    server = uvicorn.Server(uvicorn.Config(
        app, host="127.0.0.1", port=8765, access_log=False, log_level="warning"
    ))
    if managed:
        Thread(target=supervise, args=(server, controller, reply), daemon=True).start()
    server.run()


if __name__ == "__main__":
    multiprocessing.freeze_support()
    main()
