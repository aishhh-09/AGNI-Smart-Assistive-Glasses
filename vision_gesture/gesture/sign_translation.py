"""AGNI - Gesture module, Task 8: limited Indian Sign Language (9 greetings).

This recognises isolated signs only. It is NOT full ISL translation.

Dataset: INCLUDE (AI4Bharat, IIT Madras), CC BY 4.0
https://zenodo.org/records/4010759

Run one step at a time:
    python sign_translation.py extract   (videos -> numbers)
    python sign_translation.py train     (train and check the classifier)
    python sign_translation.py test      (webcam: press 's' to sign, 'q' to quit)
"""

import math
import sys
import time
from pathlib import Path

import cv2
import joblib
import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import classification_report, confusion_matrix
from sklearn.model_selection import StratifiedKFold, cross_val_predict

sys.path.append(str(Path(__file__).resolve().parents[1]))
from vision.camera import open_camera, close_camera
from gesture.hand_detection import create_hand_detector, detect_hands, draw_hands

DATA_DIR = Path(r"D:\ISL_data\Greetings")       # change if your videos are elsewhere
FEATURES_PATH = Path(__file__).with_name("isl_features.npz")
MODEL_PATH = Path(__file__).with_name("isl_model.joblib")

SEQUENCE_LENGTH = 20    # every sign is reduced or stretched to 20 steps
MIN_HAND_FRAMES = 5     # fewer than this is not enough to judge a sign
MIN_CONFIDENCE = 0.35   # below this we answer "Not sure"
READY_SECONDS = 2
RECORD_SECONDS = 4
WINDOW_NAME = "AGNI Sign Recognition"


def make_features(sequence):
    """Turn a list of per-frame hand results into one row of numbers.

    Input:  list of detect_hands() results, one per video frame
    Output: NumPy array of fixed length, or None if too few frames have hands
    """
    frames = [hands for hands in sequence if hands]

    if len(frames) < MIN_HAND_FRAMES:
        return None

    # Average wrist position and palm size remove differences in framing
    wrists = [hand["pixels"][0] for hands in frames for hand in hands]
    centre = np.mean(wrists, axis=0)
    scale = np.mean([math.dist(hand["pixels"][0], hand["pixels"][9])
                     for hands in frames for hand in hands])
    scale = max(scale, 1.0)

    rows = []
    for index in np.linspace(0, len(frames) - 1, SEQUENCE_LENGTH).round().astype(int):
        row = np.zeros((2, 45))     # 2 hands x (present, wrist x/y, 21 points x/y)
        used = set()

        for hand in frames[index][:2]:
            slot = 0 if hand["handedness"] == "Left" else 1
            if slot in used:
                slot = 1 - slot
            used.add(slot)

            points = np.array(hand["pixels"], dtype=float)
            palm = max(math.dist(points[0], points[9]), 1.0)
            row[slot, 0] = 1
            row[slot, 1:3] = (points[0] - centre) / scale
            row[slot, 3:] = ((points - points[0]) / palm).ravel()

        rows.append(row.ravel())

    return np.concatenate(rows)


def read_video(path):
    """Detect hands in every frame of one video."""
    detector = create_hand_detector()
    if detector is None:
        sys.exit(1)

    video = cv2.VideoCapture(str(path))
    sequence = []

    while True:
        success, frame = video.read()
        if not success:
            break

        # Smaller frames are processed faster
        height, width = frame.shape[:2]
        frame = cv2.resize(frame, (640, int(height * 640 / width)))
        sequence.append(detect_hands(detector, frame, len(sequence) * 40))

    video.release()
    detector.close()
    return sequence


def extract():
    """Read all dataset videos and save their features."""
    if not DATA_DIR.is_dir():
        print(f"Error: folder not found: {DATA_DIR}")
        return

    features, labels = [], []

    for folder in sorted(p for p in DATA_DIR.iterdir() if p.is_dir()):
        label = folder.name.split(". ", 1)[-1]      # "48. Hello" -> "Hello"
        videos = sorted(p for p in folder.rglob("*")
                        if p.suffix.lower() in (".mov", ".mp4", ".avi"))
        print(f"{label}: {len(videos)} videos")

        for number, path in enumerate(videos, 1):
            row = make_features(read_video(path))
            if row is None:
                print(f"  skipped (hands not found): {path.name}")
                continue
            features.append(row)
            labels.append(label)
            print(f"  done {number}/{len(videos)}")

    if not features:
        print("Error: no usable videos found.")
        return

    np.savez_compressed(FEATURES_PATH, X=np.array(features), y=np.array(labels))
    print(f"Saved {len(labels)} examples to {FEATURES_PATH.name}")


def train():
    """Check accuracy with 5-fold cross-validation, then train and save."""
    if not FEATURES_PATH.is_file():
        print("Error: run the extract step first.")
        return

    data = np.load(FEATURES_PATH)
    X, y = data["X"], data["y"]
    model = RandomForestClassifier(n_estimators=300, random_state=42)

    folds = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    predicted = cross_val_predict(model, X, y, cv=folds)
    names = [str(name) for name in sorted(set(y))]

    print(classification_report(y, predicted, labels=names, zero_division=0))
    print("Confusion matrix (rows = true sign, columns = predicted):")
    print(names)
    print(confusion_matrix(y, predicted, labels=names))

    model.fit(X, y)
    joblib.dump(model, MODEL_PATH)
    print(f"Model saved to {MODEL_PATH.name}")


def predict_sign(model, sequence):
    """Recognise one recorded sign.

    Output: {"gesture_detected": bool, "gesture_name": str or None,
             "translated_text": str, "confidence": float}
    "confidence" is the model's vote share, not guaranteed accuracy.
    """
    result = {"gesture_detected": False, "gesture_name": None,
              "translated_text": "", "confidence": 0.0}
    row = make_features(sequence)

    if row is None:
        return result

    scores = model.predict_proba([row])[0]
    best = int(np.argmax(scores))
    result["confidence"] = round(float(scores[best]), 2)

    if scores[best] >= MIN_CONFIDENCE:
        name = str(model.classes_[best])
        result.update(gesture_detected=True, gesture_name=name, translated_text=name)

    return result


def test():
    """Record signs from the webcam and show the recognised text."""
    if not MODEL_PATH.is_file():
        print("Error: run the train step first.")
        return

    model = joblib.load(MODEL_PATH)     # only load model files you created
    detector = create_hand_detector()
    if detector is None:
        return

    camera = open_camera()
    if camera is None:
        print("Error: could not open the camera.")
        detector.close()
        return

    message = "Press 's' to sign"
    start_time = None       # set while getting ready or recording
    sequence = []
    last_timestamp = 0

    try:
        while True:
            success, frame = camera.read()
            if not success:
                print("Error: could not read from the camera.")
                break

            last_timestamp = max(last_timestamp + 1, int(time.monotonic() * 1000))
            hands = detect_hands(detector, frame, last_timestamp)
            status = message

            if start_time is not None:
                elapsed = time.time() - start_time

                if elapsed < READY_SECONDS:
                    status = "Get ready..."
                elif elapsed < READY_SECONDS + RECORD_SECONDS:
                    status = "RECORDING - sign now"
                    sequence.append(hands)
                else:
                    output = predict_sign(model, sequence)
                    print("Sign:", output)
                    text = output["translated_text"] or "Not sure"
                    message = f"{text} ({output['confidence']:.2f}) - 's' again"
                    status = message
                    start_time = None

            draw_hands(frame, hands)
            cv2.putText(frame, status, (10, frame.shape[0] - 15),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 255), 2)
            cv2.imshow(WINDOW_NAME, frame)

            key = cv2.waitKey(1) & 0xFF
            if key == ord("q"):
                break
            if key == ord("s") and start_time is None:
                start_time = time.time()
                sequence = []
    finally:
        close_camera(camera)
        detector.close()


if __name__ == "__main__":
    steps = {"extract": extract, "train": train, "test": test}

    if len(sys.argv) != 2 or sys.argv[1] not in steps:
        print("Use: python sign_translation.py extract | train | test")
    else:
        steps[sys.argv[1]]()
