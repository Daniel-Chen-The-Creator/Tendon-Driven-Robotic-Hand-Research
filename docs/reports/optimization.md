# Control and measurement checks

All records in these checks are synthetic. The starting point is [revision 4b4907d](https://github.com/Daniel-Chen-The-Creator/Tendon-Driven-Robotic-Hand-Research/tree/4b4907d338cddca14267371d4743d5d1f31228b5). The original [33 exports](data.sha256) and [30 study files](studies.sha256) retain their published digests.

## Trial evidence

The [trial audit](../../software/bench/trials.py) checks the controller state throughout the unsupported interval. A valid trial must have continuous HOLD or a latched terminal FAULT. An observed failure remains in the denominator. Contradictory records stop analysis for reconciliation.

| Synthetic trace | Previous result | Revised result |
|---|---|---|
| All 501 frames in HOLD, peak 100 ADC counts | Accepted | Accepted |
| All 501 frames in OPEN | Scored as a success | Rejected |
| Unrecognized state | Scored as a success | Rejected |
| STOP followed by a truncated row, claimed synchronization failure | Excluded | Review required |
| Peak of 999 counts at 10.02 s after a 10 s interval with a peak of 100 | Peak 999 | Peak 100 |

The window includes the sample at zero and the final unsupported sample at the reported duration. Post-trial samples remain in the original recording. Six new [regression tests](../../software/tests/test_bench.py) also cover fault persistence, trial identity, the exact endpoint and missing frames. The full 24-test bench suite passed. A software check cannot determine the position of an object from a state label.

Run `python3 software/run.py --test-only --sanitize` from the repository root. The [trial protocol](../bench/study.md) specifies independent evidence of displacement.

## Contact at the travel limit

In the original stress model, the Python reference rejected the first reading taken at maximum closure. The C++ controller accepts up to three. A common [Python approach model](../../software/sim/approach.py) now serves the gain sweep, tuning runs, uncertainty study and planar simulation. The [independent auditor](../../software/check_studies.py) checks timing and the contact anchor directly from the trace.

With 60 zero readings followed by three readings of 310 counts, the request first reaches 600 at 1.18 s. The controller reads the three qualifying samples at 1.20, 1.22 and 1.24 s. It enters HOLD at 1.26 s. A missing third confirmation invokes NO_CONTACT at 1.24 s and cannot be repaired by a later reading.

The [boundary tests](../../software/tests/test_approach.py) enumerate all 32 sequences of 299 and 300 counts over the five critical ticks for M1, M2, M2R and M2P. All 128 combinations agreed on contact or fault timing. The unchanged C++ implementation serves as the reference. The first M1 fixture retained confirmation times of 660, 720, 600, 780 and 860 ms in digit order. M2 retained 400 of 400 recoveries on the original disturbed grid.

## Reproducibility

The [verification command](../../software/verify.py) checks the two original manifests against fixed digests and then checks every listed file. It rejects a repeated path, an altered manifest, a changed data file or a path outside the simulation directory. The [negative controls](../../software/tests/test_integrity.py) use temporary synthetic files.

The [workflow](../../.github/workflows/verify.yml) runs with read-only repository access. A standard run also compiles the native controller, executes the host and viewer tests and checks all 20 journal periods against the October 26, 2026 start. The optional full run rescores saved traces. File hashes establish byte identity. The separate numerical checks test the interpretation of those bytes.

The generated exports in `results/simulation` are marked with the [Linguist generated attribute](https://github.com/github-linguist/linguist/blob/main/docs/overrides.md#generated-code). Source templates, simulation code, firmware and tests retain their ordinary language classifications.

## Prediction at fixed tuning

The [four-arm experiment](../../software/ablation.py) compares the 10-count deadband and divisor 12 of M2R with the 6-count deadband and divisor 10 of M2P. For each choice it either applies a gain of two to the four-update command history or sets this gain to zero. No setting was selected using the additional seed 40219. Seeds 40215 and 40218 repeat the exploratory comparison.

Each arm and seed contains 20 placements, six gap multipliers and 14 sensor profiles. The five fingers and four step edges yield 33,600 paired intervals per arm and seed. The native C++ controller reproduced all commands on the 20,160 simulated hand cycles. On seed 40215 the two original arms matched both sets of historical interval scores.

| Seed | M2P without prediction | M2P | Change in returns | Change in motion | Extra stable tails |
|---|---:|---:|---:|---:|---:|
| 40215 | 24,752 | 24,746 | -6 | -13.37% | 565 |
| 40218 | 24,796 | 24,900 | +104 | -13.25% | 526 |
| 40219 | 24,990 | 25,162 | +172 | -13.11% | 393 |

The return rule requires any ten consecutive model readings in 388 to 412 counts. The tail rule requires all final 30 samples of a plateau in range. Motion sums absolute changes in applied closure during the 10 s hold, averaged over finger cycles. This measure does not quantify actuator energy or wear.

Prediction at fixed M2P tuning reduced motion in all three grids. Its effect on returns differed by drift direction. Under negative drift it gained 436, 478 and 557 returns. Under positive drift it lost 562, 469 and 489. With the wider M2R settings, adding prediction reduced pooled returns by 837, 369 and 656. M2R retained more stable tails than M2P in all three grids. The earlier M2P comparison combined all three design changes.

The [paired contrasts](../../results/simulation/ablation/contrasts.csv) include empirical 2.5th and 97.5th percentiles from 2,000 resamples of five whole placements within each stiffness profile. Each draw preserves the dependent readings within a placement. At fixed M2P tuning the pooled return differences were -0.018, +0.310 and +0.512 percentage points. All three intervals include zero at reported precision. These ranges describe variation in the synthetic placement sample.

The [summary](../../results/simulation/ablation/summary.csv), [design](../../results/simulation/ablation/design.json) and [compressed cycles](../../results/simulation/ablation/cycles.csv.gz) are identified by the [manifest](ablation.sha256). Each four-bit mask records the edges at 3.20, 5.20, 7.00 and 9.00 s in order from the least significant bit. Run `python3 software/ablation.py --audit` to recompute the tables. The full regeneration command is `python3 software/ablation.py --check --workers 4`.

## Lift and pull

[Paired trial histories](../../results/simulation/pulse/pairs.csv) distinguish motion after support removal at 1.40 s from the effect of the 0.70 N pull at 3.20 s. All 320 primary pairs had identical sampled physical and controller states through the start of the pulse. Only the scheduled load changes at that instant. The first crossing of 5 mm is counted once, including cases that cross before the pulse. The 20 mm catch is a separate terminal event.

| Mode | Scheduled pulls | Above 5 mm before pull | Still eligible for first crossing | First crossed at or after pull | Within 5 mm throughout | Reached catch before pull | New catches after onset |
|---|---:|---:|---:|---:|---:|---:|---:|
| M0 | 80 | 0 | 80 | 5 | 75 | 0 | 1 |
| M1 | 80 | 55 | 25 | 5 | 20 | 51 | 9 |
| M2R | 80 | 60 | 20 | 0 | 20 | 45 | 15 |
| M2P | 80 | 60 | 20 | 0 | 20 | 45 | 15 |

In each feedback arm, 15 blocks had already crossed 5 mm and had yet to reach the catch. These reached the catch under pull. No matching steady trial reached it after 3.20 s. Zero new 5 mm crossings therefore coexist with a substantial pull response. The primary binary outcome alone cannot resolve that response.

For each pair still under observation at pulse onset, the largest simultaneous difference in downward travel was measured every 20 ms over 3.20 to 3.80 s. Means were 4.53 mm for M2R and 3.43 mm for M2P across 35 pairs each. The catch caps these differences. In the separate mass and friction grid, nine trials in each feedback arm crossed 5 mm only under pull. These are nine of 59 eligible M2R cases and nine of 58 eligible M2P cases.

The [analysis](../../software/pulse.py) also pairs 400 sensitivity cases and 520 sensor cases after removing 40 repeated clean pairs. The [group table](../../results/simulation/pulse/groups.csv) reports each denominator. Run `python3 software/pulse.py --check` to rebuild both tables and compare their bytes with the [manifested exports](pulse.sha256).

## Shared displacement feedback

The additional input in M3 is a simulated marker on the block. Each sample records downward travel from the supported pose, rounded to micrometres. The nominal channel adds integer noise uniformly distributed over ±50 µm and delivers the result one 20 ms tick later. Acquisition begins at support removal. The controller cannot read mass, friction, contact force, the removal time of a future load or the instantaneous block position.

The shared reference starts at 410 ADC counts. Two consecutive delivered observations of at least 500 µm latch a request for 455. Two missed frames retain a previous request. A third clears it and requires renewed evidence. The reference changes by up to 12 counts each tick during HOLD and resets at release. Each of five M2P updates retains the 3‰ command increment bound, the ±70‰ window about its own contact position and the 20–600‰ absolute range. The reference sets a signal level. It has no calibrated conversion to newtons.

A [native observer](../../software/sim/motion_observer.h) and a [separate Python implementation](../../software/sim/motion.py) receive identical delayed measurements. Tests compare all 650 ticks of five digit states, filtered readings, commands and flags under M3 and three fixed references. A deliberately altered target fails at the altered frame. Complete loss of the marker reproduces the 410-count comparison including body position. This check establishes agreement between two software implementations under specified inputs. It provides no evidence of physical marker accuracy or grasp retention.
