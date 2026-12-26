#pragma once
#include <stdint.h>

namespace bench {

struct Limits {
    bool enabled;
    uint8_t channel;
    uint16_t low, rest, high;  // measured PCA ticks at the verified frame frequency

    bool usable() const {
        return enabled && channel < 6 && low > 0 && low < rest && rest < high && high < 4096;
    }
};

enum class Action : uint8_t { Disabled, Idle, Write, Stop };

class Gate {
public:
    explicit Gate(Limits limits) : limits_(limits), pulse_(limits.rest) {}
    uint16_t pulse() const { return pulse_; }
    bool active() const { return armed_ && !fault_; }
    Action stop() {
        fault_ = true;
        armed_ = false;
        return Action::Stop;
    }
    Action poll(uint32_t now, bool pressed, int key) {
        if (fault_ || !limits_.usable()) return Action::Disabled;
        if (!pressed) {
            released_ = true;
            if (armed_ || key != -1) return stop();
            return Action::Disabled;
        }
        if (!armed_) {
            if (key == -1) return Action::Disabled;
            if (key != 'A' || !released_) return stop();
            armed_ = true;
            last_ = moved_ = now;
            return Action::Write;
        }
        if (uint32_t(now - last_) >= 800) return stop();
        if (key == -1) return Action::Idle;
        last_ = now;
        if (key == '.') return Action::Idle;
        if ((key != '+' && key != '-') || uint32_t(now - moved_) < 150) return stop();
        if ((key == '+' && pulse_ >= limits_.high) ||
            (key == '-' && pulse_ <= limits_.low)) return stop();
        pulse_ = key == '+' ? pulse_ + 1 : pulse_ - 1;
        moved_ = now;
        return Action::Write;
    }

private:
    const Limits limits_;
    uint16_t pulse_;
    bool armed_ = false, released_ = false, fault_ = false;
    uint32_t last_ = 0, moved_ = 0;
};

}  // namespace bench
