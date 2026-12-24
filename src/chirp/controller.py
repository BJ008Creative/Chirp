from threading import Lock, Thread

from chirp.recorder import AudioRecorder
from chirp.system_audio import SystemAudioRecorder
from chirp.main import pipeline
from chirp.keyword import KeywordListener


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
        self.keyword = ""
        self.keyword_warning = False

    def start(self, source="microphone", mode="dictation", keyword=""):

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

            self.keyword = keyword if mode == "recording" else ""
            self.keyword_warning = False
            if self.keyword:
                try:
                    self.microphone.listener = KeywordListener(self.keyword, self._heard)
                except Exception:
                    # Recording must still be usable if a worker cannot start.
                    self.keyword_warning = True
            try:
                recorder.start()
            except Exception:
                self._detach()
                raise

            self.active_recorder = recorder
            self.source = source
            self.mode = mode
            self.state = "recording"

    def _detach(self):
        listener = self.microphone.listener
        self.microphone.listener = None
        if listener:
            listener.close()

    def _heard(self, listener, matched):
        with self.lock:
            # Identity also rejects delayed callbacks from an earlier session.
            if self.state != "recording" or self.microphone.listener is not listener:
                return
            if not matched:
                self.keyword_warning = True
                self._detach()
                return
            self._stop_locked()

    def stop(self):

        with self.lock:

            if self.state != "recording":
                raise RuntimeError("No active recording.")

            self._stop_locked()

    def _stop_locked(self):
        self._detach()
        try:
            audio = self.active_recorder.stop()

            if audio is None:
                self.state = "idle"
                return

            self.state = "processing"

            worker = Thread(
                target=self.process,
                args=(audio, self.source, self.mode, self.keyword)
            )

            worker.start()

        except Exception as error:
            self.error = str(error)
            self.state = "idle"
            raise

    def process(self, audio, source, mode, keyword=""):

        result = None
        error = None

        try:
            audio_path = self.microphone.save(audio)

            result = pipeline(
                audio_path,
                source=source,
                mode=mode,
                keyword=keyword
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
                "keyword": self.keyword,
                "keyword_warning": self.keyword_warning,
                "result": self.result,
                "error": self.error
            }
