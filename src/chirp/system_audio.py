import pyaudiowpatch as pyaudio
import numpy as np
from scipy.signal import resample_poly
from math import gcd
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from datetime import datetime
from time import sleep
from .config import CONFIG_DIR

# WASAPI setup and teardown must share an owning thread across API calls.
_audio_thread = ThreadPoolExecutor(max_workers=1, thread_name_prefix="chirp-wasapi")


def log_failure(stage, error):
    with suppress(OSError):
        folder = CONFIG_DIR / "logs"
        folder.mkdir(parents=True, exist_ok=True)
        with (folder / "audio.log").open("a", encoding="utf-8") as log:
            log.write(f"{datetime.now().isoformat()} {stage}: {type(error).__name__} {str(error)[:300]}\n")



class SystemAudioRecorder:
    def __init__(self):
        self.p = None
        self.stream = None
        self.chunks = []
        self.is_recording = False
        self.sample_rate = None
        self.channels = None

    def callback(self, in_data, frame_count, time_info, status):
        self.chunks.append(in_data)

        return (None, pyaudio.paContinue)

    def start(self):
        if self.is_recording:
            return

        _audio_thread.submit(self._connect).result()

    def _release(self):
        stream, self.stream = self.stream, None
        host, self.p = self.p, None
        self.is_recording = False
        if stream is not None:
            with suppress(Exception):
                stream.close()
        if host is not None:
            with suppress(Exception):
                host.terminate()

    def _connect(self):
        for attempt in range(2):
            try:
                self.p = pyaudio.PyAudio()
                device = self.p.get_default_wasapi_loopback()
                self._open(device)
                return
            except Exception as exc:
                log_failure(f"start attempt {attempt+1}", exc)
                self._release()
                self.chunks = []
                if attempt == 0:
                    sleep(0.35)
                    continue
                reason = str(exc).strip()[:160] or type(exc).__name__
                raise RuntimeError(
                    f"Windows loopback failed twice ({reason}). "
                    "Select an active output in Windows Sound settings, play audio and retry."
                ) from exc

    def _open(self, device):
        self.sample_rate = int(device["defaultSampleRate"])
        self.channels = int(device["maxInputChannels"])
        self.chunks = []

        self.stream = self.p.open(
            format=pyaudio.paInt16,
            channels=self.channels,
            rate=self.sample_rate,
            input=True,
            input_device_index=device["index"],
            frames_per_buffer=1024,
            stream_callback=self.callback,
            start=False
        )

        self.stream.start_stream()
        self.is_recording = True

        print("Capturing system audio...")
        print("Device:", device["name"])

    def stop(self):
        if not self.is_recording:
            return None

        _audio_thread.submit(self._finish).result()

        if not self.chunks:
            return None

        audio = np.frombuffer(
            b"".join(self.chunks),
            dtype=np.int16
        )

        self.chunks = []

        audio = audio.astype(np.float32) / 32768.0

        audio = audio.reshape(-1, self.channels)
        audio = audio.mean(axis=1)

        target_rate = 16000
        divisor = gcd(self.sample_rate, target_rate)

        audio = resample_poly(
            audio,
            target_rate // divisor,
            self.sample_rate // divisor
        )

        print("System audio recording stopped.")

        return audio

    def _finish(self):
        try:
            self.stream.stop_stream()
        except Exception as exc:
            log_failure("stop", exc)
            if not self.chunks:
                raise RuntimeError("Playback device disconnected before any audio was captured.") from exc
        finally:
            self._release()

    def close(self):
        if self.is_recording:
            self.stop()


if __name__ == "__main__":
    from chirp.recorder import AudioRecorder
    from chirp.main import pipeline

    recorder = SystemAudioRecorder()

    try:
        input("Press Enter to start capturing system audio...")
        recorder.start()

        input("Press Enter to stop...")
        audio = recorder.stop()

        if audio is not None:
            audio_path = AudioRecorder().save(audio)
            pipeline(
                audio_path,
                source="system_audio",
                mode="transcription"
            )

    finally:
        recorder.close()
