"""Checks that require the pinned MuJoCo environment. Run as a module from software/."""

import unittest

import mujoco as mj
import numpy as np

from spatial.model import DIGITS, HALF_HEIGHT, PALM_TOP, SHAPE, TENDON_RADIUS, Z0, xml
from spatial.plant import model, reading
from spatial.schema import BLOCKS, STEPS


class JointPhysics(unittest.TestCase):
    def setUp(self):
        self.m = model(BLOCKS[1], STEPS[0])
        self.d = mj.MjData(self.m)

    def test_free_fall_then_palm_support(self):
        m, d = self.m, self.d
        d.eq_active[0] = False
        t = 0.05
        mj.mj_step(m, d, nstep=round(t / m.opt.timestep))
        self.assertAlmostEqual(Z0 - d.qpos[17], 0.5 * 9.80665 * t * t, delta=0.00014)
        self.assertEqual(d.ncon, 0)
        mj.mj_step(m, d, nstep=1900)
        self.assertAlmostEqual(d.qpos[17], PALM_TOP + HALF_HEIGHT, delta=0.0001)
        self.assertLess(abs(d.qvel[17]), 1e-6)
        contact = np.zeros(6)
        total = 0
        for i, c in enumerate(d.contact):
            self.assertIn(m.geom("palm").id, (c.geom1, c.geom2))
            mj.mj_contactForce(m, d, i, contact)
            total += contact[0]
        self.assertAlmostEqual(total, BLOCKS[1].mass * 9.80665, places=5)

    def test_supported_object_is_constrained_until_lift(self):
        m, d = self.m, self.d
        mj.mj_step(m, d, nstep=2800)
        self.assertLess(abs(Z0 - d.qpos[17]), 0.00002)
        self.assertEqual(d.ncon, 0)
        d.eq_active[0] = False
        mj.mj_step(m, d, nstep=90)
        self.assertGreater(Z0 - d.qpos[17], 0.009)

    def test_tendon_excursions_and_moment_arms(self):
        m, d = self.m, self.d
        for i, name in enumerate(DIGITS):
            d.qpos[:15] = 0
            d.qpos[3 * i : 3 * i + 3] = [0.04, 0.06, 0.07]
            mj.mj_forward(m, d)
            self.assertEqual(m.tendon(name + "_excursion").id, i)
            expected = sum(q * r for q, r in zip((0.04, 0.06, 0.07), TENDON_RADIUS)) * SHAPE[i][4]
            self.assertAlmostEqual(d.ten_length[i], expected, places=12)
            self.assertEqual(np.count_nonzero(d.ten_length), 1)
        d.qpos[:15] = 0
        d.ctrl[:] = 0.014
        mj.mj_forward(m, d)
        self.assertTrue(np.allclose(d.actuator_force, 36))
        for i in range(5):
            expected = np.array(TENDON_RADIUS) * 36 * SHAPE[i][4]
            np.testing.assert_allclose(d.qfrc_actuator[3 * i : 3 * i + 3], expected, atol=1e-12)
        d.ctrl[:] = 0
        d.qpos[:15] = 0.03
        mj.mj_forward(m, d)
        self.assertTrue(np.all(d.actuator_force == 0))

    def test_no_external_mesh_or_hardware_and_sensor_limit(self):
        self.assertEqual(self.m.nmesh, 0)
        self.assertNotIn("file=", xml(BLOCKS[1]))
        self.assertEqual(reading(20.0, 0, 0, 0), -1)
        self.assertGreaterEqual(reading(10.0, 0, 0, 0), 800)
        self.assertLess(reading(0.8, 0, 0, 0), 800)


if __name__ == "__main__":
    unittest.main()
