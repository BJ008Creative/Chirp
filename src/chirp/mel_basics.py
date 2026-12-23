import librosa
import librosa.display
import numpy as np
import matplotlib.pyplot as plt
from pathlib import Path
audio_path = Path(__file__).with_name("my_voice.wav")
audio, sample_rate = librosa.load(audio_path, sr=16000)
print(sample_rate)
print(audio.shape)
mel_spectrogram = librosa.feature.melspectrogram(
    y=audio,
    sr=sample_rate,
    n_fft=400,
    hop_length=160,
    n_mels=80,
    power=2
)
log_mel = librosa.power_to_db(
    mel_spectrogram,
    ref=np.max
)
plt.figure(figsize=(12, 5))

librosa.display.specshow(
    log_mel,
    sr=sample_rate,
    hop_length=160,
    x_axis="time",
    y_axis="mel"
)

plt.colorbar(format="%+2.0f dB")
plt.title("Log-Mel Spectrogram")
plt.tight_layout()
plt.show()
