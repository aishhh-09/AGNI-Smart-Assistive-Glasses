"""Tests NavigationSmoother with made-up navigation results (no camera)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "integration"))

from module_manager import NavigationSmoother

LEFT = {"obstacle_detected": True, "message": "Obstacle ahead. Move slightly left."}
RIGHT = {"obstacle_detected": True, "message": "Obstacle ahead. Move slightly right."}
CLEAR = {"obstacle_detected": False,
         "message": "No obstacle detected in the camera view."}


def run(name, results):
    smoother = NavigationSmoother()
    said = []
    for number, output in enumerate(results):
        message = smoother.update(output, now=number * 0.08)   # about 12 per second
        if message:
            said.append(message)
    print(f"{name}: announced {len(said)} of {len(results)} results; "
          f"messages: {sorted(set(said))}")


run("1 steady obstacle on the left", [LEFT] * 30)
run("2 one single blip", [CLEAR] * 15 + [LEFT] + [CLEAR] * 15)
run("3 flicker, obstacle every other result", [LEFT, CLEAR] * 15)
run("4 centred object, left/right alternating", [LEFT, RIGHT] * 15)
run("5 nothing there", [CLEAR] * 30)
