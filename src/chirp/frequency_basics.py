import numpy as np
import matplotlib.pyplot as plt

sample_rate = 16000
duration = 1

time = np.arange(0, duration, 1/sample_rate)

frequency = 440

signal = np.sin(2 * np.pi * frequency * time)

plt.plot(time[:200], signal[:200])
plt.xlabel("Time")
plt.ylabel("Amplitude")
plt.title("440 Hz Sine Wave")
plt.show()

fft_result = np.fft.rfft(signal)

frequencies = np.fft.rfftfreq(
    len(signal),
    d=1/sample_rate
)

magnitude = np.abs(fft_result)

plt.plot(frequencies, magnitude)
plt.xlabel("Frequency (Hz)")
plt.ylabel("Magnitude")
plt.title("Frequency Spectrum")
plt.xlim(0, 1000)
plt.show()
