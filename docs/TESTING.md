# Testing report (integration)

One Windows laptop, Python 3.11.9, one tester (Student 3), small samples. **No accuracy figures were
measured.** Numbers below are what was observed, not performance claims.

Status words: **Observed** = seen on the laptop with the real parts. **Offline only** = tested
with fake camera, microphone or models (`tests/test_system_offline.py`, 22 checks. All passed when run in a Linux
test environment. Re-run on the laptop and record the result here). **Not run** = still to do.

## The 14 required scenarios

| # | Scenario | Status | Evidence |
|---|---|---|---|
| 1 | Obstacle in centre | Observed | Live navigation test: "Obstacle ahead. Move slightly ..." spoken |
| 2 | Alternative direction suggested | Observed | Messages "Move slightly left" and "Move slightly right" appeared |
| 3 | Both sides blocked | Observed | "Obstacle on both sides. Please stop." appeared |
| 4 | Scene description | Observed in parts | VLM alone: 3 questions answered in 1.3 to 4.6 s, on a drawn illustration, not a real room. Full "Hey AGNI" run: tester reported it worked, no log kept. Offline flow: pass |
| 5 | User speaks in Hindi | Partly observed | Hindi question recognised in 1.7 s (3.4 s clip) with one spelling slip. Hindi VLM answer in Devanagari. **Spoken Hindi is silent**: no Hindi voice installed |
| 6 | HELP gesture | Observed | `HELP -> 'I need help'` spoken. All five gestures were recognised in the live test |
| 7 | Vehicle horn | Observed | `vehicle_horn` events (confidence 0.63 to 0.92) with microphone enhancements off |
| 8 | Sound from left | **Not run on real audio** | The laptop gives no usable direction (see below). Only simulated events tested: left event makes the left motor vibrate |
| 9 | Sound from right | **Not run on real audio** | Same. Simulated right event makes the right motor vibrate |
| 10 | Vibration event generated | Observed (simulated) | `VIBRATION:` lines for sirens and horns (3 pulses), doorbell (1 pulse), none for speech |
| 11 | Multiple events together | Observed in parts | Wake word and sound listener ran together for 60 s (7 wake detections, 14 sound events, no errors). Offline: vibration immediate, obstacle spoken before gesture |
| 12 | Camera fails | Offline only | Fake camera: user is told. Real unplugged-camera test not run |
| 13 | Microphone fails | Observed | `SOUND_DEVICE = 99`: "could not start the microphone..." and the program continued |
| 14 | Internet fails | Offline only | Fake VLM failure: spoken "Please check the internet connection". Real test not run |

## Measurements seen

| Item | Observed |
|---|---|
| Navigation speed | 503 results in 40 s (about 12.6 per second) |
| Navigation flicker | Message changed several times per second while the object moved. Smoothing added (0.7 s vote) |
| Wake word, alone | 4 hits in the first 6 attempts, scores 0.72 to 0.91 (the final count was not recorded) |
| Wake word and sound listener together, 60 s | no errors |
| Sound events, mono | 2 sirens and 3 horns detected in one 40 s run (confidence 0.63 to 0.95) |
| Speech recognition | 1.7 s for a 3.4 s Hindi clip |
| Scene description | 1.29 to 4.58 s |

## Findings that matter

1. **Windows noise suppression removed sirens and horns.** Peak was 0.0000 with a loud siren, normal
   for speech. After turning "Audio enhancements" off, sirens and horns were detected.
2. **No left/right on this laptop.** Device 1 gives two near-identical channels
   (`channels_not_independent`). Other drivers failed to open or recorded silence. Scenarios 8 and 9
   need two real microphones, so they belong to the hardware phase.
3. **Flickering navigation messages** and a left/right flip near the middle of the frame (see
   `NOTES_FOR_STUDENTS.md`).
4. People are ignored as obstacles on purpose (`IGNORED_OBJECTS`).

## Still to run (before calling software complete)

| Test | How |
|---|---|
| 12 Camera fails | Start `python integration\main.py --modes visual`, then unplug a USB camera (or cover and block it). Expect a spoken message and no crash. A laptop's built-in camera cannot be unplugged: instead set `CAMERA_INDEX = 5` in `config.py`, run, and expect "The camera is not available". Change it back afterwards |
| 14 Internet fails | Start the full app, turn Wi-Fi off, say "Hey UG-nee", ask a question. Expect "I could not get a description. Please check the internet connection" within about 30 s |
| Full run with a log | `python integration\main.py \| Tee-Object -FilePath docs\full_run_log.txt`, then walk through scenarios 1 to 7 and 10 and save the log |
| Self-hearing | While AGNI speaks, note whether the wake word or a sound event fires by itself |
| Signs | Press `s`, sign one of the nine greetings. Note result and any version warning from scikit-learn |

## Commands

```
python tests\test_system_offline.py          offline checks, no camera or microphone needed
python tests\check_output_manager.py         priority, repeats, vibration
python tests\check_smoother.py               navigation smoothing
python tests\check_vision.py                 camera, YOLO, hand detection
python tests\check_sound.py 1 1              sound listener, device 1, one channel
python tests\check_mic_sharing.py            wake word and sound listener together
```