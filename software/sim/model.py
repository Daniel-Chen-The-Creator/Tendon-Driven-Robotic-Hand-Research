"""Simplified forward model. No ADC-to-force inversion or hardware output."""

import json
import math
from pathlib import Path

PROFILE = json.loads(Path(__file__).with_name("profile.json").read_text(encoding="utf-8"))
SPEC = PROFILE["published"]
FIX = PROFILE["fixture_assumptions"]
FINGERS = PROFILE["fingers"]
CURVE = PROFILE["approximate_guide_fig2_gf_ohm"]
TICK_MS = 20
PWM_STEPS = 1 << SPEC["pwm_bits"]
PRESCALE = round(SPEC["oscillator_hz"] / PWM_STEPS / FIX["request_hz"]) - 1
TICK_US = (PRESCALE + 1) * 1e6 / SPEC["oscillator_hz"]
STALL_N_MM = SPEC["stall_kgf_cm"] * 98.0665
RATE_DEG_S = 60 / SPEC["seconds_per_60_deg"]


def fsr_ohm(model_load_n: float) -> float:
    """Interlink guide Fig. 2, approximate log-log interpolation in its range."""
    gf = model_load_n / 0.00980665
    if gf < CURVE[0][0]:
        return FIX["unloaded_ohm"]
    if gf > CURVE[-1][0]:
        raise ValueError("Synthetic load beyond the digitized FSR 402 curve")
    for (a, ra), (b, rb) in zip(CURVE, CURVE[1:]):
        if gf <= b:
            fraction = math.log(gf / a) / math.log(b / a)
            return ra * (rb / ra) ** fraction
    raise ValueError("Invalid model load")


def adc_count(resistance: float, jitter: int = 0) -> int:
    levels = 1 << SPEC["adc_bits"]
    resistor = FIX["divider_ohm"]
    vref = SPEC["nominal_vref_v"]
    voltage = vref * resistor / (resistor + resistance)
    return max(0, min(levels - 1, int(levels * voltage / vref) + jitter))


def pwm_delta(command: int) -> int:
    """A change relative to virtual open, never an absolute pulse for a servo."""
    return round(FIX["relative_span_us"] * command / 1000 / TICK_US)


class Servo:
    def __init__(self):
        self.angle = 0.0

    def advance(self, command: int, load_n_mm: float = 0.0) -> None:
        scale = FIX["relative_us_per_deg"]
        error = pwm_delta(command) * TICK_US / scale - self.angle
        if abs(error) * scale <= SPEC["deadband_us"]:
            return
        # Linear speed derating is an assumption. Return motion is spring assisted.
        fraction = max(0.0, 1 - load_n_mm / STALL_N_MM) if error > 0 else 1
        dt = TICK_MS / 1000
        limit = RATE_DEG_S * fraction * dt
        change = error * (1 - math.exp(-dt / FIX["lag_s"]))
        self.angle += min(limit, max(-limit, change))


class Finger:
    def __init__(self, channel: dict, cycle: int, *, contact=None):
        if contact is None:
            offsets = FIX["gap_offsets_mm"]
            stiffness = FIX["contact_n_per_mm_of_tendon"]
            self.gap = channel["gap_mm"] + offsets[(cycle - 1) % len(offsets)]
            self.stiffness = stiffness[(cycle - 1) // len(offsets)]
        else:
            # A reconstructed or virtual placement supplies both values explicitly.
            self.gap, self.stiffness = contact
            if not all(math.isfinite(x) and x > 0 for x in contact):
                raise ValueError("Expected a positive gap and stiffness")
        self.servo = Servo()
        self.channel = channel
        self.cycle = cycle

    def read(self, ms: int, gap_delta_mm: float = 0.0):
        radius = FIX["effective_radius_mm"]
        travel = max(0.0, radius * math.radians(self.servo.angle) - FIX["slack_mm"])
        tip_load = max(0.0, travel - (self.gap + gap_delta_mm)) * self.stiffness
        tension = tip_load / FIX["tip_to_tendon_force_ratio"] + travel * FIX["return_n_per_mm"]
        load = tension * radius
        resistance = fsr_ohm(tip_load)
        # Every mode receives identical jitter for a given time, scene and finger.
        n = FIX["jitter_counts"]
        jitter = (ms // TICK_MS * 7 + self.channel["pwm"] + self.cycle) % (2 * n + 1) - n
        return adc_count(resistance, jitter), load, travel, resistance
