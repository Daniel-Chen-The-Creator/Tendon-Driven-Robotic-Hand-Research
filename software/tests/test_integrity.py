"""Negative controls for the offline verification command."""

from pathlib import Path
import tempfile
import unittest

from verify import checksum, interval, provenance


class Integrity(unittest.TestCase):
    def test_calendar_boundaries(self):
        self.assertEqual(interval(1), "Oct 26 – Nov 1, 2026")
        self.assertEqual(interval(10), "Dec 28, 2026 – Jan 3, 2027")
        self.assertEqual(interval(20), "Mar 8 – Mar 14, 2027")

    def test_reject_edits_duplicates_and_outside_files(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            output = root / "results/simulation/input.csv"
            manifest = root / "docs/reports/test.sha256"
            output.parent.mkdir(parents=True)
            manifest.parent.mkdir(parents=True)
            output.write_bytes(b"synthetic\n")
            line = checksum(output) + "  results/simulation/input.csv\n"
            manifest.write_text(line)
            expected = {"test": (1, checksum(manifest))}
            self.assertEqual(provenance(root, expected), 1)
            output.write_bytes(b"changed\n")
            with self.assertRaisesRegex(ValueError, "Changed data"):
                provenance(root, expected)
            output.write_bytes(b"synthetic\n")
            manifest.write_text(line * 2)
            with self.assertRaisesRegex(ValueError, "Changed manifest"):
                provenance(root, expected)
            with self.assertRaisesRegex(ValueError, "Repeated"):
                provenance(root, {"test": (2, checksum(manifest))})
            manifest.write_text(line.replace("results/simulation/input.csv", "docs/reports/test.sha256"))
            with self.assertRaisesRegex(ValueError, "Unexpected output"):
                provenance(root, {"test": (1, checksum(manifest))})
