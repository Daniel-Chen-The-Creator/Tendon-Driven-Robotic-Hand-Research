"""Structural tests for prediction effects at fixed tuning and paired sampling."""

import os
from pathlib import Path
import unittest

from ablation import ARMS, bounds, mask, outcomes, resampling
from host.study import native_check
from sim.uncertainty import Placement, rollout


class Ablation(unittest.TestCase):
    def test_two_factors_change_independently(self):
        self.assertEqual(len(ARMS), 4)
        self.assertEqual({a[:2] for a in ARMS.values()}, {(10, 12), (6, 10)})
        for family in (("M2R", "R_HISTORY"), ("P_PLAIN", "M2P")):
            base, predicted = map(ARMS.get, family)
            self.assertEqual(base[:2], predicted[:2])
            self.assertEqual((base[3], predicted[2:]), (0, (4, 2)))

    def test_native_replays_every_arm(self):
        fixture = Placement("fixture", 1, 0.7, (2.5, 3.2, 2.6, 3.7, 4.2), 40219)
        series = []
        for name, arm in ARMS.items():
            traces, contacts = zip(*(rollout(fixture, i, (8, -12, 2), 1.25, arm) for i in range(5)))
            native_check(Path(os.environ["HAND_TEST_DEVICE"]), name, traces, contacts)
            series.append(tuple(s[2] for s in traces[0]))
        self.assertEqual(len(set(series)), 4)

    def test_early_streak_is_distinct_from_final_stability(self):
        trace = [(0, 0, 12, -1, 0)] * 650
        trace[160:170] = [(388, 387, 12, -1, 0)] * 10
        trace[540:570] = [(412, 412, 12, -1, 0)] * 30
        self.assertEqual(mask((True, False, False, True)), 9)
        self.assertEqual(outcomes(trace)[:4], (9, 8, 8, 0))
        trace[569] = (413, 412, 14, -1, 0)
        self.assertEqual(outcomes(trace)[:4], (9, 8, 0, 2))

    def test_whole_placements_remain_in_their_stiffness_profile(self):
        draws = resampling()
        self.assertEqual(draws, resampling())
        self.assertEqual(len(draws), 2000)
        for row in draws:
            self.assertEqual([i // 5 for i in row], [j // 5 for j in range(20)])
        self.assertEqual(bounds([i // 5 for i in range(20)], draws), (1.5, 1.5))
        with self.assertRaisesRegex(ValueError, "20 matched"):
            bounds([0] * 19, draws)
