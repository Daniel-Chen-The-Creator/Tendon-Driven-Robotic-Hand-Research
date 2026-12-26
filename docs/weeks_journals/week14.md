# Week 14 — Balanced experimental schedule

**Scheduled interval**  Jan 25 – Jan 31, 2027

**Scope**  Scheduled milestone with software evidence

## Research question

Can placement be held constant while the order of controllers changes?

## Implementation

The schedule function in [reconstruct.py](../../software/reconstruct.py) uses seed 40213. It generates five placements for each of four virtual profiles. Each placement is shared by three controllers under two conditions. The program randomizes the 40 blocks and the controller order within each block.

The prospective [physical allocation](../bench/design/schedule.csv) uses seed 40217 with five repetitions, four held-out object slots, two conditions and three methods. [trials.py](../../software/bench/trials.py) hashes the protocol, schedule, catalog and optional forecasts only after the pilot decisions have been entered. The submitted design is pending.

The [motion experiment](../../software/motion_study.py) allocates eight control strategies to the same twenty placements and two load histories for each of ten blocks. Seed 40222 defines the main comparison. A separate draw, 40221, supplies the four blocks used for marker and FSR perturbations. The three repeated controller arms share each sensor draw.

## Verification

The [motion audit](../../software/host/motion_analysis.py) checks trial identity, timing, the 5 mm endpoint and the 20 mm catch separately. It compares M3 with F410 until their first possible control difference. The [trial table](../../results/simulation/motion/trials.csv) retains the complete matched grid, including runs that crossed the limit before any pull.

The [schedule](../../results/simulation/reconstruction/schedule.csv) contains 120 unique synthetic trial IDs. The pairing test in [test_reconstruction.py](../../software/tests/test_reconstruction.py) checks that all six runs for a given placement share the same gaps, stiffness and jitter phase. A different seed produces a different schedule.

```sh
python3 software/run.py --test-only
python3 software/reconstruct.py --check
python3 software/motion_study.py --audit
```

## Remaining work

The four virtual profiles are modeling assumptions. Physical objects, a disturbance procedure, a displacement threshold and invalid-trial rules must be specified before physical data collection.
