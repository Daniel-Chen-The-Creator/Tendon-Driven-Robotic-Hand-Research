"""Validate, summarize and render paired synthetic trials without changing the v1 fixtures."""

import csv
import json
from pathlib import Path

from host import sweep
from host.logger import CYCLES, CYCLE_MS, FIELDS, record
from host.metrics import aggregate, paired_scenes, summarize
from host.replay import STATES
from host.validate import checked_cycles
from sim.experiment import (CONDITIONS, COUNTS_PER_STEP, DEADBAND, HOLD_MS, MODES,
                            PULSES, RATE, RELEASE_MS, TARGET, TRIM)
from sim.model import FIX, PROFILE, TICK_MS


def write_csv(path, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def panel(traces, summaries):
    def sample(row):
        point = [STATES.index(row["state"]), int(row["command_permille"]),
                 int(row["fsr_adc"]), float(row["shaft_deg"])]
        if row["filtered_adc"]:
            point.extend([int(row["filtered_adc"]), int(row["error_adc"]),
                          int(row["rate_limited"]), int(row["saturated"])])
        return point

    return dict(rotation=[float(row["thumb_rotation_deg"]) for row in traces[0]],
                digits=[[sample(row) for row in trace] for trace in traces],
                metrics=summaries)


def collect(directory, baseline, cycles):
    """Recheck every steady M0/M1 column against v1, not just the summary."""
    scenes = {name: [dict() for _ in range(cycles)] for name in CONDITIONS}
    summaries, stats = [], {}
    with baseline.open(encoding="utf-8", newline="") as base:
        original = csv.DictReader(base)
        for condition in CONDITIONS:
            stats[condition] = {}
            for mode, cycle, traces, items in checked_cycles(directory / f"{condition}.csv", condition):
                if condition == "steady" and mode != "M2":
                    for frame in zip(*traces):
                        for row in frame:
                            if {k: row[k] for k in FIELDS} != next(original, None):
                                raise ValueError("Undisturbed M0/M1 trace differs from the frozen baseline")
                rows = [summarize(trace, item, condition) for trace, item in zip(traces, items)]
                summaries.extend(rows)
                scene = scenes[condition][cycle - 1]
                scene[mode] = panel(traces, rows)
                if mode == "M2":
                    for m1, m2 in zip(scene["M1"]["metrics"], rows):
                        for field in ("contact_confirm_ms", "anchor_permille"):
                            if m1[field] != m2[field]:
                                raise ValueError(f"M1 and M2 disagree before feedback: {field}")
            for mode in MODES:
                subset = [r for r in summaries if r["mode"] == mode and r["condition"] == condition]
                if len(subset) != cycles * 5:
                    raise ValueError(f"Missing {condition} {mode} records")
                stats[condition][mode] = aggregate(subset)
        if next(original, None) is not None:
            raise ValueError("Extra baseline samples")
    return scenes, summaries, stats


def metadata(stats):
    return dict(source="synthetic", profile=PROFILE["id"], tick_ms=TICK_MS, duration_ms=CYCLE_MS,
                hold_ms=HOLD_MS, release_ms=RELEASE_MS, target=TARGET, deadband=DEADBAND,
                counts_per_step=COUNTS_PER_STEP, rate=RATE, trim=TRIM, pulses=PULSES,
                offsets=FIX["gap_offsets_mm"], stiffness=FIX["contact_n_per_mm_of_tendon"],
                stats=stats)


def write_replay(directory, scenes, meta):
    template = Path(__file__).with_name("comparison.html").read_text(encoding="utf-8")
    payload = json.dumps(dict(meta=meta, scenes=scenes), allow_nan=False, separators=(",", ":"))
    if template.count("__PAYLOAD__") != 1:
        raise ValueError("Missing or duplicated replay placeholder")
    html = template.replace("__PAYLOAD__", payload.replace("<", "\\u003c"))
    (directory / "replay.html").write_text(html, encoding="utf-8")


def compare(device, directory, baseline):
    directory.mkdir()
    for condition in CONDITIONS:
        print(f"Comparison: {condition} • three modes × {CYCLES} scenes × five fingers", flush=True)
        record(device, directory / f"{condition}.csv", condition)
    scenes, summaries, stats = collect(directory, baseline, CYCLES)
    meta = metadata(stats)
    gains = sweep.sweep(CYCLES)
    selected = next(row for row in gains if row["selected"])
    if any(selected[key] != value for key, value in stats["disturbed"]["M2"].items()):
        raise ValueError("Selected reference gain does not match C++ results")
    write_csv(directory / "gains.csv", gains)
    sensitivity = sweep.sensitivity(CYCLES)
    reference = [r for r in sensitivity if r["scale"] == 1.0]
    native = [r for r in summaries if r["condition"] == "disturbed" and r["mode"] == "M2"]
    if len(reference) != len(native) or any(
            row[key] != value for ref, row in zip(reference, native)
            for key, value in ref.items() if key != "scale"):
        raise ValueError("Unit-amplitude sensitivity sweep diverged from the C++ recordings")
    write_csv(directory / "sensitivity.csv", sensitivity)
    sweep.plot(gains, directory / "gains.svg")
    write_csv(directory / "summary.csv", summaries)
    write_csv(directory / "paired.csv", paired_scenes(summaries, CYCLES))
    (directory / "metrics.json").write_text(json.dumps(meta, indent=2, allow_nan=False) + "\n",
                                             encoding="utf-8")
    write_replay(directory, scenes, meta)
    print(f"PASS: {len(summaries)} synthetic digit cycles, timing, feedback, bounds and release")
    for mode, row in stats["disturbed"].items():
        print(f"  {mode}  HOLD MAE {row['mae_adc']:.2f} ADC   in band {row['in_band_pct']:.2f}%"
              f"   recoveries {row['recovered']}/{row['recovery_opportunities']}")
