# Week 15 — Acquisition workflow for the first balanced batch

**Scheduled interval**  Feb 1 – Feb 7, 2027

**Scope**  Scheduled milestone with software evidence

## Research question

Can the planned acquisition workflow preserve trial identity at every sample?

## Implementation

The recording stage in [reconstruct.py](../../software/reconstruct.py) writes one row per 20 ms frame with five raw signals, active filter outputs, six commands, states and fault codes. Each row carries a synthetic trial ID. The [schedule](../../results/simulation/reconstruction/schedule.csv) supplies its placement and controller.

The [future attempt ledger](../bench/design/attempts.csv) records the planned assignment, operator, configuration and digests of video and telemetry. The [analysis schema](../bench/design/telemetry-header.csv) requires synchronized commands and state in addition to five sensor readings. A passive F1 stream alone is insufficient.

## Verification

[check_reconstruction.py](../../software/check_reconstruction.py) matches each block and trial to its [sample rows](../../results/simulation/reconstruction/samples.csv). Every virtual run contains 650 frames. The first 20 complete blocks account for 60 virtual trials and 39,000 rows.

```sh
python3 software/check_reconstruction.py
```

## Remaining work

The first laboratory batch is pending. Record a calibration identifier, object ID, synchronized video and the outcome of every attempt, including aborts.
