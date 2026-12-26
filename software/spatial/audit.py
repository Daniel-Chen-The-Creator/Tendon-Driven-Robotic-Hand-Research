"""Recover trial-level spatial outcomes from signed integer frame records and native replay."""

from collections import defaultdict
import csv
import gzip
from itertools import groupby
import json
from math import acos, degrees
from pathlib import Path
from statistics import mean
import subprocess
import tempfile

from host.metrics import START, END
from host.motion_analysis import write_or_check
from host.refinement import require
from run import build
from sim.motion import MISSING, Marker
from spatial.model import DIGITS, SHAPE, TENDON_RADIUS, Z0, xml
from spatial.schema import (
    BLOCKS,
    COLUMNS,
    FAULTS,
    FRAMES,
    STEPS,
    TRANSIENT,
    cases,
    design,
    identifier,
    marker_seed,
)

Z_UM = round(1e6 * Z0)
NORMAL, SHEAR, ADC, COMMAND, STATE, ERROR, FILTERED, FLAGS, EXCURSION, TENSION = (
    slice(j, j + 5) for j in range(29, 79, 5)
)


def stream(path, key="trial"):
    with gzip.open(path, "rt", encoding="utf-8", newline="") as f:
        rows = csv.reader(f)
        require(tuple(next(rows)) == (key, *COLUMNS), "Spatial frame columns changed")
        for name, values in groupby(rows, key=lambda r: r[0]):
            yield name, [tuple(map(int, row[1:])) for row in values]


def native_check(exe, arm, frames, *, transient=False):
    inputs, truth = [], []
    for tick, r in enumerate(frames):
        inputs.append(f"S1 {tick} {r[11]} " + " ".join(map(str, r[ADC])))
        values = [tick, r[12], r[13]]
        for digit in zip(r[STATE], r[ERROR], r[COMMAND], r[FILTERED], r[FLAGS]):
            values.extend(digit)
        truth.append(" ".join(map(str, values)))
    result = subprocess.run(
        [exe, arm, *(["--transient"] if transient else [])],
        input="\n".join(inputs) + "\n",
        capture_output=True,
        text=True,
        timeout=10,
    )
    require(result.returncode == (3 if any(frames[-1][ERROR]) else 0), "Spatial native status changed")
    require(result.stdout.splitlines() == truth, "Native spatial command mismatch")


def validate(case, frames, probe=None, *, transient=False):
    _, b, load, arm = case
    require(0 < len(frames) <= (TRANSIENT if transient else FRAMES), "Invalid spatial cycle length")
    marker = Marker("M3", 125 if probe else marker_seed(b)) if arm == "M3" else None
    largest_residual = 0.0
    for i, r in enumerate(frames):
        require(
            len(r) == len(COLUMNS) and r[:2] == (20 * i, int(i < START)),
            "Spatial timestamp or support change",
        )
        require(r[2] == (700 if load == "pull" and 160 <= i < 170 else 0), "Spatial load schedule")
        require(abs(sum(v * v for v in r[6:10]) - 10**12) < 2100000, "Nonunit quaternion")
        require(r[10] >= 0 and min(r[NORMAL]) >= 0 and min(r[SHEAR]) >= 0, "Negative contact magnitude")
        require(all(s <= b.mu * n + 2 for s, n in zip(r[SHEAR], r[NORMAL])), "Coulomb bound exceeded")
        require(
            all(-1 <= v <= 1023 for v in r[ADC]) and all(0 <= u <= 600 for u in r[COMMAND]),
            "Sensor or command",
        )
        require(all(0 <= v <= 36000 for v in r[TENSION]), "Tendon tension outside actuator range")
        for d, value in enumerate(r[EXCURSION]):
            angles = r[14 + 3 * d : 17 + 3 * d]
            expected = 1000 * SHAPE[d][4] * sum(q * radius for q, radius in zip(angles, TENDON_RADIUS))
            largest_residual = max(largest_residual, abs(value - expected))
        if marker:
            marker.sample(i, (Z_UM - r[5]) / 1000)
            require(marker.history[-1] == r[11:14], "Incorrect marker delay or reference")
        else:
            require(r[11] == MISSING, "Unplanned marker exposure")
        require(not any(r[ERROR]) or i == len(frames) - 1, "Cycle continued after a fault")
        require(all(0 <= v < len(FAULTS) for v in r[ERROR]), "Undefined fault")
        require(
            all((s == 5) == bool(err) for s, err in zip(r[STATE], r[ERROR])), "Inconsistent fault state"
        )
        if START <= i < END and not any(r[ERROR]):
            require(r[STATE] == (3,) * 5, "Incomplete HOLD state")
        if i and i < END and not any(r[ERROR]):
            limit = 3 if i >= START else 10
            require(
                all(abs(u - v) <= limit for u, v in zip(r[COMMAND], frames[i - 1][COMMAND])),
                "Spatial command rate",
            )
    require(
        any(frames[-1][ERROR])
        or (transient and len(frames) == TRANSIENT)
        or (len(frames) == FRAMES and not any(frames[-1][STATE]) and not any(frames[-1][COMMAND])),
        "Unreported truncation or incomplete release",
    )
    # One stale substep is the negative control. A valid snapshot has at most
    # 0.5 um of length rounding plus 0.5 mrad per joint times the three lever arms.
    if probe == "previous":
        require(largest_residual > 11, "Cached sample did not expose the synchronization error")
    else:
        require(largest_residual <= 11, "Inconsistent moment arms")
    return round(largest_residual, 4)


def score(case, frames):
    step, b, load, arm = case
    hold = frames[START:END]
    last = frames[-1]
    failed = [(DIGITS[i], FAULTS[e]) for i, e in enumerate(last[ERROR]) if e]
    ok = not failed
    peak = max([0, *[Z_UM - r[5] for r in hold]]) if hold else None
    cross = next((r[0] for r in hold if Z_UM - r[5] > 5000), None)
    palm = next((r[0] for r in hold if r[10] > 0), None)
    tilt = max((degrees(2 * acos(min(1, abs(r[6]) / 1e6))) for r in hold), default=None)
    joint = [q for r in frames for q in r[14:29]]
    return dict(
        trial=identifier(case),
        step_us=round(step * 1e6),
        block=b.key,
        offset_um=round(b.offset * 1e6),
        load=load,
        arm=arm,
        samples=len(frames),
        complete=int(ok),
        qualified=int(ok and cross is None),
        within_5mm=int(cross is None) if ok else None,
        first_crossing_ms=cross,
        first_palm_ms=palm,
        max_observed_drop_mm=peak / 1000 if peak is not None else None,
        max_rotation_deg=round(tilt, 4) if tilt is not None else None,
        peak_observed_digit_n=max((max(r[NORMAL]) for r in hold), default=0) / 1000 if hold else None,
        max_adc=max(max(r[ADC]) for r in frames),
        max_tension_n=max(max(r[TENSION]) for r in frames) / 1000,
        joint_overshoot_mrad=max(0, -30 - min(joint), max(joint) - 1400),
        trigger_ms=next((r[0] for r in hold if r[13]), None),
        fault_ms=last[0] if failed else None,
        failed_digits="|".join(x for x, _ in failed),
        faults="|".join(v for _, v in failed),
    )


def groups(rows):
    cells = defaultdict(list)
    for r in rows:
        for b, condition in (
            ("all", "all"),
            (r["block"], "all"),
            ("all", r["load"]),
            (r["block"], r["load"]),
        ):
            cells[r["step_us"], b, condition, r["arm"]].append(r)
    summary = []
    for (step, block, load, arm), group in cells.items():
        complete = [r for r in group if r["complete"]]

        def avg(k):
            return round(mean(r[k] for r in complete), 5) if complete else None

        summary.append(
            dict(
                step_us=step,
                block=block,
                load=load,
                arm=arm,
                n=len(group),
                complete=len(complete),
                qualified=sum(r["qualified"] for r in group),
                palm_observed=sum(r["first_palm_ms"] is not None for r in group),
                overloaded=sum("OVERLOAD" in r["faults"] for r in group),
                no_contact=sum("NO_CONTACT" in r["faults"] for r in group),
                sensor_error=sum("SENSOR" in r["faults"] for r in group),
                mean_completed_peak_mm=avg("max_observed_drop_mm"),
                mean_completed_peak_load_n=avg("peak_observed_digit_n"),
            )
        )
    return summary


def resolution(rows):
    lookup = {r["trial"]: r for r in rows}
    deltas = []
    for a in rows:
        if a["step_us"] != 500:
            continue
        b = lookup["250-" + a["trial"][4:]]
        valid = a["complete"] and b["complete"]
        deltas.append(
            dict(
                coarse=a["trial"],
                fine=b["trial"],
                both_complete=int(valid),
                changed_qualification=int(a["qualified"] != b["qualified"]),
                changed_fault=int(a["faults"] != b["faults"]),
                changed_palm=int((a["first_palm_ms"] is None) != (b["first_palm_ms"] is None))
                if valid
                else None,
                delta_drop_mm=round(b["max_observed_drop_mm"] - a["max_observed_drop_mm"], 4)
                if valid
                else None,
            )
        )
    return deltas


def derive(out, write=False):
    require(
        json.loads((out / "design.json").read_text(encoding="utf-8")) == json.loads(json.dumps(design())),
        "Spatial protocol changed",
    )
    require(
        (out / "fixture.xml").read_bytes() == xml(BLOCKS[1]).encode("utf-8"), "Changed reference geometry"
    )
    with tempfile.TemporaryDirectory(prefix="spatial-check-") as directory:
        native = Path(directory) / "spatial_device"
        build("spatial/bridge.cpp", native)
        diagnostic = []
        case = STEPS[0], BLOCKS[1], "pull", "M3"
        for phase, frames in stream(out / "sampling.csv.gz", "phase"):
            residual = validate(case, frames, probe=phase)
            native_check(native, "M3", frames)
            diagnostic.append(dict(phase=phase, excursion_residual_um=residual, **score(case, frames)))
        require(
            [s["phase"] for s in diagnostic] == ["previous", "current"], "Missing sensor timing control"
        )
        rows = []
        data = stream(out / "frames.csv.gz")
        for case in cases():
            name, frames = next(data, (None, None))
            require(name == identifier(case), "Missing spatial trial " + identifier(case))
            try:
                validate(case, frames)
                native_check(native, case[-1], frames)
            except ValueError as e:
                raise ValueError(f"{name} {e}") from e
            rows.append(score(case, frames))
        require(next(data, None) is None and len(rows) == 480, "Unplanned spatial trials")
    for filename, values in (
        ("sampling.csv", diagnostic),
        ("trials.csv", rows),
        ("summary.csv", groups(rows)),
        ("resolution.csv", resolution(rows)),
    ):
        write_or_check(out, filename, values, write)
    print(
        "PASS: 480 spatial trials, two sample phases and",
        sum(r["samples"] for r in rows),
        "native frames.",
    )
