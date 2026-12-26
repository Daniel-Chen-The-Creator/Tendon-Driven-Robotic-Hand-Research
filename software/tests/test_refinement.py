"""Regression tests for the two historical misses, data integrity and revised protocol."""

import os
from pathlib import Path
import subprocess
import unittest

from check_refinement import check_cases, expected_rotation, expected_trace
from host.logger import parse_reply
from host.metrics import recovery
from host.refined_results import FRAMES, compact, expand, point, results_for, runs, verify_pair
from host.refinement import (CHALLENGE_SEED, NAMES, ORIGINAL, REVISED, Pair, placements,
                             probe, steps, update)
from reconstruct import SEED, schedule, simulate
from sim.model import FINGERS


# Literal fixtures independent of the generated result files. Tests also run in a clean checkout.
def cases():
    for key, phase, gaps in (
        ("SIM-058", 17, (3.105308, 3.345625, 2.565609, 3.711912, 4.481099)),
        ("SIM-070", 18, (3.129248, 3.426868, 2.619936, 3.755736, 4.528977)),
    ):
        yield Pair("reconstructed", "V4-" + str(phase-15), "disturbed", phase, .90004, gaps,
                   1.0, steps((0., .6515, 0., -.5494, 0.), 1.), dict(M2=key, M2R=key+"-R"))


class RevisedFeedback(unittest.TestCase):
    executable = os.environ.get("HAND_TEST_DEVICE")

    def test_two_native_misses_and_matched_recoveries(self):
        intervals, details, probes = [], [], []
        rotation = list(expected_rotation())
        for pair in cases():
            for mode in pair.ids:
                traces = simulate(self.executable, mode, pair.condition, pair.phase, pair.contacts(), pair.steps)
                for ch in FINGERS:
                    d = ch["name"]
                    expected = expected_trace(pair, mode, ch, rotation)
                    self.assertEqual(list(map(point, traces[d])), list(map(point, expected)))
                entries, windows, detail = results_for(pair, mode, traces)
                self.assertEqual(sum(r["returned"] for r in windows), 19 if mode == "M2" else 20)
                self.assertTrue(all(r["saturated_ticks"] == 0 for r in entries))
                intervals.extend(windows)
                details.extend(detail)
            probes.extend(probe(pair))
        check_cases(intervals, details, probes)
        for key, old_cmd, old_pwm, new_cmd in (("SIM-058", 437, 90, 434), ("SIM-070", 359, 74, 357)):
            for mode, filtered, cmd, pwm in (("M2", 386, old_cmd, old_pwm),
                                              ("M2R", 400, new_cmd, old_pwm-1)):
                row = next(r for r in details if r["mode"] == mode and r["pair_id"] == key
                           and r["t_ms"] == 3600)
                self.assertEqual((row["filtered_adc"], row["command_permille"], row["pwm_ticks"]),
                                 (filtered, cmd, pwm))

    def test_revised_protocol_and_immediate_raw_fault(self):
        v1 = subprocess.run([self.executable, "M2R"], input="V1 0 CLOSE 0 0 0 0 0\n",
                            text=True, capture_output=True, timeout=5)
        self.assertEqual((v1.returncode, v1.stdout), (2, ""))
        req = ["V2 0 CLOSE 400 400 400 400 400", "V2 20 TICK 400 400 400 400 400",
               "V2 40 TICK 400 400 400 400 400", "V2 60 TICK 0 380 400 420 800",
               "V2 80 OPEN 0 0 0 0 0"]
        out = subprocess.run([self.executable, "M2R"], input="\n".join(req)+"\n",
                             text=True, capture_output=True, check=True, timeout=5)
        ack = [parse_reply(q, r) for q, r in zip(req, out.stdout.splitlines())]
        self.assertEqual(len(ack), len(req))
        self.assertEqual([x.filtered for x in ack[3]], [200, 390, 400, 410, -1])
        self.assertEqual([x.command for x in ack[3]], [23, 20, 20, 20, 20])
        self.assertEqual([x.fault for x in ack[4]], ["NONE"]*4+["OVERLOAD"])

    def test_band_rounding_rate_and_travel(self):
        self.assertEqual(update(ORIGINAL, 400*16, 420, 210, 210)[2][0], 405)
        for raw, cmd, clipped in [(390, 210, 0), (389, 211, 0), (410, 210, 0),
                                  (411, 209, 0), (446, 207, 0), (447, 207, 1)]:
            _, value, diag = update(REVISED, raw*16, raw, 210, 210)
            self.assertEqual((value, diag[2:]), (cmd, (clipped, 0)))
        self.assertEqual(update(REVISED, 0, 0, 280, 210)[1:], (280, (0, 400, 1, 1)))
        self.assertEqual(update(REVISED, 0, 1, 210, 210)[2][0], 1)

    def test_distinct_seed_and_repeated_scales(self):
        contacts = {(i, d): dict(gap_mm=3., stiffness_n_per_mm=.52+i/100)
                    for i in range(1, 21) for d in NAMES}
        changes = (0., .6515, 0., -.5494, 0.)
        original = list(placements(schedule(contacts, SEED), changes))
        trial = list(placements(schedule(contacts, CHALLENGE_SEED), changes, challenge=True))
        self.assertEqual(len({p.key for p in trial}), 140)
        self.assertFalse({p.gaps for p in trial} & {p.gaps for p in original})
        for name in {p.placement for p in trial}:
            block = [p for p in trial if p.placement == name]
            self.assertEqual(len({p.gaps for p in block}), 1)
            self.assertEqual([p.scale for p in block], [.5, .75, 1., 1.25, 1.5, 1.75, 2.])
            self.assertTrue(all(set(p.ids) == {"M2", "M2R"} for p in block))

    def test_inclusive_band_run_cannot_cross_edges(self):
        values = [388, 412]*4 + [413] + [400]*9 + [387] + [412]*10
        self.assertEqual(max(runs(values[:19])), 9)
        self.assertEqual(recovery(values, 0, len(values)), 380)
        self.assertIsNone(recovery(values, 0, len(values)-1))
        self.assertEqual(recovery(values, 19, len(values)), 0)

    def test_lossless_replay_and_invalid_runs(self):
        points = [[i%5, None, i//200, i%5, 1.2, 0, 0] for i in range(FRAMES)]
        self.assertEqual(expand(compact(points)), points)
        for bad in ([1], points[:5]+[0], points[:5]+[FRAMES], points[:-1]):
            with self.assertRaises(ValueError):
                expand(bad)

    def test_corrupt_reference_signature_is_rejected(self):
        pair = next(cases())
        traces = {ch["name"]: expected_trace(pair, "M2", ch, list(expected_rotation())) for ch in FINGERS}
        with self.assertRaisesRegex(ValueError, "Changed historical trial"):
            verify_pair({pair.key: b"changed"}, pair, "M2", traces)
