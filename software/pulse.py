"""Separate lift losses from the effect of a scheduled pull using paired synthetic trials."""

import argparse
from collections import defaultdict
from hashlib import sha256
from pathlib import Path
from statistics import mean
from tempfile import TemporaryDirectory
import shutil

from check_studies import M, blocks
from host.comparison import write_csv
from host.refinement import DATA, records, require
from sim.coupled import PULSE_MS
from verify import MANIFESTS, ROOT, provenance

START_MS, STOP_MS = PULSE_MS
END_MS = STOP_MS + 400
DEST = DATA / "pulse"


def describe(first, catch):
    """An event exactly at pulse onset belongs to the second interval."""
    t = float(first) if first != "" else None
    c = float(catch) if catch != "" else None
    require(t is None or 1400 <= t <= 11400, "Invalid crossing time")
    require(c is None or (t is not None and t <= c <= 11400), "Invalid catch time")
    return dict(
        crossed_before=int(t is not None and t < START_MS),
        crossed_after=int(t is not None and t >= START_MS),
        within=int(t is None),
        caught_before=int(c is not None and c < START_MS),
        caught_after=int(c is not None and c >= START_MS),
    )


def extract():
    """Keep only the trajectory segment needed for paired displacement."""
    segments = {}
    a, b = START_MS // 20, END_MS // 20 + 1
    for key, frame in blocks(M / "samples.csv.gz"):
        # Compare the complete pre-pulse history, including the state at the first pulse tick.
        h = sha256()
        for field, values in frame.items():
            if field not in ("scenario", "pull_n"):
                h.update((",".join(values[: a + 1]) + "\n").encode("ascii"))
        positions = tuple(map(float, frame["drop_mm"][a:b]))
        require(len(positions) == 31 and key not in segments, "Missing or repeated pulse segment")
        segments[key] = h.digest(), positions
    require(len(segments) == 640, "Primary grid size")
    return segments


def displacement(steady, pull):
    require(steady[0] == pull[0], "The pair differs before the scheduled pull")
    x, z = steady[1], pull[1]
    require(x and len(x) == len(z) and x[0] == z[0], "Unmatched starting pose")
    return dict(
        start_mm=z[0],
        steady_increment_mm=round(max(x) - x[0], 6),
        pull_increment_mm=round(max(z) - z[0], 6),
        peak_paired_difference_mm=round(max(b - a for a, b in zip(x, z)), 6),
    )


def pair(still, pulse, before):
    for field in ("crossing_ms", "catch_ms"):
        a, b = still[field], pulse[field]
        if min(float(a or "inf"), float(b or "inf")) < START_MS:
            require(a == b, "Event changed before the intervention")
    control = describe(still["crossing_ms"], still["catch_ms"])
    event = describe(pulse["crossing_ms"], pulse["catch_ms"])
    for r, x in ((still, control), (pulse, event)):
        require(int(r["within_5mm"]) == x["within"], "Threshold summary mismatch")
        require(int(r["caught"]) == x["caught_before"] + x["caught_after"], "Catch summary mismatch")
    result = dict(
        **event,
        at_risk_5mm=1 - event["crossed_before"],
        at_risk_catch=1 - event["caught_before"],
        steady_within=control["within"],
        steady_caught_after=control["caught_after"],
        pull_only_crossing=int(control["within"] and not event["within"]),
        steady_only_crossing=int(event["within"] and not control["within"]),
        first_crossing_ms=pulse["crossing_ms"],
        catch_ms=pulse["catch_ms"],
        start_mm=None,
        steady_increment_mm=None,
        pull_increment_mm=None,
        peak_paired_difference_mm=None,
    )
    if before:
        x, y = (before[r["scenario"], r["mode"]] for r in (still, pulse))
        details = displacement(x, y)
        if not event["caught_before"]:
            result.update(details)
    return result


def matched(kind, rows, fields, expected, frame_data=None):
    cells = defaultdict(dict)
    for r in rows:
        key = tuple(r[k] for k in fields)
        c = r["condition"]
        require(
            r["source"] == "synthetic" and c in ("steady", "pull") and c not in cells[key],
            "Duplicate or invalid trial",
        )
        cells[key][c] = r
    require(len(cells) == expected, "Unexpected pairing grid")
    for key, cell in sorted(cells.items()):
        require(len(cell) == 2, "Unmatched trial")
        r = cell["pull"]
        yield dict(
            source="synthetic",
            study=kind,
            object=r.get("object", r.get("geometry")),
            mass_kg=r.get("mass_kg", ""),
            mu=r.get("mu", ""),
            stress=r.get("stress", ""),
            mode=r["mode"],
            placement=r["placement"],
            **pair(cell["steady"], r, frame_data),
        )


def groups(rows):
    grouped = defaultdict(list)
    for row in rows:
        grouped[row["study"], row["mode"]].append(row)
    for (name, mode), batch in sorted(grouped.items()):
        sums = {
            k: sum(r[k] for r in batch)
            for k in (
                "crossed_before",
                "at_risk_5mm",
                "crossed_after",
                "within",
                "caught_before",
                "at_risk_catch",
                "caught_after",
                "steady_caught_after",
                "steady_within",
                "pull_only_crossing",
                "steady_only_crossing",
            )
        }
        require(
            len(batch) == sums["crossed_before"] + sums["crossed_after"] + sums["within"],
            "Incomplete partition",
        )
        observed = [
            r["peak_paired_difference_mm"] for r in batch if r["peak_paired_difference_mm"] is not None
        ]
        yield dict(
            source="synthetic",
            study=name,
            mode=mode,
            pairs=len(batch),
            **sums,
            available_segments=len(observed),
            mean_peak_paired_difference_mm=round(mean(observed), 6) if observed else None,
        )


def generate(out):
    provenance(ROOT, MANIFESTS)
    data = list(
        matched("primary", records(M / "trials.csv"), ("object", "mode", "placement"), 320, extract())
    )
    data.extend(
        matched(
            "sensitivity", records(M / "sensitivity.csv"), ("mass_kg", "mu", "mode", "placement"), 400
        )
    )
    # Clean sensor rows repeat 40 pairs already included in the primary grid.
    stressed = (r for r in records(M / "interaction.csv") if int(r["stress"]) != 0)
    data.extend(matched("sensor", stressed, ("stress", "mode", "placement"), 520))
    write_csv(out / "pairs.csv", data)
    write_csv(out / "groups.csv", list(groups(data)))
    print("Verified 1,240 matched pairs, including 320 exact pre-pulse trajectory matches")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check", action="store_true")
    args = cli.parse_args()
    with TemporaryDirectory() as tmp:
        out = Path(tmp)
        generate(out)
        if not args.check:
            DEST.mkdir(exist_ok=True)
        for path in out.iterdir():
            target = DEST / path.name
            if args.check:
                require(path.read_bytes() == target.read_bytes(), f"Changed pulse analysis {target.name}")
            else:
                shutil.move(str(path), str(target))


if __name__ == "__main__":
    main()
