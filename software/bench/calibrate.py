"""Characterize installed sensors against known loads without publishing a force conversion."""

from collections import defaultdict
import math
from statistics import mean, median, stdev

from bench.capture import DIGITS, verified
from bench.files import digest, inside, integer, label, need, number, read, save, write_json

SEGMENTS = (
    "capture",
    "finger",
    "partition",
    "repeat",
    "direction",
    "reference_n",
    "first",
    "stop",
    "standard_id",
)
DIRECTIONS = ("up", "down")


def analyze(sheet, finger="all"):
    entries = read(sheet, SEGMENTS)
    captures, sources, boards, standards = {}, set(), set(), set()
    observations, occupied, trials = [], defaultdict(list), defaultdict(list)
    traces = {}
    for r in entries:
        d, split = r["finger"], r["partition"]
        need(d in DIGITS and split in ("fit", "validation", "remount"), "Unknown finger or partition")
        path = inside(sheet.parent, r["capture"])
        if path not in captures:
            captures[path] = verified(path)
        info, rows = captures[path]
        sources.add(info["source"])
        boards.add(info["hardware_revision"])
        standards.add(label(r["standard_id"]))
        need(
            len(sources) == len(boards) == len(standards) == 1,
            "Mixed input provenance, board or load standard",
        )
        first, stop = integer(r["first"]), integer(r["stop"])
        need(stop <= len(rows) and stop - first >= 50, "Require at least 50 steady samples per segment")
        # A physical exposure belongs to a single segment even if the capture was copied.
        key = info["sha256"]["frames.bin"]
        need(all(stop <= a or first >= b for a, b in occupied[key]), "Overlapping capture segments")
        occupied[key].append((first, stop))
        n = number(r["reference_n"])
        rep, direction = integer(r["repeat"], 1), r["direction"]
        need(direction in DIRECTIONS, "Unknown loading direction")
        values = [int(row[d]) for row in rows[first:stop]]
        need(max(values) < 1023 and (n == 0 or min(values) > 0), "Clipped loaded response")
        t = [int(row["elapsed_ms"]) for row in rows[first:stop]]
        obs = dict(
            source=info["source"],
            session=info["session"],
            mount=info["mount"],
            **r,
            raw_sha256=key,
            samples=len(t),
            duration_ms=t[-1] - t[0],
            median_adc=median(values),
            sd_adc=round(stdev(values), 4),
            drift_adc=round(mean(values[-10:]) - mean(values[:10]), 4),
            min_adc=min(values),
            max_adc=max(values),
        )
        observations.append(obs)
        trials[d, split, rep].append((direction, n, obs))
        traces[len(observations)] = values
    required = set(DIGITS if finger == "all" else [finger])
    need(required and {k[0] for k in trials} == required, "Provide all requested fingers only")
    curves, diagnostics = [], []
    for d in sorted(required):
        runs = {k[1:]: v for k, v in trials.items() if k[0] == d}
        parts = [k[0] for k in runs]
        need(parts.count("fit") >= 2 and "validation" in parts, "Need two fit sweeps and a held-out sweep")
        fit_mounts = {obs["mount"] for (s, _), v in runs.items() if s == "fit" for _, _, obs in v}
        need(len(fit_mounts) == 1, "Fit requires one installed mount")
        levels = sorted({n for (s, _), v in runs.items() if s == "fit" for _, n, _ in v})
        need(len(levels) >= 3 and levels[0] == 0, "Require zero and two or more positive levels")
        order = [("up", n) for n in levels] + [("down", n) for n in reversed(levels)]
        hyst = []
        for (split, rep), trial in runs.items():
            need([(a, b) for a, b, _ in trial] == order, "Incomplete or out-of-order load sweep")
            need(len({o["mount"] for _, _, o in trial}) == 1, "Mount changed inside sweep")
            need((trial[0][2]["mount"] in fit_mounts) == (split != "remount"), "Incorrect mount partition")
            for (a, n, o), (b, m, p) in zip(trial, trial[1:]):
                if o["raw_sha256"] == p["raw_sha256"]:
                    need(int(o["stop"]) <= int(p["first"]), "Reversed segment chronology")
                if a == b:
                    need(
                        (o["median_adc"] < p["median_adc"])
                        if a == "up"
                        else (o["median_adc"] > p["median_adc"]),
                        "Nonmonotone mounted response",
                    )
            hyst.extend(
                abs(o["median_adc"] - p["median_adc"])
                for (_, _, o), (_, _, p) in zip(trial[: len(levels)], reversed(trial))
            )
        fitted = {}
        for n in levels:
            values = [o for (s, _), trial in runs.items() if s == "fit" for _, v, o in trial if v == n]
            fitted[n] = median(o["median_adc"] for o in values)
            curves.append(
                dict(
                    source=values[0]["source"],
                    finger=d,
                    mount=values[0]["mount"],
                    reference_n=n,
                    fit_median_adc=fitted[n],
                    fit_sd_between_segments_adc=round(stdev(o["median_adc"] for o in values), 4),
                    **{
                        a + "_adc": median(o["median_adc"] for o in values if o["direction"] == a)
                        for a in DIRECTIONS
                    },
                )
            )
        span = fitted[levels[-1]] - fitted[0]
        need(span > 0, "Empty range")
        errors = defaultdict(list)
        for (split, _), trial in runs.items():
            for _, n, obs in trial:
                err = obs["median_adc"] - fitted[n]
                obs["residual_adc"] = err
                obs["normalized_response"] = round((obs["median_adc"] - fitted[0]) / span, 6)
                errors[split].append(err)

        def rmse(split):
            return round(math.sqrt(mean(x * x for x in errors[split])), 4) if errors[split] else None

        items = [r for r in observations if r["finger"] == d]
        diagnostics.append(
            dict(
                source=items[0]["source"],
                finger=d,
                mount=items[0]["mount"],
                zero_adc=fitted[0],
                span_adc=span,
                highest_reference_n=levels[-1],
                max_zero_sd_adc=max(r["sd_adc"] for r in items if float(r["reference_n"]) == 0),
                max_abs_drift_adc=max(abs(r["drift_adc"]) for r in items),
                max_hysteresis_adc=max(hyst),
                held_out_rmse_adc=rmse("validation"),
                remount_rmse_adc=rmse("remount"),
                force_conversion_approved=False,
            )
        )
    return observations, curves, diagnostics, traces


def plot(digit, data, curves, series):
    # Hand-drawn axes are fixed in ADC units so held-out excursions stay visible.
    elements = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1020 440" role="img">',
        '<rect width="1020" height="440" fill="white"/>',
        '<g font-family="Helvetica, sans-serif" fill="#11151a">',
    ]

    def text(x, y, t, size=13):
        elements.append(f'<text x="{x}" y="{y}" font-size="{size}">{t}</text>')

    def line(coords, color, dash="", width=1.5):
        pts = " ".join(f"{x:.2f},{y:.2f}" for x, y in coords)
        elements.append(
            f'<polyline points="{pts}" fill="none" stroke="{color}" '
            f'stroke-width="{width}" stroke-dasharray="{dash or "none"}"/>'
        )

    def y(v):
        return 351 - v * 265 / 1023

    text(42, 37, f"{digit.capitalize()}   /   {data[0]['source']}   /   ADC counts", 22)
    text(62, 69, "Raw segments in sheet order and 0.5 EWMA")
    text(601, 69, "Fit medians by reference load")
    for value in (0, 256, 512, 768, 1023):
        text(14, y(value) + 4, str(value))
        for left, right in ((62, 532), (601, 970)):
            line([(left, y(value)), (right, y(value))], "#d4e9f7")
    keys = [i for i, r in enumerate(data, 1) if r["finger"] == digit]
    count = sum(len(series[i]) for i in keys)
    offset = 0
    for i in keys:
        raw = series[i]
        filtered, a = [], raw[0]
        for v in raw:
            a = (a + v) / 2
            filtered.append(a)
        for values, c in ((raw, "#81b9de"), (filtered, "#11151a")):
            line([(62 + 470 * (j + offset) / (count - 1), y(v)) for j, v in enumerate(values)], c, width=1)
        offset += len(raw)
    fit = [c for c in curves if c["finger"] == digit]
    max_load = fit[-1]["reference_n"]
    for key, color, dash in (("up_adc", "#11151a", ""), ("down_adc", "#569dd1", "5 3")):
        line([(601 + 369 * c["reference_n"] / max_load, y(c[key])) for c in fit], color, dash, 2.5)
    text(62, 375, "0")
    text(454, 375, str(count) + " samples")
    text(601, 375, "0 N")
    text(914, 375, f"{max_load:g} N")
    text(62, 411, "Blue shows raw counts. Black shows the smoothed trace.")
    text(601, 411, "Solid loading   /   Dashed unloading")
    return "\n".join(elements + ["</g></svg>", ""])


def calibrate(sheet, out, finger="all"):
    observations, curves, diagnostic, traces = analyze(sheet, finger)
    out.mkdir(parents=True, exist_ok=False)
    save(out / "segments.csv", observations)
    save(out / "response.csv", curves)
    save(out / "diagnostics.csv", diagnostic)
    for row in diagnostic:
        d = row["finger"]
        (out / (d + ".svg")).write_text(plot(d, observations, curves, traces), encoding="utf-8")
    write_json(
        out / "manifest.json",
        dict(
            source=observations[0]["source"],
            sheet_sha256=digest(sheet),
            force_conversion_approved=False,
            outputs={f.name: digest(f) for f in sorted(out.iterdir())},
        ),
    )
