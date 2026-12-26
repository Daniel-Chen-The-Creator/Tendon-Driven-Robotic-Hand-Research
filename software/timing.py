"""Test whether a clock alone reproduces the M3 reference ramp in the planar model."""

import argparse
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
import hashlib
from itertools import product
from statistics import mean

from host.comparison import write_csv
from host.metrics import START, END, variation
from host.refinement import DATA, records, require
from host.study import study, write_json
from motion_study import BLOCKS, LOADS, PRIMARY
from run import build
from sim.coupled import simulate
from sim.motion import MISSING, Marker, replay
from sim.uncertainty import FRAMES, geometries, sensor_seed

SEED = 40224
CLOCK_TICK = 73
CONDITIONS = ((PRIMARY, START), (SEED, START), (SEED, 80), (SEED, 100))
ARMS = ("F410", "CLOCK", "M3")


class Clock:
    """No observation, lift event or object property reaches the timed reference."""

    arm = "CLOCK"

    def __init__(self):
        self.history = []

    def sample(self, tick, _z):
        require(tick == len(self.history) and tick < FRAMES, "Nonconsecutive clock input")
        raised = CLOCK_TICK <= tick < END
        target = min(455, 410 + 12 * (tick - CLOCK_TICK + 1)) if raised else 410
        self.history.append((MISSING, target, int(raised)))
        return target


def grid():
    for seed, lift in CONDITIONS:
        yield from product((lift,), BLOCKS, LOADS, geometries(seed), ARMS)


def one(args):
    device, (lift, block, load, p, arm) = args
    control = Clock() if arm == "CLOCK" else Marker(arm, sensor_seed(p, 7))
    body, traces, contacts, frames = simulate(
        p, block, "M2P", load == "pull", observer=control, lift_tick=lift
    )
    replay(device, control, traces, contacts)
    require(all(v[3] == 0 for v in frames[: lift + 1]), "Premature movement")
    require(body.max_tilt < 15 and body.max_x < 10, "Outside contact envelope")
    at_risk = [sum(f[7:12]) for f in frames[lift:END] if not f[6]]
    before = [sum(f[7:12]) for f in frames[START:lift]]
    tick = next((i for i, (_, _, active) in enumerate(control.history) if active), None)
    pre = before[-1] if before else None
    # Finger command history and plant state are sufficient to detect exact replication.
    equality = hashlib.sha256(str((frames, traces)).encode("ascii")).hexdigest()
    return dict(
        seed=p.seed,
        lift_ms=lift * 20,
        block=block.key,
        load=load,
        placement=p.key,
        arm=arm,
        request_ms=tick * 20 if tick is not None else None,
        raised_before_lift=int(tick is not None and tick < lift),
        last_supported_total_n=round(pre, 5) if pre is not None else None,
        within_5mm=int(body.crossed_ms is None),
        crossing_ms=body.crossed_ms,
        max_drop_mm=round(body.max_drop, 5),
        caught=int(body.caught),
        catch_ms=body.caught_ms,
        peak_finger_normal_n=round(body.max_normal, 5),
        pre_catch_total_n=round(mean(at_risk), 5),
        variation=round(mean(variation([s[2] for s in t[START:END]]) for t in traces), 3),
        history=equality,
    )


def note():
    return dict(
        source="Synthetic planar challenge. No physical controller output.",
        calibration="The modal M3 trigger in seed 40222 set the clock. This is a post hoc control.",
        evaluation="New seed 40224, support removed at 1400, 1600 or 2000 ms.",
        arms=ARMS,
        clock_ms=CLOCK_TICK * 20,
        initial_adc=410,
        maximum_adc=455,
        rate_adc_per_tick=12,
        identical="All fields of 650 mechanical samples and five digit traces agree before rounding.",
        exposure="Finger normal loads are averaged during free observation up to the catch.",
        supported="Last sum of finger normal loads before a delayed lift, sampled at lift minus 20 ms.",
        pull="0.70 N at 3200 to 3400 ms in the pull condition. Fixed release at 11400 ms.",
        measurement="The marker observes the initial supported pose from 1400 ms in every condition.",
    )


def generate(device, out, workers):
    native = device.parent / "clock_device"
    build("sim/motion_device.cpp", native)
    rows = []
    with ProcessPoolExecutor(workers) as pool:
        for row in pool.map(one, ((native, x) for x in grid()), chunksize=3):
            rows.append(row)
            if len(rows) % 300 == 0:
                print(len(rows), "of 4800 cycles", row["seed"], row["lift_ms"], flush=True)
    write_csv(out / "trials.csv", rows)
    write_json(out / "design.json", note())


def validate(rows, prior):
    cases = list(grid())
    require(len(rows) == len(cases) == 4800, "Timing grid incomplete")
    matched = defaultdict(dict)
    original = {
        (r["block"], r["load"], r["placement"], r["arm"]): r
        for r in prior
        if r["protocol"] == "primary" and r["arm"] in ("M3", "F410")
    }
    require(len(original) == 800, "Missing original controls")
    for r, (lift, block, load, p, arm) in zip(rows, cases):
        expected = (str(p.seed), str(lift * 20), block.key, load, p.key, arm)
        require(
            tuple(r[k] for k in ("seed", "lift_ms", "block", "load", "placement", "arm")) == expected,
            "Mislabeled timing trial",
        )
        matched[expected[:-1]][arm] = r
        require(len(r["history"]) == 64 and 0 <= int(r["history"], 16) < 2**256, "Invalid trace digest")
        request = int(r["request_ms"]) if r["request_ms"] else None
        require(request is None or (request % 20 == 0 and request < END * 20), "Request outside cycle")
        if arm == "M3":
            require(request is None or request >= (lift + 3) * 20, "Marker anticipated motion")
        elif arm == "F410":
            require(request is None, "Reference changed unexpectedly")
        else:
            require(request == 1460, "Clock moved")
        require(
            r["raised_before_lift"] == str(int(arm == "CLOCK" and lift > 73)), "Incorrect preload timing"
        )
        require(bool(r["last_supported_total_n"]) == (lift > START), "Inconsistent supported sample")
        require(
            r["within_5mm"] == str(int(not r["crossing_ms"]))
            and r["caught"] == str(int(bool(r["catch_ms"]))),
            "Inconsistent timing score",
        )
        if r["catch_ms"]:
            require(
                lift * 20 < float(r["crossing_ms"]) < float(r["catch_ms"]) <= END * 20,
                "Bad event sequence",
            )
        if r["crossing_ms"]:
            require(lift * 20 < float(r["crossing_ms"]) < END * 20, "Crossing outside observation")
        if p.seed == PRIMARY and arm != "CLOCK":
            old = original[block.key, load, p.key, arm]
            for field in (
                "within_5mm",
                "caught",
                "crossing_ms",
                "max_drop_mm",
                "catch_ms",
                "peak_finger_normal_n",
                "pre_catch_total_n",
                "variation",
            ):
                require(r[field] == old[field], "Mismatch with archived primary grid in " + field)
            require(r["request_ms"] == old["trigger_ms"], "Trigger time changed")
    for g in matched.values():
        m = g["M3"]
        if m["request_ms"] == "1460":
            require(m["history"] == g["CLOCK"]["history"], "Same ramp produced different histories")
        if not m["request_ms"]:
            require(m["history"] == g["F410"]["history"], "Inactive M3 diverged")
        require(m["last_supported_total_n"] == g["F410"]["last_supported_total_n"], "Unexpected preload")
    return matched


def summarize(matched):
    groups = defaultdict(list)
    for (seed, lift, block, load, _), g in matched.items():
        for b, condition in (("all", "all"), ("all", load), (block, "all")):
            groups[seed, lift, b, condition].append(g)
    summary, contrasts = [], []
    for (seed, lift, block, load), cases in groups.items():
        key = dict(seed=seed, lift_ms=lift, block=block, load=load, n=len(cases))
        for arm in ARMS:
            rows = [g[arm] for g in cases]
            metrics = {}
            for field in (
                "max_drop_mm",
                "last_supported_total_n",
                "pre_catch_total_n",
                "peak_finger_normal_n",
                "variation",
            ):
                v = [float(r[field]) for r in rows if r[field]]
                metrics["mean_" + field] = round(mean(v), 5) if v else None
            summary.append(
                dict(
                    **key,
                    arm=arm,
                    within_5mm=sum(int(r["within_5mm"]) for r in rows),
                    caught=sum(int(r["caught"]) for r in rows),
                    raised=sum(bool(r["request_ms"]) for r in rows),
                    **metrics,
                )
            )
        for comparator in ("CLOCK", "F410"):
            pairs = [(g["M3"], g[comparator]) for g in cases]
            net = [int(m["within_5mm"]) - int(c["within_5mm"]) for m, c in pairs]
            contrasts.append(
                dict(
                    **key,
                    against=comparator,
                    gained=net.count(1),
                    lost=net.count(-1),
                    identical=sum(m["history"] == c["history"] for m, c in pairs),
                    delta_pre_catch_total_n=round(
                        mean(
                            float(m["pre_catch_total_n"]) - float(c["pre_catch_total_n"])
                            for m, c in pairs
                        ),
                        5,
                    ),
                    delta_max_drop_mm=round(
                        mean(float(m["max_drop_mm"]) - float(c["max_drop_mm"]) for m, c in pairs), 5
                    ),
                )
            )
    return summary, contrasts


def audit(out, write=False):
    import json
    from host.motion_analysis import write_or_check

    require(
        json.loads((out / "design.json").read_text(encoding="utf-8")) == json.loads(json.dumps(note())),
        "Timing protocol mismatch",
    )
    matched = validate(list(records(out / "trials.csv")), records(DATA / "motion/trials.csv"))
    summary, contrasts = summarize(matched)
    write_or_check(out, "summary.csv", summary, write)
    write_or_check(out, "paired.csv", contrasts, write)
    print("PASS: 4800 timing trials, 1600 matched triples, 800 original outcomes reproduced.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--audit", action="store_true")
    mode.add_argument("--check", action="store_true")
    parser.add_argument("--workers", type=int, default=1, choices=range(1, 17))
    args = parser.parse_args()
    if args.audit:
        audit(DATA / "timing")
        return
    with study("timing", args.check, False) as (device, out):
        generate(device, out, args.workers)
        audit(out, write=True)


if __name__ == "__main__":
    main()
