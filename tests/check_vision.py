"""Smoke test: Student 1's camera, YOLO and hand detection in one process."""
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "vision_gesture"))

from vision.camera import open_camera, close_camera
from vision.object_detection import load_model, detect_objects
from vision.direction_analysis import add_directions
from vision.navigation import assess_hazards, build_navigation_output
from gesture.hand_detection import create_hand_detector, detect_hands

camera = open_camera()
if camera is None:
    sys.exit("FAIL: the camera did not open")

print("Loading YOLO (the first run downloads yolo26n.pt, so stay online)...")
model = load_model()
detector = create_hand_detector()
if model is None or detector is None:
    close_camera(camera)
    sys.exit("FAIL: a model did not load")

try:
    time.sleep(1)                 # let the camera adjust
    for _ in range(5):            # throw away the first frames
        camera.read()
    success, frame = camera.read()
    if not success:
        sys.exit("FAIL: no frame from the camera")

    height, width = frame.shape[:2]
    results = add_directions(detect_objects(model, frame), width)
    hazards = assess_hazards(results, [], width, height)
    output = build_navigation_output(hazards, width)
    print("Frame size:", width, "x", height)
    print("Navigation message:", output["message"])
    print("Objects seen:", [item["name"] for item in output["objects"]])

    hands = detect_hands(detector, frame, int(time.monotonic() * 1000))
    print("Hands seen:", len(hands))
    print("PASS")
finally:
    close_camera(camera)
    detector.close()