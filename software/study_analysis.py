"""Secondary paired contrasts and a tail analysis of the clean twofold disturbance."""

import argparse
from collections import Counter
from pathlib import Path
from statistics import mean, median
from tempfile import TemporaryDirectory

from check_studies import R, BOUNDARIES, MODES, NAMES, PLACEMENTS, blocks, onsets
from host.comparison import write_csv
from host.reach import envelope
from host.refinement import records, require
from host.study import verify_reference
from sim.model import pwm_delta


def paired():
    cases = {r["pair_id"]: r for r in records(R / "pairs.csv")}
    changes = list(records(R / "changed.csv"))
    subjects = list(records(R / "digits.csv"))
    times = {}
    for r in records(R / "intervals.csv"):
        if r["plant_onset_ms"]:
            k = r["pair_id"], r["finger"], r["start_ms"]
            times.setdefault(k, {})[r["mode"]] = int(r["plant_onset_ms"])
    for row in subjects + changes:
        pair = cases[row["pair_id"]]
        row.update(
            placement=pair["placement"],
            scale=pair["scale"],
            drift_adc=pair["drift_adc"],
            stress=pair["group"][-2:],
            pooled="all",
        )
    for field in ("pooled", "scale", "stress", "drift_adc", "placement"):
        for key in sorted({r[field] for r in subjects}):
            subset = [r for r in subjects if r[field] == key]
            counts = Counter(r["outcome"] for r in changes if r[field] == key)
            record = dict(
                source="synthetic",
                factor=field,
                value=key,
                intervals=2 * len(subset),
                gains=counts["gain"],
                losses=counts["loss"],
            )
            for mode in MODES:
                group = [r for r in subset if r["mode"] == mode]
                require(len(group) * 2 == len(subset), "Unbalanced pairs")
                for k in ("plant_returns", "observed_returns", "observed_only", "plant_only"):
                    record[mode + "_" + k] = sum(int(r[k]) for r in group)
                for k in ("plant_mae", "observed_mae", "plant_in_band_pct", "variation"):
                    record[mode + "_" + k] = round(mean(float(r[k]) for r in group), 5)
            delta = record["M2P_plant_returns"] - record["M2R_plant_returns"]
            require(delta == record["gains"] - record["losses"], "Inconsistent contrast")
            ids = {r["pair_id"] for r in subset}
            both = [v for k, v in times.items() if k[0] in ids and len(v) == 2]
            lag = [v["M2P"] - v["M2R"] for v in both]
            require(len(both) == record["M2R_plant_returns"] - record["losses"], "Onset pairing")
            yield dict(
                **record,
                net=delta,
                difference_pp=round(100 * delta / record["intervals"], 5),
                joint_returns=len(both),
                earlier=sum(v < 0 for v in lag),
                later=sum(v > 0 for v in lag),
                tied=lag.count(0),
                median_paired_lag_ms=median(lag),
            )


def longest(values):
    maximum = streak = 0
    for v in values:
        streak = streak + 1 if 388 <= v <= 412 else 0
        maximum = max(maximum, streak)
    return maximum


def twofold():
    placements = {r["placement"]: r for r in records(R / "placements.csv")}
    anchors = {(r["pair_id"], r["mode"], r["finger"]): int(r["anchor"]) for r in records(R / "digits.csv")}
    for (pair, mode), frame in blocks(R / "scale-200.csv.gz"):
        if not pair.startswith("U200-00-"):
            break
        location = placements[pair[8:]]
        for d in NAMES:
            y = list(map(int, frame["plant_" + d]))
            u = list(map(int, frame["closure_" + d]))
            anchor = anchors[pair, mode, d]
            for a, b, v in zip(BOUNDARIES, BOUNDARIES[1:], onsets(y)):
                gap = float(location["gap_" + d]) + float(frame["gap_mm"][a])
                low, high = envelope(gap, float(location["stiffness"]), anchor)
                tail = y[b - 30 : b]
                end = u[b - 30 : b]
                count = sum(388 <= x <= 412 for x in tail)
                yield dict(
                    source="synthetic",
                    pair_id=pair,
                    mode=mode,
                    finger=d,
                    start_ms=20 * a,
                    plant_onset_ms=v,
                    longest_samples=longest(y[a:b]),
                    anchor=anchor,
                    steady_low_adc=low,
                    steady_high_adc=high,
                    outside=int(low > 412 or high < 388),
                    command_min=min(end),
                    command_max=max(end),
                    distinct_pwm=len(set(map(pwm_delta, end))),
                    tail_low_adc=min(tail),
                    tail_high_adc=max(tail),
                    tail_in_band_samples=count,
                    at_relative_limit=int(all(abs(cmd - anchor) == 70 for cmd in end)),
                    tail_class="none" if not count else "continuous" if count == 30 else "intermittent",
                )


def run(check):
    verify_reference()
    summary = list(paired())
    tails = list(twofold())
    require(len(summary) == 44 and len(tails) == 800, "Analysis size")
    for m in MODES:
        misses = [r for r in tails if r["mode"] == m and r["plant_onset_ms"] is None]
        print(
            m,
            "missed",
            len(misses),
            dict(Counter(r["tail_class"] for r in misses)),
            "outside",
            sum(r["outside"] for r in misses),
        )
    values = [r["difference_pp"] for r in summary if r["factor"] == "placement"]
    require(len(values) == len(PLACEMENTS), "Missing placement")
    print(
        "Paired change in percentage points, min / median / max", min(values), median(values), max(values)
    )
    with TemporaryDirectory() as temp:
        for name, values in (("paired.csv", summary), ("twofold.csv", tails)):
            path = Path(temp) / name
            write_csv(path, values)
            if check:
                require(path.read_bytes() == (R / name).read_bytes(), "Mismatch in " + name)
            else:
                (R / name).write_bytes(path.read_bytes())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    run(parser.parse_args().check)
