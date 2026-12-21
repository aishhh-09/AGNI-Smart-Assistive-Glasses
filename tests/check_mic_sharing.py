"""Runs the sound listener and the wake word together for 60 seconds."""
import json
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "audio_vlm" / "audio"))
sys.path.insert(0, str(ROOT / "audio_vlm" / "vlm"))

from sound_detection import AudioProcessor
from wake_word import create_agni_detector, WakeWordError

DEVICE = 1          # your microphone device number
TEST_SECONDS = 60


def listen_for_sounds(processor):
    try:
        for event in processor.listen(duration=TEST_SECONDS):
            print(time.strftime("%H:%M:%S"), "SOUND:", json.dumps(event))
    except Exception as error:
        print("SOUND LISTENER STOPPED:", type(error).__name__, error)


print("Loading models...")
processor = AudioProcessor(device=DEVICE, mic_rate=48000, mic_channels=1)
detector = create_agni_detector()

with processor:
    thread = threading.Thread(target=listen_for_sounds, args=(processor,))
    thread.start()
    print(f"Running for {TEST_SECONDS} s. Say 'Hey UG-nee' a few times "
          "and play a siren or horn once or twice.")
    started = time.monotonic()
    try:
        while time.monotonic() - started < TEST_SECONDS:
            remaining = TEST_SECONDS - (time.monotonic() - started)
            result = detector.wait_for_wake_word(timeout=remaining)
            if result:
                print(time.strftime("%H:%M:%S"), "WAKE WORD:", result)
    except WakeWordError as error:
        print("WAKE WORD ERROR:", error)
    thread.join()
print("Done.")