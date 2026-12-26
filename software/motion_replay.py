"""Pack selected M3 trajectories and full-study group scores in a self-contained HTML file."""

import argparse
from base64 import b64encode
from dataclasses import asdict
import gzip
from io import BytesIO
import json
from pathlib import Path
from struct import Struct

from host.motion_analysis import check_trace, traces
from host.refinement import DATA, NAMES, records, require
from motion_study import ARMS, BLOCKS, COLUMNS, SAVED, LOADS, CHALLENGES

SOURCE = DATA / "motion"
TARGET = SOURCE / "replay.html"
TEMPLATE = Path(__file__).resolve().parent / "host" / "motion_view.html"
ROW = Struct("<" + "i" * (len(COLUMNS) - 1))
EVENTS = (
    "crossing_ms",
    "catch_ms",
    "trigger_ms",
    "peak_finger_normal_n",
    "max_drop_mm",
    "within_5mm",
    "variation",
    "pre_catch_total_n",
)


def compress(frames):
    """Little-endian signed integers preserve negative markers and missing values exactly."""
    stream = BytesIO()
    with gzip.GzipFile(fileobj=stream, filename="", mode="wb", compresslevel=6, mtime=0) as pack:
        for f in frames:
            pack.write(ROW.pack(*f))
    return b64encode(stream.getvalue()).decode("ascii")


def payload(source=SOURCE):
    rows = {
        r["trial"]: r
        for r in records(source / "trials.csv")
        if r["protocol"] == "primary" and r["placement"] in SAVED
    }
    data = {}
    for name, frames in traces(source):
        require(name in rows and name not in data, "Duplicate or unrecognized trace")
        row = rows[name]
        check_trace(row, frames)
        stats = {k: (None if not row[k] else float(row[k])) for k in EVENTS}
        data[name] = dict(**stats, bytes=compress(frames))
    require(len(rows) == len(data) == 320, "Incomplete viewer panel")
    summary = {}
    for r in records(source / "summary.csv"):
        if r["block"] != "all" or r["load"] != "all" or r["protocol"] == "fine":
            continue
        k = r["protocol"] + "/" + r["arm"]
        require(k not in summary, "Duplicate group key")
        summary[k] = {
            f: float(r[f])
            for f in (
                "n",
                "within_5mm",
                "caught",
                "mean_peak_finger_normal_n",
                "mean_max_drop_mm",
                "triggered",
            )
        }
    require(len(summary) == len(ARMS) + 3 * len(CHALLENGES), "Missing aggregate outcomes")
    return dict(
        blocks=[asdict(b) for b in BLOCKS],
        arms=ARMS,
        placements=SAVED,
        loads=LOADS,
        digits=NAMES,
        fields=COLUMNS[1:],
        trials=data,
        summary=summary,
        protocols=[p.name for p in CHALLENGES],
    )


def render():
    template = TEMPLATE.read_text(encoding="utf-8")
    require(template.count("@@MOTION@@") == 1, "Missing motion data location")
    require(template.count("@@PROGRAM@@") == 1, "Missing program location")
    script = TEMPLATE.with_suffix(".js").read_text(encoding="utf-8")
    require("</script" not in script.lower(), "Unexpected script terminator")
    template = template.replace("@@PROGRAM@@", script)
    packed = json.dumps(payload(), ensure_ascii=True, allow_nan=False, separators=(",", ":"))
    require("<" not in packed, "Invalid embedded data")
    return template.replace("@@MOTION@@", packed).encode("utf-8")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check", action="store_true")
    args = cli.parse_args()
    content = render()
    if args.check:
        require(TARGET.read_bytes() == content, "Motion viewer drift")
    else:
        TARGET.write_bytes(content)
    print("PASS: 320 recorded motion trajectories and 44 group summaries in", TARGET.name)


if __name__ == "__main__":
    main()
