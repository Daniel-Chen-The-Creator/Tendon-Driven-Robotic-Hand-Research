// Strict 650-frame offline replay. No serial I/O or actuator output.
#include "../firmware/finger_controller.h"
#include "motion_observer.h"
#include <iostream>
#include <sstream>
#include <string>

using namespace hand;

int main(int argc, char** argv) {
    const std::string arm = argc == 2 ? argv[1] : "";
    const int fixed = arm == "F410" ? 410 : arm == "F425" ? 425 : arm == "F455" ? 455 : 0;
    const bool clock = arm == "CLOCK";
    if (!fixed && arm != "M3" && !clock) return 2;
    study::Supervisor supervisor(fixed);
    Controller digits[] = {Controller(Mode::M3), Controller(Mode::M3), Controller(Mode::M3),
                           Controller(Mode::M3), Controller(Mode::M3)};
    for (int tick = 0; tick < 650; ++tick) {
        char line[100];
        if (!std::cin.getline(line, sizeof line) || std::cin.eof()) return 2;
        const std::string text(line, static_cast<std::size_t>(std::cin.gcount() - 1));
        std::istringstream input(text);
        std::string version;
        int t, z, adc[5];
        if (!(input >> version >> t >> z) || version != "D1" || t != tick * 20) return 2;
        if (z != study::kMissing && (z < -50000 || z > 50000)) return 2;
        if (clock && z != study::kMissing) return 2;
        if ((tick <= 70 || tick >= 570) && z != study::kMissing) return 2;
        std::ostringstream echo;
        echo << "D1 " << t << ' ' << z;
        for (int& value : adc) {
            if (!(input >> value) || value < 0 || value > kAdcMax) return 2;
            echo << ' ' << value;
        }
        if (echo.str() != text) return 2;
        if (tick == 570) supervisor.release();
        const int target = clock ? supervisor.ramp(tick >= 73 && tick < 570) : supervisor.update(z);
        const Command action = tick == 0 ? Command::Close : tick == 570 ? Command::Open : Command::None;
        std::ostringstream response;
        response << t << ' ' << target << ' ' << supervisor.active();
        for (int i = 0; i < 5; ++i) {
            const Sample s = digits[i].step(static_cast<uint32_t>(t), adc[i], action, target);
            if (s.fault != Fault::None) return 3;
            const Feedback& f = digits[i].feedback();
            const int flags = int(f.rate_limited) + 2 * int(f.saturated);
            response << ' ' << static_cast<unsigned>(s.state) << ' ' << s.command
                     << ' ' << f.filtered_adc << ' ' << flags;
        }
        std::cout << response.str() << '\n';
    }
    return std::cin.peek() == std::char_traits<char>::eof() && !std::cin.bad() ? 0 : 2;
}
