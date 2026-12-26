# Five-finger hand simulation

Run from the repository or unpacked bundle root on macOS with Python 3.9+ and the Apple command line tools. No Python packages, connections, electronics or CAD imports are required. The script compiles native C++11 in a temporary directory.

```sh
python3 software/run.py --test-only
python3 software/run.py
open results/simulation/replay.html
```

The full run repeats the tests. It publishes four regenerated files in `results/simulation/` after validation. Keep anything you want to preserve elsewhere.

| File | Contents |
|---|---|
| `replay.html` | Offline Chinese two-panel replay of pair 1. Jump to contact or drag the timeline. |
| `index.svg` | First index-finger closure and full cycle in both modes. |
| `summary.csv` | One record per finger, controller and scene. M0 leaves the M1-only confirmation time blank. |
| `traces.csv` | Five rows per 20 ms instant. Timestamps restart for the second mode. |

## What runs

1. Python initializes five independent contact fixtures and one unloaded thumb rotation axis. It samples each virtual fingertip at the beginning of every tick.
2. The host sends a line to the compiled adapter in `sim/device.cpp` through a local pipe. A request contains `V1 t_ms action thumb index middle ring pinky`. The last five fields are raw ADC counts. An acknowledgment echoes the request, followed by five `state command fault` triples in the same order. Accepted actions are `TICK`, `CLOSE`, `OPEN`, `STOP` and `RESET`. A malformed request terminates the adapter before it updates any finger.
3. Each channel runs the same independent C++ controller in `firmware/finger_controller.h`. M0 advances by 10‰ per tick to 600‰. M1 latches the current command on the third consecutive reading of at least 300, enters CONTACT for one tick and switches to HOLD. A low reading cannot restart closure. Neither mode adjusts contact during HOLD. M2 remains a future experiment.
4. Python records the newly requested command and the pre-update shaft position, then advances the simulated axes. The thumb rotation target is preset to 250‰ until release. No FSR regulates it. No collisions, gravity, joint kinematics or grasp retention are modeled.
5. The validator rereads the saved CSV to check the complete ordered stream, per-digit state transitions, command limits, HOLD windows, and release. It then replays the commands from virtual open to check each recorded ADC value, resistance, load, travel, shaft angle and thumb rotation against the deterministic fixture at the logged precision. This detects corrupt or misaligned records. It uses the same forward model and cannot establish physical accuracy.

One run contains four contact stiffness values crossed with five gap offsets, with the same 20 scenes for each mode. Every scene starts at virtual open. Time runs from 0 to 12,980 ms in 20 ms steps. The shared HOLD window is [1,400, 11,400) ms. Release starts at 11,400 ms. A hold in software says nothing about whether an unsupported object would stay in the hand.

## Bounds and faults

V1 uses ASCII, a single space between fields, decimal integers without leading zeros, and one LF terminator per frame. The adapter rejects truncated and oversized requests. The host allows one outstanding request, checks the exact echo, and rejects malformed replies and closures outside the 0–600‰ range or off the 10‰ step grid. The deadline for a complete response is five seconds of host time. The host also bounds the wait for adapter exit and stops a stuck child process on error. These deadlines are separate from the simulated controller clock.

Both modes latch the first fault and freeze that finger's command. STOP is broadcast to all five controllers. ADC outside 0–1023 is SENSOR. ADC at or above 800 in range is OVERLOAD. More than 100 ms since the previous accepted tick is TIMEOUT, detected when execution resumes. M1 faults after three samples at its travel limit without confirmed contact. A timely RESET below 300 ADC with a valid sample requests release. The nominal host aborts on any fault before advancing the plant. Unexpected faults fail the run. Intentional fault tests run separately.

This software does not switch off motor power, detect all disconnected sensors or implement a hardware watchdog. The parameters are simulation fixtures. They must not be used as hardware limits. All data are synthetic and no force measurement in newtons is inferred from the ADC.

## Parameter provenance

See [the model profile](sim/profile.json) for all values and [the forward model](sim/model.py) for their use.

| Basis | Values or design choice |
|---|---|
| [Original mechanical project](https://github.com/JulianLee-07/Robotic-Hand) | Retains MG90S servos, PCA9685 and channel order 0 thumb rotation, 1 thumb flexion, 2 index, 3 middle, 4 ring, 5 pinky. Its Uno is replaced here to leave five ADC channels free while using I²C. |
| [Arduino Nano Classic](https://store.arduino.cc/products/arduino-nano) and [pinout, p. 2](https://docs.arduino.cc/resources/pinouts/A000005-full-pinout.pdf) | Eight 10-bit inputs, nominal 5 V reference. Proposed FSR order A0, A1, A2, A3, A6. A4/A5 reserved for I²C. Only ADC quantization and routing are represented. The CPU and sequential conversion timing are not emulated. |
| [NXP PCA9685 data sheet, pp. 1, 25](https://www.nxp.com/docs/en/data-sheet/PCA9685.pdf) | 12-bit PWM and nominal 25 MHz oscillator. A 50 Hz request gives prescale 121, 4.88 µs per tick and about 50.03 Hz. Recorded ticks are relative to a virtual origin. The 20 ms control period is idealized. |
| [TowerPro MG90S](https://towerpro.com.tw/product/mg90s-3/) | At 4.8 V the published 0.10 s per 60° sets a 600°/s speed cap. Stall torque 1.8 kgf·cm yields 176.52 N·mm. Deadband 1 µs. Stall torque is not a continuous rating. No endpoints are inferred. |
| [Interlink integration guide, Fig. 2, PDF p. 6](https://www.interlinkelectronics.com/downloads/integration-guides/fsr-400-series-integration-guide.pdf#page=6) | The profile contains approximate readings of a log-log curve for an FSR 402 tested with a specific silicone tip. These are manually estimated graph points in gram-force and ohms. Individual samples require calibration. |
| [Interlink FSR 400 Series data sheet, pp. 2, 3, 6](https://www.interlinkelectronics.com/downloads/datasheets/fsr-400-series-datasheet.pdf) | Unloaded resistance above 10 MΩ, rising divider response. The guide's sample has a 12.7 mm active diameter. This data sheet draws a 14.68 mm active diameter inside an 18.3 mm head. Check the actual part and pad size before purchase. |

**Explicit assumptions.** We set a virtual span of 1,000 µs at 10 µs per degree, a 40 ms lag and a linear closing-speed reduction with load. The shaft drives an effective 8 mm radius with 0.6 mm free play. Travel equals the positive part of radius times shaft angle in radians minus free play. Contact starts after a per-finger gap. A linear contact model and an assumed 0.30 tip-to-tendon force ratio give an estimated shaft load with a spring return. Thumb rotation is independent of the five contacts.

For synthetic FSR inputs below 26 gf the model uses 20 MΩ. It interpolates log resistance against log load through 2,000 gf and rejects loads above that range. A 10 kΩ divider feeds an ideal ratiometric ADC with bounded deterministic jitter of ±2 counts. The ADC thresholds of 300 and 800 are test settings. No hysteresis, drift, supply droop, thermal effects or cross-talk are included. The gap offsets, stiffness values, spring constants, contact thresholds and pulse mapping are design assumptions, not dimensions extracted from SOLIDWORKS.
