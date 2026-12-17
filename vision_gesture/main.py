"""AGNI - Vision and gesture module (Student 1).

Choose one mode at a time. Press 'q' in the video window to return to the menu.
"""


def run_navigation():
    from vision.navigation import main as start
    start()


def run_gestures():
    from gesture.gesture_recognition import main as start
    start()


def run_signs():
    from gesture.sign_translation import test as start
    start()


MODES = {
    "1": ("Obstacle detection and navigation", run_navigation),
    "2": ("Gesture recognition", run_gestures),
    "3": ("Indian Sign Language greetings", run_signs),
}


def main():
    while True:
        print("\nAGNI - Vision and Gesture Module")
        for key, (title, _) in MODES.items():
            print(f"  {key}. {title}")
        print("  q. Quit")

        choice = input("Choose: ").strip().lower()

        if choice == "q":
            break
        if choice not in MODES:
            print("Invalid choice. Type 1, 2, 3 or q.")
            continue

        try:
            MODES[choice][1]()
        except Exception as error:
            # One failing mode should not close the whole menu
            print(f"Error in this mode: {error}")


if __name__ == "__main__":
    main()
