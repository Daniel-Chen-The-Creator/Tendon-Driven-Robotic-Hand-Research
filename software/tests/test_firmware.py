"""Run the two actual sketch loops against in-memory Nano and Wire test doubles."""

import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from bench.capture import Decoder

HERE = Path(__file__).resolve().parent
MOCK = HERE / "nano"


class Sketches(unittest.TestCase):
    def compile(self, name, enabled_test=False):
        folder = HERE.parent / "firmware" / name
        program = (folder / (name + ".ino")).read_text()
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        if enabled_test:
            # Tiny integers for this fake register bank only. No board build or transport.
            self.assertEqual(program.count("{false, 0, 0, 0, 0}"), 1)
            program = program.replace("{false, 0, 0, 0, 0}", "{true, 1, 2, 3, 4}")
        (root / "under_test.h").write_text(program)
        args = [os.environ.get("CXX", "c++"), "-std=c++11", "-Wall", "-Wextra", "-Werror", "-pedantic"]
        for include in (root, MOCK, folder):
            args.extend(("-I", str(include)))
        if name == "bench_logger":
            args.append("-DSENSOR_SKETCH")
        exe = root / "sketch"
        subprocess.run([*args, str(MOCK / "exercise.cpp"), "-o", str(exe)], check=True, timeout=45)
        return exe

    def test_wire_format_and_no_catch_up(self):
        exe = self.compile("bench_logger")
        rows = subprocess.check_output([str(exe)], timeout=5).splitlines(keepends=True)
        self.assertEqual(len(rows), 3)
        self.assertTrue(all(r.endswith(b"\r\n") for r in rows))
        decoder = Decoder()
        self.assertEqual(decoder.accept(rows[0]), (0, 0, 20, 0, 100, 110, 120, 130, 160))
        self.assertEqual(decoder.accept(rows[1]), (1, 1, 40, 20, 100, 110, 120, 130, 160))
        with self.assertRaisesRegex(ValueError, "timing"):
            decoder.accept(rows[2])

    def test_distributed_servo_sketch_stays_disabled(self):
        exe = self.compile("servo_check")
        self.assertEqual(subprocess.check_output([str(exe), "D"], timeout=5), b"LATCHED OFF\r\n")

    def test_mock_wire_errors_burst_release_and_timeout(self):
        exe = self.compile("servo_check", enabled_test=True)
        for scenario in "WTBRI":
            with self.subTest(scenario=scenario):
                log = subprocess.check_output([str(exe), scenario], timeout=5)
                self.assertEqual(log.splitlines(), [b"OFF", b"3", b"4", b"LATCHED OFF"])
