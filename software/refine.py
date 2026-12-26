"""Build the bounded M2 revision and produce matched synthetic records in a new directory."""

import argparse
import csv
import gzip
import io
import json
from pathlib import Path
import shutil
import tempfile

from host.comparison import write_csv
from host.refinement import (CASES, DEST, NAMES, REVISED, SETTINGS, describe, design, probe, require,
                             tune, verify_originals)
from host.refined_results import (SAMPLE_HEADER, TEMPLATE, aggregate_results, match_intervals, metadata, originals,
                                  replay_panel, replay_payload, results_for, sample, verify_pair)
from reconstruct import simulate
from run import build

PAGE = Path(__file__).with_name("host") / TEMPLATE


def generate(device, out):
    verify_originals()
    print("Verified all 22 preserved exports. Screening 30 settings on the historical placements.", flush=True)
    sweep = tune(design(include_challenge=False))
    write_csv(out / "tuning.csv", sweep)
    print("Frozen M2R parameters:", REVISED, flush=True)
    pairs = design()
    write_csv(out / "pairs.csv", [p.spec() for p in pairs])
    frozen = originals()
    panels, digits, intervals, cases = [], [], [], []
    rotation = None
    count = 0
    with (out / "samples.csv.gz").open("wb") as stream, \
            gzip.GzipFile(filename="", fileobj=stream, mode="wb", mtime=0, compresslevel=6) as compressed, \
            io.TextIOWrapper(compressed, encoding="utf-8", newline="") as text:
        writer = csv.writer(text)
        writer.writerow(SAMPLE_HEADER)
        for i, pair in enumerate(pairs, 1):
            group = {}
            for mode in pair.ids:
                traces = simulate(device, mode, pair.condition, pair.phase, pair.contacts(), pair.steps)
                verify_pair(frozen, pair, mode, traces)
                group[mode] = traces
                current = [r["thumb_rotation_deg"] for r in traces["thumb"]]
                if rotation is None:
                    rotation = current
                require(current == rotation, "Rotation differs across trials")
                for d in NAMES:
                    writer.writerows(sample(pair, mode, d, r) for r in traces[d])
                entries, windows, detail = results_for(pair, mode, traces)
                digits.extend(entries)
                intervals.extend(windows)
                cases.extend(detail)
                count += 1
            panels.append(replay_panel(pair, group))
            if i % 20 == 0:
                print(f"{i}/{len(pairs)} paired scenarios, {count} synthetic cycles", flush=True)
    require(not frozen and count == 600, "Incomplete comparison")
    require(len(digits) == 3000 and len(intervals) == 8800 and len(cases) == 400, "Output shape")
    for mode, config in SETTINGS.items():
        rows = [r for r in digits if r["mode"] == mode and r["condition"] == "disturbed"
                and not r["pair_id"].startswith("H-")]
        candidate = next(r for r in sweep if (r["smoothing"], r["control_band"], r["divisor"]) == config)
        require(all(candidate[k] == v for k, v in describe(rows).items()), "Native and sweep results differ")
    write_csv(out / "digits.csv", digits)
    write_csv(out / "intervals.csv", intervals)
    write_csv(out / "case_traces.csv", cases)
    groups, contrasts = aggregate_results(pairs, digits)
    counts, changes = match_intervals(pairs, intervals)
    probes = [r for pair in pairs if pair.key in CASES for r in probe(pair)]
    write_csv(out / "probe.csv", probes)
    write_csv(out / "changed_returns.csv", changes)
    write_csv(out / "contrasts.csv", contrasts)
    meta = metadata(groups, counts)
    (out / "metrics.json").write_text(json.dumps(meta, indent=2, allow_nan=False)+"\n", encoding="utf-8")
    template = PAGE.read_text(encoding="utf-8")
    require(template.count("__PAYLOAD__") == 1, "Replay template placeholder")
    payload = replay_payload(meta, panels, rotation, probes, changes, sweep)
    (out / "replay.html").write_text(template.replace("__PAYLOAD__", payload), encoding="utf-8")
    for key, modes in groups.items():
        print(key, " | ".join(f"{m} MAE {modes[m]['mae_adc']:.3f}, "
                              f"returns {modes[m]['recovered']}/{modes[m]['recovery_opportunities']}"
                              for m in SETTINGS))
    verify_originals()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sanitize", action="store_true", help="instrument the native adapter")
    parser.add_argument("--check", action="store_true", help="rebuild in isolation and verify all exports")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="m2-revised-") as temp:
        device = Path(temp) / "device"
        build("sim/device.cpp", device, args.sanitize)
        out = Path(temp) / "study"
        out.mkdir()
        generate(device, out)
        if args.check:
            for path in out.iterdir():
                require((DEST / path.name).read_bytes() == path.read_bytes(), f"Mismatch in {path.name}")
            print("PASS: reproduced all revised study files byte for byte")
        else:
            DEST.mkdir(exist_ok=True)
            for path in out.iterdir():
                shutil.move(str(path), str(DEST / path.name))
            print("Interactive comparison:", DEST / "replay.html")


if __name__ == "__main__":
    main()
