"""Screen M2P, then evaluate paired sensor perturbations on a separate placement seed."""

import argparse
from statistics import mean, median

from host.comparison import write_csv
from host.metrics import EDGES, START, END, variation
from host.refinement import NAMES, design, require
from host.reach import pooled
from host.study import REFERENCE, gzip_table, native_check, study, write_json
from sim.uncertainty import (
    DEVELOPMENT,
    FRAMES,
    SCALES,
    SETTINGS,
    STRESSES,
    VALIDATION,
    Placement,
    delays,
    geometries,
    rollout,
    screen,
    sensor_seed,
)

SIGNALS = ("plant", "observed", "closure", "filtered", "flags")
COLUMNS = (
    "source",
    "pair_id",
    "mode",
    "t_ms",
    "gap_mm",
    *(f"{field}_{d}" for d in NAMES for field in SIGNALS),
)


def describe(trace, confirmed, pair, mode, d):
    y, z, u, _, flags = zip(*trace)
    a, b = delays(y), delays(z)
    base = dict(source="synthetic", pair_id=pair, mode=mode, finger=d)
    intervals = []
    for start, stop, latent, observed in zip(EDGES, (*EDGES[1:], 11400), a, b):
        clipped = sum(bool(v & 2) for v in flags[start // 20 : stop // 20])
        intervals.append(
            dict(
                **base,
                start_ms=start,
                end_ms=stop,
                plant_onset_ms=latent,
                observed_onset_ms=observed,
                travel_clips=clipped,
            )
        )
    item = dict(
        **base,
        contact_ms=confirmed * 20,
        anchor=u[confirmed],
        plant_mae=round(mean(abs(v - 400) for v in y[START:END]), 4),
        observed_mae=round(mean(abs(v - 400) for v in z[START:END]), 4),
        plant_in_band_pct=sum(388 <= v <= 412 for v in y[START:END]) / 5,
        plant_returns=sum(v is not None for v in a),
        observed_returns=sum(v is not None for v in b),
        observed_only=sum(x is None and v is not None for x, v in zip(a, b)),
        plant_only=sum(x is not None and v is None for x, v in zip(a, b)),
        misses_with_clip=sum(r["plant_onset_ms"] is None and r["travel_clips"] > 0 for r in intervals),
        variation=variation(u[START:END]),
        rate_clips=sum(v & 1 for v in flags[START:END]),
        travel_clips=sum(v >> 1 for v in flags[START:END]),
    )
    return item, intervals


def summary(rows, intervals):
    starts = [r["plant_onset_ms"] for r in intervals if r["plant_onset_ms"] is not None]
    return dict(
        finger_cycles=len(rows),
        intervals=len(intervals),
        **{
            k: sum(r[k] for r in rows)
            for k in (
                "plant_returns",
                "observed_returns",
                "observed_only",
                "plant_only",
                "misses_with_clip",
                "rate_clips",
                "travel_clips",
            )
        },
        **{
            k: round(mean(r[k] for r in rows), 4)
            for k in ("plant_mae", "observed_mae", "plant_in_band_pct", "variation")
        },
        median_onset_ms=median(starts) if starts else None,
    )


def contrasts(a, b):
    def key(v):
        return v["pair_id"], v["finger"], v["start_ms"]

    require(list(map(key, a)) == list(map(key, b)), "Mismatched intervals")
    changed = []
    for x, y in zip(a, b):
        if (x["plant_onset_ms"] is None) != (y["plant_onset_ms"] is None):
            changed.append(
                dict(
                    source="synthetic",
                    pair_id=x["pair_id"],
                    finger=x["finger"],
                    edge_ms=x["start_ms"],
                    outcome="gain" if x["plant_onset_ms"] is None else "loss",
                    m2r_ms=x["plant_onset_ms"],
                    m2p_ms=y["plant_onset_ms"],
                )
            )
    return changed


def simulate(device, mode, p, stress, scale):
    results = [rollout(p, d, stress, scale, SETTINGS[mode]) for d in range(5)]
    traces, contacts = zip(*results)
    native_check(device, mode, traces, contacts)
    return results


def legacy(device):
    # Replay the 20 original sensitivity placements and the two original missed cases.
    rows = []
    for pair in design():
        if pair.key not in ("SIM-058", "SIM-070") and (pair.cohort != "challenge" or pair.scale < 1):
            continue
        p = Placement(
            pair.placement,
            pair.phase,
            pair.stiffness,
            pair.gaps,
            DEVELOPMENT if pair.cohort == "challenge" else 40213,
        )
        for mode in SETTINGS:
            trial = simulate(device, mode, p, (0, 0, 0), pair.scale)
            for d, (trace, confirmed) in zip(NAMES, trial):
                item, windows = describe(trace, confirmed, pair.key, mode, d)
                rows.append(
                    dict(
                        **item,
                        scale=pair.scale,
                        **{f"onset_{r['start_ms']}_ms": r["plant_onset_ms"] for r in windows},
                    )
                )
    return rows


def generate(device, out, selection):
    from sim.uncertainty import gap

    write_csv(out / "selection.csv", selection)
    write_csv(out / "historical.csv", legacy(device))
    placements = geometries(VALIDATION)
    require(
        {p.gaps for p in placements}.isdisjoint({p.gaps for p in geometries(DEVELOPMENT)}),
        "Placement overlap",
    )
    write_csv(
        out / "placements.csv",
        [
            dict(
                source="synthetic",
                placement=p.key,
                phase=p.phase,
                stiffness=p.k,
                placement_seed=p.seed,
                **{f"gap_{d}": v for d, v in zip(NAMES, p.gaps)},
                **{f"noise_seed_{d}": sensor_seed(p, i) for i, d in enumerate(NAMES)},
            )
            for p in placements
        ],
    )
    digits, windows, results, pairs, changes = [], [], [], [], []
    for scale in SCALES:
        file = f"scale-{round(scale * 100)}.csv.gz"
        gaps = [gap(i, scale) for i in range(FRAMES)]
        with gzip_table(out / file, COLUMNS) as raw:
            for ix, stress in enumerate(STRESSES):
                noise, drift, lag = stress
                items = {m: [] for m in SETTINGS}
                intervals = {m: [] for m in SETTINGS}
                key = f"U{round(scale * 100)}-{ix:02d}"
                group = dict(
                    source="synthetic",
                    group=key,
                    scale=scale,
                    noise_adc=noise,
                    drift_adc=drift,
                    delay_ms=lag * 20,
                )
                for p in placements:
                    pair = key + "-" + p.key
                    pairs.append(dict(**group, pair_id=pair, placement=p.key, file=file))
                    for mode in SETTINGS:
                        trial = simulate(device, mode, p, stress, scale)
                        for d, (trace, confirmed) in zip(NAMES, trial):
                            item, spans = describe(trace, confirmed, pair, mode, d)
                            items[mode].append(item)
                            intervals[mode].extend(spans)
                        for i, frame in enumerate(zip(*(t[0] for t in trial))):
                            raw.writerow(("synthetic", pair, mode, i * 20, gaps[i], *sum(frame, ())))
                deltas = contrasts(intervals["M2R"], intervals["M2P"])
                changes.extend(deltas)
                for mode in SETTINGS:
                    digits.extend(items[mode])
                    windows.extend(intervals[mode])
                    record = summary(items[mode], intervals[mode])
                    results.append(
                        dict(
                            **group,
                            mode=mode,
                            **record,
                            m2p_gains=sum(r["outcome"] == "gain" for r in deltas),
                            m2p_losses=sum(r["outcome"] == "loss" for r in deltas),
                        )
                    )
        print(file, "published", len(pairs) * 2, "paired-mode cycles so far", flush=True)
    require(
        len(pairs) == 1680 and len(digits) == 16800 and len(windows) == 67200, "Unexpected factorial size"
    )
    write_csv(out / "pairs.csv", pairs)
    write_csv(out / "groups.csv", results)
    write_csv(out / "digits.csv", digits)
    write_csv(out / "intervals.csv", windows)
    write_csv(out / "changed.csv", changes)
    write_csv(out / "reach.csv", pooled(out))
    write_json(
        out / "design.json",
        dict(
            source="synthetic",
            reference=REFERENCE,
            controller_settings=SETTINGS,
            development_seed=DEVELOPMENT,
            validation_seed=VALIDATION,
            scales=SCALES,
            noise_drift_lag_ticks=STRESSES,
            groups=len(results) // 2,
            placements=len(placements),
            cycles=2 * len(pairs),
            samples=FRAMES * len(digits),
            interval_records=len(windows),
            historical_cycles=204,
            common_hold_ms=[1400, 11400],
            edges_ms=EDGES,
            tick_ms=20,
            band=[388, 412],
            consecutive=10,
            flag_bits={"1": "rate", "2": "travel"},
        ),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="regenerate in isolation and compare bytes")
    parser.add_argument("--sanitize", action="store_true")
    args = parser.parse_args()
    with study("robustness", args.check, args.sanitize) as (device, out):
        print("Screening 25 feedback settings on development placements", flush=True)
        generate(device, out, screen())


if __name__ == "__main__":
    main()
