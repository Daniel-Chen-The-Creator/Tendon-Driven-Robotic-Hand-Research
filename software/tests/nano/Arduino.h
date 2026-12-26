#pragma once
#ifdef ARDUINO
#error Host-side test double only
#endif
#include <assert.h>
#include <stdint.h>
#include <stdio.h>

enum { A0=0, A1, A2, A3, A4, A5, A6, HIGH=1, LOW=0, OUTPUT=1, INPUT_PULLUP=2 };
#define F(text) text
uint32_t clock_ms = 0;
int pin7 = -1, pin2 = HIGH;
int scans[7] = {};
uint32_t millis() { return clock_ms; }
void delay(uint32_t ms) { clock_ms += ms; }
void pinMode(int, int) {}
void digitalWrite(int pin, int value) { assert(pin == 7); pin7 = value; }
int digitalRead(int pin) { assert(pin == 2); return pin2; }
int analogRead(int pin) {
    assert(pin >= A0 && pin <= A6 && pin != A4 && pin != A5);
    return ++scans[pin] % 2 ? 777 : 100 + 10 * pin;
}
struct Console {
    int incoming = -1;
    int count = 0;
    void begin(int rate) { assert(rate == 115200); }
    int available() { return count; }
    int read() {
        if (count == 0) return -1;
        --count;
        return incoming;
    }
    void inject(char key, int copies=1) { incoming=key; count=copies; }
    void print(const char* str) { fputs(str, stdout); }
    void print(char c) { putchar(c); }
    void println(int n) { printf("%d\r\n",n); }
    void println(const char* s) { printf("%s\r\n",s); }
} Serial;
