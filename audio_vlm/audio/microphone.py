"""
microphone.py
Task 1: Microphone input for AGNI (Student 2).

Records short audio clips from the laptop microphone, lets you inspect,
save and play them back. Audio is returned as a NumPy float32 array
with values between -1.0 and 1.0.
"""

import wave
from pathlib import Path
import threading
import numpy as np
import sounddevice as sd


class MicrophoneError(Exception):
    """Raised when the microphone cannot be used."""


class Microphone:
    def __init__(self, sample_rate=16000, channels=1, device=None):
        """
        sample_rate : samples per second (16000 suits most speech/sound models)
        channels    : 1 = mono (laptop mic), 2+ = multichannel (needed later)
        device      : microphone index or name; None = system default
        """
        self.sample_rate = sample_rate
        self.channels = channels
        self.device = device

    # ------------------------------------------------------------------
    def list_devices(self):
        """Print all audio devices so you can pick the right microphone."""
        print(sd.query_devices())

    # ------------------------------------------------------------------
    def record(self, duration=3.0, warmup=1.0):
        """
        Record `duration` seconds of audio. The first `warmup` seconds are
        thrown away, because the microphone stream starts with zeros.
        """
        num_samples = int((duration + warmup) * self.sample_rate)
        try:
            audio = sd.rec(
                num_samples,
                samplerate=self.sample_rate,
                channels=self.channels,
                dtype="float32",
                device=self.device,
            )
            sd.wait()  # block until recording finishes
        except sd.PortAudioError as e:
            sd.stop()
            raise MicrophoneError(
                f"Could not record from the microphone: {e}\n"
                "Check that a mic is connected, not used by another app, "
                "and that microphone permission is allowed."
            ) from e
        except Exception as e:
            sd.stop()
            raise MicrophoneError(f"Unexpected recording error: {e}") from e

        if self.channels == 1:
            audio = audio[:, 0]  # (samples, 1) -> (samples,)
        audio = audio[int(warmup * self.sample_rate):]
        return audio

    # ------------------------------------------------------------------
    def inspect(self, audio):
        """Return basic facts about a recording (for testing/debugging)."""
        peak = float(np.max(np.abs(audio)))
        rms = float(np.sqrt(np.mean(audio ** 2)))
        return {
            "shape": audio.shape,
            "duration_sec": round(audio.shape[0] / self.sample_rate, 2),
            "peak": round(peak, 4),   # loudest single sample
            "rms": round(rms, 4),     # average loudness
            "leading_zero_sec": round(
                float(np.argmax(np.abs(audio.reshape(audio.shape[0], -1)).max(axis=1) > 1e-6))/ self.sample_rate, 3),
            "looks_silent": peak < 0.01,
        }

    # ------------------------------------------------------------------
    def save_wav(self, audio, filepath):
        """Save audio as a 16-bit WAV file."""
        path = Path(filepath)
        path.parent.mkdir(parents=True, exist_ok=True)
        data = (np.clip(audio, -1.0, 1.0) * 32767).astype(np.int16)
        n_channels = 1 if data.ndim == 1 else data.shape[1]
        with wave.open(str(path), "wb") as wf:
            wf.setnchannels(n_channels)
            wf.setsampwidth(2)  # 2 bytes = 16 bit
            wf.setframerate(self.sample_rate)
            wf.writeframes(data.tobytes())
        return str(path)

    # ------------------------------------------------------------------
    def play(self, audio):
        """Play a recording through the speakers."""
        try:
            sd.play(audio, samplerate=self.sample_rate)
            sd.wait()
        except sd.PortAudioError as e:
            sd.stop()
            raise MicrophoneError(f"Could not play audio: {e}") from e

class MicrophoneStream:
    """
    Keeps the microphone open and remembers the most recent audio.
    Use get_latest(seconds) to read the newest audio at any time.
    """

    def __init__(self, sample_rate=16000, channels=1, device=None,
                 buffer_seconds=5.0, warmup=1.0):
        self.sample_rate = sample_rate
        self.channels = channels
        self.device = device
        self.warmup_samples = int(warmup * sample_rate)  # startup audio to ignore
        self._max_samples = int(buffer_seconds * sample_rate)
        self._buffer = np.zeros((0, channels), dtype=np.float32)
        self._total = 0
        self._lock = threading.Lock()
        self._stream = None
        self.last_status = None

    def _callback(self, indata, frames, time_info, status):
        """Called by sounddevice about every 0.1 s with new audio."""
        if status:
            self.last_status = str(status)   # e.g. input overflow
        with self._lock:
            self._buffer = np.concatenate((self._buffer, indata))[-self._max_samples:]
            self._total += frames

    def start(self):
        if self._stream is not None:
            return
        stream = None
        try:
            stream = sd.InputStream(
                samplerate=self.sample_rate, channels=self.channels,
                dtype="float32", device=self.device,
                blocksize=1600, callback=self._callback,
            )
            stream.start()
        except Exception as e:
            if stream is not None:
                stream.close()
            raise MicrophoneError(f"Could not open the microphone stream: {e}") from e
        self._stream = stream

    def get_latest(self, seconds):
        """
        Newest `seconds` of audio, or None if not enough real audio yet.
        (Returns None during the first warmup + `seconds` after start.)
        """
        n = int(seconds * self.sample_rate)
        with self._lock:
            if self._total < self.warmup_samples + n or self._buffer.shape[0] < n:
                return None
            audio = self._buffer[-n:].copy()
        return audio[:, 0] if self.channels == 1 else audio

    def stop(self):
        """Release the microphone."""
        if self._stream is not None:
            try:
                self._stream.stop()
                self._stream.close()
            finally:
                self._stream = None

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, exc_type, exc, tb):
        self.stop()


# ----------------------------------------------------------------------
# Test: run this file directly
# ----------------------------------------------------------------------
if __name__ == "__main__":
    mic = Microphone(sample_rate=16000, channels=1)

    print("=== Available audio devices ===")
    mic.list_devices()

    print("\nRecording 3 seconds... speak or clap now!")
    try:
        audio = mic.record(duration=3.0)
    except MicrophoneError as err:
        print("ERROR:", err)
        raise SystemExit(1)

    print("Recording finished.")
    info = mic.inspect(audio)
    for key, value in info.items():
        print(f"  {key}: {value}")

    if info["looks_silent"]:
        print("WARNING: recording looks silent. Check mic selection/permissions.")

    out_file = Path(__file__).parent / "test_recordings" / "test_mic.wav"
    print("Saved to:", mic.save_wav(audio, out_file))

    print("Playing it back...")
    mic.play(audio)
    print("Done.")