"""
sound_detection.py
Task 2 (Part A): Environmental sound classification for AGNI (Student 2).

Uses YAMNet (pretrained on AudioSet, 521 classes) in ONNX format, run with
onnxruntime. No TensorFlow or PyTorch is needed.

Input : mono 16 kHz float32 NumPy array (values -1.0 to 1.0)
Output: list of {"label": str, "score": float}, best first
"""

import csv
import time
import numpy as np
import onnxruntime as ort
from huggingface_hub import hf_hub_download
from scipy.signal import resample_poly

from microphone import MicrophoneStream, MicrophoneError
from sound_direction import DirectionEstimator, apply_direction
REPO = "audiomagic/yamnet-onnx"
SAMPLE_RATE = 16000
MIN_SAMPLES = 15360  # YAMNet needs at least 0.96 s of audio for one patch


class SoundClassifier:
    def __init__(self, top_k=5):
        """Loads the model (downloaded once, then cached on your laptop)."""
        self.top_k = top_k
        model_path = hf_hub_download(REPO, "yamnet.onnx")
        class_map_path = hf_hub_download(REPO, "yamnet_class_map.csv")

        self.session = ort.InferenceSession(
            model_path, providers=["CPUExecutionProvider"]
        )
        self.input_name = self.session.get_inputs()[0].name
        self.labels = self._load_labels(class_map_path)

        if len(self.labels) != 521:
            print(f"WARNING: expected 521 labels, found {len(self.labels)}")

    # ------------------------------------------------------------------
    @staticmethod
    def _load_labels(path):
        """Read the class names (one per row, the last column is the name)."""
        labels = []
        with open(path, newline="", encoding="utf-8") as f:
            for row in csv.reader(f):
                if not row or row[0].strip().lower() == "index":
                    continue  # skip header line
                labels.append(row[-1].strip())
        return labels

    # ------------------------------------------------------------------
    def _preprocess(self, audio):
        """Mono, float32, 1-D, and at least 0.96 s long."""
        audio = np.asarray(audio, dtype=np.float32)
        if audio.ndim == 2:
            audio = audio.mean(axis=1)  # stereo -> mono
        if audio.size == 0:
            raise ValueError("Audio is empty.")
        if audio.size < MIN_SAMPLES:    # too short: pad with silence
            audio = np.pad(audio, (0, MIN_SAMPLES - audio.size))
        return audio

    # ------------------------------------------------------------------
    def classify(self, audio, debug=False):
        """
        audio : 16 kHz audio from Microphone.record()
        Returns e.g. [{"label": "Speech", "score": 0.91}, ...]
        debug : if True, prints the top label of every patch
        """
        audio = self._preprocess(audio)
        scores = self.session.run(None, {self.input_name: audio})[0]

        # Keep only patches fully covered by real audio. The last patch may be
        # partly zero-padding, which looks like "Silence" to the model.
        full_patches = 1 + (audio.size - MIN_SAMPLES) // 7680
        scores = scores[:full_patches]

        if debug:
            for i, row in enumerate(scores):
                j = int(np.argmax(row))
                start = i * 7680
                chunk = audio[start:start + MIN_SAMPLES]
                rms = float(np.sqrt(np.mean(chunk ** 2)))
                print(f"   patch {i}: {self.labels[j]} ({row[j]:.2f})  loudness={rms:.4f}")

        # Strongest score each class reached in any patch, so a short horn
        # inside a longer clip is not averaged away.
        best = scores.max(axis=0)
        results = []
        for i in np.argsort(best)[::-1]:
            if self.labels[i] == "Silence":
                continue  # not useful for alerts
            results.append({"label": self.labels[i], "score": round(float(best[i]), 4)})
            if len(results) == self.top_k:
                break
        return results

    def scores_by_label(self, audio):
        """Best score of ALL 521 classes: {"Speech": 0.97, "Siren": 0.01, ...}"""
        audio = self._preprocess(audio)
        scores = self.session.run(None, {self.input_name: audio})[0]
        full_patches = 1 + (audio.size - MIN_SAMPLES) // 7680
        best = scores[:full_patches].max(axis=0)
        return dict(zip(self.labels, best.astype(float)))

# ======================================================================
# Part B: alert types, priorities, event dictionary, repeat suppression
# ======================================================================

# Order matters: when two types have the same priority, the one listed
# FIRST wins (more specific first). Thresholds are starting guesses.
SOUND_GROUPS = {
    "vehicle_horn": {
        "labels": ["Vehicle horn, car horn, honking", "Air horn, truck horn"],
        "priority": "high", "threshold": 0.50,
    },
    "siren": {
        "labels": ["Siren", "Police car (siren)", "Ambulance (siren)",
                   "Fire engine, fire truck (siren)", "Emergency vehicle",
                   "Civil defense siren"],
        "priority": "high", "threshold": 0.50,
    },
    "alarm": {
        "labels": ["Alarm", "Fire alarm", "Smoke detector, smoke alarm",
                   "Alarm clock", "Buzzer", "Car alarm"],
        "priority": "high", "threshold": 0.60,
    },
    "doorbell": {   # UNPROVEN: our test clip was not recognised
        "labels": ["Doorbell", "Ding-dong", "Bell"],
        "priority": "medium", "threshold": 0.30,
    },
    "dog_bark": {
        "labels": ["Dog", "Bark", "Bow-wow", "Yip"],
        "priority": "medium", "threshold": 0.40,
    },
    "human_speech": {
        "labels": ["Speech", "Conversation", "Narration, monologue"],
        "priority": "low", "threshold": 0.50,
    },
}

PRIORITY_RANK = {"high": 3, "medium": 2, "low": 1}
COOLDOWN_SEC = {"high": 5, "medium": 10, "low": 30}


def no_sound_event():
    return {"sound_detected": False, "sound_type": None,
            "direction": "unknown", "confidence": 0.0, "priority": "none"}


class SoundEventDetector:
    """Turns audio into ONE structured event dictionary."""

    def __init__(self, classifier, groups=SOUND_GROUPS):
        self.classifier = classifier
        self.groups = groups
        self.last_label = None   # which model label triggered (for debugging)
        known = set(classifier.labels)
        for name, cfg in groups.items():
            for label in cfg["labels"]:
                if label not in known:
                    print(f"WARNING: label '{label}' (in '{name}') "
                          "is not in the model's class list.")

    def detect(self, audio):
        by_label = self.classifier.scores_by_label(audio)
        best, best_rank = None, 0
        for sound_type, cfg in self.groups.items():
            matches = [(by_label[l], l) for l in cfg["labels"] if l in by_label]
            if not matches:
                continue
            confidence, label = max(matches)
            if confidence < cfg["threshold"]:
                continue
            rank = PRIORITY_RANK[cfg["priority"]]
            if rank > best_rank:   # strictly greater: earlier group wins ties
                best_rank = rank
                self.last_label = label
                best = {"sound_detected": True, "sound_type": sound_type,
                        "direction": "unknown",   # filled in by Task 3
                        "confidence": round(float(confidence), 2),
                        "priority": cfg["priority"]}
        return best if best else no_sound_event()


class AlertFilter:
    """Stops the same sound type from notifying again during its cooldown."""

    # Sound types that count as the same real-world event for cooldown purposes
    SHARED_COOLDOWN = {"siren": "emergency_sound", "alarm": "emergency_sound"}

    def __init__(self, cooldown=COOLDOWN_SEC):
        self.cooldown = cooldown
        self.last_time = {}

    def should_notify(self, event):
        if not event["sound_detected"]:
            return False
        key = self.SHARED_COOLDOWN.get(event["sound_type"], event["sound_type"])
        now = time.monotonic()
        last = self.last_time.get(key)
        if last is not None and now - last < self.cooldown[event["priority"]]:
            return False
        self.last_time[key] = now
        return True

class AudioProcessor:
    """
    Main interface for the audio side of AGNI.

    Laptop microphone array (stereo):
        AudioProcessor(device=25, mic_rate=48000, mic_channels=2,
                       swap_channels=True)
    Default single microphone (no direction, direction stays "unknown"):
        AudioProcessor()

    with AudioProcessor(...) as ap:
        ap.calibrate()                 # stay quiet for ~4 s
        for event in ap.listen():      # yields only NEW events
            ...
    """

    def __init__(self, window_sec=2.0, hop_sec=0.5, device=None,
                 mic_rate=SAMPLE_RATE, mic_channels=1,
                 swap_channels=False, mic_distance=0.06):
        if mic_rate % SAMPLE_RATE != 0:
            raise ValueError("mic_rate must be 16000 or a multiple of it (e.g. 48000)")
        self.window_sec = window_sec
        self.hop_sec = hop_sec
        self.mic_rate = mic_rate
        self.mic_channels = mic_channels
        self.detector = SoundEventDetector(SoundClassifier())
        self.alert_filter = AlertFilter()
        self.mic = MicrophoneStream(sample_rate=mic_rate, channels=mic_channels,
                                    device=device, buffer_seconds=5.0)
        self.direction = DirectionEstimator(fs=mic_rate, mic_distance=mic_distance,
                                            swap_channels=swap_channels,
                                            min_rms=0.005)
        self.last_analysis_sec = None
        self.last_direction_reason = None

    def start(self):
        self.mic.start()

    def stop(self):
        self.mic.stop()

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, exc_type, exc, tb):
        self.stop()

    def calibrate(self, timeout=8.0):
        """
        Measures the room's silence level and sets the direction gate to
        3x that level (a rule of thumb). Stay QUIET while this runs.
        Only needed for stereo microphones.
        """
        if self.mic_channels < 2:
            return None
        t0 = time.monotonic()
        audio = None
        while audio is None and time.monotonic() - t0 < timeout:
            audio = self.mic.get_latest(2.0)
            if audio is None:
                time.sleep(0.2)
        if audio is None:
            raise MicrophoneError("No audio arrived for calibration.")
        floor = float(np.sqrt(np.mean(audio ** 2)))
        self.direction.min_rms = max(0.0002, 3 * floor)
        return floor

    def _to_mono_16k(self, raw):
        mono = raw if raw.ndim == 1 else raw.mean(axis=1)
        factor = self.mic_rate // SAMPLE_RATE
        if factor > 1:
            mono = resample_poly(mono, 1, factor)
        return mono.astype(np.float32)

    def process_audio(self, audio=None):
        """
        Returns ONE event dictionary (always the same 5 keys).
        audio=None  -> analyse the latest window from the live microphone
        audio=array -> analyse that array instead. It must be in the
                       microphone's own format (mic_rate, mic_channels).
        direction is filled in only when a sound is detected AND the
        audio supports it; otherwise it stays "unknown".
        No repeat suppression here; listen() adds that.
        """
        if audio is None:
            audio = self.mic.get_latest(self.window_sec)
            if audio is None:
                return no_sound_event()
        t0 = time.perf_counter()
        event = self.detector.detect(self._to_mono_16k(audio))
        if event["sound_detected"]:
            result = self.direction.estimate(audio)
            self.last_direction_reason = result["reason"]
            event = apply_direction(event, result)
        self.last_analysis_sec = time.perf_counter() - t0
        return event

    def listen(self, duration=None):
        """Generator: yields an event only when it is NEW (cooldown applied)."""
        started = time.monotonic()
        while duration is None or time.monotonic() - started < duration:
            loop_start = time.monotonic()
            event = self.process_audio()
            if self.alert_filter.should_notify(event):
                yield event
            wait = self.hop_sec - (time.monotonic() - loop_start)
            if wait > 0:
                time.sleep(wait)
# ----------------------------------------------------------------------
# Test: run this file directly
# ----------------------------------------------------------------------
if __name__ == "__main__":
    import json

    try:
        ap = AudioProcessor(device=25, mic_rate=48000, mic_channels=2,
                            swap_channels=True)
        with ap:
            print("Stay QUIET for about 4 seconds (calibrating)...")
            floor = ap.calibrate()
            print(f"Silence level = {floor:.5f}, direction gate = "
                  f"{ap.direction.min_rms:.5f}")
            print("Listening for 60 s. Play sounds from the left, centre, right.\n")
            for event in ap.listen(duration=60):
                print(time.strftime("%H:%M:%S"), json.dumps(event),
                      f"| direction check: {ap.last_direction_reason}",
                      f"| {ap.last_analysis_sec * 1000:.0f} ms")
        print("Done.")
    except MicrophoneError as err:
        print("ERROR:", err)
    except KeyboardInterrupt:
        print("Stopped.")