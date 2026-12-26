"""Reconstruct synthetic contact geometry, predict M1/M2, then simulate paired placements."""

import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
from random import Random
from statistics import mean
import tempfile

from check_results import require, verify_baseline
from host.comparison import write_csv
from host.identify import displacement, estimate_contacts, estimate_steps, observations
from host.logger import COMPARISON_FIELDS, CYCLES, CYCLE_MS, device_process, record_cycle
from host.metrics import START, END, recovery, variation
from run import OUTPUT, build
from sim.experiment import CONDITIONS, DEADBAND, HOLD_MS, MODES, RELEASE_MS, TARGET
from sim.model import FINGERS, FIX, TICK_MS, Finger

SOURCE = OUTPUT / "comparison"
DEST = OUTPUT / "reconstruction"
DIGITS = tuple(ch["name"] for ch in FINGERS)
FRAMES = CYCLE_MS // TICK_MS
SEED = 40213
# Deliberate changes to modeled finger gaps in mm. These profiles have no physical identity.
SHAPES = ((-.30, -.25, -.28, -.16, -.12), (-.12, .05, -.15, .04, .12),
          (.08, .18, .12, .21, .05), (.29, .17, .27, .13, .31))


def schedule(contacts, seed=SEED):
    """Each synthetic placement is shared across all three modes and both conditions."""
    rng = Random(seed)
    stiffness = sorted(contacts[i, DIGITS[0]]["stiffness_n_per_mm"] for i in range(1, CYCLES + 1))
    centre = {d: mean(contacts[i, d]["gap_mm"] for i in range(1, CYCLES + 1)) for d in DIGITS}
    blocks = []
    for p, shape in enumerate(SHAPES):
        k = round(mean(stiffness[p*5:p*5+5]), 6)
        for repeat in range(1, 6):
            placement = rng.uniform(-.06, .06)
            gaps = {f"gap_{d}_mm": round(centre[d] + shift + placement + rng.uniform(-.03, .03), 6)
                    for d, shift in zip(DIGITS, shape)}
            for condition in CONDITIONS:
                blocks.append(dict(profile_id=f"V{p+1}", repeat=repeat, condition=condition,
                                   jitter_phase=5*p + repeat, stiffness_n_per_mm=k, **gaps))
    rows = []
    for block, spec in enumerate(sorted(blocks, key=lambda _: rng.random()), 1):
        for mode in sorted(MODES, key=lambda _: rng.random()):
            order = len(rows) + 1
            rows.append(dict(source="synthetic", trial_id=f"SIM-{order:03}", order=order,
                             block=block, mode=mode, **spec))
    return rows


class Cycle:
    """Capture the native adapter's output in its original per-finger schema."""
    def __init__(self):
        self.traces = {d: [] for d in DIGITS}

    def writerow(self, row):
        fields = dict(zip(COMPARISON_FIELDS, row))
        digit = fields["finger"]
        require(fields["t_ms"] == TICK_MS * len(self.traces[digit]), "cycle clock")
        self.traces[digit].append(fields)


def simulate(device, mode, condition, phase, contacts, steps):
    fingers = [Finger(ch, phase, contact=contacts[ch["name"]]) for ch in FINGERS]
    record = Cycle()
    with device_process(device, mode) as process:
        record_cycle(process, mode, record, 1, condition, fingers=fingers,
                     disturbance=lambda c, ms: displacement(steps, c, ms))
    for d, trace in record.traces.items():
        require(len(trace) == FRAMES and trace[-1]["state"] == "OPEN"
                and trace[-1]["command_permille"] == 0 and trace[-1]["travel_mm"] == 0
                and trace[-1]["thumb_rotation_deg"] <= .1 and trace[-1]["shaft_deg"] <= .1,
                f"Missing release for {d}")
        require(all(r["state"] == "HOLD" and r["fault"] == "NONE" for r in trace[START:END]),
                f"Incomplete HOLD for {d}")
    return record.traces


def sensor_columns(name):
    return [f"{name}_{d}" for d in DIGITS]


def record_samples(out, trial_id, traces):
    for frame in zip(*(traces[d] for d in DIGITS)):
        t = frame[0]["t_ms"]
        out.writerow(["synthetic", trial_id, t, frame[0]["gap_delta_mm"],
                      *[r["fsr_adc"] for r in frame], *[r["filtered_adc"] for r in frame],
                      *[r["command_permille"] for r in frame],
                      FIX["thumb_rotation_permille"] if t < RELEASE_MS else 0,
                      *[r["state"] for r in frame], *[r["fault"] for r in frame]])


def trial_metrics(spec, traces, steps):
    adcs = [[r["fsr_adc"] for r in trace] for trace in traces.values()]
    hold = [x for sig in adcs for x in sig[START:END]]
    errors = [abs(x - TARGET) for x in hold]
    delays = []
    if spec["condition"] == "disturbed":
        for seg in steps[1:]:
            delays.extend(recovery(sig, seg["start_ms"] // TICK_MS, seg["end_ms"] // TICK_MS)
                          for sig in adcs)
    motion = [variation([r["command_permille"] for r in trace[START:END]])
              for trace in traces.values()]
    keys = ("source", "trial_id", "block", "profile_id", "repeat", "mode", "condition")
    return dict(**{k: spec[k] for k in keys}, mae_adc=round(mean(errors), 4),
                in_band_pct=round(100 * sum(x <= DEADBAND for x in errors) / len(hold), 3),
                min_adc=min(hold), max_adc=max(hold), mean_variation_permille=round(mean(motion), 4),
                returns=sum(t is not None for t in delays) if delays else None,
                opportunities=len(delays), retention_success=None, displacement_mm=None,
                measured_force_n=None, video_file=None)


def interval_records(spec, traces, steps):
    """Keep every opportunity, including misses and instantaneous returns."""
    if spec["condition"] == "steady":
        return
    for d, trace in traces.items():
        adc = [r["fsr_adc"] for r in trace]
        for seg in steps[1:]:
            a, b = seg["start_ms"] // TICK_MS, seg["end_ms"] // TICK_MS
            longest = current = 0
            for value in adc[a:b]:
                current = current + 1 if abs(value - TARGET) <= DEADBAND else 0
                longest = max(current, longest)
            onset = recovery(adc, a, b)
            yield dict(source="synthetic", trial_id=spec["trial_id"], mode=spec["mode"], finger=d,
                       start_ms=seg["start_ms"], end_ms=seg["end_ms"], returned=int(onset is not None),
                       onset_ms=onset, longest_run_samples=longest, min_adc=min(adc[a:b]),
                       max_adc=max(adc[a:b]), tail_min_adc=min(adc[b-30:b]), tail_max_adc=max(adc[b-30:b]))


def virtual_study(device, out, contacts, steps):
    plan = schedule(contacts)
    write_csv(out / "schedule.csv", plan)
    rows, intervals = [], []
    with (out / "samples.csv").open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["source", "trial_id", "t_ms", "estimated_delta_mm",
                         *sensor_columns("raw_adc"), *sensor_columns("filtered_adc"),
                         *sensor_columns("command_permille"), "rotation_command_permille",
                         *sensor_columns("state"), *sensor_columns("fault")])
        for spec in plan:
            params = {d: (spec[f"gap_{d}_mm"], spec["stiffness_n_per_mm"]) for d in DIGITS}
            traces = simulate(device, spec["mode"], spec["condition"], spec["jitter_phase"], params, steps)
            record_samples(writer, spec["trial_id"], traces)
            rows.append(trial_metrics(spec, traces, steps))
            intervals.extend(interval_records(spec, traces, steps))
    write_csv(out / "trials.csv", rows)
    write_csv(out / "intervals.csv", intervals)
    stats = {}
    for condition in CONDITIONS:
        stats[condition] = {}
        for mode in MODES:
            group = [r for r in rows if r["condition"] == condition and r["mode"] == mode]
            require(len(group) == 20, "Unbalanced virtual experiment")
            stats[condition][mode] = dict(trials=len(group),
                mae_adc=round(mean(r["mae_adc"] for r in group), 4),
                in_band_pct=round(mean(r["in_band_pct"] for r in group), 3),
                mean_variation_permille=round(mean(r["mean_variation_permille"] for r in group), 3),
                min_adc=min(r["min_adc"] for r in group), max_adc=max(r["max_adc"] for r in group),
                returns=sum(r["returns"] or 0 for r in group) if condition == "disturbed" else None,
                opportunities=sum(r["opportunities"] for r in group))
    return stats


def predict(device, path, contacts, steps):
    """Finish all predictions before opening the other controllers' target signals."""
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["source", "condition", "mode", "cycle", "t_ms",
                         *sensor_columns("predicted_adc"), *sensor_columns("command_permille")])
        for condition in CONDITIONS:
            for mode in ("M1", "M2"):
                for scene in range(1, CYCLES + 1):
                    params = {d: (contacts[scene, d]["gap_mm"], contacts[scene, d]["stiffness_n_per_mm"])
                              for d in DIGITS}
                    traces = simulate(device, mode, condition, scene, params, steps)
                    for frame in zip(*(traces[d] for d in DIGITS)):
                        writer.writerow(["synthetic", condition, mode, scene, frame[0]["t_ms"],
                                         *[r["fsr_adc"] for r in frame],
                                         *[r["command_permille"] for r in frame]])


def evaluate(path, source, out):
    """Match predictions by condition, mode, scene, timestamp and finger."""
    stats, rows = {}, []
    with path.open(encoding="utf-8", newline="") as stream:
        predicted = csv.DictReader(stream)
        for condition in CONDITIONS:
            stats[condition] = {}
            with (source / f"{condition}.csv").open(encoding="utf-8", newline="") as actual:
                held_out = (r for r in csv.DictReader(actual) if r["mode"] != "M0")
                for mode in ("M1", "M2"):
                    absolute = squared = largest = changed = count = 0
                    for scene in range(1, CYCLES + 1):
                        errors = {d: [] for d in DIGITS}
                        mismatches = {d: 0 for d in DIGITS}
                        for i in range(FRAMES):
                            p = next(predicted)
                            t = i * TICK_MS
                            require((p["source"], p["condition"], p["mode"], int(p["cycle"]),
                                     int(p["t_ms"])) == ("synthetic", condition, mode, scene, t),
                                    "Misplaced prediction")
                            for d in DIGITS:
                                r = next(held_out)
                                require((r["source"], r["condition"], r["mode"], int(r["cycle"]),
                                         int(r["t_ms"]), r["finger"]) ==
                                        ("synthetic", condition, mode, scene, (scene-1)*CYCLE_MS + t, d),
                                        "Misplaced held-out sample")
                                if START <= i < END:
                                    err = int(p[f"predicted_adc_{d}"]) - int(r["fsr_adc"])
                                    errors[d].append(err)
                                    mismatches[d] += int(p[f"command_permille_{d}"]) != int(r["command_permille"])
                        for d, err in errors.items():
                            sse = sum(v*v for v in err)
                            l1 = sum(map(abs, err))
                            peak = max(map(abs, err))
                            rows.append(dict(source="synthetic", condition=condition, mode=mode,
                                             cycle=scene, finger=d, hold_samples=len(err),
                                             prediction_mae_adc=round(l1/len(err), 6),
                                             prediction_rmse_adc=round(math.sqrt(sse/len(err)), 6),
                                             peak_abs_error_adc=peak, different_commands=mismatches[d]))
                            absolute += l1
                            squared += sse
                            largest = max(largest, peak)
                            changed += mismatches[d]
                            count += len(err)
                    require(count == 50000, "Incomplete prediction group")
                    stats[condition][mode] = dict(hold_samples=count,
                        prediction_mae_adc=round(absolute/count, 6),
                        prediction_rmse_adc=round(math.sqrt(squared/count), 6),
                        peak_abs_error_adc=largest, different_commands=changed)
                require(next(held_out, None) is None, "Trailing reference records")
        require(next(predicted, None) is None, "Trailing predictions")
    write_csv(out / "validation.csv", rows)
    return stats


def compare_parameters(contacts, steps):
    """Ground truth is read only for evaluation after the new traces have been generated."""
    from sim.experiment import gap_delta
    gap_errors, k_errors = [], []
    for i in range(1, CYCLES+1):
        for ch in FINGERS:
            true = Finger(ch, i)
            fitted = contacts[i, ch["name"]]
            gap_errors.append(abs(true.gap - fitted["gap_mm"]))
            k_errors.append(abs(true.stiffness - fitted["stiffness_n_per_mm"]))
    timepoints = range(HOLD_MS, RELEASE_MS, TICK_MS)
    delta_errors = [abs(gap_delta("disturbed", ms) - displacement(steps, "disturbed", ms))
                    for ms in timepoints]
    actual = [t for t in timepoints if t > HOLD_MS and
              gap_delta("disturbed", t) != gap_delta("disturbed", t - TICK_MS)]
    return dict(gap_mae_mm=round(mean(gap_errors), 7), largest_gap_error_mm=round(max(gap_errors), 7),
                stiffness_mae_n_per_mm=round(mean(k_errors), 7),
                max_gap_step_error_mm=round(max(delta_errors), 6),
                all_edges_match=actual == [s["start_ms"] for s in steps[1:]])


def generate(device, source, out):
    ramps = observations(source / "steady.csv", DIGITS, CYCLES, CYCLE_MS, 0, HOLD_MS)
    held = observations(source / "disturbed.csv", DIGITS, CYCLES, CYCLE_MS, HOLD_MS, RELEASE_MS)
    contacts = estimate_contacts(ramps)
    steps = estimate_steps(held, contacts, HOLD_MS)
    write_csv(out / "contacts.csv", [dict(source="synthetic", cycle=i, finger=d, **v)
                                     for (i, d), v in contacts.items()])
    write_csv(out / "events.csv", steps)
    print("Estimated gap plateaus (mm):", [s["estimated_delta_mm"] for s in steps], flush=True)
    predict(device, out / "predictions.csv", contacts, steps)
    virtual = virtual_study(device, out, contacts, steps)
    validation = evaluate(out / "predictions.csv", source, out)
    estimation = compare_parameters(contacts, steps)
    inputs = {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
              for p in (source / "steady.csv", source / "disturbed.csv")}
    summary = dict(source="synthetic", fit_mode="M0", held_out_modes=["M1", "M2"],
                   input_sha256=inputs, seed=SEED, shape_offsets_mm=SHAPES,
                   placement_radius_mm=.06, digit_radius_mm=.03,
                   parameter_errors=estimation, prediction_errors=validation, virtual_trials=virtual)
    (out / "summary.json").write_text(json.dumps(summary, indent=2, allow_nan=False) + "\n",
                                      encoding="utf-8")
    for kind, result in validation.items():
        print(kind, "prediction MAE in ADC counts",
              {m: v["prediction_mae_adc"] for m, v in result.items()})
    print("120 synthetic trials, 78,000 frames. Physical outcomes unobserved.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="rebuild in isolation and compare every byte")
    parser.add_argument("--sanitize", action="store_true", help="use native ASan and UBSan")
    args = parser.parse_args()
    verify_baseline(OUTPUT)
    with tempfile.TemporaryDirectory(prefix="hand-inference-") as temp:
        device, out = Path(temp) / "device", Path(temp) / "results"
        out.mkdir()
        build("sim/device.cpp", device, args.sanitize)
        generate(device, SOURCE, out)
        if args.check:
            for file in out.iterdir():
                require((DEST / file.name).read_bytes() == file.read_bytes(),
                        f"Reconstruction differs for {file.name}")
            print("PASS: rebuilt all reconstruction outputs byte for byte")
        else:
            DEST.mkdir(exist_ok=True)
            for file in out.iterdir():
                (DEST / file.name).write_bytes(file.read_bytes())
            print("Saved:", DEST)


if __name__ == "__main__":
    main()
