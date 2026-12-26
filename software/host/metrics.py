"""Paired synthetic outcomes. All ADC statistics use raw samples from the common HOLD window."""

from statistics import mean, median

from sim.experiment import CONDITIONS, HOLD_MS, MODES, RELEASE_MS, TARGET, DEADBAND, PULSES
from sim.model import FINGERS, FIX, TICK_MS

EDGES = tuple(edge for start, end, _ in PULSES for edge in (start, end))
START, END = HOLD_MS // TICK_MS, RELEASE_MS // TICK_MS
SETTLE_SAMPLES = 10


def variation(commands):
    return sum(abs(b - a) for a, b in zip(commands, commands[1:]))


def recovery(adcs, start, end):
    """Start time of the first 200 ms run in band, relative to the edge. Keep misses."""
    consecutive = 0
    for i in range(start, end):
        consecutive = consecutive + 1 if abs(adcs[i] - TARGET) <= DEADBAND else 0
        if consecutive == SETTLE_SAMPLES:
            return (i - start - SETTLE_SAMPLES + 1) * TICK_MS
    return None


def measures(adcs, commands, condition):
    """Inputs include approach and release, indexed in cycle-local ticks."""
    samples = adcs[START:END]
    hold = commands[START:END]
    errors = [abs(x - TARGET) for x in samples]
    edges = [ms // TICK_MS for ms in EDGES] if condition == "disturbed" else []
    boundaries = [*edges, END]
    out = dict(hold_min_adc=min(samples), hold_max_adc=max(samples),
               mae_adc=round(mean(errors), 4),
               in_band_pct=round(100 * sum(e <= DEADBAND for e in errors) / len(samples), 3),
               below_300_ms=TICK_MS * sum(x < 300 for x in samples),
               hold_min_permille=min(hold), hold_max_permille=max(hold),
               variation_permille=variation(hold),
               max_tail_variation_permille=max(variation(commands[b-30:b]) for b in boundaries))
    for ms in EDGES:
        out[f"recovery_{ms}_ms"] = None
    for ms, i, j in zip(EDGES, edges, boundaries[1:]):
        out[f"recovery_{ms}_ms"] = recovery(adcs, i, j)
    return out


def summarize(trace, base, condition):
    adc = [int(r["fsr_adc"]) for r in trace]
    command = [int(r["command_permille"]) for r in trace]
    ticks = trace[START:END]
    base = dict(base)
    anchor = base.pop("held_permille")
    return dict(**base, condition=condition, anchor_permille=anchor,
                **measures(adc, command, condition),
                rate_limited_ticks=sum(r["rate_limited"] == "1" for r in ticks),
                saturated_ticks=sum(r["saturated"] == "1" for r in ticks))


def aggregate(rows):
    """Equal weight per finger-cycle, not a count of independent physical trials."""
    delays = [r[f"recovery_{ms}_ms"] for r in rows if r["condition"] == "disturbed" for ms in EDGES]
    hits = [v for v in delays if v is not None]
    return dict(finger_cycles=len(rows),
                **{key: round(mean(r[key] for r in rows), 3)
                   for key in ("mae_adc", "in_band_pct", "below_300_ms", "variation_permille")},
                min_adc=min(r["hold_min_adc"] for r in rows), max_adc=max(r["hold_max_adc"] for r in rows),
                max_tail_variation_permille=max(r["max_tail_variation_permille"] for r in rows),
                rate_limited_ticks=sum(r["rate_limited_ticks"] for r in rows),
                saturated_ticks=sum(r["saturated_ticks"] for r in rows),
                recovery_opportunities=len(delays), recovered=len(hits),
                recovery_median_ms=median(hits) if hits else None,
                recovery_max_ms=max(hits) if hits else None)


def paired_scenes(rows, cycles):
    """Aggregate digits *within* a matched scene before contrasting controllers."""
    by_key = {(r["condition"], r["cycle"], r["mode"], r["finger"]): r for r in rows}
    size = len(CONDITIONS) * cycles * len(MODES) * len(FINGERS)
    if len(rows) != size or len(by_key) != size:
        raise ValueError("Unpaired or duplicated finger cycles")
    offsets = FIX["gap_offsets_mm"]
    output = []
    for condition in CONDITIONS:
        for cycle in range(1, cycles + 1):
            stiffness, offset = divmod(cycle - 1, len(offsets))
            scene = dict(source="synthetic", condition=condition, cycle=cycle,
                         stiffness_n_per_mm=FIX["contact_n_per_mm_of_tendon"][stiffness],
                         gap_offset_mm=offsets[offset])
            for mode in MODES:
                try:
                    digits = [by_key[condition, cycle, mode, ch["name"]] for ch in FINGERS]
                except KeyError as missing:
                    raise ValueError(f"Missing matched observation {missing}") from missing
                scene[mode + "_mae_adc"] = round(mean(d["mae_adc"] for d in digits), 4)
            scene["M1_minus_M2_mae_adc"] = round(scene["M1_mae_adc"] - scene["M2_mae_adc"], 4)
            output.append(scene)
    return output
