"""Offline system tests: fake camera, microphone and models. Nothing is spoken.

Run:  python tests\\test_system_offline.py
Covers: the "Hey AGNI" question flow, internet/VLM failure, camera failure,
microphone failure, sign recording, several events at once, and the
controller starting with parts missing. Each check prints PASS or FAIL.
"""
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "integration"))

import config
import main as controller_module
from module_manager import AssistantWorker, SignWorker
from output_manager import OutputManager

results = []


def check(name, condition, detail=""):
    results.append(bool(condition))
    print(f"{'PASS' if condition else 'FAIL'}  {name}" + (f"   [{detail}]" if detail else ""))


class FakeCamera:
    def __init__(self, working=True):
        self.working = working
        self.failed = not working
        self.number = 0

    def get_frame(self, max_age=1.0):
        return "FRAME" if self.working else None

    def get_latest(self, max_age=1.0):
        if not self.working:
            return None, None
        self.number += 1
        time.sleep(0.01)
        return self.number, "FRAME"


class FakeDetector:
    def wait_for_wake_word(self, timeout=None):
        time.sleep(0.05)
        return None


class FakeRecognizer:
    def __init__(self, text="What is in front of me?"):
        self.text, self.language = text, None

    def transcribe(self, audio, language=None):
        self.language = language
        return {"text": self.text, "language": language, "language_probability": 1.0}


class FakeVLM:
    def __init__(self, ok=True):
        self.ok, self.frame, self.question = ok, None, None

    def describe_scene(self, image, question, language="en"):
        self.frame, self.question = image, question
        if self.ok:
            return {"ok": True, "description": "A table is ahead.", "language": language,
                    "model": "fake", "latency_sec": 0.1, "error": None}
        return {"ok": False, "description": None, "language": language,
                "model": "fake", "latency_sec": 0.1, "error": "no internet"}


def assistant(camera=None, audio="AUDIO", recognizer=None, vlm=None, language="en"):
    said, problems = [], []

    def record_question():
        if isinstance(audio, Exception):
            raise audio
        return audio

    parts = {"detector": FakeDetector(), "recognizer": recognizer or FakeRecognizer(),
             "vlm": vlm or FakeVLM(), "record_question": record_question}
    worker = AssistantWorker(camera or FakeCamera(), said.append, language,
                             problems.append, parts=parts)
    worker.handle_question()
    return worker, said, problems


print("--- Function B: Hey AGNI -> question -> frame -> VLM -> speech ---")
vlm = FakeVLM()
recognizer = FakeRecognizer()
worker, said, problems = assistant(vlm=vlm, recognizer=recognizer)
check("B1 the description is spoken", said == ["One moment.", "A table is ahead."], said)
check("B2 the camera frame and the question reach the VLM",
      vlm.frame == "FRAME" and vlm.question == "What is in front of me?")

worker, said, problems = assistant(language="hi", recognizer=(r := FakeRecognizer("मेरे सामने क्या है?")))
check("B3 Hindi: Whisper is told 'hi'", r.language == "hi", r.language)
worker, said, problems = assistant(language="hinglish", recognizer=(r := FakeRecognizer()))
check("B4 Hinglish: Whisper is told 'hi'", r.language == "hi", r.language)

worker, said, problems = assistant(vlm=FakeVLM(ok=False))
check("B5 internet/VLM failure: a clear spoken message",
      any("internet" in text for text in said), said)
worker, said, problems = assistant(camera=FakeCamera(working=False))
check("B6 camera failure: the user is told", any("camera" in text for text in said), said)
worker, said, problems = assistant(audio=RuntimeError("no microphone"))
check("B7 microphone failure is reported, not a crash", len(problems) == 1, problems)
worker, said, problems = assistant(audio=None)
check("B8 nobody spoke", said == ["I did not hear a question."], said)
worker, said, problems = assistant(recognizer=FakeRecognizer("   "))
check("B9 empty transcript", said == ["I could not understand the question."], said)

print("\n--- An unexpected error must not end Hey AGNI ---")


class WakeTwice:
    """Hears the wake word on the first two calls, then nothing."""
    def __init__(self):
        self.calls = 0

    def wait_for_wake_word(self, timeout=None):
        self.calls += 1
        time.sleep(0.05)
        return {"wake_word": "hey_agni", "score": 0.9} if self.calls <= 2 else None


class ExplodingVLM:
    def describe_scene(self, image, question, language="en"):
        raise RuntimeError("unexpected failure inside the VLM")


crash_problems = []
crash_parts = {"detector": WakeTwice(), "recognizer": FakeRecognizer(),
               "vlm": ExplodingVLM(), "record_question": lambda: "AUDIO"}
crash_worker = AssistantWorker(FakeCamera(), lambda text: None, "en",
                               crash_problems.append, parts=crash_parts)
crash_worker.start()
time.sleep(2.5)
crash_worker.stop()
check("J1 an error is reported and the next question is still handled",
      len(crash_problems) == 2, crash_problems)

print("\n--- Function C: sign recording by keypress ---")
import module_manager as _mm


def slow_beep(*args, **kwargs):
    """Real beeps block for 0.15 to 0.2 s on Windows. Copy that here."""
    _mm.mark_beep()
    time.sleep(0.2)


_mm.beep = slow_beep
paused_during = []


class FakeGestureWorker:
    paused = threading.Event()


gesture = FakeGestureWorker()
outputs, said = [], []


def fake_detect(detector, frame, timestamp):
    paused_during.append(gesture.paused.is_set())
    return [{"x": 1}]


sign_parts = {"detector": None, "detect_hands": fake_detect, "model": "M",
              "predict_sign": lambda model, sequence: {
                  "gesture_detected": True, "gesture_name": "Hello",
                  "translated_text": "Hello", "confidence": 0.9, "frames": len(sequence)}}
signer = SignWorker(FakeCamera(), outputs.append, said.append, print,
                    gesture_worker=gesture, ready_seconds=0.1, record_seconds=0.3,
                    parts=sign_parts)
def wait_for(worker, seconds=6):
    """Wait until a sign recording has finished (beeps can take a while on Windows)."""
    end = time.monotonic() + seconds
    time.sleep(0.2)
    while worker._busy.is_set() and time.monotonic() < end:
        time.sleep(0.05)
    time.sleep(0.3)


check("C1 a recording starts", signer.request())
check("C2 a second request while recording is refused", not signer.request())
wait_for(signer)
check("C3 the sign text is passed on", len(outputs) == 1 and outputs[0]["translated_text"] == "Hello", outputs)
check("C4 frames were recorded", outputs and outputs[0]["frames"] > 3)
check("C5 gestures were paused during recording and resumed after",
      all(paused_during) and not gesture.paused.is_set())

outputs, said = [], []
sign_parts["predict_sign"] = lambda model, sequence: {
    "gesture_detected": False, "gesture_name": None, "translated_text": "", "confidence": 0.1}
signer = SignWorker(FakeCamera(), outputs.append, said.append, print,
                    ready_seconds=0.05, record_seconds=0.2, parts=sign_parts)
signer.request()
wait_for(signer)
check("C6 an unrecognised sign says so", said == ["I am not sure what sign that was."] and not outputs, said)

print("\n--- Function E / scenario 11: many events at once ---")
spoken = []


class RecordingSpeaker:
    def speak(self, text, language="en", rate=0):
        spoken.append(text)
        time.sleep(0.3)
        return {"ok": True, "voice": "fake", "voice_found": True, "error": None}


manager = OutputManager(RecordingSpeaker())
manager.say("Scene description that is long.", config.PRIORITY_DESCRIPTION, topic="description")
time.sleep(0.1)
manager.say("I need help", config.PRIORITY_GESTURE, topic="gesture")
manager.say("Obstacle ahead. Move slightly left.", config.PRIORITY_OBSTACLE, topic="navigation")
horn = {"sound_detected": True, "sound_type": "vehicle_horn", "direction": "left",
        "confidence": 0.9, "priority": "high"}
command = manager.vibrate_for_sound(horn)
time.sleep(1.2)
manager.stop()
check("E1 vibration is immediate (not queued behind speech)", command and command["left"] and not command["right"])
check("E2 order: started sentence, then obstacle, then gesture",
      spoken == ["Scene description that is long.", "Obstacle ahead. Move slightly left.",
                 "I need help"], spoken)

print("\n--- Last messages are not lost when startup fails ---")
heard = []


class SlowSpeaker:
    def speak(self, text, language="en", rate=0):
        heard.append(text)
        time.sleep(0.3)
        return {"ok": True, "voice": "fake", "voice_found": True, "error": None}


last = OutputManager(SlowSpeaker())
last.say("The camera is not available.", config.PRIORITY_DESCRIPTION)
time.sleep(0.05)
last.say("AGNI could not start. Nothing is available.", config.PRIORITY_ROUTINE)
finished = last.drain(timeout=5)
last.stop()
check("I1 drain() lets both messages be spoken before closing",
      finished and len(heard) == 2, heard)

print("\n--- Ignored objects (people are not obstacles) ---")
from module_manager import drop_ignored
seen = [{"name": "person", "bbox": [0, 0, 5, 5]}, {"name": "chair", "bbox": [1, 1, 6, 6]}]
check("G1 a person is removed, a chair stays",
      [item["name"] for item in drop_ignored(seen)] == ["chair"])
check("G2 an empty ignore list keeps everything", len(drop_ignored(seen, ())) == 2)

print("\n--- AGNI's own beeps must not trigger alarms ---")
import module_manager


class QuietSpeaker:
    def speak(self, text, language="en", rate=0):
        return {"ok": True, "voice": "fake", "voice_found": True, "error": None}


def sound_event(kind):
    return {"sound_detected": True, "sound_type": kind, "direction": "unknown",
            "confidence": 0.8, "priority": "high"}


beep_test = controller_module.Controller(set(), "en", QuietSpeaker())
history = beep_test.manager.vibrator.history
module_manager._last_beep = -1e9        # forget the beeps of the sign tests above
beep_test.on_sound(sound_event("alarm"))
check("H1 an alarm with no beep before it vibrates", len(history) == 1)
module_manager.mark_beep()
beep_test.on_sound(sound_event("alarm"))
check("H2 an alarm right after a beep is ignored", len(history) == 1)
beep_test.on_sound(sound_event("vehicle_horn"))
check("H3 a horn right after a beep still vibrates", len(history) == 2)
module_manager._last_beep = time.monotonic() - 10
beep_test.on_sound(sound_event("alarm"))
check("H4 an alarm long after the beep vibrates again", len(history) == 3)
beep_test.manager.stop()

print("\n--- Controller: startup, missing parts, safe shutdown ---")


class SilentSpeaker:
    def __init__(self):
        self.said = []

    def speak(self, text, language="en", rate=0):
        self.said.append(text)
        return {"ok": True, "voice": "fake", "voice_found": True, "error": None}


speaker = SilentSpeaker()
controller = controller_module.Controller({"visual", "hearing", "speech"}, "en", speaker)
started = controller.start()      # on a machine without the libraries, parts fail
time.sleep(0.3)
controller.stop()
print(f"       started: {controller.started}   not available: {controller.failed}")
check("F1 the controller never crashes when parts are missing or fail",
      set(controller.started) | set(controller.failed) >= {"camera", "sounds"})
check("F2 the user is told what is not available",
      not controller.failed or any("not available" in text or "ready" in text
                                   for text in speaker.said), speaker.said)
check("F3 modes can be chosen",
      controller_module.chosen_modes("visual,hearing") == {"visual", "hearing"})

print("\n--- Own voice: nothing is spoken over a recorded question ---")
spoken = []


class OwnVoiceSpeaker:
    def speak(self, text, language="en", rate=0):
        spoken.append(text)
        time.sleep(0.3)
        return {"ok": True, "voice": "fake", "voice_found": True, "error": None}


manager = OutputManager(OwnVoiceSpeaker())
manager.say("Hello", config.PRIORITY_GESTURE, topic="gesture")
time.sleep(0.1)                                   # "Hello" is being spoken now
manager.say("Waiting gesture", config.PRIORITY_GESTURE, topic="gesture2")
manager.set_quiet(True)
silent = manager.wait_until_silent(2)
blocked = manager.say("Hello again", config.PRIORITY_GESTURE, topic="gesture")
urgent = manager.say("Obstacle ahead.", config.PRIORITY_OBSTACLE, topic="navigation")
time.sleep(0.6)
manager.set_quiet(False)
back = manager.say("Hello after", config.PRIORITY_GESTURE, topic="gesture")
time.sleep(0.6)
manager.stop()
check("K1 a sentence in progress finishes before listening", silent)
check("K2 gestures are held while listening, waiting ones dropped",
      not blocked and "Waiting gesture" not in spoken and "Hello again" not in spoken, spoken)
check("K3 obstacle alerts are still spoken while listening", urgent and "Obstacle ahead." in spoken, spoken)
check("K4 gestures speak again after the question", back and "Hello after" in spoken, spoken)

calls = []
worker = AssistantWorker(FakeCamera(), lambda text: None, "en", lambda m: None,
                         parts={"record_question": lambda: calls.append("record") or b"x",
                                "recognizer": type("R", (), {"transcribe": lambda self, a, language=None: {"text": ""}})(),
                                "vlm": None, "detector": None},
                         on_listening=lambda on: calls.append(on))
worker.handle_question()
check("K5 assistant switches listening on, records, then off", calls == [True, "record", False], calls)

print("\n--- Urgent alert cuts off a long description ---")
import threading as _threading
log = []


class StoppableSpeaker:
    def __init__(self):
        self._stop = _threading.Event()

    def stop(self):
        self._stop.set()

    def speak(self, text, language="en", rate=0):
        self._stop.clear()
        log.append("start " + text)
        stopped = self._stop.wait(2.0 if len(text) > 40 else 0.1)   # long sentences take 2 s unless stopped
        log.append(("stopped " if stopped else "done ") + text)
        if stopped:
            return {"ok": False, "voice": None, "voice_found": False, "error": "stopped", "stopped": True}
        return {"ok": True, "voice": "fake", "voice_found": True, "error": None}


manager = OutputManager(StoppableSpeaker())
manager.say("A long scene description sentence that goes on and on.", config.PRIORITY_DESCRIPTION, topic="description")
time.sleep(0.2)
began = time.monotonic()
manager.say("Obstacle ahead. Move slightly left.", config.PRIORITY_OBSTACLE, topic="navigation")
manager.drain(5)
took = time.monotonic() - began
manager.stop()
check("K6 obstacle alert interrupts a lower-priority sentence",
      "stopped A long scene description sentence that goes on and on." in log and "done Obstacle ahead. Move slightly left." in log, log)
check("K7 the alert is spoken quickly, not after the long sentence", took < 1.5, round(took, 2))

log.clear()
manager = OutputManager(StoppableSpeaker())
manager.say("Obstacle ahead. Move slightly right.", config.PRIORITY_OBSTACLE, topic="navigation")
time.sleep(0.2)
manager.say("Hello", config.PRIORITY_GESTURE, topic="gesture")
manager.say("Obstacle ahead. Stop.", config.PRIORITY_OBSTACLE, topic="navigation")
manager.drain(8)
manager.stop()
check("K8 an obstacle alert is never cut off by a gesture or another alert",
      "done Obstacle ahead. Move slightly right." in log or "stopped Obstacle ahead. Move slightly right." not in log, log)

print("\n--- Student 2 stop() patch: SpeechOutput.stop ends speech early ---")
import subprocess as _sp
for _folder in (ROOT / "audio_vlm" / "vlm", ROOT / "student2_patch"):
    _file = _folder / "text_to_speech.py"
    if _file.exists() and "def stop" in _file.read_text(encoding="utf-8"):
        sys.path.insert(0, str(_folder))
        break
import text_to_speech as _tts
_old_platform = sys.platform

_real_popen = _sp.Popen
sys.platform = "win32"


def _fake_popen(args, **kwargs):
    return _real_popen([sys.executable, "-c", "import time; time.sleep(5)"], stdout=_sp.PIPE, stderr=_sp.PIPE, text=True)


_sp.Popen = _fake_popen
speech = _tts.SpeechOutput()
_threading.Timer(0.3, speech.stop).start()
began = time.monotonic()
result = speech.speak("A very long sentence", "en")
took = time.monotonic() - began
_sp.Popen = _real_popen
sys.platform = _old_platform
check("K9 stop() ends speak() early with stopped=True",
      took < 2 and result.get("stopped") is True and result["ok"] is False, (round(took, 2), result))
check("K10 stop() with nothing speaking is harmless", _tts.SpeechOutput().stop() is None)

print("\n--- Stage 1: vibration hardware over USB (fake cable) ---")
from vibration_serial import SerialVibrator


class FakePort:
    def __init__(self, answers=True, fail_write=False):
        self.written = []
        self.answers = answers
        self.fail_write = fail_write
        self.closed = False
        self._pending = []

    def write(self, data):
        if self.fail_write:
            raise OSError("cable unplugged")
        self.written.append(data)
        if data == b"PING\n" and self.answers:
            self._pending.append(b"PONG\n")

    def readline(self):
        return self._pending.pop(0) if self._pending else b""

    def reset_input_buffer(self):
        pass

    def close(self):
        self.closed = True


class FakeSerialModule:
    def __init__(self, port):
        self.port = port

    def Serial(self, *args, **kwargs):
        return self.port


left_horn = {"left": True, "right": False, "pattern_ms": [400], "reason": "test"}
check("L1 command line format",
      SerialVibrator.make_line(left_horn) == "V 1 0 400\n"
      and SerialVibrator.make_line({"left": True, "right": True,
                                    "pattern_ms": [200, 100, 200, 100, 200], "reason": "x"})
      == "V 1 1 200 100 200 100 200\n")

port = FakePort()
vibrator = SerialVibrator("COM5", serial_module=FakeSerialModule(port), settle_seconds=0)
vibrator.send(left_horn)
check("L2 the cable is checked with PING, then the command is sent",
      port.written[0] == b"PING\n" and port.written[-1] == b"V 1 0 400\n", port.written)

try:
    SerialVibrator("COM5", serial_module=FakeSerialModule(FakePort(answers=False)),
                   settle_seconds=0, check_seconds=0.3)
    silent_ok = False
except RuntimeError:
    silent_ok = True
check("L3 no answer from the ESP32 is reported, not ignored", silent_ok)

broken_port = FakePort()
broken = SerialVibrator("COM5", serial_module=FakeSerialModule(broken_port), settle_seconds=0)
broken_port.fail_write = True
broken.send(left_horn)
broken.send(left_horn)
check("L4 an unplugged cable never crashes AGNI", broken.broken)

port = FakePort()
real_manager = OutputManager(OwnVoiceSpeaker(),
                             vibrator=SerialVibrator("COM5", serial_module=FakeSerialModule(port),
                                                     settle_seconds=0))
real_manager.vibrate_for_sound({"sound_detected": True, "sound_type": "vehicle_horn",
                                "direction": "left", "confidence": 0.9, "priority": "high"})
real_manager.stop()
check("L5 a horn on the left sends the left motor only through the output manager",
      port.written[-1] == b"V 1 0 200 100 200 100 600\n", port.written)

port = FakePort()
vibrator = SerialVibrator("COM5", serial_module=FakeSerialModule(port), settle_seconds=0)
vibrator.close()
check("L6 closing switches the motors off", port.written[-1] == b"STOP\n" and port.closed)
check("L7 no port means no hardware, vibration is only printed",
      controller_module.make_vibrator(None) is None)

print("\n--- Navigation vibration ---")


class RecordingVibrator:
    def __init__(self):
        self.history = []

    def send(self, command):
        self.history.append(command)


vib = RecordingVibrator()
nav = OutputManager(OwnVoiceSpeaker(), vibrator=vib)
left = nav.vibrate_for_navigation("left", now=100.0)
right = nav.vibrate_for_navigation("right", now=100.5)
stop = nav.vibrate_for_navigation("stop", now=101.0)
check("M1 left -> left motor only, right -> right only, stop -> both",
      left["left"] and not left["right"] and right["right"] and not right["left"]
      and stop["left"] and stop["right"])
check("M2 side = two quick pulses, stop = one long buzz",
      left["pattern_ms"] == [100, 80, 100] and stop["pattern_ms"] == [700], (left, stop))
check("M3 unknown or missing direction sends nothing",
      nav.vibrate_for_navigation(None, now=200.0) is None
      and nav.vibrate_for_navigation("up", now=200.0) is None)
again = nav.vibrate_for_navigation("stop", now=101.5)
later = nav.vibrate_for_navigation("stop", now=103.5)
check("M4 the same direction is not repeated within 2 s, but is after", again is None and later is not None)
check("M5 a changed direction buzzes straight away",
      nav.vibrate_for_navigation("left", now=103.6) is not None)

vib = RecordingVibrator()
nav = OutputManager(OwnVoiceSpeaker(), vibrator=vib)
nav.vibrate_for_sound({"sound_detected": True, "sound_type": "siren", "direction": "unknown",
                       "confidence": 0.9, "priority": "high"})
blocked = nav.vibrate_for_navigation("left")
time.sleep(1.5)
free = nav.vibrate_for_navigation("left")
check("M6 a siren pattern is not cut off by a navigation buzz, and navigation resumes after it",
      blocked is None and free is not None, (blocked, free))
nav.stop()

vib = RecordingVibrator()
nav_controller = controller_module.Controller(set(), "en", QuietSpeaker(), vibrator=vib)
nav_controller.on_navigation({"obstacle_detected": True, "recommended_direction": "right",
                              "message": "Obstacle ahead. Move slightly right."})
nav_controller.on_navigation({"obstacle_detected": False, "recommended_direction": "none",
                              "message": "No obstacle detected in the camera view."})
nav_controller.stop()
check("M7 the controller buzzes the right motor for 'Move slightly right'",
      len(vib.history) == 1 and vib.history[0]["right"] and not vib.history[0]["left"], vib.history)

print(f"\n{sum(results)} of {len(results)} checks passed.")
sys.exit(0 if all(results) else 1)