"""Behavioral and independent native checks for the offline displacement study."""

import os
import subprocess
import unittest

from host.metrics import START, END
from sim.coupled import OBJECTS, simulate
from sim.motion import Acquisition, FIXED, MISSING, Marker, Supervisor, replay
from sim.uncertainty import FRAMES, geometries


class MotionTests(unittest.TestCase):
    def test_two_consecutive_readings_and_rate(self):
        s = Supervisor()
        sequence = [499, 501, 499, 500, 500, 0, 0, 0, -5000]
        self.assertEqual([s.step(z) for z in sequence], [410] * 4 + [422, 434, 446, 455, 455])
        self.assertTrue(s.active)

    def test_dropout_decay_and_reacquisition(self):
        s = Supervisor()
        for z in [800, MISSING, 800]:
            self.assertEqual(s.step(z), 410)
        for _ in range(4):
            s.step(920)
        self.assertEqual([s.step(MISSING) for _ in range(6)], [455, 455, 443, 431, 419, 410])
        self.assertFalse(s.active)
        self.assertEqual([s.step(700), s.step(700)], [410, 422])

    def test_acquisition_is_causal(self):
        sensor = Acquisition(2, 0, ((START + 2, START + 5),), -100)
        m = Marker("M3", 12, sensor)
        for tick in range(START + 8):
            m.sample(tick, 0.600 if tick < START + 2 else 1.5)
        self.assertEqual(m.history[: START + 2], [(MISSING, 410, 0)] * (START + 2))
        self.assertEqual(
            m.history[START + 2 :],
            [
                (500, 410, 0),
                (500, 422, 1),
                (MISSING, 434, 1),
                (MISSING, 446, 1),
                (MISSING, 434, 0),
                (1400, 422, 0),
            ],
        )

    def test_seeded_noise_and_release(self):
        a, b, c = [Marker("M3", n) for n in (3, 3, 4)]
        for tick in range(FRAMES):
            for m in (a, b, c):
                m.sample(tick, 2)
        self.assertEqual(a.history, b.history)
        self.assertNotEqual(b.history, c.history)
        self.assertTrue(all(1950 <= z <= 2050 for z, _, _ in a.history[START + 1 : END]))
        self.assertEqual(a.history[END - 1][1:], (455, 1))
        self.assertTrue(all(row == (MISSING, 410, 0) for row in a.history[END:]))

    def test_rejected_settings_and_bad_inputs(self):
        for kw in (
            dict(lag=0),
            dict(lag=2.5),
            dict(noise_um=-1),
            dict(blank=((1, 1),)),
            dict(blank=((1, 2.5),)),
            dict(bias_um=2001),
        ):
            with self.assertRaises(ValueError):
                Acquisition(**kw)
        with self.assertRaises(ValueError):
            Marker("M2P", 0)
        m = Marker("M3", 1)
        for tick, z in [(0, float("nan")), (1, 0)]:
            with self.assertRaises(ValueError):
                m.sample(tick, z)
        with self.assertRaises(ValueError):
            Supervisor().step(-50001)
        with self.assertRaises(ValueError):
            simulate(geometries(40216)[0], OBJECTS[0], "M1", True, observer=m)

    def test_total_loss_matches_low_fixed_reference(self):
        a = Marker("M3", 6, Acquisition(blank=((0, FRAMES),)))
        b = Marker("F410", 6)
        p = geometries(40216)[0]
        runs = [simulate(p, OBJECTS[1], "M2P", True, substeps=20, observer=m) for m in (a, b)]
        self.assertEqual(runs[0][1:], runs[1][1:])
        self.assertTrue(all(r == (MISSING, 410, 0) for r in a.history))

    def test_native_full_cycles_and_tamper(self):
        exe = os.environ["HAND_TEST_MOTION"]
        for arm in (*FIXED, "M3"):
            m = Marker(arm, 182, Acquisition(2, 80, ((180, 200),)))
            _, tr, contacts, _ = simulate(
                geometries(40216)[0], OBJECTS[1], "M2P", True, substeps=20, observer=m
            )
            replay(exe, m, tr, contacts)
            for t in tr:
                self.assertTrue(all(abs(t[i][2] - t[i - 1][2]) <= 3 for i in range(START, END)))
                self.assertEqual(t[-1][2], 0)
            if arm == "M3":
                self.assertTrue(any(active for _, _, active in m.history))
                self.assertEqual(m.history[190][1:], (410, 0))
                m.history[190] = (MISSING, 413, 0)
                with self.assertRaisesRegex(ValueError, "tick 190"):
                    replay(exe, m, tr, contacts)

    def test_native_strict_frames(self):
        exe = os.environ["HAND_TEST_MOTION"]
        good = "D1 0 -99999 0 0 0 0 0"
        for line in (
            good + " ",
            good + " 0",
            good.replace("D1", "D2"),
            good.replace("-99999", "0"),
            good.replace("0 ", "20 ", 1),
            good[:-1] + "1024",
            good + "\x00",
            "D" * 500,
        ):
            r = subprocess.run([exe, "M3"], input=line + "\n", text=True, capture_output=True, timeout=5)
            self.assertEqual((r.returncode, r.stdout), (2, ""))
        r = subprocess.run([exe, "M3"], input=good + "\n", text=True, capture_output=True, timeout=5)
        self.assertEqual(r.returncode, 2)
        self.assertTrue(r.stdout.startswith("0 410 0 "))


if __name__ == "__main__":
    unittest.main()
