# Week 17 — Paired analysis of contact signals

**Scheduled interval**  Feb 15 – Feb 21, 2027

**Scope**  Scheduled milestone with software evidence

## Research question

How does a matched comparison change the interpretation of repeated sensor readings?

## Implementation

[metrics.py](../../software/host/metrics.py) computes an error for each finger during the common 10 s HOLD window. It averages the five digits in each scene before taking the M1 minus M2 difference. The [paired results](../../results/simulation/comparison/paired.csv) retain every scene.

## Verification

Under gap steps the 20 differences ranged from 26.74 to 51.40 counts with a median of 38.23. M1 had lower error in three steady scenes. The analysis distinguishes scene contrasts from 50,000 temporally dependent samples in each controller and condition.

```sh
python3 software/check_results.py
```

## Remaining work

Retention counts and Wilson intervals require observed binary outcomes. An interval of ten qualifying ADC samples cannot substitute for a physical trial outcome.
