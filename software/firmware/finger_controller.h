#pragma once
#include <stdint.h>

namespace hand {

// Synthetic fixture parameters. These are NOT servo angles or PWM settings.
constexpr uint32_t kTickMs = 20;
constexpr uint32_t kWatchdogMs = 100;
constexpr int kStep = 10;            // normalized closure in thousandths
constexpr int kMaxClosure = 600;
constexpr int kAdcMax = 1023;
constexpr int kContact = 300;
constexpr int kOverload = 800;
constexpr uint8_t kPersistence = 3;

enum class Mode : uint8_t { M0, M1 };
enum class Command : uint8_t { None, Close, Open, Stop, Reset };
enum class State : uint8_t { Open, Approach, Contact, Hold, Release, Fault };
enum class Fault : uint8_t { None, Stop, Sensor, Overload, Timeout, NoContact };

struct Sample {
    State state;
    Fault fault;
    int command;  // requested closure, not measured finger position
};

class Controller {
public:
    explicit Controller(Mode mode) : mode_(mode) {}

    // One fresh ADC reading per call. No sleeping, PWM, allocation or serial I/O.
    Sample step(uint32_t now_ms, int adc, Command cmd = Command::None) {
        const uint32_t elapsed = now_ms - last_ms_;  // unsigned clock rollover
        const bool late = started_ && elapsed > kWatchdogMs;
        const bool due = !started_ || elapsed >= kTickMs;
        if (due) {
            started_ = true;
            last_ms_ = now_ms;  // never catch up with a burst of extra steps
        }

        if (out_.state == State::Fault) {
            // Preserve the first fault. A clean reset allows only a release.
            if (cmd == Command::Reset && !late && adc >= 0 && adc < kContact) {
                out_.fault = Fault::None;
                request_release();
            }
            return out_;
        }
        if (cmd == Command::Stop) return fail(Fault::Stop);
        if (adc < 0 || adc > kAdcMax) return fail(Fault::Sensor);
        if (adc >= kOverload) return fail(Fault::Overload);
        if (late) return fail(Fault::Timeout);

        if (cmd == Command::Open) {
            request_release();
        } else if (cmd == Command::Close && out_.state == State::Open) {
            above_ = at_limit_ = 0;
            out_.state = State::Approach;
        }
        if (!due) return out_;

        switch (out_.state) {
            case State::Approach:
                approach(adc);
                break;
            case State::Contact:
                out_.state = State::Hold;  // latched even if the signal drops
                break;
            case State::Release:
                out_.command = (out_.command > kStep) ? out_.command - kStep : 0;
                if (!out_.command) out_.state = State::Open;
                break;
            default:
                break;
        }
        return out_;
    }

private:
    void approach(int adc) {
        if (mode_ == Mode::M1) {
            above_ = adc >= kContact ? above_ + 1 : 0;
            if (above_ >= kPersistence) {
                out_.state = State::Contact;
                return;  // do not tighten on the confirming sample
            }
            // Allow three readings at the limit before declaring missing contact.
            if (out_.command == kMaxClosure) {
                if (++at_limit_ >= kPersistence) fail(Fault::NoContact);
                return;
            }
        }
        out_.command += kStep;
        if (out_.command >= kMaxClosure) {
            out_.command = kMaxClosure;
            if (mode_ == Mode::M0) out_.state = State::Hold;
        }
    }

    void request_release() {
        out_.state = out_.command ? State::Release : State::Open;
    }

    Sample fail(Fault fault) {
        out_.state = State::Fault;
        out_.fault = fault;
        return out_;  // freeze request; a software latch cannot disconnect power
    }

    const Mode mode_;
    Sample out_ = {State::Open, Fault::None, 0};
    uint32_t last_ms_ = 0;
    bool started_ = false;
    uint8_t above_ = 0, at_limit_ = 0;
};

}  // namespace hand
