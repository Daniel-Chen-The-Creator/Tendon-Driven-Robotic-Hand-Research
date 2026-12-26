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

// M2 simulation settings. The outer loop commands a bounded change per tick.
constexpr int kTarget = 400;
constexpr int kDeadband = 12;
constexpr int kCountsPerStep = 32;
constexpr int kHoldRate = 3;
constexpr int kTrimLimit = 70;

// M2R reserves two ADC counts for the fixture jitter. Scoring remains 400 +/- 12.
constexpr int kRevisedDeadband = 10;
constexpr int kRevisedCountsPerStep = 12;

// M2P estimates pending response from the last four applied command changes.
constexpr int kHistory = 4;
constexpr int kPredictGain = 2;
constexpr int kPredictDeadband = 6;
constexpr int kPredictCountsPerStep = 10;

// The last two variants are counterfactuals for the offline factorial study.
enum class Mode : uint8_t { M0, M1, M2, M2R, M2P, M3, RHistory, PPlain };
inline bool regulates(Mode mode) {
    return mode == Mode::M2 || mode == Mode::M2R || mode == Mode::M2P ||
           mode == Mode::RHistory || mode == Mode::PPlain || mode == Mode::M3;
}
inline bool predicts(Mode mode) {
    return mode == Mode::M2P || mode == Mode::RHistory || mode == Mode::M3;
}
enum class Command : uint8_t { None, Close, Open, Stop, Reset };
enum class State : uint8_t { Open, Approach, Contact, Hold, Release, Fault };
enum class Fault : uint8_t { None, Stop, Sensor, Overload, Timeout, NoContact };

struct Sample {
    State state;
    Fault fault;
    int command;  // requested closure, not measured finger position
};

struct Feedback {
    int filtered_adc = -1;  // inactive outside feedback CONTACT/HOLD
    int error = 0;          // target minus measured filter, before prediction
    bool rate_limited = false;
    bool saturated = false;
};

class Controller {
public:
    explicit Controller(Mode mode) : mode_(mode) {}
    const Feedback& feedback() const { return feedback_; }

    // One fresh ADC reading per call. No sleeping, PWM, allocation or serial I/O.
    Sample step(uint32_t now_ms, int adc, Command cmd = Command::None, int target = kTarget) {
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
        if (mode_ != Mode::M3) target = kTarget;
        if (target < kTarget || target > 455) return fail(Fault::Sensor);

        if (cmd == Command::Open) {
            request_release();
        } else if (cmd == Command::Close && out_.state == State::Open) {
            above_ = at_limit_ = 0;
            out_.state = State::Approach;
        }
        if (!due) return out_;

        switch (out_.state) {
            case State::Approach:
                approach(adc, target);
                break;
            case State::Contact:
                out_.state = State::Hold;
                if (regulates(mode_)) maintain(adc, target);
                break;
            case State::Hold:
                if (regulates(mode_)) maintain(adc, target);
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
    void approach(int adc, int target) {
        if (mode_ != Mode::M0) {
            above_ = adc >= kContact ? above_ + 1 : 0;
            if (above_ >= kPersistence) {
                out_.state = State::Contact;
                if (regulates(mode_)) {
                    anchor_ = out_.command;
                    if (predicts(mode_)) {
                        for (int& item : history_) item = anchor_;
                        oldest_ = 0;
                    }
                    filtered_q4_ = adc * 16;
                    feedback_.filtered_adc = adc;
                    feedback_.error = target - adc;
                }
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

    void maintain(int adc, int target) {
        // Four fractional bits. M2R and M2P halve the old sample weight at each tick.
        const bool narrow = mode_ == Mode::M2P || mode_ == Mode::PPlain || mode_ == Mode::M3;
        const bool revised = mode_ != Mode::M2;
        const int band = narrow ? kPredictDeadband : revised ? kRevisedDeadband : kDeadband;
        const int divisor = narrow ? kPredictCountsPerStep :
                            revised ? kRevisedCountsPerStep : kCountsPerStep;
        filtered_q4_ = revised ? (filtered_q4_ + 16L * adc + 1) / 2
                               : (3L * filtered_q4_ + 16L * adc + 2) / 4;
        feedback_.filtered_adc = (filtered_q4_ + 8) / 16;
        feedback_.error = target - feedback_.filtered_adc;
        int error = feedback_.error;
        if (predicts(mode_)) {
            error -= kPredictGain * (out_.command - history_[oldest_]);
            history_[oldest_] = out_.command;
            oldest_ = (oldest_ + 1) % kHistory;
        }
        const int excess = (error < 0 ? -error : error) - band;
        const int requested = excess > 0 ? (excess + divisor - 1) / divisor : 0;
        feedback_.rate_limited = requested > kHoldRate;
        const int step = feedback_.rate_limited ? kHoldRate : requested;
        const int next = out_.command + (error < 0 ? -step : step);
        // Never integrate beyond the contact-relative window or the hard stops.
        const int low = anchor_ - kTrimLimit < 2 * kStep ? 2 * kStep : anchor_ - kTrimLimit;
        const int high = anchor_ + kTrimLimit > kMaxClosure ? kMaxClosure : anchor_ + kTrimLimit;
        out_.command = next < low ? low : (next > high ? high : next);
        feedback_.saturated = next != out_.command;
    }

    void request_release() {
        feedback_ = Feedback{};
        out_.state = out_.command ? State::Release : State::Open;
    }

    Sample fail(Fault fault) {
        feedback_ = Feedback{};
        out_.state = State::Fault;
        out_.fault = fault;
        return out_;  // freeze request; a software latch cannot disconnect power
    }

    const Mode mode_;
    Sample out_ = {State::Open, Fault::None, 0};
    uint32_t last_ms_ = 0;
    bool started_ = false;
    uint8_t above_ = 0, at_limit_ = 0;
    Feedback feedback_;
    int anchor_ = 0, filtered_q4_ = 0;
    int history_[kHistory] = {};
    uint8_t oldest_ = 0;
};

}  // namespace hand
