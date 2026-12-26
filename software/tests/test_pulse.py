"""Time boundaries, censoring and matched denominators in the pulse analysis."""

import unittest

from pulse import describe, displacement, groups, matched, pair


def trial(condition, crossing="", catch=""):
    return dict(
        source="synthetic",
        scenario=condition,
        object="B",
        placement="V1-1",
        mode="M2P",
        condition=condition,
        crossing_ms=crossing,
        catch_ms=catch,
        within_5mm=int(not crossing),
        caught=int(bool(catch)),
    )


class Pulse(unittest.TestCase):
    def test_exact_onset_and_late_catch(self):
        self.assertEqual(describe(3199.9, 3200)["crossed_before"], 1)
        self.assertEqual(describe(3200, 3201)["crossed_after"], 1)
        self.assertEqual(describe(3199.9, 3200)["caught_after"], 1)
        self.assertEqual(describe("", "")["within"], 1)
        for first, catch in (("", 3300), (3550, 3500), (1399, ""), (float("nan"), "")):
            with self.assertRaises(ValueError):
                describe(first, catch)

    def test_early_loss_stays_in_denominator(self):
        a, b = trial("steady", "1510", "1720"), trial("pull", "1510", "1720")
        segments = {(r["scenario"], r["mode"]): (b"same", (20, 20)) for r in (a, b)}
        result = pair(a, b, segments)
        self.assertEqual((result["at_risk_5mm"], result["at_risk_catch"]), (0, 0))
        self.assertIsNone(result["peak_paired_difference_mm"])
        self.assertEqual((result["within"], result["pull_only_crossing"]), (0, 0))

    def test_reject_unmatched_input(self):
        a = trial("steady")
        for bad in ([a], [a, a], [a, trial("pull", "2300")]):
            with self.assertRaises(ValueError):
                list(matched("grid", bad, ("mode", "placement"), 1))
        with self.assertRaisesRegex(ValueError, "before"):
            displacement((b"x", (1, 2)), (b"y", (1, 2)))

    def test_simultaneous_difference_and_group_counts(self):
        a, b = trial("steady"), trial("pull", "3420")
        data = {("steady", "M2P"): (b"x", (1, 4, 2)), ("pull", "M2P"): (b"x", (1, 5, 7))}
        [r] = matched("primary", [a, b], ("mode", "placement"), 1, data)
        self.assertEqual((r["steady_increment_mm"], r["pull_increment_mm"]), (3, 6))
        self.assertEqual(r["peak_paired_difference_mm"], 5)
        [g] = groups([r])
        self.assertEqual((g["pairs"], g["at_risk_5mm"], g["pull_only_crossing"]), (1, 1, 1))
        self.assertEqual(g["mean_peak_paired_difference_mm"], 5)
