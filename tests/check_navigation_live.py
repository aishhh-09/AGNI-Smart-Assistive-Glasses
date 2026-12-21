"""Live test of Function A: camera -> YOLO -> navigation message -> speech.

Part 1 (first 15 s): hold ONE object still in the middle of the view.
Part 2 (rest): move it around, then fill the view with it.
Runs for 40 seconds.
"""
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "integration"))

import config
sys.path.insert(0, str(config.VLM_DIR))
from text_to_speech import SpeechOutput
from module_manager import CameraReader, NavigationWorker, NavigationSmoother
from output_manager import OutputManager

manager = OutputManager(SpeechOutput())
last_message = None
results_count = 0


smoother = NavigationSmoother()


def on_navigation(output):
    global last_message, results_count
    results_count += 1
    message = smoother.update(output)
    if message != last_message:
        print(f"{time.strftime('%H:%M:%S')} ANNOUNCE: {message}")
        last_message = message
    if message:
        manager.say(message, config.PRIORITY_OBSTACLE,
                    repeat_seconds=config.NAVIGATION_REPEAT_SECONDS,
                    topic="navigation")


camera = CameraReader()
worker = NavigationWorker(camera, on_navigation, print)
if camera.start() and worker.start():
    print("Running for 40 seconds. Hold ONE object still in the middle for 15 s...")
    time.sleep(40)
    print(f"Navigation results: {results_count} in 40 s")
worker.stop()
camera.stop()
manager.stop()
print("Done.")