# Week 10 — M0 fixed-closure control

**Scheduled interval**  Dec 28, 2026 – Jan 3, 2027

**Scope**  Scheduled milestone with software evidence

## Research question

What command trajectory remains independent of normal contact readings?

## Implementation

M0 in [finger_controller.h](../../software/firmware/finger_controller.h) advances 10‰ per 20 ms tick. It reaches 600‰ at 1,180 ms because the first increment occurs at time zero. All digits share the interval from 1,400 ms inclusive to 11,400 ms exclusive. Release then subtracts up to 10‰ per tick.

## Verification

The fixed_closure test in [controller_test.cpp](../../software/tests/controller_test.cpp) compares free and high readings below the overload threshold. The [baseline summary](../../results/simulation/summary.csv) contains 100 M0 digit cycles with the same final command. The regression run checks all four v1 file digests.

```sh
python3 software/run.py --baseline-only
```

## Remaining work

The command reference is reproducible in software. Object placement, retention and physical operating limits remain open.
