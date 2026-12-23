import pyaudiowpatch as pyaudio
import numpy as np
from scipy.signal import resample_poly
from math import gcd


class SystemAudioRecorder:
    def __init__(self):
        self.p = pyaudio.PyAudio()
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

        device = self.p.get_default_wasapi_loopback()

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

        self.stream.stop_stream()
        self.stream.close()

        self.stream = None
        self.is_recording = False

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

    def close(self):
        if self.is_recording:
            self.stop()

        self.p.terminate()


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
