# AGNI integration (Student 3)

This folder connects Student 1's module (`vision_gesture/`) and Student 2's module
(`audio_vlm/`) into one application. It only **calls** their existing functions. It does not
copy or change their code.

AGNI is a prototype. It is **not a safety device** and must not be relied on for walking.

## What it does

| Function | Flow |
|---|---|
| A. Visual assistance | camera, YOLO, direction, navigation message, speech |
| B. Scene description | "Hey AGNI", question, fresh camera frame, VLM, speech |
| C. Gesture and sign to speech | gesture text (or a recorded sign) is spoken |
| D. Audio to vibration | sound event, vibration command (simulated, no motors yet) |
| E. Output priority | one speech queue, urgent messages first, no overlapping speech |

## Files

| File | Job |
|---|---|
| `main.py` | the central controller: starts modes, routes results, shuts down safely |
| `module_manager.py` | one worker per module (camera, navigation, gestures, signs, sounds, "Hey AGNI") |
| `output_manager.py` | speech priority queue, repeat control, vibration commands |
| `config.py` | every setting in one place |
| `requirements.txt` | the two students' requirements, combined without changes |

## Modes

Switch on in `config.py` (`MODE_VISUAL`, `MODE_HEARING`, `MODE_SPEECH`) or on the command line.
They can be combined.

| Mode | Contains |
|---|---|
| visual | camera, navigation, "Hey AGNI" scene description, voice output |
| hearing | environmental sounds, vibration output |
| speech | gestures, sign recording, speech output |

```
python integration\main.py                          (modes from config.py)
python integration\main.py --modes visual,hearing
python integration\main.py --modes speech --language hi
```

Keys while running: `s` = record a sign, `q` = quit. Ctrl+C also quits.

## Priorities (lower number = more urgent)

1. Obstacle warning  2. Important sound  3. Gesture text  4. Scene description and error messages  5. Routine

- Only one sentence is spoken at a time. Student 2's `speak()` cannot be interrupted, so an urgent
  message waits for the sentence already being spoken, then goes first.
- A newer navigation message replaces an older one that is still waiting.
- The same message is not repeated within its cooldown (`config.py`).
- Vibration never waits for speech.
- People (`person`) are deliberately **not** treated as obstacles (`IGNORED_OBJECTS` in `config.py`).

## Setup from scratch (Windows, Python 3.11)

Run from the repository root.

```
py -3.11 -m venv venv
venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r integration\requirements.txt
python -c "from openwakeword.utils import download_models; download_models()"
```

Then:

1. **Gemini key** (needed only for scene description). Never put it in a file or on GitHub.
   ```
   $env:GEMINI_API_KEY = "your-key-here"
   ```
   It lasts for that PowerShell window only.
2. **Microphone settings.** In Windows Sound settings, turn off "Audio enhancements" for the
   microphone. On the test laptop, noise suppression removed sirens and horns completely
   (peak 0.0000) while speech was normal.
3. **Device number.** Run `python audio_vlm\audio\microphone.py` and check the device list.
   Set `SOUND_DEVICE` in `config.py` to your microphone (the test laptop used 1).
4. The first run downloads models (YOLO, YAMNet, Whisper "small"). Stay online.
5. Run `python integration\main.py`.

See `docs/DEPENDENCIES.md`, `docs/TESTING.md` and `docs/NOTES_FOR_STUDENTS.md`.

## Error handling

A module that cannot start is switched off with a plain message (printed and spoken). The others keep
running. Handled: camera unavailable or stopped, microphone unavailable, model load failure,
missing library, internet or VLM failure, speech output failure, invalid module output.

## Known limits

- Windows only for speech output (Student 2's text-to-speech uses Windows voices).
- Only English voices on the test laptop, so spoken Hindi is silent. Hindi text is produced.
- No sound direction on the test laptop (mono audio). Left/right was tested only with simulated events.
- The microphone may pick up AGNI's own speech. Not yet measured.
- Vibration is a software simulator. No ESP32 or motor code yet.
- The VLM can be wrong. Never treat its answer as a safety check.