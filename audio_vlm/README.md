# AGNI – audio_vlm module (Student 2)

Audio and speech/vision-language parts of the AGNI assistive glasses prototype.
This folder does **not** contain a camera, vision, gesture, motor, ESP32 or integration code.
Those belong to Student 1 / Student 3.

Status: prototype, tested on one Windows laptop only. Test numbers below are small samples
from one tester in one room, not accuracy measurements.

## 1. What is in here

```
audio_vlm/
    audio/
        microphone.py        microphone recording + continuous stream
        sound_detection.py   YAMNet sound classification, priorities, event dict, AudioProcessor
        sound_direction.py   left/right estimate from two microphones (GCC-PHAT)
    vlm/
        wake_word.py         "Hey AGNI" wake word (OpenWakeWord)
        speech_recognition.py  Faster-Whisper speech to text + record_question()
        scene_description.py   Gemini scene description (VLMProcessor)
        text_to_speech.py      Windows speech output (SpeechOutput)
        models/
            hey_clem.onnx        trained wake-word model (name comes from the training notebook)
            hey_clem.onnx.data   weights file - MUST stay next to the .onnx, do not rename
    main.py                  demo of these modules only (not the integration)
    requirements.txt
    .env.example
    README.md
```

## 2. Install

Tested with: Windows, Python 3.14.0.

```bash
pip install -r audio_vlm/requirements.txt
```

First run downloads models from the internet once:
- YAMNet (ONNX, community conversion `audiomagic/yamnet-onnx` on Hugging Face), about 16 MB
- Whisper "small" via Faster-Whisper (several hundred MB)

### API key (VLM only)

The VLM needs a Gemini API key in an environment variable. **Never put the key in code or commit it.**

PowerShell, current window only:

```powershell
$env:GEMINI_API_KEY = "your-key-here"
```

Optional: `$env:AGNI_VLM_MODEL = "model-name"` to override the default model
(`gemini-3.5-flash-lite`). Model names and free-tier limits change; check Google's current docs.

## 3. Interfaces and data formats

All functions return plain Python types (JSON-safe). All audio is mono 16 kHz float32 unless stated.

### 3.1 Sound events: `AudioProcessor` (sound_detection.py)

```python
from sound_detection import AudioProcessor

# Laptop microphone array (stereo, gives left/right):
ap = AudioProcessor(device=25, mic_rate=48000, mic_channels=2, swap_channels=True)
# Single microphone (direction is always "unknown"):
ap = AudioProcessor()

with ap:
    ap.calibrate()                 # stay quiet ~4 s; sets the direction noise gate (stereo only)
    for event in ap.listen():      # yields only NEW events (cooldown applied)
        ...
    event = ap.process_audio()     # or analyse the latest window once (no cooldown)
```

Event dictionary (always these 5 keys):

```python
{
    "sound_detected": True,
    "sound_type": "siren",          # vehicle_horn | siren | alarm | doorbell | dog_bark | human_speech | None
    "direction": "left",            # left | right | front_or_back | unknown
    "confidence": 0.86,             # model score 0-1 (not a calibrated probability)
    "priority": "high"              # high | medium | low | none
}
```

No sound: `{"sound_detected": False, "sound_type": None, "direction": "unknown", "confidence": 0.0, "priority": "none"}`.

- Priorities: vehicle_horn, siren, alarm = high; doorbell, dog_bark = medium; human_speech = low.
- Cooldowns per sound type: high 5 s, medium 10 s, low 30 s. siren and alarm share one cooldown.
- Window 2 s, analysed every 0.5 s. Analysis took about 120 ms per window on the test laptop.
- `process_audio(audio)` with an array: the array must be in the microphone's own format (mic_rate, mic_channels).
- Thresholds and the label groups are in `SOUND_GROUPS` (sound_detection.py). They are untuned starting values.

### 3.2 Direction (sound_direction.py)

`DirectionEstimator(fs, mic_distance, swap_channels, min_rms).estimate(stereo)` takes an array of shape
(samples, 2) and returns `{"direction": ..., "angle_deg": float|None, "reason": str}`.
`reason` is `ok`, `mono_audio`, `channels_not_independent`, `low_quality` or `too_quiet_or_bad_input`.
Direction is `"unknown"` whenever the audio cannot support an answer.
`apply_direction(event, result)` fills the direction of an event.

### 3.3 Wake word (wake_word.py)

```python
from wake_word import create_agni_detector
detector = create_agni_detector(threshold=0.5)
result = detector.wait_for_wake_word(timeout=None, cue=None)
# -> {"wake_word": "hey_agni", "score": 0.81}  or None on timeout
```

`cue="text"` waits about 1.1 s for the microphone to start, then prints the cue (used in tests).

### 3.4 Speech to text (speech_recognition.py)

```python
from speech_recognition import SpeechRecognizer, record_question
audio = record_question()            # records one question, stops when the speaker stops
                                     # -> 16 kHz float32 array, or None if nobody spoke
rec = SpeechRecognizer("small")
rec.transcribe(audio, language="en") # "en", "hi" or None (auto-detect)
# -> {"text": "...", "language": "en", "language_probability": 0.92}
```

`record_question(max_seconds=8, start_timeout=5, end_silence=1.0, threshold=0.01)`.
The threshold 0.01 was chosen from this laptop's microphone levels (quiet room about 0.0002, speech 0.02-0.07).

### 3.5 Scene description (scene_description.py)

```python
from scene_description import VLMProcessor
vlm = VLMProcessor()
r = vlm.describe_scene(image, "What is in front of me?", language="en")  # en | hi | hinglish
# -> {"ok": True, "description": "...", "language": "en", "model": "...", "latency_sec": 1.8, "error": None}
```

- `image`: a file path, JPEG/PNG bytes, or a NumPy array. Arrays are assumed to be **OpenCV BGR, uint8, HxWx3**.
  Confirm this matches Student 1's camera frame format.
- Never raises: on failure `ok` is False and `error` has the reason. Each request has a 15 s timeout, one retry on
  a "server busy" (503) error, then a fallback model.
- The model is instructed to: answer in at most 2 short sentences, give left/right/ahead positions, use cautious
  wording, never give numeric distances, never say a route is safe, and say so when the image is unclear.
  This is a prompt, not a guarantee. **Do not treat the VLM output as a safety check.**

### 3.6 Speech output (text_to_speech.py)

```python
from text_to_speech import SpeechOutput
SpeechOutput().speak("Table ahead.", language="en", rate=0)
# -> {"ok": True, "voice": "Microsoft David Desktop", "voice_found": True, "error": None}
```

Windows built-in voices, offline. `speak` blocks until finished and never raises.

## 4. How to test each part (from the repository root)

| Part | Command | What to check |
|---|---|---|
| Microphone | `python audio_vlm/audio/microphone.py` | peak above 0.05 when speaking, silent recording gives looks_silent True |
| Sound events (live) | `python audio_vlm/audio/sound_detection.py` | siren/horn clips produce events; silence produces none |
| Direction (simulated) | `python audio_vlm/audio/sound_direction.py` | simulated left/right sources come out left/right |
| Wake word | `python audio_vlm/vlm/wake_word.py` | menu 1 = hit rate, menu 2 = false wakes |
| Speech to text | `python audio_vlm/vlm/speech_recognition.py` | question is transcribed; silence gives "No speech heard." |
| Scene description | `python audio_vlm/vlm/scene_description.py` | answers, refuses distances and safety judgements |
| Speech output | `python audio_vlm/vlm/text_to_speech.py` | you hear the English sentence |
| Demo | `python audio_vlm/main.py` | 1 = sound events, 2 = wake word, question, answer, speech (still image, no camera) |

## 5. Test results so far (one Windows laptop, one tester, small samples)

| Component | Result |
|---|---|
| Sound classification | siren, vehicle horn, alarm and speech were detected in every clip tried (scores 0.5-0.98), played from a phone speaker next to the microphone |
| Doorbell | detected in 1 of 2 different clips |
| Dog bark | detected in 1 of 4 clips. **Unreliable.** |
| Clapping | not recognised as a clap (no false alarm) |
| Sound direction (laptop mic array, device 25, 48 kHz stereo) | 12/12 correct left/centre/right in an offline test and all live siren/horn events correct in a quiet room, phone about 30 cm away |
| Wake word "Hey AGNI" said as "UG-nee" | tester 17/21 (81%) with the startup cue; a teammate 9/10; "AG-nee" 6/10 |
| Wake word false wake-ups | 0 in a 2-minute test with talking, a video, "hey Google", "hey ugly". A longer test is still to do. |
| Speech to text | English correct; Hindi understandable with some spelling errors. About 3 s for a 5 s clip with a forced language, 5-6 s with auto-detect |
| Scene description | 1.3-7 s per answer. Distance and safety questions were refused in the one photo tested. English, Hindi and Hinglish answers were fluent. |
| Speech output | English works. No Hindi voice on the test laptop. |

## 6. Known limitations (please read before integrating)

1. **Direction needs two microphones.** One microphone cannot give direction (output is `unknown`).
   Two microphones can only tell left from right; front and back cannot be separated (reported as `front_or_back`).
   Front/back would need at least three microphones not in a line. Direction was tested only on the laptop's
   built-in array (Windows device 25 at 48 kHz, channels swapped), with simulated audio and in a quiet room.
   The device number can change between machines and when Bluetooth devices connect. The microphone spacing
   of the final glasses is unknown, so `mic_distance` is a placeholder and angles are not meaningful.
2. **Sound classification** was only tested with YouTube-style clips played from a phone, not with real street noise.
   Dog barking and doorbells are unreliable. Thresholds are untuned guesses.
3. **Wake word** misses roughly 1 in 5 attempts in our tests, and was trained only on synthetic voices for the
   pronunciation "UG-nee". False wake-ups per hour are unknown. Each call to `wait_for_wake_word` opens a new
   microphone stream, and the first second of a fresh stream is nearly silent on the test laptop.
   **In the final assistant keep one stream open continuously**, or the start of the phrase is lost.
4. **Speech recognition** can invent text on non-speech sounds (humming gave nonsense) and Hindi spelling is imperfect.
5. **The VLM can be wrong, including left and right.** In one test two answers about the same photo put an object
   on opposite sides. **Do not use VLM positions to trigger vibration or navigation.** Student 1's vision module
   owns left/centre/right and obstacles. Never present a VLM answer as a safety judgement.
6. **VLM availability:** the larger model tried (gemini-3.8-flash) timed out; the default is a lighter model.
   Free-tier limits and model names change over time. Answers can take several seconds, so the assistant should
   say something while waiting and report errors aloud.
7. **Text-to-speech:** Windows only. The test laptop had only English voices, so Hindi speech was silent and
   Hinglish was read by an English voice and was not clear. A Hindi voice would have to be installed.
8. **Python/packages:** tested on Python 3.14.0 on Windows only. Packages that ship prebuilt wheels per Python version
   (CTranslate2, OpenCV) worked on 3.14 here; other Python versions or operating systems were not tested.

## 7. Privacy

- Wake-word detection, sound classification and speech recognition run on the laptop; microphone audio is not
  sent anywhere.
- **Each scene description sends one camera image and the question text to Google's Gemini API.** The images can
  show faces, documents and private places. Do not use the free tier for sensitive images and check Google's
  current terms before real use.
- Models download from Hugging Face on first use.

## 8. Notes for Student 3 (integration)

- Call `AudioProcessor.listen()` in its own loop/thread; it yields events you can map to vibration patterns.
  This module does not control motors.
- Call the VLM only after the wake word and a recognised question, passing the current camera frame from
  Student 1's pipeline. Check `result["ok"]` before speaking `result["description"]`.
- Call `SpeechOutput().speak(text, language)` for any text, including gesture text from Student 1.
- The wake word, sound listening and speech-to-text all use the microphone. Only one program can open a given
  microphone device at a time on Windows, so decide how they share it (for example one stream feeding all).
- Do not commit API keys. `.env.example` shows the variable name only.
