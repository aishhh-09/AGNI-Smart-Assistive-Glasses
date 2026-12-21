"""Live test of Function D: sound -> event -> vibration command (simulated)."""
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "integration"))

from module_manager import AudioWorker
from output_manager import OutputManager


class DummySpeaker:
    """This test needs no speech."""
    def speak(self, text, language="en", rate=0):
        return {"ok": True, "voice": None, "voice_found": True, "error": None}


manager = OutputManager(DummySpeaker())


def on_sound(event):
    print(time.strftime("%H:%M:%S"), "SOUND:", event.get("sound_type"),
          event.get("direction"), event.get("priority"))
    manager.vibrate_for_sound(event)


worker = AudioWorker(on_sound, print)
if worker.start():
    print("Running for 40 seconds. Play a siren, a car horn, a doorbell clip, and talk.")
    time.sleep(40)
worker.stop()
manager.stop()
print("Done.")