"""Read-only audit of the tracked baseline and all exported comparison samples."""

import csv
import hashlib
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path

from host.comparison import collect, metadata
from host import sweep
from host.logger import CYCLES, CYCLE_MS
from host.metrics import paired_scenes
from sim.experiment import CONDITIONS, MODES
from sim.model import FINGERS, TICK_MS

HERE = Path(__file__).resolve().parent
BASELINE = HERE.parent / "results/simulation"


def require(valid, detail):
    if not valid:
        raise ValueError(detail)


def verify_baseline(folder):
    frozen = json.loads((HERE / "tests/baseline.json").read_text(encoding="utf-8"))
    require(set(frozen) == {"traces.csv", "summary.csv", "replay.html", "index.svg"}, "v1 file list")
    for name, digest in frozen.items():
        require(hashlib.sha256((folder / name).read_bytes()).hexdigest() == digest,
                f"Frozen v1 output differs: {name}")


def check_replay(folder, meta, summaries):
    html = (folder / "replay.html").read_text(encoding="utf-8")
    require('<html lang="en">' in html and not re.search(r"[\u4e00-\u9fff]", html), "replay language")
    payload = json.loads(html.split('id="dataset" type="application/json">', 1)[1].split("</script>", 1)[0])
    require(payload["meta"] == meta, "replay metadata")
    require(set(payload["scenes"]) == set(CONDITIONS), "replay conditions")
    states = ["OPEN", "APPROACH", "CONTACT", "HOLD", "RELEASE", "FAULT"]
    total = 0
    for condition in CONDITIONS:
        scenes = payload["scenes"][condition]
        require(len(scenes) == CYCLES, "replay scene count")
        with (folder / f"{condition}.csv").open(encoding="utf-8", newline="") as stream:
            log = csv.DictReader(stream)
            for mode in MODES:
                for cycle, scene in enumerate(scenes, 1):
                    require(set(scene) == set(MODES), "replay modes")
                    panel = scene[mode]
                    digits = panel["digits"]
                    n = CYCLE_MS // TICK_MS
                    require(len(digits) == 5 and all(len(trace) == n for trace in digits)
                            and len(panel["rotation"]) == n, "replay shape")
                    require(panel["metrics"] == summaries[total // n:total // n + 5], "replay summary")
                    for index in range(n):
                        for f, channel in enumerate(FINGERS):
                            row = next(log)
                            where = condition, mode, cycle, channel["name"], index
                            require((row["mode"], int(row["cycle"]), row["finger"]) ==
                                    (mode, cycle, channel["name"]), where)
                            expected = [states.index(row["state"]), int(row["command_permille"]),
                                        int(row["fsr_adc"]), float(row["shaft_deg"])]
                            if mode == "M2" and row["state"] in ("CONTACT", "HOLD"):
                                expected.extend(int(row[k]) for k in
                                                ("filtered_adc", "error_adc", "rate_limited", "saturated"))
                            require(panel["rotation"][index] == float(row["thumb_rotation_deg"])
                                    and digits[f][index] == expected, where)
                            total += 1
            require(next(log, None) is None, "trailing samples")
    require(total == 390_000, "comparison sample count")
    print(f"PASS: {total:,} replay readings match CSV, including M2 diagnostics")


def audit(base=BASELINE):
    verify_baseline(base)
    print("PASS: all four original M0/M1 files match their SHA-256 reference")
    folder = base / "comparison"
    scenes, summaries, stats = collect(folder, base / "traces.csv", CYCLES)
    # Re-read the finished files independently of the generator's in-memory panels.
    del scenes
    meta = json.loads((folder / "metrics.json").read_text(encoding="utf-8"))
    require(meta == json.loads(json.dumps(metadata(stats))), "comparison statistics")
    with (folder / "summary.csv").open(encoding="utf-8", newline="") as stream:
        require(list(csv.DictReader(stream)) ==
                [{k: "" if v is None else str(v) for k, v in r.items()} for r in summaries], "summary CSV")
    require(len(summaries) == 600, "finger cycle count")
    with (folder / "paired.csv").open(encoding="utf-8", newline="") as stream:
        pairs = list(csv.DictReader(stream))
    require(pairs == [{k: str(v) for k, v in row.items()} for row in paired_scenes(summaries, CYCLES)],
            "paired scene means")
    print("PASS: 120 hand cycles, 600 summaries, five-channel pairing, HOLD and release")
    check_replay(folder, meta, summaries)
    with (folder / "gains.csv").open(newline="", encoding="utf-8") as stream:
        gains = list(csv.DictReader(stream))
    require(len(gains) == 14 and gains == [
        {k: "" if v is None else str(v) for k, v in row.items()} for row in sweep.sweep(CYCLES)
    ], "gain sweep records")
    accepted = [r for r in gains if r["recovered"] == r["recovery_opportunities"]
                and int(r["saturated_ticks"]) == 0 and int(r["max_tail_variation_permille"]) == 0]
    best = min(accepted, key=lambda r: float(r["mae_adc"]))
    require([r for r in gains if r["selected"] == "1"] == [best], "gain selection")
    require(int(best["counts_per_step"]) == meta["counts_per_step"], "controller gain")
    require(all(float(best[k]) == v for k, v in stats["disturbed"]["M2"].items()), "gain comparison")
    ET.parse(folder / "gains.svg")
    with (folder / "sensitivity.csv").open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    expected = sweep.sensitivity(CYCLES)
    require(rows == [{k: "" if v is None else str(v) for k, v in r.items()} for r in expected],
            "sensitivity results")
    print("PASS: gain selection, C++ agreement and 700 sensitivity records")


if __name__ == "__main__":
    audit()
