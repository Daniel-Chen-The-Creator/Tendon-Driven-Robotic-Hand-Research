# Five-finger contact control

[Grasp dynamics](../results/simulation/mechanics/replay.html) · [Reports](../docs/reports/) · [M2R replay](../results/simulation/refinement/replay.html) · [Original replay](../results/simulation/comparison/replay.html) · [Controller](firmware/finger_controller.h) · [Bench guide](../docs/bench/)

The original experiment compares fixed closure (M0), independent contact stop (M1) and bounded contact maintenance (M2). The original and revised feedback studies use five virtual fingertip contacts with a preset thumb rotation. A native C++11 program controls five flexion channels. The new M2P study tests delayed, noisy and biased measurements. A separate planar solver shares a moving block among the digits. All reported outcomes remain synthetic.

## Reproduce the experiment

For a read-only check of an existing checkout, install Node.js 24 alongside the compiler and Python. Run `python3 software/verify.py` for the complete native, host and replay test suites, data hashes, local file links and journal dates. Add `--sanitize` for compiler instrumentation or `--full` for the independent numerical audits. A full check uses the committed raw data. The generation commands below also rerun the forward models.

Run from the repository root with Python 3.9 or newer and a C++11 compiler. On macOS the Apple command line tools provide the compiler. The host uses only the Python standard library. It opens no serial port and sends no motor commands.

```sh
python3 software/run.py --test-only
python3 software/run.py
python3 software/check_results.py
python3 software/reconstruct.py
python3 software/check_reconstruction.py
python3 software/refine.py
python3 software/check_refinement.py
python3 software/robustness.py
python3 software/mechanics.py
python3 software/study_analysis.py
python3 software/check_studies.py
python3 software/study_replay.py
```

The sequence starts from the original comparison and ends with the new viewer. The signal and mechanical studies each verify the 33 earlier exports. The standalone viewer includes both studies and requires a local browser with gzip decompression support. See the [reading guide](../docs/reports/grasp-study.md) and [report build](../docs/reports/README.md).

With the committed data in place, the following commands regenerate outputs separately and compare the bytes. They leave the published data untouched. The full simulations take several minutes.

```sh
python3 software/robustness.py --check
python3 software/mechanics.py --check
python3 software/study_analysis.py --check
python3 software/check_studies.py
python3 software/study_replay.py --check
```

The [stress generator](robustness.py) screens 25 candidates, reruns the original missed cases and evaluates M2R and M2P on seed 40215. The [mechanical generator](mechanics.py) evaluates seed 40216 with a shared planar block, repeats the primary grid with a second integration step and generates the mass–friction and sensor follow-ups. Both accept `--sanitize` for the native program. [study_analysis.py](study_analysis.py) produces paired results by placement and disturbance and a twofold-step saturation analysis.

### Bench tools

The separate [bench CLI](bench_tools.py) provides an offline rehearsal, a passive logger reader, installed-sensor characterization and prospective trial accounting. Only `capture --port` opens an explicitly named serial device. The rehearsal needs no connected device. Use a fresh output directory.

```sh
python3 software/bench_tools.py demo bench-data/rehearsal
python3 software/bench_tools.py plan bench-data/planned-study
```

The [passive sensor sketch](firmware/bench_logger/) and [single-servo diagnostic](firmware/servo_check/) are independent Nano builds. The diagnostic ships disabled. Review [wiring, isolation and instrument checks](../docs/bench/) before any physical use. The host simulation has no path to these outputs.

### Prediction ablation

[ablation.py](ablation.py) evaluates two independent choices. The controller uses either the M2R or M2P band and divisor, with or without the four-update history term. The native V2 adapter accepts `R_HISTORY` for M2R tuning with prediction and `P_PLAIN` for M2P tuning without prediction. Both additional arms are confined to the offline comparison.

```sh
python3 software/ablation.py --audit
python3 software/ablation.py --check --workers 4
```

Audit mode recomputes the paired summaries from the saved masks and matches all 67,200 original interval outcomes on seed 40215. Check mode regenerates 20,160 five-finger cycles in temporary storage, verifies the native commands at every update and compares all four exports. Omitting both flags generates the simulation outputs. The [study design](../docs/reports/optimization.md#prediction-at-fixed-tuning) describes the pairing.

| Option for `run.py` | Effect |
|---|---|
| `--test-only` | Compile and run controller and host tests without publishing results. |
| `--baseline-only` | Run the tests and regenerate just the four original M0/M1 files. |
| `--sanitize` | Build both executables with AddressSanitizer and UndefinedBehaviorSanitizer on a supported compiler. |

### Replay checks

After generating the results, Node.js tests invoke the viewer event handlers with a simulated document. They cover the original 200 scene–condition–finger combinations and all 1,100 scenario–finger combinations in the revision. The revision tests independently score 8,800 intervals. The [latest tests](tests/dynamics.test.js) decode 5,040 further trajectories, compare both signal definitions for 67,200 interval records and check the catch and release logic. The reference environment used Node.js 24. Layout inspection is separate.

```sh
node --test software/tests/*.test.js
```

## Reconstruction

The [reconstruction study](../docs/reports/reconstruction.md) estimates gaps, stiffnesses and disturbance timing using only M0 observations, scores predictions against M1 and M2, and runs 120 additional virtual trials. Its outputs have a separate directory and a dedicated audit.

```sh
python3 software/reconstruct.py
python3 software/check_reconstruction.py
```

## Revised feedback

[refine.py](refine.py) verifies the archived 22-file manifest, screens 30 settings on the two original disturbed cohorts, then runs 600 compiled-controller cycles. The [study design](host/refinement.py) uses matched contacts and phase for every controller. Seed 40214 is reserved for the seven amplitude comparisons. The exporter reads every historical M0, M1 and M2 trial and compares the shared fields with the new run. The [audit](check_refinement.py) separately reconstructs the native decisions and checks the replay, summaries and diagnostics.

M2R uses half the current sample and half the previous filter state. The internal deadband is ±10 counts and the divisor is 12. The same raw scoring range, contact logic, ±3‰ rate limit, ±70‰ travel limit, absolute bounds, watchdog and raw fault checks apply. M2 remains available with its original parameters. The one-step intervention in the [case analysis](../docs/reports/refinement.md) runs only in Python. The compiled controller has no knowledge of trial names or disturbance times.

The [revision exports](../results/simulation/refinement/) contain 1,950,000 finger readings, 3,000 summaries and 8,800 intervals. Download the replay HTML for offline use. In addition to the two original misses, the table of changed outcomes links to all gains and losses at larger amplitudes.

```sh
python3 software/refine.py --check --sanitize
python3 software/check_refinement.py
```

## Original design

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

The original three-mode study is in [results/simulation/comparison](../results/simulation/comparison).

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

The host sends `version t_ms action thumb index middle ring pinky` as a single LF-terminated ASCII line. The last five fields contain ADC counts. The adapter echoes the request and appends five responses in the same order. V1 for M0 and M1 returns `state command fault`. V2 for M2, M2R and M2P adds `filtered_adc error_adc rate_limited saturated`. These four values are `-1 0 0 0` outside CONTACT and HOLD, represented by blank comparison fields. Commands are TICK, CLOSE, OPEN, STOP and RESET. Each request must be acknowledged before another is sent. The host enforces a five-second wall-clock deadline for each full reply and for process exit.

For M2P the reported error is 400 minus the filtered reading, before compensation for the last four applied updates. The [method equations](../docs/reports/grasp-study.md) specify the adjustment.

The first fault latches and freezes that channel. STOP applies to all five channels. The controller checks the raw input before filtering. ADC outside 0–1023 triggers SENSOR and an in-range reading of 800 or higher triggers OVERLOAD. A gap greater than 100 ms since the last accepted tick triggers TIMEOUT when execution resumes. M1, M2, M2R and M2P report NO_CONTACT after three samples at maximum closure without confirmation. A timely RESET with a valid sample below 300 requests release. The nominal experiment aborts on a fault. Intentional faults run in isolated tests.

The model supplies no power cutoff, hardware watchdog or reliable disconnection diagnosis. The stated limits apply only to the simulation.

The [reference approach](sim/approach.py) counts a reading at maximum travel only if the previous command was already 600. The final eligible contact is tick 62, at 1,240 ms. If contact is still absent, the nominal reference raises `NoContact` and the native controller latches NO_CONTACT. The [independent boundary tests](tests/test_approach.py) cover all 32 threshold patterns on ticks 58 through 62.

### Offline displacement feedback

The [D1 runner](sim/motion_device.cpp) reads exactly 650 newline-terminated records of the form `D1 time_ms displacement_um thumb index middle ring pinky`. The five integers at the end are observed ADC samples. Time starts at zero and advances in 20 ms increments. The marker is absent (`-99999`) through support removal at 1,400 ms and from release at 11,400 ms. Valid measurements range from −50,000 to 50,000 µm. The runner has no connection to a physical actuator.

The first three output fields are time, shared reference and trigger state. For each digit the next four fields are state, applied command, filtered ADC and flags. State codes follow the controller enum from 0 (open) to 4 (release). A fault stops the process. Flags 1 and 2 indicate rate limiting and saturation. Unknown modes, unframed input, clock gaps, extra records and truncation fail the run.

The [Python acquisition model](sim/motion.py) supplies delayed readings to an independent [C++ supervisor](sim/motion_observer.h). `M3` uses the same five feedback laws as M2P, with a common adjustable reference. `F410`, `F425` and `F455` hold the reference fixed. Run `python3 software/run.py --test-only` to check complete cycles, malformed frames, dropout, reference limits and release. The marker is a synthetic observation of downward travel. FSR signals alone do not supply that observation.

### Reproducing the marker study

Run `python3 software/motion_study.py --audit` to validate the archived trial keys, exposure times, paired summaries, numerical sensitivity and selected complete frame histories. Run `python3 software/motion_study.py --check --workers 4` to integrate all 6,400 cycles in temporary storage and compare the regenerated files. Omitting both flags writes a new set of simulation outputs. The default worker count is one.

The [design file](../results/simulation/motion/design.json) records the two seeds, load profiles, block dimensions in metres, masses in kilograms, friction coefficients and sensor settings. The [outcomes](../results/simulation/motion/trials.csv) report maxima at mechanical integration steps and event times by interpolation. The compressed frame table samples selected trajectories at 20 ms intervals. A blank time denotes an event that was never observed. A catch stops mechanical integration. Pre-catch force averages stop at the catch, while the command variation measure retains the entire HOLD window.

### Time-only comparison

The [timing study](timing.py) uses the D1 runner in `CLOCK` mode. All marker inputs must be absent. Its reference first rises at tick 73, independently of the support state. The mechanical model can now delay support removal while keeping the controller clock, sensor acquisition, pull and release schedules fixed. The default remains tick 70.

Use `python3 software/timing.py --audit` to check archived groups and the agreement of 800 repeated M3 and F410 trials with the main study. For a complete independent run, use `python3 software/timing.py --check --workers 4`.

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
