"""AGNI output manager: decides what the user hears and feels.

Speech goes into a priority queue and is spoken one message at a time, most
urgent first. Messages that share a "topic" replace each other while they
wait, so the user never hears an out-of-date instruction. Vibration is sent
straight away, so a long sentence never delays a vibration alert.
"""
import itertools
import queue
import threading
import time

import config

# On/off times in milliseconds, starting with "on". Starting guesses: tune
# them on the real motors later.
# "high" (sirens, horns, emergency sounds) = buzz, buzz, long buzz.
VIBRATION_PATTERNS_MS = {
    "high": [200, 100, 200, 100, 600],
    "medium": [400],
    "low": [100],
}


class VibrationSimulator:
    """Stands in for the motors for now. It only prints and remembers commands."""

    def __init__(self):
        self.history = []

    def send(self, command):
        self.history.append(command)
        motors = [name for name in ("left", "right") if command[name]]
        print(f"VIBRATION: {' + '.join(motors)} motor(s), "
              f"pattern {command['pattern_ms']} ms, {command['reason']}")


class OutputManager:
    def __init__(self, speaker, vibrator=None, language=config.LANGUAGE):
        self.speaker = speaker      # needs .speak(text, language=...) -> dict
        self.vibrator = vibrator or VibrationSimulator()
        self.language = language
        self._queue = queue.PriorityQueue()
        self._counter = itertools.count()   # first in, first out within a priority
        self._pending = {}      # message number -> (topic, text), still waiting
        self._latest = {}       # topic -> number of the newest message on it
        self._last_said = {}    # text -> when it last started being spoken
        self._speaking = False
        self._speaking_priority = None
        self._interrupted = False
        self._sound_busy_until = 0.0    # a high-priority sound vibration is running
        self._last_navigation_buzz = (None, -1e9)   # (direction, time)
        self._quiet = False     # True while AGNI is listening to a question
        self._lock = threading.Lock()
        self._worker = threading.Thread(target=self._speak_loop, daemon=True)
        self._worker.start()

    def say(self, text, priority, repeat_seconds=0, language=None, topic=None):
        """Queue a message for speech. Returns False if it was skipped.

        repeat_seconds: skip the message if it was spoken this recently
        topic: a newer message with the same topic replaces an older one
               that is still waiting
        """
        if not isinstance(text, str) or not text.strip():
            print("OUTPUT: ignored an empty or invalid message.")
            return False
        text = text.strip()
        now = time.monotonic()
        with self._lock:
            if self._quiet and priority in config.QUIET_PRIORITIES:
                return False         # AGNI is listening: do not talk over the question
            if any(waiting == text for _, waiting, _ in self._pending.values()):
                return False        # this exact message is already waiting
            last = self._last_said.get(text)
            if last is not None and now - last < repeat_seconds:
                return False
            number = next(self._counter)
            if topic is not None:
                old = self._latest.get(topic)
                if old is not None:
                    self._pending.pop(old, None)    # the old one is now out of date
                self._latest[topic] = number
            self._pending[number] = (topic, text, priority)
        self._queue.put((priority, number, text, language or self.language))
        self._interrupt_if_urgent(priority)
        return True

    def _interrupt_if_urgent(self, priority):
        """An urgent alert cuts off a less important sentence that is being spoken.
        Needs the speaker to have stop() (Student 2's SpeechOutput.stop)."""
        stop = getattr(self.speaker, "stop", None)
        if stop is None or priority != config.INTERRUPT_PRIORITY:
            return
        with self._lock:
            if not self._speaking or self._speaking_priority is None \
                    or self._speaking_priority <= priority:
                return
            self._interrupted = True
        try:
            stop()
        except Exception as error:
            print(f"OUTPUT ERROR: could not interrupt speech ({error}). Carrying on.")

    def _speak_loop(self):
        while True:
            priority, number, text, language = self._queue.get()
            if text is None:        # the stop signal
                break
            with self._lock:
                if self._pending.pop(number, None) is None:
                    continue        # replaced by a newer message: out of date
                self._last_said[text] = time.monotonic()
                self._speaking = True
                self._speaking_priority = priority
                self._interrupted = False
            try:
                result = self.speaker.speak(text, language=language)
            except Exception as error:
                print(f"OUTPUT ERROR: speech failed ({error}). Carrying on.")
                continue
            finally:
                with self._lock:
                    self._speaking = False
                    self._speaking_priority = None
            if self._interrupted:
                self._interrupted = False
                continue            # cut off on purpose by an urgent alert
            if not isinstance(result, dict) or not result.get("ok"):
                reason = result.get("error") if isinstance(result, dict) else "invalid result"
                print(f"OUTPUT WARNING: could not speak '{text}': {reason}")
            elif result.get("voice_found") is False:
                print(f"OUTPUT WARNING: no '{language}' voice is installed, "
                      "so this may not sound right.")

    def vibrate_for_sound(self, event):
        """Turn a sound event from Student 2 into a vibration command and send it.

        Returns the command, or None if nothing should vibrate.
        """
        if not isinstance(event, dict):
            print("OUTPUT: ignored an invalid sound event.")
            return None
        if not event.get("sound_detected"):
            return None
        priority = event.get("priority")
        if priority not in config.VIBRATE_PRIORITIES or priority not in VIBRATION_PATTERNS_MS:
            return None

        direction = event.get("direction")
        command = {
            # "left" shakes only the left motor, "right" only the right one.
            # Front/back, unknown or anything unexpected shakes both.
            "left": direction != "right",
            "right": direction != "left",
            "pattern_ms": VIBRATION_PATTERNS_MS[priority],
            "reason": f"{event.get('sound_type')} ({priority}) from {direction}",
        }
        try:
            self.vibrator.send(command)
        except Exception as error:
            print(f"OUTPUT ERROR: vibration failed ({error}). Carrying on.")
        if priority == "high":
            self._sound_busy_until = time.monotonic() + sum(command["pattern_ms"]) / 1000
        return command

    def vibrate_for_navigation(self, direction, now=None):
        """Buzz the motor on the side to move toward ("left" or "right"), or both
        for "stop". Returns the command, or None if nothing was sent.

        Skipped when navigation vibration is off, the direction is unknown, the
        same direction buzzed less than NAVIGATION_VIBRATION_REPEAT_SECONDS ago,
        or a high-priority sound pattern (siren, horn) is still running."""
        if not config.VIBRATE_NAVIGATION or direction not in ("left", "right", "stop"):
            return None
        now = time.monotonic() if now is None else now
        if now < self._sound_busy_until:
            return None
        last_direction, last_time = self._last_navigation_buzz
        if direction == last_direction and now - last_time < config.NAVIGATION_VIBRATION_REPEAT_SECONDS:
            return None
        patterns = config.NAVIGATION_VIBRATION_PATTERNS_MS
        command = {
            "left": direction in ("left", "stop"),
            "right": direction in ("right", "stop"),
            "pattern_ms": patterns["stop"] if direction == "stop" else patterns["side"],
            "reason": f"navigation: {direction}",
        }
        self._last_navigation_buzz = (direction, now)
        try:
            self.vibrator.send(command)
        except Exception as error:
            print(f"OUTPUT ERROR: vibration failed ({error}). Carrying on.")
        return command

    def set_quiet(self, on):
        """While quiet, gesture and routine messages are not spoken, so AGNI's own
        voice does not end up inside the recorded question. Obstacle, sound and
        description messages are never held back."""
        with self._lock:
            self._quiet = bool(on)
            if on:
                for number, (_, _, priority) in list(self._pending.items()):
                    if priority in config.QUIET_PRIORITIES:
                        del self._pending[number]

    def wait_until_silent(self, timeout=None):
        """Wait for the sentence being spoken now to finish. True if AGNI is silent."""
        end = time.monotonic() + (config.WAIT_SILENCE_SECONDS if timeout is None else timeout)
        while time.monotonic() < end:
            with self._lock:
                if not self._speaking:
                    return True
            time.sleep(0.05)
        return False

    def drain(self, timeout=15):
        """Wait until everything queued has been spoken (or the timeout passes).

        stop() skips waiting messages, so call this first when the last messages
        matter, for example "AGNI could not start".
        """
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            with self._lock:
                if not self._pending and not self._speaking:
                    return True
            time.sleep(0.05)
        return False

    def stop(self):
        """Stop the speech worker. A sentence already being spoken finishes first.

        Messages still waiting are dropped (use drain() first to keep them)."""
        self._queue.put((-1, next(self._counter), None, None))
        self._worker.join(timeout=10)