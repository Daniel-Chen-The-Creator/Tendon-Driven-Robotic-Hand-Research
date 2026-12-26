# Week 14 — Balanced experimental schedule

**Scheduled interval**  Jan 25 – Jan 31, 2027

**Scope**  Scheduled milestone with software evidence

## Research question

Can placement be held constant while the order of controllers changes?

## Implementation

The schedule function in [reconstruct.py](../../software/reconstruct.py) uses seed 40213. It generates five placements for each of four virtual profiles. Each placement is shared by three controllers under two conditions. The program randomizes the 40 blocks and the controller order within each block.

## Verification

The [schedule](../../results/simulation/reconstruction/schedule.csv) contains 120 unique synthetic trial IDs. The pairing test in [test_reconstruction.py](../../software/tests/test_reconstruction.py) checks that all six runs for a given placement share the same gaps, stiffness and jitter phase. A different seed produces a different schedule.

```sh
python3 software/run.py --test-only
python3 software/reconstruct.py --check
```

## Remaining work

The four virtual profiles are modeling assumptions. Physical objects, a disturbance procedure, a displacement threshold and invalid-trial rules must be specified before physical data collection.
