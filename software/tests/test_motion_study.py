"""Negative controls for paired motion scoring, trace alignment and timing."""

from collections import Counter
import unittest

from host.motion_analysis import check_row, check_trace, compare, placement_ranges, traces, validate
from host.refinement import DATA, records
from motion_study import CHALLENGES, NOMINAL, grid, identity, opportunity
from sim.motion import MISSING
from sim.uncertainty import FRAMES


class MotionDesign(unittest.TestCase):
    def test_pairing_seed_and_replication(self):
        cases = list(grid())
        self.assertEqual(len(set(map(identity, cases))), 6400)
        self.assertEqual(Counter(c[3].seed for c in cases), {40222: 3520, 40221: 2880})
        self.assertEqual(sum(p == NOMINAL for p, *_ in cases), 3200)
        for p in (NOMINAL, *CHALLENGES):
            self.assertEqual(sum(p.pulse(i * 20, True) > 0 for i in range(FRAMES)), 10)
            self.assertTrue(all(p.pulse(i * 20, False) == 0 for i in range(FRAMES)))
            self.assertEqual(p.pulse(p.onset_ms, True), p.pull_n)
            self.assertEqual(p.pulse(p.onset_ms + 200, True), 0)

    def test_time_of_censoring(self):
        h = [(MISSING, 0, 0)] * FRAMES
        h[80:82] = [(501, 0, 0), (500, 0, 0)]
        self.assertEqual(opportunity(h, None), 81)
        self.assertEqual(opportunity(h, 1620.1), 81)
        self.assertIsNone(opportunity(h, 1620))

    def test_scores_keep_both_discordant_directions(self):
        a = dict(
            within_5mm="1",
            caught="0",
            max_drop_mm="3",
            peak_finger_normal_n="2",
            pre_catch_total_n="6",
            variation="2",
        )
        b = dict(a, within_5mm="0", caught="1", max_drop_mm="20")
        score = compare([(a, b), (b, a), (a, a), (b, b)])
        self.assertEqual((score["n"], score["gained"], score["lost"], score["unchanged"]), (4, 1, 1, 2))
        self.assertEqual((score["catches_prevented"], score["catches_added"], score["net_pp"]), (1, 1, 0))

    def test_cluster_resampling_keeps_groups_intact(self):
        d = {}
        for k in range(4):
            for r in range(5):
                for j in range(20):
                    d["primary", str(j), "pull", f"V{k}-{r}"] = {
                        "M3": {"within_5mm": "1"},
                        "F410": {"within_5mm": str(k % 2)},
                    }
        self.assertEqual(placement_ranges(d)[0]["lower_pp"], 50)
        self.assertEqual(placement_ranges(d)[0]["upper_pp"], 50)
        d.popitem()
        with self.assertRaisesRegex(ValueError, "Unbalanced"):
            placement_ranges(d)


class ArchivedMotion(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = DATA / "motion"
        cls.rows = list(records(cls.data / "trials.csv"))

    def test_missing_row_and_false_event(self):
        with self.assertRaisesRegex(ValueError, "Wrong number"):
            validate(self.rows[1:])
        with self.assertRaisesRegex(ValueError, "Event status"):
            check_row(dict(self.rows[0], caught="1", catch_ms=""))
        with self.assertRaises(ValueError):
            check_row(dict(self.rows[0], peak_finger_normal_n="nan"))

    def test_corrupt_prefix(self):
        bad = self.rows.copy()
        bad[7] = dict(bad[7], prefix="0" * 64)
        with self.assertRaisesRegex(ValueError, "Untreated"):
            validate(bad)

    def test_tampered_marker_and_release(self):
        lookup = {r["trial"]: r for r in self.rows}
        for name, frames in traces(self.data):
            if name.endswith("-M3"):
                break
        row = lookup[name]
        self.assertEqual(row["arm"], "M3")
        check_trace(row, frames)
        bad = list(frames)
        bad[81] = (*frames[81][:6], MISSING, *frames[81][7:])
        with self.assertRaisesRegex(ValueError, "preceding observation"):
            check_trace(row, bad)
        bad = list(frames)
        bad[-1] = (*frames[-1][:19], 1, *frames[-1][20:])
        with self.assertRaisesRegex(ValueError, "release"):
            check_trace(row, bad)
        with self.assertRaisesRegex(ValueError, "Truncated"):
            check_trace(row, frames[:-1])


if __name__ == "__main__":
    unittest.main()
