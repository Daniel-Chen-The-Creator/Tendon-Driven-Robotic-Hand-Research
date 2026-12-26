"""Audit saved M2R samples, native decisions, plant telemetry, scoring and replay offline."""

import csv
import gzip
import json
from pathlib import Path

from host.metrics import EDGES, START, END
from host.refinement import (CASES, DEST, NAMES, SETTINGS, design, probe, require,
                             tune, update, verify_originals)
from host.refined_results import (FRAMES, REPEAT, SAMPLE_HEADER, TEMPLATE, aggregate_results,
                                  expand, group_key, match_intervals, metadata, originals, point,
                                  results_for, sample, verify_pair)
from sim.experiment import RELEASE_MS, TARGET
from sim.model import FINGERS, FIX, STALL_N_MM, TICK_MS, Finger, Servo, pwm_delta


def check_table(path, values):
    """Reject an extra or reordered field, missing values and extra rows."""
    with path.open(encoding="utf-8", newline="") as stream:
        rows = csv.reader(stream)
        require(next(rows, None) == list(values[0]), f"Columns in {path.name}")
        for i, expected in enumerate(values, 2):
            actual = next(rows, None)
            if actual != ["" if x is None else str(x) for x in expected.values()]:
                raise ValueError(f"Mismatch in {path.name} on line {i}")
        require(next(rows, None) is None, f"Extra row in {path.name}")


def expected_rotation():
    servo = Servo()
    for t in range(0, FRAMES*TICK_MS, TICK_MS):
        yield round(servo.angle, 4)
        servo.advance(FIX["thumb_rotation_permille"] if t < RELEASE_MS else 0)


def expected_trace(pair, mode, channel, rotation):
    """Reconstruct each command without the native adapter or any recorded values."""
    digit = channel["name"]
    finger = Finger(channel, pair.phase, contact=pair.contacts()[digit])
    anchor = None
    above = u = q4 = 0
    trace = []
    for i, angle in enumerate(rotation):
        t = i * TICK_MS
        delta = next((s["estimated_delta_mm"] for s in pair.steps
                      if s["start_ms"] <= t < s["end_ms"]), 0.0)
        raw, load, travel, _ = finger.read(t, delta)
        require(0 <= raw < 800 and 0 <= load < STALL_N_MM, "Non-nominal fixture")
        diag = ("",)*4
        if t >= RELEASE_MS:
            u = max(0, u - 10)
            state = "RELEASE" if u else "OPEN"
        elif mode == "M0":
            u = min(600, 10*(i+1))
            state = "HOLD" if u == 600 else "APPROACH"
        elif anchor is None:
            above = above+1 if raw >= 300 else 0
            if above == 3:
                state, anchor = "CONTACT", u
                if mode in SETTINGS:
                    q4 = 16*raw
                    diag = (raw, TARGET-raw, 0, 0)
            else:
                require(i < 62, "Expected NO_CONTACT on tick 62")
                state, u = "APPROACH", min(600, u+10)
        else:
            state = "HOLD"
            if mode in SETTINGS:
                previous = u
                q4, u, diag = update(SETTINGS[mode], q4, raw, u, anchor)
                require(abs(previous-u) <= 3 and abs(u-anchor) <= 70 and 20 <= u <= 600,
                        "Rate or travel bound")
        if START <= i < END:
            require(state == "HOLD", "Short HOLD")
        trace.append(dict(t_ms=t, fsr_adc=raw, gap_delta_mm=delta, command_permille=u,
                          pwm_delta_ticks=pwm_delta(u), shaft_deg=round(finger.servo.angle, 4),
                          thumb_rotation_deg=angle, state=state, fault="NONE", filtered_adc=diag[0],
                          error_adc=diag[1], rate_limited=diag[2], saturated=diag[3]))
        finger.servo.advance(u, load)
    require(state == "OPEN" and u == travel == 0 and trace[-1]["shaft_deg"] <= .1
            and rotation[-1] <= .1, "Incomplete release")
    return trace


def check_run(pair, mode, panel, rotation, samples):
    digits = panel["modes"][mode]
    require(len(digits) == len(FINGERS), "Digit count")
    traces = {}
    for ch, encoded in zip(FINGERS, digits):
        d = ch["name"]
        trace = expected_trace(pair, mode, ch, rotation)
        decoded = expand(encoded)
        for i, r in enumerate(trace):
            expected = list(map(str, sample(pair, mode, d, r)))
            actual = next(samples, None)
            if actual != expected:
                raise ValueError(f"Native telemetry {pair.ids[mode]} {d} {r['t_ms']} ms "
                                 f"expected {expected}, read {actual}")
            if decoded[i] != point(r):
                raise ValueError(f"Replay {pair.ids[mode]} {d} {r['t_ms']} ms")
        traces[d] = trace
    return traces


def check_cases(intervals, cases, probes):
    misses = {(r["trial_id"], r["finger"], r["start_ms"], r["longest_run_samples"])
              for r in intervals if r["mode"] in SETTINGS
              and not r["trial_id"].startswith("H-") and not r["returned"]}
    require(misses == {(key, digit, 3200, 8) for key, digit in CASES.items()}, "Unexpected misses")
    for key, digit in CASES.items():
        result = next(r for r in intervals if r["pair_id"] == key and r["finger"] == digit
                      and r["mode"] == "M2R" and r["start_ms"] == EDGES[0])
        require((result["onset_ms"], result["confirmed_ms"], result["longest_run_samples"],
                 result["tail_min_adc"], result["tail_max_adc"]) == (320, 500, 84, 399, 403),
                f"Changed M2R recovery for {key}")
        old = [r for r in cases if r["mode"] == "M2" and r["pair_id"] == key]
        diagnostic = [r for r in probes if r["pair_id"] == key]
        require([r["t_ms"] for r in old if r["raw_adc"] == 413] == list(range(3680, 5200, 100)),
                "Unexpected excursion sequence")
        require(len(diagnostic) == len(old) == 100, "Probe length")
        for r, control in zip(diagnostic, old):
            ms = r["t_ms"]
            require(r["omitted_increment"] == int(ms == 3600), "Probe timing")
            if ms <= 3600:
                require(r["raw_adc"] == control["raw_adc"] and r["filtered_adc"] == control["filtered_adc"]
                        and r["command_permille"] == control["command_permille"] - int(ms == 3600),
                        "Probe diverged before omitted increment")
            if ms >= 3520:
                require(388 <= r["raw_adc"] <= 412, "Unexpected diagnostic excursion")


def audit(folder=DEST):
    verify_originals()
    text = (folder / "replay.html").read_text(encoding="utf-8")
    before, after = (Path(__file__).with_name("host") / TEMPLATE).read_text(encoding="utf-8").split("__PAYLOAD__")
    require(text.startswith(before) and text.endswith(after), "Replay template mismatch")
    data = json.loads(text[len(before):-len(after)])
    pairs = design()
    check_table(folder / "pairs.csv", [p.spec() for p in pairs])
    require(len(pairs) == len(data["panels"]) == 220 and data["repeat"] == REPEAT, "Replay size")
    ids = [key for p in pairs for key in p.ids.values()]
    require(len(ids) == len(set(ids)) == 600, "Duplicate or missing trial")
    rotation = list(expected_rotation())
    require(data["rotation"] == rotation, "Rotation")
    frozen = originals()
    digits, intervals, cases = [], [], []
    with gzip.open(folder / "samples.csv.gz", "rt", newline="", encoding="utf-8") as stream:
        samples = csv.reader(stream)
        require(next(samples, None) == list(SAMPLE_HEADER), "Unexpected sample header")
        for pair, panel in zip(pairs, data["panels"]):
            require(panel["spec"] == pair.spec() and panel["group"] == group_key(pair)
                    and set(panel["modes"]) == set(pair.ids), f"Pair mismatch {pair.key}")
            for mode in pair.ids:
                traces = check_run(pair, mode, panel, rotation, samples)
                verify_pair(frozen, pair, mode, traces)
                entries, windows, detail = results_for(pair, mode, traces)
                digits.extend(entries)
                intervals.extend(windows)
                cases.extend(detail)
        require(next(samples, None) is None and not frozen, "Wrong number of trials")
    print("PASS: 600 native cycles, 1,950,000 samples and all replay frames, 240 historical trials")
    groups, contrasts = aggregate_results(pairs, digits)
    counts, changes = match_intervals(pairs, intervals)
    meta = json.loads(json.dumps(metadata(groups, counts)))
    require(data["meta"] == meta == json.loads((folder / "metrics.json").read_text(encoding="utf-8")),
            "Group results")
    probes = [r for pair in pairs if pair.key in CASES for r in probe(pair)]
    check_cases(intervals, cases, probes)
    sweep = tune(pairs)
    for name, values in (("intervals", intervals), ("digits", digits), ("case_traces", cases),
                         ("probe", probes), ("contrasts", contrasts), ("tuning", sweep),
                         ("changed_returns", changes)):
        check_table(folder / (name + ".csv"), values)
    require(data["sweep"] == sweep and data["probes"] == probes and data["changes"] == changes,
            "Embedded diagnostics")
    print("PASS: 3,000 digit summaries, 8,800 intervals, 220 contrasts, two diagnostic runs, "
          "30 settings, 22 preserved files")


if __name__ == "__main__":
    audit()
