from time import time
import time
import matplotlib.pyplot as plt
import sounddevice as sd
import numpy as np
from scipy.io.wavfile import write


def record_audio():
    sample_rate = 16000
    duration = 10

    print("Get ready...")
    time.sleep(2)

    print("Speak now")
    audio = sd.rec(
        int(duration * sample_rate),
        samplerate=sample_rate,
        channels=1,
        dtype=float
    )

    sd.wait()
    print("Recording complete")

    write("my_voice.wav", sample_rate, audio)
    print("Audio saved")

    return "my_voice.wav"
