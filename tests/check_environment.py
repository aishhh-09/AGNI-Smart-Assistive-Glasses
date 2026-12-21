"""Checks that the libraries needed by both modules can be imported."""
import importlib
import sys

PACKAGES = ["cv2", "numpy", "ultralytics", "mediapipe", "sklearn", "joblib",
            "sounddevice", "scipy", "onnxruntime", "huggingface_hub",
            "openwakeword", "faster_whisper", "google.genai"]

print("Python", sys.version)
failed = []

for name in PACKAGES:
    try:
        module = importlib.import_module(name)
        print(f"OK    {name} {getattr(module, '__version__', '')}")
    except Exception as error:
        print(f"FAIL  {name}: {error}")
        failed.append(name)

print("All imports worked." if not failed else f"Problems with: {failed}")