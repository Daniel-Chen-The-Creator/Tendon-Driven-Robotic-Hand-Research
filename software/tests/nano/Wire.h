#pragma once
#include "Arduino.h"

struct TestBus {
    bool started = false, fail = false, timeout = false;
    uint8_t data[256] = {}, reg = 0, offset = 0;
    void begin() { started = true; }
    void setWireTimeout(uint32_t us, bool reset) { assert(us && reset); }
    bool getWireTimeoutFlag() { return timeout; }
    void beginTransmission(uint8_t address) {
        assert(started && address==0x40 && pin7==HIGH);
        offset = 0;
    }
    void write(uint8_t value) {
        if (offset==0) reg = value;
        else data[reg + offset - 1] = value;
        ++offset;
    }
    void write(const uint8_t* src, unsigned count) {
        for (unsigned i=0; i<count; ++i) write(src[i]);
    }
    int endTransmission() { return fail ? 1 : 0; }
    int requestFrom(uint8_t address, uint8_t count) {
        assert(address==0x40 && count==1);
        return count;
    }
    uint8_t read() { return data[reg]; }
} Wire;
