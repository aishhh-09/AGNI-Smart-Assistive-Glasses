"""AGNI - Vision module, Task 1: camera input.

Run this file to see live webcam video. Press 'q' to quit.
"""

import cv2

CAMERA_INDEX = 0            # 0 is usually the built-in laptop webcam
WINDOW_NAME = "AGNI Camera"
MAX_FAILED_FRAMES = 30      # give up after this many bad frames in a row


def open_camera(camera_index=CAMERA_INDEX):
    """Open the webcam.

    Input:  camera_index (int)
    Output: a cv2.VideoCapture object, or None if the camera cannot be opened.
    """
    camera = cv2.VideoCapture(camera_index)

    if not camera.isOpened():
        camera.release()
        return None

    return camera


def show_live_video(camera):
    """Show frames until the user quits or the camera stops working."""
    failed_frames = 0
    window_was_visible = False

    while True:
        success, frame = camera.read()

        if not success:
            failed_frames += 1
            if failed_frames >= MAX_FAILED_FRAMES:
                print("Error: the camera stopped sending frames.")
                break
            cv2.waitKey(30)  # wait a little, then try again
            continue

        failed_frames = 0
        cv2.imshow(WINDOW_NAME, frame)

        # Quit when 'q' is pressed
        if cv2.waitKey(1) & 0xFF == ord("q"):
            break

        # Quit when the window's close (X) button is clicked
        if cv2.getWindowProperty(WINDOW_NAME, cv2.WND_PROP_VISIBLE) >= 1:
            window_was_visible = True
        elif window_was_visible:
            break


def close_camera(camera):
    """Release the webcam and close all OpenCV windows."""
    camera.release()
    cv2.destroyAllWindows()


def main():
    camera = open_camera()

    if camera is None:
        print("Error: could not open the camera.")
        print("Check that it is connected, allowed, and not used by another app.")
        return

    print("Camera started. Press 'q' to quit.")

    try:
        show_live_video(camera)
    finally:
        # Runs even if an error happens, so the camera is always freed
        close_camera(camera)
        print("Camera closed.")


if __name__ == "__main__":
    main()
