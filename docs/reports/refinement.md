# M2R methods and data

[Study report](m2-refinement.pdf) · [Interactive replay](../../results/simulation/refinement/replay.html) · [Controller](../../software/firmware/finger_controller.h) · [Study design](../../software/host/refinement.py)

The study examines two missed returns in the [original interval records](../../results/simulation/reconstruction/intervals.csv). All observations are synthetic. Each trial begins from reset and uses five independent finger models and a preset thumb rotation. No sensor measurements, force calibrations or physical grasp outcomes are available.

## The two first-step misses

In the two V4 trials, a common gap increase of 0.6515 mm lasted from 3.20 s up to 5.20 s. Both raw signals entered 388–412 at 3.52 s. At 3.60 s the original filter still read 386. The next closure command crossed a PWM quantization boundary in each trial.

| Trial | Finger | Raw at 3.60 s | Original closure change | Original PWM change | Revised closure | Revised PWM |
|---|---|---:|---:|---:|---:|---:|
| SIM-058 | Ring | 400 | 436 to 437‰ | 89 to 90 | 434‰ | 89 |
| SIM-070 | Middle | 401 | 358 to 359‰ | 73 to 74 | 357‰ | 73 |

The original readings reached 413 at 3.68 s. That excursion ended a run of eight readings and recurred every 100 ms through 5.18 s. The filtered reading remained within the controller deadband. Neither finger reached a travel limit in this interval. The [individual traces](../../results/simulation/refinement/case_traces.csv) show every reading after the first step.

A [diagnostic simulation](../../results/simulation/refinement/probe.csv) omitted the increment at 3.60 s and resumed ordinary M2 feedback at 3.62 s. All other inputs and the filter update were retained. The ring finger ended at 399–403 and the middle finger at 400–404 counts over the last 600 ms. This intervention depends on the observed event time and was used only to isolate its effect in the model. The compiled controllers receive no trial identifier or disturbance timing.

M2R held both raw signals in band from 3.52 to 5.18 s inclusive, for 84 consecutive samples. Confirmation occurred at 3.70 s. Both final 600 ms ranges were 399–403. The ring finger’s mean absolute error (MAE) during HOLD fell from 16.852 to 13.084 counts. The middle finger’s fell from 15.836 to 11.796. Each still spent 300 ms below 300 counts.

## Controller selection

Both modes initialize a fixed-point filter with the third consecutive reading of at least 300. Starting on the following 20 ms tick, the controller acts on the filtered error relative to 400. Its request magnitude is the ceiling of the deadband excess divided by the divisor. Both modes limit the change to 3‰ and bound closure within ±70‰ of the confirmation command and within 20–600‰. They share the existing fault checks and release sequence.

| Parameter | Original M2 | Revised M2R |
|---|---:|---:|
| Weight of the current sample | 1/4 | 1/2 |
| Internal deadband half-width | 12 counts | 10 counts |
| Excess counts per closure increment | 32 | 12 |
| Scoring band for raw readings | 388–412 | 388–412 |

The [screen](../../results/simulation/refinement/tuning.csv) crossed two sample weights, three internal half-widths (12, 10, 8) and five divisors (32, 24, 16, 12, 8). It used the original 20 disturbed grid scenes and 20 disturbed reconstructed placements from seed 40213. The design was exploratory. These 40 placements were used for selection and evaluation.

Six settings recovered all 800 intervals, avoided travel clipping, stayed in band with no command changes throughout the last 600 ms of each of 1,000 plateaus, and kept mean command variation at or below the original 166.615‰. M2R had the lowest MAE of these six. Changing only the internal half-width to 10 also recovered all intervals, with higher variation of 173.050‰.

| Pooled development outcome | M2 | M2R |
|---|---:|---:|
| Returns | 798/800 | 800/800 |
| Median onset among returns | 500 ms | 300 ms |
| Longest onset among returns | 800 ms | 420 ms |
| MAE | 14.241 | 11.122 |
| In-band readings | 79.834% | 87.873% |
| Mean variation | 166.615‰ | 164.830‰ |
| Rate-limited readings per 100,000 | 997 | 6,044 |
| Plateaus with any out-of-band reading in the last 600 ms | 23 | 0 |

The [placement contrasts](../../results/simulation/refinement/contrasts.csv) average the five digits within each scenario. M2R reduced MAE in all 40 disturbed scenarios. Under steady conditions MAE fell in 25, tied in 10 and rose in five. No fingers, time samples or repeated amplitude settings are counted as independent physical replicates.

## Separate placement seed

Seed 40214 supplies 20 new geometries. The four profile definitions, forward model, stiffness values and deterministic jitter law are shared with the earlier [reconstruction](reconstruction.md). Both fitted changes (+0.6515 and −0.5494 mm) are multiplied by the same factor. Every scale uses the same 20 new geometries. The controller settings remain fixed.

| Scale | M2 returns | M2R returns | M2R alone | M2 alone | M2R misses with travel clipping |
|---|---:|---:|---:|---:|---:|
| 0.50× | 400/400 | 400/400 | 0 | 0 | 0 |
| 0.75× | 400/400 | 400/400 | 0 | 0 | 0 |
| 1.00× | 400/400 | 400/400 | 0 | 0 | 0 |
| 1.25× | 398/400 | 400/400 | 2 | 0 | 0 |
| 1.50× | 383/400 | 386/400 | 3 | 0 | 14 |
| 1.75× | 288/400 | 290/400 | 4 | 2 | 110 |
| 2.00× | 201/400 | 202/400 | 1 | 0 | 198 |

At 1.75×, the little finger in V2-1 and index in V3-3 lost returns after the 3.20 s step. Both controllers ended at the same command and PWM tick within each pair. The simulated trajectories ended at 388–392 for M2 and 387–391 for M2R. The revised controller clipped against its travel limit on 50 and 47 samples, respectively. The lowest reading interrupted every fifth sample. The [status changes](../../results/simulation/refinement/changed_returns.csv) retain the losses as well as the gains. Travel clipping co-occurred with all 322 remaining M2R misses across scales. These observations do not justify increasing a hardware travel limit.

## Record structure

The reference is [commit 7017d21](archive/7017d21/). The audit checks all 22 original files and compares seven shared telemetry fields for all 240 repeated trials. The two historical cohorts each contribute 20 placements × two conditions × four modes. The new cohort contributes 20 placements × seven scales × two modes. The 600 native cycles include 240 historical repetitions, 80 new M2R cycles on the original scenarios and 280 cycles on the new geometries.

| File | Contents |
|---|---|
| [pairs.csv](../../results/simulation/refinement/pairs.csv) | 220 matched scenarios. Join by `pair_id`, the M2 trial identifier. Columns `id_M0` through `id_M2R` map each available controller to its trial. |
| [samples.csv.gz](../../results/simulation/refinement/samples.csv.gz) | 1,950,000 samples ordered by scenario, trial, finger and local time. Unavailable feedback fields are empty. Shaft and thumb angles precede the current command. |
| [digits.csv](../../results/simulation/refinement/digits.csv) | 3,000 finger cycles. Each HOLD window contains 500 readings in [1.40, 11.40) s. Variation sums absolute changes between adjacent HOLD commands. |
| [intervals.csv](../../results/simulation/refinement/intervals.csv) | 8,800 scored intervals after transitions at 3.20, 5.20, 7.00 and 9.00 s. The next transition or release is excluded. Steady trials have no scored interval. |
| [metrics.json](../../results/simulation/refinement/metrics.json) | Settings, 11 group summaries, and paired gains and losses for the nine disturbed groups. |
| [tuning.csv](../../results/simulation/refinement/tuning.csv) | Results for 30 parameter settings, with eligibility and selection indicators. |
| [contrasts.csv](../../results/simulation/refinement/contrasts.csv) | Five-finger means, paired error reduction, return counts and variation changes for the 220 scenarios. |
| [case_traces.csv](../../results/simulation/refinement/case_traces.csv) | Four 100-sample traces of the first step in the two historical cases under both controllers. |
| [probe.csv](../../results/simulation/refinement/probe.csv) | Two additional 100-sample diagnostic traces with the 3.60 s intervention marked. |
| [changed_returns.csv](../../results/simulation/refinement/changed_returns.csv) | All 14 intervals where the return status differed, including both losses. |
| [replay.html](../../results/simulation/refinement/replay.html) | Standalone replay of every native cycle, two diagnostic traces, all status changes and the selection table. |

For a return, ten consecutive raw readings must be inside 388–412 inclusive. Latency measures the delay from the transition to the first reading in that run. Confirmation is the tenth, 180 ms later. A blank delay indicates a miss or an inapplicable measurement. A delay of zero indicates immediate onset.

## Reproduction

Run from the repository root with the published original exports in place. The first command rebuilds the new study in a temporary directory and compares bytes. Omitting `--check` writes only to [the refinement directory](../../results/simulation/refinement). The second command audits the saved records, controller decisions and replay. The third runs both replay suites.

```sh
python3 software/refine.py --check
python3 software/check_refinement.py
node --test software/tests/*.test.js
```

The [full build instructions](../../software/README.md) cover a checkout without saved results. The [report directory](README.md) contains the PDFs and verification manifest.
