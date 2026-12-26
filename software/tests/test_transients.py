"""Make short windows explicit and keep the pre-pull denominator identifiable."""

import os
import unittest

from host.refinement import DATA, records
from spatial.audit import validate, native_check, stream
from spatial.schema import TRANSIENT
from transients import SIZES, added, name, summarize


class TransientTests(unittest.TestCase):
    def test_distinct_steps_and_cases(self):
        self.assertEqual([x * 1e6 for x in SIZES], [500, 250, 125, 62.5, 31.25, 15.625])
        keys = [name(c) for c in added()]
        self.assertEqual(len(set(keys)), 480)
        self.assertIn("15.625-S1-+0-M3", keys)

    def test_explicit_controller_window(self):
        case = next(added())
        key, frames = next(stream(DATA / "transients/frames.csv.gz"))
        self.assertEqual(key, name(case))
        self.assertEqual(len(frames), TRANSIENT)
        validate(case, frames, transient=True)
        native_check(os.environ["HAND_TEST_SPATIAL"], case[3], frames, transient=True)
        with self.assertRaisesRegex(ValueError, "truncation"):
            validate(case, frames)
        with self.assertRaisesRegex(ValueError, "status"):
            native_check(os.environ["HAND_TEST_SPATIAL"], case[3], frames)
        with self.assertRaises(ValueError):
            validate(case, frames[:-1], transient=True)

    def test_mask_uses_chronological_resolution_order(self):
        rows = [
            dict(
                block="S" + str(j),
                offset_um=0,
                arm="M3",
                step_us=step * 1e6,
                overload=i % 2,
                peak_thumb_adc=799 + i % 2,
            )
            for j in range(120)
            for i, step in enumerate(SIZES)
        ]
        transitions, profiles = summarize(rows)
        self.assertEqual([r["changed"] for r in transitions], [120] * 5)
        self.assertTrue(all(r["mask"] == "b010101" for r in profiles))
        self.assertEqual([r["new"] for r in transitions], [120, 0, 120, 0, 120])
        with self.assertRaises(ValueError):
            summarize(rows[1:])
        rows[0] = rows[1]
        with self.assertRaises(ValueError):
            summarize(rows)

    def test_archived_outcomes_balance(self):
        rows = list(records(DATA / "transients/steps.csv"))
        self.assertEqual(len(rows), 5)
        for r in rows:
            self.assertEqual(int(r["n"]), 120)
            self.assertEqual(int(r["changed"]), int(r["new"]) + int(r["cleared"]))
            self.assertEqual(
                int(r["overload_coarse"]) + int(r["new"]) - int(r["cleared"]), int(r["overload_fine"])
            )


if __name__ == "__main__":
    unittest.main()
