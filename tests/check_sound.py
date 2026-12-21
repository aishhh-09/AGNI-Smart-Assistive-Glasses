"""Tries Student 2's AudioProcessor on one microphone device.

Usage:  python tests\check_sound.py DEVICE_NUMBER [CHANNELS]
Play a siren or car horn from a phone placed next to the laptop.
"""
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "audio_vlm" / "audio"))

from sound_detection import AudioProcessor
from microphone import MicrophoneError

device = int(sys.argv[1]) if len(sys.argv) > 1 else None
channels = int(sys.argv[2]) if len(sys.argv) > 2 else 2

print(f"Device {device}, {channels} channel(s). Loading the sound model...")
try:
    processor = AudioProcessor(device=device, mic_rate=48000,
                               mic_channels=channels, swap_channels=False)
    with processor:
        print("Stay quiet for about 4 seconds (calibrating)...")
        print("Silence level:", processor.calibrate())
        print("Listening for 40 seconds. Play a siren or car horn now...")
        for event in processor.listen(duration=40):
            print(time.strftime("%H:%M:%S"), json.dumps(event),
                  "| direction check:", processor.last_direction_reason)
    print("Done.")
except MicrophoneError as error:
    print("MICROPHONE ERROR:", error)
except KeyboardInterrupt:
    print("Stopped.")
except Exception as error:
    print("ERROR:", type(error).__name__, error)