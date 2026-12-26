# Contact recovery and object motion

[Research draft](grasp-study-draft.pdf) · [Interactive data](../../results/simulation/mechanics/replay.html) · [Signal study](../../results/simulation/robustness/) · [Planar model](../../results/simulation/mechanics/) · [Bench methods](../bench/)

This supplement defines the two synthetic studies and their analysis. Five flexion channels have independent sensing and command states. The mechanical model moves one shared planar block. Thumb opposition remains fixed. No hand has been assembled or measured.

## Reference and scope

Commit `fbf04ba2706bc43fd2536e1a01ae54da71a6cf6d` supplies the [33 reference exports](data.sha256), including the original M0/M1/M2 experiment, reconstruction and M2R study. Generation verifies the reference manifest and its files before and after simulation. The [new manifest](studies.sha256) covers 18 signal-study files and 12 mechanical-study files, including one joint viewer. All new result rows carry `source=synthetic`.

The simulator uses the [existing motor and FSR model](../../software/sim/model.py). The [profile](../../software/sim/profile.json) distinguishes manufacturer values, approximate points from the [Interlink guide](https://www.interlinkelectronics.com/downloads/integration-guides/fsr-400-series-integration-guide.pdf) and project assumptions. In particular, the 8 mm moment arm, 0.6 mm slack, load-dependent speed approximation and servo lag are assumed. Signal counts cannot establish contact force in a particular installed sensor.

## Signal study

### Feedback implementation

At 50 Hz, the finger approaches by 10 normalized closure units per update. One unit is 1‰ of a virtual command span. Three consecutive delivered readings of at least 300 counts confirm contact. The confirming command becomes anchor `a`. Both modes initialize the filter to the confirming reading. They issue their first corrective step on the next update. They share raw fault checks and a 100 ms watchdog in [finger_controller.h](../../software/firmware/finger_controller.h).

```text
q(t) = floor((q(t−1) + 16 y(t) + 1) / 2)
f(t) = floor((q(t) + 8) / 16)
e(t) = 400 − f(t) − g [u(t−1) − u(t−1−h)]
s(t) = sign(e(t)) min(3, ceil(max(0, |e(t)| − b) / d))
u(t) = clip(u(t−1) + s(t), max(20, a−70), min(600, a+70))
```

| Mode | Internal half-width b | Divisor d | History h in updates | Gain g |
|---|---:|---:|---:|---:|
| M2R | 10 | 12 | 1 | 0 |
| M2P | 6 | 10 | 4 | 2 |

`y` is the delivered reading. Command history holds previously applied, bounded values. Missing entries are filled with the anchor and are reset at each contact. `q` is in sixteenths of a count. V2 diagnostics preserve `400 − f` before prediction. The bit mask in the new exports uses bit 0 for a requested change above the rate cap and bit 1 for clipping at a travel boundary. A value of 3 indicates both. Filter value −1 means inactive.

The [Python model](../../software/sim/uncertainty.py) computes candidate trajectories. Each published five-finger run is checked by feeding its complete input stream from reset through the compiled [C++ adapter](../../software/sim/device.cpp). The comparison covers every state, command, diagnostic and fault code through 650 ticks. The development search uses the Python reference alone.

### Screening and holdout

[Selection](../../results/simulation/robustness/selection.csv) compares M2R against 24 combinations of b ∈ {4, 6, 8}, d ∈ {6, 10}, h ∈ {2, 4} and g ∈ {1, 2}. Development uses repetitions 1 and 3 of four earlier synthetic profiles from seed 40214, amplitudes 1.00, 1.50 and 2.00, and sensor profiles 00, 06, 13, 09 and 11 below. Each setting has 600 digit cycles and 2,400 recovery intervals.

An eligible setting must match or exceed clean M2R returns, show zero closure variation in the last 30 samples of each clean plateau, and have mean total variation at most that of M2R. The first ranking criterion is the number of model returns. Mean absolute error breaks ties. M2P achieved 1,926 returns against 1,837 for M2R with equal clean counts of 396. Mean variation changed from 242.59 to 234.29 units. The search shares the synthetic model and earlier geometry family with evaluation.

Validation seed 40215 supplies twenty further placements, five per stiffness profile. No gap tuple repeats from development. Twenty placements × six amplitudes × fourteen sensor profiles yields 1,680 matched pairs. Two controllers, five fingers and 650 samples per run yield 10,920,000 digit samples. The 33,600 recovery intervals per controller are repeated observations. They are unsuitable as independent physical trials.

### Perturbations and measurements

The common hold is [1.40, 11.40) s. The [reconstruction](reconstruction.md) supplied a gap increase of 0.6515 mm over [3.20, 5.20) s and a decrease of 0.5494 mm over [7.00, 9.00) s. Both steps receive the same multiplier from 1.00 to 2.25 in increments of 0.25. A positive delta reduces compression. All other times have zero added displacement.

The model count contains the original deterministic jitter of up to two counts. The acquisition model adds uniform integer noise in [−A, A], a bias ramp from zero to D counts over the common hold, and clipping to 0–1023. It then delivers the sample after L ms. Bias is rounded to the nearest count with ties to even. The transport buffer repeats the first acquired sample at startup. Sensor error applies during approach as well as hold. Paired runs share the same noise sequence for the same placement, digit and noise amplitude. The seed equals `1000 × placement_seed + 10 × phase + digit_index`, with zero-based digit order thumb, index, middle, ring and little.

| Profile IDs | A in counts | D in counts | L in ms |
|---|---:|---:|---|
| 00, 01 | 0 | 0 | 0, 40 |
| 02, 03 | 0 | −12 | 0, 40 |
| 04, 05 | 0 | +12 | 0, 40 |
| 06, 07 | 8 | 0 | 0, 40 |
| 08, 09 | 8 | −12 | 0, 40 |
| 10, 11 | 8 | +12 | 0, 40 |
| 12 | 16 | 0 | 0 |
| 13 | 0 | 0 | 80 |

A recovery interval begins at one of the four gap edges and ends before the next edge or release. Count the first ten consecutive readings in 388–412 inclusive. Onset is the first sample in the qualifying run relative to the edge. The tenth reading confirms the return 180 ms later. Ten sample periods span 200 ms. A blank denotes no return. Zero denotes an immediate start. The same rule is applied separately to model and delivered readings. The score does not establish persistence beyond the first qualifying run.

### Paired results

The original contrast changes the internal band, step divisor and command history together. The subsequent [four-arm ablation](optimization.md#prediction-at-fixed-tuning) varies history at each fixed pair of tuning parameters. Its [data](../../results/simulation/ablation/) are separate from the original results below.

| Comparison stratum | Intervals per mode | M2R model returns | M2P model returns | Difference |
|---|---:|---:|---:|---:|
| Negative drift | 9,600 | 5,296 | 6,846 | +1,550 |
| No drift | 14,400 | 11,148 | 11,150 | +2 |
| Positive drift | 9,600 | 6,870 | 6,750 | −120 |
| All profiles | 33,600 | 23,314 | 24,746 | +1,432 |

The [paired analysis](../../results/simulation/robustness/paired.csv) reports each placement, scale, sensor profile and drift stratum. Of 22,845 intervals with two qualifying model returns, M2P was earlier in 3,925, later in 16,005 and tied in 2,915. The median paired onset difference was +40 ms. Mean model absolute error declined from 29.68 to 29.51 counts. Mean hold variation changed from 251.38 to 250.74. With isolated ±16-count noise, variation rose from 271.42 to 326.88. The input-signal ranking reversed, with 25,455 returns for M2R and 25,404 for M2P.

The [historical replays](../../results/simulation/robustness/historical.csv) are separate from the evaluation. They cover the earlier 20 challenge placements at five scales and the original SIM-058 ring and SIM-070 middle cases, each run under both controllers. All 510 historical M2R digit results agree with the prior study. At the first edge in both original misses M2R began its qualifying run at 320 ms and M2P at 360 ms. The archived [case report](m2-refinement.pdf) retains the original M2 failure.

### Travel and steady overlap

The [envelope calculation](../../software/host/reach.py) maps both command endpoints through the relative pulse quantizer. It allows the servo deadband and ADC jitter to favor overlap. If the most favorable high reading is below 388 or the lowest possible reading exceeds 412, a settled return is excluded under these assumptions. An interval with overlap can still fail because of quantization, dynamics or jitter. A second, hypothetical ±90 calculation changes only this diagnostic bound. All simulated controllers retain ±70. Neither value specifies a physical endpoint.

At a clean twofold step, both modes recovered in 206 of 400 intervals. In all 194 misses the last 600 ms held a single command at the relative limit. The envelope excluded 179, including 95 below and 84 above the band. M2P's other 15 had seven with zero in-band tail readings and eight with intermittent readings. The [800 interval records](../../results/simulation/robustness/twofold.csv) include successful returns for comparison. The final 600 ms is a descriptive diagnostic separate from the original scoring condition.

## Shared-block mechanics

The [planar solver](../../software/sim/coupled.py) uses SI units internally. The positive x axis points toward the four non-thumb pads and z points down. Positive rotation turns +x toward +z. A block of mass m, width w and height h has moment of inertia `m(w² + h²)/12`. Four driven pads lie on the right. The thumb and two passive palm pads lie on the left. The locations are idealized contacts on opposing side faces. Neither joint-level cable routing nor out-of-plane motion is represented.

| Pad | Thumb | Index | Middle | Ring | Little | Upper palm | Lower palm |
|---|---:|---:|---:|---:|---:|---:|---:|
| Reference height z in mm | −4 | −21 | −7 | 7 | 21 | −16 | 16 |

At each 20 ms control tick, shaft position sets pad travel after slack. The servo advances with a modeled reaction torque. Pad motion between ticks is linear. Each substep transforms the pad location into the block frame, checks overlap with a finite side face and computes signed penetration and relative velocity, including block rotation. The block state links all seven contacts. Inactive pads lose their tangential memory. Each reported post-lift reaction is the last substep force available at the sensor tick. The pose is the advanced state.

### Normal and tangential laws

The pad normal force is `max(0, k δ + c vₙ)` for positive penetration δ within the side face. Active stiffness values are the reconstructed contact stiffnesses converted to N/m. Each passive palm spring uses 1,800 N/m. Normal damping is 2.2 N s/m. The tangential spring stiffness is 550 N/m and damping is 1.8 N s/m. With normal force N, coefficient μ, relative tangential speed v and substep Δt, each pad applies the following rule.

```text
trial   = previous_extension + v Δt
stored  = clip(trial, −μN / 550, μN / 550)
shear   = −clip(550 stored + 1.8 v, −μN, μN)
slip    = previous_slip + |trial − stored|
```

The tangential history follows the contact-spring approach of [Cundall and Strack](https://doi.org/10.1680/geot.1979.29.1.47), with an explicit projection and a cap on the total traction. The projected extension can change when the normal force decreases. It is a model-specific dissipation proxy. Its cumulative value differs from net object travel. The solver sums contact forces, moments, gravity (9.80665 m/s²) and any scheduled pull. It advances velocity and angular rate before position and pitch using semi-implicit Euler integration.

### Conditions and limits

| Block | Mass | Width × height | Assumed μ |
|---|---:|---:|---:|
| A | 80 g | 40 × 90 mm | 0.45 |
| B | 180 g | 45 × 100 mm | 0.30 |
| C | 240 g | 50 × 100 mm | 0.32 |
| D | 210 g | 42 × 88 mm | 0.16 |

The support holds the block through approach. At 1.40 s the block becomes free. The pull condition schedules a downward 0.70 N center load over [3.20, 3.40) s. When the block reaches the catch, dynamics terminate even if the scheduled pulse continues. At 11.40 s support returns. The release trace keeps the final pose for reference with subsequent unloaded readings. The model has no collision rebound, deformation, wear, thermal drift, voltage sag or shared current limit.

The displacement criterion is the largest downward excursion during free motion, measured at substeps relative to the jig position. Exactly 5 mm remains inside. The first crossing above 5 mm and the first arrival at the 20 mm catch are interpolated within a substep. Catch limits the observed peak to 20 mm, so larger displacements cannot be distinguished. The 5 mm criterion excludes physical performance claims. Peak force is the highest individual active normal load at a substep. Total-load averages use the five driven pads at sample times. The conditional pre-catch average is subject to unequal observation durations. Hold signal summaries include the unloaded interval after a catch.

The primary comparison comprises 640 cycles, with 20 placements from seed 40216, two conditions and four modes per object. The [time-step comparison](../../results/simulation/mechanics/resolution.csv) uses 1.0 and 0.5 ms steps. The [0.25 ms subset](../../results/simulation/mechanics/refined.csv) includes nominal peaks within 0.5 mm of the threshold, differences of at least 0.1 mm, or either event classification changing. Both classifications were stable. Maximum absolute peak differences were 0.234463 mm in the first comparison and 0.359051 mm in the 33-run subset. The latter occurred for M2P in B-steady-V3-5. Discrete threshold and command changes limit smooth numerical convergence.

### Secondary analyses

The [timing analysis](optimization.md#lift-and-pull) separates threshold crossings after lift from first crossings during or after the pulse. It preserves every primary pair, including blocks caught before 3.20 s.

- [Fixed geometry](../../results/simulation/mechanics/sensitivity.csv) crosses masses of 80, 120, 160, 200 and 240 g with friction coefficients of 0.15, 0.225, 0.30, 0.375 and 0.45. Each cell uses the third placement of each of four stiffness profiles, both conditions and all four controllers. Geometry is B throughout. The 800 rows contain trial outcomes. Full time series for this grid are regenerated by the solver on demand.
- [Sensor interaction](../../results/simulation/mechanics/interaction_groups.csv) is an exploratory analysis selected after seeing the primary results. B showed intermediate uncaught threshold crossings. All 20 placements, both conditions and both feedback methods were rerun under all 14 sensor profiles. The 80 clean runs reproduce primary outcomes. The remaining 1,040 have separate time series. No run met the 5 mm criterion. Under steady conditions the M2R/M2P catch counts were 5/5 without added error, 15/10 at 40 ms delay and 20/15 at 80 ms delay. These counts have a denominator of 20 for each mode.
- The [physical protocol](../bench/study.md) defines how to record prospective predictions for actual held-out specimens. The planned trial design has no measured entries. No synthetic trial is used as a substitute.

## Files and reproduction

| Location | Data |
|---|---|
| [Signal design](../../results/simulation/robustness/design.json) | Seeds, settings, sensor profiles, timing, flag bits, counts and reference commit. |
| [Placements](../../results/simulation/robustness/placements.csv) and [pairs](../../results/simulation/robustness/pairs.csv) | A pair ID such as `U200-03-V1-1` combines the multiplier in hundredths, sensor profile and placement. |
| [Signal files](../../results/simulation/robustness/) | Six `scale-N.csv.gz` files, each with 364,000 five-finger frames. Each digit has model and observed counts, closure, filter and flags. |
| [Digits](../../results/simulation/robustness/digits.csv), [intervals](../../results/simulation/robustness/intervals.csv) and [groups](../../results/simulation/robustness/groups.csv) | 16,800 finger cycles, 67,200 interval rows and 168 mode-by-profile-by-amplitude rows. |
| [Changes](../../results/simulation/robustness/changed.csv) and [reach](../../results/simulation/robustness/reach.csv) | Every changed model outcome and the settled-envelope counts. |
| [Mechanical design](../../results/simulation/mechanics/design.json) and [placements](../../results/simulation/mechanics/placements.csv) | Block parameters, integration settings, pad order, gap and stiffness inputs. |
| [Five-finger samples](../../results/simulation/mechanics/samples.csv.gz) and [interaction samples](../../results/simulation/mechanics/interaction_samples.csv.gz) | 416,000 primary and 676,000 additional frames. Columns contain scheduled pull, pose, vertical speed, catch, forces, slip, ADC counts, command and flags. Added-error files include delivered ADC readings. |
| [Trials](../../results/simulation/mechanics/trials.csv), [grouped results](../../results/simulation/mechanics/groups.csv) and [interaction runs](../../results/simulation/mechanics/interaction.csv) | Primary outcomes, matched group summaries and B-specific interaction records. |
| [Offline replay](../../results/simulation/mechanics/replay.html) | Full 20 ms digital traces. Display quantization of mechanical signals is 0.001 mm for pose, 0.001° for tilt, 0.1 mm/s for speed, 0.001 N for force and 0.01 mm for slip. The 800 fixed-geometry outcomes are shown in a separate grid. |

Run the [reproduction commands](../../software/README.md) from the repository root. The [independent audit](../../software/check_studies.py) verifies the original SHA-256 list, regenerates the input noise and delays, recomputes interval scores by byte-pattern search and checks commands, limits, group counts, friction, cumulative slip, load removal and catch timing. The [viewer tests](../../software/tests/dynamics.test.js) decode all 5,040 trajectories and compare all interval scores and travel flags against the CSV records.

During validation, the first passive logger export used `index` for both the row ordinal and the finger. Reading a row by name lost one field. The ordinal is now `sample_index` and repeated headers are rejected. Five affected checks passed after the correction. A preview also serialized the motion and signal sections in a different order from the final viewer. Its parsed data and page source matched. Regenerating in the canonical order restored byte-for-byte verification. The preliminary mechanical audit stopped when the interaction run was still pending. It passed on the completed exports.

The [firmware and host tests](../../software/tests/) cover saturation, filter memory, startup, release, faults, physical invariants, virtual-terminal framing, failed captures, installed-sensor calculations, trial denominators and replacement rules. Both Nano sketches compile separately. The passive logger and single-servo diagnostic have no physical validation. The complete 10 s retention outcome, deformation, true force and simulation-to-hardware residuals await hardware trials.

## Reference build

| Check | Result |
|---|---|
| Native C++11 controller and interlock | 22 tests passed, including AddressSanitizer and UndefinedBehaviorSanitizer builds. |
| Python 3.9 and 3.11 | 84 tests passed in each interpreter. The same tests count once. |
| Node.js 24 | 11 tests passed across the historical and current viewers. |
| Nano ATmega328 target | Both sketches compiled with Arduino AVR 1.8.8. The logger used 3,596 bytes of flash and 226 bytes of static RAM. The disabled diagnostic used 5,620 bytes and 433 bytes. The AVR core emitted unused-parameter warnings in its allocation routines. |
| Clean generation | All 33 historical and 30 new exports matched their manifests. The three earlier PDF editions and the eight-page draft reproduced with the reference fonts and ReportLab 4.4.10. |

The [sketch tests](../../software/tests/test_firmware.py) run compiled sketch loops against software stand-ins for pins, the bus and the console. The test harness exercises only in-memory registers. The full-ledger test uses 120 temporary synthetic records and verifies five trial outcomes in each of 24 cells. The public templates remain empty.
