# Week 12 — M2 bounded contact maintenance

**Scheduled interval**  Jan 11 – Jan 17, 2027

**Scope**  Scheduled milestone with software evidence

## Research question

Can incremental feedback restore a fingertip signal after a gap change without persistent command motion?

## Implementation

M2 shares the M1 approach. In HOLD, [finger_controller.h](../../software/firmware/finger_controller.h) filters the ADC, applies a ±12-count deadband around 400 and limits each update to 3‰. The command remains within 70‰ of the contact command and within the absolute HOLD bounds. The [gain sweep](../../results/simulation/comparison/gains.csv) records all 14 candidate divisors.

The separate M2R mode gives each new reading half the filter weight, with a ±10-count internal deadband and a divisor of 12. [refinement.py](../../software/host/refinement.py) compares 30 settings. The return criterion remains ten consecutive raw readings in 388–412. Both feedback modes share the rate and travel limits.

The [M2P study](../../software/robustness.py) tests a separate predictive update based on the last four applied command changes. The [screening table](../../results/simulation/robustness/selection.csv) preserves all 25 candidates. Feedback magnitude, command history and deadband differ from M2R. The scoring band and rate and travel limits are unchanged.

The [M3 extension](../../software/sim/motion.py) supplies five M2P loops with one bounded reference. A delayed marker observation must reach 0.50 mm twice in succession. The reference rises by at most 12 counts per update and returns toward 410 after three consecutive missing readings. The original fixed-reference modes retain their published behavior.

## Verification

The [displacement tests](../../software/tests/test_motion.py) replay a complete cycle for each of the three fixed references and M3 through an independent native implementation. With the marker absent throughout, M3 reproduces the 410-count arm sample for sample. The [methods note](../reports/optimization.md#shared-displacement-feedback) defines the signal and the limits of the comparison.

The [paired results](../../results/simulation/comparison/metrics.json) show mean absolute error of 14.30 counts for M2 and 52.99 for M1 under the specified gap steps. M2 entered the target band for ten consecutive samples in 400 of 400 intervals. At twice the disturbance amplitude, the Python sensitivity model met the criterion in 203 intervals. The [technical report](../reports/contact-control.pdf) describes the selection rule and its limitations.

On the same disturbed grid M2R retained 400 returns and reduced mean error to 11.23 counts. [Native tests](../../software/tests/controller_test.cpp) check both directions of correction, exact rate thresholds, jitter, saturation, immediate raw faults and release.

```sh
python3 software/run.py
python3 software/check_results.py
python3 software/check_refinement.py
```

## Remaining work

The [separate placement study](week18.md) checks sensitivity to new simulated geometry. A retention study still requires physical measurements.
