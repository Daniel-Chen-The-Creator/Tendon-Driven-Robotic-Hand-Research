"""Re-read every saved frame, check ordering and compute one summary per digit."""

import csv
import math
from pathlib import Path

from sim.model import FINGERS, FIX, SPEC, STALL_N_MM, TICK_MS, Finger, Servo, pwm_delta
from sim.experiment import (CONDITIONS, COUNTS_PER_STEP, DEADBAND, HOLD_MS, MODES, RATE, TARGET,
                            TRIM, gap_delta)
from .logger import COMPARISON_FIELDS, CYCLES, CYCLE_MS, FIELDS, RELEASE_MS

OPEN_TOLERANCE_DEG = SPEC["deadband_us"] / FIX["relative_us_per_deg"]


def validate(path: Path):
    return [item for _, _, _, summaries in checked_cycles(path) for item in summaries]


def checked_cycles(path: Path, condition=None):
    """Stream one validated hand cycle at a time, preserving the v1 schema."""
    if condition is not None and condition not in CONDITIONS:
        raise ValueError(f"Unknown condition {condition!r}")
    with path.open(encoding="utf-8", newline="") as log:
        rows = csv.DictReader(log)
        if rows.fieldnames != list(FIELDS if condition is None else COMPARISON_FIELDS):
            raise ValueError("Unexpected CSV header")
        for mode in (("M0", "M1") if condition is None else MODES):
            for cycle in range(1, CYCLES + 1):
                traces = [[] for _ in FINGERS]
                for ms in range(0, CYCLE_MS, TICK_MS):
                    t_ms = (cycle - 1) * CYCLE_MS + ms
                    for trace, ch in zip(traces, FINGERS):
                        row = next(rows, {})
                        expected = ("synthetic", mode, str(cycle), str(t_ms), ch["name"],
                                    str(ch["pwm"]), ch["adc"])
                        keys = ("source", "mode", "cycle", "t_ms", "finger", "pwm_channel", "adc_pin")
                        if tuple(row.get(k) for k in keys) != expected or None in row or None in row.values():
                            raise ValueError(f"Missing or misplaced sample at {expected}")
                        trace.append(row)
                summaries = [_check_finger(trace, mode, cycle) for trace in traces]
                _check_telemetry(traces, cycle, condition)
                yield mode, cycle, traces, summaries
        if next(rows, None) is not None:
            raise ValueError("Extra records after last cycle")


def _check_telemetry(traces, cycle, condition):
    """Replay validated commands to catch damaged or misaligned synthetic data."""
    fingers = [Finger(ch, cycle) for ch in FINGERS]
    rotation = Servo()
    for i, frame in enumerate(zip(*traces)):
        ms = i * TICK_MS
        delta = gap_delta(condition, ms)
        rotate = FIX["thumb_rotation_permille"] if ms < RELEASE_MS else 0
        for finger, row in zip(fingers, frame):
            # Sensor and shaft fields describe the instant BEFORE this command.
            if condition is not None and (row["condition"] != condition or float(row["gap_delta_mm"]) != delta):
                raise ValueError(f"Incorrect perturbation: {row}")
            adc, load, travel, resistance = finger.read(ms, delta)
            expected = {
                "fsr_adc": adc,
                "load_n_mm": round(load, 4),
                "travel_mm": round(travel, 4),
                "fsr_ohm": round(resistance, 2),
                "shaft_deg": round(finger.servo.angle, 4),
                "thumb_rotation_deg": round(rotation.angle, 4),
                "rotation_delta_ticks": pwm_delta(rotate),
            }
            for key, value in expected.items():
                actual = int(row[key]) if key in ("fsr_adc", "rotation_delta_ticks") else float(row[key])
                if actual != value:
                    raise ValueError(f"{row['mode']} cycle {cycle} {row['finger']} at {ms} ms: "
                                     f"expected {key}={value}, found {row[key]!r}")
            finger.servo.advance(int(row["command_permille"]), load)
        rotation.advance(rotate)


def reference_update(q4, adc, previous, anchor, counts_per_step=COUNTS_PER_STEP,
                     *, smoothing=4, control_band=DEADBAND):
    """EWMA with alpha = 1/smoothing. The scoring band is independent of control."""
    q4 = ((smoothing - 1) * q4 + 16 * adc + smoothing // 2) // smoothing
    filtered = (q4 + 8) // 16
    error = TARGET - filtered
    magnitude = math.ceil(max(0, abs(error) - control_band) / counts_per_step)
    proposed = previous + min(RATE, magnitude) * (1 if error > 0 else -1)
    command = min(600, anchor + TRIM, max(20, anchor - TRIM, proposed))
    return q4, command, (filtered, error, int(magnitude > RATE), int(proposed != command))


def _check_finger(trace, mode, cycle):
    previous = above = peak = at_limit = 0
    q4 = 0
    held = contact_ms = None
    hold = []
    for i, row in enumerate(trace):
        ms = i * TICK_MS
        state, command, adc = row["state"], int(row["command_permille"]), int(row["fsr_adc"])
        if (row["fault"] != "NONE" or not 0 <= adc < 800 or not 0 <= command <= 600
                or int(row["pwm_delta_ticks"]) != pwm_delta(command)
                or not 0 <= float(row["load_n_mm"]) < STALL_N_MM
                or not all(math.isfinite(float(row[k])) for k in
                           ("shaft_deg", "thumb_rotation_deg", "travel_mm", "fsr_ohm"))):
            raise ValueError(f"Invalid nominal sample: {row}")
        peak = max(peak, adc)
        feedback = ("",) * 4
        if ms >= RELEASE_MS:
            expected = max(0, previous - 10)
            expected_state = "RELEASE" if expected else "OPEN"
        elif held is not None:
            expected, expected_state = held, "HOLD"
            if mode == "M2":
                q4, expected, feedback = reference_update(q4, adc, previous, held)
        elif mode == "M0":
            expected = previous + 10
            expected_state = "HOLD" if expected == 600 else "APPROACH"
            if expected_state == "HOLD":
                held = expected
        else:
            above = above + 1 if adc >= 300 else 0
            if above == 3:
                expected, expected_state = previous, "CONTACT"
                held, contact_ms = previous, ms
                if mode == "M2":
                    q4, feedback = adc * 16, (adc, TARGET - adc, 0, 0)
            else:
                if previous == 600:
                    at_limit += 1
                    if at_limit >= 3:
                        raise ValueError(f"Missing NO_CONTACT fault: {row}")
                expected, expected_state = min(600, previous + 10), "APPROACH"
        if (command, state) != (expected, expected_state):
            raise ValueError(f"Expected {expected_state} at {expected}, found {row}")
        if "condition" in row:
            keys = ("filtered_adc", "error_adc", "rate_limited", "saturated")
            if tuple(row[k] for k in keys) != tuple(map(str, feedback)):
                raise ValueError(f"Incorrect feedback, expected {feedback}: {row}")
        if HOLD_MS <= ms < RELEASE_MS:
            if state != "HOLD":
                raise ValueError(f"Missing 10-second hold: {row}")
            hold.append(adc)
        previous = command
    if len(hold) * TICK_MS != 10_000:
        raise ValueError(f"{mode} cycle {cycle} has an incomplete HOLD window")
    angles = [float(trace[-1][k]) for k in ("shaft_deg", "thumb_rotation_deg")]
    if (previous != 0 or float(trace[-1]["travel_mm"]) != 0
            or not all(0 <= angle <= OPEN_TOLERANCE_DEG for angle in angles)):
        raise ValueError(f"{mode} cycle {cycle} did not finish open")
    return dict(source="synthetic", mode=mode, cycle=cycle, finger=trace[0]["finger"],
                contact_confirm_ms=contact_ms, held_permille=held, peak_adc=peak,
                mean_hold_adc=round(sum(hold) / len(hold), 2))
