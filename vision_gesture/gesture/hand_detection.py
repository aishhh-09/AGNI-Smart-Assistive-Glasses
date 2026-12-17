"""AGNI - Gesture module, Task 6: hand detection with MediaPipe.

Run this file to see hand landmarks on live video. Press 'q' to quit.
Needs the model file hand_landmarker.task in this folder.
"""

import sys
import time
from pathlib import Path

import cv2
import mediapipe as mp

# Let Python find the vision folder, so we can reuse the Task 1 camera code
sys.path.append(str(Path(__file__).resolve().parents[1]))
from vision.camera import open_camera, close_camera

MODEL_PATH = Path(__file__).with_name("hand_landmarker.task")
MAX_HANDS = 2                   # many ISL signs use both hands
WINDOW_NAME = "AGNI Hand Detection"
MAX_FAILED_FRAMES = 30

# Pairs of landmark numbers to join with lines (0 = wrist)
HAND_CONNECTIONS = [
    (0, 1), (1, 2), (2, 3), (3, 4),             # thumb
    (0, 5), (5, 6), (6, 7), (7, 8),             # index finger
    (5, 9), (9, 10), (10, 11), (11, 12),        # middle finger
    (9, 13), (13, 14), (14, 15), (15, 16),      # ring finger
    (13, 17), (17, 18), (18, 19), (19, 20),     # little finger
    (0, 17),                                    # palm edge
]


def create_hand_detector(model_path=MODEL_PATH, max_hands=MAX_HANDS):
    """Load the MediaPipe hand landmarker.

    Output: a detector object, or None if it cannot be loaded.
    """
    if not Path(model_path).is_file():
        print(f"Error: model file not found: {model_path}")
        return None

    try:
        options = mp.tasks.vision.HandLandmarkerOptions(
            base_options=mp.tasks.BaseOptions(
                model_asset_buffer=Path(model_path).read_bytes()),
            running_mode=mp.tasks.vision.RunningMode.VIDEO,
            num_hands=max_hands,
        )
        return mp.tasks.vision.HandLandmarker.create_from_options(options)
    except Exception as error:
        print(f"Error: could not load the hand model: {error}")
        return None


def detect_hands(detector, frame, timestamp_ms):
    """Find hands in one camera frame.

    Input:  detector, camera frame, time in milliseconds (must keep increasing)
    Output: list with one dictionary per hand:
            {"handedness": "Left" or "Right", "score": float,
             "landmarks": 21 [x, y, z] values relative to the image size,
             "pixels": 21 [x, y] positions in pixels}
            "score" is the confidence of the Left/Right decision.
    """
    height, width = frame.shape[:2]

    # OpenCV uses BGR colour order, MediaPipe needs RGB
    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
    result = detector.detect_for_video(image, timestamp_ms)

    hands = []
    for points, handedness in zip(result.hand_landmarks, result.handedness):
        hands.append({
            "handedness": handedness[0].category_name,
            "score": round(float(handedness[0].score), 2),
            "landmarks": [[p.x, p.y, p.z] for p in points],
            "pixels": [[int(p.x * width), int(p.y * height)] for p in points],
        })

    return hands


def draw_hands(frame, hands):
    """Draw the 21 points, joining lines and hand labels."""
    for hand in hands:
        points = hand["pixels"]

        for start, end in HAND_CONNECTIONS:
            cv2.line(frame, tuple(points[start]), tuple(points[end]), (0, 255, 0), 2)

        for point in points:
            cv2.circle(frame, tuple(point), 4, (0, 0, 255), -1)

        wrist_x, wrist_y = points[0]
        cv2.putText(frame, hand["handedness"], (wrist_x, wrist_y + 25),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2)

    cv2.putText(frame, f"Hands: {len(hands)}", (10, 30),
                cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 255), 2)


def run_hand_detection(camera, detector):
    """Show live hand landmarks until the user quits."""
    failed_frames = 0
    window_was_visible = False
    previous_count = None
    last_timestamp = 0

    while True:
        success, frame = camera.read()

        if not success:
            failed_frames += 1
            if failed_frames >= MAX_FAILED_FRAMES:
                print("Error: the camera stopped sending frames.")
                break
            cv2.waitKey(30)
            continue

        failed_frames = 0
        last_timestamp = max(last_timestamp + 1, int(time.monotonic() * 1000))
        hands = detect_hands(detector, frame, last_timestamp)

        if len(hands) != previous_count:
            print(f"Hands detected: {len(hands)}")
            for hand in hands:
                print(f"  {hand['handedness']}: wrist at {hand['pixels'][0]}, "
                      f"index tip at {hand['pixels'][8]}")
            previous_count = len(hands)

        draw_hands(frame, hands)
        cv2.imshow(WINDOW_NAME, frame)

        if cv2.waitKey(1) & 0xFF == ord("q"):
            break

        if cv2.getWindowProperty(WINDOW_NAME, cv2.WND_PROP_VISIBLE) >= 1:
            window_was_visible = True
        elif window_was_visible:
            break


def main():
    detector = create_hand_detector()

    if detector is None:
        return

    camera = open_camera()

    if camera is None:
        print("Error: could not open the camera.")
        detector.close()
        return

    print("Hand detection started. Press 'q' to quit.")

    try:
        run_hand_detection(camera, detector)
    finally:
        close_camera(camera)
        detector.close()
        print("Camera closed.")


if __name__ == "__main__":
    main()
