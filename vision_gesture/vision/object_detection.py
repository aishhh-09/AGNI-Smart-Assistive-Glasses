"""AGNI - Vision module, Task 2: object detection.

Run this file to see live detections. Press 'q' to quit.
"""

import cv2
from ultralytics import YOLO

# Reuse the camera functions from Task 1.
# The first form is for imports from another folder, the second for running directly.
if __package__:
    from .camera import open_camera, close_camera
else:
    from camera import open_camera, close_camera

MODEL_NAME = "yolo26n.pt"       # "n" means nano, the smallest size
CONFIDENCE_THRESHOLD = 0.6      # ignore detections below 50% confidence
WINDOW_NAME = "AGNI Object Detection"
MAX_FAILED_FRAMES = 30


def load_model(model_name=MODEL_NAME):
    """Load the pretrained YOLO model.

    Input:  model file name (str)
    Output: a YOLO model, or None if loading fails.
    """
    try:
        return YOLO(model_name)
    except Exception as error:
        print(f"Error: could not load the model: {error}")
        return None


def detect_objects(model, frame, confidence_threshold=CONFIDENCE_THRESHOLD):
    """Find objects in one frame.

    Input:  YOLO model, camera frame, minimum confidence (0 to 1)
    Output: list of dictionaries such as
            {"name": "chair", "confidence": 0.87, "bbox": [x1, y1, x2, y2]}
            (x1, y1) is the top-left corner, (x2, y2) the bottom-right, in pixels.
    """
    result = model.predict(frame, conf=confidence_threshold, verbose=False)[0]
    detections = []

    for box in result.boxes:
        x1, y1, x2, y2 = [int(value) for value in box.xyxy[0].tolist()]
        class_id = int(box.cls[0].item())

        detections.append({
            "name": result.names[class_id],
            "confidence": round(float(box.conf[0].item()), 2),
            "bbox": [x1, y1, x2, y2],
        })

    return detections


def count_objects(detections):
    """Count objects by name, for example {"person": 1, "chair": 2}."""
    counts = {}

    for detection in detections:
        name = detection["name"]
        counts[name] = counts.get(name, 0) + 1

    return counts


def draw_detections(frame, detections):
    """Draw boxes, labels and the total count on the frame."""
    for detection in detections:
        x1, y1, x2, y2 = detection["bbox"]
        label = f"{detection['name']} {detection['confidence']:.2f}"

        cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 255, 0), 2)
        cv2.putText(frame, label, (x1, max(y1 - 8, 20)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)

    cv2.putText(frame, f"Objects: {len(detections)}", (10, 30),
                cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 255), 2)


def run_detection(camera, model):
    """Detect objects in live video until the user quits."""
    failed_frames = 0
    window_was_visible = False
    previous_counts = None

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
        detections = detect_objects(model, frame)

        # Print only when the counts change, to keep the terminal readable
        counts = count_objects(detections)
        if counts != previous_counts:
            print("Counts:", counts)
            print("Results:", detections)
            previous_counts = counts

        draw_detections(frame, detections)
        cv2.imshow(WINDOW_NAME, frame)

        if cv2.waitKey(1) & 0xFF == ord("q"):
            break

        if cv2.getWindowProperty(WINDOW_NAME, cv2.WND_PROP_VISIBLE) >= 1:
            window_was_visible = True
        elif window_was_visible:
            break


def main():
    print("Loading model...")
    model = load_model()

    if model is None:
        return

    camera = open_camera()

    if camera is None:
        print("Error: could not open the camera.")
        return

    print("Detection started. Press 'q' to quit.")

    try:
        run_detection(camera, model)
    finally:
        close_camera(camera)
        print("Camera closed.")


if __name__ == "__main__":
    main()
