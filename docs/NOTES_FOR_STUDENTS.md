# Notes for Student 1 and Student 2

Integration did not change either module. These are things found while connecting them. Nothing
below has been changed without the owner's permission. Items marked "code reading" were seen in the
code but not tested.

## Student 1 (vision_gesture)

| # | Finding | Suggestion |
|---|---|---|
| 1 | Navigation messages flicker (several changes per second while an object moves). In `build_navigation_output`, when both sides are clear the direction is `left if centre >= frame_width / 2 else right`. An object near the middle flips between left and right with tiny changes | A small hysteresis: keep the previous direction unless the object is clearly past the middle line |
| 2 | `is_blocking()` counts every `person` as an obstacle, even at LOW risk. Integration removes people before the hazard rules run (`IGNORED_OBJECTS`) | Decide whether a person rule is wanted inside the module |
| 3 | `requirements.txt` lists both `opencv-python` and `opencv-contrib-python`. Both installed fine here, but together they can break `cv2` on some machines | Confirm whether `opencv-contrib-python` is needed (code reading: only core `cv2` functions are used) |
| 4 | The 0.5 s "old detections" history for movement lives inside `run_hazard_analysis()` together with the video window, so integration repeats about eight lines | Optional: a reusable function or class for it |
| 5 | The sign model is loaded inline inside `test()`, and signs need a recorded sequence | Optional: a small loader function. Integration uses a keypress and records 5 seconds |
| 6 | Comment says "ignore detections below 50% confidence" but `CONFIDENCE_THRESHOLD = 0.6` | Fix the comment or the value |
| 7 | `yolo26n.pt` downloads into whatever folder the program is run from | Add it to `.gitignore` |

## Student 2 (audio_vlm)

| # | Finding | Suggestion |
|---|---|---|
| 1 | `SpeechOutput.speak()` blocks and cannot be stopped. An urgent message must wait for the sentence being spoken | Add a `stop()` method. Integration then interrupts lower-priority speech. Needs her permission |
| 2 | README does not mention OpenWakeWord's one-time `download_models()`. Without it the wake word fails to load | Add the command to the install steps |
| 3 | On the integration laptop Windows noise suppression removed sirens and horns completely (peak 0.0000), and the 2-channel mode gave two near-identical channels (`channels_not_independent`), so no direction | Add a note: turn off audio enhancements, check the channels first |
| 4 | `STEREO_DEVICE = 25` is hardcoded in `main.py`. The integration laptop has devices 0 to 19 | Leave as is. Integration keeps the number in `config.py` |
| 5 | README says `record_question` threshold is 0.01, the code default is 0.005 | Make them match |
| 6 | `main.py` uses `vlm/test_images/room.jpg`, which is not in the repository | Add a sample image or change the text |
| 7 | `wait_for_wake_word` opens a new microphone stream every call, with about 1 s of near silence at the start | Optional: support one continuous stream. Integration listens in 30 s rounds |
| 8 | No Hindi Windows voice on the integration laptop, so Hindi speech is silent | Say how a Hindi voice should be installed |
| 9 | Code reading: if the microphone disappears while `AudioProcessor.listen()` runs, `process_audio()` returns "no sound" forever and does not raise an error | Optional: raise an error or expose a "no audio for N seconds" signal |
| 10 | The speaker's output can reach the microphone. Whether AGNI triggers itself is not yet measured | Report after the full test |

## Permission needed before any change

Student 2: item 1 (`stop()`). Student 1: item 1 (hysteresis).
Neither blocks the hardware phase.