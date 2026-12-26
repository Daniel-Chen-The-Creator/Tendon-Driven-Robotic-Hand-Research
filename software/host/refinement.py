"""Paired M2 and M2R experiment design. The original studies remain read-only."""

import csv
from dataclasses import dataclass
import hashlib
from itertools import product
from pathlib import Path

from host.identify import displacement
from host.metrics import EDGES, END, aggregate, measures
from host.sweep import AMPLITUDES
from host.validate import reference_update
from sim.experiment import CONDITIONS, DEADBAND, HOLD_MS, PULSES, RELEASE_MS, TARGET
from sim.model import FINGERS, TICK_MS, Finger, pwm_delta

BASE = Path(__file__).resolve().parents[2]
DATA = BASE / "results/simulation"
ARCHIVE = BASE / "docs/reports/archive/7017d21/data.sha256"
ARCHIVE_HASH = "8314ca16cc17c19264c14639068d4106a4f60f618bacca9e3af8516e27ca6b89"
DEST = DATA / "refinement"
NAMES = [d["name"] for d in FINGERS]
ALL_MODES = ("M0", "M1", "M2", "M2R")
CASES = {"SIM-058": "ring", "SIM-070": "middle"}
CHALLENGE_SEED = 40214
# Integer EWMA denominator, internal feedback half-width, gain divisor.
ORIGINAL = (4, 12, 32)
REVISED = (2, 10, 12)
SETTINGS = {"M2": ORIGINAL, "M2R": REVISED}
CANDIDATES = tuple(product((4, 2), (12, 10, 8), (32, 24, 16, 12, 8)))


def require(condition, message):
    if not condition:
        raise ValueError(message)


def records(path):
    with path.open(encoding="utf-8", newline="") as stream:
        yield from csv.DictReader(stream)


def verify_originals():
    require(hashlib.sha256(ARCHIVE.read_bytes()).hexdigest() == ARCHIVE_HASH, "Original data manifest")
    for line in ARCHIVE.read_text(encoding="utf-8").splitlines():
        digest, path = line.split("  ", 1)
        require(hashlib.sha256((BASE / path).read_bytes()).hexdigest() == digest, f"Changed input {path}")


@dataclass(frozen=True)
class Pair:
    cohort: str
    placement: str
    condition: str
    phase: int
    stiffness: float
    gaps: tuple
    scale: float
    steps: tuple
    ids: dict

    @property
    def key(self):
        return self.ids["M2"]

    def contacts(self):
        return {name: (gap, self.stiffness) for name, gap in zip(NAMES, self.gaps)}

    def spec(self):
        return dict(source="synthetic", cohort=self.cohort, pair_id=self.key, placement=self.placement,
                    condition=self.condition, scale=self.scale, phase=self.phase,
                    stiffness_n_per_mm=self.stiffness,
                    **{f"gap_{d}_mm": gap for d, gap in zip(NAMES, self.gaps)},
                    **{f"delta_{s['start_ms']}_mm": s["estimated_delta_mm"] for s in self.steps},
                    **{f"id_{mode}": self.ids.get(mode, "") for mode in ALL_MODES})


def steps(changes, scale):
    bounds = (HOLD_MS, *EDGES, RELEASE_MS)
    return tuple(dict(start_ms=a, end_ms=b, estimated_delta_mm=round(scale * v, 7) if scale else 0.0)
                 for a, b, v in zip(bounds, bounds[1:], changes))


def grid_pairs():
    for condition in CONDITIONS:
        scale = float(condition == "disturbed")
        for scene in range(1, 21):
            fingers = [Finger(ch, scene) for ch in FINGERS]
            key = f"G{scene:02d}-" + ("S" if not scale else "D")
            yield Pair("grid", f"G{scene:02d}", condition, scene, fingers[0].stiffness,
                       tuple(f.gap for f in fingers), scale,
                       steps((0.0, PULSES[0][2], 0.0, PULSES[1][2], 0.0), scale),
                       {mode: key + "-" + mode for mode in ALL_MODES})


def placements(plan, changes, challenge=False):
    for r in plan:
        if r["mode"] != "M2" or (challenge and r["condition"] != "disturbed"):
            continue
        key = r["profile_id"] + "-" + str(r["repeat"])
        ids = {v["mode"]: v["trial_id"] for v in plan if v["block"] == r["block"]}
        require(set(ids) == set(ALL_MODES[:3]), "Incomplete randomized block")
        ids["M2R"] = r["trial_id"] + "-R"
        scales = AMPLITUDES if challenge else (float(r["condition"] == "disturbed"),)
        for scale in scales:
            if challenge:
                ids = {m: f"H-{key}-{round(scale*100):03d}-{m}" for m in SETTINGS}
            yield Pair("challenge" if challenge else "reconstructed", key, r["condition"],
                       int(r["jitter_phase"]), float(r["stiffness_n_per_mm"]),
                       tuple(float(r[f"gap_{d}_mm"]) for d in NAMES), scale,
                       steps(changes, scale), ids)


def design(include_challenge=True):
    from reconstruct import schedule
    folder = DATA / "reconstruction"
    events = list(records(folder / "events.csv"))
    require(tuple(int(r["start_ms"]) for r in events) == (HOLD_MS, *EDGES), "Reconstructed edges")
    changes = [float(r["estimated_delta_mm"]) for r in events]
    pairs = [*grid_pairs(), *placements(list(records(folder / "schedule.csv")), changes)]
    if include_challenge:
        fit = {(int(r["cycle"]), r["finger"]): {k: float(r[k]) for k in ("gap_mm", "stiffness_n_per_mm")}
               for r in records(folder / "contacts.csv")}
        pairs.extend(placements(schedule(fit, CHALLENGE_SEED), changes, challenge=True))
    require(len(pairs) == len({p.key for p in pairs}) == (220 if include_challenge else 80),
            "Unbalanced pairs")
    return pairs


def update(settings, q4, raw, previous, anchor):
    smoothing, deadband, divisor = settings
    return reference_update(q4, raw, previous, anchor, divisor,
                            smoothing=smoothing, control_band=deadband)


def rollout(pair, channel, settings, *, skip_ms=None):
    """Python reference. Only the two diagnostic runs omit one command change."""
    plant = Finger(channel, pair.phase, contact=pair.contacts()[channel["name"]])
    anchor = None
    streak = u = q4 = 0
    for tick in range(END if skip_ms is None else EDGES[1] // TICK_MS):
        ms = tick * TICK_MS
        y, load, _, _ = plant.read(ms, displacement(pair.steps, pair.condition, ms))
        require(0 <= y < 800, "Non-nominal ADC during tuning")
        diag = (None, None, 0, 0)
        if anchor is None:
            streak = streak+1 if y >= 300 else 0
            if streak == 3:
                anchor, q4 = u, y*16
            else:
                require(u < 600, "Unconfirmed contact in tuning")
                u += 10
        else:
            q4, requested, diag = update(settings, q4, y, u, anchor)
            if ms != skip_ms:
                u = requested
            else:
                require(requested == u + 1 and pwm_delta(requested) == pwm_delta(u) + 1,
                        "Expected a one-tick increment in the diagnostic run")
        yield ms, y, u, diag
        plant.servo.advance(u, load)


def probe(pair):
    """Counterfactual for the first step only. This is not a controller or a native trial."""
    name = CASES[pair.key]
    channel = FINGERS[NAMES.index(name)]
    skipped = 3600
    for ms, raw, command, diag in rollout(pair, channel, ORIGINAL, skip_ms=skipped):
        if ms >= EDGES[0]:
            yield dict(source="synthetic", pair_id=pair.key, finger=name, t_ms=ms,
                       omitted_increment=int(ms == skipped), raw_adc=raw, filtered_adc=diag[0],
                       command_permille=command, pwm_ticks=pwm_delta(command))


def predicted(pair, channel, settings):
    """Python-only development sweep. No candidate receives disturbance timing."""
    values, commands = [], []
    rate = travel = 0
    for ms, y, u, diag in rollout(pair, channel, settings):
        if ms >= HOLD_MS:
            rate += diag[2]
            travel += diag[3]
        values.append(y)
        commands.append(u)
    return digit_metrics(values, commands, pair.condition, rate, travel)


def digit_metrics(values, commands, condition, rate, travel):
    """Check the final 30 raw samples at each plateau, including pre-step HOLD."""
    tails = (*[ms // TICK_MS for ms in EDGES], END) if condition == "disturbed" else (END,)
    unstable = sum(any(abs(x - TARGET) > DEADBAND for x in values[b-30:b]) for b in tails)
    return dict(condition=condition, **measures(values, commands, condition),
                rate_limited_ticks=rate, saturated_ticks=travel, tails_outside=unstable,
                plateau_count=len(tails))


def describe(rows):
    return dict(**aggregate(rows), tails_outside=sum(r["tails_outside"] for r in rows),
                plateau_count=sum(r["plateau_count"] for r in rows))


def tune(pairs):
    """Use both historical disturbed cohorts. A fresh placement seed is excluded here."""
    chosen = [p for p in pairs if p.cohort in ("grid", "reconstructed") and p.condition == "disturbed"]
    require(len(chosen) == 40, "Expected 40 development placements")
    rows = []
    for setting in CANDIDATES:
        results = [predicted(pair, ch, setting) for pair in chosen for ch in FINGERS]
        rows.append(dict(source="synthetic", smoothing=setting[0], control_band=setting[1],
                         divisor=setting[2], **describe(results)))
    reference = rows[CANDIDATES.index(ORIGINAL)]
    for row in rows:
        row["eligible"] = int(row["recovered"] == row["recovery_opportunities"]
                              and row["saturated_ticks"] == row["max_tail_variation_permille"] == 0
                              and row["tails_outside"] == 0
                              and row["variation_permille"] <= reference["variation_permille"])
    best = min((r for r in rows if r["eligible"]), key=lambda r: r["mae_adc"])
    for row in rows:
        row["selected"] = int(row == best)
    require((best["smoothing"], best["control_band"], best["divisor"]) == REVISED,
            "Selected setting differs from the native M2R configuration")
    return rows
