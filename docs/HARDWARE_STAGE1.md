# Hardware stage 1: two vibration motors on an ESP32

Goal: when AGNI hears a horn, siren or similar, the left, right or both motors buzz.
Everything else (camera, AI, speech) stays on the laptop.
This stage needs only the parts you already have plus a few lab items (see the hardware plan).

## 1. Check the transistors first (multimeter)

The two transistors have **opposite pin orders**. Hold each with the flat face toward you,
pins down, and read left to right:

| Transistor | Left pin | Middle pin | Right pin |
| --- | --- | --- | --- |
| BC547 | C (collector) | B (base) | E (emitter) |
| 2N3904 | E (emitter) | B (base) | C (collector) |

If you are not sure which is which, put the multimeter on diode mode. A good NPN shows
about 0.5 to 0.8 V from base to emitter and from base to collector (red on base), and nothing
the other way round. Do not power anything until you are sure.

## 2. Wiring (one motor shown; repeat for the second)

```
ESP32 GPIO 25 (left) --[1k resistor]--> transistor BASE
transistor EMITTER ---------------------> ESP32 GND
ESP32 3V3 ------------------------------> motor wire 1
motor wire 2 ----------------------------> transistor COLLECTOR
diode across the motor: stripe (cathode) on the 3V3 side, other end on the collector side
```

- Left motor and transistor use **GPIO 25**; the right ones use **GPIO 26**.
- Both emitters and the ESP32 GND must be joined (the breadboard ground rail).
- The diode is the black part with a silver stripe. The stripe end goes to 3V3.
- Motors have no polarity that matters for buzzing.

## 3. Upload the program (Arduino IDE)

1. Install the Arduino IDE (the lab laptops may already have it).
2. File > Preferences > "Additional boards manager URLs": add Espressif's ESP32 package link, then Tools > Board > Boards Manager > install "esp32 by Espressif". If you cannot reach the internet from the IDE, tell me and we use MicroPython instead.
3. Tools > Board > "ESP32 Dev Module", and Tools > Port > the new COM port.
4. Open `hardware/esp32_vibration/esp32_vibration.ino` and press Upload.
5. Open Tools > Serial Monitor at 115200, type `PING` and press Enter. It should answer `PONG`.
   Type `V 1 0 400` and the left motor should buzz for 0.4 s. Close the Serial Monitor afterwards,
   because it blocks the port.

## 4. Laptop side

```
pip install pyserial
python tests\check_vibration_hardware.py COM5
```
Replace COM5 with your port. You will be asked 20 times which motor buzzed. Stage 1 passes at 20 of 20.
Then run `pip freeze` and note the pyserial version in `docs/DEPENDENCIES.md`.

## 5. Use it in AGNI

```
python integration\main.py --vibration-port COM5
```
Or set `VIBRATION_PORT = "COM5"` in `integration/config.py`. If the ESP32 is missing or unplugged,
AGNI prints a message and carries on with printed vibration only.

## If something is wrong

| What you see | Likely cause |
| --- | --- |
| No COM port appears | The USB cable is charge-only. Try another cable. |
| `the ESP32 did not answer` | Wrong port, program not uploaded, or Serial Monitor still open. |
| Motor never buzzes | Transistor pins reversed, or the base resistor is not on the GPIO side. |
| Motor buzzes all the time | Collector and emitter swapped, or the transistor is damaged. |
| ESP32 restarts when both motors start | 3V3 supply sags. Tell me; the fix is a separate 2 x AA battery pack for the motors. |