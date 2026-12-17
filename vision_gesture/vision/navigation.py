"""AGNI - Vision module, Tasks 4 and 5: hazards and navigation messages.

Object detection says WHAT is visible. These rules separately estimate
HOW RISKY it might be. They are rough estimates, not a safety guarantee.

Run this file to see live risk levels and messages. Press 'q' to quit.
"""

import time
from collections import deque

import cv2

if __package__:
    from .camera import open_camera, close_camera
    from .object_detection import load_model, detect_objects, draw_detections
    from .direction_analysis import add_directions, draw_directions
else:
    from camera import open_camera, close_camera
    from object_detection import load_model, detect_objects, draw_detections
    from direction_analysis import add_directions, draw_directions

WINDOW_NAME = "AGNI Hazard Analysis"
MAX_FAILED_FRAMES = 30
HISTORY_SECONDS = 0.5   # compare with what was seen this long ago

VEHICLES = {"car", "bus", "truck", "motorcycle", "bicycle", "train"}
ANIMALS = {"dog", "cow", "horse", "cat", "sheep", "elephant"}
OBSTACLES = {"chair", "couch", "dining table", "bed", "bench", "potted plant",
             "suitcase", "backpack", "refrigerator", "toilet", "fire hydrant"}

RISK_COLOURS = {"HIGH": (0, 0, 255), "MEDIUM": (0, 165, 255), "LOW": (0, 255, 0)}


def get_category(name):
    """Group an object name into a broad category."""
    if name in VEHICLES:
        return "vehicle"
    if name == "person":
        return "person"
    if name in ANIMALS:
        return "animal"
    if name in OBSTACLES:
        return "obstacle"
    return "other"


def is_in_centre_path(bbox, frame_width):
    """True if the box covers at least a quarter of the centre section."""
    x1, _, x2, _ = bbox
    third = frame_width / 3
    overlap = min(x2, 2 * third) - max(x1, third)
    return overlap >= 0.25 * third


def get_proximity(bbox, frame_height):
    """Rough closeness from box size and position. NOT a real distance."""
    _, y1, _, y2 = bbox
    height_ratio = (y2 - y1) / frame_height

    if height_ratio >= 0.6 or y2 >= 0.95 * frame_height:
        return "near"
    if height_ratio >= 0.3:
        return "medium"
    return "far"


def box_overlap(a, b):
    """How much two boxes overlap, from 0 (none) to 1 (identical)."""
    width = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    height = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    shared = width * height
    total = ((a[2] - a[0]) * (a[3] - a[1])
             + (b[2] - b[0]) * (b[3] - b[1]) - shared)
    return shared / total if total > 0 else 0


def estimate_movement(item, old_detections, frame_width):
    """Compare a box with the most similar box of the same name seen earlier.

    Output: "approaching", "moving away", "moving", "still" or "unknown"
    """
    new_box = item["bbox"]
    matches = [old["bbox"] for old in old_detections if old["name"] == item["name"]]

    if not matches:
        return "unknown"

    old_box = max(matches, key=lambda box: box_overlap(new_box, box))

    if box_overlap(new_box, old_box) < 0.3:
        return "unknown"

    new_area = (new_box[2] - new_box[0]) * (new_box[3] - new_box[1])
    old_area = (old_box[2] - old_box[0]) * (old_box[3] - old_box[1])
    shift = abs((new_box[0] + new_box[2]) - (old_box[0] + old_box[2])) / 2

    if new_area > 1.2 * old_area:
        return "approaching"
    if new_area < 0.8 * old_area:
        return "moving away"
    if shift > 0.08 * frame_width:
        return "moving"
    return "still"


def assess_risk(category, in_path, proximity, movement):
    """Apply the rules. Output: (risk level, short reason)."""
    near = proximity == "near"
    approaching = movement == "approaching"
    moving = movement in ("approaching", "moving away", "moving")

    if category == "vehicle":
        if moving or (in_path and near):
            return "HIGH", "moving vehicle, or close vehicle in the centre"
        return "MEDIUM", "vehicles are potentially dangerous"

    if category == "person":
        if in_path and near and approaching:
            return "HIGH", "person approaching closely in the centre"
        if in_path and (near or approaching):
            return "MEDIUM", "person may block the centre"
        return "LOW", "person not currently blocking"

    if category == "animal":
        if in_path and (near or approaching):
            return "HIGH", "animal close or approaching in the centre"
        if in_path or near:
            return "MEDIUM", "animal nearby"
        return "LOW", "animal away from the centre"

    if category == "obstacle":
        if in_path and near:
            return "HIGH", "close obstacle in the centre"
        if in_path or near:
            return "MEDIUM", "possible obstacle"
        return "LOW", "obstacle away from the centre"

    if in_path and near:
        return "MEDIUM", "close object in the centre"
    return "LOW", "no rule suggests a hazard"


def assess_hazards(results, old_detections, frame_width, frame_height):
    """Add hazard information to the results from add_directions().

    Adds: category, in_centre_path, proximity, movement, risk, reason
    """
    hazards = []

    for item in results:
        category = get_category(item["name"])
        in_path = is_in_centre_path(item["bbox"], frame_width)
        proximity = get_proximity(item["bbox"], frame_height)
        movement = estimate_movement(item, old_detections, frame_width)
        risk, reason = assess_risk(category, in_path, proximity, movement)

        hazards.append({**item, "category": category, "in_centre_path": in_path,
                        "proximity": proximity, "movement": movement,
                        "risk": risk, "reason": reason})

    return hazards


def covers_section(bbox, frame_width, section):
    """True if the box covers at least a quarter of a section.

    section: 0 = left, 1 = centre, 2 = right
    """
    third = frame_width / 3
    overlap = min(bbox[2], (section + 1) * third) - max(bbox[0], section * third)
    return overlap >= 0.25 * third


def is_blocking(item):
    """True if a detected object should be treated as an obstacle."""
    return item["category"] != "other" or item["risk"] != "LOW"


def build_navigation_output(hazards, frame_width):
    """Turn the hazard list into one navigation result.

    Input:  list from assess_hazards(), frame width in pixels
    Output: {"objects": list, "obstacle_detected": bool,
             "recommended_direction": "none", "left", "right" or "stop",
             "distance_estimate": None, "rough_near", "rough_medium" or "rough_far",
             "message": str}
    """
    blockers = [h for h in hazards if is_blocking(h)]
    ahead = [h for h in blockers if h["in_centre_path"]]
    vehicles = [h for h in blockers
                if h["category"] == "vehicle" and h["risk"] == "HIGH"]

    left_clear = not any(covers_section(h["bbox"], frame_width, 0) for h in blockers)
    right_clear = not any(covers_section(h["bbox"], frame_width, 2) for h in blockers)

    if vehicles:
        direction = "stop"
        message = "Vehicle hazard. Please stop."
    elif not ahead:
        direction = "none"
        message = "No obstacle detected in the camera view."
    elif not left_clear and not right_clear:
        direction = "stop"
        message = "Obstacle on both sides. Please stop."
    else:
        if left_clear and right_clear:
            # Both sides look empty: move away from where the obstacles lean
            centre = sum((h["bbox"][0] + h["bbox"][2]) / 2 for h in ahead) / len(ahead)
            direction = "left" if centre >= frame_width / 2 else "right"
        else:
            direction = "left" if left_clear else "right"
        message = f"Obstacle ahead. Move slightly {direction}."

    involved = ahead + vehicles
    distance = None
    for level in ("near", "medium", "far"):
        if any(h["proximity"] == level for h in involved):
            distance = f"rough_{level}"
            break

    return {
        "objects": hazards,
        "obstacle_detected": bool(involved),
        "recommended_direction": direction,
        "distance_estimate": distance,
        "message": message,
    }


def draw_hazards(frame, hazards):
    """Write each object's risk and movement inside its box."""
    for item in hazards:
        x1, y1, _, _ = item["bbox"]
        label = f"{item['risk']} ({item['movement']})"
        cv2.putText(frame, label, (x1 + 5, max(y1 + 22, 55)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, RISK_COLOURS[item["risk"]], 2)


def run_hazard_analysis(camera, model):
    """Show live hazard estimates until the user quits."""
    failed_frames = 0
    window_was_visible = False
    previous_message = None
    history = deque()   # (time, detections) pairs, oldest first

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
        height, width = frame.shape[:2]
        results = add_directions(detect_objects(model, frame), width)

        # Keep the newest entry that is at least HISTORY_SECONDS old
        now = time.time()
        while len(history) > 1 and now - history[1][0] >= HISTORY_SECONDS:
            history.popleft()

        old_detections = []
        if history and now - history[0][0] >= HISTORY_SECONDS:
            old_detections = history[0][1]

        hazards = assess_hazards(results, old_detections, width, height)
        history.append((now, results))

        output = build_navigation_output(hazards, width)
        if output["message"] != previous_message:
            print("Navigation:", output)
            previous_message = output["message"]

        draw_detections(frame, hazards)
        draw_directions(frame, hazards)
        draw_hazards(frame, hazards)
        cv2.putText(frame, output["message"], (10, height - 15),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2)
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

    print("Hazard analysis started. Press 'q' to quit.")

    try:
        run_hazard_analysis(camera, model)
    finally:
        close_camera(camera)
        print("Camera closed.")


if __name__ == "__main__":
    main()
