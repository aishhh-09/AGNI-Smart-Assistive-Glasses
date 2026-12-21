"""Sends AGNI's vibration commands to the ESP32 over a USB cable (stage 1).

It has the same send(command) method as VibrationSimulator, so the output
manager uses it without any other change. It also prints the same VIBRATION line,
so the logs look the same with or without the hardware.

Needs pyserial:  pip install pyserial
"""
import threading
import time

MAX_STEPS = 12          # must match the ESP32 program


class SerialVibrator:
    def __init__(self, port, baud=115200, serial_module=None, settle_seconds=2.0,
                 check_seconds=4.0):
        if serial_module is None:
            import serial as serial_module      # pyserial
        self._lock = threading.Lock()
        self.history = []
        self.broken = False
        self._port = serial_module.Serial(port, baud, timeout=1, write_timeout=1)
        time.sleep(settle_seconds)      # opening the port restarts the ESP32
        if not self._answers_ping(check_seconds):
            self._port.close()
            raise RuntimeError("the ESP32 did not answer. Is the AGNI program "
                               "uploaded, and is this the right COM port?")

    def _answers_ping(self, check_seconds):
        end = time.monotonic() + check_seconds
        while time.monotonic() < end:
            self._port.write(b"PING\n")
            for _ in range(3):
                reply = self._port.readline().decode(errors="replace").strip()
                if reply == "PONG":
                    return True
        return False

    @staticmethod
    def make_line(command):
        steps = [max(1, int(ms)) for ms in command["pattern_ms"]][:MAX_STEPS]
        return "V {} {} {}\n".format(int(bool(command["left"])),
                                     int(bool(command["right"])),
                                     " ".join(str(ms) for ms in steps))

    def send(self, command):
        self.history.append(command)
        motors = [name for name in ("left", "right") if command[name]]
        print(f"VIBRATION: {' + '.join(motors)} motor(s), "
              f"pattern {command['pattern_ms']} ms, {command['reason']}")
        if self.broken:
            return
        try:
            with self._lock:
                self._port.reset_input_buffer()     # drop the ESP32's old "OK" replies
                self._port.write(self.make_line(command).encode("ascii"))
        except Exception as error:
            self.broken = True
            print(f"VIBRATION HARDWARE: lost the ESP32 ({error}). "
                  "Vibration alerts are only printed from now on.")

    def close(self):
        try:
            with self._lock:
                self._port.write(b"STOP\n")
                self._port.close()
        except Exception:
            pass