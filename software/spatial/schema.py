"""Spatial study definitions used by the solver and the dependency-free audit."""

from dataclasses import asdict, replace
from itertools import product

from spatial.model import Block, DIGITS, MODEL_STEP, SHAPE, TENDON_RADIUS, Z0, HALF_HEIGHT

BLOCKS = (
    Block("S1", 0.080, 0.040, 0.45),
    Block("S2", 0.160, 0.045, 0.50),
    Block("S3", 0.180, 0.045, 0.30),
    Block("S4", 0.210, 0.042, 0.16),
    Block("S5", 0.240, 0.050, 0.32),
)
ARMS = ("M0", "M1", "M2R", "M2P", "F410", "F425", "CLOCK", "M3")
OFFSETS = (-1000, 0, 1000)
LOADS = ("steady", "pull")
FRAMES = 650
TRANSIENT = 95
STROKE = (0.0084, 0.006, 0.006, 0.006, 0.006)
STEPS = (MODEL_STEP, MODEL_STEP / 2)
FAULTS = ("NONE", "STOP", "SENSOR", "OVERLOAD", "TIMEOUT", "NO_CONTACT")
GROUPS = (
    "normal_mn",
    "shear_mn",
    "adc",
    "command",
    "state",
    "fault",
    "filtered",
    "flags",
    "excursion_um",
    "tension_mn",
)
COLUMNS = (
    "t_ms",
    "supported",
    "pull_mn",
    "x_um",
    "y_um",
    "z_um",
    "qw_ppm",
    "qx_ppm",
    "qy_ppm",
    "qz_ppm",
    "palm_mn",
    "marker_um",
    "target",
    "active",
    *(name + "_" + str(j) + "_mrad" for name in DIGITS for j in range(3)),
    *(kind + "_" + name for kind in GROUPS for name in DIGITS),
)


def cases():
    for step, b, offset, load, arm in product(STEPS, BLOCKS, OFFSETS, LOADS, ARMS):
        yield step, replace(b, offset=offset / 1e6), load, arm


def identifier(case):
    step, b, load, arm = case
    return f"{round(step * 1e6)}-{b.key}-{round(1000 * b.offset):+d}-{load}-{arm}"


def marker_seed(block):
    return 402250 + 10 * int(block.key[1:]) + round(1000 * block.offset)


def design():
    return dict(
        origin="Hypothetical joint model in SI units. No CAD extraction, calibration or physical trials.",
        solver="MuJoCo 3.3.7",
        array_library="NumPy 2.2.6",
        blocks=[asdict(b) for b in BLOCKS],
        height_m=2 * HALF_HEIGHT,
        depth_m=0.090,
        nominal_centre_z_m=Z0,
        offsets_um=OFFSETS,
        steps_s=STEPS,
        digits=DIGITS,
        digit_dimensions_mm_and_leverage=SHAPE,
        moment_arms_m=TENDON_RADIUS,
        full_command_excursion_m=STROKE,
        arms=ARMS,
        timing="20 ms tick. Support removed at 1400 ms. Optional 0.70 N downward pulse at 3200 to 3400 ms. Release at 11400 ms.",
        control="Five C++ controller instances in an isolated process. Each commanded tendon range is 0 to 600.",
        load="Sum of normal forces on a digit's three links at each sampled state, converted with the existing synthetic FSR curve.",
        marker="M3 only. Integer um, one tick delay, 50 um noise half range. Seed 402250 + 10 times block number + offset in mm.",
        score="All sampled centre drops at most 5000 um during unsupported HOLD, full release and no controller fault.",
        censoring="Stop at first fault before applying any new command. Missing endpoints are left blank.",
        units="Angles in milliradians, unit quaternion times 1e6 in wxyz order, normal and shear magnitudes in mN.",
        codes=dict(
            fault=FAULTS,
            state=("OPEN", "APPROACH", "CONTACT", "HOLD", "RELEASE", "FAULT"),
            missing_marker=-99999,
            invalid_adc=-1,
            unavailable_filter=-1,
        ),
        frames=FRAMES,
        columns=COLUMNS,
    )
