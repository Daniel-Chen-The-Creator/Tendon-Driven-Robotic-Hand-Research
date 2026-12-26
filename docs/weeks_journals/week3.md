# Week 03 — Single-axis command and motion model

**Scheduled interval**  Nov 9 – Nov 15, 2026

**Scope**  Software evidence available

## Research question

How does a normalized closure request differ from measured shaft motion?

## Implementation

[model.py](../../software/sim/model.py) converts a closure command in thousandths of the virtual span to relative PWM ticks. Servo.advance limits speed, applies first-order lag and reduces closing speed under simulated load. [finger_controller.h](../../software/firmware/finger_controller.h) handles CLOSE, OPEN and STOP without waiting inside the control step.

The [single-servo diagnostic](../../software/firmware/servo_check/servo_check.ino) and its [interlock](../../software/firmware/servo_check/gate.h) compile for the Classic Nano. Output is disabled by default. The [commissioning procedure](../bench/) separates an unpowered waveform inspection from an eventual isolated servo test. Hardware limits in the [servo log](../bench/servo-log.csv) remain blank.

## Verification

The PWM and speed tests in [test_hand.py](../../software/tests/test_hand.py) map a 600‰ request to 123 relative PWM ticks. At zero modeled load, the first 20 ms step cannot advance more than 12°. The separate stall case checks that the model stops closing while preserving release.

```sh
python3 software/run.py --test-only
```

## Remaining work

Absolute pulse endpoints, unloaded motion, current and return direction require an isolated actuator test.
