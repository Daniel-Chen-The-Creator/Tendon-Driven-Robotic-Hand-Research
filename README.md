# Five-Finger Tendon-Driven Robotic Hand

How well does a hand maintain fingertip contact, and how far does the object move? The simulations evaluate contact and object motion separately. A [CAD study](results/cad/hand-motion/) examines how far the fingers can close and what limits thumb opposition. The hardware remains unassembled.

[Research draft](docs/reports/grasp-study-draft.pdf) · [Interactive replay](results/simulation/mechanics/replay.html) · [Methods and data](docs/reports/grasp-study.md) · [Bench guide](docs/bench/) · [Weekly journal](docs/weeks_journals/README.md)

[All reports](docs/reports/) · [Original study](docs/reports/contact-control.pdf) · [M2 revision](docs/reports/m2-refinement.pdf) · [Verification](docs/reports/verification.pdf) · [Software](software/README.md)

## Verify a checkout

Run the [offline check](software/verify.py) on macOS or Linux with Python 3.9+, a C++11 compiler and Node.js 24. The standard check compiles the controllers, exercises the bench tools and viewers, verifies the published data and checks the journal calendar. It uses no connected device.

```sh
python3 software/verify.py
```

Add `--full` to rescore the archived traces and reconstruct the joint viewer in temporary storage. [Continuous integration](.github/workflows/verify.yml) runs the standard command on pushes to main and pull requests. The [verification notes](docs/reports/optimization.md) document additional edge cases.

## CAD Assembly and Kinematic Validation

**All five digits flexed together in a partial grip.** In the pinch attempt, the thumb and index pads remained **54.193 mm apart**. The [Onshape study](results/cad/hand-motion/README.md) used a rigid assembly of 17 components with 15 independently positioned joints. Each digit completed two flexion cycles and returned to zero at the displayed precision.

| Check | Result |
|---|---|
| [Saved poses](results/cad/hand-motion/poses.csv) | All 10 poses were restored after reopening the assembly. All 17 components were checked in each pose, with no overlap detected. |
| [Thumb opposition](results/cad/hand-motion/checks.csv) | With the other 14 joints at zero, the thumb base cleared the palm at 62.83° and overlapped the palm wall at 62.84°. |
| [Finger clearance](results/cad/hand-motion/clearances.csv) | In the partial grip, the little finger came closest to the palm. Its distal segment remained 26.601 mm away. |
| [Closure path](results/cad/hand-motion/sweep.csv) | A separate sweep checked 136 component pairs at each of 66 poses. It found no overlap in 8,976 pair checks. |

The sampled angles describe this assembly. Rated travel, tendon coupling, printed fit and physical grasp force remain unverified.

## Displacement feedback

The [M3 replay](results/simulation/motion/replay.html) compares the same placement under two controllers, with five digit traces and local CSV export. Download the HTML file and open it in a browser. On block B, switch between placements V1-3 and V4-3 to see two different times of first crossing.

In the [eight-arm study](docs/reports/optimization.md#paired-marker-study), M3 limited downward travel to 5 mm in 275 of 400 synthetic cases. The fixed references 410, 425 and 455 qualified in 246, 300 and 305 cases. M3 improved 29 outcomes relative to 410 and increased mean total normal load during observation by 0.57 N. An independent [challenge grid](results/simulation/motion/challenges.csv) tested marker loss, FSR errors and stronger pulls. The marker is a simulated displacement input.

In the [time-only comparison](docs/reports/optimization.md#time-only-control), triggering the same reference change at 1.46 s reproduced all 400 M3 displacement classifications on new placements with nominal lift timing. These data support a benefit from raising the reference under pull. They do not establish a separate retention benefit from measuring displacement.

## Articulated hand

The [MuJoCo model](software/spatial/README.md) uses 15 hinges and five tendons around a freely moving block. In [240 paired cases](results/simulation/spatial/resolution.csv), only six cases at each time step completed release with sampled travel at most 5 mm. Twelve fault classifications changed with the integration step. The simplified geometry is independent of the original CAD assembly. Check its archived data without installing MuJoCo using `python3 software/spatial_study.py --audit`.

## Contact recovery and object motion

The [four-arm comparison](docs/reports/optimization.md#prediction-at-fixed-tuning) separates prediction from the deadband and step divisor. At fixed M2P tuning, prediction lowered mean command variation by 13.11% to 13.37% across three placement seeds. Model returns changed by -6, +104 and +172 out of 33,600 intervals per seed. The [paired data](results/simulation/ablation/contrasts.csv) show opposite effects under positive and negative drift.

M2P adjusts M2R's feedback using four recent command changes. It retains the ±3‰ rate cap and ±70‰ travel window. Across 20 new placements, six gap multipliers and 14 sensor profiles, M2P gained 1,901 returns and lost 469 [relative to M2R](results/simulation/robustness/paired.csv). A return requires ten consecutive readings in 388–412 ADC counts.

| Synthetic endpoint | M2R | M2P |
|---|---:|---:|
| Model returns before added sensor error | 23,314 / 33,600 | 24,746 / 33,600 |
| Returns in the signal delivered to the controller | 25,455 / 33,600 | 25,404 / 33,600 |
| Double amplitude, no added sensor error | 206 / 400 | 206 / 400 |
| Shared-block runs with downward travel at most 5 mm | 40 / 160 | 40 / 160 |

The model-signal gain was concentrated in negative drift. At twice the nominal amplitude, both controllers reached the travel limit in all [194 missed intervals](results/simulation/robustness/twofold.csv). In the separate [planar block study](results/simulation/mechanics/groups.csv), fixed closure met the displacement criterion in 155 of 160 runs, with a higher average peak model load of 5.29 N per run compared with 1.47 N for M2P. These results describe the assumed mechanics. Physical retention and force remain unmeasured.

The [pulse timing analysis](docs/reports/optimization.md#lift-and-pull) separates loss of support from the later pull. For both M2R and M2P, 60 of 80 blocks exceeded 5 mm before the pulse. Of the 35 still above the catch plane, 15 reached it after the pull began.

Download [the offline viewer](results/simulation/mechanics/replay.html) and open the file locally. In **Object motion**, compare block B at 3.30 s under pull. Select **Contact response** to inspect the model and delivered signals. The viewer includes 5,040 complete trajectories and the mass–friction sensitivity grid.

```sh
python3 software/check_studies.py
python3 software/study_analysis.py --check
python3 software/study_replay.py --check
```

## M2 contact recovery

The revised controller, M2R, recovered both intervals missed by the original M2. In SIM-058 (ring finger) and SIM-070 (middle finger), filter lag prompted one extra PWM tick. A raw reading of 413 interrupted each eight-sample run. With M2R, each finger recorded 84 consecutive readings in the unchanged 388–412 range. The first reading occurred 320 ms after the gap change and the tenth at 500 ms.

| Disturbed placements | M2 returns | M2R returns | M2 MAE (counts) | M2R MAE (counts) |
|---|---:|---:|---:|---:|
| Original grid | 400/400 | 400/400 | 14.298 | 11.231 |
| Reconstructed, seed 40213 | 398/400 | 400/400 | 14.183 | 11.014 |
| New placements, seed 40214 | 400/400 | 400/400 | 14.109 | 11.047 |

The first two groups informed tuning. Their median onset among returns fell from 500 to 300 ms, while rate clipping increased from 997 to 6,044 of 100,000 HOLD samples. At twice the fitted disturbance on the new placements, M2R met the criterion in 202 of 400 intervals. The [amplitude analysis](docs/reports/refinement.md) includes losses and gains. All data are synthetic.

Download the [offline replay](results/simulation/refinement/replay.html) and open the HTML file locally. Select either historical case, step between 3.60 and 3.70 s, or inspect the [changed intervals](results/simulation/refinement/changed_returns.csv). The [previous reports](docs/reports/archive/7017d21/) and all 22 historical exports remain available.

With the published datasets present, use these commands to reproduce the comparison without replacing them.

```sh
python3 software/run.py --test-only
python3 software/refine.py --check
python3 software/check_refinement.py
node --test software/tests/*.test.js
```

## Original three-controller comparison

The offline study compares three controllers across 20 matched combinations of contact stiffness and gap, each with and without two prescribed gap changes. Under disturbance, bounded feedback reduced mean absolute error relative to contact stop in all 20 scenes. The comparison uses an ADC target of 400 counts and a 10 s common hold interval.

| Controller | Steady MAE (counts) | Disturbed MAE (counts) | Disturbed time in band | Disturbed minimum (counts) |
|---|---:|---:|---:|---:|
| M0 · Fixed closure | 246.74 | 245.06 | 0.00% | 471 |
| M1 · Contact stop | 15.12 | 52.99 | 27.24% | 223 |
| M2 · Contact maintenance | 6.53 | 14.30 | 79.93% | 165 |

M2 spent less time below 300 counts than M1 and reached a lower transient minimum. Only M2 regulates the target. The data are synthetic, and the model cannot measure unsupported retention or calibrated fingertip force.

The [three-mode replay](results/simulation/comparison/replay.html) and [paired grid results](results/simulation/comparison/paired.csv) preserve the original comparison. Rebuild and audit the data from the repository root with Python 3.9+ and a C++11 compiler.

```sh
python3 software/run.py
python3 software/check_results.py
```

## Reconstructing contact geometry

Using only M0 travel and ADC values, the [estimator](software/host/identify.py) recovered the four disturbance times and fitted changes of +0.6515 and −0.5494 mm. The reconstructed M2 response differed from the withheld disturbed M2 trace by 0.243 counts on average and by up to 36 counts.

A separate [virtual experiment](results/simulation/reconstruction) used four hypothetical contact profiles, five placements, two conditions and three controllers. M2 returned to the target band for ten consecutive readings in 398 of 400 disturbed intervals. The [two missed intervals](results/simulation/reconstruction/intervals.csv) remain in the analysis. Physical outcomes are unobserved.

```sh
python3 software/reconstruct.py
python3 software/check_reconstruction.py
```

## Physical research objective

The planned hardware study asks whether fingertip feedback improves unsupported grasp retention over ten seconds and reduces unnecessary contact loading. It calls for five fingertip force-sensitive resistors, six servo channels and a common protocol for M0, M1 and M2. A controlled study will require installed-sensor calibration, separate development and test objects, traceable trial records and displacement measurements.

Python runs the contact models, estimation, analysis, bench tools and reporting. The native C++11 controller implements the per-finger state machine, feedback and fault handling. Simulation uses local pipes. The [passive FSR logger](software/firmware/bench_logger/) and [single-servo diagnostic](software/firmware/servo_check/) are separate compile-tested Nano sketches. Output is disabled in the distributed diagnostic. The [120 planned trial slots](docs/bench/design/schedule.csv) contain no measured results.

```sh
python3 software/bench_tools.py demo bench-data/rehearsal
```

## Development Roadmap

| Phase | Weeks | Focus |
|---|---|---|
| I | 1–4 | Open-source platform verification, hardware preparation, and single-finger testing |
| II | 5–9 | Sensor integration, data acquisition, and five-finger system assembly |
| III | 10–13 | Implementation and validation of M0, M1, and M2 |
| IV | 14–16 | Experimental design and controlled grasp testing |
| V | 17–18 | Statistical analysis and performance evaluation |
| VI | 19–20 | Research report, reproducibility verification, and final demonstration |

## Research Handbook

The [research handbook](docs/Solo_Five_Finger_Robotic_Hand_Academic_20_Week_Handbook.pdf) sets out the 20-week plan. The [journal](docs/weeks_journals/README.md) links each milestone to the available programs and evidence. Scheduled dates run from October 26, 2026 to March 14, 2027.

## Expected Deliverables

- Functional five-finger robotic hand with contact sensing
- Independently developed grasp-control algorithms
- Embedded firmware and Python data acquisition tools
- Experimental datasets and reproducible analysis scripts
- Academic-style technical research report
- Demonstration video and technical documentation

## Open-Source Hardware Attribution

The mechanical platform is based on the [JulianLee-07/Robotic-Hand](https://github.com/JulianLee-07/Robotic-Hand) repository.

Original mechanical design and associated source materials are credited to their respective creator. Any reuse or redistribution of source files will be subject to confirmation of the applicable licensing permissions.

This project's intended independent contributions focus on sensor integration, feedback-control development, experimental methodology, and performance analysis.

## Research Status

The offline comparison is reproducible from the supplied code and model profile. The CAD measurements document finger motion and a limit on thumb opposition. Hardware assembly, calibration and controlled grasp experiments remain open.
