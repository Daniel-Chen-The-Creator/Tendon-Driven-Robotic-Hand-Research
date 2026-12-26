# Week 18 — Sensitivity to disturbance and placement

**Scheduled interval**  Feb 22 – Feb 28, 2027

**Scope**  Scheduled milestone with software evidence

## Research question

Which perturbations reveal the limits of bounded feedback?

## Implementation

[sweep.py](../../software/host/sweep.py) scales both gap changes together with the selected divisor fixed at 32. The [sensitivity data](../../results/simulation/comparison/sensitivity.csv) span seven amplitude factors. The separate [reconstruction study](../reports/reconstruction.md) changes placements and uses the inferred gap changes.

[refine.py](../../software/refine.py) repeats the original grid and reconstructed placements with M2R alongside the historical modes. It then runs M2 and M2R on 20 further placements from seed 40214 at seven scales. The [case analysis](../reports/m2-refinement.pdf) identifies the command increment that preceded each missed return.

The [uncertainty model](../../software/sim/uncertainty.py) crosses six gap multipliers and 14 sensor profiles. The [twofold diagnostic](../../results/simulation/robustness/twofold.csv) identifies 179 misses outside the steady travel envelope for each mode. The [mechanical sensitivity grid](../../results/simulation/mechanics/sensitivity.csv) varies mass and friction at fixed dimensions in 800 runs.

## Verification

The [pull analysis](../../software/pulse.py) matched 1,240 steady and disturbed pairs. In each primary feedback arm, 60 of 80 trials crossed 5 mm before the imposed load. Fifteen blocks reached the 20 mm catch after onset despite having already crossed the first threshold. The [paired results](../reports/optimization.md#lift-and-pull) keep early losses in the reported total.

The Python model returned in 400 of 400 intervals at the original amplitude and in 203 at twice that amplitude. In the separate virtual placement study the native M2 controller met the criterion in 398 of 400 intervals. The two remaining intervals each reached eight consecutive samples in band.

In SIM-058 and SIM-070, M2R recorded 84 consecutive in-band readings and confirmed recovery 500 ms after the first gap step. On the new placements, M2R returned in 400 of 400 intervals at 1.25× and 202 of 400 at 2.00×. At 1.75× it gained four returns and lost two relative to M2. The [paired changes](../../results/simulation/refinement/changed_returns.csv) identify each finger and transition.

```sh
python3 software/check_results.py
python3 software/check_reconstruction.py
python3 software/refine.py --check
python3 software/check_refinement.py
python3 software/check_studies.py
python3 software/study_analysis.py --check
python3 software/pulse.py --check
```

## Remaining work

Noise, drift, latency and friction have been studied in simulation. Mechanical wear, actual sensor drift, and independent physical displacement measurements remain open.
