# Week 07 — Single-finger state transitions

**Scheduled interval**  Dec 7 – Dec 13, 2026

**Scope**  Software evidence available

## Research question

Can a finger stop on persistent evidence and release from a latched fault?

## Implementation

[finger_controller.h](../../software/firmware/finger_controller.h) uses OPEN, APPROACH, CONTACT, HOLD, RELEASE and FAULT. M1 requires three scheduled readings at or above 300 ADC. A lower reading resets the counter. A clean reset after a fault requests release. It cannot resume the interrupted closure.

The [native gate tests](../../software/tests/controller_test.cpp) also exercise predictive history reset, raw overload, interlock release, timeout, rate violations, clock rollover and invalid endpoints. These checks establish software behavior only.

## Verification

The [travel-limit experiment](../reports/optimization.md#contact-at-the-travel-limit) exposed a 40 ms discrepancy at maximum closure. The [reference approach](../../software/sim/approach.py) now waits for all three permitted readings. All 32 threshold sequences agreed with the native controller across four modes in [the differential tests](../../software/tests/test_approach.py).

[controller_test.cpp](../../software/tests/controller_test.cpp) covers threshold chatter, twenty repeated contact cycles, timing rollover and the 100 ms watchdog boundary. The last permitted contact sample at the travel limit is tested in [test_hand.py](../../software/tests/test_hand.py).

```sh
python3 software/run.py --test-only
```

## Remaining work

Compare the state trace with a physical finger before interpreting a software transition as contact with an object.
