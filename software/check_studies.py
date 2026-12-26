"""Independently score the released traces and check paired designs and physical invariants."""

import argparse
import csv
import gzip
from itertools import groupby, product
import json
from math import isfinite
from random import Random
from statistics import mean, median

from host.refinement import DATA, NAMES, records, require
from host.study import verify_reference

R = DATA / "robustness"
M = DATA / "mechanics"
MODES = ("M2R", "M2P")
MODES_ALL = ("M0", "M1", *MODES)
SCALES = (100, 125, 150, 175, 200, 225)
CONDITIONS = ("steady", "pull")
ERRORS = (*product((0, 8), (0, -12, 12), (0, 40)), (16, 0, 0), (0, 0, 80))
PLACEMENTS = tuple(f"V{i}-{j}" for i in range(1, 5) for j in range(1, 6))
BOUNDARIES = (160, 260, 350, 450, 570)


def table(folder, name, size):
    values = list(records(folder / (name + ".csv")))
    require(
        len(values) == size and all(r["source"] == "synthetic" for r in values),
        name + " count or provenance",
    )
    return values


def indexed(folder, name, size, *fields):
    result = {tuple(r[f] for f in fields): r for r in table(folder, name, size)}
    require(len(result) == size, "Duplicate " + name)
    return result


def blocks(path):
    with gzip.open(path, "rt", newline="", encoding="ascii") as stream:
        reader = csv.reader(stream, strict=True)
        header = next(reader)
        require(len(header) == len(set(header)), "Repeated field")
        for key, rows in groupby(reader, lambda r: (r[1], r[2])):
            frames = list(rows)
            require(
                len(frames) == 650
                and all(
                    len(r) == len(header) and r[0] == "synthetic" and int(r[3]) == t * 20
                    for t, r in enumerate(frames)
                ),
                f"Invalid time series {key}",
            )
            yield key, dict(zip(header, zip(*frames)))


def compare(row, **expected):
    for k, v in expected.items():
        same = row[k] == "" if v is None else float(row[k]) == v
        require(
            same, f"{k} expected {v}, got {row[k]} in {row.get('pair_id', row.get('scenario', 'group'))}"
        )


def sensor(y, seed, error):
    amplitude, drift, lag = error
    rng = Random(seed)
    acquired = []
    for t, v in enumerate(y):
        x = v + rng.randint(-amplitude, amplitude) if amplitude else v
        x += round(max(0, min(t - 70, 500)) * drift / 500)
        acquired.append(min(1023, max(0, x)))
    return tuple(acquired[max(0, t - lag // 20)] for t in range(len(y)))


def command(z, u, f, flags, mode):
    require(
        min(z) >= 0 and max(z) < 800 and min(u) >= 0 and max(u) <= 600 and not u[-1],
        "Unsafe range or release",
    )
    require(all(u[i] == max(0, u[i - 1] - 10) for i in range(570, 650)), "Release steps")
    if mode == "M0":
        require(all(v == min((i + 1) * 10, 600) for i, v in enumerate(u[:570])), "Fixed closure changed")
        return
    # Independent of the simulator. Tick 62 is the third sample taken at 600.
    hit = next((i for i in range(2, 63) if min(z[i - 2 : i + 1]) >= 300), None)
    require(hit is not None, "Expected NO_CONTACT on tick 62")
    anchor = u[hit]
    require(anchor == min(600, hit * 10) and
            all(u[t] == min(600, 10 * (t + 1)) for t in range(hit)), "Approach")
    if mode == "M1":
        require(set(u[hit:570]) == {anchor}, "M1 contact stop")
        return
    require(
        f[hit] == z[hit]
        and flags[hit] == 0
        and set(f[:hit] + f[570:]) == {-1}
        and set(flags[:hit] + flags[570:]) == {0},
        "Feedback activation",
    )
    lo, hi = max(20, anchor - 70), min(600, anchor + 70)
    require(min(u[hit:570]) >= lo and max(u[hit:570]) <= hi, "Relative limit")
    q = z[hit] * 16
    for i in range(hit + 1, 570):
        q = (q + 16 * z[i] + 1) >> 1
        require(f[i] == (q + 8) >> 4, "Q4 filter")
        delta = u[i] - u[i - 1]
        require(abs(delta) <= 3, "Feedback rate exceeded")
        if mode == "M2P":
            error = 400 - f[i] - 2 * (u[i - 1] - u[max(hit, i - 5)])
            band, scale = 6, 10
        else:
            error = 400 - f[i]
            band, scale = 10, 12
        limit = abs(error) - band
        step = sum(limit > j * scale for j in range(3))
        proposed = u[i - 1] + (step if error > 0 else -step)
        expected = max(lo, min(hi, proposed))
        require(
            u[i] == expected and flags[i] == (int(limit > 3 * scale) | 2 * int(proposed != expected)),
            "Closure or limit flag",
        )
    return hit


def onsets(y):
    runs = bytes(388 <= v <= 412 for v in y)
    values = []
    for a, b in zip(BOUNDARIES, BOUNDARIES[1:]):
        start = runs.find(b"\x01" * 10, a, b)
        values.append(None if start < 0 else (start - a) * 20)
    return values


def motion(u):
    return sum(abs(u[i] - u[i - 1]) for i in range(71, 570))


def verify_history():
    earlier = {
        (r["pair_id"], r["finger"]): r
        for r in records(DATA / "refinement/digits.csv")
        if r["mode"] == "M2R"
    }
    historical = indexed(R, "historical", 1020, "pair_id", "mode", "finger")
    checked = 0
    for (pair, mode, d), row in historical.items():
        if mode == "M2R":
            prior = earlier[pair, d]
            for first, second in (
                ("plant_mae", "mae_adc"),
                ("contact_ms", "contact_ms"),
                ("anchor", "anchor_permille"),
                ("variation", "variation_permille"),
                ("rate_clips", "rate_limited_ticks"),
                ("travel_clips", "saturated_ticks"),
                ("plant_in_band_pct", "in_band_pct"),
            ):
                require(float(row[first]) == float(prior[second]), "Historical metric")
            for t in BOUNDARIES[:-1]:
                require(row[f"onset_{t * 20}_ms"] == prior[f"recovery_{t * 20}_ms"], "Historical return")
            checked += 1
    require(checked == 510, "M2R history coverage")
    for pair, d in (("SIM-058", "ring"), ("SIM-070", "middle")):
        for mode, expected in zip(MODES, (320, 360)):
            compare(historical[pair, mode, d], onset_3200_ms=expected)
    choices = table(R, "selection", 25)
    feasible = [
        r
        for r in choices
        if float(r["variation"]) <= float(choices[0]["variation"])
        and int(r["clean_returns"]) >= int(choices[0]["clean_returns"])
        and int(r["clean_tail_motion"]) == 0
    ]
    best = min(feasible, key=lambda r: (-int(r["returns"]), float(r["mae"])))
    require([r for r in choices if r["selected"] == "1"] == [best], "Screen selection")
    compare(best, half_width=6, divisor=10, history=4, gain=2)


def verify_robustness():
    verify_history()
    digits = indexed(R, "digits", 16800, "pair_id", "mode", "finger")
    windows = indexed(R, "intervals", 67200, "pair_id", "mode", "finger", "start_ms")
    pairs = indexed(R, "pairs", 1680, "pair_id")
    groups = indexed(R, "groups", 168, "group", "mode")
    locations = indexed(R, "placements", 20, "placement")
    reach = indexed(R, "reach", 168, "group", "mode")
    changes = []
    totals = {m: 0 for m in MODES}
    for scale in SCALES:
        file = f"scale-{scale}.csv.gz"
        it = blocks(R / file)
        for ix, err in enumerate(ERRORS):
            group = f"U{scale}-{ix:02d}"
            rows = {m: [] for m in MODES}
            starts = {m: [] for m in MODES}
            gains = losses = 0
            for j, placement in enumerate(PLACEMENTS, 1):
                pair = group + "-" + placement
                spec = pairs[pair,]
                require(
                    (spec["placement"], spec["file"], spec["group"]) == (placement, file, group),
                    "Pair metadata",
                )
                compare(spec, noise_adc=err[0], drift_adc=err[1], delay_ms=err[2], scale=scale / 100)
                scores = {}
                for mode in MODES:
                    key, frame = next(it)
                    require(key == (pair, mode), "Unmatched scenario")
                    for a, b, value in (
                        (0, 160, 0.0),
                        (160, 260, 0.6515),
                        (260, 350, 0.0),
                        (350, 450, -0.5494),
                        (450, 650, 0.0),
                    ):
                        require(
                            set(map(float, frame["gap_mm"][a:b])) == {round(value * scale / 100, 7)},
                            "Gap schedule",
                        )
                    for i, d in enumerate(NAMES):
                        y, z, u, f, flags = [
                            tuple(map(int, frame[k + "_" + d]))
                            for k in ("plant", "observed", "closure", "filtered", "flags")
                        ]
                        seed = 40215000 + 10 * j + i
                        require(
                            int(locations[placement,]["noise_seed_" + d]) == seed
                            and sensor(y, seed, err) == z,
                            "Noise stream or latency",
                        )
                        hit = command(z, u, f, flags, mode)
                        first, second = onsets(y), onsets(z)
                        scores[mode, d] = first
                        clips = []
                        for a, b, x, v in zip(BOUNDARIES, BOUNDARIES[1:], first, second):
                            clips.append(sum(bit >= 2 for bit in flags[a:b]))
                            row = windows[pair, mode, d, str(a * 20)]
                            compare(
                                row,
                                end_ms=b * 20,
                                plant_onset_ms=x,
                                observed_onset_ms=v,
                                travel_clips=clips[-1],
                            )
                            if x is not None:
                                starts[mode].append(x)
                        r = digits[pair, mode, d]
                        compare(
                            r,
                            contact_ms=hit * 20,
                            anchor=u[hit],
                            plant_mae=sum(abs(v - 400) for v in y[70:570]) / 500,
                            observed_mae=sum(abs(v - 400) for v in z[70:570]) / 500,
                            plant_in_band_pct=sum(388 <= v <= 412 for v in y[70:570]) / 5,
                            plant_returns=4 - first.count(None),
                            observed_returns=4 - second.count(None),
                            observed_only=sum(x is None and v is not None for x, v in zip(first, second)),
                            plant_only=sum(x is not None and v is None for x, v in zip(first, second)),
                            misses_with_clip=sum(x is None and n > 0 for x, n in zip(first, clips)),
                            variation=motion(u),
                            rate_clips=sum(v % 2 for v in flags[70:570]),
                            travel_clips=sum(v >= 2 for v in flags[70:570]),
                        )
                        rows[mode].append(r)
                for d in NAMES:
                    for t, x, y in zip(BOUNDARIES, scores["M2R", d], scores["M2P", d]):
                        if (x is None) != (y is None):
                            gains += x is None
                            losses += y is None
                            changes.append(
                                (
                                    pair,
                                    d,
                                    str(20 * t),
                                    "gain" if x is None else "loss",
                                    "" if x is None else str(x),
                                    "" if y is None else str(y),
                                )
                            )
            for mode in MODES:
                hits = len(starts[mode])
                totals[mode] += hits
                sums = {
                    k: sum(int(r[k]) for r in rows[mode])
                    for k in (
                        "observed_returns",
                        "observed_only",
                        "plant_only",
                        "misses_with_clip",
                        "rate_clips",
                        "travel_clips",
                    )
                }
                avg = {
                    k: round(mean(float(r[k]) for r in rows[mode]), 4)
                    for k in ("plant_mae", "observed_mae", "plant_in_band_pct", "variation")
                }
                compare(
                    groups[group, mode],
                    plant_returns=hits,
                    intervals=400,
                    finger_cycles=100,
                    m2p_gains=gains,
                    m2p_losses=losses,
                    median_onset_ms=median(starts[mode]) if hits else None,
                    **sums,
                    **avg,
                )
                compare(
                    reach[group, mode],
                    intervals=400,
                    missed=400 - hits,
                    missed_with_travel_clip=sums["misses_with_clip"],
                    passes_outside=0,
                )
        require(next(it, None) is None, "Trailing frames")
        print("Verified", file, flush=True)
    changed = table(R, "changed", len(changes))
    require(changes == [tuple(list(r.values())[1:]) for r in changed], "Paired changes")
    print("PASS: 10,920,000 digit samples,", totals, "returns per 33,600 intervals")


def structural(row):
    drop = float(row["max_drop_mm"])
    caught = bool(row["catch_ms"])
    crossed = bool(row["crossing_ms"])
    require(
        0 <= drop <= 20 and (drop <= 5) == (not crossed) and (drop == 20) == caught,
        "Peak displacement and crossing inconsistent",
    )
    if crossed:
        require(1400 <= float(row["crossing_ms"]) <= 11400, "Crossing outside free motion")
    if caught:
        require(crossed and float(row["crossing_ms"]) < float(row["catch_ms"]) <= 11400, "Invalid catch")
    require(0 <= float(row["max_friction_fraction"]) <= 1, "Traction utilization")
    compare(row, within_5mm=int(not crossed), caught=int(caught))


def verify_mechanical_trace(row, series, mu, interaction=False):
    def values(name):
        return tuple(map(float, series[name]))

    pads = [*NAMES, "palm_upper", "palm_lower"]
    caught = values("caught")
    drop = values("drop_mm")
    cap = float(row["max_drop_mm"]) + 0.000006
    require(
        set(caught) <= {0.0, 1.0} and list(caught) == sorted(caught) and caught[-1] == int(row["caught"]),
        "Non-absorbing catch",
    )
    require(max(drop) <= cap and not any(drop[:71]), "Excursion")
    if row["catch_ms"]:
        first = caught.index(1.0)
        require(
            first * 20 - 20.0001 <= float(row["catch_ms"]) <= first * 20 + 0.0001
            and min(drop[first:]) == 20,
            "Catch time",
        )
    for col in ("drop_mm", "x_mm", "tilt_deg", "speed_mm_s"):
        require(all(map(isfinite, values(col))), "Non-finite state")
    for k, bound in (("x_mm", "max_abs_x_mm"), ("tilt_deg", "max_abs_tilt_deg")):
        require(max(map(abs, values(k))) <= float(row[bound]) + 0.000006, "Pose outside recorded peak")
    for t, v in enumerate(values("pull_n")):
        require(
            v == (0.7 if row["condition"] == "pull" and 160 <= t < 170 else 0.0), "Wrong scheduled pulse"
        )
    active = []
    for name in pads:
        n, s, d = [values(k + "_" + name) for k in ("normal_n", "shear_n", "slip_mm")]
        require(all(v >= 0 and abs(w) <= mu * v + 0.000001 for v, w in zip(n, s)), "Coulomb bound")
        require(
            min(d) >= 0 and list(d) == sorted(d) and d[-1] <= float(row["max_pad_slip_mm"]) + 0.000006,
            "Cumulative slip",
        )
        require(
            all(v == w == 0.0 for i, (v, w) in enumerate(zip(n, s)) if caught[i] or i > 570),
            "Loaded after catch",
        )
        if name in NAMES:
            active.append(n)
    exposure = [sum(v) for v in zip(*active)][70:570]
    free = [n for i, n in enumerate(exposure, 70) if not caught[i]]
    compare(row, samples_before_catch=len(free))
    for name, seq in (("mean_total_normal_n", exposure), ("pre_catch_total_n", free)):
        require(abs(mean(seq) - float(row[name])) < 0.000009, "Contact load mismatch")
    all_y, all_z, effort = [], [], []
    for i, d in enumerate(NAMES):
        y, u, f, flags = [
            tuple(map(int, series[k + "_" + d])) for k in ("adc", "closure", "filtered", "flags")
        ]
        z = tuple(map(int, series["observed_" + d])) if interaction else y
        if interaction:
            seed = 40216000 + 10 * (1 + PLACEMENTS.index(row["placement"])) + i
            require(sensor(y, seed, ERRORS[int(row["stress"])]) == z, "Coupled sensor stream")
        command(z, u, f, flags, row["mode"])
        all_y.extend(y[70:570])
        all_z.extend(z[70:570])
        effort.append(motion(u))
    compare(
        row,
        adc_mae=sum(abs(v - 400) for v in all_y) / 2500,
        variation=mean(effort),
        in_band_pct=sum(388 <= v <= 412 for v in all_y) / 25,
    )
    if interaction:
        compare(row, observed_mae=sum(abs(v - 400) for v in all_z) / 2500)


def verify_mechanics():
    design = json.loads((M / "design.json").read_text())
    require(design["source"] == "synthetic" and design["placement_seed"] == 40216, "Mechanical metadata")
    coefficients = {obj["key"]: obj["mu"] for obj in design["objects"]}
    trials = indexed(M, "trials", 640, "scenario", "mode")
    groups = indexed(M, "groups", 32, "object", "condition", "mode")
    checks = indexed(M, "resolution", 640, "scenario", "mode")
    extra = indexed(M, "refined", design["quarter_ms_runs"], "scenario", "mode")
    source = blocks(M / "samples.csv.gz")
    for obj, condition, p, mode in product("ABCD", CONDITIONS, PLACEMENTS, MODES_ALL):
        key = (f"{obj}-{condition}-{p}", mode)
        actual, frames = next(source)
        require(actual == key, "Mechanical pairing")
        row = trials[key]
        require(
            (row["object"], row["condition"], row["placement"]) == (obj, condition, p), "Geometry mismatch"
        )
        structural(row)
        verify_mechanical_trace(row, frames, coefficients[obj])
        for r, large, small in (
            (checks[key], "coarse_drop_mm", "fine_drop_mm"),
            (extra.get(key), "quarter_drop_mm", "nominal_drop_mm"),
        ):
            if not r:
                continue
            a, b = float(r[large]), float(r[small])
            require(
                b == float(row["max_drop_mm"]) and abs(abs(a - b) - float(r["difference_mm"])) < 0.000012,
                "Step size check",
            )
            compare(r, outcome_changed=int((a > 5) != (b > 5)), catch_changed=int((a == 20) != (b == 20)))
        if abs(float(row["max_drop_mm"]) - 5) < 0.49999 or float(checks[key]["difference_mm"]) >= 0.100001:
            require(key in extra, "Missing refinement")
    require(next(source, None) is None, "Trailing mechanical frames")
    print("Verified 640 primary trajectories", flush=True)
    for (obj, condition, mode), summary in groups.items():
        cell = [trials[f"{obj}-{condition}-{p}", mode] for p in PLACEMENTS]
        compare(
            summary,
            trials=20,
            within_5mm=sum(int(r["within_5mm"]) for r in cell),
            caught=sum(int(r["caught"]) for r in cell),
            median_peak_drop_mm=round(median(float(r["max_drop_mm"]) for r in cell), 5),
            **{
                k: round(mean(float(r[k]) for r in cell), 5)
                for k in (
                    "peak_finger_normal_n",
                    "pre_catch_total_n",
                    "in_band_pct",
                    "adc_mae",
                    "variation",
                )
            },
        )
    grid = indexed(M, "sensitivity", 800, "mass_kg", "mu", "condition", "placement", "mode")
    for mass, mu, c, p, m in product(
        (0.08, 0.12, 0.16, 0.2, 0.24),
        (0.15, 0.225, 0.3, 0.375, 0.45),
        CONDITIONS,
        PLACEMENTS[2::5],
        MODES_ALL,
    ):
        row = grid[str(mass), str(mu), c, p, m]
        require(row["geometry"] == "B", "Geometry changed in sensitivity grid")
        structural(row)
    interaction = indexed(M, "interaction", 1120, "stress", "condition", "placement", "mode")
    combined = indexed(M, "interaction_groups", 56, "stress", "condition", "mode")
    source = blocks(M / "interaction_samples.csv.gz")
    for ix, c, m in product(range(len(ERRORS)), CONDITIONS, MODES):
        cell = []
        for p in PLACEMENTS:
            row = interaction[str(ix), c, p, m]
            structural(row)
            require(row["scenario"] == f"I{ix:02d}-B-{c}-{p}", "Interaction ID")
            cell.append(row)
            if ix:
                key, frames = next(source)
                require(key == (row["scenario"], m), "Interaction pairing")
                verify_mechanical_trace(row, frames, coefficients["B"], True)
            else:
                baseline = trials[f"B-{c}-{p}", m]
                require(
                    all(row[k] == v for k, v in baseline.items() if k != "scenario"),
                    "Clean replay mismatch",
                )
                compare(row, observed_mae=float(row["adc_mae"]))
        e = ERRORS[ix]
        compare(
            combined[str(ix), c, m],
            noise_adc=e[0],
            drift_adc=e[1],
            delay_ms=e[2],
            trials=20,
            within_5mm=sum(int(r["within_5mm"]) for r in cell),
            caught=sum(int(r["caught"]) for r in cell),
            **{
                k: round(mean(float(r[k]) for r in cell), 5)
                for k in ("max_drop_mm", "peak_finger_normal_n", "adc_mae", "observed_mae", "variation")
            },
        )
    require(next(source, None) is None, "Unexpected interaction trajectory")
    print("PASS: 640 motion trials, 800 sensitivity cases and 1,120 sensor interactions")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--only", choices=("robustness", "mechanics"))
    args = cli.parse_args()
    verify_reference()
    if args.only != "mechanics":
        verify_robustness()
    if args.only != "robustness":
        verify_mechanics()
