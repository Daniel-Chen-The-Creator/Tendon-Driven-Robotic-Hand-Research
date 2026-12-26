"""Read-only audit of virtual trial pairing, samples, outcomes and prediction errors."""

import csv
import hashlib
import json
from itertools import groupby
from statistics import mean
from pathlib import Path
import tempfile

from check_results import require
from host.identify import displacement
from host.validate import reference_update
from reconstruct import (DEST, DIGITS, END, FRAMES, SOURCE, START, evaluate,
                         interval_records, trial_metrics)
from sim.experiment import CONDITIONS, MODES, RELEASE_MS
from sim.model import FINGERS, FIX, TICK_MS, Finger


def read(path):
    with path.open(encoding="utf-8", newline="") as f:
        yield from csv.DictReader(f)


def stringify(row):
    return {k: str(v) if v is not None else "" for k, v in row.items()}


def check_samples(spec, rows, steps):
    """Advance each digit again from the recorded placement, independently of the adapter."""
    mode, ident = spec["mode"], spec["trial_id"]
    require(len(rows) == FRAMES, f"Frame count {ident}")
    for i, r in enumerate(rows):
        ms = i * TICK_MS
        require(r["source"] == "synthetic" and int(r["t_ms"]) == ms and
                float(r["estimated_delta_mm"]) == displacement(steps, spec["condition"], ms)
                and int(r["rotation_command_permille"]) ==
                (FIX["thumb_rotation_permille"] if ms < RELEASE_MS else 0), f"{ident} at {ms}")
    traces = {}
    for channel in FINGERS:
        d = channel["name"]
        plant = Finger(channel, int(spec["jitter_phase"]),
                       contact=(float(spec[f"gap_{d}_mm"]), float(spec["stiffness_n_per_mm"])))
        traces[d] = []
        command = streak = q4 = 0
        anchor = None
        for i, r in enumerate(rows):
            adc, load, _, _ = plant.read(i * TICK_MS, float(r["estimated_delta_mm"]))
            expected_filter = ""
            if i >= END:
                command = max(0, command-10)
                state = "RELEASE" if command else "OPEN"
            elif mode == "M0":
                command = min(600, command+10)
                state = "HOLD" if command == 600 else "APPROACH"
            elif anchor is None:
                streak = streak + 1 if adc >= 300 else 0
                if streak == 3:
                    state, anchor, q4 = "CONTACT", command, 16*adc
                    if mode == "M2":
                        expected_filter = str(adc)
                else:
                    state, command = "APPROACH", min(600, command+10)
            else:
                state = "HOLD"
                if mode == "M2":
                    q4, command, diag = reference_update(q4, adc, command, anchor)
                    expected_filter = str(diag[0])
            require((int(r["raw_adc_"+d]), r["filtered_adc_"+d], int(r["command_permille_"+d]),
                     r["state_"+d], r["fault_"+d]) == (adc, expected_filter, command, state, "NONE")
                    and 0 <= adc < 800 and (not START <= i < END or state == "HOLD"),
                    f"{ident}, {d}, frame {i}")
            traces[d].append(dict(fsr_adc=adc, command_permille=command))
            plant.servo.advance(command, load)
        require(state == "OPEN" and command == 0, f"Release for {d}")
    return traces


def audit(folder=DEST, inputs=SOURCE):
    meta = json.loads((folder / "summary.json").read_text(encoding="utf-8"))
    require(meta["source"] == "synthetic" and meta["fit_mode"] == "M0"
            and meta["held_out_modes"] == ["M1", "M2"], "Data provenance")
    for name in ("steady.csv", "disturbed.csv"):
        require(hashlib.sha256((inputs / name).read_bytes()).hexdigest() == meta["input_sha256"][name],
                f"Changed input {name}")
    with tempfile.TemporaryDirectory() as temp:
        out = Path(temp)
        errors = evaluate(folder / "predictions.csv", inputs, out)
        require(errors == meta["prediction_errors"] and
                (folder / "validation.csv").read_bytes() == (out / "validation.csv").read_bytes(),
                "Prediction errors")
    print("PASS: 200,000 held-out M1/M2 HOLD samples and 400 prediction summaries")
    steps = [dict(start_ms=int(r["start_ms"]), end_ms=int(r["end_ms"]),
                  estimated_delta_mm=float(r["estimated_delta_mm"])) for r in read(folder / "events.csv")]
    plan = list(read(folder / "schedule.csv"))
    trials = list(read(folder / "trials.csv"))
    require(len(plan) == len(trials) == 120 and len(steps) == 5, "Experiment dimensions")
    groups = groupby(read(folder / "samples.csv"), lambda r: r["trial_id"])
    intervals = []
    for order, (spec, result) in enumerate(zip(plan, trials), 1):
        ident, samples = next(groups)
        require(ident == spec["trial_id"] == f"SIM-{order:03}" and int(spec["order"]) == order
                and int(spec["block"]) == (order-1)//3+1 and spec["source"] == "synthetic",
                "Unmatched schedule entry")
        traces = check_samples(spec, list(samples), steps)
        require(result == stringify(trial_metrics(spec, traces, steps)), f"Trial summary {ident}")
        intervals.extend(map(stringify, interval_records(spec, traces, steps)))
    require(next(groups, None) is None and len(intervals) == 1200
            and intervals == list(read(folder / "intervals.csv")), "Interval counts or outcomes")
    for order in range(0, 120, 3):
        block = plan[order:order+3]
        require({r["mode"] for r in block} == set(MODES) and
                len({(r["profile_id"], r["condition"], r["repeat"]) for r in block}) == 1, "Block")
    for profile in ("V1", "V2", "V3", "V4"):
        for repeat in range(1, 6):
            placement = [r for r in plan if r["profile_id"] == profile and int(r["repeat"]) == repeat]
            require(len(placement) == 6 and {r["condition"] for r in placement} == set(CONDITIONS)
                    and all(len({r[k] for r in placement}) == 1 for k in
                            ["jitter_phase", "stiffness_n_per_mm", *(f"gap_{d}_mm" for d in DIGITS)]),
                    "Unpaired placement")
    for condition in CONDITIONS:
        for mode in MODES:
            rows = [r for r in trials if r["condition"] == condition and r["mode"] == mode]
            group = meta["virtual_trials"][condition][mode]
            require(len(rows) == group["trials"] == 20 and
                    min(int(r["min_adc"]) for r in rows) == group["min_adc"] and
                    max(int(r["max_adc"]) for r in rows) == group["max_adc"] and
                    sum(int(r["returns"] or 0) for r in rows) == (group["returns"] or 0) and
                    sum(int(r["opportunities"]) for r in rows) == group["opportunities"], "Trial ranges")
            for k, decimals in (("mae_adc", 4), ("in_band_pct", 3), ("mean_variation_permille", 3)):
                require(round(mean(float(r[k]) for r in rows), decimals) == group[k], k)
    print("PASS: 40 randomized blocks, 120 synthetic trials, 78,000 frames and 1,200 intervals")
    print("PASS: all six command channels, five raw signals, M2 filtering and release")
    print("PASS: retention, physical displacement, measured force and video fields remain empty")


if __name__ == "__main__":
    audit()
