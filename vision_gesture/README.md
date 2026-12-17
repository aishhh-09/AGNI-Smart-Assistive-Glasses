# AGNI: Vision and Gesture Module (Student 1)

A laptop-webcam prototype for obstacle messages, hand gestures and nine Indian Sign Language (ISL) greetings.
It is **not a safety device** and must not be relied on for walking.

## Folder structure

```
vision_gesture/
    main.py                   menu to run one mode at a time
    requirements.txt
    vision/
        camera.py             webcam open, show, close
        object_detection.py   YOLO26 nano detection
        direction_analysis.py LEFT / CENTRE / RIGHT
        navigation.py         hazard rules and navigation messages
    gesture/
        hand_detection.py     MediaPipe hand landmarks
        gesture_recognition.py  five project gestures
        sign_translation.py   ISL greetings: extract, train, test
        hand_landmarker.task  MediaPipe model (download, see below)
        isl_model.joblib      trained sign model (created by "train")
```

## Installation (Windows, Python 3.11)

Run from the repository root:

```
py -3.11 -m venv venv
venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r vision_gesture\requirements.txt
```

Download [hand_landmarker.task](https://huggingface.co/litert-community/MediaPipe-HandLandmarker-Full/resolve/main/hand_landmarker.task) into `vision_gesture\gesture\`.
The YOLO model `yolo26n.pt` downloads automatically on first use, so stay online then.

## Running

```
python vision_gesture\main.py
```

Choose 1 (navigation), 2 (gestures) or 3 (signs). Press `q` in the video window to go back.
In sign mode, press `s`, wait for "RECORDING", then sign.

Each file can also be run on its own, for example `python vision_gesture\vision\camera.py`.

### Retraining the sign model (optional)

1. Download `Greetings_1of2.zip` and `Greetings_2of2.zip` from the [INCLUDE dataset](https://zenodo.org/records/4010759).
2. Unzip to `D:\ISL_data\Greetings`, or change `DATA_DIR` in `sign_translation.py`.
3. Run:

```
python vision_gesture\gesture\sign_translation.py extract
python vision_gesture\gesture\sign_translation.py train
```

## Interface for Student 2

No audio or text-to-speech is included. Run the calling code with `vision_gesture` on the Python path.
`frame` is an OpenCV image.

### Navigation

```python
from vision.object_detection import load_model, detect_objects
from vision.direction_analysis import add_directions
from vision.navigation import assess_hazards, build_navigation_output

model = load_model()                      # once
height, width = frame.shape[:2]
results = add_directions(detect_objects(model, frame), width)
hazards = assess_hazards(results, old_detections, width, height)
output = build_navigation_output(hazards, width)
```

`old_detections` is `results` from about 0.5 seconds earlier. With `[]`, movement is `"unknown"`.

```json
{
  "objects": [{
    "name": "chair", "confidence": 0.9, "bbox": [320, 35, 630, 550],
    "direction": "CENTRE", "category": "obstacle", "in_centre_path": true,
    "proximity": "near", "movement": "still", "risk": "HIGH",
    "reason": "close obstacle in the centre"
  }],
  "obstacle_detected": true,
  "recommended_direction": "left",
  "distance_estimate": "rough_near",
  "message": "Obstacle ahead. Move slightly left."
}
```

| Field | Values |
|---|---|
| `recommended_direction` | `"none"`, `"left"`, `"right"`, `"stop"` |
| `distance_estimate` | `null`, `"rough_near"`, `"rough_medium"`, `"rough_far"` |
| `risk` | `"LOW"`, `"MEDIUM"`, `"HIGH"` |
| `movement` | `"unknown"`, `"still"`, `"moving"`, `"approaching"`, `"moving away"` |

`bbox` is `[x1, y1, x2, y2]` in pixels. Distances are **not measured**.

### Gestures

```python
from collections import deque
from gesture.hand_detection import create_hand_detector, detect_hands
from gesture.gesture_recognition import (classify_hands, build_gesture_output,
                                         HISTORY_LENGTH)

detector = create_hand_detector()         # once
history = deque(maxlen=HISTORY_LENGTH)    # once

# for every frame; timestamp_ms must keep increasing
hands = detect_hands(detector, frame, timestamp_ms)
history.append(classify_hands(hands, frame.shape[0]))
output = build_gesture_output(history)
```

```json
{"gesture_detected": true, "gesture_name": "HELP",
 "translated_text": "I need help", "confidence": 0.8}
```

When nothing is recognised: `false`, `null`, `""`, `0.0`.
Here `confidence` is the share of recent frames that agree.

### Signs

`predict_sign(model, sequence)` in `gesture/sign_translation.py` takes a list of `detect_hands()` results (one per frame of a recording) and returns the same four fields.
Here `confidence` is the Random Forest vote share. Below 0.35, nothing is reported.

## Gestures

These meanings are specific to this project and are not sign language.

| Gesture | Name | Text |
|---|---|---|
| Open palm, middle knuckle below the white line | HELLO | Hello |
| Open palm, middle knuckle above the line | HELP | I need help |
| Thumbs up | YES | Yes |
| Thumbs down | NO | No |
| Closed fist, thumb tucked in | STOP | Stop |

## ISL signs

Hello, How are you, Alright, Good Morning, Good afternoon, Good evening, Good night, Thank you, Pleased.

**Method:** hand landmarks are resampled to 20 steps and classified with a Random Forest.

**5-fold cross-validation:** 170 of 190 videos correct (about 89%). Good Morning (14/21) and Good night (13/21) are often confused with each other. The other seven signs together scored about 97%.
The same signers can appear in training and testing, so this is likely higher than accuracy for a new person.
The webcam check was informal, with no counted trials.

## Test cases

| Test | Expected |
|---|---|
| Run `camera.py`, press `q` | Live video, then "Camera closed." |
| Show a chair | Box, name and confidence |
| Move an object across the view | LEFT, CENTRE, RIGHT |
| Large chair in the centre | Risk HIGH |
| Nothing detected | "No obstacle detected in the camera view." |
| Chair slightly left of centre | "Obstacle ahead. Move slightly right." |
| Chair slightly right of centre | "Obstacle ahead. Move slightly left." |
| Chair filling the view | "Obstacle on both sides. Please stop." |
| Show one, then two hands | Hands: 1, then 2 |
| Each of the five gestures | Matching text |
| Peace sign | "No gesture" |
| Sign one of the nine greetings | Matching text |

## Common errors

| Problem | Fix |
|---|---|
| `No module named ...` | Activate `venv` and reinstall the requirements. |
| Camera will not open | Close other camera apps and check Windows camera permission. |
| Hand model not found | Check the file name and that it is in `gesture`. |
| Sign mode asks to train | `isl_model.joblib` is missing. |

## Limitations

- The object model knows 80 classes. It has no class for walls, doors or stairs.
- A side with no detection is **not** necessarily safe.
- A covered or dark camera can still report no obstacle.
- Proximity and movement are rough estimates from box size and position. Camera motion affects them.
- Directions are from the camera's view, so they look reversed on a laptop webcam facing you.
- Observed errors: a computer mouse detected as a cell phone, and a photo frame as a tv.
- Sign recognition uses hands only, not facial expressions or body movement. It is not full ISL translation.
- Sign mode has no "unknown sign" class, so other movements may be labelled as one of the nine.
- Only load `.joblib` files you trust.

## Credits and licences

- **INCLUDE** dataset by Advaith Sridhar, Rohith Gandhi Ganesan, Pratyush Kumar and Mitesh Khapra (IIT Madras, AI4Bharat), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). We extracted hand landmarks from the Greetings videos to train the classifier.
- **Ultralytics YOLO** is AGPL-3.0 by default.
- **MediaPipe** Hand Landmarker by Google.

## Before uploading to GitHub

Do not upload `venv`, `__pycache__`, the dataset videos or any passwords or API keys.
Include `isl_model.joblib` so that others can run sign mode without retraining.
It is best loaded with the same scikit-learn version that trained it (check with `pip show scikit-learn`).
