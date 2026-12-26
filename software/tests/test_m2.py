"""Fault, signal, data-integrity and pairing tests for the M2 experiment."""

import csv
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from host import comparison, logger, metrics, sweep, validate
from host.logger import parse_reply, record
from sim.experiment import CONDITIONS, MODES, gap_delta
from sim.model import FINGERS, Finger


class ProtocolM2(unittest.TestCase):
    executable = os.environ.get("HAND_TEST_DEVICE")

    def send(self, requests):
        result = subprocess.run([self.executable, "M2"], input="\n".join(requests) + "\n",
                                capture_output=True, check=True, text=True, timeout=5)
        lines = result.stdout.splitlines()
        self.assertEqual(len(requests), len(lines))
        return [parse_reply(req, line) for req, line in zip(requests, lines)]

    def test_matching_protocol_is_required(self):
        for mode, version in (("M2", "V1"), ("M1", "V2"), ("M2", "V3")):
            with self.subTest(mode=mode, version=version):
                r = subprocess.run([self.executable, mode], input=f"{version} 0 CLOSE 0 0 0 0 0\n",
                                   text=True, capture_output=True, timeout=5)
                self.assertEqual((r.returncode, r.stdout), (2, ""))

    def test_v2_rejects_inconsistent_feedback(self):
        request = "V2 60 TICK 400 400 400 400 400"
        good = " HOLD 381 NONE 399 1 0 0"
        self.assertEqual(parse_reply(request, request + good * 5)[0].command, 381)
        for bad in ("HOLD 381 NONE 399 0 0 0", "HOLD 381 NONE 399 1 0 2",
                    "HOLD 381 NONE -1 0 0 0", "OPEN 0 NONE 400 0 0 0",
                    "APPROACH 59 NONE -1 0 0 0", "CONTACT 300 NONE 399 1 0 0",
                    "CONTACT 300 NONE 400 0 1 0", "HOLD 381 NONE 0399 1 0 0",
                    "HOLD 381 NONE 399 1 0", "HOLD 381 NONE 399 1 1 0 extra"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                parse_reply(request, request + good*4 + " " + bad)

    def test_independent_corrections_and_stop(self):
        req = ["V2 0 CLOSE 0 0 0 0 0"] + [f"V2 {t} TICK 0 0 0 0 0" for t in range(20, 200, 20)]
        req += [f"V2 {t} TICK 400 400 400 400 400" for t in (200, 220, 240)]
        req += ["V2 260 TICK 0 400 799 400 400", "V2 280 TICK 0 400 799 400 400",
                "V2 281 STOP 0 0 0 0 0", "V2 300 RESET 0 0 0 0 0"]
        frames = self.send(req)
        self.assertEqual([s.command for s in frames[-4]], [123, 120, 117, 120, 120])
        self.assertEqual([s.filtered for s in frames[-4]], [300, 400, 500, 400, 400])
        self.assertEqual([s.rate_limited for s in frames[-3]], [1, 0, 1, 0, 0])
        self.assertTrue(all(s.fault == "STOP" and s.filtered == -1 for s in frames[-2]))
        self.assertTrue(all(s.state == "RELEASE" for s in frames[-1]))
        for frame in frames[-2:]:
            self.assertEqual([s.command for s in frame], [126, 120, 114, 120, 120])


class ExperimentTests(unittest.TestCase):
    def test_gap_intervals_and_clock(self):
        for t, expected in [(0, 0), (3180, 0), (3200, .65), (5180, .65), (5200, 0),
                            (6980, 0), (7000, -.55), (8980, -.55), (9000, 0), (11400, 0)]:
            self.assertEqual(gap_delta("disturbed", t), expected)
            self.assertEqual(gap_delta("steady", t), 0)
            self.assertEqual(gap_delta(None, t), 0)
        with self.assertRaises(ValueError):
            gap_delta("unknown", 4000)

    def test_perturbation_changes_contact_geometry_only(self):
        plant = Finger(FINGERS[1], 1)
        plant.servo.angle = 36
        nominal = plant.read(3200)
        loose = plant.read(3200, .65)
        tight = plant.read(3200, -.55)
        self.assertLess(loose[0], nominal[0])
        self.assertGreater(tight[0], nominal[0])
        self.assertEqual(loose[2], tight[2])
        self.assertEqual(plant.read(3200), nominal)

    def test_recovery_requires_ten_consecutive_samples(self):
        self.assertIsNone(metrics.recovery([400]*9, 0, 9))
        self.assertEqual(metrics.recovery([388, 412]*5, 0, 10), 0)
        samples = [400]*9 + [413] + [400]*10
        self.assertIsNone(metrics.recovery(samples, 0, 19))
        self.assertEqual(metrics.recovery(samples, 0, 20), 200)
        self.assertEqual(metrics.recovery(samples, 10, 20), 0)

    def test_hold_excludes_release_and_approach(self):
        signal = [0]*70 + [400]*500 + [0]*80
        commands = [0]*70 + [301]*500 + [0]*80
        m = metrics.measures(signal, commands, "steady")
        self.assertEqual((m["mae_adc"], m["in_band_pct"], m["variation_permille"]), (0, 100, 0))
        self.assertEqual(m["below_300_ms"], 0)
        self.assertIsNone(m["recovery_3200_ms"])

    def test_reference_clamp_and_error_boundaries(self):
        for filtered, expected in [(388, 330), (412, 330), (387, 331), (413, 329),
                                   (355, 332), (445, 328), (100, 333), (700, 327)]:
            _, cmd, _ = validate.reference_update(16*filtered, filtered, 330, 330)
            self.assertEqual(cmd, expected)
        self.assertEqual(validate.reference_update(0, 0, 400, 330)[1:], (400, (0, 400, 1, 1)))


class ComparisonTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.folder = Path(tmp.name)
        device = Path(os.environ["HAND_TEST_DEVICE"])
        cls.base = cls.folder / "v1.csv"
        with patch.object(logger, "CYCLES", 1), patch.object(validate, "CYCLES", 1):
            record(device, cls.base)
            for condition in CONDITIONS:
                record(device, cls.folder / f"{condition}.csv", condition)
            cls.scenes, cls.rows, cls.stats = comparison.collect(cls.folder, cls.base, 1)

    def test_disturbed_pairing_and_endpoints(self):
        self.assertEqual(len(self.rows), 30)
        for mode in MODES:
            a, b = [self.scenes[c][0][mode] for c in CONDITIONS]
            self.assertEqual(a["rotation"], b["rotation"])
            self.assertLessEqual(b["rotation"][-1], .1)
            for steady, moving in zip(a["digits"], b["digits"]):
                self.assertEqual(steady[:160], moving[:160])
                self.assertEqual(len(moving), 650)
                self.assertTrue(all(x[0] == 3 for x in moving[70:570]))
                self.assertEqual(moving[570][0], 4)
                self.assertEqual(moving[-1][:2], [0, 0])
                self.assertLessEqual(moving[-1][3], .1)
                if mode != "M2":
                    self.assertEqual([x[1] for x in steady], [x[1] for x in moving])

    def test_matches_m1_through_contact(self):
        for condition in CONDITIONS:
            scene = self.scenes[condition][0]
            for m1, m2 in zip(scene["M1"]["digits"], scene["M2"]["digits"]):
                stop = next(i for i, value in enumerate(m1) if value[0] == 2)
                self.assertEqual(m1[:stop+1], [v[:4] for v in m2[:stop+1]])
                for prev, sample in zip(m2[stop:569], m2[stop+1:570]):
                    self.assertLessEqual(abs(sample[1] - prev[1]), 3)
                    self.assertLessEqual(abs(sample[1] - m2[stop][1]), 70)
                    if abs(sample[5]) <= 12:
                        self.assertEqual(sample[1], prev[1])

    def test_first_scene_recovery_and_cost(self):
        d = self.stats["disturbed"]
        self.assertEqual((d["M2"]["recovered"], d["M2"]["recovery_opportunities"]), (20, 20))
        self.assertLess(d["M2"]["mae_adc"], d["M1"]["mae_adc"])
        self.assertGreater(d["M2"]["variation_permille"], d["M1"]["variation_permille"])
        self.assertEqual(d["M2"]["max_tail_variation_permille"], 0)
        self.assertEqual(d["M2"]["saturated_ticks"], 0)

    def test_equal_weight_pairs_and_missing_digit(self):
        pairs = metrics.paired_scenes(self.rows[::-1], 1)
        self.assertEqual([p["condition"] for p in pairs], list(CONDITIONS))
        self.assertAlmostEqual(pairs[1]["M1_minus_M2_mae_adc"], 27.8724)
        self.assertAlmostEqual(pairs[0]["M1_minus_M2_mae_adc"], -2.92)
        for incomplete in (self.rows[:-1], self.rows[:-1] + self.rows[:1]):
            with self.assertRaises(ValueError):
                metrics.paired_scenes(incomplete, 1)

    def test_reference_matches_native_and_exposes_large_step_limit(self):
        for index, finger in enumerate(FINGERS):
            result = sweep.candidate(finger, 1, 32)
            recorded = self.scenes["disturbed"][0]["M2"]["metrics"][index]
            for key, value in result.items():
                self.assertEqual(value, recorded[key])
            stress = sweep.candidate(finger, 1, 32, 2.0)
            self.assertGreater(stress["saturated_ticks"], 0)
            self.assertLessEqual(stress["hold_max_permille"], recorded["anchor_permille"] + 70)
            self.assertGreaterEqual(stress["hold_min_permille"], recorded["anchor_permille"] - 70)

    def test_rejects_corrupt_feedback_and_perturbation(self):
        path = self.folder / "disturbed.csv"
        with path.open(newline="") as source:
            rows = list(csv.DictReader(source))
        start = (2*650 + 170)*5
        dest = self.folder / "corrupt.csv"
        for key, bad in (("gap_delta_mm", "0"), ("filtered_adc", "713"), ("error_adc", "-99"),
                         ("rate_limited", "4"), ("saturated", "1"), ("condition", "steady")):
            with self.subTest(key=key), patch.dict(rows[start], {key: bad}):
                with dest.open("w", newline="") as out:
                    writer = csv.DictWriter(out, fieldnames=logger.COMPARISON_FIELDS)
                    writer.writeheader()
                    writer.writerows(rows)
                with patch.object(validate, "CYCLES", 1), self.assertRaises(ValueError):
                    list(validate.checked_cycles(dest, "disturbed"))

    def test_replay_round_trip(self):
        comparison.write_replay(self.folder, self.scenes, comparison.metadata(self.stats))
        html = (self.folder / "replay.html").read_text(encoding="utf-8")
        payload = json.loads(html.split('id="dataset" type="application/json">')[1].split("</script>")[0])
        self.assertEqual(payload["scenes"], self.scenes)
        self.assertEqual(payload["meta"]["stats"], self.stats)
        self.assertNotIn("__PAYLOAD__", html)
        self.assertNotIn("<script src=", html)
        self.assertIn('lang="en"', html)
        self.assertFalse(any("\u4e00" <= ch <= "\u9fff" for ch in html))
