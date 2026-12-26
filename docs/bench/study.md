# Prospective grasp-retention study

**Status** — No physical observations. The [design folder](design/) contains a proposed allocation and empty input sheets. Its configuration is pending. The software supports planning and analysis. A complete motion controller for the assembled hand, camera synchronization and instrument validation are still required.

## Primary comparison

After pilot approval, compare fixed closure (M0), independent contact stop (M1) and one selected feedback implementation. The [schedule](design/schedule.csv) uses seed 40217. Each of five repetitions contains all eight object–condition combinations in random order. Each combination forms a block with a new random permutation of the three controllers. The planned total is 40 blocks and 120 valid trials. The four TEST identifiers refer to future held-out specimens. No correspondence to synthetic blocks A–D is assumed.

The primary endpoint requires a continuous ten-second unsupported hold, no drop, no recorded fault, no excessive deformation and no displacement above the frozen limit. Failure on any criterion is a valid negative result. The analysis reports early termination, drops, deformation, fault and displacement separately. The simulated 5 mm threshold is only a diagnostic. The physical threshold, measurement uncertainty and deformation criterion remain open.

## Before formal trials

1. Complete [bench characterization](README.md), single-finger integration and the five-channel pilot on development objects. Check a controlled release, disconnect response, limits, telemetry, reference checks and video alignment. Choose the feedback implementation and settings on development objects alone.
2. Create a fresh local folder with `python3 software/bench_tools.py plan bench-data/formal`. If the feedback method fails the pilot, a prospective amendment may use `--two-methods` for 80 M0/M1 slots. Record that decision before collection. Never remove a method after viewing formal results.
3. Fill [objects.csv](design/objects.csv) with distinct specimen IDs, mass in grams, width and height in millimetres, surface and held-out status. Add measured geometry, estimated friction with uncertainty, compliance observations, mounting jig dimensions and reference images to the local protocol.
4. In [protocol.json](design/protocol.json), record `source` as `bench_input` only for an actual physical study. Use `synthetic` for software rehearsals. Record the hardware revision, 40-character firmware Git commit, configuration ID, calibration ID, pilot sign-off record, protocol ID, positive displacement limit in mm and the chosen feedback mode. A reduced design has an empty feedback mode.
5. Replace the pending [protocol text](design/protocol.md) with the approved measurement procedure. Define which video frame sets zero displacement, the coordinate system, scale uncertainty, synchronization marker, jig release, polarity, pull direction, force–time envelope, permitted deviations, stop criteria, deformation scoring, exclusion rules, replacements and responsibility for review. Document the independent calibration and control parameters. Record how to resolve unobservable outcomes.
6. If comparing predictions, set `predictions_included` to true. Before unblinding, provide one [prediction](design/predictions.csv) per scheduled slot in order. Record the model commit, peak predicted displacement and whether that value is at or below the same physical threshold. Use prospectively measured specimen properties and the same observation window and censoring rule. The generic block grid does not supply these predictions.
7. Run the following command while the attempts file is empty. The program writes a new SHA-256 manifest of the five prospective inputs. Archive the manifest with a dated, independently retained copy of the protocol, configuration, calibration and forecasts. Local checksums detect file changes relative to that copy. They cannot establish when a protocol was approved.

```sh
python3 software/bench_tools.py freeze bench-data/formal
```

## Recording a trial

Use [attempts.csv](design/attempts.csv) as an append-only ledger. Assign unique trial and video IDs before each attempt. Follow the frozen schedule for first attempts. A replacement keeps the same slot and identifies its immediate invalid predecessor. Keep every invalid record and all available evidence.

- Begin each session with zero and reference checks. Start video and data recording before placing the object. Confirm identity, alignment, visible scale and synchronization. Apply the same predeclared approach and limits to each strategy.
- Timestamp support removal, apply the specified disturbance in pull trials and preserve the continuous unsupported interval. End at the planned time or at the first terminal event. Enter the observed duration in milliseconds, peak downward travel in mm, binary drop and deformation indicators and the fault code. Use `NONE` for no fault. Review the full clip for earlier excursions.
- Preserve the full raw log separately. Supply the [analysis telemetry](design/telemetry-header.csv) from support removal with `elapsed_ms` starting at zero. Include five raw ADC channels, five filtered readings (−1 when inactive), six normalized commands, state and a latched fault code. Consecutive timestamps must increase by at most 25 ms. The series must cover the reported unsupported interval within one frame. This schema is distinct from the passive F1 stream. The bench logger alone cannot provide state, six commands or unsupported duration.
- The scoring window runs from zero through `unsupported_ms`, including both endpoints. Record the final unsupported sample before release. Every sample in the window must be HOLD with code NONE or FAULT with the first non-NONE code latched. The final in-window sample must fall within 25 ms of the endpoint. Subsequent frames are checked for structure, timing and ranges but do not contribute to the peak or outcome.
- A conflicting state, unreadable exclusion record or truncated row stops analysis for review. Preserve the original file and resolve the discrepancy before interpreting the ledger. A corrupted suffix cannot justify exclusion of an earlier fault. See the [evidence checks](../reports/optimization.md#trial-evidence).
- Reference telemetry and video by relative paths inside the study directory. Record their full SHA-256 digests, for example with `shasum -a 256 FILE`. A valid trial requires both. The analyzer checks identifiers, digests, time coverage, ranges and fault agreement. It does not decode video or verify operator scoring.
- Acceptable invalid reasons are `video_missing`, `telemetry_missing`, `sync_failure`, `fixture_error` and `disturbance_error`. They describe predeclared recording or protocol failures. A known drop, deformation, fault or limit crossing must remain visible as a failure. If a failure lacks sufficient evidence for automated scoring, retain it in the ledger and resolve the discrepancy explicitly before inference.
- Repeat checks at the end of each session. Record temperature, power anomalies, wear, changes to the contact stack and deviations. Changes to frozen inputs require a documented protocol amendment and separate analysis.

## Analysis

```sh
python3 software/bench_tools.py analyze bench-data/formal bench-data/analysis-01
```

The [trial analyzer](../../software/bench/trials.py) rejects configuration mismatches, duplicate evidence, assignment changes, incorrect replacement links and attempts to replace valid failures. It creates a new output directory.

| Output | Use |
|---|---|
| `slots.csv` | Each planned trial with latest attempt, invalid count, outcome components and peak ADC when valid. With forecasts, it adds measured minus predicted peak travel and threshold agreement. |
| `groups.csv` | Planned and valid counts, missing slots, pending replacements, invalid attempts, successes, proportions and two-sided 95% Wilson limits by object, condition and method. Empty cells retain blank estimates. |
| `audit.json` | Study source, totals and input ledger and freeze hashes. |

Report the denominator and exclusion history for every cell. The statistical unit is the trial. Repeated placements of one specimen constrain generalization to other objects. A five-trial cell with five successes still has a lower 95% Wilson limit of about 0.566. See the [NIST proportion interval reference](https://www.itl.nist.gov/div898/software/dataplot/refman1/auxillar/propconf.htm).

With frozen predictions, report each signed peak-displacement residual, cell mean absolute error and agreement on the displacement rule. Keep the composite physical success outcome separate. Record any censoring by a catch tray and compare peaks only under a shared rule. Restrict interpretation to the tested specimens and conditions.
