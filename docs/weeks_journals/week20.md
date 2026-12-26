# Week 20 — Verification and research demonstration

**Scheduled interval**  Mar 8 – Mar 14, 2027

**Scope**  Scheduled milestone with software evidence

## Research question

Can a reader follow the signal, command and release on one time axis?

## Implementation

The [interactive replay](../../results/simulation/comparison/replay.html) contains the full comparison. Select scene 18 and the little finger, jump to the first gap step and compare ADC and closure commands. The [validation program](../../software/check_results.py) reads the embedded samples and compares them with the exported traces.

## Verification

In scene 18 the little finger’s M2 signal reaches 165 counts at 3.20 s. Immediately before the step the M2 command is 422‰ and the M1 command is 440‰. The [manuscript](../reports/contact-control.pdf) plots both signals and both commands. The test suite checks the final open state.

```sh
python3 software/run.py --test-only
python3 software/check_results.py
```

## Remaining work

The offline replay documents simulated behavior. A hardware demonstration and an external replication remain future deliverables.
