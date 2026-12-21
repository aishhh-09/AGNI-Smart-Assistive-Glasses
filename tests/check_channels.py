"""Shows how loud each channel of one microphone device is.

Usage:  python tests\check_channels.py DEVICE [CHANNELS] [RATE]
Play a loud siren from your phone while it records (about 5 seconds).
"""
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "audio_vlm" / "audio"))

from microphone import Microphone, MicrophoneError
from sound_direction import channel_difference

device = int(sys.argv[1])
channels = int(sys.argv[2]) if len(sys.argv) > 2 else 2
rate = int(sys.argv[3]) if len(sys.argv) > 3 else 48000

mic = Microphone(sample_rate=rate, channels=channels, device=device)
print(f"Device {device}, {channels} channels, {rate} Hz.")
print("Recording about 5 seconds. Keep the siren playing loudly now...")
try:
    audio = mic.record(duration=4.0)
except MicrophoneError as error:
    sys.exit(f"MICROPHONE ERROR: {error}")

audio = audio.reshape(len(audio), -1)
for number in range(audio.shape[1]):
    channel = audio[:, number]
    print(f"channel {number}: peak {np.max(np.abs(channel)):.4f}   "
          f"rms {np.sqrt(np.mean(channel ** 2)):.5f}")

if audio.shape[1] >= 2:
    print(f"difference between channel 0 and 1: "
          f"{channel_difference(audio[:, :2]):.3f}  (below 0.05 = copies of each other)")