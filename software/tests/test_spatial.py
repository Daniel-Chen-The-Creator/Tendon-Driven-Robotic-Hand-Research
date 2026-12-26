"""Dependency-free validation of the 3D protocol, fault histories and joint geometry."""

import os
import subprocess
import unittest
from xml.etree import ElementTree as ET

from host.refinement import DATA
from spatial.audit import validate, score, native_check, stream
from spatial.model import Block, xml
from spatial.schema import BLOCKS, STEPS, cases, identifier

ROOT = DATA / "spatial"


class Geometry(unittest.TestCase):
    def test_mechanism(self):
        fixture = ET.fromstring(xml(BLOCKS[1]))
        self.assertEqual(len(fixture.findall("./worldbody//joint")), 15)
        self.assertEqual(len(fixture.findall("./worldbody//freejoint")), 1)
        self.assertEqual(len(fixture.findall("./actuator/position")), 5)
        paths = fixture.findall("./tendon/fixed")
        self.assertEqual([len(t.findall("joint")) for t in paths], [3] * 5)
        self.assertEqual(len({j.attrib["joint"] for t in paths for j in t}), 15)
        self.assertEqual((ROOT / "fixture.xml").read_text(encoding="utf-8"), xml(BLOCKS[1]))
        self.assertEqual(len(set(map(identifier, cases()))), 480)
        for settings in (dict(mu=-0.1), dict(width=0.09), dict(offset=0.1), dict(mass=float("nan"))):
            with self.assertRaises(ValueError):
                Block(**settings)

    def test_native_rejects_bad_frame_and_overload(self):
        exe = os.environ["HAND_TEST_SPATIAL"]
        for message in (
            "S2 0 -99999 0 0 0 0 0",
            "S1 0 0 0 0 0 0 0",
            "S1 0 -99999 0 0 0 0 1024",
            "S1 1 -99999 0 0 0 0 0",
            "S1 0 -99999 0 0 0 0 0 ",
            "S1 0 -99999 0 0 0 0 0\x00",
        ):
            r = subprocess.run(
                [exe, "M3"], input=message + "\n", text=True, capture_output=True, timeout=5
            )
            self.assertEqual((r.returncode, r.stdout), (2, ""))
        for value, code in [(-1, 2), (800, 3)]:
            r = subprocess.run(
                [exe, "M3"],
                input=f"S1 0 -99999 {value} 0 0 0 0\n",
                text=True,
                capture_output=True,
                timeout=5,
            )
            self.assertEqual(r.returncode, 3)
            self.assertEqual(list(map(int, r.stdout.split()[3:6])), [5, code, 0])

    def test_sampling_phase_is_observable(self):
        case = STEPS[0], BLOCKS[1], "pull", "M3"
        prev, now = list(stream(ROOT / "sampling.csv.gz", "phase"))
        self.assertEqual((prev[0], now[0]), ("previous", "current"))
        self.assertEqual(len(prev[1]), 75)
        self.assertEqual(len(now[1]), 650)
        with self.assertRaisesRegex(ValueError, "moment arms"):
            validate(case, prev[1], probe="current")
        for phase, frames in (prev, now):
            validate(case, frames, probe=phase)
            native_check(os.environ["HAND_TEST_SPATIAL"], "M3", frames)
        a, b = score(case, prev[1]), score(case, now[1])
        self.assertEqual((a["fault_ms"], a["max_adc"], a["failed_digits"]), (1480, 807, "thumb"))
        self.assertIsNone(a["within_5mm"])
        self.assertEqual(a["qualified"], 0)
        self.assertEqual(b["complete"], 1)

    def test_tamper_and_missing_release(self):
        case = next(cases())
        name, frames = next(stream(ROOT / "frames.csv.gz"))
        self.assertEqual(name, identifier(case))
        validate(case, frames)
        native_check(os.environ["HAND_TEST_SPATIAL"], case[-1], frames)
        for col, bad in [
            (0, 1),
            (1, 0),
            (2, 1),
            (6, 0),
            (10, -1),
            (29, -1),
            (34, 300000),
            (44, 601),
            (54, 3),
            (69, 10000),
            (74, 37000),
        ]:
            changed = frames.copy()
            changed[0] = (*frames[0][:col], bad, *frames[0][col + 1 :])
            with self.assertRaises(ValueError):
                validate(case, changed)
        with self.assertRaises(ValueError):
            validate(case, frames[:-1])


if __name__ == "__main__":
    unittest.main()
