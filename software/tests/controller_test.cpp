#include "../firmware/finger_controller.h"
#include <cstdio>
#include <cstdlib>
#include <stdint.h>

using namespace hand;

#define CHECK(expr) do { if (!(expr)) { \
    std::fprintf(stderr, "%s:%d failed: %s\n", __FILE__, __LINE__, #expr); \
    std::exit(1); \
} } while (false)

struct Rig {
    explicit Rig(Mode mode = Mode::M1) : controller(mode) {}
    Controller controller;
    uint32_t now = 0;
    int last = 0;

    Sample tick(int adc = 0, Command cmd = Command::None, uint32_t dt = 20) {
        now += dt;
        const Sample s = controller.step(now, adc, cmd);
        CHECK(s.command >= 0 && s.command <= 600);
        CHECK(std::abs(s.command - last) <= 10);
        CHECK((s.state == State::Fault) == (s.fault != Fault::None));
        last = s.command;
        return s;
    }
};

static void fixed_closure() {
    Rig free(Mode::M0), loaded(Mode::M0);
    for (int i = 0; i < 70; ++i) {
        const Command cmd = i == 0 ? Command::Close : Command::None;
        const Sample a = free.tick(0, cmd);
        const Sample b = loaded.tick(799, cmd);
        CHECK(a.command == b.command && a.state == b.state);
        CHECK(a.state == State::Approach || a.state == State::Hold);
    }
    CHECK(free.last == 600 && loaded.tick().state == State::Hold);
}

static void persistent_contact() {
    Rig r;
    CHECK(r.tick().state == State::Open && r.last == 0);
    CHECK(r.tick(0, Command::Close).state == State::Approach);
    const int readings[] = {301, 300, 299, 300, 300};
    for (int adc : readings) {
        const int before = r.last;
        CHECK(r.tick(adc).state == State::Approach && r.last == before + 10);
    }
    const int contact = r.last;
    CHECK(r.tick(300).state == State::Contact && r.last == contact);
    CHECK(r.tick(0).state == State::Hold);
    for (int i = 0; i < 500; ++i) {
        CHECK(r.tick(0, Command::Close).state == State::Hold && r.last == contact);
    }
}

static void missing_contact() {
    Rig r;
    Sample s = r.tick(0, Command::Close);
    for (int i = 0; i < 70 && s.state != State::Fault; ++i) {
        CHECK(s.state == State::Approach);
        s = r.tick(299);
    }
    CHECK(s.fault == Fault::NoContact && s.command == 600);
    CHECK(r.tick(300, Command::Close).fault == Fault::NoContact);
}

static void sensor_limits() {
    const int invalid[] = {-1, 1024, 800, 1023};
    const Mode modes[] = {Mode::M0, Mode::M1};
    for (Mode mode : modes) {
        for (int adc : invalid) {
            Rig r(mode);
            r.tick(0, Command::Close);
            const int before = r.tick(799).command;
            const Fault fault = adc < 0 || adc > 1023 ? Fault::Sensor : Fault::Overload;
            CHECK(r.tick(adc).fault == fault && r.last == before);
            CHECK(r.tick(0, Command::Open).fault == fault);
        }
    }
}

static void stop_and_recover() {
    Rig r;
    r.tick(0, Command::Close);
    for (int i = 0; i < 12; ++i) r.tick();
    const int stopped = r.last;
    CHECK(r.tick(0, Command::Stop).fault == Fault::Stop && r.last == stopped);
    CHECK(r.tick(0, Command::Close).fault == Fault::Stop);
    CHECK(r.tick(0, Command::Open).fault == Fault::Stop);
    CHECK(r.tick(300, Command::Reset).fault == Fault::Stop && r.last == stopped);
    CHECK(r.tick(299, Command::Reset).state == State::Release);
    for (int i = 0; i < 15; ++i) r.tick();
    CHECK(r.tick().state == State::Open && r.last == 0);
    CHECK(r.tick(0, Command::Stop).fault == Fault::Stop);
    CHECK(r.tick(0, Command::Reset).state == State::Open);
}

static void clock_wrap_and_watchdog() {
    Rig r;
    r.now = UINT32_MAX - 30;
    r.tick(0, Command::Close);
    CHECK(r.tick().state == State::Approach);
    CHECK(r.tick(0, Command::None, 100).fault == Fault::None);
    const int before = r.last;
    CHECK(r.tick(0, Command::None, 101).fault == Fault::Timeout && r.last == before);
    CHECK(r.tick().fault == Fault::Timeout);
}

static void stop_between_ticks() {
    const Mode modes[] = {Mode::M0, Mode::M1};
    for (Mode mode : modes) {
        Rig r(mode);
        CHECK(r.tick(0, Command::Close).command == 10);
        CHECK(r.tick(0, Command::Stop, 1).fault == Fault::Stop && r.last == 10);
        CHECK(r.tick(800, Command::Reset, 19).fault == Fault::Stop && r.last == 10);
        CHECK(r.tick(-1, Command::Reset).fault == Fault::Stop && r.last == 10);
        CHECK(r.tick(299, Command::Reset).state == State::Release && r.last == 10);
        CHECK(r.tick(0, Command::Close).state == State::Open && r.last == 0);
    }
}

static void timeout_recovery() {
    Rig r;
    r.tick(0, Command::Close);
    CHECK(r.tick(0, Command::None, 100).command == 20);  // no catch-up
    CHECK(r.tick(0, Command::Reset, 101).fault == Fault::Timeout && r.last == 20);
    CHECK(r.tick(0, Command::Reset, 101).fault == Fault::Timeout && r.last == 20);
    CHECK(r.tick(299, Command::Reset).state == State::Release && r.last == 20);
    CHECK(r.tick().command == 10);
    CHECK(r.tick().state == State::Open && r.last == 0);
}

static void repeat_cycles() {
    Rig r;
    for (int cycle = 0; cycle < 20; ++cycle) {
        CHECK(r.tick(0, Command::Close).state == State::Approach);
        for (int i = 0; i < 5 + cycle; ++i) r.tick();
        r.tick(310);
        r.tick(310);
        CHECK(r.tick(310).state == State::Contact);
        CHECK(r.tick().state == State::Hold);
        CHECK(r.tick(0, Command::Open).state == State::Release);
        for (int i = 0; i < 30 && r.last > 0; ++i) {
            const int before = r.last;
            CHECK(r.tick(0, Command::Close).command == before - 10);
        }
        CHECK(r.tick().state == State::Open && r.last == 0);
    }
}

int main() {
    void (*tests[])() = {fixed_closure, persistent_contact, missing_contact,
                         sensor_limits, stop_and_recover, clock_wrap_and_watchdog,
                         stop_between_ticks, timeout_recovery, repeat_cycles};
    for (auto test : tests) test();
    std::printf("%zu controller tests passed\n", sizeof(tests) / sizeof(tests[0]));
}
