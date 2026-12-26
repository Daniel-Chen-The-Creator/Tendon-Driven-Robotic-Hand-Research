# Week 05 — Host interface and recording

**Scheduled interval**  Nov 23 – Nov 29, 2026

**Scope**  Software evidence available

## Research question

Can the host reject incomplete messages and preserve sample identity?

## Implementation

[device.cpp](../../software/sim/device.cpp) receives one newline-terminated frame over a local pipe. [logger.py](../../software/host/logger.py) sends the timestamp, action and five readings. An exact echo associates each response with its request. Each record distinguishes the newly computed command from the shaft angle sampled before the update.

The passive [F1 logger](../../software/firmware/bench_logger/bench_logger.ino) and [reader](../../software/bench/capture.py) define a separate five-channel protocol for future bench work. The [transport tests](../../software/tests/test_bench.py) exercise a software terminal pair, truncated frames, bad checksums, resets, rollovers and changes to archived records. No physical device was used.

## Verification

[test_hand.py](../../software/tests/test_hand.py) exercises a truncated final request, invalid echoes, combined lines, timeouts, overlong replies and a stopped child. The baseline spans 260 simulated seconds per controller. The [original traces](../../results/simulation/traces.csv) contain 130,000 ordered digit samples across both modes.

```sh
python3 software/run.py --baseline-only
```

## Remaining work

The adapter has no serial transport. Physical acquisition still requires latency, disconnection and watchdog tests.
