"""AGNI - Vision module, Task 3: LEFT, CENTRE and RIGHT classification.

Run this file to see live detections with directions. Press 'q' to quit.
Directions are from the camera's point of view.
"""

import cv2

# Reuse Task 1 and Task 2 code
if __package__:
    from .camera import open_camera, close_camera
    from .object_detection import load_model, detect_objects, draw_detections
else:
    from camera import open_camera, close_camera
    from object_detection import load_model, detect_objects, draw_detections

WINDOW_NAME = "AGNI Direction Analysis"
MAX_FAILED_FRAMES = 30


def get_direction(bbox, frame_width):
    """Find which third of the frame the centre of a box is in.

    Input:  bbox [x1, y1, x2, y2], frame width in pixels
    Output: "LEFT", "CENTRE" or "RIGHT"
    """
    x1, _, x2, _ = bbox
    centre_x = (x1 + x2) / 2

    if centre_x < frame_width / 3:
        return "LEFT"
    if centre_x < 2 * frame_width / 3:
        return "CENTRE"
    return "RIGHT"


def add_directions(detections, frame_width):
    """Return a copy of the detections with a "direction" added to each.

    Output item: {"name": str, "confidence": float,
                  "bbox": [x1, y1, x2, y2], "direction": str}
    """
    results = []

    for detection in detections:
        direction = get_direction(detection["bbox"], frame_width)
        results.append({**detection, "direction": direction})

    return results


def draw_directions(frame, results):
    """Draw the two dividing lines and each object's direction."""
    height, width = frame.shape[:2]

    for line_x in (width // 3, 2 * width // 3):
        cv2.line(frame, (line_x, 0), (line_x, height), (255, 255, 255), 1)

    for item in results:
        x1, y1, x2, y2 = item["bbox"]
        centre = ((x1 + x2) // 2, (y1 + y2) // 2)

        cv2.circle(frame, centre, 5, (0, 0, 255), -1)
        cv2.putText(frame, item["direction"], (x1 + 5, y2 - 8),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 255), 2)


def run_direction_analysis(camera, model):
    """Show detections and directions until the user quits."""
    failed_frames = 0
    window_was_visible = False
    previous_summary = None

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
        results = add_directions(detections, frame.shape[1])

        # Print only when an object or its direction changes
        summary = sorted((item["name"], item["direction"]) for item in results)
        if summary != previous_summary:
            print("Results:", results)
            previous_summary = summary

        draw_detections(frame, results)
        draw_directions(frame, results)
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

    print("Direction analysis started. Press 'q' to quit.")

    try:
        run_direction_analysis(camera, model)
    finally:
        close_camera(camera)
        print("Camera closed.")


if __name__ == "__main__":
    main()
