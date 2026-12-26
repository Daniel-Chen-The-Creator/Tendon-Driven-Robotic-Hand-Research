// Classic Nano, standalone passive sensor capture. Disconnect the motor supply.
#include <Arduino.h>

const uint8_t inputs[] = {A0, A1, A2, A3, A6};
uint32_t sequence = 0, last = 0;

void setup() {
  Serial.begin(115200);
  last = millis();
}

void loop() {
  const uint32_t now = millis();
  if (uint32_t(now - last) < 20) return;
  last = now;
  int adc[5];
  for (uint8_t i = 0; i < 5; ++i) {
    analogRead(inputs[i]);  // discard first conversion after a channel change
    adc[i] = analogRead(inputs[i]);
  }
  char row[56];
  const int count = snprintf(row, sizeof row, "F1,%lu,%lu,%d,%d,%d,%d,%d",
                             (unsigned long)sequence++, (unsigned long)now,
                             adc[0], adc[1], adc[2], adc[3], adc[4]);
  if (count <= 0 || count >= int(sizeof row)) return;
  uint8_t sum = 0;
  for (int i = 0; i < count; ++i) sum += uint8_t(row[i]);
  Serial.print(row);
  Serial.print(',');
  Serial.println(sum);
}
