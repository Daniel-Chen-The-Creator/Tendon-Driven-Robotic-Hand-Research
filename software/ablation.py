"""Paired 2 x 2 contact study with independent native replay of every five-digit cycle."""

import argparse
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
import csv
import gzip
from itertools import product
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory

from host.comparison import write_csv
from host.metrics import START, END, variation
from host.refinement import DATA, NAMES, require, records
from host.study import gzip_table, native_check, study, write_json
from sim.uncertainty import ORIGINAL, PREDICT, STRESSES, SCALES, delays, geometries, rollout
from verify import ROOT, MANIFESTS, provenance

SEEDS = (40215, 40218, 40219)
ARMS = {
    "M2R": ORIGINAL,
    "R_HISTORY": (*ORIGINAL[:2], *PREDICT[2:]),
    "P_PLAIN": (*PREDICT[:3], 0),
    "M2P": PREDICT,
}
CELLS = ("all", "-12", "0", "12")
PAIRS = (("M2R", "R_HISTORY"), ("P_PLAIN", "M2P"), ("M2R", "P_PLAIN"), ("M2R", "M2P"))
ROWS = (
    "source",
    "seed",
    "pair_id",
    "finger",
    "arm",
    "model_mask",
    "delivered_mask",
    "tail_mask",
    "variation",
    "abs_error_sum",
)
DEST = DATA / "ablation"
STOPS = (260, 350, 450, 570)
PLACEMENTS = tuple(f"V{m}-{i}" for m in range(1, 5) for i in range(1, 6))
POPCOUNT = tuple(bin(x).count("1") for x in range(16))


def mask(hits):
    return sum(1 << j for j, event in enumerate(hits) if event)


def outcomes(trace):
    y, z, u, _, _ = zip(*trace)
    model = mask(value is not None for value in delays(y))
    delivered = mask(value is not None for value in delays(z))
    persistent = mask(all(388 <= x <= 412 for x in y[end - 30 : end]) for end in STOPS)
    return model, delivered, persistent, variation(u[START:END]), sum(abs(v - 400) for v in y[START:END])


def segment(args):
    """One worker handles one seed and arm. Return deterministic rows, never shared files."""
    device, seed, arm = args
    rows = []
    for scale, (ix, stress), p in product(SCALES, enumerate(STRESSES), geometries(seed)):
        key = f"U{round(scale * 100)}-{ix:02d}-{p.key}"
        trials = [rollout(p, i, stress, scale, ARMS[arm]) for i in range(5)]
        traces, contacts = zip(*trials)
        native_check(device, arm, traces, contacts)
        for d, trace in zip(NAMES, traces):
            rows.append(("synthetic", seed, key, d, arm, *outcomes(trace)))
    return rows


def resampling():
    """Resample five whole placements within each stiffness profile, preserving all pairs."""
    rng = Random(70317)
    return [
        tuple(5 * profile + rng.randrange(5) for profile in range(4) for _ in range(5))
        for _ in range(2000)
    ]


def bounds(values, draws):
    require(len(values) == 20, "Expected 20 matched placements")
    estimates = sorted(sum(values[j] for j in row) / 20 for row in draws)
    return tuple(round(estimates[i], 5) or 0.0 for i in (49, 1949))


def archived_masks():
    out = defaultdict(lambda: [0, 0])
    for r in records(DATA / "robustness/intervals.csv"):
        k = r["pair_id"], r["finger"], r["mode"]
        i = (3200, 5200, 7000, 9000).index(int(r["start_ms"]))
        for j, field in enumerate(("plant_onset_ms", "observed_onset_ms")):
            if r[field] != "":
                out[k][j] |= 1 << i
    require(len(out) == 16800, "Historical mask count")
    return out


def read_cycles(path):
    archived = archived_masks()
    out = {}
    with gzip.open(path, "rt", encoding="ascii", newline="") as f:
        reader = csv.DictReader(f, strict=True)
        require(tuple(reader.fieldnames) == ROWS, "Unknown ablation table")
        for r in reader:
            seed, key, d, arm = int(r["seed"]), r["pair_id"], r["finger"], r["arm"]
            identity = seed, key, d, arm
            require(r["source"] == "synthetic" and identity not in out, "Duplicate or mislabeled cycle")
            data = tuple(int(r[v]) for v in ROWS[5:])
            require(
                all(0 <= x < 16 for x in data[:3]) and not (data[2] & ~data[0]), "Invalid return mask"
            )
            require(
                0 <= data[3] <= 3 * (END - START - 1) and 0 <= data[4] <= 400 * (END - START),
                "Invalid HOLD metrics",
            )
            if seed == SEEDS[0] and arm in ("M2R", "M2P"):
                require(list(data[:2]) == archived.pop((key, d, arm)), "Historical outcomes changed")
            out[identity] = data
    require(not archived and len(out) == 100800, "Incomplete grid")
    return out


def results(table):
    cells = defaultdict(Counter)
    paired = defaultdict(Counter)
    for seed, scale, (ix, stress), p, finger in product(
        SEEDS, SCALES, enumerate(STRESSES), PLACEMENTS, NAMES
    ):
        key = f"U{round(scale * 100)}-{ix:02d}-{p}"
        batch = {arm: table[seed, key, finger, arm] for arm in ARMS}
        for drift in ("all", str(stress[1])):
            for arm, (model, observed, tail, moves, absolute) in batch.items():
                cells[seed, drift, arm].update(
                    intervals=4,
                    model=POPCOUNT[model],
                    observed=POPCOUNT[observed],
                    tail=POPCOUNT[tail],
                    moves=moves,
                    absolute=absolute,
                )
            for a, b in PAIRS:
                old, new = batch[a], batch[b]
                paired[seed, drift, a, b, p].update(
                    n=4,
                    gains=POPCOUNT[new[0] & ~old[0]],
                    losses=POPCOUNT[old[0] & ~new[0]],
                    motion=new[3] - old[3],
                    tail=POPCOUNT[new[2]] - POPCOUNT[old[2]],
                )
    summaries, contrasts = [], []
    draws = resampling()
    for seed, drift in product(SEEDS, CELLS):
        group = dict(source="synthetic", seed=seed, drift_adc=drift)
        for arm, (band, divisor, history, gain) in ARMS.items():
            c = cells[seed, drift, arm]
            count = c["intervals"]
            require(count == {"all": 33600, "-12": 9600, "0": 14400, "12": 9600}[drift], "Imbalance")
            summaries.append(
                dict(
                    **group,
                    arm=arm,
                    half_band=band,
                    divisor=divisor,
                    history=history,
                    prediction_gain=gain,
                    intervals=count,
                    plant_returns=c["model"],
                    delivered_returns=c["observed"],
                    final_30_in_band=c["tail"],
                    mean_variation=round(4 * c["moves"] / count, 5),
                    plant_mae=round(4 * c["absolute"] / (count * (END - START)), 5),
                )
            )
        for a, b in PAIRS:
            units = [paired[seed, drift, a, b, p] for p in PLACEMENTS]
            require(all(u["n"] * 20 == count for u in units), "Unequal placement weights")
            diffs = [100 * (u["gains"] - u["losses"]) / u["n"] for u in units]
            low, high = bounds(diffs, draws)
            total = {k: sum(u[k] for u in units) for k in units[0]}
            delta = total["gains"] - total["losses"]
            require(
                delta == cells[seed, drift, b]["model"] - cells[seed, drift, a]["model"],
                "Unpaired difference",
            )
            contrasts.append(
                dict(
                    **group,
                    reference=a,
                    comparison=b,
                    intervals=count,
                    gains=total["gains"],
                    losses=total["losses"],
                    net=delta,
                    difference_pp=round(100 * delta / count, 5),
                    lower_pp=low,
                    upper_pp=high,
                    final_30_difference=total["tail"],
                    motion_change_pct=round(100 * total["motion"] / cells[seed, drift, a]["moves"], 5),
                )
            )
    return summaries, contrasts


def tables(source, out):
    summary, contrasts = results(read_cycles(source / "cycles.csv.gz"))
    write_csv(out / "summary.csv", summary)
    write_csv(out / "contrasts.csv", contrasts)
    write_json(
        out / "design.json",
        dict(
            source="synthetic",
            seeds=SEEDS,
            arms=ARMS,
            scales=SCALES,
            noise_drift_lag_ticks=STRESSES,
            edge_ms=[3200, 5200, 7000, 9000],
            final_samples=30,
            cycles_per_arm_seed=1680,
            placements=PLACEMENTS,
            resamples=2000,
            resampling_seed=70317,
        ),
    )
    for r in contrasts:
        if r["drift_adc"] == "all" and r["reference"] == "P_PLAIN":
            print("Seed", r["seed"], "prediction change", r["net"], "motion", r["motion_change_pct"], "%")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    options = cli.add_mutually_exclusive_group()
    options.add_argument("--check", action="store_true", help="regenerate every trajectory in isolation")
    options.add_argument("--audit", action="store_true", help="rescore the saved paired cycles")
    cli.add_argument("--workers", type=int, choices=range(1, 5), default=2)
    args = cli.parse_args()
    provenance(ROOT, MANIFESTS)
    if args.audit:
        with TemporaryDirectory() as tmp:
            tables(DEST, Path(tmp))
            for path in Path(tmp).iterdir():
                require(path.read_bytes() == (DEST / path.name).read_bytes(), f"Changed {path.name}")
        print("PASS: 100,800 paired synthetic finger cycles and all summary tables")
        return
    tasks = list(product(SEEDS, ARMS))
    with study("ablation", args.check, False) as (device, out):
        with ProcessPoolExecutor(args.workers) as pool, gzip_table(out / "cycles.csv.gz", ROWS) as log:
            for (seed, arm), rows in zip(tasks, pool.map(segment, [(device, *task) for task in tasks])):
                log.writerows(rows)
                print("Native agreement", seed, arm, len(rows), "finger cycles", flush=True)
        tables(out, out)


if __name__ == "__main__":
    main()
