# Dependencies

Checked on one Windows laptop with **Python 3.11.9**. Student 2 tested her module on Python 3.14.0.
Both modules' requirements were installed into one environment and every library imported.

## Combined file

`integration/requirements.txt` includes the two students' files unchanged. Nothing was upgraded.
The exact versions that worked are saved in `integration/requirements-lock.txt`
(made with `pip freeze`).

## Versions seen on the test laptop

| Library | Version | Used by |
|---|---|---|
| opencv-python | 4.14.0.94 | both |
| opencv-contrib-python | 4.14.0.94 | Student 1 |
| numpy | 2.4.6 | both |
| ultralytics | 8.4.250 | Student 1 |
| mediapipe | 1.5.0 | Student 1 |
| scikit-learn | 1.9.1 | Student 1 |
| joblib | 1.6.0 | Student 1 |
| sounddevice | 0.5.6 | Student 2 |
| scipy | 1.17.1 | Student 2 |
| onnxruntime | 1.32.0 | Student 2 |
| huggingface_hub | 2.8.0 | Student 2 |
| openwakeword | 0.6.0 | Student 2 |
| faster-whisper | 1.2.1 | Student 2 |
| google-genai | 3.12.0 | Student 2 |
| torch, torchvision | 2.16.0, 0.29.2 | not in either requirements file. Installed along with the listed libraries (probably through ultralytics, not checked). Large download |

The lock file has 76 lines, because it also holds every indirect dependency (for example matplotlib,
tokenizers, av, ctranslate2). It has no local file paths.

## Findings

| Item | Finding |
|---|---|
| Duplicates | `opencv-python<5` is in both files (identical, harmless). Student 1 also lists `opencv-contrib-python<5` next to it. |
| Version conflicts | None seen on this machine. |
| Unpinned | Both requirement files have no version numbers, so a future install may get different versions. Use the lock file to repeat this setup. |
| Possibly unnecessary | `opencv-contrib-python`. The files read use only core OpenCV functions. Student 1 should confirm before it is removed. Installing both OpenCV packages can break `cv2` on some machines. It did not here. |
| Missing from the README | OpenWakeWord needs a one-time download of its helper models: `python -c "from openwakeword.utils import download_models; download_models()"`. Without it the wake word fails to load. |
| Not Python packages | Windows PowerShell and Windows built-in voices (text to speech). Models downloaded on first use: YOLO (`yolo26n.pt`), YAMNet, Whisper "small". |
| One-time Windows block | On first import, `faster_whisper` was blocked once with "An Application Control policy has blocked this file". The same import worked later without any change. The cause was not found. |

## Secrets

The Gemini API key is read from the `GEMINI_API_KEY` environment variable only.
It must never be written in source files, committed to GitHub, or pasted in chat.


## Hardware (optional)

- `pyserial==3.5` (installed in the venv, needed only with the ESP32 vibration unit). Listed in `integration/requirements-hardware.txt`.
- Arduino IDE 2.3.11 with the "esp32 by Espressif Systems" board package **2.0.17**. Version 4.0.0 fails to link when the Windows user folder name contains a space.