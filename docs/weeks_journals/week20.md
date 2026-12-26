# Week 20 — Verification and research demonstration

**Scheduled interval**  Mar 8 – Mar 14, 2027

**Scope**  Scheduled milestone with software evidence

## Research question

Can a reader follow the signal, command and release on one time axis?

## Implementation

The [original replay](../../results/simulation/comparison/replay.html) shows all three original modes. Select scene 18 and the little finger, jump to the first gap step and compare ADC and closure commands. The [validation program](../../software/check_results.py) reads the embedded samples and compares them with the exported traces.

The [revised replay](../../results/simulation/refinement/replay.html) adds M2R, the reconstructed and new placements, a single-step diagnostic and direct links to the 14 intervals with different return status. Select SIM-058 or SIM-070, inspect the filtered and raw values at 3.60 s and step forward to 3.68 and 3.70 s.

The [grasp dynamics viewer](../../results/simulation/mechanics/replay.html) opens on block B under pull. Select **Contact response** to compare signal recovery before and after added sensor errors. [dynamics.test.js](../../software/tests/dynamics.test.js) checks both interval scores and clipping for 67,200 rows and the mechanics of 1,680 trajectories.

The [paired displacement replay](../../results/simulation/motion/replay.html) shows M3 alongside each of seven comparisons on two placements, ten blocks and two load histories. On B under pull, switch from V1-3 to V4-3 and jump to the first crossing. The former crosses 5 mm in F410 during the pull. Both arms cross soon after support removal in the latter. Export the selected pair to retain the 1,300 sampled rows.

## Verification

The [viewer checks](../../software/tests/motion.test.js) compare all 208,000 decoded frames with the compressed data, including signed values and missing marker observations. Run `python3 software/motion_replay.py --check` to regenerate the embedded file in memory.

In scene 18 the little finger’s M2 signal reaches 165 counts at 3.20 s. Immediately before the step the M2 command is 422‰ and the M1 command is 440‰. The [manuscript](../reports/contact-control.pdf) plots both signals and both commands. The test suite checks the final open state.

At 3.68 s the original signal reached 413 in both missed cases. M2R read 403 and confirmed both returns at 3.70 s. The [replay tests](../../software/tests/refined.test.js) score all 8,800 intervals independently of the Python scoring functions and exercise the time controls.

```sh
python3 software/run.py --test-only
python3 software/check_results.py
python3 software/check_refinement.py
python3 software/study_replay.py --check
node --test software/tests/*.test.js
```

## Remaining work

The offline replay documents simulated behavior. A hardware demonstration and an external replication remain future deliverables.
