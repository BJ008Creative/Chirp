"""Capture the default output monitor through PulseAudio or pipewire-pulse."""
import subprocess
import tempfile

import numpy as np


class SystemAudioRecorder:
    def __init__(self):
        self.process = None
        self.buffer = None

    @property
    def is_recording(self):
        return self.process is not None

    def start(self):
        if self.is_recording:
            return
        sink = subprocess.check_output(
            ["pactl", "get-default-sink"], text=True, timeout=4
        ).strip()
        if not sink:
            raise RuntimeError("No default output device")
        self.buffer = tempfile.TemporaryFile()
        try:
            self.process = subprocess.Popen(
                ["parec", "--device=" + sink + ".monitor", "--raw",
                 "--format=s16le", "--channels=1", "--rate=16000"],
                stdout=self.buffer, stdin=subprocess.DEVNULL,
            )
            try:
                self.process.wait(timeout=0.3)
            except subprocess.TimeoutExpired:
                return
            raise RuntimeError("Cannot capture the default output monitor")
        except Exception:
            self.close()
            raise

    def _finish(self):
        if self.process is not None:
            self.process.terminate()
            try:
                self.process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()
            self.process = None

    def stop(self):
        if not self.is_recording:
            return None
        try:
            self._finish()
            self.buffer.seek(0)
            samples = np.fromfile(self.buffer, dtype="<i2")
            return samples.astype(np.float32) / 32768 if samples.size else None
        finally:
            self.close()

    def close(self):
        self._finish()
        if self.buffer is not None:
            self.buffer.close()
            self.buffer = None
