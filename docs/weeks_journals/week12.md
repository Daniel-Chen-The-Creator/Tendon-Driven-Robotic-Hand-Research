# Week 12 — M2 bounded contact maintenance

**Scheduled interval**  Jan 11 – Jan 17, 2027

**Scope**  Scheduled milestone with software evidence

## Research question

Can incremental feedback restore a fingertip signal after a gap change without persistent command motion?

## Implementation

M2 shares the M1 approach. In HOLD, [finger_controller.h](../../software/firmware/finger_controller.h) filters the ADC, applies a ±12-count deadband around 400 and limits each update to 3‰. The command remains within 70‰ of the contact command and within the absolute HOLD bounds. The [gain sweep](../../results/simulation/comparison/gains.csv) records all 14 candidate divisors.

## Verification

The [paired results](../../results/simulation/comparison/metrics.json) show mean absolute error of 14.30 counts for M2 and 52.99 for M1 under the specified gap steps. M2 entered the target band for ten consecutive samples in 400 of 400 intervals. At twice the disturbance amplitude, the Python sensitivity model met the criterion in 203 intervals. The [technical report](../reports/contact-control.pdf) describes the selection rule and its limitations.

```sh
python3 software/run.py
python3 software/check_results.py
```

## Remaining work

The same development grid was used for selection and comparison. Independent placements and physical measurements are still required before a retention study.
