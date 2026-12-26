#include "../firmware/finger_controller.h"
#include "../firmware/servo_check/gate.h"
#include <cstdio>
#include <cstdlib>
#include <initializer_list>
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

// Approach without contact for n ticks, then use exactly three threshold samples.
static int confirm_m2(Rig& r, int n = 10, int adc = 400) {
    for (int i = 0; i < n + 3; ++i) {
        const Sample s = r.tick(i < n ? 0 : adc, i ? Command::None : Command::Close);
        CHECK(s.state == (i == n + 2 ? State::Contact : State::Approach));
    }
    CHECK(r.last == (n + 2) * 10);
    CHECK(r.controller.feedback().filtered_adc == adc);
    return r.last;
}

static void m2_deadband_and_direction() {
    Rig lower(Mode::M2), upper(Mode::M2);
    const int anchor = confirm_m2(lower, 10, 388);
    CHECK(confirm_m2(upper, 10, 412) == anchor);
    for (int i = 0; i < 500; ++i) {
        CHECK(lower.tick(388).command == anchor);
        CHECK(upper.tick(412).command == anchor);
    }
    CHECK(lower.tick(384).command == anchor + 1);
    CHECK(upper.tick(416).command == anchor - 1);
    CHECK(lower.controller.feedback().error == 13);
    CHECK(upper.controller.feedback().error == -13);
}

static void m2_filter_and_rate() {
    Rig r(Mode::M2);
    const int anchor = confirm_m2(r);
    CHECK(r.tick(0, Command::None, 19).state == State::Contact);
    CHECK(r.controller.feedback().filtered_adc == 400 && r.last == anchor);
    CHECK(r.tick(0, Command::None, 1).command == anchor + 3);
    CHECK(r.controller.feedback().filtered_adc == 300);
    CHECK(!r.controller.feedback().rate_limited);  // exactly three requested
    CHECK(r.tick(0, Command::Close, 100).command == anchor + 6);
    CHECK(r.controller.feedback().filtered_adc == 225);
    CHECK(r.controller.feedback().rate_limited);  // six requested, three applied
    CHECK(r.tick(0, Command::None, 101).fault == Fault::Timeout);
    CHECK(r.last == anchor + 6 && r.controller.feedback().filtered_adc == -1);
}

static void m2_clamps_and_reversal() {
    Rig r(Mode::M2);
    const int anchor = confirm_m2(r);
    for (int adc : {0, 799}) {
        for (int i = 0; i < 100; ++i) {
            const int before = r.last;
            CHECK(r.tick(adc).state == State::Hold);
            CHECK(std::abs(r.last - before) <= 3 && std::abs(r.last - anchor) <= 70);
        }
        CHECK(r.last == anchor + (adc == 0 ? 70 : -70));
        CHECK(r.controller.feedback().saturated);
    }
    for (int i = 0; i < 5; ++i) r.tick(0);
    CHECK(r.last > anchor - 70 && !r.controller.feedback().saturated);
    Rig low(Mode::M2), high(Mode::M2);
    confirm_m2(low, 0);
    confirm_m2(high, 58);
    for (int i = 0; i < 100; ++i) {
        CHECK(low.tick(799).command == 20);
        CHECK(high.tick(0).command == 600);
    }
    CHECK(low.controller.feedback().saturated && high.controller.feedback().saturated);
}

static void m2_release_and_rearm() {
    Rig r(Mode::M2);
    for (int i = 0; i < 10; ++i) {
        const int anchor = confirm_m2(r, i + 4, 400);
        CHECK(r.tick(200).command == anchor + 2);
        CHECK(r.tick(0, Command::Open).command == anchor - 8);
        CHECK(r.controller.feedback().filtered_adc == -1);
        while (r.last) {
            const int prev = r.last;
            const Sample s = r.tick(0, Command::Close);
            CHECK(s.command == (prev > 10 ? prev - 10 : 0));
            CHECK(s.state == (s.command ? State::Release : State::Open));
        }
    }
}

static void m2_faults_bypass_filter() {
    for (int adc : {-1, 800, 1023, 1024}) {
        Rig r(Mode::M2);
        confirm_m2(r);
        const int before = r.tick(0).command;
        const Fault fault = (adc < 0 || adc > 1023) ? Fault::Sensor : Fault::Overload;
        CHECK(r.tick(adc, Command::None, 1).fault == fault && r.last == before);
        CHECK(r.tick(0, Command::Stop).fault == fault);
        CHECK(r.tick(300, Command::Reset).fault == fault);
        CHECK(r.tick(299, Command::Reset).state == State::Release && r.last == before);
        CHECK(r.tick().command == before - 10);
    }
    Rig r(Mode::M2);
    confirm_m2(r);
    CHECK(r.tick(0, Command::Stop).fault == Fault::Stop);
    CHECK(r.tick(0, Command::Close).fault == Fault::Stop);
    Rig missing(Mode::M2);
    for (int i = 0; i < 62; ++i) {
        CHECK(missing.tick(299, i ? Command::None : Command::Close).fault == Fault::None);
    }
    CHECK(missing.tick(299).fault == Fault::NoContact && missing.last == 600);
}

static void revised_response_and_deadband() {
    for (int sign : {-1, 1}) {
        Rig edge(Mode::M2R), old(Mode::M2);
        const int anchor = confirm_m2(edge);
        confirm_m2(old);
        CHECK(edge.tick(400 + sign * 20).command == anchor);
        CHECK(edge.controller.feedback().filtered_adc == 400 + sign * 10);
        CHECK(edge.tick(400 + sign * 12).command == anchor - sign);
        CHECK(edge.controller.feedback().error == -sign * 11);
        CHECK(old.tick(400 + sign * 20).command == anchor);
        CHECK(old.controller.feedback().filtered_adc == 400 + sign * 5);
    }
}

static void revised_rate_boundaries() {
    for (int sign : {-1, 1}) {
        for (int magnitude : {10, 11, 22, 23, 34, 35, 46, 47, 100}) {
            Rig r(Mode::M2R);
            const int anchor = confirm_m2(r);
            CHECK(r.tick(799, Command::None, 19).command == anchor);
            const Sample s = r.tick(400 + sign * magnitude * 2, Command::None, 1);
            const int step = magnitude <= 10 ? 0 : magnitude <= 22 ? 1 : magnitude <= 34 ? 2 : 3;
            CHECK(s.command == anchor - sign * step && s.state == State::Hold);
            CHECK(r.controller.feedback().rate_limited == (magnitude > 46));
            CHECK(!r.controller.feedback().saturated);
        }
    }
}

static void revised_bounds_release_and_faults() {
    for (int n : {0, 12, 58}) {
        Rig r(Mode::M2R);
        const int anchor = confirm_m2(r, n);
        for (int adc : {0, 799, 0}) {
            for (int i = 0; i < 100; ++i) {
                const int before = r.last;
                CHECK(r.tick(adc).state == State::Hold);
                CHECK(r.last >= 20 && r.last <= 600 && std::abs(r.last - before) <= 3);
                CHECK(std::abs(r.last - anchor) <= 70);
            }
            CHECK(r.controller.feedback().saturated);
        }
        const int last = r.last;
        CHECK(r.tick(800, Command::None, 1).fault == Fault::Overload && r.last == last);
        CHECK(r.controller.feedback().filtered_adc == -1);
        CHECK(r.tick(0, Command::Reset, 19).state == State::Release);
        while (r.last) CHECK(r.tick().fault == Fault::None);
        confirm_m2(r, 3, 400);
        CHECK(r.tick(400, Command::None, 101).fault == Fault::Timeout);
    }
    Rig stop(Mode::M2R);
    confirm_m2(stop);
    CHECK(stop.tick(400, Command::Stop, 1).fault == Fault::Stop);
    Rig missing(Mode::M2R);
    missing.tick(299, Command::Close);
    for (int i = 1; i < 62; ++i) CHECK(missing.tick(299).fault == Fault::None);
    CHECK(missing.tick(299).fault == Fault::NoContact);
}

static void revised_bounded_jitter() {
    Rig r(Mode::M2R);
    const int anchor = confirm_m2(r);
    for (int t = 0; t < 500; ++t) {
        CHECK(r.tick(398 + (7 * t) % 5).command == anchor);
        CHECK(std::abs(r.controller.feedback().error) <= 2);
    }
}

static void pending_motion() {
    for (int sign : {-1, 1}) {
        Rig r(Mode::M2P);
        const int value = 400 - 20 * sign;
        const int anchor = confirm_m2(r, 10, value);
        for (int i = 0; i < 12; ++i) {
            CHECK(r.tick(value).command == anchor + sign * (i + 2));
            CHECK(r.controller.feedback().error == sign * 20);
        }
        r.tick(0, Command::Open);
        while (r.last) r.tick();
        const int second = confirm_m2(r, 5, value);
        CHECK(r.tick(value).command == second + 2 * sign);
    }
}

static void predictive_limits() {
    for (int close : {0, 15, 58}) {
        Rig r(Mode::M2P);
        const int anchor = confirm_m2(r, close);
        for (int adc : {406, 394, 400}) CHECK(r.tick(adc).command == anchor);
        for (int value : {0, 799, 0}) {
            for (int i = 0; i < 75; ++i) {
                const int before = r.last;
                CHECK(r.tick(value).state == State::Hold);
                CHECK(r.last >= 20 && std::abs(r.last - anchor) <= 70);
                CHECK(std::abs(r.last - before) <= 3);
            }
            CHECK(r.controller.feedback().rate_limited && r.controller.feedback().saturated);
        }
        const int position = r.last;
        CHECK(r.tick(800, Command::None, 1).fault == Fault::Overload && r.last == position);
        CHECK(r.controller.feedback().filtered_adc == -1);
        CHECK(r.tick(0, Command::Reset, 19).state == State::Release);
        while (r.last) r.tick();
        confirm_m2(r);
        CHECK(r.tick(400, Command::None, 101).fault == Fault::Timeout);
    }
}

static void displacement_reference() {
    for (int ref : {399, 456}) {
        Controller c(Mode::M3);
        CHECK(c.step(0, 0, Command::Close, ref).fault == Fault::Sensor);
        CHECK(c.step(20, 0, Command::None, 410).fault == Fault::Sensor);
        CHECK(c.step(40, 0, Command::Reset).fault == Fault::None);
    }
    Controller legacy(Mode::M2P), shared(Mode::M3);
    int anchor = 0;
    for (int tick = 0; tick < 120; ++tick) {
        const int raw = tick < 28 ? 0 : 400;
        const Command command = tick ? Command::None : Command::Close;
        const Sample a = legacy.step(20 * tick, raw, command, 900);
        const Sample b = shared.step(20 * tick, raw, command, tick < 31 ? 400 : 455);
        CHECK(a.fault == Fault::None && b.fault == Fault::None);
        CHECK(a.state == b.state);
        if (tick <= 30) CHECK(a.command == b.command);
        if (tick == 30) anchor = b.command;
        if (tick > 30) CHECK(b.command > anchor && b.command <= anchor + kTrimLimit);
        if (tick == 31) CHECK(b.command == anchor + kHoldRate);
        if (tick >= 30) CHECK(a.command == anchor && legacy.feedback().error == 0);
    }
    CHECK(shared.feedback().saturated);
    CHECK(shared.step(2400, 800, Command::None, 455).fault == Fault::Overload);
}

static void servo_interlock() {
    using bench::Action;
    // Arbitrary small integers for logic tests only. No physical pulse parameters.
    bench::Gate locked({false, 1, 2, 3, 4});
    CHECK(locked.poll(0, false, -1) == Action::Disabled);
    CHECK(locked.poll(1, true, 'A') == Action::Disabled);
    const bench::Limits example = {true, 1, 2, 3, 4};
    bench::Gate boot(example);
    CHECK(boot.poll(0, true, 'A') == Action::Stop);
    CHECK(!boot.active() && boot.poll(1, false, -1) == Action::Disabled);
    for (int release : {0, 1, 2, 3, 4}) {
        bench::Gate gate(example);
        CHECK(gate.poll(0, false, -1) == Action::Disabled);
        CHECK(gate.poll(10, true, 'A') == Action::Write && gate.pulse() == 3);
        CHECK(gate.poll(160, true, '+') == Action::Write && gate.pulse() == 4);
        CHECK(gate.poll(180, true, '.') == Action::Idle && gate.active());
        if (release == 0) CHECK(gate.poll(185, false, -1) == Action::Stop);
        if (release == 1) CHECK(gate.poll(979, true, -1) == Action::Idle &&
                                gate.poll(980, true, '.') == Action::Stop);
        if (release == 2) CHECK(gate.poll(310, true, '+') == Action::Stop);
        if (release == 3) CHECK(gate.poll(309, true, '-') == Action::Stop);
        if (release == 4) CHECK(gate.poll(310, true, 'X') == Action::Stop);
        CHECK(!gate.active() && gate.pulse() == 4);
        CHECK(gate.poll(1200, true, 'A') == Action::Disabled);
    }
}

static void invalid_servo_configuration() {
    using bench::Limits;
    for (const Limits& limits : {Limits{true, 6, 1, 2, 3}, Limits{true, 0, 1, 1, 3},
                                  Limits{true, 0, 0, 1, 2}, Limits{true, 5, 1, 2, 4096}}) {
        CHECK(!limits.usable());
    }
    bench::Gate rollover({true, 5, 1, 2, 3});
    rollover.poll(UINT32_MAX - 101, false, -1);
    CHECK(rollover.poll(UINT32_MAX - 100, true, 'A') == bench::Action::Write);
    CHECK(rollover.poll(49, true, '-') == bench::Action::Write && rollover.pulse() == 1);
    CHECK(rollover.poll(199, true, '-') == bench::Action::Stop);
}

int main() {
    void (*tests[])() = {fixed_closure, persistent_contact, missing_contact,
                         sensor_limits, stop_and_recover, clock_wrap_and_watchdog,
                         stop_between_ticks, timeout_recovery, repeat_cycles,
                         m2_deadband_and_direction, m2_filter_and_rate, m2_clamps_and_reversal,
                         m2_release_and_rearm, m2_faults_bypass_filter,
                         revised_response_and_deadband, revised_rate_boundaries,
                         revised_bounds_release_and_faults, revised_bounded_jitter,
                         pending_motion, predictive_limits, displacement_reference,
                         servo_interlock, invalid_servo_configuration};
    for (auto test : tests) test();
    std::printf("%zu controller and interlock tests passed\n", sizeof(tests) / sizeof(tests[0]));
}
