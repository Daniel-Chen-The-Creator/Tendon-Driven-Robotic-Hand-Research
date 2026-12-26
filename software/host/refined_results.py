"""Lossless replay records and paired outcomes for the revised controller."""

import csv
import hashlib
from itertools import groupby
import json

from host.metrics import END, START, EDGES, recovery, SETTLE_SAMPLES
from host.refinement import (CASES, CHALLENGE_SEED, DATA, NAMES, SETTINGS,
                             describe, digit_metrics, require)
from sim.experiment import DEADBAND, HOLD_MS, RELEASE_MS, TARGET
from sim.model import TICK_MS

STATES = ("OPEN", "APPROACH", "CONTACT", "HOLD", "RELEASE", "FAULT")
FRAMES = 650
SAMPLE_HEADER = ("source", "pair_id", "trial_id", "mode", "t_ms", "finger", "gap_delta_mm",
                 "fsr_adc", "filtered_adc", "error_adc", "command_permille", "pwm_delta_ticks",
                 "shaft_deg", "state", "rate_limited", "saturated", "fault", "thumb_rotation_deg")
TEMPLATE = "refined.html"
REPEAT = 5


def sample(pair, mode, digit, r):
    return ("synthetic", pair.key, pair.ids[mode], mode, r["t_ms"], digit,
            r["gap_delta_mm"], r["fsr_adc"], r["filtered_adc"], r["error_adc"],
            r["command_permille"], r["pwm_delta_ticks"], r["shaft_deg"], r["state"],
            r["rate_limited"], r["saturated"], r["fault"], r["thumb_rotation_deg"])


def point(r):
    flags = int(r["rate_limited"] or 0) + 2 * int(r["saturated"] or 0)
    return [r["fsr_adc"], None if r["filtered_adc"] == "" else r["filtered_adc"],
            r["command_permille"], r["pwm_delta_ticks"], r["shaft_deg"], STATES.index(r["state"]), flags]


def compact(values):
    """Replace exact repeats of a prior five-frame sequence with its run length."""
    out = []
    for i, v in enumerate(values):
        if i >= REPEAT and v == values[i-REPEAT]:
            if isinstance(out[-1], int):
                out[-1] += 1
            else:
                out.append(1)
        else:
            out.append(v)
    return out


def expand(values):
    out = []
    for v in values:
        if isinstance(v, int):
            require(len(out) >= REPEAT and 0 < v <= FRAMES-len(out), "Invalid replay run")
            for _ in range(v):
                out.append(out[-REPEAT])
        else:
            out.append(v)
    require(len(out) == FRAMES, "Incorrect replay length")
    return out


def signature(rows):
    """Hash a canonical, ordered sequence of the shared telemetry fields."""
    h = hashlib.sha256()
    for t, digit, state, raw, filtered, u, fault in rows:
        h.update(f"{t},{digit},{state},{raw},{filtered},{u},{fault}\n".encode("ascii"))
    return h.digest()


def originals():
    """Read the historical CSVs directly, without the new controller or the forward model."""
    out = {}
    for cond, suffix in (("steady", "S"), ("disturbed", "D")):
        with (DATA / "comparison" / (cond + ".csv")).open(encoding="utf-8", newline="") as stream:
            for (mode, idx), rows in groupby(csv.DictReader(stream), lambda r: (r["mode"], int(r["cycle"]))):
                key = f"G{idx:02d}-{suffix}-{mode}"
                out[key] = signature((int(r["t_ms"]) - (idx-1)*13000, r["finger"], r["state"],
                                      r["fsr_adc"], r["filtered_adc"], r["command_permille"], r["fault"])
                                     for r in rows)
    with (DATA / "reconstruction/samples.csv").open(encoding="utf-8", newline="") as stream:
        for key, rows in groupby(csv.DictReader(stream), lambda r: r["trial_id"]):
            out[key] = signature((r["t_ms"], d, r["state_"+d], r["raw_adc_"+d], r["filtered_adc_"+d],
                                  r["command_permille_"+d], r["fault_"+d]) for r in rows for d in NAMES)
    require(len(out) == 240, "Historical trial count")
    return out


def verify_pair(original, pair, mode, traces):
    if pair.cohort == "challenge" or mode == "M2R":
        return
    key = pair.ids[mode]
    actual = signature((r["t_ms"], d, r["state"], r["fsr_adc"], r["filtered_adc"],
                        r["command_permille"], r["fault"])
                       for frame in zip(*(traces[d] for d in NAMES)) for d, r in zip(NAMES, frame))
    require(original.pop(key, None) == actual, f"Changed historical trial {key}")


def runs(values):
    """Per-sample in-band streak. Call separately for each disturbance interval."""
    n = 0
    for v in values:
        n = n + 1 if abs(v-TARGET) <= DEADBAND else 0
        yield n


def interval_rows(base, readings, trace):
    for ms, stop in zip(EDGES, (*EDGES[1:], RELEASE_MS)):
        a, b = ms // TICK_MS, stop // TICK_MS
        raw = readings[a:b]
        seq = list(runs(raw))
        onset = recovery(readings, a, b)
        complete = None if onset is None else onset + (SETTLE_SAMPLES-1)*TICK_MS
        require((max(seq) >= SETTLE_SAMPLES) == (onset is not None), "Return score")
        yield dict(**base, start_ms=ms, end_ms=stop, onset_ms=onset, confirmed_ms=complete,
                   returned=int(onset is not None), longest_run_samples=max(seq),
                   in_band_samples=sum(n > 0 for n in seq), sample_count=len(seq),
                   min_adc=min(raw), max_adc=max(raw),
                   tail_min_adc=min(raw[-30:]), tail_max_adc=max(raw[-30:]),
                   tail_outside=sum(not n for n in seq[-30:]),
                   rate_limited_ticks=sum(int(r["rate_limited"] or 0) for r in trace[a:b]),
                   saturated_ticks=sum(int(r["saturated"] or 0) for r in trace[a:b]),
                   tail_command_permille=trace[b-1]["command_permille"],
                   tail_pwm_ticks=trace[b-1]["pwm_delta_ticks"])


def results_for(pair, mode, traces):
    """Return digit-level summaries, intervals and the small uncompressed case extract."""
    entries, intervals, detail = [], [], []
    for d in NAMES:
        trace = traces[d]
        adc = [r["fsr_adc"] for r in trace]
        command = [r["command_permille"] for r in trace]
        meta = dict(source="synthetic", pair_id=pair.key, trial_id=pair.ids[mode], mode=mode, finger=d)
        counts = [sum(int(r[k] or 0) for r in trace[START:END]) for k in ("rate_limited", "saturated")]
        contact = next((r for r in trace if r["state"] == "CONTACT"), None)
        entries.append(dict(**meta, contact_ms=contact["t_ms"] if contact else None,
                            anchor_permille=contact["command_permille"] if contact else 600,
                            **digit_metrics(adc, command, pair.condition, *counts)))
        if pair.condition == "disturbed":
            intervals.extend(interval_rows(meta, adc, trace))
        if mode in SETTINGS and CASES.get(pair.key) == d:
            start, stop = EDGES[0] // TICK_MS, EDGES[1] // TICK_MS
            for i, streak in enumerate(runs(adc[start:stop]), start):
                r = trace[i]
                detail.append(dict(**meta, t_ms=r["t_ms"], raw_adc=adc[i], filtered_adc=r["filtered_adc"],
                                   error_adc=r["error_adc"], command_permille=command[i],
                                   change_permille=command[i]-command[i-1], pwm_ticks=r["pwm_delta_ticks"],
                                   rate_limited=r["rate_limited"], saturated=r["saturated"],
                                   in_band=int(streak > 0), consecutive=streak))
    return entries, intervals, detail


def group_key(pair):
    return (f"challenge-{pair.scale:.2f}" if pair.cohort == "challenge"
            else f"{pair.cohort}-{pair.condition}")


def aggregate_results(pairs, digit_rows):
    by_id = {p.key: p for p in pairs}
    sets = {}
    for r in digit_rows:
        sets.setdefault(group_key(by_id[r["pair_id"]]), {}).setdefault(r["mode"], []).append(r)
    groups, contrasts = {}, []
    for name, modes in sets.items():
        groups[name] = {}
        for mode, rows in modes.items():
            require(len(rows) == 100, f"Unbalanced group {name} {mode}")
            groups[name][mode] = describe(rows)
        for p in pairs:
            if group_key(p) != name:
                continue
            stats = {m: describe([r for r in modes[m] if r["pair_id"] == p.key]) for m in SETTINGS}
            a, b = stats["M2"], stats["M2R"]
            contrasts.append(dict(source="synthetic", group=name, pair_id=p.key,
                                  reference_mae_adc=a["mae_adc"], revised_mae_adc=b["mae_adc"],
                                  reduction_adc=round(a["mae_adc"]-b["mae_adc"], 3),
                                  reference_returns=a["recovered"], revised_returns=b["recovered"],
                                  opportunities=b["recovery_opportunities"],
                                  variation_change_permille=round(b["variation_permille"]-a["variation_permille"], 3)))
    return groups, contrasts


def match_intervals(pairs, intervals):
    """Report gains and losses separately, including travel clipping among misses."""
    by_pair = {p.key: group_key(p) for p in pairs}
    by_key = {}
    for r in intervals:
        if r["mode"] in SETTINGS:
            k = r["pair_id"], r["finger"], r["start_ms"]
            pair = by_key.setdefault(k, {})
            require(r["mode"] not in pair, "Duplicate return opportunity")
            pair[r["mode"]] = r
    require(len(by_key) == 3600, "Expected 3600 matched intervals")
    counts, changes = {}, []
    for (key, digit, ms), modes in by_key.items():
        group = by_pair[key]
        a, b = modes["M2"], modes["M2R"]
        summary = counts.setdefault(group, dict(both=0, gained=0, lost=0, neither=0,
                                               revised_misses_with_travel_clipping=0))
        outcome = ("both" if a["returned"] else "gained") if b["returned"] else (
            "lost" if a["returned"] else "neither")
        summary[outcome] += 1
        if not b["returned"] and b["saturated_ticks"]:
            summary["revised_misses_with_travel_clipping"] += 1
        if outcome in ("gained", "lost"):
            changes.append(dict(source="synthetic", group=group, pair_id=key, finger=digit, start_ms=ms,
                                outcome=outcome, m2_longest=a["longest_run_samples"],
                                m2r_longest=b["longest_run_samples"], m2r_saturated_ticks=b["saturated_ticks"]))
    return counts, changes


def metadata(groups, counts):
    return dict(source="synthetic", reference_commit="7017d211d0d2bdf8836d970b3ce58befe26ffeff",
                challenge_seed=CHALLENGE_SEED, scoring=dict(target=TARGET, band=DEADBAND,
                    consecutive=SETTLE_SAMPLES, hold_ms=HOLD_MS, release_ms=RELEASE_MS,
                    tick_ms=TICK_MS, edges_ms=EDGES, frames=FRAMES),
                controllers={m: dict(smoothing=v[0], control_band=v[1], divisor=v[2])
                             for m, v in SETTINGS.items()}, groups=groups, paired_returns=counts)


def replay_payload(meta, panels, rotation, probes, changes, sweep):
    return json.dumps(dict(meta=meta, panels=panels, rotation=rotation, repeat=REPEAT,
                           probes=probes, changes=changes, sweep=sweep),
                      allow_nan=False, separators=(",", ":")).replace("<", "\\u003c")


def replay_panel(pair, traces):
    return dict(spec=pair.spec(), group=group_key(pair),
                modes={mode: [compact([point(r) for r in digits[d]]) for d in NAMES]
                       for mode, digits in traces.items()})
