# Week 13 — Contact model identification and pilot simulation

**Scheduled interval**  Jan 18 – Jan 24, 2027

**Scope**  Scheduled milestone with software evidence

## Research question

Can fixed-closure traces predict the behavior of the two feedback strategies?

## Implementation

[identify.py](../../software/host/identify.py) estimates five contact gaps and a shared stiffness from each M0 approach. It detects common changes during HOLD and fits their amplitudes. [reconstruct.py](../../software/reconstruct.py) then runs the native M1 and M2 controllers from open with these estimates.

The [bench rehearsal](../../software/bench/demo.py) supplies a synthetic five-channel test of the capture and calibration workflow. The [pilot requirements](../bench/study.md) identify the measurements still needed to choose the feedback implementation, the disturbance procedure and physical outcome criteria.

## Verification

The [detected steps](../../results/simulation/reconstruction/events.csv) were +0.6515 and −0.5494 mm. For the disturbed M2 traces, mean absolute prediction error was 0.243 ADC counts. The [per-finger errors](../../results/simulation/reconstruction/validation.csv) include two peaks of 36 counts. The reconstruction uses the same forward model and jitter sequence as the original study.

```sh
python3 software/reconstruct.py
python3 software/check_reconstruction.py
```

## Remaining work

A physical pilot still requires repeatable placement, synchronized video, measured trial duration, a record of drift and a rule for distinguishing failed trials from invalid recordings.
