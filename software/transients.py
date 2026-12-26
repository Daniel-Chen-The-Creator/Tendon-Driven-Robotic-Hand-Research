"""Quantify the integration-step sensitivity of the first 480 ms after support removal."""

import argparse
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from itertools import product
from pathlib import Path
from statistics import median
import tempfile

from host.metrics import START
from host.motion_analysis import write_or_check
from host.refinement import DATA, require
from host.study import gzip_table, study
from run import build
from spatial.audit import ADC, ERROR, NORMAL, native_check, stream, validate
from spatial.schema import ARMS, BLOCKS, COLUMNS, FAULTS, OFFSETS, STEPS, TRANSIENT, cases, identifier

SIZES = (*STEPS, *(STEPS[-1] / divisor for divisor in (2, 4, 8, 16)))


def added():
    for step, b, offset, arm in product(SIZES[2:], BLOCKS, OFFSETS, ARMS):
        yield step, replace(b, offset=offset / 1e6), "steady", arm


def name(case):
    step, b, _, arm = case
    return f"{1e6 * step:g}-{b.key}-{round(1e6 * b.offset):+d}-{arm}"


def one(args):
    from spatial.plant import simulate

    exe, case = args
    return name(case), simulate(exe, case, transient=True)


def generate(device, out, workers):
    exe = device.parent / "transient"
    build("spatial/bridge.cpp", exe)
    with (
        gzip_table(out / "frames.csv.gz", ("trial", *COLUMNS)) as table,
        ProcessPoolExecutor(workers) as pool,
    ):
        for i, (key, frames) in enumerate(pool.map(one, ((exe, case) for case in added())), 1):
            table.writerows((key, *r) for r in frames)
            if i % 40 == 0:
                print(i, "of 480 transient runs", key, flush=True)


def observations(out):
    stored = {}
    archive = stream(DATA / "spatial/frames.csv.gz")
    for case in cases():
        key, frames = next(archive, ("", None))
        require(key == identifier(case), "Missing spatial reference")
        early = frames[:TRANSIENT]
        if case[2] == "steady":
            stored[name(case)] = early
            yield case, early
        else:
            require(stored.pop(name(case)) == early, "Unexpected pre-pull difference")
    require(not stored and next(archive, None) is None, "Incomplete pairing")
    extra = stream(out / "frames.csv.gz")
    for case in added():
        key, frames = next(extra, ("", None))
        require(key == name(case), "Missing fine trajectory")
        yield case, frames
    require(next(extra, None) is None, "Unexpected fine trajectory")


def measure(case, frames):
    step, b, _, arm = case
    faults = [FAULTS[e] for e in frames[-1][ERROR] if e]
    samples = frames[START:]
    require(samples, "No sample after lift")
    thumb = max(samples, key=lambda r: r[ADC][0])
    return dict(
        trial=name(case),
        step_us=step * 1e6,
        block=b.key,
        offset_um=round(b.offset * 1e6),
        arm=arm,
        observed_frames=len(frames),
        overload=int("OVERLOAD" in faults),
        faults="|".join(faults),
        fault_ms=frames[-1][0] if faults else None,
        peak_thumb_adc=thumb[ADC][0],
        peak_thumb_ms=thumb[0],
        peak_thumb_n=max(r[NORMAL][0] for r in samples) / 1000,
        max_abs_x_mm=max(abs(r[3]) for r in samples) / 1000,
    )


def summarize(rows):
    groups = defaultdict(dict)
    sizes = [step * 1e6 for step in SIZES]
    for row in rows:
        groups[row["block"], row["offset_um"], row["arm"]][row["step_us"]] = row
    require(
        len(groups) == 120 and len(rows) == 720 and all(set(g) == set(sizes) for g in groups.values()),
        "Transient group imbalance",
    )
    transitions = []
    for coarse, fine in zip(sizes, sizes[1:]):
        pairs = [(g[coarse], g[fine]) for g in groups.values()]
        before = sum(a["overload"] for a, _ in pairs)
        after = sum(b["overload"] for _, b in pairs)
        changed = [b["overload"] - a["overload"] for a, b in pairs]
        diffs = [abs(a["peak_thumb_adc"] - b["peak_thumb_adc"]) for a, b in pairs]
        transitions.append(
            dict(
                coarse_us=coarse,
                fine_us=fine,
                n=len(pairs),
                overload_coarse=before,
                overload_fine=after,
                new=changed.count(1),
                cleared=changed.count(-1),
                changed=changed.count(1) + changed.count(-1),
                median_abs_peak_delta_adc=median(diffs),
                max_abs_peak_delta_adc=max(diffs),
            )
        )
    profiles = []
    for (block, offset, arm), g in groups.items():
        code = "".join(str(g[k]["overload"]) for k in sizes)
        peaks = {f"adc_{value:g}us": g[value]["peak_thumb_adc"] for value in sizes}
        profiles.append(
            dict(
                block=block,
                offset_um=offset,
                arm=arm,
                mask="b" + code,
                varies=int(len(set(code)) > 1),
                **peaks,
            )
        )
    return transitions, profiles


def audit(out, write=False):
    rows = []
    with tempfile.TemporaryDirectory(prefix="hand-transient-") as tmp:
        native = Path(tmp) / "bridge"
        build("spatial/bridge.cpp", native)
        for case, frames in observations(out):
            validate(case, frames, transient=True)
            native_check(native, case[-1], frames, transient=True)
            rows.append(measure(case, frames))
    transitions, profiles = summarize(rows)
    for filename, values in (
        ("trials.csv", rows),
        ("steps.csv", transitions),
        ("profiles.csv", profiles),
    ):
        write_or_check(out, filename, values, write)
    print("PASS: 120 configurations at six resolutions, including 240 matched pre-pull histories.")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    flags = cli.add_mutually_exclusive_group()
    flags.add_argument("--check", action="store_true")
    flags.add_argument("--audit", action="store_true")
    cli.add_argument("--workers", type=int, default=1, choices=range(1, 17))
    args = cli.parse_args()
    if args.audit:
        audit(DATA / "transients")
    else:
        with study("transients", args.check, False) as (device, out):
            generate(device, out, args.workers)
            audit(out, write=True)


if __name__ == "__main__":
    main()
