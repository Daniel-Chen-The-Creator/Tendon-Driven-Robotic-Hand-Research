# Week 09 — Five-channel acquisition and validation

**Scheduled interval**  Dec 21 – Dec 27, 2026

**Scope**  Software evidence available

## Research question

Can a missing or misplaced sample be detected across complete trials?

## Implementation

[validate.py](../../software/host/validate.py) checks the scene, global time, finger, PWM channel and ADC pin before accepting a sample. It reconstructs the modeled telemetry from the validated commands and checks the rotation channel separately. Adjacent scene clocks differ by 13,000 ms.

The [passive acquisition program](../../software/firmware/bench_logger/bench_logger.ino) scans A0, A1, A2, A3 and A6. In the host CSV `sample_index` records the row number and `index` records the finger. The [reader](../../software/bench/capture.py) verifies each decoded frame against the saved bytes and rejects incomplete captures.

## Verification

Each 20 ms frame contains five readings. The export audit compares the replay with 390,000 readings in six controller-condition groups. [test_hand.py](../../software/tests/test_hand.py) and [test_m2.py](../../software/tests/test_m2.py) include missing rows, invalid condition labels, implausible motion and incorrect feedback fields.

```sh
python3 software/check_results.py
```

## Remaining work

Model consistency cannot detect real electrical cross-talk. Timestamp skew and installed-channel identity still need measurement.
