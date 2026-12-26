# Reconstruction from synthetic traces

[Estimated contacts](../../results/simulation/reconstruction/contacts.csv) · [Detected steps](../../results/simulation/reconstruction/events.csv) · [Prediction errors](../../results/simulation/reconstruction/validation.csv) · [Trial table](../../results/simulation/reconstruction/trials.csv)

This experiment tests whether the M0 trajectories contain enough information to reconstruct the synthetic contact model and predict M1 and M2 responses. A second stage uses the estimates to generate a balanced virtual experiment. No bench measurements are available. All exports carry the source label `synthetic`.

## Reproduction

Run from the repository root. The reconstruction reads the original three-mode comparison and writes to a separate [reconstruction directory](../../results/simulation/reconstruction). A compiler and the Python standard library suffice.

```sh
python3 software/run.py
python3 software/check_results.py
python3 software/reconstruct.py
python3 software/check_reconstruction.py
python3 software/reconstruct.py --check
```

The read-only audit reconstructs the virtual measurements from the saved schedule, checks each raw sample, command and state, and recomputes trial outcomes. The final command regenerates the nine files in a temporary directory and compares the bytes. Add `--sanitize` to instrument the native adapter.

## Parameter identification

1. [The estimator](../../software/host/identify.py) extracts travel and raw ADC from each steady M0 approach over [0, 1.40) s. It ignores the labels for the gap change, the sensor resistance, the modeled load and the other two modes. The 30-count threshold separates unloaded readings from the first point on this synthetic response curve.
2. A scene shares one stiffness across its five digits. For each candidate stiffness, the last unloaded and first loaded travels bracket the gap after allowing for the model’s minimum nonzero load. A golden-section search fits the gap of each digit. The objective sums squared differences between the observed raw ADC and the continuous divider response less half a count. The stiffness grid spans 0.40–1.20 N/mm in steps of 0.02, refined twice by factors of ten.
3. At each disturbed M0 HOLD tick the estimator computes the median change across all 100 digit traces. An absolute median of at least 12 counts identifies an edge. For each resulting plateau it fits a common gap change to the mean readings by least squares over ±1.50 mm. The first plateau defines zero. The estimated steps were +0.6515 and −0.5494 mm. All four inferred times matched the programmed edges.
4. [The native simulation](../../software/reconstruct.py) starts from open with the inferred gaps, stiffnesses and plateau changes. All M1 and M2 predictions are generated before comparison against their original recordings. Only then does the evaluation compare the fitted parameters with the known simulation settings.

This is a within-model check. The transfer curve, shaft model, jitter sequence and scene identities are shared. The estimator uses simulated travel, which may be unobserved on a physical hand. The fitted parameters describe this model. An ADC reading alone cannot establish a measured force or an object's position.

## Prediction errors

These errors compare predicted and recorded raw ADC readings. The control study instead scores distance to the 400-count target. Each row below contains 50,000 paired HOLD samples.

| Condition | Mode | Mean absolute error | Root mean square error | Largest error | Different commands |
|---|---|---:|---:|---:|---:|
| Steady | M1 | 0.050 | 0.224 | 1 | 0 |
| Steady | M2 | 0.070 | 0.265 | 1 | 2,000 |
| Gap steps | M1 | 0.176 | 0.452 | 2 | 0 |
| Gap steps | M2 | 0.243 | 1.056 | 36 | 3,668 |

The peak M2 error occurred for the little finger in scene 7 and the middle finger in scene 9. A small average error does not guarantee an identical command trajectory. [Predictions](../../results/simulation/reconstruction/predictions.csv) use local milliseconds. Join to a reference row by condition, controller, cycle and finger after subtracting 13,000 × (cycle − 1) from the reference timestamp.

## Virtual placements

Four model profiles V1–V4 use fixed digit offsets around the fitted mean gaps and mean stiffnesses from four successive groups of five sorted estimates. These profiles are hypothetical. The [configuration](../../results/simulation/reconstruction/summary.json) records the offsets, seed 40213 and both input digests. Each of five repeats adds a uniform common placement change over ±0.06 mm and one independent change per digit over ±0.03 mm. The same placement and jitter phase are shared by both conditions and all three controllers. Blocks and controller order within each block are randomized with the recorded seed.

The [schedule](../../results/simulation/reconstruction/schedule.csv) has 40 blocks and 120 trials. Each [sample row](../../results/simulation/reconstruction/samples.csv) contains five raw signals, the available filtered readings, six requested commands, five states and five faults. Join the 78,000 frames to the trial table by `trial_id`. Inactive filtered readings and unobserved physical outcomes are blank. The data contain no recorded video, measured force, object displacement or retention outcome.

| Gap steps | Trials | Target MAE (counts) | In band | Qualifying intervals |
|---|---:|---:|---:|---:|
| M0 | 20 | 243.612 | 0.000% | 0/400 |
| M1 | 20 | 52.787 | 29.520% | 84/400 |
| M2 | 20 | 14.183 | 79.736% | 398/400 |

[Interval records](../../results/simulation/reconstruction/intervals.csv) preserve all 1,200 opportunities. M2 missed the first interval in SIM-058 (ring) and SIM-070 (middle). The longest uninterrupted in-band sequence in each was eight samples. Each final 600 ms segment ranged from 409 to 413 counts, with 413 just outside the upper boundary of 412. The ten-sample rule was kept unchanged.

The additional trials share their fitted model with the original study. They probe sensitivity to changed virtual placements and cannot be pooled with physical experiments or used to estimate grasp success.

The [M2 revision study](m2-refinement.pdf) repeats all 120 trials and compares them with an additional controller on the same placements. The [case traces](../../results/simulation/refinement/case_traces.csv) preserve the original readings and identify the revised trials by a final `-R`. The original [reconstruction results](../../results/simulation/reconstruction) remain unchanged.
