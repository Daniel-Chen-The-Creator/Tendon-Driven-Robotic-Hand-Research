"""Diagnostic static envelope for a fixed contact anchor, not an actuator recommendation."""

from collections import defaultdict
import math

from host.refinement import records, require
from sim.model import FIX, SPEC, TICK_US, adc_count, fsr_ohm, pwm_delta
from sim.uncertainty import gap


def envelope(gap_mm, stiffness, anchor, trim=70):
    """Generous bounds after settling, including servo tolerance and either jitter extreme."""
    values = []
    for command, sign in ((max(20, anchor - trim), -1), (min(600, anchor + trim), 1)):
        angle = (pwm_delta(command) * TICK_US + sign * SPEC["deadband_us"]) / FIX["relative_us_per_deg"]
        travel = max(0.0, FIX["effective_radius_mm"] * math.radians(angle) - FIX["slack_mm"])
        n = max(0.0, travel - gap_mm) * stiffness
        values.append(adc_count(fsr_ohm(n), sign * FIX["jitter_counts"]))
    return tuple(values)


def pooled(folder):
    """Use continuous overlap only as a necessary condition for a settled return."""
    pairs = {p["pair_id"]: p for p in records(folder / "pairs.csv")}
    layouts = {p["placement"]: p for p in records(folder / "placements.csv")}
    anchors = {
        (r["pair_id"], r["mode"], r["finger"]): int(r["anchor"]) for r in records(folder / "digits.csv")
    }
    stats = defaultdict(
        lambda: dict(
            intervals=0,
            missed=0,
            missed_with_travel_clip=0,
            misses_outside=0,
            passes_outside=0,
            below=0,
            above=0,
            misses_outside_hypothetical_90=0,
        )
    )
    for r in records(folder / "intervals.csv"):
        key, mode, d = r["pair_id"], r["mode"], r["finger"]
        pair = pairs[key]
        placement = layouts[pair["placement"]]
        anchor = anchors[key, mode, d]
        g = float(placement["gap_" + d]) + gap(int(r["start_ms"]) // 20, float(pair["scale"]))
        k = float(placement["stiffness"])
        lo, hi = envelope(g, k, anchor)
        wide_lo, wide_hi = envelope(g, k, anchor, 90)
        missed = not r["plant_onset_ms"]
        possible = lo <= 412 and hi >= 388
        v = stats[pair["group"], mode]
        v["intervals"] += 1
        v["missed"] += missed
        v["missed_with_travel_clip"] += missed and int(r["travel_clips"]) > 0
        v["misses_outside"] += missed and not possible
        v["passes_outside"] += (not missed) and not possible
        v["below"] += hi < 388
        v["above"] += lo > 412
        v["misses_outside_hypothetical_90"] += missed and (wide_lo > 412 or wide_hi < 388)
    require(
        len(stats) == 168 and all(r["intervals"] == 400 for r in stats.values()), "Incomplete reach table"
    )
    return [dict(source="synthetic", group=k, mode=m, **v) for (k, m), v in stats.items()]
