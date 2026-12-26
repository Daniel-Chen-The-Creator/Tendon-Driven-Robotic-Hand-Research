# Week 08 — Five-finger coordination

**Scheduled interval**  Dec 14 – Dec 20, 2026

**Scope**  Software evidence available

## Research question

Does one digit reaching contact alter a neighbouring digit’s command?

## Implementation

[device.cpp](../../software/sim/device.cpp) instantiates five controllers. [logger.py](../../software/host/logger.py) advances five independent finger models and one preset rotation axis. It stops the nominal run before moving any axis when a fault is present.

## Verification

[test_hand.py](../../software/tests/test_hand.py) stimulates each digit in isolation and verifies the other four keep approaching. A separate injected overload on the fifth channel checks that none of the six simulated axes advances. The [baseline summary](../../results/simulation/summary.csv) records each finger independently.

```sh
python3 software/run.py --test-only
```

## Remaining work

No mechanical assembly, tendon interference or shared-supply stability has been verified.
