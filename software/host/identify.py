"""Identify contact parameters in the synthetic forward model from M0 observations.

The estimator receives (travel_mm, fsr_adc) only. It never reads a true gap,
stiffness, pulse schedule, model load, resistance, or another controller's data.
"""

import csv
import math
from statistics import mean, median

from sim.model import CURVE, FIX, SPEC, TICK_MS, fsr_ohm

# Margins exceed the synthetic unloaded noise and the largest jitter step.
LOADED_ADC = 30
EDGE_ADC = 12
FIRST_LOAD = CURVE[0][0] * 0.00980665
LEVELS = 1 << SPEC["adc_bits"]


def observations(path, digits, cycles, cycle_ms, start_ms, stop_ms):
    """Restrict inputs at the boundary, with timestamps in local scene time."""
    out = {(i, d): [] for i in range(1, cycles + 1) for d in digits}
    with path.open(encoding="utf-8", newline="") as stream:
        for r in csv.DictReader(stream):
            if r["mode"] != "M0":
                continue
            scene = int(r["cycle"])
            ms = int(r["t_ms"]) - (scene - 1) * cycle_ms
            if not start_ms <= ms < stop_ms:
                continue
            key = scene, r["finger"]
            if (key not in out or r["source"] != "synthetic" or
                    ms != start_ms + len(out[key]) * TICK_MS):
                raise ValueError("Unexpected M0 observation or timestamp")
            x, y = float(r["travel_mm"]), int(r["fsr_adc"])
            if not math.isfinite(x) or x < 0 or not 0 <= y < 800:
                raise ValueError("Invalid M0 observation")
            out[key].append((x, y))
    if any(len(v) * TICK_MS != stop_ms - start_ms for v in out.values()):
        raise ValueError("Incomplete M0 observations")
    return out


def response(compression, stiffness):
    """Continuous bin centre approximation to the forward ADC transfer curve."""
    r = fsr_ohm(max(0.0, compression) * stiffness)
    return max(0.0, LEVELS * FIX["divider_ohm"] / (FIX["divider_ohm"] + r) - 0.5)


def loaded_ramp(points):
    first = next((i for i, (_, y) in enumerate(points) if y >= LOADED_ADC), None)
    if (not first or len(points) - first < 5 or
            any(y < LOADED_ADC for _, y in points[first:]) or
            any(a[0] > b[0] for a, b in zip(points, points[1:]))):
        raise ValueError("An increasing ramp through the sensor threshold is required")
    if points[-1][0] - points[first][0] < 0.25:
        raise ValueError("Insufficient travel to estimate stiffness")
    return points[first-1][0], points[first:]


def fit_digit(ramp, stiffness):
    """The first loaded sample brackets the unknown gap for each candidate k."""
    before, values = ramp
    low = max(0.0, before - FIRST_LOAD / stiffness)
    high = values[0][0] - FIRST_LOAD / stiffness
    if high <= low:
        return math.inf, None

    def loss(gap):
        return sum((response(x - gap, stiffness) - y) ** 2 for x, y in values)

    # Golden-section search inside the first-crossing bracket.
    ratio = (math.sqrt(5.0) - 1.0) / 2
    a, b = high - (high - low) * ratio, low + (high - low) * ratio
    fa, fb = loss(a), loss(b)
    for _ in range(14):
        if fa < fb:
            high, b, fb = b, a, fa
            a = high - (high - low) * ratio
            fa = loss(a)
        else:
            low, a, fa = a, b, fb
            b = low + (high - low) * ratio
            fb = loss(b)
    return min((fa, a), (fb, b))


def fit_scene(series):
    """Fit a common stiffness and one gap per digit by minimizing ADC residuals."""
    ramps = {d: loaded_ramp(v) for d, v in series.items()}
    if len(ramps) != 5:
        raise ValueError("Expected five M0 ramps")

    def objective(k):
        fitted = {d: fit_digit(ramp, k) for d, ramp in ramps.items()}
        return sum(x[0] for x in fitted.values()), k, fitted

    best = min(objective(n / 100) for n in range(40, 121, 2))
    for step in (0.002, 0.0002):
        best = min(objective(round(best[1] + i * step, 6)) for i in range(-10, 11)
                   if 0.40 <= round(best[1] + i * step, 6) <= 1.20)
    cost, k, fitted = best
    if not math.isfinite(cost) or k in (0.4, 1.2):
        raise ValueError("Unidentified stiffness or boundary optimum")
    return {d: dict(gap_mm=round(gap, 6), stiffness_n_per_mm=k, n_loaded=len(ramps[d][1]),
                    fit_rmse_adc=round(math.sqrt(sse / len(ramps[d][1])), 4))
            for d, (sse, gap) in fitted.items()}


def estimate_contacts(ramps):
    output = {}
    for scene in sorted({idx for idx, _ in ramps}):
        fit = fit_scene({d: obs for (idx, d), obs in ramps.items() if idx == scene})
        output.update({(scene, d): values for d, values in fit.items()})
    return output


def detect_edges(signals):
    """Cross-channel median steps isolate changes common to the virtual surface."""
    if not signals or len(set(map(len, signals))) != 1 or not signals[0]:
        raise ValueError("Expected equal-length HOLD signals")
    return [t for t in range(1, len(signals[0]))
            if abs(median(y[t] - y[t-1] for y in signals)) >= EDGE_ADC]


def estimate_steps(held, contacts, start_ms):
    if set(held) != set(contacts):
        raise ValueError("Unmatched M0 calibration and disturbance records")
    signals = [[y for _, y in samples] for samples in held.values()]
    breaks = [0, *detect_edges(signals), len(signals[0])]
    segments = []
    for begin, end in zip(breaks, breaks[1:]):
        if end - begin < 5:
            raise ValueError("Disturbance plateau is too short")
        obs = []
        for key, series in held.items():
            cal = contacts[key]
            region = series[begin:end]
            x = mean(p[0] for p in region)
            y = mean(p[1] for p in region)
            obs.append((x - cal["gap_mm"], cal["stiffness_n_per_mm"], y))

        def score(delta):
            return mean((response(x - delta, k) - y) ** 2 for x, k, y in obs)

        delta = min((i / 100 for i in range(-150, 151)), key=score)
        if abs(delta) == 1.5:
            raise ValueError("Disturbance estimate reached search boundary")
        delta = min((round(delta + i / 10000, 4) for i in range(-100, 101)), key=score)
        if begin == 0:
            origin = delta
        segments.append(dict(source="synthetic", start_ms=start_ms + begin * TICK_MS,
                             end_ms=start_ms + end * TICK_MS,
                             estimated_delta_mm=round(delta - origin, 4),
                             fit_rmse_adc=round(math.sqrt(score(delta)), 4)))
    return segments


def displacement(segments, condition, ms):
    if condition == "steady":
        return 0.0
    if condition != "disturbed":
        raise ValueError("Unknown reconstruction condition")
    return next((s["estimated_delta_mm"] for s in segments if s["start_ms"] <= ms < s["end_ms"]), 0.0)
