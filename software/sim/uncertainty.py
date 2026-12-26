"""Offline stress model. Sensor errors enter before the controller, after plant sampling."""

from collections import deque
from dataclasses import dataclass
from itertools import product
import random

from host.metrics import EDGES, START, END, recovery, variation
from host.refinement import DATA, NAMES, records, require
from sim.model import FINGERS, TICK_MS, Finger

FRAMES = 650
SCALES = (1.0, 1.25, 1.5, 1.75, 2.0, 2.25)
DEVELOPMENT = 40214
VALIDATION = 40215
# Half-width (ADC), counts per increment, command history (ticks), prediction gain.
ORIGINAL = (10, 12, 1, 0)
PREDICT = (6, 10, 4, 2)
SETTINGS = {"M2R": ORIGINAL, "M2P": PREDICT}
CANDIDATES = (ORIGINAL, *product((4, 6, 8), (6, 10), (2, 4), (1, 2)))
# Noise half-range (ADC), final ramp offset (ADC) and fixed transport delay (ticks).
FACTORIAL = tuple(product((0, 8), (0, -12, 12), (0, 2)))
STRESSES = FACTORIAL + ((16, 0, 0), (0, 0, 4))
SCREEN = ((0, 0, 0), (8, 0, 0), (0, 0, 4), (8, -12, 2), (8, 12, 2))


@dataclass(frozen=True)
class Placement:
    key: str
    phase: int
    k: float
    gaps: tuple
    seed: int

    def finger(self, index):
        return Finger(FINGERS[index], self.phase, contact=(self.gaps[index], self.k))


def geometries(seed):
    from reconstruct import schedule

    fit = {
        (int(r["cycle"]), r["finger"]): {key: float(r[key]) for key in ("gap_mm", "stiffness_n_per_mm")}
        for r in records(DATA / "reconstruction/contacts.csv")
    }
    items = [
        Placement(
            f"{r['profile_id']}-{r['repeat']}",
            r["jitter_phase"],
            r["stiffness_n_per_mm"],
            tuple(r[f"gap_{d}_mm"] for d in NAMES),
            seed,
        )
        for r in schedule(fit, seed)
        if r["mode"] == "M2" and r["condition"] == "disturbed"
    ]
    require(len(items) == len({p.key for p in items}) == 20, "Placement balance")
    return sorted(items, key=lambda p: p.key)


def gap(tick, scale):
    if 160 <= tick < 260:
        return round(0.6515 * scale, 7)
    if 350 <= tick < 450:
        return round(-0.5494 * scale, 7)
    return 0.0


def sensor_seed(placement, index):
    # A shared draw per acquisition instant, across controllers, amplitudes and stress levels.
    return 1000 * placement.seed + 10 * placement.phase + index


class Sensor:
    def __init__(self, stress, seed):
        self.noise, self.drift, delay = stress
        self.rng = random.Random(seed)
        self.history = deque(maxlen=delay + 1)

    def sample(self, tick, raw):
        # Round a linear bias ramp to the nearest count, with ties to even.
        bias = round(self.drift * min(END - START, max(0, tick - START)) / (END - START))
        noise = self.rng.randrange(-self.noise, self.noise + 1) if self.noise else 0
        value = max(0, min(1023, raw + noise + bias))
        self.history.append(value)
        return self.history[0]  # first acquired sample fills the delay line


class Feedback:
    """Fault-free Python reference used to screen candidates and cross-check native runs."""

    def __init__(self, settings):
        self.band, self.divisor, self.horizon, self.gain = settings
        self.u = self.above = self.q = 0
        self.contact = self.anchor = None

    def step(self, tick, raw):
        if not 0 <= raw < 800:
            raise ValueError("Stress simulation left the nominal sensor range")
        if tick >= END:
            self.u = max(0, self.u - 10)
            return self.u, -1, 0
        if self.anchor is None:
            self.above = self.above + 1 if raw >= 300 else 0
            if self.above == 3:
                self.contact = tick
                self.anchor = self.u
                self.q = 16 * raw
                self.history = deque([self.u] * self.horizon, maxlen=self.horizon)
                return self.u, raw, 0
            require(self.u < 600, "Missing contact")
            self.u += 10
            return self.u, -1, 0
        self.q = (self.q + 16 * raw + 1) // 2
        filtered = (self.q + 8) // 16
        # Predict the residual response to the applied motion, not the requested motion.
        error = 400 - filtered - self.gain * (self.u - self.history[0])
        self.history.append(self.u)
        magnitude = (max(0, abs(error) - self.band) + self.divisor - 1) // self.divisor
        proposed = self.u + min(magnitude, 3) * (1 if error > 0 else -1)
        self.u = max(20, self.anchor - 70, min(600, self.anchor + 70, proposed))
        return self.u, filtered, int(magnitude > 3) + 2 * int(self.u != proposed)


def rollout(p, finger, stress, scale, settings, frames=FRAMES):
    plant, controller = p.finger(finger), Feedback(settings)
    sensor = Sensor(stress, sensor_seed(p, finger))
    out = []
    for i in range(frames):
        y, load, _, _ = plant.read(i * TICK_MS, gap(i, scale))
        reading = sensor.sample(i, y)
        command, filtered, flags = controller.step(i, reading)
        out.append((y, reading, command, filtered, flags))
        plant.servo.advance(command, load)
    require(controller.contact is not None and controller.contact < START, "Late confirmation")
    if frames == FRAMES:
        require(controller.u == 0 and plant.servo.angle <= 0.1, "Incomplete release")
    return out, controller.contact


def delays(values):
    ticks = [ms // TICK_MS for ms in EDGES] + [END]
    return [recovery(values, a, b) for a, b in zip(ticks, ticks[1:])]


def screen():
    """Exploratory search on two repeats per profile from the prior sensitivity study."""
    placements = [p for p in geometries(DEVELOPMENT) if p.key.endswith(("-1", "-3"))]
    rows = []
    for config in CANDIDATES:
        mae = band = hits = moves = clean_hits = clean_tail = total = 0
        for p, digit, scale, stress in product(placements, range(5), (1.0, 1.5, 2.0), SCREEN):
            trace, _ = rollout(p, digit, stress, scale, config, END)
            raw, _, u, _, _ = zip(*trace)
            err = [abs(v - 400) for v in raw[START:]]
            mae += sum(err)
            band += sum(e <= 12 for e in err)
            returned = sum(v is not None for v in delays(raw))
            hits += returned
            moves += variation(u[START:])
            if stress == SCREEN[0]:
                clean_hits += returned
                clean_tail += sum(variation(u[b - 30 : b]) for b in (160, 260, 350, 450, END))
            total += 1
        rows.append(
            dict(
                source="synthetic",
                half_width=config[0],
                divisor=config[1],
                history=config[2],
                gain=config[3],
                finger_cycles=total,
                returns=hits,
                clean_returns=clean_hits,
                clean_tail_motion=clean_tail,
                mae=round(mae / (500 * total), 5),
                in_band_pct=round(band / (5 * total), 5),
                variation=round(moves / total, 5),
            )
        )
    return choose(rows)


def choose(rows):
    """Constrain clean performance and mean motion, then maximize qualifying intervals."""
    base = rows[0]
    for r in rows:
        r["eligible"] = int(
            r["clean_returns"] >= base["clean_returns"]
            and r["clean_tail_motion"] == 0
            and r["variation"] <= base["variation"]
        )
    best = min((r for r in rows if r["eligible"]), key=lambda r: (-r["returns"], r["mae"]))
    for r in rows:
        r["selected"] = int(r is best)
    require(
        tuple(best[k] for k in ("half_width", "divisor", "history", "gain")) == PREDICT,
        "Screen no longer selects the compiled configuration",
    )
    return rows
