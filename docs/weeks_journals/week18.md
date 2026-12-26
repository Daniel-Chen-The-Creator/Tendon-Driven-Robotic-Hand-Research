# Week 18 — Sensitivity to disturbance and placement

**Scheduled interval**  Feb 22 – Feb 28, 2027

**Scope**  Scheduled milestone with software evidence

## Research question

Which perturbations reveal the limits of bounded feedback?

## Implementation

[sweep.py](../../software/host/sweep.py) scales both gap changes together with the selected divisor fixed at 32. The [sensitivity data](../../results/simulation/comparison/sensitivity.csv) span seven amplitude factors. The separate [reconstruction study](../../software/RECONSTRUCTION.md) changes placements and uses the inferred gap changes.

## Verification

The Python model returned in 400 of 400 intervals at the original amplitude and in 203 at twice that amplitude. In the separate virtual placement study the native M2 controller met the criterion in 398 of 400 intervals. The two remaining intervals each reached eight consecutive samples in band.

```sh
python3 software/check_results.py
python3 software/check_reconstruction.py
```

## Remaining work

Sensor drift, friction and mechanical wear remain outside these simulations. Physical robustness requires independent placements and a measurement of object motion.
