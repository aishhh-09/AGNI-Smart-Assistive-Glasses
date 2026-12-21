"""Stage 1 pass test: do the right motors buzz?

Usage (ESP32 plugged in, AGNI program uploaded):
    python tests\\check_vibration_hardware.py COM5

It sends 20 commands in a random order (left, right, both). After each one you
type which motor(s) you felt: l, r or b. At the end it prints how many were right.
It also measures nothing about delay: for that, film the motors and the terminal
with a phone in slow motion.
"""
import random
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "integration"))

from vibration_serial import SerialVibrator

if len(sys.argv) != 2:
    sys.exit("Give the port, for example:  python tests\\check_vibration_hardware.py COM5")

print(f"Opening {sys.argv[1]} (this takes about 3 seconds)...")
try:
    vibrator = SerialVibrator(sys.argv[1])
except Exception as error:
    sys.exit(f"Could not use the ESP32: {error}")

CASES = {"l": (True, False), "r": (False, True), "b": (True, True)}
order = [random.choice("lrb") for _ in range(20)]
right = 0
try:
    for number, answer in enumerate(order, 1):
        left, right_motor = CASES[answer]
        input(f"\nTest {number} of 20: press Enter, then feel the motors... ")
        vibrator.send({"left": left, "right": right_motor,
                       "pattern_ms": [400], "reason": f"hardware test {number}"})
        time.sleep(0.6)
        felt = ""
        while felt not in CASES:
            felt = input("Which motor buzzed? l = left, r = right, b = both: ").strip().lower()
        if felt == answer:
            right += 1
        else:
            print(f"  Wrong: the command was '{answer}', you felt '{felt}'.")
finally:
    vibrator.close()

print(f"\n{right} of 20 correct.")
print("PASS" if right == 20 else "NOT YET: check the wiring (docs/HARDWARE_STAGE1.md).")