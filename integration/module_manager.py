"""AGNI module manager: starts, runs and stops the other students' modules.

It only CALLS their functions. It does not copy or change their code.
Every worker has start() -> True/False and stop(). A worker that cannot
start prints a plain-English reason and returns False, so the rest of the
program carries on.
"""
import sys
import threading
import time
from collections import Counter, deque

import config

sys.path.insert(0, str(config.VISION_DIR))      # Student 1: vision, gesture
sys.path.insert(0, str(config.AUDIO_DIR))       # Student 2: audio
sys.path.insert(0, str(config.VLM_DIR))         # Student 2: wake word, speech, VLM

WHISPER_LANGUAGE = {"en": "en", "hi": "hi", "hinglish": "hi"}


_last_beep = -1e9       # when AGNI last played a beep (time.monotonic())


def mark_beep():
    global _last_beep
    _last_beep = time.monotonic()


def seconds_since_beep():
    return time.monotonic() - _last_beep


def beep(frequency=880, milliseconds=150):
    """A short sound so the user knows the system is listening (Windows only).

    The microphone hears it, so the time is remembered: the controller ignores
    "alarm" and "doorbell" sound events for a moment afterwards.
    """
    mark_beep()
    try:
        import winsound
        winsound.Beep(frequency, milliseconds)
    except Exception:
        pass
    mark_beep()


class CameraReader:
    """Owns the one camera and keeps the newest frame ready for everyone."""

    MAX_FAILED_FRAMES = 30      # same limit idea as Student 1's code

    def __init__(self, camera_index=config.CAMERA_INDEX):
        self.camera_index = camera_index
        self.failed = False
        self._camera = None
        self._frame = None
        self._frame_time = 0.0
        self._frame_number = 0
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread = None

    def start(self):
        try:
            from vision.camera import open_camera
        except Exception as error:
            print(f"CAMERA: could not load Student 1's camera code: {error}")
            self.failed = True
            return False
        self._camera = open_camera(self.camera_index)
        if self._camera is None:
            print("CAMERA: could not open the camera. Check that it is connected, "
                  "allowed, and not used by another app.")
            self.failed = True
            return False
        self._thread = threading.Thread(target=self._read_loop, daemon=True)
        self._thread.start()
        return True

    def _read_loop(self):
        failed = 0
        while not self._stop.is_set():
            success, frame = self._camera.read()
            if not success:
                failed += 1
                if failed >= self.MAX_FAILED_FRAMES:
                    print("CAMERA: the camera stopped sending frames.")
                    self.failed = True
                    break
                time.sleep(0.03)
                continue
            failed = 0
            with self._lock:
                self._frame = frame
                self._frame_time = time.monotonic()
                self._frame_number += 1

    def get_frame(self, max_age=1.0):
        """The newest frame (a copy), or None if there is none or it is too old."""
        with self._lock:
            if self._frame is None or time.monotonic() - self._frame_time > max_age:
                return None
            return self._frame.copy()

    def get_latest(self, max_age=1.0):
        """Like get_frame(), but returns (frame_number, frame), or (None, None)."""
        with self._lock:
            if self._frame is None or time.monotonic() - self._frame_time > max_age:
                return None, None
            return self._frame_number, self._frame.copy()

    def stop(self):
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=3)
        if self._camera is not None:
            from vision.camera import close_camera
            close_camera(self._camera)
            self._camera = None


def drop_ignored(detections, ignored=None):
    """Remove detections whose name is in config.IGNORED_OBJECTS (e.g. "person")."""
    ignored = config.IGNORED_OBJECTS if ignored is None else ignored
    return [item for item in detections if item.get("name") not in ignored]


class NavigationWorker:
    """Runs Student 1's navigation functions on the newest camera frame."""

    def __init__(self, camera, on_result, on_problem=print):
        self.camera = camera
        self.on_result = on_result      # called with Student 1's navigation dict
        self.on_problem = on_problem    # called with a plain-English message
        self._stop = threading.Event()
        self._thread = None

    def start(self):
        try:
            from vision.object_detection import load_model, detect_objects
            from vision.direction_analysis import add_directions
            from vision.navigation import (assess_hazards, build_navigation_output,
                                           HISTORY_SECONDS)
        except Exception as error:
            print(f"NAVIGATION: missing code or library: {error}")
            return False
        self._detect_objects = detect_objects
        self._add_directions = add_directions
        self._assess_hazards = assess_hazards
        self._build_output = build_navigation_output
        self._history_seconds = HISTORY_SECONDS

        print("NAVIGATION: loading YOLO (the first run downloads it)...")
        self._model = load_model()
        if self._model is None:
            print("NAVIGATION: the YOLO model did not load.")
            return False
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        return True

    def _run(self):
        history = deque()       # (time, detections) pairs, oldest first
        while not self._stop.is_set():
            frame = self.camera.get_frame()
            if frame is None:
                if self.camera.failed:
                    self.on_problem("The camera stopped working, so navigation is off.")
                    return
                time.sleep(0.05)
                continue
            try:
                height, width = frame.shape[:2]
                results = self._add_directions(
                    drop_ignored(self._detect_objects(self._model, frame)), width)

                # Same bookkeeping as Student 1's run_hazard_analysis()
                now = time.time()
                while len(history) > 1 and now - history[1][0] >= self._history_seconds:
                    history.popleft()
                old = []
                if history and now - history[0][0] >= self._history_seconds:
                    old = history[0][1]

                hazards = self._assess_hazards(results, old, width, height)
                history.append((now, results))
                output = self._build_output(hazards, width)
            except Exception as error:
                self.on_problem(f"A navigation step failed: {error}")
                time.sleep(1)
                continue

            if (not isinstance(output, dict) or "message" not in output
                    or "obstacle_detected" not in output):
                self.on_problem("Navigation returned something unexpected.")
                time.sleep(0.5)
                continue
            self.on_result(output)
            time.sleep(0.02)

    def stop(self):
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=5)


class NavigationSmoother:
    """Smooths flickering navigation results with a short vote.

    update() returns the message to announce, or None when nothing should be
    announced (no obstacle, or one seen in too few recent results).
    """

    def __init__(self, window_seconds=config.NAVIGATION_WINDOW_SECONDS,
                 min_share=config.NAVIGATION_MIN_SHARE):
        self.window_seconds = window_seconds
        self.min_share = min_share
        self._recent = deque()      # (time, message or None), oldest first
        self.directions = {}        # message -> "left", "right" or "stop"

    def update(self, output, now=None):
        now = time.monotonic() if now is None else now
        message = output["message"] if output["obstacle_detected"] else None
        if message is not None:
            self.directions[message] = output.get("recommended_direction")
        self._recent.append((now, message))
        while self._recent and now - self._recent[0][0] > self.window_seconds:
            self._recent.popleft()

        messages = [m for _, m in self._recent if m is not None]
        if not messages or len(messages) / len(self._recent) < self.min_share:
            return None
        return Counter(messages).most_common(1)[0][0]


class GestureWorker:
    """Runs Student 1's gesture functions once on every new camera frame."""

    def __init__(self, camera, on_result, on_problem=print):
        self.camera = camera
        self.on_result = on_result      # called with Student 1's gesture dict
        self.on_problem = on_problem    # called with a plain-English message
        self.paused = threading.Event()     # set while a sign is being recorded
        self._stop = threading.Event()
        self._thread = None
        self._detector = None

    def start(self):
        try:
            from gesture.hand_detection import create_hand_detector, detect_hands
            from gesture.gesture_recognition import (classify_hands,
                                                     build_gesture_output,
                                                     HISTORY_LENGTH)
        except Exception as error:
            print(f"GESTURES: missing code or library: {error}")
            return False
        self._detect_hands = detect_hands
        self._classify_hands = classify_hands
        self._build_output = build_gesture_output
        self._history_length = HISTORY_LENGTH

        self._detector = create_hand_detector()
        if self._detector is None:
            print("GESTURES: the hand model did not load "
                  "(is vision_gesture\\gesture\\hand_landmarker.task there?).")
            return False
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        return True

    def _run(self):
        history = deque(maxlen=self._history_length)
        last_number = None
        last_timestamp = 0
        while not self._stop.is_set():
            if self.paused.is_set():
                history.clear()
                time.sleep(0.05)
                continue
            number, frame = self.camera.get_latest()
            if frame is None:
                if self.camera.failed:
                    self.on_problem("The camera stopped working, so gestures are off.")
                    return
                time.sleep(0.02)
                continue
            if number == last_number:       # already processed this frame
                time.sleep(0.005)
                continue
            last_number = number
            try:
                # MediaPipe needs timestamps that keep increasing
                last_timestamp = max(last_timestamp + 1, int(time.monotonic() * 1000))
                hands = self._detect_hands(self._detector, frame, last_timestamp)
                history.append(self._classify_hands(hands, frame.shape[0]))
                output = self._build_output(history)
            except Exception as error:
                self.on_problem(f"A gesture step failed: {error}")
                time.sleep(1)
                continue

            if (not isinstance(output, dict) or "gesture_detected" not in output
                    or "translated_text" not in output):
                self.on_problem("Gesture recognition returned something unexpected.")
                time.sleep(1)
                continue
            if output["gesture_detected"]:
                self.on_result(output)

    def stop(self):
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=3)
        if self._detector is not None:
            self._detector.close()
            self._detector = None


class SignWorker:
    """Records a short sign when asked (keypress) and runs Student 1's predict_sign.

    It has its own hand detector, because MediaPipe detectors must not be
    shared between threads. While recording, the live gesture worker is paused
    so hand movements are not also read as gestures.
    """

    def __init__(self, camera, on_result, say=None, on_problem=print,
                 gesture_worker=None, ready_seconds=config.SIGN_READY_SECONDS,
                 record_seconds=config.SIGN_RECORD_SECONDS, parts=None):
        self.camera = camera
        self.on_result = on_result      # called with Student 1's sign dict
        self.say = say or (lambda text: None)
        self.on_problem = on_problem
        self.gesture_worker = gesture_worker
        self.ready_seconds = ready_seconds
        self.record_seconds = record_seconds
        self._parts = parts             # tests give fake parts here
        self._stop = threading.Event()
        self._busy = threading.Event()
        self._thread = None

    def start(self):
        if self._parts is not None:
            return True
        try:
            import joblib
            from gesture.hand_detection import create_hand_detector, detect_hands
            from gesture.sign_translation import predict_sign, MODEL_PATH
        except Exception as error:
            print(f"SIGNS: missing code or library: {error}")
            return False
        if not MODEL_PATH.is_file():
            print(f"SIGNS: the sign model file is missing: {MODEL_PATH}")
            return False
        try:
            model = joblib.load(MODEL_PATH)     # only load model files you trust
        except Exception as error:
            print(f"SIGNS: the sign model did not load: {error}")
            return False
        detector = create_hand_detector()
        if detector is None:
            print("SIGNS: the hand model did not load.")
            return False
        self._parts = {"detector": detector, "detect_hands": detect_hands,
                       "predict_sign": predict_sign, "model": model}
        return True

    def request(self):
        """Start one recording. Returns False if one is already running."""
        if self._parts is None or self._busy.is_set():
            return False
        self._busy.set()
        self._thread = threading.Thread(target=self._record, daemon=True)
        self._thread.start()
        return True

    def _record(self):
        parts = self._parts
        try:
            print("SIGN: get ready...")
            beep()
            if self.gesture_worker is not None:
                self.gesture_worker.paused.set()
            time.sleep(self.ready_seconds)
            print("SIGN: RECORDING - sign now")
            beep(1200, 200)

            sequence = []
            last_number = None
            last_timestamp = 0
            end = time.monotonic() + self.record_seconds
            while time.monotonic() < end and not self._stop.is_set():
                number, frame = self.camera.get_latest()
                if frame is None:
                    if self.camera.failed:
                        self.on_problem("The camera stopped working during the sign recording.")
                        return
                    time.sleep(0.02)
                    continue
                if number == last_number:
                    time.sleep(0.005)
                    continue
                last_number = number
                last_timestamp = max(last_timestamp + 1, int(time.monotonic() * 1000))
                sequence.append(parts["detect_hands"](parts["detector"], frame,
                                                      last_timestamp))
            print("SIGN: recording finished, working it out...")
            beep(600, 150)
            output = parts["predict_sign"](parts["model"], sequence)
        except Exception as error:
            self.on_problem(f"The sign recording failed: {error}")
            return
        finally:
            if self.gesture_worker is not None:
                self.gesture_worker.paused.clear()
            self._busy.clear()

        print(f"SIGN: result: {output}")
        if not isinstance(output, dict) or "gesture_detected" not in output:
            self.on_problem("Sign recognition returned something unexpected.")
        elif output["gesture_detected"] and output.get("translated_text"):
            self.on_result(output)
        else:
            self.say("I am not sure what sign that was.")

    def stop(self):
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=3)
        parts = self._parts
        if parts is not None and parts.get("detector") is not None:
            try:
                parts["detector"].close()
            except Exception:
                pass
        self._parts = None


class AudioWorker:
    """Runs Student 2's AudioProcessor and passes each new sound event on."""

    def __init__(self, on_result, on_problem=print):
        self.on_result = on_result      # called with Student 2's event dict
        self.on_problem = on_problem
        self._stop = threading.Event()
        self._thread = None
        self._processor = None

    def start(self):
        try:
            from sound_detection import AudioProcessor
        except Exception as error:
            print(f"SOUNDS: missing code or library: {error}")
            return False

        print("SOUNDS: loading the sound model (the first run downloads it)...")
        try:
            self._processor = AudioProcessor(device=config.SOUND_DEVICE,
                                             mic_rate=config.SOUND_RATE,
                                             mic_channels=config.SOUND_CHANNELS,
                                             swap_channels=config.SWAP_CHANNELS)
            self._processor.start()
            self._processor.calibrate()     # does nothing for one channel
        except Exception as error:
            print(f"SOUNDS: could not start the microphone or the sound model: {error}")
            if self._processor is not None:
                try:
                    self._processor.stop()
                except Exception:
                    pass
            self._processor = None
            return False

        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        return True

    def _run(self):
        while not self._stop.is_set():
            try:
                for event in self._processor.listen(duration=1.0):
                    self.on_result(event)
            except Exception as error:
                self.on_problem(f"The sound listener stopped: {error}")
                return

    def stop(self):
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=3)
        if self._processor is not None:
            self._processor.stop()
            self._processor = None


class AssistantWorker:
    """Function B: "Hey AGNI" -> question -> fresh camera frame -> VLM -> speech.

    Uses only Student 2's functions (wake word, record_question, transcribe,
    describe_scene) and the shared camera. say(text) is how it talks.
    """

    MAX_WAKE_FAILURES = 3

    def __init__(self, camera, say, language=config.LANGUAGE, on_problem=print,
                 parts=None, on_listening=None):
        self.camera = camera
        self.on_listening = on_listening or (lambda on: None)   # True/False around recording
        self.say = say
        self.language = language
        self.on_problem = on_problem
        self._parts = parts             # tests give fake parts here
        self._stop = threading.Event()
        self._thread = None

    def _load_parts(self):
        try:
            from wake_word import create_agni_detector
            from speech_recognition import SpeechRecognizer, record_question
            from scene_description import VLMProcessor
        except Exception as error:
            print(f"ASSISTANT: missing code or library: {error}")
            return None
        try:
            detector = create_agni_detector(threshold=config.WAKE_THRESHOLD)
        except Exception as error:
            print(f"ASSISTANT: the wake word model did not load: {error}")
            return None
        try:
            recognizer = SpeechRecognizer(config.WHISPER_MODEL)
        except Exception as error:
            print(f"ASSISTANT: the speech recognition model did not load: {error}")
            return None
        try:
            vlm = VLMProcessor()
        except Exception as error:
            print(f"ASSISTANT: scene description is not available: {error}")
            print("          (set the key in this terminal first: "
                  '$env:GEMINI_API_KEY = "your-key")')
            return None
        return {"detector": detector, "recognizer": recognizer, "vlm": vlm,
                "record_question": record_question}

    def start(self):
        if self._parts is None:
            self._parts = self._load_parts()
            if self._parts is None:
                return False
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        return True

    def _run(self):
        failures = 0
        while not self._stop.is_set():
            try:
                heard = self._parts["detector"].wait_for_wake_word(
                    timeout=config.WAKE_LISTEN_SECONDS)
                failures = 0
            except Exception as error:
                failures += 1
                if failures >= self.MAX_WAKE_FAILURES:
                    self.on_problem(f"The wake word listener keeps failing ({error}). "
                                    "Hey AGNI is off.")
                    return
                time.sleep(2)
                continue
            if heard and not self._stop.is_set():
                try:
                    self.handle_question()
                except Exception as error:      # never let one question end "Hey AGNI"
                    self.on_problem(f"Something went wrong answering your question: {error}")

    def handle_question(self):
        """Everything after the wake word. Safe to call directly in tests."""
        parts = self._parts
        print("ASSISTANT: wake word heard.")
        try:
            self.on_listening(True)     # hold back gesture speech, let a sentence finish
            beep()
            audio = parts["record_question"]()
        except Exception as error:
            self.on_problem(f"The microphone failed while recording your question: {error}")
            return
        finally:
            try:
                self.on_listening(False)
            except Exception:
                pass
        if audio is None:
            self.say("I did not hear a question.")
            return

        try:
            heard = parts["recognizer"].transcribe(
                audio, language=WHISPER_LANGUAGE.get(self.language))
        except Exception as error:
            self.on_problem(f"Speech recognition failed: {error}")
            return
        question = heard.get("text", "") if isinstance(heard, dict) else ""
        question = (question or "").strip()
        print(f"ASSISTANT: question: {question!r}")
        if not question:
            self.say("I could not understand the question.")
            return

        frame = self.camera.get_frame(max_age=1.0)      # the freshest camera frame
        if frame is None:
            self.say("The camera is not available, so I cannot describe the scene.")
            return

        self.say("One moment.")
        result = parts["vlm"].describe_scene(frame, question, language=self.language)
        if (isinstance(result, dict) and result.get("ok")
                and isinstance(result.get("description"), str)
                and result["description"].strip()):
            print(f"ASSISTANT: answer ({result.get('latency_sec')} s): "
                  f"{result['description']}")
            self.say(result["description"])
        else:
            reason = result.get("error") if isinstance(result, dict) else "invalid result"
            print(f"ASSISTANT: no description: {reason}")
            self.say("I could not get a description. Please check the internet "
                     "connection and try again.")

    def stop(self):
        # The wake word call can block for up to WAKE_LISTEN_SECONDS. The thread
        # is a daemon, so it never keeps the program from closing.
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=1)