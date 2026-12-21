"""Tests the output manager with fake speakers (no camera or microphone)."""
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "integration"))

import config
from output_manager import OutputManager


class FakeSpeaker:
    """Pretends to speak: prints the text and takes 2 seconds."""
    def speak(self, text, language="en", rate=0):
        print(f"   SPEAKING: {text}")
        time.sleep(2)
        return {"ok": True, "voice": "fake", "voice_found": True, "error": None}


class BrokenSpeaker:
    def speak(self, text, language="en", rate=0):
        raise RuntimeError("the speech engine is broken")


def sound(sound_type, direction, priority):
    return {"sound_detected": True, "sound_type": sound_type,
            "direction": direction, "confidence": 0.9, "priority": priority}


manager = OutputManager(FakeSpeaker())

print("Test 1: a description is being spoken when a gesture and an obstacle warning arrive")
manager.say("A table is ahead and a chair is on your left.", config.PRIORITY_DESCRIPTION)
time.sleep(0.5)
manager.say("I need help", config.PRIORITY_GESTURE)
manager.say("Obstacle ahead. Move slightly left.", config.PRIORITY_OBSTACLE)
time.sleep(7)

print("\nTest 2: the same warning sent three times (repeat limit "
      f"{config.NAVIGATION_REPEAT_SECONDS} s)")
for _ in range(3):
    sent = manager.say("Obstacle on both sides. Please stop.", config.PRIORITY_OBSTACLE,
                       repeat_seconds=config.NAVIGATION_REPEAT_SECONDS)
    print("   accepted" if sent else "   skipped (repeat)")
time.sleep(3)

print("\nTest 3: sound events and vibration")
for event in [sound("vehicle_horn", "left", "high"),
              sound("siren", "right", "high"),
              sound("siren", "unknown", "high"),
              sound("doorbell", "front_or_back", "medium"),
              sound("human_speech", "left", "low"),
              {"sound_detected": False},
              "not an event"]:
    manager.vibrate_for_sound(event)
manager.stop()

print("\nTest 4: a broken speaker must not crash the manager")
broken = OutputManager(BrokenSpeaker())
broken.say("Hello", config.PRIORITY_GESTURE)
time.sleep(1)
broken.stop()

print("\nTest 5: three navigation messages pile up while a description is speaking")
fresh = OutputManager(FakeSpeaker())
fresh.say("A long description.", config.PRIORITY_DESCRIPTION)
time.sleep(0.5)
for text in ("Obstacle ahead. Move slightly left.",
             "Obstacle ahead. Move slightly right.",
             "Obstacle on both sides. Please stop."):
    fresh.say(text, config.PRIORITY_OBSTACLE, topic="navigation")
time.sleep(5)
fresh.stop()
print("\nDone.")
