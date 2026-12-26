"""All fixtures are synthetic and temporary. No hardware or physical result is required."""

import csv
from io import BytesIO
import json
import os
from pathlib import Path
import tempfile
import unittest
from xml.etree import ElementTree as ET

from bench.calibrate import SEGMENTS, analyze, calibrate
from bench.demo import exercise
from bench.capture import DIGITS, Decoder, capture, serial_reader, verified
from bench.files import digest, read, save
from bench.trials import (
    ATTEMPTS,
    CATALOG,
    METHODS,
    OBJECTS,
    PREDICTIONS,
    TELEMETRY,
    audit,
    freeze,
    plan,
    schedule,
    score,
    tabulate,
    wilson,
)


def frame(seq, ms, v=100):
    wire = f"F1,{seq},{ms},{v},{v},{v},{v},{v}".encode("ascii")
    return wire + b"," + str(sum(wire) % 256).encode() + b"\r\n"


def update(path, records, fields=None):
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fields or list(records[0]))
        writer.writeheader()
        writer.writerows(records)


class Temporary(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)


class Logger(Temporary):
    def test_rollover(self):
        d = Decoder()
        d.accept(frame(2**32 - 1, 2**32 - 10))
        self.assertEqual(d.accept(frame(0, 10, 1023)), (1, 0, 10, 20, 1023, 1023, 1023, 1023, 1023))

    def test_bad_frames(self):
        for wire in (
            b"",
            b"\n",
            b"\xff\n",
            frame(0, 1)[:-1],
            frame(1, 20, 1024),
            frame(0, 2, -1),
            frame(5, 1).replace(b"F1,", b"F2,"),
            frame(5, 0).replace(b"100", b"101", 1),
        ):
            with self.assertRaises(ValueError):
                Decoder().accept(wire)
        for seq, ms in ((0, 40), (1, 10), (1, 39), (1, 46), (2, 40)):
            d = Decoder()
            d.accept(frame(0, 20))
            with self.assertRaises(ValueError):
                d.accept(frame(seq, ms))

    def test_partial_capture_preserves_original(self):
        dest = self.root / "record"
        data = frame(1, 10) + frame(2, 30)[:8]
        with self.assertRaises(ValueError):
            capture(BytesIO(data).readline, dest, 3, "synthetic", "S", "M", "R")
        self.assertEqual((dest / "frames.bin").read_bytes(), data)
        self.assertEqual(json.loads((dest / "capture.json").read_text())["accepted"], 1)
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            verified(dest)
        with self.assertRaises(FileExistsError):
            capture(BytesIO().readline, dest, 1, "synthetic", "S", "M", "R")

    def test_manifest_and_csv_tamper(self):
        dest = self.root / "record"
        capture(BytesIO(frame(0, 0)).readline, dest, 1, "synthetic", "S", "M", "R")
        info, rows = verified(dest)
        self.assertEqual(info["accepted"], 1)
        self.assertEqual((rows[0]["sample_index"], rows[0]["index"]), ("0", "100"))
        path = dest / "samples.csv"
        path.write_text(path.read_text().replace("100", "101", 1))
        with self.assertRaisesRegex(ValueError, "Changed"):
            verified(dest)
        meta = json.loads((dest / "capture.json").read_text())
        meta["sha256"]["samples.csv"] = digest(path)
        (dest / "capture.json").write_text(json.dumps(meta))
        with self.assertRaisesRegex(ValueError, "does not match"):
            verified(dest)

    @unittest.skipUnless(hasattr(os, "openpty"), "POSIX pseudo-terminal required")
    def test_in_memory_virtual_terminal_only(self):
        master, slave = os.openpty()
        self.addCleanup(os.close, master)
        self.addCleanup(os.close, slave)
        with serial_reader(os.ttyname(slave)) as receive:
            wires = [frame(i, 20 * i) for i in range(4)]
            os.write(master, b"".join(wires))
            self.assertEqual([receive() for _ in wires], wires)


class Calibration(Temporary):
    def test_offline_exercise(self):
        demo = self.root / "demo"
        exercise(demo)
        report = json.loads((demo / "analysis/manifest.json").read_text())
        self.assertEqual(report["source"], "synthetic")
        self.assertFalse(report["force_conversion_approved"])
        self.assertEqual(len(report["outputs"]), 8)
        info, rows = verified(demo / "index-validation-1")
        self.assertEqual(info["accepted"], 800)
        self.assertGreater(int(rows[310]["index"]), int(rows[310]["ring"]))
        with self.assertRaises(FileExistsError):
            exercise(demo)

    def fixture(self, digits=("thumb",), monotone=True):
        rows = []
        for digit in digits:
            for ix, (split, repeat) in enumerate(
                (("fit", 1), ("fit", 2), ("validation", 1), ("remount", 1))
            ):
                name = f"{digit}-{ix}"
                wire = bytearray()
                for j, n in enumerate((0, 1, 2, 2, 1, 0)):
                    direction = "up" if j < 3 else "down"
                    rows.append(
                        dict(
                            capture=name,
                            finger=digit,
                            partition=split,
                            repeat=repeat,
                            direction=direction,
                            reference_n=n,
                            first=50 * j,
                            stop=50 * j + 50,
                            standard_id="STD",
                        )
                    )
                    base = 20 + 100 * (n if monotone else 0) + ix + int(j >= 3) * 4
                    for i in range(j * 50, j * 50 + 50):
                        wire += frame(i, 1000 * DIGITS.index(digit) + ix * 10000 + 20 * i, base + i % 3)
                capture(
                    BytesIO(wire).readline,
                    self.root / name,
                    300,
                    "synthetic",
                    "S",
                    "B" if split == "remount" else "A",
                    "R",
                )
        path = self.root / "segments.csv"
        save(path, rows, SEGMENTS)
        return path

    def test_all_five_and_plot(self):
        path = self.fixture(DIGITS)
        out = self.root / "cal"
        calibrate(path, out)
        with (out / "diagnostics.csv").open() as f:
            res = list(csv.DictReader(f))
        self.assertEqual(len(res), 5)
        for r in res:
            self.assertEqual(r["source"], "synthetic")
            self.assertEqual(float(r["max_hysteresis_adc"]), 4.0)
            self.assertGreater(float(r["remount_rmse_adc"]), float(r["held_out_rmse_adc"]))
            self.assertEqual(r["force_conversion_approved"], "False")
            ET.parse(out / (r["finger"] + ".svg"))

    def test_no_overlap_or_partition_leak(self):
        path = self.fixture()
        items = read(path, SEGMENTS)
        items[1]["first"] = "30"
        update(path, items)
        with self.assertRaisesRegex(ValueError, "Overlapping"):
            analyze(path, "thumb")
        update(path, items[:1] + items[2:6])
        with self.assertRaises(ValueError):
            analyze(path, "thumb")

    def test_nonmonotone(self):
        path = self.fixture(monotone=False)
        with self.assertRaisesRegex(ValueError, "Nonmonotone"):
            analyze(path, "thumb")

    def test_reject_mixed_sources(self):
        path = self.fixture()
        meta = self.root / "thumb-1" / "capture.json"
        meta.write_text(json.dumps(dict(json.loads(meta.read_text()), source="bench_input")))
        with self.assertRaisesRegex(ValueError, "Mixed"):
            analyze(path, "thumb")


class TrialAccounting(Temporary):
    def prospective(self, reduce=False):
        root = self.root / "plan"
        plan(root, reduce)
        config = json.loads((root / "protocol.json").read_text())
        self.identity = dict(
            hardware_revision="H", firmware_commit="a" * 40, config_id="C", calibration_id="K"
        )
        config.update(
            source="synthetic",
            pilot_signoff="P",
            protocol_id="S",
            feedback_mode="" if reduce else "M2P",
            limit_mm=5,
            predictions_included=True,
            **self.identity,
        )
        (root / "protocol.json").write_text(json.dumps(config))
        (root / "protocol.md").write_text("# Synthetic unit test only\n")
        update(
            root / "objects.csv",
            [
                dict(
                    object_id=o,
                    specimen_id="F" + o,
                    mass_g=10,
                    width_mm=25,
                    height_mm=50,
                    surface="fixture",
                    held_out=1,
                )
                for o in OBJECTS
            ],
            CATALOG,
        )
        self.slots = schedule(METHODS[:2] if reduce else METHODS)
        update(
            root / "predictions.csv",
            [
                dict(
                    slot_id=s["slot_id"],
                    model_commit="a" * 40,
                    predicted_peak_mm=1.5,
                    predicted_within_limit=1,
                )
                for s in self.slots
            ],
            PREDICTIONS,
        )
        freeze(root)
        return root

    def attempt(self, trial_id, idx=0, **changes):
        s = self.slots[idx]
        r = dict(
            trial_id=trial_id,
            slot_id=s["slot_id"],
            object_id=s["object_id"],
            condition=s["condition"],
            controller=s["controller"],
            operator="T",
            session="Q",
            replacement_for="",
            unsupported_ms=10000,
            dropped=0,
            max_drop_mm=1,
            excess_deformation=0,
            fault_code="NONE",
            **self.identity,
        )
        r.update(changes)
        if not r.get("invalid_reason"):
            video = self.root / "plan" / (trial_id + ".mock")
            video.write_bytes(("SYNTHETIC" + trial_id).encode())
            data = video.with_suffix(".csv")
            point = dict.fromkeys(TELEMETRY, 100)
            point.update(trial_id=trial_id, state="HOLD" if r["fault_code"] == "NONE" else "FAULT",
                         fault_code=r["fault_code"])
            save(data, [dict(point, elapsed_ms=i) for i in range(0, int(r["unsupported_ms"]) + 1, 20)])
            r.update(
                video=video.name,
                video_sha256=digest(video),
                telemetry=data.name,
                telemetry_sha256=digest(data),
            )
        return r

    def edited_trace(self, root, attempt, edit, trailing=b""):
        path = root / attempt["telemetry"]
        rows = read(path, TELEMETRY)
        edit(rows)
        update(path, rows, TELEMETRY)
        if trailing:
            with path.open("ab") as target:
                target.write(trailing)
        record = dict(attempt, telemetry_sha256=digest(path))
        update(root / "attempts.csv", [record], ATTEMPTS)
        return audit(root)[0][0]

    def test_hold_requires_an_uninterrupted_legal_state(self):
        root = self.prospective()
        for state in ("OPEN", "UNDEFINED", "RELEASE", "APPROACH", "CONTACT"):
            with self.subTest(state=state), self.assertRaisesRegex(ValueError, "state|HOLD"):
                self.edited_trace(root, self.attempt(state), lambda rows: rows[250].update(state=state))
        for state in ("OPEN", "UNDEFINED"):
            def replace_all(rows):
                for row in rows:
                    row["state"] = state
            with self.subTest(entire=state), self.assertRaises(ValueError):
                self.edited_trace(root, self.attempt(state + "all"), replace_all)

    def test_fault_latches_and_remains_a_negative_outcome(self):
        root = self.prospective()
        event = self.attempt("F", fault_code="STOP", unsupported_ms=500)
        def truncate_fault(rows):
            rows[-1].update(state="HOLD", fault_code="NONE")
        with self.assertRaisesRegex(ValueError, "latched"):
            self.edited_trace(root, event, truncate_fault)
        with self.assertRaisesRegex(ValueError, "state"):
            self.edited_trace(root, self.attempt("G"), lambda rows: rows[4].update(fault_code="STOP"))
        early = self.attempt("H", fault_code="STOP", unsupported_ms=500)
        def terminal(rows):
            for frame in rows[:-1]:
                frame.update(state="HOLD", fault_code="NONE")
        result = self.edited_trace(root, early, terminal)
        self.assertEqual((result["status"], result["success"], result["fault"]), ("valid", 0, 1))

    def test_partial_fault_cannot_disappear_from_exclusion(self):
        root = self.prospective()
        for i, suffix in enumerate((b"T,10020,2\n", b'"unclosed', b"\xff\n")):
            item = dict(self.attempt(f"T{i}"), invalid_reason="sync_failure")
            with self.subTest(i=i), self.assertRaisesRegex(ValueError, "review|recorded fault"):
                self.edited_trace(root, item,
                                  lambda rows: rows[0].update(state="FAULT", fault_code="STOP"),
                                  suffix)

    def test_excluded_telemetry_still_needs_the_right_recording(self):
        root = self.prospective()
        item = dict(self.attempt("T"), invalid_reason="sync_failure")
        with self.assertRaisesRegex(ValueError, "Mismatched"):
            self.edited_trace(root, item, lambda rows: rows[0].update(trial_id="OTHER"))

    def test_post_roll_is_validated_but_does_not_change_the_peak(self):
        root = self.prospective()
        def append_peak(rows):
            rows[-1].update(adc_middle="421")
            rows.append(dict(rows[-1], elapsed_ms=10020, state="RELEASE", adc_middle="999"))
        report = self.edited_trace(root, self.attempt("T"), append_peak)
        self.assertEqual((report["peak_adc"], report["success"]), (421, 1))
        with self.assertRaisesRegex(ValueError, "Invalid integer"):
            self.edited_trace(root, self.attempt("U"),
                              lambda rows: rows.append(dict(rows[-1], elapsed_ms=10020, adc_index=1024)))

    def test_post_roll_cannot_mask_missing_hold_coverage(self):
        root = self.prospective()
        def late(rows):
            del rows[-3:]
            rows.append(dict(rows[-1], elapsed_ms=10020, state="OPEN"))
        with self.assertRaisesRegex(ValueError, "Missing telemetry"):
            self.edited_trace(root, self.attempt("T"), late)

    def test_schedule_and_no_frozen_hardware_claim(self):
        for methods in (METHODS, METHODS[:2]):
            slots = schedule(methods)
            self.assertEqual(len(slots), 40 * len(methods))
            self.assertEqual(slots, schedule(methods))
            for i in range(1, 41):
                block = [s for s in slots if int(s["block"]) == i]
                self.assertCountEqual([s["controller"] for s in block], methods)
                self.assertEqual(len({(r["condition"], r["object_id"]) for r in block}), 1)
        root = self.root / "blank"
        plan(root)
        with self.assertRaisesRegex(ValueError, "Pending"):
            freeze(root)

    def test_wilson(self):
        self.assertEqual(wilson(0, 0), (None, None))
        self.assertEqual(wilson(0, 5), (0.0, 0.434482))
        self.assertEqual(wilson(5, 5), (0.565518, 1.0))
        with self.assertRaises(ValueError):
            wilson(2, 1)

    def test_empty_two_arm_and_freeze_guard(self):
        root = self.prospective(True)
        slots, cells = audit(root)
        self.assertEqual(len(slots), 80)
        self.assertTrue(
            all(g["valid"] == 0 and g["successes"] is None and g["missing"] == 5 for g in cells)
        )
        (root / "protocol.md").write_text("# Revised")
        with self.assertRaisesRegex(ValueError, "Frozen"):
            audit(root)

    def test_failure_and_replacement(self):
        root = self.prospective()
        bad = self.attempt("T1", invalid_reason="video_missing")
        good = self.attempt("T2", replacement_for="T1")
        fail = self.attempt("T3", 1, unsupported_ms=500, dropped=1, max_drop_mm=6)
        update(root / "attempts.csv", [bad, good, fail], ATTEMPTS)
        slots, groups = audit(root)
        self.assertEqual(slots[0]["success"], 1)
        self.assertEqual(slots[1]["success"], 0)
        self.assertEqual(slots[0]["invalid_attempts"], 1)
        self.assertEqual(slots[0]["residual_mm"], -0.5)
        self.assertEqual(slots[1]["agreement"], 0)
        self.assertEqual(sum(c["valid"] for c in groups), 2)
        self.assertEqual(slots[2]["status"], "missing")
        tabulate(root, self.root / "stats")
        self.assertTrue((self.root / "stats" / "groups.csv").exists())
        update(
            root / "attempts.csv", [bad, good, fail, self.attempt("T4", 1, replacement_for="T3")], ATTEMPTS
        )
        with self.assertRaisesRegex(ValueError, "cannot be replaced"):
            audit(root)

    def test_valid_failure_criteria(self):
        row = dict(
            unsupported_ms="10000", max_drop_mm="5", dropped="0", excess_deformation="0", fault_code="NONE"
        )
        self.assertEqual(score(row, 5)["success"], 1)
        for k, v in dict(
            unsupported_ms="9999",
            max_drop_mm="5.01",
            dropped="1",
            excess_deformation="1",
            fault_code="STOP",
        ).items():
            self.assertEqual(score({**row, k: v}, 5)["success"], 0)

    def test_duplicate_recording_and_unreported_fault(self):
        root = self.prospective()
        first = self.attempt("T1")
        second = self.attempt("T2", 1, fault_code="STOP")
        ledger = root / "attempts.csv"
        update(
            ledger,
            [first, dict(second, video=first["video"], video_sha256=first["video_sha256"])],
            ATTEMPTS,
        )
        with self.assertRaisesRegex(ValueError, "Duplicate recording"):
            audit(root)
        update(ledger, [first, dict(second, invalid_reason="sync_failure", fault_code="NONE")], ATTEMPTS)
        with self.assertRaisesRegex(ValueError, "recorded fault"):
            audit(root)
        update(ledger, [first, second], ATTEMPTS)
        self.assertEqual(audit(root)[0][1]["success"], 0)

    def test_complete_synthetic_ledger(self):
        root = self.prospective()
        rows = [
            self.attempt(f"R{i:03d}", i, max_drop_mm=6 if s["repeat"] == "1" else 2)
            for i, s in enumerate(self.slots)
        ]
        update(root / "attempts.csv", rows, ATTEMPTS)
        slots, cells = audit(root)
        self.assertEqual((len(slots), len(cells)), (120, 24))
        for g in cells:
            self.assertEqual((g["valid"], g["successes"], g["missing"], g["proportion"]), (5, 4, 0, 0.8))
            self.assertEqual(g["threshold_agreement"], 0.8)
            self.assertEqual(g["peak_mae_mm"], 1.3)

    def test_tamper_and_exclusion_guards(self):
        root = self.prospective()
        item = self.attempt("T1")
        for key, value in [
            ("condition", "wrong"),
            ("replacement_for", "T9"),
            ("hardware_revision", "B"),
            ("telemetry_sha256", "f" * 64),
            ("fault_code", "STOP"),
            ("invalid_reason", "bad_grasp"),
        ]:
            update(root / "attempts.csv", [{**item, key: value}], ATTEMPTS)
            with self.assertRaises(ValueError):
                audit(root)
        update(root / "attempts.csv", [dict(item, invalid_reason="fixture_error", dropped=1)], ATTEMPTS)
        with self.assertRaisesRegex(ValueError, "known failure"):
            audit(root)
