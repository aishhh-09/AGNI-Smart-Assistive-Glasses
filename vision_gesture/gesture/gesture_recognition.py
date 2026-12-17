"""AGNI - Gesture module, Task 7: predefined gesture recognition.

These gesture meanings are chosen for this project only.
They are NOT sign language.

Run this file to see live gestures. Press 'q' to quit.
"""

import math
import sys
import time
from collections import Counter, deque
from pathlib import Path

import cv2

sys.path.append(str(Path(__file__).resolve().parents[1]))
from vision.camera import open_camera, close_camera
from gesture.hand_detection import create_hand_detector, detect_hands, draw_hands

WINDOW_NAME = "AGNI Gesture Recognition"
MAX_FAILED_FRAMES = 30
HISTORY_LENGTH = 10     # number of recent frames that "vote"
MIN_VOTES = 7           # votes needed to accept a gesture

GESTURE_TEXT = {
    "HELLO": "Hello",
    "YES": "Yes",
    "NO": "No",
    "STOP": "Stop",
    "HELP": "I need help",
}


def is_finger_open(points, tip, middle_joint):
    """A finger is open if its tip is well beyond its middle joint from the wrist."""
    wrist = points[0]
    return math.dist(wrist, points[tip]) > 1.15 * math.dist(wrist, points[middle_joint])


def is_thumb_open(points):
    """The thumb is open if its tip is away from the rest of the hand."""
    palm_size = math.dist(points[0], points[9])
    straight = math.dist(points[4], points[17]) > 1.1 * math.dist(points[3], points[17])
    return straight and math.dist(points[4], points[5]) > 0.6 * palm_size


def classify_hand(points, frame_height):
    """Recognise one hand.

    Input:  21 [x, y] pixel positions, frame height in pixels
    Output: "HELLO", "YES", "NO", "STOP", "HELP" or None
    """
    fingers = [is_finger_open(points, tip, joint)
               for tip, joint in ((8, 6), (12, 10), (16, 14), (20, 18))]
    thumb = is_thumb_open(points)

    if all(fingers) and thumb:
        if points[12][1] >= points[0][1]:      # fingers must point upwards
            return None
        if points[9][1] < frame_height / 2:    # middle knuckle in the upper half
            return "HELP"
        return "HELLO"

    if not any(fingers):
        if not thumb:
            return "STOP"

        dx = points[4][0] - points[2][0]
        dy = points[4][1] - points[2][1]       # negative means upwards
        if -dy > abs(dx):
            return "YES"
        if dy > abs(dx):
            return "NO"

    return None


def classify_hands(hands, frame_height):
    """Pick one gesture from all visible hands. HELP has priority."""
    names = [classify_hand(hand["pixels"], frame_height) for hand in hands]
    names = [name for name in names if name]

    if "HELP" in names:
        return "HELP"
    return names[0] if names else None


def build_gesture_output(history):
    """Turn recent per-frame results into the output for Student 2.

    "confidence" is the share of recent frames that agree.
    It is NOT the probability that the gesture is correct.
    """
    name, votes = None, 0
    if history:
        name, votes = Counter(history).most_common(1)[0]

    if name is None or votes < MIN_VOTES:
        return {"gesture_detected": False, "gesture_name": None,
                "translated_text": "", "confidence": 0.0}

    return {"gesture_detected": True, "gesture_name": name,
            "translated_text": GESTURE_TEXT[name],
            "confidence": round(votes / HISTORY_LENGTH, 2)}


def run_gesture_recognition(camera, detector):
    """Show live gestures until the user quits."""
    failed_frames = 0
    window_was_visible = False
    previous_name = None
    last_timestamp = 0
    history = deque(maxlen=HISTORY_LENGTH)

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
        height = frame.shape[0]
        last_timestamp = max(last_timestamp + 1, int(time.monotonic() * 1000))
        hands = detect_hands(detector, frame, last_timestamp)

        history.append(classify_hands(hands, height))
        output = build_gesture_output(history)

        if output["gesture_name"] != previous_name:
            print("Gesture:", output)
            previous_name = output["gesture_name"]

        draw_hands(frame, hands)
        # Guide line: raise your middle knuckle above it for HELP
        cv2.line(frame, (0, height // 2), (frame.shape[1], height // 2),
                 (255, 255, 255), 1)
        text = output["translated_text"] or "No gesture"
        cv2.putText(frame, text, (10, height - 15),
                    cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 255, 255), 2)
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

    print("Gesture recognition started. Press 'q' to quit.")

    try:
        run_gesture_recognition(camera, detector)
    finally:
        close_camera(camera)
        detector.close()
        print("Camera closed.")


if __name__ == "__main__":
    main()
