"""Frozen synthetic conditions for the M0/M1/M2 paired comparison."""

MODES = ("M0", "M1", "M2")
CONDITIONS = ("steady", "disturbed")
HOLD_MS = 1400
RELEASE_MS = 11400
TARGET = 400
DEADBAND = 12
COUNTS_PER_STEP = 32
RATE = 3
TRIM = 70
# A positive gap change moves the virtual contact farther from the fingertip.
# Half-open intervals use local time, identical for all digits, scenes and modes.
PULSES = ((3200, 5200, 0.65), (7000, 9000, -0.55))


def gap_delta(condition, ms):
    if condition in (None, "steady"):
        return 0.0
    if condition != "disturbed":
        raise ValueError(f"Unknown condition {condition!r}")
    return next((mm for start, end, mm in PULSES if start <= ms < end), 0.0)
