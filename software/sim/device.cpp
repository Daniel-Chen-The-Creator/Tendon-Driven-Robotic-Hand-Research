// A native controller process. stdin/stdout only, never opens a serial port.
#include "../firmware/finger_controller.h"
#include <cstddef>
#include <iostream>
#include <sstream>
#include <string>

using namespace hand;
static const char* const states[] = {
    "OPEN", "APPROACH", "CONTACT", "HOLD", "RELEASE", "FAULT"
};
static const char* const faults[] = {
    "NONE", "STOP", "SENSOR", "OVERLOAD", "TIMEOUT", "NO_CONTACT"
};

static bool decode(const std::string& name, Command& cmd) {
    if (name == "TICK") cmd = Command::None;
    else if (name == "CLOSE") cmd = Command::Close;
    else if (name == "OPEN") cmd = Command::Open;
    else if (name == "STOP") cmd = Command::Stop;
    else if (name == "RESET") cmd = Command::Reset;
    else return false;
    return true;
}

int main(int argc, char** argv) {
    const std::string name = argc == 2 ? argv[1] : "";
    Mode mode;
    if (name == "M0") mode = Mode::M0;
    else if (name == "M1") mode = Mode::M1;
    else if (name == "M2") mode = Mode::M2;
    else if (name == "M2R") mode = Mode::M2R;
    else if (name == "M2P") mode = Mode::M2P;
    else if (name == "R_HISTORY") mode = Mode::RHistory;
    else if (name == "P_PLAIN") mode = Mode::PPlain;
    else {
        std::cerr << "usage: device M0|M1|M2|M2R|M2P|R_HISTORY|P_PLAIN\n";
        return 2;
    }
    const char* protocol = regulates(mode) ? "V2" : "V1";
    Controller fingers[] = {Controller(mode), Controller(mode), Controller(mode),
                            Controller(mode), Controller(mode)};
    // A canonical request fits in 80 bytes, including five signed int32s.
    char buffer[128];
    while (std::cin.getline(buffer, sizeof buffer)) {
        if (std::cin.eof()) {
            std::cerr << "Unterminated request\n";
            return 2;
        }
        // gcount includes the LF. Keep any embedded NUL for the canonical check.
        const std::string line(buffer, static_cast<std::size_t>(std::cin.gcount() - 1));
        std::istringstream input(line);
        std::string version, action, extra;
        int64_t t;
        int adc[5];
        Command cmd;
        if (!(input >> version >> t >> action >> adc[0] >> adc[1] >> adc[2]
                    >> adc[3] >> adc[4]) || (input >> extra) ||
            version != protocol || t < 0 || t > UINT32_MAX || !decode(action, cmd)) {
            std::cerr << "Expected " << protocol << " <ms> <action> <5 ADC samples>\n";
            return 2;
        }
        // Validate the entire frame before changing any controller state.
        std::ostringstream echo;
        echo << protocol << ' ' << t << ' ' << action;
        for (int value : adc) echo << ' ' << value;
        if (echo.str() != line) {
            std::cerr << "Noncanonical frame\n";
            return 2;
        }
        std::cout << line;
        for (int i = 0; i < 5; ++i) {
            const Sample s = fingers[i].step(static_cast<uint32_t>(t), adc[i], cmd);
            std::cout << ' ' << states[static_cast<unsigned>(s.state)] << ' '
                      << s.command << ' ' << faults[static_cast<unsigned>(s.fault)];
            if (regulates(mode)) {
                const Feedback& f = fingers[i].feedback();
                std::cout << ' ' << f.filtered_adc << ' ' << f.error << ' '
                          << f.rate_limited << ' ' << f.saturated;
            }
        }
        std::cout << std::endl;
    }
    if (!std::cin.eof() || std::cin.bad()) {
        std::cerr << "Oversized request or input error\n";
        return 2;
    }
}
