"""Causal marker acquisition and a shared reference for five M2P feedback loops."""

from collections import deque
from dataclasses import dataclass
from math import isfinite
from random import Random
import subprocess

from host.metrics import START, END
from host.refinement import require
from sim.uncertainty import FRAMES

MISSING = -99999
FIXED = {"F410": 410, "F425": 425, "F455": 455}


@dataclass(frozen=True)
class Acquisition:
    lag: int = 1  # 20 ms periods
    noise_um: int = 50
    blank: tuple = ()  # half-open acquisition tick intervals
    bias_um: int = 0

    def __post_init__(self):
        require(type(self.lag) is int and 1 <= self.lag <= 20, "Invalid sensor delay")
        require(type(self.noise_um) is int and 0 <= self.noise_um <= 1000, "Invalid marker noise")
        require(type(self.bias_um) is int and abs(self.bias_um) <= 2000, "Invalid marker bias")
        require(
            all(type(a) is type(b) is int and 0 <= a < b <= FRAMES for a, b in self.blank),
            "Invalid signal interruption",
        )


class Supervisor:
    """Process measured marker travel only. No force, trial name or future pose is available."""

    def __init__(self):
        self.target = 410
        self.active = False
        self.streak = self.misses = 0

    def step(self, measurement):
        if measurement == MISSING:
            self.misses += 1
            self.streak = 0
            if self.misses >= 3:
                self.active = False
        else:
            require(type(measurement) is int and abs(measurement) <= 50000, "Invalid displacement")
            self.misses = 0
            self.streak = self.streak + 1 if measurement >= 500 else 0
            if self.streak >= 2:
                self.active = True
        requested = 455 if self.active else 410
        self.target += max(-12, min(12, requested - self.target))
        return self.target


class Marker:
    """Acquire a noisy marker before queuing it for later delivery to the observer."""

    def __init__(self, arm, seed, sensor=Acquisition()):
        require(arm in FIXED or arm == "M3", "Unknown displacement arm")
        self.arm, self.sensor, self.rng = arm, sensor, Random(seed)
        self.queue = deque([MISSING] * sensor.lag)
        self.control = Supervisor()
        self.history = []

    def sample(self, tick, z_mm):
        require(
            type(tick) is int and tick == len(self.history) < FRAMES and isfinite(z_mm),
            "Missing frame or invalid pose",
        )
        delivered = self.queue.popleft()
        reading = round(z_mm * 1000) + self.sensor.bias_um
        reading += self.rng.randint(-self.sensor.noise_um, self.sensor.noise_um)
        visible = START <= tick < END and not any(a <= tick < b for a, b in self.sensor.blank)
        self.queue.append(reading if visible and abs(reading) <= 50000 else MISSING)
        if tick >= END:
            delivered = MISSING
            if tick == END:
                self.control = Supervisor()
        target = FIXED[self.arm] if self.arm in FIXED else self.control.step(delivered)
        self.history.append((delivered, target, int(self.control.active)))
        return target


def replay(exe, marker, traces, contacts):
    """Pass only delayed marker readings and delivered ADC values to the C++ process."""
    require(
        len(marker.history) == FRAMES and len(contacts) == len(traces) == 5, "Incomplete marker replay"
    )
    require(all(len(t) == FRAMES for t in traces), "Incomplete digit trajectory")
    inputs, expected = [], []
    for tick, (z, target, active) in enumerate(marker.history):
        raw = [str(tr[tick][1]) for tr in traces]
        inputs.append(f"D1 {tick * 20} {z} " + " ".join(raw))
        row = [tick * 20, target, active]
        for tr, contact in zip(traces, contacts):
            _, _, command, filtered, flags = tr[tick]
            if tick >= END:
                state = 4 if command else 0
            else:
                state = 1 if tick < contact else 2 if tick == contact else 3
            row.extend((state, command, filtered, flags))
        expected.append(" ".join(map(str, row)))
    run = subprocess.run(
        [exe, marker.arm],
        input="\n".join(inputs) + "\n",
        text=True,
        capture_output=True,
        check=True,
        timeout=15,
    )
    got = run.stdout.splitlines()
    require(len(got) == FRAMES, "Missing native motion frame")
    if expected != got:
        i = next(i for i, (x, y) in enumerate(zip(got, expected)) if x != y)
        raise ValueError(f"{marker.arm} tick {i}, expected {expected[i]}, got {got[i]}")
