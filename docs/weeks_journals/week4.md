# Week 04 — Single-finger contact model

**Scheduled interval**  Nov 16 – Nov 22, 2026

**Scope**  Software evidence available

## Research question

At which point does a simulated finger begin loading its contact surface?

## Implementation

Finger.read in [model.py](../../software/sim/model.py) converts the simulated shaft angle to tendon travel, subtracts slack and applies a linear contact law after the gap closes. A finger can therefore move while its simulated fingertip signal remains near zero. The stiffness, slack and moment arm are assumptions in [profile.json](../../software/sim/profile.json).

The [planar contact model](../../software/sim/coupled.py) extends the single-pad calculation to a moving finite face. The contact tests in [test_dynamics.py](../../software/tests/test_dynamics.py) check that pads outside the face apply zero load, that separation cannot create tension and that shear remains within the friction bound.

## Verification

The gap test in [test_m2.py](../../software/tests/test_m2.py) holds shaft position fixed. Increasing the gap reduces ADC while decreasing the gap raises it. Tendon travel stays equal in all three readings. The first index-finger cycle is available in the [original traces](../../results/simulation/traces.csv).

```sh
python3 software/run.py --test-only
```

## Remaining work

A mounted sensor, a contact cap and repeated physical cycles are needed to characterize friction, backlash and return travel.
