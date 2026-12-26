# Five-Finger Tendon-Driven Robotic Hand

An independent study of fingertip feedback in a five-finger tendon-driven hand.

[All reports](docs/reports/) · [M2 revision](docs/reports/m2-refinement.pdf) · [Research paper](docs/reports/contact-control.pdf) · [Verification](docs/reports/verification.pdf) · [Weekly journal](docs/weeks_journals/README.md)

[Interactive replay](results/simulation/refinement/replay.html) · [Simulation methods](software/README.md) · [Paired results](results/simulation/refinement/contrasts.csv) · [Reconstruction](docs/reports/reconstruction.md) · [Data dictionary](docs/reports/refinement.md)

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

Python runs the contact models, estimation, data analysis and reporting. The native C++11 controller implements the per-finger state machine, feedback and fault handling. The current host uses local pipes. Physical electronics, embedded serial transport and actuator operation remain unverified.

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

The offline comparison is reproducible from the supplied code and model profile. Hardware calibration and controlled grasp experiments remain open.
