// Local MuJoCo harness. A fault stops the entire synthetic trial at its first rejected frame.
#include "../firmware/finger_controller.h"
#include "../sim/motion_observer.h"

#include <iostream>
#include <sstream>
#include <string>

using namespace hand;

int main(int argc, char** argv) {
    const bool transient = argc == 3 && std::string(argv[2]) == "--transient";
    if (argc != 2 && !transient) return 2;
    const std::string name = argv[1];
    Mode mode;
    if (name == "M0") mode = Mode::M0;
    else if (name == "M1") mode = Mode::M1;
    else if (name == "M2R") mode = Mode::M2R;
    else if (name == "M2P") mode = Mode::M2P;
    else if (name == "F410" || name == "F425" || name == "M3" || name == "CLOCK") mode = Mode::M3;
    else return 2;

    Controller digits[] = {Controller(mode), Controller(mode), Controller(mode),
                           Controller(mode), Controller(mode)};
    study::Supervisor control(name == "F410" ? 410 : name == "F425" ? 425 : 0);
    const int count = transient ? 95 : 650;
    for (int tick = 0; tick < count; ++tick) {
        char buffer[100];
        if (!std::cin.getline(buffer, sizeof buffer) || std::cin.eof()) return 2;
        const std::string frame(buffer, static_cast<std::size_t>(std::cin.gcount()-1));
        std::istringstream input(frame);
        std::string version;
        int id, marker, raw[5];
        if (!(input >> version >> id >> marker) || version != "S1" || id != tick) return 2;
        const bool available = tick > 70 && tick < 570 && name == "M3";
        if (marker != study::kMissing && (!available || marker < -50000 || marker > 50000)) return 2;
        std::ostringstream canonical;
        canonical << "S1 " << id << ' ' << marker;
        for (int& adc : raw) {
            // -1 denotes a load outside the range of the source transfer curve.
            if (!(input >> adc) || adc < -1 || adc > kAdcMax) return 2;
            canonical << ' ' << adc;
        }
        if (canonical.str() != frame) return 2;
        if (tick == 570) control.release();
        int target = kTarget;
        if (mode == Mode::M3) {
            target = name == "CLOCK" ? control.ramp(tick >= 73 && tick < 570) : control.update(marker);
        }
        const Command op = tick == 0 ? Command::Close : tick == 570 ? Command::Open : Command::None;
        std::cout << tick << ' ' << (regulates(mode) ? target : 0) << ' ' << control.active();
        bool fault = false;
        for (int i = 0; i < 5; ++i) {
            const Sample s = digits[i].step(tick * kTickMs, raw[i], op, target);
            const Feedback& f = digits[i].feedback();
            fault = fault || s.fault != Fault::None;
            std::cout << ' ' << static_cast<unsigned>(s.state) << ' ' << static_cast<unsigned>(s.fault)
                      << ' ' << s.command << ' ' << f.filtered_adc
                      << ' ' << (int(f.rate_limited) + 2 * int(f.saturated));
        }
        std::cout << std::endl;
        if (fault) return 3;
    }
    return std::cin.peek() == std::char_traits<char>::eof() && !std::cin.bad() ? 0 : 2;
}
