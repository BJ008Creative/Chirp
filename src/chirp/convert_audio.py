from scipy.io import wavfile
import numpy as np
from pathlib import Path

audio_path = Path(__file__).with_name("my_voice.wav")

sample_rate, audio = wavfile.read(audio_path)

# Convert float audio (-1 to 1) into 16-bit integer audio
audio_int16 = np.clip(audio, -1, 1)
audio_int16 = (audio_int16 * 32767).astype(np.int16)

wavfile.write("playback.wav", sample_rate, audio_int16)

print("Converted to 16-bit PCM!")
