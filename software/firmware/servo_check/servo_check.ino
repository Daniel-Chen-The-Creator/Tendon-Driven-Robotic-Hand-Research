// One uncoupled servo only. A physical actuator power disconnect is required.
// No outputs can be armed until independently verified limits are entered here.
#include <Arduino.h>
#include <Wire.h>
#include "gate.h"

const bench::Limits limits = {false, 0, 0, 0, 0};
const uint8_t enablePin = 7, holdPin = 2, address = 0x40;
bench::Gate gate(limits);

bool writeRegister(uint8_t reg, uint8_t value) {
  Wire.beginTransmission(address);
  Wire.write(reg);
  Wire.write(value);
  return Wire.endTransmission() == 0 && !Wire.getWireTimeoutFlag();
}

bool checkRegister(uint8_t reg, uint8_t value) {
  Wire.beginTransmission(address);
  Wire.write(reg);
  if (Wire.endTransmission() != 0) return false;
  if (Wire.requestFrom(address, uint8_t(1)) != 1) return false;
  return Wire.read() == value && !Wire.getWireTimeoutFlag();
}

bool programChannel(uint8_t channel, uint16_t ticks) {
  const uint8_t reg = 6 + 4 * channel;
  const uint8_t values[] = {0, 0, uint8_t(ticks), uint8_t(ticks ? ticks >> 8 : 0x10)};
  Wire.beginTransmission(address);
  Wire.write(reg);
  Wire.write(values, sizeof values);
  if (Wire.endTransmission() != 0 || Wire.getWireTimeoutFlag()) return false;
  for (uint8_t i = 0; i < 4; ++i) {
    if (!checkRegister(reg + i, values[i])) return false;
  }
  return true;
}

bool configure() {
  Wire.begin();
  Wire.setWireTimeout(3000, true);
  // Sleep for prescale. Internal 25 MHz nominal clock, 50 Hz nominal frame.
  if (!writeRegister(0x00, 0x30) || !writeRegister(0x01, 0x04) ||
      !writeRegister(0xfe, 121) || !writeRegister(0x00, 0x20)) return false;
  delay(1);
  if (!checkRegister(0x00, 0x20) || !checkRegister(0x01, 0x04) ||
      !checkRegister(0xfe, 121)) return false;
  for (uint8_t i = 0; i < 16; ++i) {
    if (!programChannel(i, 0)) return false;
  }
  return true;
}

void haltOutput() {
  digitalWrite(enablePin, HIGH);
  gate.stop();
  Serial.println(F("LATCHED OFF"));
}

void setup() {
  digitalWrite(enablePin, HIGH);
  pinMode(enablePin, OUTPUT);
  pinMode(holdPin, INPUT_PULLUP);
  Serial.begin(115200);
  if (!limits.usable() || !configure()) {
    haltOutput();
    return;
  }
  Serial.println(F("OFF"));
}

void loop() {
  if (Serial.available() > 1) {
    haltOutput();
    while (Serial.available()) Serial.read();
    return;
  }
  const int key = Serial.read();
  const bench::Action action = gate.poll(millis(), digitalRead(holdPin) == LOW, key);
  if (action == bench::Action::Stop) {
    haltOutput();
  } else if (action == bench::Action::Disabled) {
    digitalWrite(enablePin, HIGH);
  } else if (action == bench::Action::Write) {
    // Keep OE high during updates. Recheck the switch and input queue before enabling.
    digitalWrite(enablePin, HIGH);
    if (!programChannel(limits.channel, gate.pulse()) ||
        digitalRead(holdPin) != LOW || Serial.available() || !gate.active()) {
      haltOutput();
      return;
    }
    digitalWrite(enablePin, LOW);
    Serial.println(gate.pulse());
  }
}
