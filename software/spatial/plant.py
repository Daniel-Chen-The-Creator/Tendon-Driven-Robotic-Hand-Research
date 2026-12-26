"""MuJoCo plant. Only this optional module and its solver tests import the physics engine."""

from math import hypot
import subprocess

import mujoco as mj
import numpy as np

from host.metrics import START
from host.refinement import require
from sim.coupled import measure
from sim.motion import MISSING, Marker
from spatial.model import DIGITS, Z0, xml
from spatial.schema import COLUMNS, FRAMES, STROKE, TRANSIENT, identifier, marker_seed


def model(block, step):
    require(
        mj.__version__ == "3.3.7" and np.__version__ == "2.2.6", "Install the pinned spatial dependencies"
    )
    m = mj.MjModel.from_xml_string(xml(block, step))
    require((m.nq, m.nv, m.ntendon, m.nu, m.neq) == (22, 21, 5, 5, 1), "Unexpected fixture topology")
    return m


def forces(m, d, pads, palm_id, object_id):
    normal = [0.0] * 5
    shear = [0.0] * 5
    palm = 0.0
    wrench = np.zeros(6)
    for i, c in enumerate(d.contact):
        a, b = int(c.geom1), int(c.geom2)
        if c.efc_address < 0:
            continue
        require(a == object_id or b == object_id, "Unexpected self contact")
        digit = a if b == object_id else b
        mj.mj_contactForce(m, d, i, wrench)
        n = float(wrench[0])
        require(n >= -1e-8, "Tensile normal contact")
        if digit == palm_id:
            palm += max(n, 0.0)
        else:
            normal[pads[digit]] += max(n, 0.0)
            shear[pads[digit]] += hypot(wrench[1], wrench[2])
    return normal, shear, palm


def reading(force, tick, phase, digit):
    try:
        return measure(force, tick, phase, digit)
    except ValueError:
        # The transfer curve ends at 2,000 gram-force. Stop rather than extrapolate.
        if force > 2000 * 0.00980665:
            return -1
        raise


def integers(values, multiplier):
    return tuple(round(float(x) * multiplier) for x in values)


def simulate(native, case, *, probe=None, transient=False):
    require(probe in (None, "previous", "current"), "Unknown sample phase")
    step, b, load, arm = case
    m = model(b, step)
    d = mj.MjData(m)
    nstep = round(0.020 / step)
    pads = {m.geom(f"{digit}_{j}_pad").id: i for i, digit in enumerate(DIGITS) for j in range(3)}
    palm, object_id = m.geom("palm").id, m.geom("object").id
    obj = m.body("block").id
    phase = 2 if probe else marker_seed(b)
    marker = Marker("M3", 125 if probe else phase) if arm == "M3" else None
    stroke = np.array(STROKE, dtype=float) / 600
    frames = []
    fault = False
    with subprocess.Popen(
        [str(native), arm, *(["--transient"] if transient else [])],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
        bufsize=1,
    ) as controller:
        for tick in range(TRANSIENT if transient else FRAMES):
            supported = tick < START
            pull = 0.70 if load == "pull" and 160 <= tick < 170 else 0.0
            d.eq_active[0] = supported
            d.xfrc_applied[obj, 2] = -pull
            # The timing diagnostic also retains the last substep's cached contact solution.
            if probe != "previous":
                mj.mj_forward(m, d)
            require(abs(d.time - tick * 0.020) < 1e-8 and np.all(np.isfinite(d.qpos)), "Unstable motion")
            require(not np.any(d.warning.number), "MuJoCo diagnostic warning")
            normal, shear, palm_n = forces(m, d, pads, palm, object_id)
            raw = [reading(n, tick, phase, i) for i, n in enumerate(normal)]
            measured = MISSING
            if marker:
                marker.sample(tick, (Z0 - float(d.qpos[17])) * 1000)
                measured = marker.history[-1][0]
            controller.stdin.write(f"S1 {tick} {measured} " + " ".join(map(str, raw)) + "\n")
            reply = list(map(int, controller.stdout.readline().split()))
            require(len(reply) == 28 and reply[0] == tick, "Incomplete spatial controller frame")
            _, target, active = reply[:3]
            states, errors, commands, filtered, flags = (reply[3 + i :: 5] for i in range(5))
            if marker:
                require((measured, target, active) == marker.history[-1], "Marker disagreement")
            values = (
                tick * 20,
                int(supported),
                round(pull * 1000),
                *integers(d.qpos[15:18], 1e6),
                *integers(d.qpos[18:22], 1e6),
                round(palm_n * 1000),
                measured,
                target,
                active,
                *integers(d.qpos[:15], 1000),
                *integers(normal, 1000),
                *integers(shear, 1000),
                *raw,
                *commands,
                *states,
                *errors,
                *filtered,
                *flags,
                *integers(d.ten_length, 1e6),
                *integers(d.actuator_force, 1000),
            )
            require(len(values) == len(COLUMNS), "Spatial schema drift")
            frames.append(values)
            if any(errors):
                fault = True
                break
            d.ctrl[:] = stroke * commands
            mj.mj_step(m, d, nstep=nstep)
        controller.stdin.close()
        require(controller.wait(timeout=10) == (3 if fault else 0), "Unexpected native exit")
    return frames


def job(args):
    native, case = args
    try:
        return identifier(case), simulate(native, case)
    except Exception as exc:
        raise RuntimeError("Spatial run failed for " + identifier(case)) from exc
