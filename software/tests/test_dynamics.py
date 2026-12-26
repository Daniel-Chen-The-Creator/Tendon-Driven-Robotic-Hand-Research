"""Deterministic stress, native protocol and reduced rigid-body checks."""

import os
from pathlib import Path
import unittest

from host.reach import envelope
from host.study import native_check
from mechanics import outcome
from sim.coupled import Body, CATCH_MM, GRAVITY, MODES, OBJECTS, Object, load, shear, simulate
from sim.uncertainty import (
    FRAMES,
    ORIGINAL,
    PREDICT,
    Feedback,
    Placement,
    Sensor,
    delays,
    gap,
    rollout,
    sensor_seed,
)

OBS = Placement("fixture", 1, 0.60012, (2.458714, 2.91253, 1.977275, 3.419473, 4.024403), 40215)
ZERO = [0.0] * 7


class Uncertainty(unittest.TestCase):
    def test_transport_prefill_and_clip(self):
        sensor = Sensor((0, 0, 2), 0)
        self.assertEqual([sensor.sample(i, i + 10) for i in range(6)], [10, 10, 10, 11, 12, 13])
        for sign, rail in ((-1, 0), (1, 1023)):
            s = Sensor((0, 12 * sign, 0), 0)
            self.assertEqual(
                [s.sample(t, 400) for t in (0, 70, 320, 570, 640)],
                [400, 400, 400 + 6 * sign, 400 + 12 * sign, 400 + 12 * sign],
            )
            self.assertEqual(s.sample(641, rail), rail)

    def test_common_random_numbers(self):
        def values(digit):
            s = Sensor((8, 0, 0), sensor_seed(OBS, digit))
            return [s.sample(i, 400) for i in range(200)]

        self.assertEqual(values(0), values(0))
        self.assertNotEqual(values(1), values(0))
        self.assertEqual(set(values(0)), set(range(392, 409)))

    def test_edges_and_censoring(self):
        self.assertEqual(
            [gap(t, 2) for t in (159, 160, 259, 260, 349, 350, 449, 450)],
            [0, 1.303, 1.303, 0, 0, -1.0988, -1.0988, 0],
        )
        y = [500] * FRAMES
        y[251:270] = [388] * 19
        y[440:450] = [412] * 10
        self.assertEqual(delays(y), [None, 0, 1800, None])
        y[450:460] = [400] * 10
        self.assertEqual(delays(y)[-1], 0)

    def test_predictor_uses_applied_motion(self):
        control = Feedback(PREDICT)
        for i in range(3):
            control.step(i, 420)
        self.assertEqual(control.anchor, 20)
        for i in range(3, 20):
            self.assertEqual(control.step(i, 420), (20, 420, 2))
        self.assertEqual(list(control.history), [20] * 4)
        with self.assertRaises(ValueError):
            control.step(20, 800)

    def test_stress_protocol_and_release(self):
        for mode, config in (("M2R", ORIGINAL), ("M2P", PREDICT)):
            traces, confirmations = zip(*(rollout(OBS, i, (8, -12, 2), 2.25, config) for i in range(5)))
            for trace, first in zip(traces, confirmations):
                self.assertEqual(trace[-1][2:], (0, -1, 0))
                self.assertLess(first, 70)
                self.assertEqual(trace[first][1], trace[first][3])
                u = [v[2] for v in trace[first:570]]
                self.assertLessEqual(max(abs(b - a) for a, b in zip(u, u[1:])), 3)
                self.assertLessEqual(max(abs(v - u[0]) for v in u), 70)
            native_check(Path(os.environ["HAND_TEST_DEVICE"]), mode, traces, confirmations)

    def test_sensor_and_plant_agree_when_clean(self):
        t, _ = rollout(OBS, 4, (0, 0, 0), 1.0, PREDICT)
        self.assertTrue(all(s[0] == s[1] for s in t))

    def test_reach_bound(self):
        narrow = envelope(3.6, 0.6, 340)
        wider = envelope(3.6, 0.6, 340, 90)
        self.assertLessEqual(wider[0], narrow[0])
        self.assertGreaterEqual(wider[1], narrow[1])
        self.assertLess(envelope(15, 0.8, 300)[1], 388)


class Coupling(unittest.TestCase):
    def test_gravity_and_crossing_time(self):
        b = Body(OBJECTS[0], 0.8)
        dt = 0.0005
        for i in range(60):
            b.step([-1.0] * 7, ZERO, dt, time_ms=i * 0.5)
        self.assertAlmostEqual(b.vz, GRAVITY * 0.03)
        self.assertAlmostEqual(b.z, GRAVITY * dt * dt * 60 * 61 / 2)
        self.assertIsNone(b.crossed_ms)
        for i in range(60, 200):
            b.step([-1.0] * 7, ZERO, dt, time_ms=i * 0.5)
        self.assertTrue(b.caught)
        self.assertAlmostEqual(b.crossed_ms, 1000 * (0.010 / GRAVITY) ** 0.5, delta=0.26)
        self.assertAlmostEqual(b.caught_ms, 1000 * (0.040 / GRAVITY) ** 0.5, delta=0.26)
        self.assertEqual(b.z * 1000, CATCH_MM)
        self.assertEqual(b.normal, ZERO)

    def test_no_gravity_no_creep(self):
        b = Body(OBJECTS[1], 0.8)
        for _ in range(50):
            b.step(ZERO, ZERO, 0.001, gravity=0)
        self.assertEqual((b.x, b.z, b.theta), (0.0, 0.0, 0.0))
        self.assertEqual(b.normal, ZERO)

    def test_local_compression_redistributes_contacts(self):
        body = Body(OBJECTS[1], 0.7)
        depth = [0.001] + [0.0] * 6
        body.step(depth, ZERO, 0.0005, gravity=0.0)
        self.assertGreater(body.vx, 0)
        self.assertGreater(body.omega, 0)
        self.assertEqual(body.normal[1:], ZERO[1:])
        body.step(depth, ZERO, 0.0005, gravity=0.0)
        self.assertGreater(sum(body.normal[1:5]), 0)

    def test_no_tension_or_far_face_contact(self):
        b = Body(OBJECTS[0], 0.8)
        b.step([0.001] * 7, [-1.0] * 7, 0.0005, gravity=0.0)
        self.assertEqual(b.normal, ZERO)
        b.z = -0.1
        b.step([0.001] * 7, ZERO, 0.0005, gravity=0.0)
        self.assertEqual(b.normal, ZERO)

    def test_slip_projection(self):
        for sign in (-1, 1):
            memory, force, slip = shear(0.0, 0.001 * sign, 0.001, 1.0)
            self.assertEqual(slip, 0.0)
            self.assertLess(force * sign, 0.0)
            m, ft, slip = shear(memory, sign * 2, 0.001, 0.3)
            self.assertAlmostEqual(abs(m), 0.3 / 550.0)
            self.assertAlmostEqual(ft, -sign * 0.3)
            self.assertGreater(slip, 0.0)
            self.assertEqual(shear(m, 0, 0.001, 0.0), (0.0, 0.0, 0.0))

    def test_object_and_pulse(self):
        with self.assertRaises(ValueError):
            Body(Object("bad", 0, 0.1, 0.1, 0.3), 0.7)
        self.assertEqual([load(t, True) for t in (3199, 3200, 3399, 3400)], [0, 0.7, 0.7, 0])
        self.assertEqual(load(3200, False), 0.0)

    def test_resolution_and_native_agreement(self):
        for mode in MODES:
            b, t, c, f = simulate(OBS, OBJECTS[0], mode, True, 40)
            native_check(Path(os.environ["HAND_TEST_DEVICE"]), mode, t, c)
            info = outcome(b, t, f)
            self.assertEqual(info["within_5mm"], 1)
            self.assertLessEqual(info["max_friction_fraction"], 1)
            self.assertAlmostEqual(
                b.max_drop, simulate(OBS, OBJECTS[0], mode, True, 20)[0].max_drop, delta=0.05
            )

    def test_catch_is_absorbing(self):
        body, _, _, frames = simulate(OBS, OBJECTS[-1], "M2P", True)
        self.assertTrue(body.caught)
        first = next(i for i, r in enumerate(frames) if r[6])
        for r in frames[first:]:
            self.assertEqual(r[3], 20.0)
            self.assertEqual(r[7:21], (0.0,) * 14)
            self.assertEqual(r[21:], frames[first][21:])
