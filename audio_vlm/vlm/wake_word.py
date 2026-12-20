"""
wake_word.py
Task 5 (Part A): wake word detection for AGNI (Student 2), using OpenWakeWord.

Runs fully on the laptop. Audio is NOT sent anywhere.
Listens to the microphone in 80 ms chunks (1280 samples at 16 kHz).
"""

import queue
import time
from pathlib import Path
import numpy as np
import sounddevice as sd
from openwakeword.model import Model

SAMPLE_RATE = 16000
CHUNK = 1280  # 80 ms: the size OpenWakeWord expects
# The trained "Hey AGNI" model. Keep BOTH files together in vlm/models/:
#   hey_clem.onnx and hey_clem.onnx.data (the name is from the training
#   notebook; the model was trained on "hey ugnee" / "hey ugni").
DEFAULT_MODEL = Path(__file__).parent / "models" / "hey_clem.onnx"


class WakeWordError(Exception):
    """Raised when the wake word detector cannot start."""


class WakeWordDetector:
    def __init__(self, wakeword_models=("hey_jarvis",), threshold=0.5,
                 device=None, display_name=None):
        """
        wakeword_models : pretrained names, or paths to custom .onnx files
        threshold       : score (0 to 1) needed to count as "wake word heard"
        device          : microphone index; None = system default
        """
        self.threshold = threshold
        self.display_name = display_name   # name to report instead of the file name
        self.device = device
        try:
            self.model = Model(wakeword_models=list(wakeword_models),
                               inference_framework="onnx")
        except Exception as e:
            raise WakeWordError(
                f"Could not load the wake word model: {e}\n"
                "Did you run download_models() once?"
            ) from e
        self.model_names = list(self.model.models.keys())
        self._audio_q = queue.Queue()

    def _callback(self, indata, frames, time_info, status):
        self._audio_q.put(indata[:, 0].copy())

    def wait_for_wake_word(self, timeout=None, show_scores=False, cue=None):
        """
        Blocks until the wake word is heard.
        Returns {"wake_word": name, "score": float} or None on timeout.
        """
        # Drop old audio and reset the model's memory of earlier audio
        self._audio_q = queue.Queue()
        self.model.reset()

        started = time.monotonic()
        last_print = 0.0
        try:
            with sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype="int16",
                                blocksize=CHUNK, device=self.device,
                                callback=self._callback):
                if cue:
                    time.sleep(1.1)              # skip the startup silence
                    self._audio_q = queue.Queue()  # drop that dead audio
                    print(cue)
                while timeout is None or time.monotonic() - started < timeout:
                    try:
                        chunk = self._audio_q.get(timeout=0.5)
                    except queue.Empty:
                        continue
                    scores = self.model.predict(chunk)

                    if show_scores and time.monotonic() - last_print > 1.0:
                        best = max(scores.values())
                        print(f"   current best score: {best:.2f}")
                        last_print = time.monotonic()

                    for name, score in scores.items():
                        if score >= self.threshold:
                           return {"wake_word": self.display_name or name,
                                    "score": round(float(score), 2)}
        except sd.PortAudioError as e:
            raise WakeWordError(f"Microphone problem: {e}") from e
        return None
    
def create_agni_detector(threshold=0.5, device=None):
    """Ready-made detector for the 'Hey AGNI' wake phrase."""
    return WakeWordDetector(wakeword_models=(str(DEFAULT_MODEL),),
                            threshold=threshold, device=device,
                            display_name="hey_agni")

# ----------------------------------------------------------------------
# Test: run this file directly
# ----------------------------------------------------------------------
if __name__ == "__main__":
    try:
        detector = create_agni_detector(threshold=0.5)
    except WakeWordError as err:
        print("ERROR:", err)
        raise SystemExit(1)
    print("Loaded model(s):", detector.model_names)

    mode = input("\n1 = hit-rate test (say 'Hey AGNI' on cue)\n"
                 "2 = false-wake test (listen 2 minutes, do NOT say it)\n> ").strip()

    if mode == "1":
        hits, trials = 0, 0
        while True:
            if input("\nPress Enter, then say 'Hey AGNI' within 6 s (q = stop): ").strip().lower() == "q":
                break
            trials += 1
            result = detector.wait_for_wake_word(timeout=8, show_scores=True, cue=">>> SAY 'Hey AGNI' NOW <<<")
            print("  ->", result if result else "MISSED")
            hits += bool(result)
        print(f"\nHit rate: {hits}/{trials}")
    else:
        print("Listening for 120 s. Talk normally, play a video, say other phrases...")
        start, count = time.monotonic(), 0
        while time.monotonic() - start < 120:
            result = detector.wait_for_wake_word(timeout=120 - (time.monotonic() - start))
            if result:
                count += 1
                print(f"  FALSE WAKE #{count}: {result}")
        print(f"\nFalse wake-ups in 2 minutes: {count}")