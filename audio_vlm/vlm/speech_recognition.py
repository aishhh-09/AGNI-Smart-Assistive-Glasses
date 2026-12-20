"""
speech_recognition.py
Task 6 (Part A): speech to text for AGNI (Student 2), using Faster-Whisper.

Input : mono 16 kHz float32 NumPy array (the format our microphone code gives)
Output: {"text": str, "language": str, "language_probability": float}
Runs on the laptop CPU. The model downloads once on first use.
"""

import sys
import time
from pathlib import Path

import numpy as np
from faster_whisper import WhisperModel

# our microphone code lives in the sibling folder audio/
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "audio"))
from microphone import MicrophoneStream, MicrophoneError  # noqa: E402

SAMPLE_RATE = 16000


class SpeechRecognizer:
    def __init__(self, model_size="small", device="cpu", compute_type="int8"):
        """
        model_size   : "tiny", "base", "small", "medium" (bigger = better, slower)
        compute_type : "int8" = compact numbers, faster on a normal CPU
        """
        print(f"Loading Whisper '{model_size}' (first time downloads the model)...")
        self.model = WhisperModel(model_size, device=device,
                                  compute_type=compute_type)
        print("Speech model ready.")
        self.last_seconds = None   # how long the last transcription took

    def transcribe(self, audio, language=None):
        """
        audio    : 16 kHz mono float32 array
        language : "en", "hi", or None to let Whisper detect it
        """
        audio = np.asarray(audio, dtype=np.float32)
        if audio.ndim == 2:
            audio = audio.mean(axis=1)
        if audio.size == 0:
            return {"text": "", "language": None, "language_probability": 0.0}

        t0 = time.perf_counter()
        # vad_filter skips silence, which helps stop Whisper inventing text
        segments, info = self.model.transcribe(
            audio, language=language, beam_size=1, vad_filter=True,
            condition_on_previous_text=False
        )
        text = " ".join(seg.text.strip() for seg in segments).strip()  # runs the model
        self.last_seconds = time.perf_counter() - t0

        return {
            "text": text,
            "language": info.language,
            "language_probability": round(float(info.language_probability), 2),
        }

def _rms(x):
    return float(np.sqrt(np.mean(np.asarray(x, dtype=np.float64) ** 2)))


def record_question(max_seconds=8.0, start_timeout=5.0, end_silence=1.0,
                    threshold=0.005, min_speech=0.3, device=None, debug=False):
    """
    Records one spoken question and stops when the person stops talking.

    threshold  : loudness (RMS) above which we call it "voiced"
    min_speech : seconds of voiced audio needed before we believe it is speech
                 (stops a single click from starting a recording)
    Returns a 16 kHz mono float32 array, or None if nobody spoke.
    """
    with MicrophoneStream(sample_rate=SAMPLE_RATE, channels=1, device=device,
                          buffer_seconds=max_seconds + 3) as stream:
        time.sleep(1.1)   # the stream starts with about 1 s of near-silence
        print(">>> LISTENING - ask your question <<<")
        t0 = last_tick = time.monotonic()
        voiced, heard, last_voice, last_print = 0.0, False, None, 0.0

        while True:
            time.sleep(0.1)
            now = time.monotonic()
            elapsed = now - t0
            dt, last_tick = now - last_tick, now
            chunk = stream.get_latest(0.1)
            level = _rms(chunk) if chunk is not None else 0.0

            if debug and elapsed - last_print >= 0.5:
                print(f"   level={level:.4f}  {'#' * min(int(level * 400), 40)}")
                last_print = elapsed

            if level > threshold:
                voiced += dt
                last_voice = now
                if voiced >= min_speech:
                    heard = True
            if not heard and elapsed > start_timeout:
                return None
            if heard and now - last_voice > end_silence:
                break
            if elapsed > max_seconds:
                break

        audio = stream.get_latest(elapsed)
        if audio is None:
            audio = stream.get_latest(max(0.5, elapsed - 0.3))
        return audio

# ----------------------------------------------------------------------
# Test: run this file directly
# ----------------------------------------------------------------------
if __name__ == "__main__":
    recognizer = SpeechRecognizer(model_size="small")
    lang_choice = input("\nLanguage: e = English, h = Hindi, a = auto-detect: ").strip().lower()
    language = {"e": "en", "h": "hi"}.get(lang_choice)

    while True:
        if input("\nPress Enter to ask a question (q to quit): ").strip().lower() == "q":
            break
        try:
            audio = record_question(debug=True)
        except MicrophoneError as err:
            print("ERROR:", err)
            break
        if audio is None:
            print("No speech heard.")
            continue
        print(f"Recorded {len(audio) / SAMPLE_RATE:.1f} s")
        print("Result:", recognizer.transcribe(audio, language=language))
        print(f"(transcription took {recognizer.last_seconds:.1f} s)")