#pragma once

// Offline displacement experiment. A separate marker channel supplies integer micrometres.
// This supervisor has no access to mass, load, friction or the perturbation schedule.
namespace study {
constexpr int kMissing = -99999;

class Supervisor {
public:
    explicit Supervisor(int fixed) : fixed_(fixed), target_(fixed ? fixed : 410) {}

    int update(int z) {
        if (fixed_) return target_;
        if (z == kMissing) {
            streak_ = 0;
            if (++missing_ >= 3) active_ = false;
        } else {
            missing_ = 0;
            streak_ = z >= 500 ? streak_ + 1 : 0;
            if (streak_ >= 2) active_ = true;
        }
        return ramp(active_);
    }

    int ramp(bool raised) {
        active_ = raised;
        const int goal = raised ? 455 : 410;
        if (target_ < goal) target_ = target_ + 12 > goal ? goal : target_ + 12;
        if (target_ > goal) target_ = target_ - 12 < goal ? goal : target_ - 12;
        return target_;
    }

    bool active() const { return active_; }

    void release() {
        target_ = fixed_ ? fixed_ : 410;
        active_ = false;
        streak_ = missing_ = 0;
    }

private:
    const int fixed_;
    int target_, streak_ = 0, missing_ = 0;
    bool active_ = false;
};
}  // namespace study
