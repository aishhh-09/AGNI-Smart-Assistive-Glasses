"""AGNI integration settings. Change values here, not inside the other files.

Never put API keys in this file. The Gemini key is read from the
GEMINI_API_KEY environment variable (set in the terminal).
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VISION_DIR = ROOT / "vision_gesture"
AUDIO_DIR = ROOT / "audio_vlm" / "audio"
VLM_DIR = ROOT / "audio_vlm" / "vlm"

# --- Operating modes: turn each one on (True) or off (False) ---
# Combine them freely. You can also choose on the command line:
#   python integration\main.py --modes visual,hearing
MODE_VISUAL = True      # camera, navigation, "Hey AGNI" scene description, voice
MODE_HEARING = True     # environmental sounds -> vibration
MODE_SPEECH = True      # gestures and signs -> text -> speech

# "en", "hi" or "hinglish": used for questions, answers and speech
LANGUAGE = "en"

# --- Microphone (numbers from YOUR laptop, from the device list) ---
SOUND_DEVICE = 1
SOUND_RATE = 48000
SOUND_CHANNELS = 1      # 1 = no direction; 2 = left/right if it works
SWAP_CHANNELS = False

# --- Camera ---
CAMERA_INDEX = 0

# --- Output priorities: lower number = more urgent ---
PRIORITY_OBSTACLE = 1
PRIORITY_SOUND = 2
PRIORITY_GESTURE = 3
PRIORITY_DESCRIPTION = 4
PRIORITY_ROUTINE = 5

# --- Repeat control, in seconds (starting guesses, not tuned) ---
NAVIGATION_REPEAT_SECONDS = 4
GESTURE_REPEAT_SECONDS = 3
PROBLEM_REPEAT_SECONDS = 30     # how often the same error may be spoken

# Detected objects with these names are NOT treated as obstacles. They are
# removed before Student 1's hazard rules run. Use () to count everything.
IGNORED_OBJECTS = ("person",)

# Smoothing of navigation messages (starting guesses, not tuned)
NAVIGATION_WINDOW_SECONDS = 0.7     # look at results from this far back
NAVIGATION_MIN_SHARE = 0.5          # share of those results that must show an obstacle

# Which sound priorities make the motors vibrate (low = ordinary speech)
VIBRATE_PRIORITIES = ("high", "medium")

# AGNI's own beeps are heard by the microphone and were detected as "alarm" and
# "doorbell". Sound events of these types are ignored for a short time after a beep.
BEEP_MUTE_TYPES = ("alarm", "doorbell")
BEEP_MUTE_SECONDS = 3.0

# --- "Hey AGNI" question and answer ---
WAKE_THRESHOLD = 0.5            # Student 2's default
WAKE_LISTEN_SECONDS = 30        # each listening round (see docs: 1 s blind spot per round)
WHISPER_MODEL = "small"         # Student 2's default

# --- Sign recording (keypress trigger) ---
SIGN_KEY = "s"
QUIT_KEY = "q"
SIGN_READY_SECONDS = 2
SIGN_RECORD_SECONDS = 5         # you can change this to 8


if __name__ == "__main__":
    for name, value in sorted(globals().items()):
        if name.isupper():
            print(f"{name} = {value}")

# While AGNI listens to a question, these kinds of messages are held back so its own
# voice is not recorded as part of the question. Obstacle alerts are never held back.
QUIET_PRIORITIES = (PRIORITY_GESTURE, PRIORITY_ROUTINE)
WAIT_SILENCE_SECONDS = 4       # how long to wait for a sentence to finish before listening
INTERRUPT_PRIORITY = PRIORITY_OBSTACLE   # an obstacle alert may cut off a lower-priority sentence

# Vibration hardware (stage 1). None = no hardware, vibration is only printed.
# Set it to the ESP32's port, for example "COM5", or use  --vibration-port COM5
VIBRATION_PORT = None
VIBRATION_BAUD = 115200

# Navigation vibration: the motor on the side you should move toward buzzes.
# "left" -> left motor, "right" -> right motor, "stop" -> both motors.
# The pattern differs from the sound patterns so the wearer can tell them apart.
VIBRATE_NAVIGATION = True
NAVIGATION_VIBRATION_PATTERNS_MS = {
    "side": [100, 80, 100],     # two quick pulses
    "stop": [700],              # one long buzz
}
NAVIGATION_VIBRATION_REPEAT_SECONDS = 2.0   # same direction at most this often