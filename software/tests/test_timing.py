"""Post hoc time-only control and independent checks of the new lift schedules."""

from collections import Counter
import os
import subprocess
import unittest

from host.metrics import START, END
from host.refinement import DATA, records
from sim.coupled import OBJECTS, simulate
from sim.motion import MISSING, Marker, replay
from sim.uncertainty import FRAMES, geometries
from timing import Clock, grid, validate, summarize


class ClockTests(unittest.TestCase):
    def test_reference_ignores_pose_and_resets(self):
        c, d = Clock(), Clock()
        for i in range(FRAMES):
            self.assertEqual(c.sample(i, 30), d.sample(i, -30))
        self.assertTrue(all(row[0] == MISSING for row in c.history))
        self.assertEqual([r[1] for r in c.history[72:78]], [410, 422, 434, 446, 455, 455])
        self.assertEqual(c.history[END], (MISSING, 410, 0))
        with self.assertRaises(ValueError):
            c.sample(FRAMES, 0)

    def test_balance_and_support_bounds(self):
        rows = list(grid())
        self.assertEqual(
            Counter((p.seed, lift) for lift, _, _, p, _ in rows),
            {(40222, 70): 1200, (40224, 70): 1200, (40224, 80): 1200, (40224, 100): 1200},
        )
        for lift in (START - 1, 70.0, END):
            with self.assertRaisesRegex(ValueError, "support removal"):
                simulate(rows[0][3], OBJECTS[1], "M2P", True, lift_tick=lift)

    def test_native_clock_without_marker(self):
        exe = os.environ["HAND_TEST_MOTION"]
        clock = Clock()
        marker = Marker("M3", 18)
        for observer in (clock, marker):
            _, traces, contacts, frames = simulate(
                geometries(40216)[0],
                OBJECTS[1],
                "M2P",
                True,
                substeps=20,
                observer=observer,
                lift_tick=100,
            )
            replay(exe, observer, traces, contacts)
            self.assertTrue(all(r[3] == 0 for r in frames[:101]))
            self.assertGreater(frames[101][3], 0)
        self.assertEqual(clock.history[99][1], 455)
        self.assertEqual(marker.history[99][1], 410)
        self.assertFalse(any(active for _, _, active in marker.history[:103]))
        messages = [f"D1 {i * 20} {MISSING if i < 71 else 123} 400 400 400 400 400" for i in range(72)]
        r = subprocess.run(
            [exe, "CLOCK"], input="\n".join(messages) + "\n", text=True, capture_output=True, timeout=5
        )
        self.assertEqual((r.returncode, len(r.stdout.splitlines())), (2, 71))


class ArchivedTiming(unittest.TestCase):
    def test_reject_forged_match_and_mislabeled_reference(self):
        rows = list(records(DATA / "timing/trials.csv"))
        ref = list(records(DATA / "motion/trials.csv"))
        i = next(i for i, r in enumerate(rows) if r["arm"] == "M3" and r["request_ms"] == "1460")
        bad = rows.copy()
        bad[i] = dict(rows[i], history="0" * 64)
        with self.assertRaisesRegex(ValueError, "Same ramp"):
            validate(bad, ref)
        bad[i] = dict(rows[i], request_ms="1420")
        with self.assertRaisesRegex(ValueError, "anticipated"):
            validate(bad, ref)
        bad[i] = dict(rows[i], max_drop_mm="19.999")
        with self.assertRaisesRegex(ValueError, "archived primary"):
            validate(bad, ref)

    def test_every_contrast_counts_mutually_exclusive_outcomes(self):
        groups = validate(list(records(DATA / "timing/trials.csv")), records(DATA / "motion/trials.csv"))
        _, pairs = summarize(groups)
        self.assertTrue(all(r["gained"] + r["lost"] + r["identical"] <= r["n"] for r in pairs))
        self.assertEqual(len(groups), 1600)


if __name__ == "__main__":
    unittest.main()
