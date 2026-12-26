"""Validate the paired design, recorded trajectories and derived M3 comparisons."""

from collections import defaultdict
import csv
import gzip
import io
from itertools import groupby
import json
from math import isfinite
from random import Random
from statistics import mean, median

from host.comparison import write_csv
from host.metrics import START, END
from host.refinement import records, require
from motion_study import COLUMNS, NOMINAL, SAVED, grid, design, identity
from sim.coupled import MODES
from sim.motion import MISSING, FIXED, Supervisor
from sim.uncertainty import FRAMES, sensor_seed


def validate(rows):
    cases = list(grid())
    require(len(rows) == len(cases) == 6400, "Wrong number of motion trials")
    matched = defaultdict(dict)
    for row, case in zip(rows, cases):
        protocol, block, load, p, arm = case
        require(row["trial"] == identity(case), "Missing, reordered or duplicate motion trial")
        expected = [
            protocol.name,
            str(p.seed),
            block.key,
            load,
            p.key,
            arm,
            str(sensor_seed(p, 7)) if arm not in MODES else "",
        ]
        require(
            [row[k] for k in ("protocol", "seed", "block", "load", "placement", "arm", "marker_seed")]
            == expected,
            "Trial label mismatch",
        )
        key = protocol.name, block.key, load, p.key
        matched[key][arm] = row
        check_row(row)
    for group in matched.values():
        m, f = group["M3"], group["F410"]
        require(
            m["eligible_ms"] == m["trigger_ms"] == f["eligible_ms"] and m["prefix"] == f["prefix"],
            "Untreated marker histories diverged at " + m["trial"],
        )
        if m["protocol"] == "blind":
            require(
                not m["trigger_ms"] and m["missing_ticks"] == m["risk_ticks"], "Response without marker"
            )
            require(all(m[k] == f[k] for k in m if k not in ("trial", "arm")), "Blind arm divergence")
    return matched


def check_row(r):
    ok, caught = int(r["within_5mm"]), int(r["caught"])
    require(
        ok in (0, 1)
        and caught in (0, 1)
        and ok == (not r["crossing_ms"])
        and caught == bool(r["catch_ms"])
        and ok + caught <= 1,
        "Event status mismatch",
    )
    z = float(r["max_drop_mm"])
    require(
        0 <= z <= 20 and (z <= 5.00001 if ok else z >= 5.0) and (not caught or z == 20),
        "Inconsistent maximum drop",
    )
    release = END * 20
    stop = float(r["catch_ms"]) if caught else release
    require(START * 20 < stop <= release, "Catch time outside unsupported interval")
    if r["crossing_ms"]:
        require(START * 20 <= float(r["crossing_ms"]) <= stop, "Invalid crossing order")
    for field in ("trigger_ms", "eligible_ms"):
        if r[field]:
            tick = int(r[field])
            require((START + 2) * 20 <= tick < stop and tick % 20 == 0, "Invalid trigger time")
    risk = int(r["risk_ticks"])
    require(
        1 <= risk <= END - START and abs(risk * 20 + START * 20 - stop) < 20.0001, "Inconsistent exposure"
    )
    active = int(r["active_ticks"])
    require(
        0 <= active <= risk
        and bool(active) == bool(r["trigger_ms"])
        and (not active or r["arm"] == "M3"),
        "Incorrect activity",
    )
    require(0 <= int(r["saturated_digit_ticks"]) <= 5 * risk, "Saturation outside observation period")
    require(
        (r["missing_ticks"] == "" if r["arm"] in MODES else 0 <= int(r["missing_ticks"]) <= risk),
        "Incorrect marker count",
    )
    for key in (
        "max_abs_tilt_deg",
        "max_pad_slip_mm",
        "peak_finger_normal_n",
        "pre_catch_total_n",
        "variation",
    ):
        require(isfinite(float(r[key])) and float(r[key]) >= 0, "Invalid outcome " + key)


def traces(out):
    with gzip.open(out / "traces.csv.gz", "rt", encoding="utf-8", newline="") as f:
        reader = csv.reader(f)
        require(tuple(next(reader)) == COLUMNS, "Unexpected trajectory schema")
        for name, values in groupby(reader, key=lambda r: r[0]):
            yield name, [tuple(map(int, r[1:])) for r in values]


def check_trace(row, frames):
    """Recover reported controller activity and loads from integer samples."""
    require(len(frames) == FRAMES, "Truncated trajectory")
    arm = row["arm"]
    sensor = arm not in MODES
    rng = Random(int(row["marker_seed"])) if sensor else None
    policy = Supervisor()
    previous = MISSING
    active = motion = 0
    catch = float(row["catch_ms"] or 1e9)
    trigger = None
    for i, frame in enumerate(frames):
        require(len(frame) == len(COLUMNS) - 1 and frame[0] == 20 * i, "Malformed trajectory frame")
        ms, pull, _, drop, _, caught, marker, target, on = frame[:9]
        require(pull == round(NOMINAL.pulse(ms, row["load"] == "pull") * 1000), "Pull timing")
        require(caught == int(ms >= catch) and (not caught or drop == 20000), "Catch sampling")
        require(drop <= round(float(row["max_drop_mm"]) * 1000) + 1, "Recorded drop exceeds peak")
        require(marker == (previous if i < END else MISSING), "Marker is not the preceding observation")
        if sensor:
            noisy = drop + rng.randint(-50, 50)
            previous = noisy if START <= i < END else MISSING
        ref = FIXED.get(arm, 400 if arm in ("M2P", "M2R") else 0)
        if arm == "M3":
            if i == END:
                policy = Supervisor()
            ref = policy.step(marker)
        require((target, on) == (ref, int(policy.active)), "Incorrect shared reference")
        require(min(frame[9:14]) >= 0 and all(0 <= v < 800 for v in frame[14:19]), "Invalid digit load")
        require(
            all(0 <= v <= 600 for v in frame[19:24]) and all(0 <= v <= 3 for v in frame[29:]),
            "Digit command or flag out of range",
        )
        if START <= i < END and not caught:
            active += on
            if on and trigger is None:
                trigger = ms
        if START < i < END:
            motion += sum(abs(x - y) for x, y in zip(frame[19:24], frames[i - 1][19:24]))
        if i >= END:
            require(
                all(c == max(last - 10, 0) for c, last in zip(frame[19:24], frames[i - 1][19:24])),
                "Nonmonotone release",
            )
    require(
        not any(frames[-1][19:24]) and active == int(row["active_ticks"]), "Activity or release mismatch"
    )
    require(str(trigger if trigger is not None else "") == row["trigger_ms"], "Incorrect trigger")
    require(motion / 5 == float(row["variation"]), "Command motion mismatch")


def check_traces(out, rows):
    expected = [r for r in rows if r["protocol"] == "primary" and r["placement"] in SAVED]
    stream = traces(out)
    for r in expected:
        name, frames = next(stream, ("", []))
        require(name == r["trial"], "Missing or reordered trajectory")
        check_trace(r, frames)
    require(next(stream, None) is None and len(expected) == 320, "Wrong number of retained trajectories")


def metrics(group):
    times = [int(r["trigger_ms"]) for r in group if r["trigger_ms"]]
    result = dict(
        n=len(group),
        within_5mm=sum(int(r["within_5mm"]) for r in group),
        caught=sum(int(r["caught"]) for r in group),
        triggered=len(times),
        median_trigger_ms=median(times) if times else None,
        crossed_before_pull=sum(
            int(bool(r["crossing_ms"]) and float(r["crossing_ms"]) < 3200) for r in group
        )
        if all(r["load"] == "pull" and r["protocol"] not in ("early", "late") for r in group)
        else None,
    )
    for key in ("max_drop_mm", "peak_finger_normal_n", "pre_catch_total_n", "variation"):
        result["mean_" + key] = round(mean(float(r[key]) for r in group), 5)
    return result


def compare(pairs):
    pairs = list(pairs)
    delta = [int(m["within_5mm"]) - int(c["within_5mm"]) for m, c in pairs]
    result = dict(
        n=len(delta),
        gained=delta.count(1),
        lost=delta.count(-1),
        unchanged=delta.count(0),
        net_pp=round(100 * mean(delta), 4),
        catches_prevented=sum(m["caught"] < c["caught"] for m, c in pairs),
        catches_added=sum(m["caught"] > c["caught"] for m, c in pairs),
    )
    for key in ("max_drop_mm", "peak_finger_normal_n", "pre_catch_total_n", "variation"):
        result["delta_" + key] = round(mean(float(m[key]) - float(c[key]) for m, c in pairs), 5)
    return result


def summarize(matched):
    groups = defaultdict(list)
    for (protocol, block, load, _), g in matched.items():
        groups[(protocol, "all", "all")].append(g)
        if protocol == "primary":
            for b, condition in [(block, load), (block, "all"), ("all", load)]:
                groups[(protocol, b, condition)].append(g)
        elif protocol != "fine":
            groups[(protocol, block, load)].append(g)
    summary, paired = [], []
    for (protocol, block, load), cases in groups.items():
        for arm in cases[0]:
            key = dict(protocol=protocol, block=block, load=load, arm=arm)
            summary.append(dict(**key, **metrics([g[arm] for g in cases])))
            if arm != "M3":
                paired.append(dict(**key, **compare((g["M3"], g[arm]) for g in cases)))
    return summary, paired


def stress_deltas(matched):
    pairs = defaultdict(list)
    for (protocol, block, load, placement), group in matched.items():
        if protocol in ("primary", "fine", "replication"):
            continue
        ref = matched["replication", block, load, placement]
        for arm, r in group.items():
            pairs[protocol, arm].append((r, ref[arm]))
    return [dict(protocol=p, arm=a, **compare(cases)) for (p, a), cases in pairs.items()]


def resolution(matched):
    rows = []
    for (protocol, block, load, place), fine in matched.items():
        if protocol != "fine":
            continue
        coarse = matched["primary", block, load, place]
        for arm, b in fine.items():
            a = coarse[arm]
            rows.append(
                dict(
                    primary=a["trial"],
                    fine=b["trial"],
                    within_changed=int(a["within_5mm"] != b["within_5mm"]),
                    caught_changed=int(a["caught"] != b["caught"]),
                    delta_drop_mm=round(float(b["max_drop_mm"]) - float(a["max_drop_mm"]), 5),
                    delta_peak_n=round(
                        float(b["peak_finger_normal_n"]) - float(a["peak_finger_normal_n"]), 5
                    ),
                )
            )
    return rows


def placement_ranges(matched):
    """Keep all ten blocks and both load histories together for each sampled placement."""
    values = defaultdict(lambda: defaultdict(list))
    for (protocol, _, _, place), g in matched.items():
        if protocol != "primary":
            continue
        for arm, control in g.items():
            if arm != "M3":
                values[arm][place].append(int(g["M3"]["within_5mm"]) - int(control["within_5mm"]))
    rows = []
    for arm, groups in values.items():
        profiles = defaultdict(list)
        for placement, differences in sorted(groups.items()):
            require(len(differences) == 20, "Unbalanced placement")
            profiles[placement.split("-")[0]].append(sum(differences))
        require(len(profiles) == 4 and all(len(v) == 5 for v in profiles.values()), "Incorrect strata")
        rng = Random(40223)
        draws = sorted(
            sum(rng.choice(positions) for positions in profiles.values() for _ in range(5)) / 4
            for _ in range(2000)
        )
        rows.append(
            dict(
                arm=arm,
                placements=20,
                resamples=2000,
                seed=40223,
                net_pp=sum(map(sum, groups.values())) / 4,
                lower_pp=draws[49],
                upper_pp=draws[1949],
            )
        )
    return rows


def write_or_check(out, filename, rows, write):
    if write:
        write_csv(out / filename, rows)
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
    require((out / filename).read_bytes() == stream.getvalue().encode("utf-8"), "Mismatch in " + filename)


def derive(out, write=False):
    require(
        json.loads((out / "design.json").read_text(encoding="utf-8")) == json.loads(json.dumps(design())),
        "Design mismatch",
    )
    rows = list(records(out / "trials.csv"))
    matched = validate(rows)
    check_traces(out, rows)
    summary, paired = summarize(matched)
    for filename, values in (
        ("summary.csv", summary),
        ("paired.csv", paired),
        ("challenges.csv", stress_deltas(matched)),
        ("resolution.csv", resolution(matched)),
        ("ranges.csv", placement_ranges(matched)),
    ):
        write_or_check(out, filename, values, write)
    print(
        f"PASS: {len(rows)} native-checked motion cycles, {len(matched)} matched groups, 320 recorded trajectories."
    )
