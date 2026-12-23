from threading import Lock, Thread

from chirp.recorder import AudioRecorder
from chirp.system_audio import SystemAudioRecorder
from chirp.main import pipeline


class ChirpController:

    def __init__(self):
        self.microphone = AudioRecorder()
        self.system_audio = None
        self.active_recorder = None

        self.state = "idle"
        self.source = None
        self.mode = None
        self.result = None
        self.error = None

        self.lock = Lock()

    def start(self, source="microphone", mode="dictation"):

        with self.lock:

            if self.state != "idle":
                raise RuntimeError("Chirp is busy.")

            if source == "microphone":
                recorder = self.microphone

            elif source == "system_audio":

                if self.system_audio is None:
                    self.system_audio = SystemAudioRecorder()

                recorder = self.system_audio

            else:
                raise ValueError("Invalid audio source.")

            self.result = None
            self.error = None

            recorder.start()

            self.active_recorder = recorder
            self.source = source
            self.mode = mode
            self.state = "recording"

    def stop(self):

        with self.lock:

            if self.state != "recording":
                raise RuntimeError("No active recording.")

            try:
                audio = self.active_recorder.stop()

                if audio is None:
                    self.state = "idle"
                    return

                self.state = "processing"

                worker = Thread(
                    target=self.process,
                    args=(audio, self.source, self.mode)
                )

                worker.start()

            except Exception as error:
                self.error = str(error)
                self.state = "idle"
                raise

    def process(self, audio, source, mode):

        result = None
        error = None

        try:
            audio_path = self.microphone.save(audio)

            result = pipeline(
                audio_path,
                source=source,
                mode=mode
            )

        except Exception as exc:
            error = str(exc)

        finally:
            with self.lock:
                self.result = result
                self.error = error
                self.state = "idle"

    def get_status(self):

        with self.lock:
            return {
                "state": self.state,
                "source": self.source,
                "mode": self.mode,
                "result": self.result,
                "error": self.error
            }
