"""Model, protocol and integration checks. Run via python3 software/run.py."""

import csv
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import sys
import unittest
from unittest.mock import patch

from host import logger, validate
from host.logger import FIELDS, parse_reply, read_frame, record_cycle
from host.replay import write_replay
from sim.model import (CURVE, FINGERS, FIX, PRESCALE, PROFILE, RATE_DEG_S,
                       STALL_N_MM, TICK_US, Servo, adc_count, fsr_ohm, pwm_delta)


class ComponentTests(unittest.TestCase):
    def test_resource_map(self):
        self.assertEqual(PROFILE["thumb_rotation_channel"], 0)
        self.assertEqual([(f["name"], f["pwm"], f["adc"]) for f in FINGERS], [
            ("thumb", 1, "A0"), ("index", 2, "A1"), ("middle", 3, "A2"),
            ("ring", 4, "A3"), ("pinky", 5, "A6")])

    def test_pwm_quantization(self):
        self.assertEqual(PRESCALE, 121)
        self.assertAlmostEqual(TICK_US, 4.88)
        self.assertEqual([pwm_delta(v) for v in (0, 10, 600)], [0, 2, 123])

    def test_speed_limit_stall_and_release(self):
        self.assertAlmostEqual(STALL_N_MM, 176.5197)
        self.assertEqual(RATE_DEG_S, 600)
        motor = Servo()
        motor.advance(600)
        self.assertAlmostEqual(motor.angle, 12)
        motor.advance(600, STALL_N_MM)
        self.assertEqual(motor.angle, 12)
        motor.advance(600, STALL_N_MM / 2)
        self.assertAlmostEqual(motor.angle, 18)
        motor.advance(0, STALL_N_MM)
        self.assertLess(motor.angle, 18)

    def test_fsr_curve_and_range(self):
        for gf, resistance in CURVE:
            self.assertAlmostEqual(fsr_ohm(gf * 0.00980665), resistance)
        self.assertGreater(fsr_ohm(0), 10_000_000)
        with self.assertRaises(ValueError):
            fsr_ohm(21)
        samples = [fsr_ohm(i / 100) for i in range(1901)]
        self.assertEqual(samples, sorted(samples, reverse=True))

    def test_adc_rails_and_divider(self):
        self.assertEqual(adc_count(FIX["divider_ohm"]), 512)
        self.assertEqual(adc_count(0), 1023)
        self.assertEqual(adc_count(20_000_000, -2), 0)
        self.assertEqual(adc_count(fsr_ohm(0.980665)), 401)


class ProtocolTests(unittest.TestCase):
    executable = os.environ.get("HAND_TEST_DEVICE")

    def transact(self, requests):
        result = subprocess.run([self.executable, "M1"], text=True, timeout=5, check=True,
                                input="\n".join(requests) + "\n", capture_output=True)
        lines = result.stdout.splitlines()
        self.assertEqual(len(lines), len(requests))
        return [parse_reply(req, line) for req, line in zip(requests, lines)]

    def test_each_digit_stops_independently(self):
        for i in range(5):
            adc = ["0"] * 5
            adc[i] = "300"
            requests = ["V1 0 CLOSE 0 0 0 0 0"]
            requests.extend(f"V1 {t} TICK " + " ".join(adc) for t in (20, 40, 60, 80))
            replies = self.transact(requests)
            self.assertEqual(replies[3][i].state, "CONTACT")
            for j, reply in enumerate(replies[-1]):
                self.assertEqual(reply.command, 30 if i == j else 50)
                self.assertEqual(reply.state, "HOLD" if i == j else "APPROACH")

    def test_fault_and_global_stop(self):
        frames = self.transact(["V1 0 CLOSE 0 0 0 0 0", "V1 20 TICK 0 800 -1 0 0",
                                "V1 40 STOP 0 0 0 0 0"])
        self.assertEqual([r.fault for r in frames[1]], ["NONE", "OVERLOAD", "SENSOR", "NONE", "NONE"])
        self.assertTrue(all(r.state == "FAULT" for r in frames[2]))
        self.assertEqual([r.command for r in frames[1]], [r.command for r in frames[2]])

    def test_fault_aborts_before_any_axis_advances(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(Servo, "advance") as advance:
            log = Path(tmp) / "fault.csv"
            readings = [(0, 0, 0, 20000000)] * 4 + [(800, 0, 0, 20000000)]
            with patch.object(logger.Finger, "read", side_effect=readings):
                with self.assertRaisesRegex(RuntimeError, "OVERLOAD"):
                    logger.record(Path(self.executable), log)
            advance.assert_not_called()
            with log.open(encoding="utf-8", newline="") as stream:
                self.assertEqual([r["fault"] for r in csv.DictReader(stream)], ["NONE"] * 4 + ["OVERLOAD"])

    def test_early_samples_do_not_count(self):
        frames = self.transact(["V1 0 CLOSE 0 0 0 0 0"] +
                               [f"V1 {t} TICK 500 0 0 0 0" for t in (1, 2, 3, 20)])
        self.assertEqual([row[0].command for row in frames], [10, 10, 10, 10, 20])
        self.assertEqual(frames[-1][0].state, "APPROACH")

    def test_malformed_requests(self):
        for bad in ("V1 20CLOSE 0 0 0 0 0", "V2 0 CLOSE 0 0 0 0 0", "V1 0 CLOSE 1", "V1 -1 CLOSE 0 0 0 0 0",
                    "V1 0 BAD 0 0 0 0 0", "V1 0 CLOSE 0 0 0 0 0 extra"):
            r = subprocess.run([self.executable, "M1"], text=True, input=bad + "\n",
                               capture_output=True, timeout=5)
            self.assertEqual(r.returncode, 2)
            self.assertEqual(r.stdout, "")

    def test_request_framing_before_step(self):
        good = "V1 0 CLOSE 0 0 0 0 0"
        for bad in (good, good + "\x00\n", good + " " * 1024 + "\n"):
            with self.subTest(length=len(bad)):
                r = subprocess.run([self.executable, "M1"], text=True, input=bad,
                                   capture_output=True, timeout=5)
                self.assertEqual(r.returncode, 2)
                self.assertEqual(r.stdout, "")
        # A complete first frame is still acknowledged before a truncated second.
        r = subprocess.run([self.executable, "M0"], text=True,
                           input=good + "\nV1 20 TICK 0 0 0 0 0", capture_output=True, timeout=5)
        self.assertEqual(r.returncode, 2)
        self.assertEqual(r.stdout, good + " APPROACH 10 NONE" * 5 + "\n")

    def test_reply_framing_and_commands(self):
        request = "V1 0 CLOSE 0 0 0 0 0"
        frame = request + " APPROACH 10 NONE" * 5
        self.assertEqual(parse_reply(request, frame), parse_reply(request, frame + "\n"))
        for bad in (frame + "\n\n", frame.replace(" CLOSE", "\tCLOSE"),
                    frame.replace(" APPROACH", "\nAPPROACH", 1),
                    frame.replace(" 10 ", " 010 "), frame.replace(" 10 ", " 11 "),
                    frame.replace("APPROACH", "OPEN"), frame.replace("APPROACH 10", "HOLD 0"),
                    frame.replace("APPROACH", "CONTACT"),
                    frame.replace("APPROACH 10 NONE", "FAULT 10 NO_CONTACT")):
            with self.subTest(reply=bad), self.assertRaises(ValueError):
                parse_reply(request, bad)

    def test_stuck_device_killed_before_context_exit(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(logger, "record_cycle"), \
                patch.object(subprocess, "Popen") as spawn:
            device = spawn.return_value.__enter__.return_value
            device.wait.side_effect = subprocess.TimeoutExpired("device", 5)
            device.poll.return_value = None
            with self.assertRaises(subprocess.TimeoutExpired):
                logger.record(Path("device"), Path(tmp) / "test.csv")
            device.kill.assert_called_once()

    def test_invalid_reply_stream(self):
        for payload, error in [(b"V1\nextra", ValueError), (b"V1\n\n", ValueError),
                               (b"x" * 513 + b"\n", ValueError), (b"V1", EOFError)]:
            with self.subTest(payload=payload):
                program = f"import os; os.write(1, {payload!r})"
                with subprocess.Popen([sys.executable, "-c", program], stdout=subprocess.PIPE) as proc:
                    with self.assertRaises(error):
                        read_frame(proc)

    def test_partial_reply_has_deadline(self):
        program = "import sys; sys.stdout.write('V1 '); sys.stdout.flush(); sys.stdin.read()"
        with subprocess.Popen([sys.executable, "-c", program], stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE) as proc:
            with self.assertRaises(TimeoutError):
                read_frame(proc, timeout=0.2)

    def test_contact_confirmed_on_last_allowed_tick(self):
        req = [f"V1 {20*i} " + ("CLOSE" if not i else "TICK") +
               (" 0" if i < 60 else " 300") * 5 for i in range(63)]
        frames = self.transact(req)
        self.assertEqual([s[0].command for s in frames[59:]], [600] * 4)
        self.assertEqual(frames[-1][0].state, "CONTACT")
        trace = []
        for i in range(650):
            state, command = ("APPROACH", min(600, 10 * (i + 1)))
            if i == 62:
                state = "CONTACT"
            elif i > 62:
                state = "HOLD"
            if i >= 570:
                command = max(0, 600 - 10 * (i - 569))
                state = "RELEASE" if command else "OPEN"
            trace.append(dict(finger="index", state=state, command_permille=command,
                              fsr_adc=300 if 60 <= i < 570 else 0, fault="NONE",
                              pwm_delta_ticks=pwm_delta(command), load_n_mm=0, shaft_deg=0,
                              thumb_rotation_deg=0, travel_mm=0, fsr_ohm=20000000))
        result = validate._check_finger(trace, "M1", 1)
        self.assertEqual(result["contact_confirm_ms"], 1240)

    def test_only_unconfirmed_digit_faults_at_travel_limit(self):
        requests = ["V1 0 CLOSE 0 0 0 0 0"]
        requests.extend(f"V1 {i*20} TICK 0 0 0 0 0" for i in range(1, 60))
        requests += ["V1 1200 TICK 300 300 300 300 300", "V1 1220 TICK 300 300 300 300 300",
                     "V1 1240 TICK 300 299 300 300 300", "V1 1260 TICK 0 300 0 0 0"]
        frames = self.transact(requests)
        self.assertEqual([r.state for r in frames[-2]], ["CONTACT", "FAULT"] + ["CONTACT"] * 3)
        self.assertEqual(frames[-1][1], ("FAULT", 600, "NO_CONTACT"))
        self.assertTrue(all(frames[-1][i] == ("HOLD", 600, "NONE") for i in (0, 2, 3, 4)))

    def test_corrupt_reply_or_dropout(self):
        request = "V1 0 CLOSE 0 0 0 0 0"
        frame = request + " APPROACH 10 NONE" * 5
        with self.assertRaises(EOFError):
            parse_reply(request, "")
        for bad in (frame[1:], frame[:-5], frame.replace("10", "601"),
                    frame.replace("APPROACH", "FAULT"), frame.replace("0 CLOSE", "20 CLOSE")):
            with self.assertRaises(ValueError):
                parse_reply(request, bad)

    def paired_cycle(self):
        stream = io.StringIO(newline="")
        writer = csv.writer(stream)
        writer.writerow(FIELDS)
        for mode in ("M0", "M1"):
            with subprocess.Popen([self.executable, mode], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, text=True, bufsize=1) as device:
                record_cycle(device, mode, writer, 1)
        return stream.getvalue()

    def test_corrupt_telemetry(self):
        rows = list(csv.DictReader(io.StringIO(self.paired_cycle())))
        with tempfile.TemporaryDirectory() as tmp, patch.object(validate, "CYCLES", 1):
            log = Path(tmp) / "cycle.csv"
            for i, key, value in [(0, "rotation_delta_ticks", "-999"), (2850, "rotation_delta_ticks", "51"),
                                  (101, "thumb_rotation_deg", "1000"), (-1, "shaft_deg", "42"),
                                  (-1, "travel_mm", "-1"), (128, "fsr_ohm", "-200"),
                                  (0, "fsr_adc", "755"), (3560, "load_n_mm", "1.5")]:
                with self.subTest(field=key, index=i), patch.dict(rows[i], {key: value}):
                    with log.open("w", encoding="utf-8", newline="") as out:
                        writer = csv.DictWriter(out, fieldnames=FIELDS)
                        writer.writeheader()
                        writer.writerows(rows)
                    with self.assertRaises(ValueError):
                        validate.validate(log)

    def test_paired_cycle_and_missing_row(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "cycle.csv"
            data = self.paired_cycle()
            log.write_text(data, encoding="utf-8")
            with patch.object(validate, "CYCLES", 1):
                summary = validate.validate(log)
                self.assertEqual(len(summary), 10)
                self.assertEqual(len({s["held_permille"] for s in summary[5:]}), 5)
                self.assertEqual([(s["contact_confirm_ms"], s["held_permille"]) for s in summary],
                                 [(None, 600)] * 5 + [(660, 330), (720, 360), (600, 300),
                                                      (780, 390), (860, 430)])
                page = Path(tmp) / "replay.html"
                write_replay(log, page)
                payload = page.read_text(encoding="utf-8").split("const data = ")[1].split(";")[0]
                frames = json.loads(payload)
                self.assertEqual([len(f) for f in frames], [650, 650])
                self.assertEqual(len(frames[1][0][1]), 5)
                states = ["OPEN", "APPROACH", "CONTACT", "HOLD", "RELEASE", "FAULT"]
                for i, row in enumerate(csv.DictReader(io.StringIO(data))):
                    mode = ("M0", "M1").index(row["mode"])
                    rotation, samples = frames[mode][int(row["t_ms"]) // 20]
                    self.assertEqual(rotation, float(row["thumb_rotation_deg"]))
                    self.assertEqual(len(samples), 5)
                    self.assertEqual(samples[i % 5], [states.index(row["state"]),
                                                     int(row["command_permille"]),
                                                     int(row["fsr_adc"]), float(row["shaft_deg"])])
                log.write_text(data.replace(data.splitlines(True)[5], "", 1), encoding="utf-8")
                with self.assertRaises(ValueError):
                    validate.validate(log)
