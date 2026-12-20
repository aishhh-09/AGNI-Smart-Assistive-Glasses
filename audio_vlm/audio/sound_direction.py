"""
sound_direction.py
Task 3 (Part A): direction estimation with TWO microphones (GCC-PHAT).

Convention: channel 0 = LEFT microphone, channel 1 = RIGHT microphone.
Angle: 0 deg = straight ahead (or straight behind!), +90 = right, -90 = left.

LIMITS: two microphones cannot tell front from back, and a single
(mono) microphone cannot give any direction. Tested on simulated audio only.
"""

import numpy as np

SPEED_OF_SOUND = 343.0  # metres per second


def gcc_phat(sig, ref, fs, max_tau, interp=16):
    """
    Delay of `sig` relative to `ref`, in seconds.
    Positive = sig arrives LATER than ref.
    Returns (tau_seconds, quality). A higher quality number means a
    sharper, clearer correlation peak.
    """
    n = len(sig) + len(ref)
    SIG = np.fft.rfft(sig, n=n)
    REF = np.fft.rfft(ref, n=n)
    R = SIG * np.conj(REF)
    R /= np.abs(R) + 1e-12                   # PHAT: keep timing, drop loudness
    cc = np.fft.irfft(R, n=interp * n)       # zero-padding = finer time steps

    max_shift = int(interp * fs * max_tau)
    cc = np.concatenate((cc[-max_shift:], cc[: max_shift + 1]))
    shift = int(np.argmax(cc)) - max_shift
    tau = shift / float(interp * fs)
    quality = float(cc.max() / (np.mean(np.abs(cc)) + 1e-12))
    return tau, quality


def estimate_direction(stereo, fs=16000, mic_distance=0.15,
                       center_deg=20.0, min_rms=0.005):
    """
    stereo       : array shape (samples, 2), channel 0 = left, 1 = right
    mic_distance : metres between the two microphones (ASSUMED 0.15)
    center_deg   : angles within +/- this are reported as "front_or_back"

    Returns {"direction": "left" | "right" | "front_or_back" | "unknown",
             "angle_deg": float or None, "quality": float}
    """
    stereo = np.asarray(stereo, dtype=np.float64)
    if stereo.ndim != 2 or stereo.shape[1] != 2:
        return {"direction": "unknown", "angle_deg": None, "quality": 0.0}

    rms = float(np.sqrt(np.mean(stereo ** 2)))
    if rms < min_rms:                         # too quiet to trust
        return {"direction": "unknown", "angle_deg": None, "quality": 0.0}

    max_tau = mic_distance / SPEED_OF_SOUND
    tau, quality = gcc_phat(stereo[:, 0], stereo[:, 1], fs, max_tau)

    # tau > 0 means the LEFT mic heard it later, so the sound is on the RIGHT.
    s = np.clip(tau * SPEED_OF_SOUND / mic_distance, -1.0, 1.0)
    angle = float(np.degrees(np.arcsin(s)))

    if angle > center_deg:
        direction = "right"
    elif angle < -center_deg:
        direction = "left"
    else:
        direction = "front_or_back"           # two mics cannot separate these
    return {"direction": direction, "angle_deg": round(angle, 1),
            "quality": round(quality, 1)}


# ----------------------------------------------------------------------
# Simulation helpers (for testing without real hardware)
# ----------------------------------------------------------------------
def delay_signal(x, delay_sec, fs):
    """Delay a signal by a fraction of a sample using a frequency-domain shift."""
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1.0 / fs)
    return np.fft.irfft(X * np.exp(-2j * np.pi * f * delay_sec), n=len(x))


def simulate_source(angle_deg, fs=16000, duration=1.0, mic_distance=0.15,
                    noise_level=0.0, seed=0):
    """Fake a two-mic recording of a noise burst coming from angle_deg."""
    rng = np.random.default_rng(seed)
    x = rng.standard_normal(int(fs * duration)) * 0.1
    tau = mic_distance * np.sin(np.radians(angle_deg)) / SPEED_OF_SOUND
    left = delay_signal(x, tau, fs)           # source on the right -> left is late
    right = x.copy()
    stereo = np.stack([left, right], axis=1)
    stereo += rng.standard_normal(stereo.shape) * noise_level
    return stereo.astype(np.float32)

# ======================================================================
# Part B: safe direction estimate + event integration
# ======================================================================

# Both numbers are UNTUNED guesses. Tune them on real recordings.
MIN_QUALITY = 2.5         # from 3 noise tests: quality 3.9 still right, 1.3 wrong
MIN_CHANNEL_DIFF = 0.05   # how different the two channels must be


def channel_difference(stereo):
    """0.0 = channels are copies of each other. Larger = more independent."""
    left = np.asarray(stereo[:, 0], dtype=np.float64)
    right = np.asarray(stereo[:, 1], dtype=np.float64)
    diff = np.sqrt(np.mean((left - right) ** 2))
    total = np.sqrt(np.mean(left ** 2)) + np.sqrt(np.mean(right ** 2)) + 1e-12
    return float(diff / total)


class DirectionEstimator:
    """
    Gives a direction only when the audio can support one.
    Result: {"direction": "left"|"right"|"front_or_back"|"unknown",
             "angle_deg": float|None, "reason": str}

    swap_channels : set True if channel 0 is the RIGHT microphone.
    mic_distance  : metres between the microphones. For the laptop this is
                    a PROVISIONAL guess, so the angle is not meaningful;
                    only the left/right/centre decision is.
    """

    def __init__(self, fs=16000, mic_distance=0.15, swap_channels=False,
                 min_rms=0.005):
        self.fs = fs
        self.mic_distance = mic_distance
        self.swap_channels = swap_channels
        self.min_rms = min_rms

    def estimate(self, audio):
        audio = np.asarray(audio)
        if audio.ndim == 1 or audio.shape[1] < 2:
            return {"direction": "unknown", "angle_deg": None, "reason": "mono_audio"}
        stereo = audio[:, :2]
        if self.swap_channels:
            stereo = stereo[:, ::-1]
        if channel_difference(stereo) < MIN_CHANNEL_DIFF:
            return {"direction": "unknown", "angle_deg": None,
                    "reason": "channels_not_independent"}
        r = estimate_direction(stereo, self.fs, self.mic_distance,
                               min_rms=self.min_rms)
        if r["direction"] == "unknown":
            return {"direction": "unknown", "angle_deg": None, "reason": "too_quiet_or_bad_input"}
        if r["quality"] < MIN_QUALITY:
            return {"direction": "unknown", "angle_deg": None, "reason": "low_quality"}
        return {"direction": r["direction"], "angle_deg": r["angle_deg"], "reason": "ok"}


def apply_direction(event, direction_result):
    """Copy of the sound event with 'direction' filled in. Same 5 keys."""
    event = dict(event)
    if event["sound_detected"]:
        event["direction"] = direction_result["direction"]
    return event


# ----------------------------------------------------------------------
# Test: run this file directly
# ----------------------------------------------------------------------
if __name__ == "__main__":
    est = DirectionEstimator()
    fake_event = {"sound_detected": True, "sound_type": "siren",
                  "direction": "unknown", "confidence": 0.9, "priority": "high"}

    print("Simulated two-mic audio (small mic noise added):")
    for angle in (-60, -30, 0, 30, 60):
        r = est.estimate(simulate_source(angle, noise_level=0.01))
        print(f"  true {angle:>4} -> {r}")

    print("\nMono audio:")
    print(" ", est.estimate(simulate_source(30)[:, 0]))

    print("\nTwo identical channels (what the laptop seems to give):")
    mono = simulate_source(0)[:, 1]
    print(" ", est.estimate(np.stack([mono, mono], axis=1)))

    print("\nHeavy noise:")
    print(" ", est.estimate(simulate_source(30, noise_level=2.0)))

    print("\nEvent with direction filled in:")
    print(" ", apply_direction(fake_event, est.estimate(simulate_source(60, noise_level=0.01))))
