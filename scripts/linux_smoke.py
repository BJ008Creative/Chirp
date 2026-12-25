"""Run on a disposable Ubuntu runner with a PulseAudio null sink."""
import subprocess
import time

import numpy as np
from chirp.system_audio import SystemAudioRecorder


recorder = SystemAudioRecorder()
try:
    recorder.start()
    tone = 12000 * np.sin(2 * np.pi * 440 * np.arange(32000) / 16000)
    subprocess.run(["pacat", "--playback", "--raw", "--format=s16le",
                    "--rate=16000", "--channels=1"], input=tone.astype("<i2").tobytes(),
                   check=True, timeout=15)
    time.sleep(.5)
    captured = recorder.stop()
    assert captured is not None and len(captured) > 16000
    assert np.max(np.abs(captured)) > .05
    peak = np.argmax(np.abs(np.fft.rfft(captured))) * 16000 / len(captured)
    assert abs(peak - 440) < 2, peak
    print("Monitor captured", peak, "Hz")
finally:
    recorder.close()
