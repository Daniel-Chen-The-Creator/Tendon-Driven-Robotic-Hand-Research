# Week 06 — Sensor response and filtering

**Scheduled interval**  Nov 30 – Dec 6, 2026

**Scope**  Software evidence available

## Research question

How does the simulation convert a contact-model load into a digital sample?

## Implementation

fsr_ohm in [model.py](../../software/sim/model.py) interpolates the approximate points in [profile.json](../../software/sim/profile.json) on log axes. adc_count applies the modeled divider, ten-bit quantization and deterministic jitter. For M2, [finger_controller.h](../../software/firmware/finger_controller.h) filters only after contact confirmation. The original ADC sample remains available for fault checks and analysis.

The [installed-sensor analysis](../../software/bench/calibrate.py) uses the [segment sheet](../bench/segments.csv) to compare loading, unloading, held-out and remounted sweeps. Run `python3 software/bench_tools.py demo bench-data/rehearsal` once in a fresh directory to generate synthetic traces, response plots and error summaries. The program leaves force conversion unapproved.

For the articulated model, [transients.py](../../software/transients.py) holds the 20 ms sensor clock constant and varies the mechanical step. Its [profile table](../../results/simulation/transients/profiles.csv) tracks six sampled peaks per configuration. The original 800-count raw overload limit applies before filtering.

## Verification

Seven of 120 unique pre-pull configurations changed overload status in at least one step comparison. On S5 with +1 mm offset, F425 moved from 800 to 799 counts in the finest pair. The [audit](../../software/tests/test_transients.py) checks mask ordering and rejects a short trace when a full release is expected. Run `python3 software/transients.py --audit` to verify the six resolutions.

[test_hand.py](../../software/tests/test_hand.py) checks monotonicity, the curve endpoints, the divider midpoint and ADC saturation. [test_m2.py](../../software/tests/test_m2.py) tests the filter and the deadband separately. The two signals can be compared in the raw and filtered columns of the disturbed log.

```sh
python3 software/run.py --test-only
```

## Remaining work

Installed-sensor calibration still needs loading, unloading, drift and remounting records. Report ADC counts until then.
