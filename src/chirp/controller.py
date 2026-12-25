from .ai import Job, current, Problem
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
        self.closing = False
        self.job = None
        self.failed = None
        self.keyword = ""
        self.keyword_warning = False

    def start(self, source="microphone", mode="dictation", keyword=""):

        with self.lock:

            if self.closing or self.state != "idle":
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
            self.job = None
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
            except Exception as exc:
                self._detach()
                self.error = str(exc)
                raise RuntimeError(self.error) from exc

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
                self.error = "No audio received. Start playback before recording." if self.source == "system_audio" else "No microphone audio received."
                self.state = "idle"
                return

            try:
                self.job = None if self.mode=="recording" else Job()
            except Problem:
                # Keep invalid preferences fail-closed. Retain audio for retry.
                self.failed = (self.microphone.save(audio),self.source,self.mode)
                raise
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

    def transcribe_file(self, staged, source):
        with self.lock:
            if self.closing or self.state!="idle":
                raise Problem("Chirp is busy.")
            self.job = Job()
            self.job.stage = "Preparing audio..."
            self.result = self.error = None
            self.source, self.mode = source, "transcription"
            self.state = "processing"
            try:
                Thread(target=self.process,args=(None,source,self.mode,"",None,staged)).start()
            except Exception:
                self.state = "idle"
                raise

    def retry(self):
        with self.lock:
            if self.state!="idle" or not self.failed or self.closing:
                raise Problem("No failed audio to retry.")
            path, self.source, self.mode = self.failed
            self.job = Job()
            self.state = "processing"
            Thread(target=self.process,args=(None,self.source,self.mode,"",path)).start()

    def process(self, audio, source, mode, keyword="", path=None, staged=None):

        result = None
        error = None

        token = current.set(self.job)
        audio_path = None
        try:
            if staged is not None:
                from .audio_import import normalized
                audio_path = normalized(staged,self.job)
            else:
                audio_path = path or self.microphone.save(audio)

            result = pipeline(
                audio_path,
                source=source,
                mode=mode,
                keyword=keyword
            )

            if staged is not None and not result:
                error = "No speech detected in this recording."
            if path:
                self.failed = None
        except Exception as exc:
            error = str(exc) if isinstance(exc,Problem) else "Processing failed. Check AI Models and retry."
            if audio_path and staged is None and mode!="recording":
                self.failed = (audio_path,source,mode)
        finally:
            if staged is not None:
                try:
                    if audio_path:
                        audio_path.unlink(missing_ok=True)
                    staged.unlink(missing_ok=True)
                except OSError:
                    self.job.notice += "Temporary audio could not be removed."
            current.reset(token)
            if self.job:
                self.job.done = True
                self.job.error = error or ""
            with self.lock:
                self.result = result
                self.error = error
                self.state = "idle"

    def get_status(self):

        with self.lock:
            return {
                "state": self.state,
                "progress": self.job.status() if self.job else None,
                "retry": bool(self.failed),
                "source": self.source,
                "mode": self.mode,
                "keyword": self.keyword,
                "keyword_warning": self.keyword_warning,
                "result": self.result,
                "error": self.error
            }
