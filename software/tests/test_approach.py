"""Compare contact decisions at the travel limit with the compiled controller."""

from itertools import product
import os
import subprocess
import unittest

from check_studies import command
from host.logger import parse_reply
from sim.approach import Approach, NoContact
from sim.uncertainty import Feedback, SETTINGS


def native(mode, readings):
    version = "V1" if mode == "M1" else "V2"
    lines = [
        f"{version} {tick * 20} {'CLOSE' if tick == 0 else 'TICK'} " + " ".join(map(str, sample))
        for tick, sample in enumerate(zip(*readings))
    ]
    result = subprocess.run(
        [os.environ["HAND_TEST_DEVICE"], mode], input="\n".join(lines) + "\n",
        capture_output=True, check=True, text=True, timeout=5,
    )
    answers = result.stdout.splitlines()
    if len(answers) != len(lines):
        raise AssertionError("Missing native response")
    return [parse_reply(q, a) for q, a in zip(lines, answers)]


class TravelBoundary(unittest.TestCase):
    def test_every_threshold_sequence_at_full_closure(self):
        # Vary two readings before maximum travel and all three at maximum travel.
        cases = [[0] * 58 + list(seq) for seq in product((299, 300), repeat=5)]
        for mode in ("M1", "M2", "M2R", "M2P"):
            for start in range(0, len(cases), 5):
                batch = cases[start:start + 5]
                batch += cases[:5 - len(batch)]
                frames = native(mode, batch)
                for digit, values in enumerate(batch):
                    python = Approach()
                    feedback = Feedback(SETTINGS[mode]) if mode in SETTINGS else None
                    for tick, value in enumerate(values):
                        out = frames[tick][digit]
                        if out.fault == "NO_CONTACT":
                            self.assertEqual((tick, out.command), (62, 600))
                            with self.assertRaises(NoContact):
                                python.step(value)
                            if feedback:
                                with self.assertRaises(NoContact):
                                    feedback.step(tick, value)
                            continue
                        self.assertEqual(out.fault, "NONE")
                        was_confirmed = python.confirmed
                        u = python.step(value)
                        state = "HOLD" if was_confirmed else "CONTACT" if python.confirmed else "APPROACH"
                        self.assertEqual(out.state, state)
                        if state != "HOLD" or mode == "M1":
                            self.assertEqual(out.command, u)
                        if feedback:
                            u, f, flags = feedback.step(tick, value)
                            self.assertEqual((out.command, out.filtered), (u, f))
                            self.assertEqual(out.rate_limited + 2 * out.saturated, flags)

    def test_last_tick_contact_and_audit(self):
        inputs = [0] * 60 + [310] * 3 + [400] * 587
        for mode, settings in SETTINGS.items():
            ctl = Feedback(settings)
            u, f, flags = zip(*(ctl.step(tick, v) for tick, v in enumerate(inputs)))
            self.assertEqual((ctl.contact, ctl.anchor), (62, 600))
            self.assertEqual(command(inputs, u, f, flags, mode), 62)
            self.assertEqual(u[-1], 0)
            for invalid in ([0] * 61 + [310] * 589, [0] * 650):
                with self.assertRaisesRegex(ValueError, "NO_CONTACT"):
                    command(invalid, u, f, flags, mode)

    def test_missing_contact_cannot_restart_with_a_late_sample(self):
        approach = Approach()
        for _ in range(62):
            approach.step(0)
        for adc in (0, 300, 300, 300):
            with self.assertRaises(NoContact):
                approach.step(adc)
        self.assertEqual((approach.command, approach.confirmed), (600, False))
