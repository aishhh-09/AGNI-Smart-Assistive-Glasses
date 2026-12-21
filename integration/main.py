"""AGNI central controller.

Run from the repository root:
    python integration\\main.py
    python integration\\main.py --modes visual,hearing --language hi

Keys while it runs:  s = record a sign   q = quit   (Ctrl+C also quits)
"""
import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import config
from module_manager import (AssistantWorker, AudioWorker, CameraReader,
                            GestureWorker, NavigationSmoother, NavigationWorker,
                            SignWorker, seconds_since_beep)
from output_manager import OutputManager


class ConsoleSpeaker:
    """Used when Student 2's speech output cannot be loaded: prints instead."""

    def speak(self, text, language="en", rate=0):
        print(f"SPEECH (no voice available): {text}")
        return {"ok": True, "voice": None, "voice_found": True, "error": None}


def make_speaker():
    try:
        from text_to_speech import SpeechOutput
        return SpeechOutput()
    except Exception as error:
        print(f"SPEECH: could not load Student 2's speech output ({error}). "
              "Messages will only be printed.")
        return ConsoleSpeaker()


def make_vibrator(port):
    """The ESP32 motors on this port, or None (vibration is then only printed)."""
    if not port:
        return None
    try:
        from vibration_serial import SerialVibrator
        vibrator = SerialVibrator(port, config.VIBRATION_BAUD)
        print(f"VIBRATION: motors connected on {port}.")
        return vibrator
    except Exception as error:
        print(f"VIBRATION: could not use the ESP32 on {port} ({error}). "
              "Vibration will only be printed.")
        return None


def make_key_reader():
    """Returns a function giving the key pressed (lower case) or None."""
    try:
        import msvcrt
    except ImportError:
        print("KEYS: keypresses need Windows. Use Ctrl+C to quit.")
        return lambda: None

    def read():
        if msvcrt.kbhit():
            return msvcrt.getwch().lower()
        return None
    return read


class Controller:
    def __init__(self, modes, language, speaker=None, vibrator=None):
        self.modes = set(modes)
        self.language = language
        self.manager = OutputManager(speaker or make_speaker(), vibrator=vibrator,
                                     language=language)
        self.smoother = NavigationSmoother()
        self.camera = None
        self.sign = None
        self.started = []       # names of workers that are running
        self.failed = []        # names of workers that could not start
        self._workers = []      # (name, worker) in start order
        self._last_navigation = None

    # ---- what the workers call -------------------------------------------
    def problem(self, text):
        print(f"PROBLEM: {text}")
        self.manager.say(text, config.PRIORITY_DESCRIPTION,
                         repeat_seconds=config.PROBLEM_REPEAT_SECONDS, topic="problem")

    def on_navigation(self, output):
        message = self.smoother.update(output)
        if message != self._last_navigation:
            print(f"{time.strftime('%H:%M:%S')} NAVIGATION: {message or 'no obstacle'}")
            self._last_navigation = message
        if message:
            self.manager.say(message, config.PRIORITY_OBSTACLE,
                             repeat_seconds=config.NAVIGATION_REPEAT_SECONDS,
                             topic="navigation")
            self.manager.vibrate_for_navigation(self.smoother.directions.get(message))

    def on_sound(self, event):
        if (isinstance(event, dict)
                and event.get("sound_type") in config.BEEP_MUTE_TYPES
                and seconds_since_beep() < config.BEEP_MUTE_SECONDS):
            print(f"{time.strftime('%H:%M:%S')} SOUND ignored: {event.get('sound_type')} "
                  "right after AGNI's own beep")
            return
        if isinstance(event, dict) and event.get("sound_detected"):
            print(f"{time.strftime('%H:%M:%S')} SOUND: {event.get('sound_type')} "
                  f"from {event.get('direction')} ({event.get('priority')})")
        self.manager.vibrate_for_sound(event)

    def on_gesture(self, output):
        spoken = self.manager.say(output["translated_text"], config.PRIORITY_GESTURE,
                                  repeat_seconds=config.GESTURE_REPEAT_SECONDS,
                                  topic="gesture")
        if spoken:
            print(f"{time.strftime('%H:%M:%S')} GESTURE: {output.get('gesture_name')} "
                  f"-> '{output['translated_text']}'")

    def on_listening(self, listening):
        # While a question is being recorded, AGNI must not speak gestures over it.
        self.manager.set_quiet(listening)
        if listening:
            self.manager.wait_until_silent()

    def say_description(self, text):
        return self.manager.say(text, config.PRIORITY_DESCRIPTION, topic="description")

    # ---- starting and stopping -------------------------------------------
    def _launch(self, name, worker):
        ok = False
        try:
            ok = worker.start()
        except Exception as error:      # a worker must never crash the controller
            print(f"{name.upper()}: crashed while starting: {error}")
        if ok:
            self.started.append(name)
            self._workers.append((name, worker))
        else:
            self.failed.append(name)
        return ok

    def start(self):
        visual = "visual" in self.modes
        hearing = "hearing" in self.modes
        speech = "speech" in self.modes

        if visual or speech:
            camera = CameraReader()
            if camera.start():
                self.camera = camera
                self.started.append("camera")
            else:
                self.failed.append("camera")
                self.problem("The camera is not available, so vision and gestures are off.")

        if visual and self.camera:
            self._launch("navigation",
                         NavigationWorker(self.camera, self.on_navigation, self.problem))
            self._launch("hey agni",
                         AssistantWorker(self.camera, self.say_description,
                                         self.language, self.problem,
                                         on_listening=self.on_listening))
        if hearing:
            self._launch("sounds", AudioWorker(self.on_sound, self.problem))
        if speech and self.camera:
            gestures = GestureWorker(self.camera, self.on_gesture, self.problem)
            self._launch("gestures", gestures)
            self.sign = SignWorker(self.camera, self.on_gesture,
                                   lambda text: self.manager.say(
                                       text, config.PRIORITY_GESTURE, topic="gesture"),
                                   self.problem, gesture_worker=gestures)
            if not self._launch("signs", self.sign):
                self.sign = None

        if not self._workers:
            self.manager.say("AGNI could not start. Nothing is available.",
                             config.PRIORITY_ROUTINE)
        elif self.failed:
            self.manager.say("AGNI is ready, but these parts are not available: "
                             + ", ".join(self.failed) + ".", config.PRIORITY_ROUTINE)
        else:
            self.manager.say("AGNI is ready.", config.PRIORITY_ROUTINE)
        print(f"\nRunning: {', '.join(self.started) or 'nothing'}")
        if self.failed:
            print(f"Not available: {', '.join(self.failed)}")
        return bool(self._workers)

    def stop(self):
        """Stop everything safely. One failure never blocks the others."""
        for name, worker in reversed(self._workers):
            try:
                worker.stop()
            except Exception as error:
                print(f"SHUTDOWN: {name} did not stop cleanly: {error}")
        if self.camera is not None:
            try:
                self.camera.stop()
            except Exception as error:
                print(f"SHUTDOWN: the camera did not stop cleanly: {error}")
        try:
            self.manager.stop()
        except Exception as error:
            print(f"SHUTDOWN: the output manager did not stop cleanly: {error}")
        close = getattr(self.manager.vibrator, "close", None)
        if close is not None:
            close()         # switches the motors off
        print("AGNI stopped.")

    def run(self):
        read_key = make_key_reader()
        print(f"Keys: '{config.SIGN_KEY}' = record a sign, "
              f"'{config.QUIT_KEY}' = quit, Ctrl+C = quit.")
        while True:
            time.sleep(0.1)
            key = read_key()
            if key == config.QUIT_KEY:
                break
            if key == config.SIGN_KEY:
                if self.sign is None:
                    print("SIGN: sign recording is not available.")
                elif not self.sign.request():
                    print("SIGN: a recording is already running.")


def chosen_modes(text):
    names = {"visual", "hearing", "speech"}
    if text is None:
        return {name for name, on in (("visual", config.MODE_VISUAL),
                                      ("hearing", config.MODE_HEARING),
                                      ("speech", config.MODE_SPEECH)) if on}
    modes = {part.strip().lower() for part in text.split(",") if part.strip()}
    unknown = modes - names
    if unknown:
        sys.exit(f"Unknown mode(s): {', '.join(sorted(unknown))}. "
                 "Use visual, hearing, speech.")
    return modes


def main():
    parser = argparse.ArgumentParser(description="AGNI central controller")
    parser.add_argument("--modes", help="comma list: visual,hearing,speech "
                                        "(default: the MODE_ settings in config.py)")
    parser.add_argument("--language", choices=["en", "hi", "hinglish"],
                        default=config.LANGUAGE)
    parser.add_argument("--vibration-port", default=config.VIBRATION_PORT,
                        help="the ESP32's port, for example COM5 (default: none)")
    arguments = parser.parse_args()

    modes = chosen_modes(arguments.modes)
    if not modes:
        sys.exit("No mode is switched on. Check the MODE_ settings in config.py.")
    print(f"AGNI starting. Modes: {', '.join(sorted(modes))}. "
          f"Language: {arguments.language}.")

    controller = Controller(modes, arguments.language,
                            vibrator=make_vibrator(arguments.vibration_port))
    try:
        if controller.start():
            controller.run()
        else:
            print("Nothing could be started. See the messages above.")
            controller.manager.drain()      # let the user hear why before closing
    except KeyboardInterrupt:
        print("\nStopping...")
    finally:
        controller.stop()


if __name__ == "__main__":
    main()