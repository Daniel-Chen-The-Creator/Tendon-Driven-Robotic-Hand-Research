# Week 18 — Sensitivity to disturbance and placement

**Scheduled interval**  Feb 22 – Feb 28, 2027

**Scope**  Scheduled milestone with software evidence

## Research question

Which perturbations reveal the limits of bounded feedback?

## Implementation

[sweep.py](../../software/host/sweep.py) scales both gap changes together with the selected divisor fixed at 32. The [sensitivity data](../../results/simulation/comparison/sensitivity.csv) span seven amplitude factors. The separate [reconstruction study](../reports/reconstruction.md) changes placements and uses the inferred gap changes.

[refine.py](../../software/refine.py) repeats the original grid and reconstructed placements with M2R alongside the historical modes. It then runs M2 and M2R on 20 further placements from seed 40214 at seven scales. The [case analysis](../reports/m2-refinement.pdf) identifies the command increment that preceded each missed return.

## Verification

The Python model returned in 400 of 400 intervals at the original amplitude and in 203 at twice that amplitude. In the separate virtual placement study the native M2 controller met the criterion in 398 of 400 intervals. The two remaining intervals each reached eight consecutive samples in band.

In SIM-058 and SIM-070, M2R recorded 84 consecutive in-band readings and confirmed recovery 500 ms after the first gap step. On the new placements, M2R returned in 400 of 400 intervals at 1.25× and 202 of 400 at 2.00×. At 1.75× it gained four returns and lost two relative to M2. The [paired changes](../../results/simulation/refinement/changed_returns.csv) identify each finger and transition.

```sh
python3 software/check_results.py
python3 software/check_reconstruction.py
python3 software/refine.py --check
python3 software/check_refinement.py
```

## Remaining work

Sensor drift, friction and mechanical wear remain outside these simulations. Physical robustness requires independent placements and a measurement of object motion.
