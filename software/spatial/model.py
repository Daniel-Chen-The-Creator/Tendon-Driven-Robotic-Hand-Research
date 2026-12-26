"""Independent five-digit spatial fixture. All dimensions are hypothetical, in SI units."""

from dataclasses import dataclass
from math import isfinite
import xml.etree.ElementTree as ET

DIGITS = ("thumb", "index", "middle", "ring", "pinky")
# Base x and y, segment lengths and radii in mm, then relative tendon leverage.
SHAPE = (
    (-43, 0, (34, 26, 20), 7.0, 1.4),
    (43, -32, (40, 26, 19), 5.8, 1.0),
    (43, -11, (43, 28, 20), 6.0, 1.0),
    (43, 11, (41, 27, 19), 5.9, 1.0),
    (43, 32, (35, 24, 18), 5.4, 1.0),
)
PALM_TOP = 0.009
Z0 = 0.077
HALF_HEIGHT = 0.040
TENDON_RADIUS = (0.006, 0.0045, 0.003)
MODEL_STEP = 0.0005


@dataclass(frozen=True)
class Block:
    key: str = "standard"
    mass: float = 0.16
    width: float = 0.045
    mu: float = 0.50
    offset: float = 0

    def __post_init__(self):
        if not all(isfinite(v) for v in (self.mass, self.width, self.mu, self.offset)):
            raise ValueError("Nonfinite block")
        if not (
            0.04 <= self.mass <= 0.4
            and 0.036 <= self.width <= 0.054
            and 0 <= self.mu <= 1
            and abs(self.offset) <= 0.004
        ):
            raise ValueError("Block outside fixture limits")


def xyz(*values):
    return " ".join(f"{v:.9g}" for v in values)


def xml(block=Block(), step=MODEL_STEP):
    if step not in tuple(MODEL_STEP / (2**n) for n in range(6)):
        raise ValueError("Unexpected simulation step")
    node = ET.SubElement
    root = ET.Element("mujoco", model="Five-digit tendon fixture")
    node(root, "compiler", angle="radian", autolimits="true")
    node(
        root,
        "option",
        timestep=str(step),
        gravity="0 0 -9.80665",
        integrator="implicitfast",
        cone="elliptic",
        iterations="80",
        tolerance="1e-10",
        impratio="5",
    )
    defaults = node(root, "default")
    node(
        defaults,
        "joint",
        type="hinge",
        range="-0.03 1.4",
        armature=".000004",
        damping=".006",
        stiffness=".08",
        solreflimit=".002 1",
    )
    node(
        defaults,
        "geom",
        density="830",
        contype="2",
        conaffinity="1",
        condim="4",
        rgba=".68 .81 .92 1",
        solref=".005 1",
        solimp=".96 .995 .001",
    )
    world = node(root, "worldbody")
    node(world, "light", pos=".06 -.2 .4", dir="0 .3 -1")
    node(
        world, "camera", name="oblique", pos=".27 -.32 .22", xyaxes=".765 .644 0 -.22 .26 .94", fovy="29"
    )
    node(world, "geom", type="box", name="palm", size=".055 .049 .009", pos="0 0 0", rgba=".20 .26 .31 1")
    tendons = node(root, "tendon")
    actuators = node(root, "actuator")
    for i, (name, (bx, by, lengths, radius, ratio)) in enumerate(zip(DIGITS, SHAPE)):
        tendon = node(tendons, "fixed", name=name + "_excursion")
        parent = world
        for j, length in enumerate(lengths):
            pos = xyz(bx / 1000, by / 1000, 0.015) if not j else xyz(0, 0, lengths[j - 1] / 1000)
            key = f"{name}_{j}"
            parent = node(parent, "body", name=key, pos=pos)
            node(parent, "joint", name=key + "_bend", axis=xyz(0, 1 if i == 0 else -1, 0))
            node(
                parent,
                "geom",
                type="capsule",
                name=key + "_pad",
                fromto=xyz(0, 0, 0, 0, 0, length / 1000),
                size=xyz(radius / 1000),
            )
            node(
                parent,
                "site",
                name=key + "_end",
                pos=xyz(0, 0, length / 1000),
                size=".001",
                rgba="0 0 0 0",
            )
            node(tendon, "joint", joint=key + "_bend", coef=xyz(TENDON_RADIUS[j] * ratio))
        node(
            actuators,
            "position",
            name=name + "_pull",
            tendon=name + "_excursion",
            kp="3000",
            kv="12",
            ctrlrange="0 .014",
            forcerange="0 36",
        )
    body = node(world, "body", name="block", pos=xyz(block.offset, 0, Z0))
    node(body, "freejoint", name="block_pose")
    node(
        body,
        "geom",
        type="box",
        name="object",
        size=xyz(block.width / 2, 0.045, HALF_HEIGHT),
        contype="1",
        conaffinity="2",
        mass=xyz(block.mass),
        friction=xyz(block.mu, 0.001, 0.0001),
        priority="2",
        rgba=".92 .94 .96 1",
    )
    node(
        node(root, "equality"),
        "weld",
        name="support",
        body1="block",
        solref=".004 1",
        solimp=".99 .999 .001",
    )
    ET.indent(root, space="  ")
    return ET.tostring(root, encoding="unicode") + "\n"
