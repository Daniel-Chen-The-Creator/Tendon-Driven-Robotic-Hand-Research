"""Planar grasp mechanics in SI units. This is a reduced model, not a CAD solver."""

from dataclasses import dataclass
from math import cos, sin, radians, degrees, isfinite

from host.metrics import START, END
from host.refinement import NAMES, require
from sim.approach import Approach
from sim.model import FIX, FINGERS, TICK_MS, Servo, adc_count, fsr_ohm
from sim.uncertainty import Feedback, FRAMES, SETTINGS, Sensor, sensor_seed

# x points to the four flexion pads. z points down. Positive angle rotates +x toward +z.
PADS = (*NAMES, "palm_upper", "palm_lower")
SIDES = (-1, 1, 1, 1, 1, -1, -1)
HEIGHTS = (-0.004, -0.021, -0.007, 0.007, 0.021, -0.016, 0.016)
GRAVITY = 9.80665
SHEAR_K = 550.0  # N/m, all pads
SHEAR_C = 1.8  # N s/m
NORMAL_C = 2.2  # N s/m
PALM_K = 1800.0  # N/m, per passive contact
PULSE_N = 0.70
PULSE_MS = (3200, 3400)
LIMIT_MM = 5.0
CATCH_MM = 20.0
MODES = ("M0", "M1", "M2R", "M2P")


@dataclass(frozen=True)
class Object:
    key: str
    mass: float
    width: float
    height: float
    mu: float

    @property
    def inertia(self):
        return self.mass * (self.width**2 + self.height**2) / 12


# Hypothetical properties for development only. None of the four objects has been measured.
OBJECTS = (
    Object("A", 0.080, 0.040, 0.090, 0.45),
    Object("B", 0.180, 0.045, 0.100, 0.30),
    Object("C", 0.240, 0.050, 0.100, 0.32),
    Object("D", 0.210, 0.042, 0.088, 0.16),
)


def clip(value, limit):
    return min(limit, max(-limit, value))


def shear(memory, velocity, dt, cap):
    """Elastoplastic tangential spring with a damped, Coulomb-bounded traction."""
    if cap <= 0:
        return 0.0, 0.0, 0.0
    trial = memory + velocity * dt
    stored = clip(trial, cap / SHEAR_K)
    force = -clip(SHEAR_K * stored + SHEAR_C * velocity, cap)
    return stored, force, abs(trial - stored)


class Body:
    def __init__(self, obj, stiffness):
        require(
            obj.mass > 0 and obj.height > 0 and obj.width > 0 and obj.mu >= 0 and stiffness > 0,
            "Invalid planar object",
        )
        self.obj = obj
        self.k = [1000 * stiffness] * 5 + [PALM_K, PALM_K]
        self.x = self.z = self.theta = 0.0
        self.vx = self.vz = self.omega = 0.0
        self.memory = [0.0] * 7
        self.slip = [0.0] * 7
        self.normal = [0.0] * 7
        self.tangent = [0.0] * 7
        self.caught = False
        self.max_drop = self.max_tilt = self.max_x = self.max_ratio = 0.0
        self.crossed_ms = self.caught_ms = None
        self.max_normal = 0.0

    def preload(self, penetration):
        """The positioning jig constrains all object coordinates during approach."""
        self.normal = [max(0.0, k * d) for k, d in zip(self.k, penetration)]
        self.tangent = [0.0] * 7
        self.memory = [0.0] * 7

    def step(self, penetration, speed, dt, extra_n=0.0, gravity=GRAVITY, time_ms=0.0):
        """Integrate one free substep with the seven pad depths measured from the reference pose."""
        if self.caught:
            return
        c, s = cos(self.theta), sin(self.theta)
        a = self.obj.width * 0.5
        h = self.obj.height * 0.5
        fn = ft = torque = 0.0
        for i, side in enumerate(SIDES):
            # Project the pad point into the block frame. Contact is only on a finite side face.
            dx = side * (a - penetration[i]) - self.x
            dz = HEIGHTS[i] - self.z
            along = -s * dx + c * dz
            depth = a - side * (c * dx + s * dz)
            if depth <= 0 or abs(along) >= h:
                self.normal[i] = self.tangent[i] = self.memory[i] = 0.0
                continue
            # Relative velocity includes rigid-body rotation and the moving finger pad.
            rvx = self.vx + side * speed[i]
            approach = side * (c * rvx + s * self.vz - self.omega * along)
            normal = max(0.0, self.k[i] * depth + NORMAL_C * approach)
            tangent_speed = -s * rvx + c * self.vz + self.omega * side * a
            capacity = self.obj.mu * normal
            self.memory[i], tangent, increment = shear(self.memory[i], tangent_speed, dt, capacity)
            self.normal[i], self.tangent[i] = normal, tangent
            self.slip[i] += increment
            if capacity:
                self.max_ratio = max(self.max_ratio, abs(tangent) / capacity)
            fn -= side * normal
            ft += tangent
            torque += side * (a * tangent + along * normal)
        self.vx += (c * fn - s * ft) * dt / self.obj.mass
        self.vz += ((s * fn + c * ft + extra_n) / self.obj.mass + gravity) * dt
        self.omega += torque * dt / self.obj.inertia
        self.max_normal = max(self.max_normal, *self.normal[:5])
        dz = self.vz * dt
        caught = (self.z + dz) * 1000 >= CATCH_MM
        advance = (CATCH_MM / 1000 - self.z) / self.vz if caught else dt
        if self.crossed_ms is None and (self.z + dz) * 1000 > LIMIT_MM:
            self.crossed_ms = round(time_ms + 1000 * (LIMIT_MM / 1000 - self.z) / self.vz, 4)
        self.x += self.vx * advance
        self.z = CATCH_MM / 1000 if caught else self.z + dz
        self.theta += self.omega * advance
        require(all(isfinite(v) for v in (self.x, self.z, self.theta, self.omega)), "Divergent motion")
        self.max_drop = max(self.max_drop, self.z * 1000)
        self.max_tilt = max(self.max_tilt, abs(degrees(self.theta)))
        self.max_x = max(self.max_x, abs(self.x) * 1000)
        if caught:
            # Stop tracking at the catch plane. Subsequent sensor readings are unloaded.
            self.caught = True
            self.caught_ms = round(time_ms + 1000 * advance, 4)
            self.vx = self.vz = self.omega = 0.0
            self.preload([0.0] * 7)


def load(t_ms, disturbed):
    return PULSE_N if disturbed and PULSE_MS[0] <= t_ms < PULSE_MS[1] else 0.0


def travel(servo):
    return max(0.0, FIX["effective_radius_mm"] * radians(servo.angle) - FIX["slack_mm"])


def measure(normal, tick, phase, index):
    n = FIX["jitter_counts"]
    jitter = (7 * tick + FINGERS[index]["pwm"] + phase) % (2 * n + 1) - n
    return adc_count(fsr_ohm(normal), jitter)


def simulate(p, obj, mode, disturbed, substeps=40, stress=None, *, observer=None, pulse=load,
             lift_tick=START):
    require(mode in MODES and type(substeps) is int and substeps > 0, "Invalid run configuration")
    require(type(lift_tick) is int and START <= lift_tick < END, "Invalid support removal time")
    require(observer is None or mode == "M2P", "The displacement study uses the M2P inner loop")
    body = Body(obj, p.k)
    sensors = [Sensor(stress, sensor_seed(p, i)) for i in range(5)] if stress else []
    dt = TICK_MS / 1000 / substeps
    servos = [Servo() for _ in NAMES]
    controls = [Feedback(SETTINGS[mode]) for _ in NAMES] if mode in SETTINGS else []
    traces = [[] for _ in NAMES]
    commands, contacts = [0] * 5, [None] * 5
    approaches = [Approach() for _ in NAMES] if mode == "M1" else []
    output = []
    compression = [-g / 1000 for g in p.gaps] + [0.0, 0.0]
    for tick in range(FRAMES):
        ms = tick * TICK_MS
        if tick <= lift_tick:
            body.preload(compression)
        elif tick > END and not body.caught:
            # A support takes the load at the end of HOLD. The simulated block is removed.
            body.preload([0.0] * 7)
            body.vx = body.vz = body.omega = 0.0
        # The sensor receives the pose. The supervisor sees only its delayed measurement.
        target = observer.sample(tick, body.z * 1000) if observer is not None else 400
        after = []
        for i, servo in enumerate(servos):
            plant = measure(body.normal[i], tick, p.phase, i)
            raw = sensors[i].sample(tick, plant) if sensors else plant
            require(0 <= raw < 800, f"{p.key} {mode} {tick} {i} overloaded")
            f, flags = -1, 0
            if controls:
                commands[i], f, flags = controls[i].step(tick, raw, target)
                contacts[i] = controls[i].contact
            elif tick >= END:
                commands[i] = max(0, commands[i] - 10)
            elif mode == "M0":
                commands[i] = min(600, commands[i] + 10)
            elif contacts[i] is None:
                commands[i] = approaches[i].step(raw)
                if approaches[i].confirmed:
                    contacts[i] = tick
            traces[i].append((plant, raw, commands[i], f, flags))
            tension = (
                body.normal[i] / FIX["tip_to_tendon_force_ratio"] + travel(servo) * FIX["return_n_per_mm"]
            )
            servo.advance(commands[i], tension * FIX["effective_radius_mm"])
            after.append((travel(servo) - p.gaps[i]) / 1000)
        after += [0.0, 0.0]
        pull = pulse(ms, disturbed)
        output.append(
            (
                ms,
                pull,
                body.x * 1000,
                body.z * 1000,
                degrees(body.theta),
                body.vz * 1000,
                int(body.caught),
                *body.normal,
                *body.tangent,
                *(v * 1000 for v in body.slip),
            )
        )
        if lift_tick <= tick < END and not body.caught:
            speed = [(v - u) * 1000 / TICK_MS for u, v in zip(compression, after)]
            for step in range(substeps):
                depths = [u + v * step * dt for u, v in zip(compression, speed)]
                body.step(depths, speed, dt, pull, time_ms=ms + step * dt * 1000)
                if body.caught:
                    break
        compression = after
    require(all(c == 0 and v.angle <= 0.1 for c, v in zip(commands, servos)), "Incomplete servo release")
    require(mode == "M0" or all(t is not None and t < START for t in contacts), "Incomplete contact")
    require(body.max_ratio <= 1.000000001, "Coulomb bound")
    return body, traces, contacts, output
