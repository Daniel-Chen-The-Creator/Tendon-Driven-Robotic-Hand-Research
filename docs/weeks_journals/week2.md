# Week 02 — Channel allocation and system architecture

**Scheduled interval**  Nov 2 – Nov 8, 2026

**Scope**  Software evidence available

## Research question

How can five contact readings be kept distinct from six actuator commands?

## Implementation

[profile.json](../../software/sim/profile.json) assigns the five flexion axes to PWM channels 1–5. The planned ADC inputs, in thumb-to-little-finger order, are A0, A1, A2, A3 and A6. The mapping leaves A4 and A5 available for I²C. Channel 0 carries the independent thumb rotation preset. The profile separates published values, approximate graph readings and model assumptions.

## Verification

The resource map test in [test_hand.py](../../software/tests/test_hand.py) checks all five name, PWM and ADC tuples plus the rotation channel. The mapping is a software configuration. It provides no evidence of a completed circuit.

```sh
python3 software/run.py --test-only
```

## Remaining work

Procurement, installed part dimensions, cost and electrical protection still require review.
