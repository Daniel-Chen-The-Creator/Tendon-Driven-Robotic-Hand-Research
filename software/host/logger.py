"""Paired, deterministic five-finger tests on the native C++ controller."""

import csv
import os
import select
import time
import subprocess
from pathlib import Path
from typing import NamedTuple

from sim.model import FINGERS, FIX, TICK_MS, Finger, Servo, pwm_delta

RELEASE_MS = 11_400
CYCLE_MS = 13_000
CYCLES = len(FIX["contact_n_per_mm_of_tendon"]) * len(FIX["gap_offsets_mm"])
FIELDS = ("source", "mode", "cycle", "t_ms", "finger", "state", "command_permille",
          "fsr_adc", "fault", "pwm_channel", "adc_pin", "pwm_delta_ticks", "shaft_deg",
          "thumb_rotation_deg", "travel_mm", "fsr_ohm", "load_n_mm", "rotation_delta_ticks")
STATES = {"OPEN", "APPROACH", "CONTACT", "HOLD", "RELEASE", "FAULT"}
FAULTS = {"NONE", "STOP", "SENSOR", "OVERLOAD", "TIMEOUT", "NO_CONTACT"}


class Reply(NamedTuple):
    state: str
    command: int
    fault: str


def parse_reply(request: str, line: str):
    """Reject partial frames, wrong echoes, impossible commands and unknown flags."""
    if not line:
        raise EOFError("Device disconnected before acknowledging " + request)
    # Preserve the wire format. split() would silently join distinct lines.
    fields = line.removesuffix("\n").split(" ")
    if len(fields) != 23 or fields[:8] != request.split(" "):
        raise ValueError(f"Wrong or missing acknowledgement for {request!r}: {line!r}")
    replies = []
    for i in range(8, len(fields), 3):
        state, raw, fault = fields[i:i+3]
        if state not in STATES or fault not in FAULTS or (state == "FAULT") != (fault != "NONE"):
            raise ValueError(f"Inconsistent state or fault: {line!r}")
        if not raw.isascii() or not raw.isdecimal() or len(raw) > 3:
            raise ValueError(f"Invalid closure: {raw!r}")
        command = int(raw)
        if raw != str(command) or command > 600 or command % 10:
            raise ValueError(f"Invalid V1 closure: {raw!r}")
        # Even with immediate contact, two approach steps precede confirmation.
        if ((state == "OPEN" and command != 0) or (state == "RELEASE" and command == 0)
                or (state in ("CONTACT", "HOLD") and command < 20)
                or (fault == "NO_CONTACT" and command != 600)):
            raise ValueError(f"Inconsistent state and closure: {state} {command}")
        replies.append(Reply(state, command, fault))
    return replies


def read_frame(device, timeout=5.0) -> str:
    """Only one request is in flight. Bound silent and partial replies alike."""
    deadline = time.monotonic() + timeout
    frame = bytearray()
    while not frame.endswith(b"\n"):
        remaining = deadline - time.monotonic()
        if remaining <= 0 or not select.select([device.stdout], [], [], remaining)[0]:
            device.kill()
            raise TimeoutError("Native simulator reply timed out")
        block = os.read(device.stdout.fileno(), 1024)
        if not block:
            raise EOFError("Simulator disconnected during a frame")
        frame.extend(block)
        if len(frame) > 512:
            device.kill()
            raise ValueError("Oversized simulator frame")
        if b"\n" in frame[:-1]:
            device.kill()
            raise ValueError("Unexpected data after simulator reply")
    return frame.decode("ascii")


def record_cycle(device, mode: str, writer, cycle: int) -> None:
    fingers = [Finger(ch, cycle) for ch in FINGERS]
    rotation = Servo()
    for ms in range(0, CYCLE_MS, TICK_MS):
        t_ms = (cycle - 1) * CYCLE_MS + ms
        action = {0: "CLOSE", RELEASE_MS: "OPEN"}.get(ms, "TICK")
        readings = [f.read(ms) for f in fingers]
        request = f"V1 {t_ms} {action} " + " ".join(str(v[0]) for v in readings)
        device.stdin.write(request + "\n")
        replies = parse_reply(request, read_frame(device))
        rotate = FIX["thumb_rotation_permille"] if ms < RELEASE_MS else 0
        for f, reading, response in zip(fingers, readings, replies):
            ch = f.channel
            state, command, fault = response
            adc, load, travel, resistance = reading
            writer.writerow(("synthetic", mode, cycle, t_ms, ch["name"], state, command,
                             adc, fault, ch["pwm"], ch["adc"], pwm_delta(command),
                             round(f.servo.angle, 4), round(rotation.angle, 4),
                             round(travel, 4), round(resistance, 2), round(load, 4),
                             pwm_delta(rotate)))
        if any(reply.fault != "NONE" for reply in replies):
            raise RuntimeError(f"{mode} at {t_ms} ms: {replies}")
        for f, reading, response in zip(fingers, readings, replies):
            f.servo.advance(response.command, reading[1])
        rotation.advance(rotate)


def record(executable: Path, path: Path) -> None:
    with path.open("w", newline="", encoding="utf-8") as log:
        writer = csv.writer(log)
        writer.writerow(FIELDS)
        for mode in ("M0", "M1"):
            with subprocess.Popen([str(executable), mode], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, text=True, bufsize=1) as device:
                try:
                    for cycle in range(1, CYCLES + 1):
                        record_cycle(device, mode, writer, cycle)
                    device.stdin.close()
                    if device.wait(timeout=5) != 0:
                        raise RuntimeError(f"{mode} simulator exited abnormally")
                finally:
                    # Popen.__exit__ waits indefinitely, even after wait(timeout).
                    if device.poll() is None:
                        device.kill()
