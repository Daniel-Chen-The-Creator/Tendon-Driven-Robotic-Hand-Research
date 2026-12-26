// Only the native test compiler includes this file. All pin and bus operations are in RAM.
#include "under_test.h"

int main(int argc, char** argv) {
#ifdef SENSOR_SKETCH
    (void)argc;
    (void)argv;
    setup();
    for (clock_ms=0; clock_ms<50; ++clock_ms) loop();
    clock_ms=200;
    loop();
    loop();
    for (uint8_t pin : inputs) assert(scans[pin]==6);
    assert(pin7==-1);
#else
    assert(argc==2);
    const char kind=argv[1][0];
    setup();
    assert(pin7==HIGH);
    loop();
    if (kind=='D') {
        pin2=LOW;
        Serial.inject('A');
        loop();
        assert(!Wire.started && pin7==HIGH);
        return 0;
    }
    assert(Wire.started && Wire.data[0xfe]==121);
    for (int i=0; i<16; ++i) assert(Wire.data[6+4*i+3]==0x10);
    pin2=LOW;
    Serial.inject('A');
    loop();
    assert(pin7==LOW && Wire.data[6+4+2]==3);
    clock_ms+=160;
    Serial.inject('+');
    loop();
    assert(pin7==LOW && Wire.data[6+4+2]==4);
    clock_ms+=160;
    if (kind=='W') { Wire.fail=true; Serial.inject('-'); }
    if (kind=='T') { Wire.timeout=true; Serial.inject('-'); }
    if (kind=='B') Serial.inject('-',2);
    if (kind=='R') pin2=HIGH;
    if (kind=='I') clock_ms+=800;
    loop();
    assert(pin7==HIGH && !gate.active());
    pin2=LOW;
    Serial.inject('A');
    loop();
    assert(pin7==HIGH);
#endif
    return 0;
}
