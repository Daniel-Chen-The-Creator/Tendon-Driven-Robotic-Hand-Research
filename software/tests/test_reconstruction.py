"""Identification, isolation, pairing and native simulation checks for synthetic records."""

import csv
from pathlib import Path
import os
import tempfile
import unittest

from host import identify
from reconstruct import DIGITS, MODES, START, END, schedule, simulate, trial_metrics
from sim.model import FINGERS, Finger, adc_count, fsr_ohm


class ReconstructionTests(unittest.TestCase):
    def test_fit_unlisted_geometry_without_scene_labels(self):
        # Neither the stiffness nor these gaps belongs to the original scene grid.
        k = .763
        gaps = {d: 2.137 + .261*i for i, d in enumerate(DIGITS)}
        ramps = {d: [(x/10, adc_count(fsr_ohm(max(0, x/10-gap)*k), x % 5 - 2))
                     for x in range(0, 71)] for d, gap in gaps.items()}
        fitted = identify.fit_scene(ramps)
        for d, gap in gaps.items():
            self.assertAlmostEqual(fitted[d]["stiffness_n_per_mm"], k, delta=.005)
            self.assertAlmostEqual(fitted[d]["gap_mm"], gap, delta=.01)

    def test_reject_flat_and_missing_data(self):
        for seq in ([(1., 3)]*50, [(1., 370)]*50, [(1., 0)]+[(1.1, 90)]*8):
            with self.assertRaises(ValueError):
                identify.loaded_ramp(seq)
        for signals in ([], [[]], [[1], [1, 2]]):
            with self.assertRaises(ValueError):
                identify.detect_edges(signals)
        for params in ((1, 0), (float("nan"), .8), (-1, .7)):
            with self.assertRaises(ValueError):
                Finger(FINGERS[0], 1, contact=params)

    def test_fit_input_excludes_other_modes_and_model_labels(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "trace.csv"
            with path.open("w", encoding="utf-8", newline="") as out:
                w = csv.writer(out)
                w.writerow("source mode cycle t_ms finger travel_mm fsr_adc gap_delta_mm fsr_ohm".split())
                w.writerow(["synthetic", "M0", 1, 0, "index", 2.15, 143, "hidden", "hidden"])
                w.writerow(["synthetic", "M1", 1, 0, "index", "hidden", "hidden", 3, 4])
                w.writerow(["synthetic", "M2", 1, 0, "index", "hidden", "hidden", 3, 4])
            got = identify.observations(path, ["index"], 1, 13000, 0, 20)
            self.assertEqual(got, {(1, "index"): [(2.15, 143)]})
            with self.assertRaises(ValueError):
                identify.observations(path, ["index"], 1, 13000, 0, 40)

    def test_detect_unknown_steps_and_reject_isolated_glitch(self):
        signals = [[610]*17 + [582]*26 + [610]*14 for _ in range(5)]
        signals[0][5] = 90
        self.assertEqual(identify.detect_edges(signals), [17, 43])
        self.assertEqual(identify.detect_edges([[600, 602, 598]]*5), [])
        held, contacts = {}, {}
        for i, d in enumerate(DIGITS):
            gap, k = 2.75 + .14*i, .76
            contacts[d] = dict(gap_mm=gap, stiffness_n_per_mm=k)
            held[d] = [(7., adc_count(fsr_ohm((7.-gap-s)*k)))
                       for s in [0.]*17 + [.47]*26 + [-.38]*14]
        events = identify.estimate_steps(held, contacts, 1400)
        self.assertEqual([s["start_ms"] for s in events], [1400, 1740, 2260])
        self.assertAlmostEqual(identify.displacement(events, "disturbed", 1740), .47, delta=.02)
        self.assertAlmostEqual(identify.displacement(events, "disturbed", 2260), -.38, delta=.02)
        self.assertEqual(identify.displacement(events, "steady", 1740), 0)
        self.assertEqual(identify.displacement(events, "disturbed", 2540), 0)

    def test_reproducible_randomized_balanced_blocks(self):
        contacts = {(i, d): dict(gap_mm=3.1, stiffness_n_per_mm=.55+i/100)
                    for i in range(1, 21) for d in DIGITS}
        plan = schedule(contacts)
        self.assertEqual(schedule(contacts), plan)
        self.assertNotEqual(schedule(contacts, 3), plan)
        self.assertEqual(len({r["trial_id"] for r in plan}), 120)
        for n in range(40):
            group = plan[n*3:n*3+3]
            self.assertEqual({r["mode"] for r in group}, set(MODES))
            self.assertEqual({r["block"] for r in group}, {n+1})
        for p in range(1, 5):
            for repeat in range(1, 6):
                shared = [r for r in plan if r["profile_id"] == f"V{p}" and r["repeat"] == repeat]
                self.assertEqual(len(shared), 6)
                for key in ["jitter_phase", "stiffness_n_per_mm", *(f"gap_{d}_mm" for d in DIGITS)]:
                    self.assertEqual(len({r[key] for r in shared}), 1)

    def test_native_replay_uses_estimate_and_leaves_physical_outcomes_empty(self):
        params = {d: (3.13, .775) for d in DIGITS}
        steps = [dict(start_ms=1400, end_ms=4380, estimated_delta_mm=0.0),
                 dict(start_ms=4380, end_ms=11400, estimated_delta_mm=.39)]
        traces = simulate(Path(os.environ["HAND_TEST_DEVICE"]), "M2", "disturbed", 2, params, steps)
        for trace in traces.values():
            self.assertEqual(trace[218]["gap_delta_mm"], 0)
            self.assertEqual(trace[219]["gap_delta_mm"], .39)
            self.assertTrue(all(r["state"] == "HOLD" for r in trace[START:END]))
        spec = dict(source="synthetic", trial_id="SIM-001", block=1, profile_id="V1",
                    repeat=1, mode="M2", condition="disturbed")
        results = trial_metrics(spec, traces, steps)
        self.assertEqual(results["opportunities"], 5)
        for name in ("retention_success", "displacement_mm", "measured_force_n", "video_file"):
            self.assertIsNone(results[name])
