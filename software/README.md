# Five-finger contact control

[Interactive replay](../results/simulation/comparison/replay.html) · [Paired scene means](../results/simulation/comparison/paired.csv) · [Controller](firmware/finger_controller.h) · [Model profile](sim/profile.json)

The offline experiment compares fixed closure (M0), independent contact stop (M1) and bounded contact maintenance (M2). The Python host advances five virtual contact models and an independent thumb rotation axis. A native C++11 program controls the five flexion channels. All signals are synthetic. The model omits object motion, slip and gravity, so the recordings cannot establish grasp retention or calibrated force.

## Reproduce the experiment

Run from the repository root with Python 3.9 or newer and a C++11 compiler. On macOS the Apple command line tools provide the compiler. The host uses only the Python standard library. It opens no serial port and sends no motor commands.

```sh
python3 software/run.py --test-only
python3 software/run.py
python3 software/check_results.py
open results/simulation/comparison/replay.html
```

The full run builds in a temporary directory, runs the tests, reproduces the original two-mode study and generates the comparison. The last Python command audits the saved files without compiling or changing them. To use the replay from GitHub, download the HTML file and open it locally. Its data, charts and controls work offline.

| Option for `run.py` | Effect |
|---|---|
| `--test-only` | Compile and run controller and host tests without publishing results. |
| `--baseline-only` | Run the tests and regenerate just the four original M0/M1 files. |
| `--sanitize` | Build both executables with AddressSanitizer and UndefinedBehaviorSanitizer on a supported compiler. |

### Replay checks

After generating the comparison, a separate Node.js test invokes the exported replay’s event handlers with a simulated document. It checks the 200 combinations of scene, condition and finger, then exercises play, pause, speed, drag, release and replay at two chart widths. This test does not render a browser layout.

```sh
node --test software/tests/replay.test.js
```

## Reconstruction

The [reconstruction study](RECONSTRUCTION.md) estimates gaps, stiffnesses and disturbance timing using only M0 observations, scores predictions against M1 and M2, and runs 120 additional virtual trials. Its outputs have a separate directory and a dedicated audit.

```sh
python3 software/reconstruct.py
python3 software/check_reconstruction.py
```

## Design

Every 13 s cycle starts open, records 650 frames at 20 ms intervals and ends with a sample at 12.98 s. The host samples each fingertip and shaft before the command update, records the new command and advances the plant. The 10 s analysis window is [1.40, 11.40) s. Individual fingers can enter HOLD earlier. Release begins at 11.40 s. Closing commands use thousandths (‰) of the virtual span.

| Mode | Approach | After contact or fixed closure |
|---|---|---|
| M0 | Advance 10‰ each tick. | Hold 600‰ regardless of the nominal ADC reading. |
| M1 | Advance 10‰ until three consecutive samples reach 300 ADC counts. | Retain each finger’s command at confirmation. |
| M2 | Use the M1 approach and store the same contact command C. | Starting on the next tick, adjust that finger’s command using its filtered ADC. |

M2 initializes the filter with the confirming sample. It stores four fractional bits and weights the new sample by 1/4. Let e equal 400 minus the rounded filtered count. The signed request in ‰ is `sign(e) * ceil(max(abs(e) - 12, 0) / 32)`. The controller limits a step to ±3‰ and clamps the resulting command to `[max(20, C - 70), min(600, C + 70)]`. It stores only the applied command. A request of exactly 3‰ does not set the rate-limit flag. OPEN clears the feedback state and releases by up to 10‰ per tick.

[The experiment](sim/experiment.py) crosses four stiffnesses with five gap offsets in the order specified by the profile. Each of the 20 scenes runs once per controller and condition. The steady condition uses the original geometry. The disturbed condition increases the modeled gap by 0.65 mm over [3.20, 5.20) s and decreases it by 0.55 mm over [7.00, 9.00) s. The gap returns to its original value at both end points. This changes compression upstream of the sensor model. All modes receive identical deterministic jitter at a given finger, scene and time. Thumb rotation is preset to 250‰ until release.

## Outcomes

The [analysis](host/metrics.py) uses raw ADC readings throughout the common HOLD window. Each mode and condition has 100 finger cycles, each with 500 samples. Mean absolute error (MAE) is relative to 400 counts. The in-band fraction includes both 388 and 412. Variation sums absolute differences in consecutive HOLD commands. A return requires ten consecutive in-band readings before the next gap transition or release. Latency is measured to the first of those readings. A blank denotes a missed or inapplicable interval, while zero means an immediate qualifying sequence.

| Gap steps | MAE (counts) | In band | Mean time below 300 | Returns | Mean variation |
|---|---:|---:|---:|---:|---:|
| M0 | 245.062 | 0.000% | 0 ms | 0/400 | 0‰ |
| M1 | 52.991 | 27.240% | 1,948 ms | 72/400 | 0‰ |
| M2 | 14.298 | 79.932% | 209 ms | 400/400 | 166.74‰ |

Only M2 regulates the 400-count target. M2 reduced mean error in all 20 disturbed scenes, with a lower raw minimum than M1 (165 versus 223 counts). For steady geometry, M1 had lower error in three scenes. The [gain sweep](host/sweep.py) chose the lowest MAE among tested divisors with all 400 returns, zero travel clipping and no command changes during the last 600 ms of any plateau. Selection and evaluation used the same grid. At twice the gap amplitudes the Python reference achieved 203/400 returns. These comparisons describe the simulated grid only.

## Data and validation

All current exports are in [results/simulation/comparison](../results/simulation/comparison).

| File | Unit of observation |
|---|---|
| `steady.csv`, `disturbed.csv` | 195,000 finger samples per file. Time restarts per mode. Subtract 13,000 × (cycle − 1) ms for local time. |
| `summary.csv` | 600 finger cycles, including contact time, HOLD metrics, interval latencies and limit counts. |
| `paired.csv` | 40 condition–scene pairs. Each contrast subtracts the M2 mean from the M1 mean after averaging the five digits. |
| `metrics.json` | Settings and six condition–mode summaries. |
| `gains.csv`, `gains.svg` | Fourteen candidate gain divisors evaluated by the Python reference. |
| `sensitivity.csv` | 700 M2 finger cycles across seven amplitude factors using the same reference model. |
| `replay.html` | All scenes, both conditions, three synchronized modes, five fingers, signal and command views. |

The four files directly under [results/simulation](../results/simulation) are frozen v1 fixtures. Their [reference hashes](tests/baseline.json) are checked before publication. All original fields of the 130,000 undisturbed M0/M1 samples are also compared with the steady records. These observations are shared across the two exports and should be counted once.

[The validator](host/validate.py) reconstructs each expected state, command, limit indicator and filter update independently of the C++ adapter. It replays the physical telemetry through the same forward model at logged precision. This catches corruption and misalignment. It cannot establish physical accuracy. The audit also compares the entire embedded replay with the CSV files and checks gain selection, summaries and amplitude sweeps.

## Local protocol and faults

The host sends `version t_ms action thumb index middle ring pinky` as a single LF-terminated ASCII line. The last five fields contain ADC counts. The adapter echoes the request and appends five responses in the same order. V1 for M0 and M1 returns `state command fault`. V2 for M2 adds `filtered_adc error_adc rate_limited saturated`. These four values are `-1 0 0 0` outside CONTACT and HOLD, represented by blank comparison fields. Commands are TICK, CLOSE, OPEN, STOP and RESET. Each request must be acknowledged before another is sent. The host enforces a five-second wall-clock deadline for each full reply and for process exit.

The first fault latches and freezes that channel. STOP applies to all five channels. The controller checks the raw input before filtering. ADC outside 0–1023 triggers SENSOR and an in-range reading of 800 or higher triggers OVERLOAD. A gap greater than 100 ms since the last accepted tick triggers TIMEOUT when execution resumes. M1 and M2 report NO_CONTACT after three samples at maximum closure without confirmation. A timely RESET with a valid sample below 300 requests release. The nominal experiment aborts on a fault. Intentional faults run in isolated tests.

The model supplies no power cutoff, hardware watchdog or reliable disconnection diagnosis. The stated limits apply only to the simulation.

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
