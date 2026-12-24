import sounddevice as sd
import numpy as np
from scipy.io.wavfile import write
import tempfile
from pathlib import Path


class AudioRecorder:
    def __init__(self):
        self.sample_rate = 16000
        self.channels = 1
        self.chunks = []
        self.stream = None
        self.is_recording = False
        self.listener = None

    def callback(self, indata, frames, time, status):
        if status:
            print(status)

        chunk = indata.copy()
        self.chunks.append(chunk)
        listener = self.listener
        if listener is not None:
            listener.feed(chunk)

    def start(self):
        if self.is_recording:
            return

        self.chunks = []

        self.stream = sd.InputStream(
            samplerate=self.sample_rate,
            channels=self.channels,
            dtype="float32",
            callback=self.callback
        )

        self.stream.start()
        self.is_recording = True

        print("Recording started...")

    def stop(self):
        if not self.is_recording:
            return None

        self.stream.stop()
        self.stream.close()

        self.stream = None
        self.is_recording = False

        if not self.chunks:
            return None

        audio = np.concatenate(self.chunks, axis=0)
        self.chunks = []

        print("Recording stopped.")
        print("Audio shape:", audio.shape)

        return audio

    def save(self, audio):
        with tempfile.NamedTemporaryFile(
            suffix=".wav",
            prefix="chirp_",
            delete=False
        ) as temp:
            audio_path = Path(temp.name)

        try:
            audio = np.clip(audio, -1.0, 1.0)
            audio = (audio * 32767).astype(np.int16)

            write(audio_path, self.sample_rate, audio)

        except Exception:
            audio_path.unlink(missing_ok=True)
            raise

        return audio_path
