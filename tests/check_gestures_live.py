"""Live test of Function C: camera -> gesture -> text -> speech.

Show these to the camera, one at a time, holding each for about 2 seconds:
  open palm in the lower half of the picture = Hello
  open palm held high (middle knuckle in the top half) = I need help
  thumbs up = Yes, thumbs down = No, closed fist with thumb tucked = Stop
Runs for 40 seconds. There is no video window.
"""
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "integration"))

import config
sys.path.insert(0, str(config.VLM_DIR))
from text_to_speech import SpeechOutput
from module_manager import CameraReader, GestureWorker
from output_manager import OutputManager

manager = OutputManager(SpeechOutput())


def on_gesture(output):
    spoken = manager.say(output["translated_text"], config.PRIORITY_GESTURE,
                         repeat_seconds=config.GESTURE_REPEAT_SECONDS,
                         topic="gesture")
    if spoken:
        print(f"{time.strftime('%H:%M:%S')} GESTURE: {output['gesture_name']} "
              f"-> '{output['translated_text']}' (confidence {output['confidence']})")


camera = CameraReader()
worker = GestureWorker(camera, on_gesture, print)
if camera.start() and worker.start():
    print("Running for 40 seconds. Show a gesture to the camera...")
    time.sleep(40)
worker.stop()
camera.stop()
manager.stop()
print("Done.")