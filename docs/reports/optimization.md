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

## Paired marker study

The [primary grid](../../results/simulation/motion/design.json) crosses ten hypothetical blocks, two load histories, 20 placements from seed 40222 and eight arms. Blocks A–D retain the previous geometry. T1–T3 span three mass and friction pairs used in development. E–G add intermediate pairs. The last six use B's dimensions. Seed 40216 informed the controller settings. The integration example from seed 40220 is excluded. New placements test sensitivity to placement within the assumed model.

A trial qualifies if maximum downward travel from 1.40 through 11.40 s stays at or below 5 mm. A separate catch stops the block at 20 mm. Peak load is the largest normal load on a single digit at any unsupported integration step. The total load column averages the sum over the five digits at 20 ms samples before the catch and then averages over trials. Shorter observed durations can change this conditional average.

| Arm | Within 5 mm / 400 | Reached catch | Mean maximum drop (mm) | Mean peak digit load (N) | Mean total before catch (N) |
|---|---:|---:|---:|---:|---:|
| M0 | 395 | 2 | 0.88 | 5.260 | 13.95 |
| M1 | 165 | 230 | 12.09 | 1.590 | 4.40 |
| M2R | 192 | 145 | 9.81 | 1.495 | 4.69 |
| M2P | 193 | 148 | 9.82 | 1.467 | 4.69 |
| F410 | 246 | 101 | 7.68 | 1.552 | 4.98 |
| F425 | 300 | 100 | 5.99 | 1.693 | 5.39 |
| F455 | 305 | 68 | 4.92 | 1.988 | 5.94 |
| M3 | 275 | 98 | 6.67 | 1.552 | 5.55 |

M3 and F410 had identical [sampled histories](../../results/simulation/motion/trials.csv) through the first eligible marker reading, including all preceding commands. M3 gained 29 qualifying outcomes and lost none. All gains occurred under pull, where the count increased from 98 to 127 of 200. Of the 29 gains, 20 occurred on T2, eight on B and one on G. Only three catches were prevented. Mean total normal load before the catch rose by 0.57 N. A higher fixed reference of 425 qualified in 25 more trials than M3, with a higher mean peak digit load and a lower conditional mean total load. M0 produced the most qualifying outcomes and the largest modeled loads.

For the [placement ranges](../../results/simulation/motion/ranges.csv), each of 2,000 draws resampled five whole placements within each of four stiffness strata. The 20 block and load combinations remained together. The 2.5th and 97.5th nearest-rank percentiles of the M3 minus F410 difference were +6.50 and +8.00 percentage points around an observed +7.25. These ranges condition on the chosen blocks and model. They do not quantify uncertainty about hardware.

The marker activated at 1.46 s in 356 of 400 primary trials, at 1.48 s in four, and never in 40. This narrow timing distribution limits attribution to the marker itself. The [paired contrasts](../../results/simulation/motion/paired.csv) quantify the entire control policy relative to each comparison.

### Independent challenge grid

A second seed, 40221, supplied the same 20 placements to each challenge on B, E, F and G. The nominal repeat qualified in 70/80 M3 trials. The count fell to 69 with 80 ms marker delay, 69 with two acquisition interruptions and 57 with no marker. In the last condition all 80 trajectories matched F410. Raising marker noise to ±250 µm or adding either sign of a 150 µm offset left the count at 70. With ±8 ADC counts of additional noise, 40 ms FSR delay and drift to either −12 or +12 counts, 59 qualified. The 1.05 N pull left 43 qualifying trials and 15 catches. The FSR perturbations were applied together, so their individual effects cannot be identified from that contrast.

[Full group scores](../../results/simulation/motion/summary.csv) and [within-arm changes](../../results/simulation/motion/challenges.csv) include earlier and later pull onset. The [time-step check](../../results/simulation/motion/resolution.csv) halved the step from 0.50 to 0.25 ms for 320 preselected cycles. Neither binary endpoint changed. Maximum absolute differences were 0.08082 mm in peak travel and 0.01609 N in peak load.

The [analysis](../../software/host/motion_analysis.py) independently verifies the 1,400 matched groups, 320 retained traces, timing, signal delay and scores. Every generated trial was replayed through native code. All eight [archived outputs](motion.sha256) can be checked with `python3 software/motion_study.py --audit`. Full reintegration uses `python3 software/motion_study.py --check --workers 4`.

## Paired replay

The [offline viewer](../../results/simulation/motion/replay.html) retains both load histories and all eight arms on V1-3 and V4-3 for every block. It includes the complete study summaries for the primary grid and the 12 challenge conditions. The [frame audit](../../software/tests/motion.test.js) compares the embedded program's CSV output against every archived sample. The first version of the test harness failed to expose two lexical bindings inside its virtual machine. The updated harness retrieves them in the same scope. The page explicitly disables outgoing connections.

Block B illustrates the effect of timing. Under pull on V1-3, F410 first crossed at 3.247 s and reached 11.57 mm. M3 peaked at 4.25 mm. On V4-3, both crossed at 1.475 s. M3 stopped at 12.71 mm while F410 reached the catch. A binary 5 mm score cannot distinguish those two trajectories. The [viewer manifest](motion-viewer.sha256) identifies the reviewed file. The in-browser export writes exactly 650 rows for each arm plus one header.

## Time-only control

A control with no marker tests whether the observed timing accounts for the M3 result. CLOCK requests the same 410 to 455 count ramp at 1.46 s in every trial. The [native routine](../../software/sim/motion_device.cpp) rejects any marker value supplied to CLOCK. The trigger time was selected after inspecting seed 40222. Repeating that grid is a consistency check. The [new evaluation](../../results/simulation/timing/design.json) uses seed 40224 without further tuning. Marker acquisition starts at 1.40 s. The experiment delays support removal while holding the 3.20 s pull and 11.40 s release fixed.

| Seed | Lift (s) | F410 within 5 mm | CLOCK within 5 mm | M3 within 5 mm | Identical CLOCK and M3 histories | CLOCK / M3 mean load before lift (N) |
|---|---:|---:|---:|---:|---:|---:|
| 40222 | 1.40 | 246 | 275 | 275 | 356 | — |
| 40224 | 1.40 | 243 | 270 | 270 | 352 | — |
| 40224 | 1.60 | 240 | 300 | 267 | 0 | 5.74 / 5.21 |
| 40224 | 2.00 | 240 | 305 | 267 | 0 | 6.61 / 5.21 |

Every cell contains 400 cases. Identical histories include all 650 sampled body and digit records before decimal formatting. For the two delayed lifts, the last column sums the five normal loads one sample before the support is removed and averages over cases. With nominal timing there is no additional supported interval within HOLD.

At nominal lift the [paired table](../../results/simulation/timing/paired.csv) has zero discordant 5 mm outcomes between CLOCK and M3 in both seeds. M3 left the low reference unchanged in 40 cases per grid. On the new seed this saved 0.082 N of mean total load before the catch relative to CLOCK. With 600 ms of extra support, CLOCK increased force before the block was free. It gained 38 qualifying outcomes relative to M3 and reduced catches from 98 to 67. The mean pre-lift load increased by 1.40 N. Between-arm comparisons within a row share the same unsupported duration. Across rows that duration changes as well as the lift timing.

The original benefit over F410 can therefore be reproduced with a scheduled reference change at nominal timing. The marker did reduce loading in some trials. The data do not establish that its measurement improved retention relative to the schedule. These comparisons provide no calibrated physical load limits.

Of the 4,800 executions in the [timing archive](timing.sha256), 800 reproduce earlier primary M3 and F410 outcomes. They are counted once when describing independent cases. Run `python3 software/timing.py --audit` to check identities, repeated outcomes, matched histories and [summary rows](../../results/simulation/timing/summary.csv).

## Articulated transfer study

The [three-dimensional fixture](../../software/spatial/README.md) has 15 flexion joints, five tendons and a free block. It uses a static palm below the block. The eight arms encounter five block specifications, three initial offsets and two load histories. Each of 240 scenarios was integrated at both 0.50 and 0.25 ms. A qualifying trial completed release without a fault and never exceeded 5 mm of sampled centre drop in HOLD. The [archive](spatial.sha256) contains 300,516 frames across the two grids.

The initial diagnostic combined updated joint positions with a cached contact solution from the preceding substep. Reconstructing tendon excursion from the stored joint angles gave a maximum discrepancy of 18.6 µm, beyond the 11 µm rounding allowance. The thumb reached 807 counts at 1.48 s and the controller stopped. Recomputing the dynamics at the observation time reduced the discrepancy to 7.0 µm. The same development trial peaked at 780 counts and completed release. Both [diagnostic records](../../results/simulation/spatial/sampling.csv) are preserved.

| Integration step | Scheduled | Completed | Qualified | Thumb overload | Observed palm contact in HOLD |
|---|---:|---:|---:|---:|---:|
| 0.50 ms | 240 | 232 | 6 | 8 | 137 |
| 0.25 ms | 240 | 228 | 6 | 12 | 131 |

All six qualifications were M0 on the lightest block, S1. Neither M3 nor the other feedback arms reproduced the high planar qualification counts. Geometry, actuation, load sensing and sampling differ between the two models, so the experiment does not isolate any one cause. Of 224 pairs completing both grids, the median absolute difference in peak drop was 0.0265 mm and the largest was 0.546 mm. No qualification changed. The [paired trial data](../../results/simulation/spatial/resolution.csv) include 12 discordant fault classifications. The binary qualification therefore hides sensitivity in the first 100 ms after support removal.

## Sensitivity of the overload decision

All recorded overloads in the initial 3D comparison occurred within 100 ms of support removal. The [transient study](../../software/transients.py) uses 95 samples from closure through 1.88 s. The scheduled pull starts at 3.20 s. The audit matched each steady history to its corresponding pull history throughout this shorter interval, leaving 120 distinct combinations of block, lateral offset and controller per step. It reuses the two coarser grids and introduces four finer ones.

| Step (µs) | Overloads / 120 | Changed from previous step | Median absolute difference in thumb peak (ADC) | Largest absolute difference (ADC) |
|---:|---:|---:|---:|---:|
| 500 | 4 | — | — | — |
| 250 | 6 | 6 | 4 | 153 |
| 125 | 6 | 2 | 2 | 88 |
| 62.5 | 6 | 0 | 1 | 97 |
| 31.25 | 6 | 0 | 1 | 49 |
| 15.625 | 4 | 2 | 1 | 54 |

After the six-step comparison, seven [configurations](../../results/simulation/transients/profiles.csv) had at least one change of overload status. At S5 with +1 mm offset, the F425 peak changed from 800 to 799 counts in the final comparison. M2P on the same block changed from 808 to 759. These two cases had different distances from the threshold. They show why equal fault counts at adjacent resolutions are insufficient evidence of convergence. The raw threshold remains 800. The grid measures the largest sampled value before termination and does not reconstruct a censored trajectory.

The [transition table](../../results/simulation/transients/steps.csv) separates newly observed overloads from those absent at the next step. The [archived early records](transients.sha256) use a separate 95-sample native mode. Short records without that explicit mode fail the full-cycle length check.
