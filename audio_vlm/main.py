"""
audio_vlm/main.py - demo of Student 2's modules (audio + VLM). Not the integration.
Run from the repo root:  python audio_vlm/main.py
"""
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "audio"))
sys.path.insert(0, str(HERE / "vlm"))

# ---- settings ---------------------------------------------------------
STEREO_DEVICE = 25     # laptop mic-array device number (run list_devices to check)
TEST_IMAGE = HERE / "vlm" / "test_images" / "room.jpg"
WHISPER_LANG = {"en": "en", "hi": "hi", "hinglish": "hi"}
# -----------------------------------------------------------------------


def demo_sounds():
    from sound_detection import AudioProcessor
    from microphone import MicrophoneError
    try:
        with AudioProcessor(device=STEREO_DEVICE, mic_rate=48000, mic_channels=2,
                            swap_channels=True) as ap:
            print("Stay quiet for about 4 s (calibrating)...")
            ap.calibrate()
            print("Listening for 60 s. Ctrl+C to stop.\n")
            for event in ap.listen(duration=60):
                print(time.strftime("%H:%M:%S"), json.dumps(event))
    except (MicrophoneError, KeyboardInterrupt) as e:
        print("Stopped:", e)


def demo_assistant():
    from wake_word import create_agni_detector
    from speech_recognition import SpeechRecognizer, record_question
    from scene_description import VLMProcessor
    from text_to_speech import SpeechOutput

    lang = input("Language (en / hi / hinglish) [en]: ").strip().lower() or "en"
    detector, recognizer = create_agni_detector(), SpeechRecognizer("small")
    vlm, tts = VLMProcessor(), SpeechOutput()
    print(f"\nThis demo answers using the still photo: {TEST_IMAGE}")
    while True:
        print("\nSay 'Hey AGNI' (Ctrl+C to stop)...")
        if not detector.wait_for_wake_word(cue=">>> SAY 'Hey AGNI' NOW <<<"):
            continue
        audio = record_question()
        if audio is None:
            print("No question heard.")
            continue
        question = recognizer.transcribe(audio, language=WHISPER_LANG[lang])["text"]
        print("Question:", question)
        if not question:
            continue
        r = vlm.describe_scene(TEST_IMAGE, question, language=lang)
        print("Answer:", r["description"] if r["ok"] else r["error"],
              f"({r['latency_sec']} s, {r['model']})")
        if r["ok"]:
            tts.speak(r["description"], language=lang)


if __name__ == "__main__":
    choice = input("1 = sound events   2 = wake word -> question -> answer -> speech\n> ").strip()
    try:
        demo_sounds() if choice == "1" else demo_assistant()
    except KeyboardInterrupt:
        print("\nStopped.")