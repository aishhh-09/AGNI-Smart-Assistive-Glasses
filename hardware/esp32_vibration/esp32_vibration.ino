// AGNI stage 1: two vibration motors on an ESP32, commanded from the laptop over USB.
//
// The laptop sends one text line per command (115200 baud):
//   V <left 0|1> <right 0|1> <ms> <ms> <ms> ...   e.g.  V 1 0 200 100 200
//       durations alternate ON, OFF, ON, ... and start with ON
//   STOP   switch both motors off
//   PING   the ESP32 answers PONG (the laptop uses this to check the cable)
// A good command is answered OK, a bad one ERR. A new command replaces the old one.
//
// Wiring: GPIO 25 -> 1k resistor -> base of the LEFT motor's transistor,
//         GPIO 26 -> 1k resistor -> base of the RIGHT motor's transistor.

const int LEFT_PIN = 25;
const int RIGHT_PIN = 26;
const int MAX_STEPS = 12;                 // longest pattern accepted
const unsigned long MAX_STEP_MS = 2000;   // longest single on or off time accepted

struct Motor {
  int pin;
  unsigned long steps[MAX_STEPS];
  int count;
  int index;
  unsigned long changeAt;
  bool running;
};

Motor leftMotor = {LEFT_PIN, {0}, 0, 0, 0, false};
Motor rightMotor = {RIGHT_PIN, {0}, 0, 0, 0, false};
String line = "";

void motorOff(Motor &m) {
  digitalWrite(m.pin, LOW);
  m.running = false;
}

void motorStart(Motor &m, const unsigned long *steps, int count) {
  for (int i = 0; i < count; i++) m.steps[i] = steps[i];
  m.count = count;
  m.index = 0;
  m.running = true;
  digitalWrite(m.pin, HIGH);
  m.changeAt = millis() + m.steps[0];
}

void motorUpdate(Motor &m) {
  if (!m.running) return;
  if ((long)(millis() - m.changeAt) < 0) return;   // not time yet
  m.index++;
  if (m.index >= m.count) {
    motorOff(m);
    return;
  }
  digitalWrite(m.pin, (m.index % 2 == 0) ? HIGH : LOW);
  m.changeAt = millis() + m.steps[m.index];
}

// Splits a line on spaces. Returns how many parts were found (at most maxParts).
int splitLine(const String &text, String parts[], int maxParts) {
  int count = 0;
  int start = 0;
  while (start < (int)text.length() && count < maxParts) {
    int space = text.indexOf(' ', start);
    if (space < 0) space = text.length();
    if (space > start) parts[count++] = text.substring(start, space);
    start = space + 1;
  }
  return count;
}

void handleLine(String text) {
  text.trim();
  if (text.length() == 0) return;
  if (text == "PING") { Serial.println("PONG"); return; }
  if (text == "STOP") { motorOff(leftMotor); motorOff(rightMotor); Serial.println("OK"); return; }

  String parts[3 + MAX_STEPS + 1];
  int n = splitLine(text, parts, 3 + MAX_STEPS + 1);
  int steps = n - 3;
  if (n < 4 || parts[0] != "V" || steps > MAX_STEPS) { Serial.println("ERR"); return; }

  unsigned long durations[MAX_STEPS];
  for (int i = 0; i < steps; i++) {
    long value = parts[3 + i].toInt();
    if (value < 1 || value > (long)MAX_STEP_MS) { Serial.println("ERR"); return; }
    durations[i] = (unsigned long)value;
  }

  motorOff(leftMotor);
  motorOff(rightMotor);
  if (parts[1] == "1") motorStart(leftMotor, durations, steps);
  if (parts[2] == "1") motorStart(rightMotor, durations, steps);
  Serial.println("OK");
}

void setup() {
  pinMode(LEFT_PIN, OUTPUT);
  pinMode(RIGHT_PIN, OUTPUT);
  digitalWrite(LEFT_PIN, LOW);
  digitalWrite(RIGHT_PIN, LOW);
  Serial.begin(115200);
}

void loop() {
  while (Serial.available()) {
    char c = (char)Serial.read();
    if (c == '\n') {
      handleLine(line);
      line = "";
    } else if (c != '\r' && line.length() < 120) {
      line += c;
    }
  }
  motorUpdate(leftMotor);
  motorUpdate(rightMotor);
}