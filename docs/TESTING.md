# Testing report (integration)

One Windows laptop, Python 3.11.9, one tester (Student 3), small samples. **No accuracy figures were
measured.** Numbers below are what was observed, not performance claims.

Status words: **Observed** = seen on the laptop with the real parts. **Offline only** = tested
with fake camera, microphone or models (`tests/test_system_offline.py`, 27 checks). On the laptop the
first version scored 25 of 26: check C6 failed because the test waited too briefly for Windows
beeps to finish (a test timing error, not a code error). The test was fixed, and **27 of 27 passed on
the laptop** (21 Dec, 12:34). In that run the controller test also started all six real parts
(camera, navigation, hey agni, sounds, gestures, signs) and shut down cleanly.
**Not run** = still to do.

## The 14 required scenarios

| # | Scenario | Status | Evidence |
|---|---|---|---|
| 1 | Obstacle in centre | Observed | Live navigation test and full run: "Obstacle ahead. Move slightly ..." |
| 2 | Alternative direction suggested | Observed | "Move slightly left" and "Move slightly right" both appeared |
| 3 | Both sides blocked | Observed | "Obstacle on both sides. Please stop." (full run, 11:30:18) |
| 4 | Scene description | Observed | Full run: "Hey AGNI", question "Am I in trouble?", answer in 4.7 s: it said it cannot judge trouble from a photo and described what was visible. Earlier VLM-only test: 1.3 to 4.6 s |
| 5 | User speaks in Hindi | Partly observed | Hindi question recognised in 1.7 s (3.4 s clip) with one spelling slip. Hindi VLM answer in Devanagari. **Spoken Hindi is silent**: no Hindi voice installed. Not run through the full app |
| 6 | HELP gesture | Observed | `HELP -> 'I need help'` spoken in the full run. YES, NO, HELLO and STOP also recognised |
| 7 | Vehicle horn | Observed earlier | `vehicle_horn` events (confidence 0.63 to 0.92) in the sound and microphone-sharing tests. No horn in the full run |
| 8 | Sound from left | **Not run on real audio** | The laptop gives no usable direction. Only simulated events: a left event vibrates the left motor |
| 9 | Sound from right | **Not run on real audio** | Same. A right event vibrates the right motor |
| 10 | Vibration event generated | Observed (simulated) | `VIBRATION:` lines in the full run: 3 pulses for alarms, 1 pulse for the doorbell |
| 11 | Multiple events together | Observed | Full run: navigation, sounds, gestures, a spoken question and sign recordings in one session, no crash, clean shutdown. Offline: vibration immediate, obstacle spoken before gesture |
| 12 | Camera fails | Observed | `CAMERA_INDEX = 5` (the laptop has 2 camera devices): "could not open the camera", `PROBLEM: The camera is not available...`, "Nothing could be started", clean stop. Whether the spoken message was heard was not recorded. A bug was found here: the closing stop signal skipped the last waiting message. Fixed with `drain()`, verified offline (I1) |
| 13 | Microphone fails | Observed | `SOUND_DEVICE = 99`: "could not start the microphone..." and the program continued |
| 14 | Internet fails | Partly observed | Real test, Wi-Fi off: no answer was given. Wi-Fi back on: it answered again. **Whether the spoken error message was heard is not recorded yet.** Offline with a fake VLM failure: spoken "Please check the internet connection" |

## Full run, 11:28 to 11:31 (`docs/full_run_log.txt`)

All six parts started: camera, navigation, hey agni, sounds, gestures, signs.

| Observed | Detail |
|---|---|
| Question flow | 1 wake word, 1 question, 1 answer in 4.7 s |
| Gestures | YES, NO, HELP, HELLO, STOP each spoken once |
| Signs | 3 recordings. 1 gave text ("How are you"). The other 2 printed no result: probably "not sure", but the code did not log it then. It prints the result now |
| Navigation | Messages changed between left and right within 2 s (11:29:57 to 11:29:59), as predicted in `NOTES_FOR_STUDENTS.md` |
| Shutdown | `AGNI stopped.` with no errors |

## Bug found in the full run: AGNI heard its own beeps

6 `alarm (high)` events and 1 `doorbell` event appeared during the question and sign recordings, each
right after one of AGNI's own beeps (for example `wake word heard` then `alarm`). Each made the
simulated motors vibrate. **Fix:** after a beep, `alarm` and `doorbell` events are ignored for 3 seconds
(`BEEP_MUTE_TYPES`, `BEEP_MUTE_SECONDS` in `config.py`). Sirens and horns are not ignored. Verified
offline (checks H1 to H4). **Verified on the laptop** in the second full run
(`docs/full_run_log2.txt`): `SOUND ignored: doorbell right after AGNI's own beep`, and no false alarm
vibrations during the question. Trade-off: a real alarm
inside that 3 s window is missed once, and is detected again after Student 2's 5 s cooldown if it
keeps sounding.
Whether AGNI's spoken voice triggers the wake word or sound events was not seen in this log. Not measured.

## Second full run, 11:37 (`docs/full_run_log2.txt`)

One question: "I am feeling hungry. Can I eat food nearby?". The answer took 2.69 s: it said it cannot
determine that from the photo, then described what was visible. Gestures STOP, YES and HELLO were
spoken. No sign was recorded in this run. No false alarm vibration. The own-voice question (does AGNI's
spoken voice trigger the wake word or sound events) was not seen in this log either.

## Sign recognition, keypress (21 Dec, 12:4x, Student 3 as signer)

| Signed | AGNI returned | Confidence |
|---|---|---|
| Good afternoon | Good afternoon | 0.41 |
| How are you | How are you | 0.54 |

Two samples. This is **not an accuracy figure**. The confidence values are the model's vote share and
are low. Student 1 measured about 89% in cross-validation on the dataset (her README, with the caution
that signers may repeat between training and testing).

## Other measurements seen

| Item | Observed |
|---|---|
| Navigation speed | 503 results in 40 s (about 12.6 per second) |
| Wake word, alone | 4 hits in the first 6 attempts, scores 0.72 to 0.91 (the final count was not recorded) |
| Wake word and sound listener together, 60 s | no errors, 7 wake detections and 14 sound events |
| Speech recognition | 1.7 s for a 3.4 s Hindi clip |

## Findings that matter

1. **Windows noise suppression removed sirens and horns.** Peak was 0.0000 with a loud siren, normal
   for speech. After turning "Audio enhancements" off, sirens and horns were detected.
2. **No left/right on this laptop.** Device 1 gives two near-identical channels
   (`channels_not_independent`). Other drivers failed to open or recorded silence. Scenarios 8 and 9
   need two real microphones, so they belong to the hardware phase.
3. **Flickering navigation messages** and a left/right flip near the middle of the frame (see
   `NOTES_FOR_STUDENTS.md`).
4. **AGNI's own beeps were detected as alarms** (above).
5. People are ignored as obstacles on purpose (`IGNORED_OBJECTS`).

## Still to run (before calling software complete)

| Test | How |
|---|---|
| 14 Internet fails | Start the full app, turn Wi-Fi off, say "Hey UG-nee", ask a question. Expect "I could not get a description. Please check the internet connection" within about 30 s. Turn Wi-Fi on and ask again |
| More signs (optional) | A few more recordings of different greetings, each noted as "signed X, got Y" |
| Own voice | While AGNI speaks (for example a long answer), note whether the wake word or a sound event fires by itself |

## Commands

```
python tests\test_system_offline.py          offline checks, no camera or microphone needed
python tests\check_output_manager.py         priority, repeats, vibration
python tests\check_smoother.py               navigation smoothing
python tests\check_vision.py                 camera, YOLO, hand detection
python tests\check_sound.py 1 1              sound listener, device 1, one channel
python tests\check_mic_sharing.py            wake word and sound listener together
```

## Own-voice check (full_run_log4.txt)

Finding: during the first question, AGNI's own speech ("Hello" from a gesture, "Obstacle ahead" from navigation) was recorded as part of the question. The question was transcribed as 'Hello. Obstacle ahead.' instead of what the user said.

Fix (integration only, no student module changed): while a question is being recorded, gesture and routine speech is held back, and a sentence already being spoken finishes before the beep. Obstacle alerts are never held back. Offline checks K1-K5 cover this (33 of 33 pass).

Not concluded: the two `dog_bark` vibrations in that run happened while AGNI was saying "Hello" and while the user was talking, so they cannot be blamed on AGNI's voice or on the user. To be measured with a repeat run, noting what was happening at each sound line.

Wake word: 2 wake-word detections, both followed by a question, no extra detections.

## Urgent alerts interrupt long speech (K6-K10)

Problem: an obstacle warning had to wait until a long scene description finished (10-15 s).
Fix: Student 2 added `SpeechOutput.stop()` (the only change to their code, in `audio_vlm/vlm/text_to_speech.py`, with the student's permission). The OutputManager calls it when an obstacle alert arrives while a lower-priority sentence is being spoken. An obstacle alert is never cut off by a gesture or another alert. Offline checks K6-K10 cover this with a fake speaker and a fake process. The real Windows behaviour (speech actually stops) must be confirmed on the laptop.

## Hardware stage 1: vibration motors (2026-12-21)

Setup: ESP32 DevKit on COM5 over USB, Arduino core esp32 2.0.17 (core 4.0.0 failed to link because the Windows user folder name has a space), BC547 on the left motor and 2N3904 on the right motor, 1 k resistors, 1N4007 diodes, motors on the 3V3 pin.

| Check | Result |
| --- | --- |
| Serial Monitor: PING / `V 1 0 400` / HELLO | PONG / OK / ERR |
| `tests\check_vibration_hardware.py COM5`, 20 random left/right/both buzzes | 20 of 20 correct (reported by the tester, who felt each buzz) |
| Delay from the printed `VIBRATION:` line to the buzz | Not measured yet |
| Both motors starting together without the ESP32 resetting | Not reported yet |

Not yet done: AGNI live run with `--vibration-port COM5`, worn on the frame, camera on the frame, stereo sound direction, full scenario run.

### AGNI main run with real motors (hearing mode, `--vibration-port COM5`, 2026-12-21 22:48)

Log: `docs/full_run_log7.txt`. A siren was detected three times (high priority, direction unknown); each sent the both-motors pattern [200, 100, 200, 100, 200] ms. The tester felt both motors buzz. The laptop microphone has no left/right information, so both motors are the expected result. Not yet tested: unplugging the USB cable while AGNI runs.

Pattern change (2026-12-21): sirens, horns and other high-priority sounds now buzz as short, short, long: [200, 100, 200, 100, 600] ms (requested by the tester). The run above used the earlier [200, 100, 200, 100, 200] pattern. To be felt again on the motors.

## Navigation vibration (added 2026-12-21)

The motor on the side to move toward buzzes: "Move slightly left" -> left motor, "Move slightly right" -> right motor, "stop" messages -> both. Side = two quick pulses [100, 80, 100] ms, stop = one long buzz [700] ms, so it feels different from the siren pattern (short, short, long). The same direction repeats at most every 2 s; a changed direction buzzes at once; a running siren pattern is not cut off. Switch off with `VIBRATE_NAVIGATION = False` in `config.py`. People are still ignored as obstacles.

Offline checks M1-M7 pass (52 of 52). Live check on the motors and in a room: to be done. Watch for rapid left/right alternation when an obstacle sits near the centre of the view (Student 1's left/right rule, see NOTES_FOR_STUDENTS.md).