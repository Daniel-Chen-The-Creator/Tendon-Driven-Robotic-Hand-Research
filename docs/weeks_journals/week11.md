# Week 11 — M1 independent contact stop

**Scheduled interval**  Jan 4 – Jan 10, 2027

**Scope**  Scheduled milestone with software evidence

## Research question

Do different fingertips confirm contact at different times under matched geometry?

## Implementation

[finger_controller.h](../../software/firmware/finger_controller.h) freezes a finger’s current command on the third qualifying ADC sample. A one-tick CONTACT state precedes HOLD. Falling below the detection threshold cannot restart M1 closure. The synthetic shaft may keep moving briefly after the command stops.

M1 held each command after confirmation in the [planar simulation](../../software/sim/coupled.py). The [paired block comparison](../../results/simulation/mechanics/groups.csv) records 45 of 160 runs within 5 mm. A fixed closure after contact does not guarantee a stationary object.

## Verification

At maximum travel, the [planar M1 simulation](../../software/sim/coupled.py) now uses the same three-reading window as the native controller. A synthetic input of 60 zero readings followed by three 310-count readings confirmed contact at 1,240 ms. The [boundary tests](../../software/tests/test_approach.py) also reject late confirmation after a fault.

The first scene in the [baseline summary](../../results/simulation/summary.csv) gives 660, 720, 600, 780 and 860 ms, in thumb-to-little-finger order. The corresponding commands are 330, 360, 300, 390 and 430‰. The [comparison summary](../../results/simulation/comparison/summary.csv) preserves the same M1 onset under both gap conditions.

```sh
python3 software/check_results.py
```

## Remaining work

A threshold validated on synthetic ADC data cannot establish physical contact reliability. Compare the latched response with M2 under the same imposed gap changes.
