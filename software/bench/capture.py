"""F1 transport. Only the explicit capture command opens the named POSIX serial device."""

from contextlib import contextmanager
import csv
from datetime import datetime, timezone
import json
import os
import stat

from bench.files import digest, integer, label, need, read, write_json

DIGITS = ("thumb", "index", "middle", "ring", "pinky")
HEADER = ("sample_index", "sequence", "board_ms", "elapsed_ms", *DIGITS)
MASK = 2**32 - 1


class Decoder:
    def __init__(self):
        self.previous = None
        self.elapsed = self.index = 0

    def accept(self, frame):
        need(len(frame) <= 64 and frame.endswith(b"\n"), "Truncated or oversized frame")
        line = frame[:-1].removesuffix(b"\r")
        fields = line.decode("ascii").split(",")
        need(len(fields) == 9 and fields[0] == "F1", "Expected F1 frame")
        need(integer(fields[-1], 0, 255) == sum(line.rsplit(b",", 1)[0]) % 256, "Bad checksum")
        seq, ms = map(integer, fields[1:3])
        values = [integer(v, 0, 1023) for v in fields[3:-1]]
        if self.previous:
            prev, last = self.previous
            need(seq == (prev + 1) & MASK, "Sequence gap, duplicate or reset")
            step = (ms - last) & MASK
            need(20 <= step <= 25, "Board timing outside 20 to 25 ms")
            self.elapsed += step
        row = (self.index, seq, ms, self.elapsed, *values)
        self.previous = seq, ms
        self.index += 1
        return row


@contextmanager
def serial_reader(port):
    """Set 115200 8N1 without issuing any writes or searching for devices."""
    import select
    import termios
    import time

    need(os.path.isabs(port) and stat.S_ISCHR(os.stat(port).st_mode), "Select a serial device")
    fd = os.open(port, os.O_RDONLY | os.O_NOCTTY | os.O_NONBLOCK)
    previous = None
    try:
        previous = termios.tcgetattr(fd)
        settings = termios.tcgetattr(fd)
        settings[:6] = [
            0,
            0,
            termios.CS8 | termios.CREAD | termios.CLOCAL,
            0,
            termios.B115200,
            termios.B115200,
        ]
        settings[6][termios.VMIN] = settings[6][termios.VTIME] = 0
        termios.tcsetattr(fd, termios.TCSANOW, settings)
        buf = bytearray()

        def readline():
            deadline = time.monotonic() + 5
            while b"\n" not in buf and len(buf) < 65:
                wait = deadline - time.monotonic()
                if wait <= 0 or not select.select([fd], [], [], wait)[0]:
                    break
                data = os.read(fd, 64)
                if not data:
                    break
                buf.extend(data)
            pos = buf.find(b"\n")
            size = min(pos + 1 if pos >= 0 else len(buf), 65)
            chunk = bytes(buf[:size])
            del buf[:size]
            return chunk

        yield readline
    finally:
        try:
            if previous is not None:
                termios.tcsetattr(fd, termios.TCSANOW, previous)
        finally:
            os.close(fd)


def capture(readline, dest, count, source, session, mount, revision):
    need(source in ("bench_input", "synthetic"), "Unknown input")
    need(1 <= count <= 180000, "Specify 1 to 180000 samples")
    info = dict(
        format="F1",
        source=source,
        session=label(session),
        mount=label(mount),
        hardware_revision=label(revision),
        requested=count,
        complete=False,
        started_utc=datetime.now(timezone.utc).isoformat(),
    )
    dest.mkdir(parents=True, exist_ok=False)
    decoder = Decoder()
    low, high = [0] * 5, [0] * 5
    wire, table = dest / "frames.bin", dest / "samples.csv"
    try:
        with wire.open("xb") as raw, table.open("x", newline="", encoding="ascii") as data:
            writer = csv.writer(data, lineterminator="\n")
            writer.writerow(HEADER)
            for _ in range(count):
                frame = readline()
                raw.write(frame)
                need(frame, "Timeout or end of stream")
                row = decoder.accept(frame)
                writer.writerow(row)
                for i, v in enumerate(row[4:]):
                    low[i] += v == 0
                    high[i] += v == 1023
        info["complete"] = True
    except (Exception, KeyboardInterrupt) as exc:
        info["error"] = str(exc) or type(exc).__name__
        raise
    finally:
        info.update(
            accepted=decoder.index,
            elapsed_ms=decoder.elapsed,
            zero_counts=low,
            full_scale_counts=high,
            sha256={f.name: digest(f) for f in (wire, table) if f.is_file()},
        )
        write_json(dest / "capture.json", info)
    return info


def verified(folder):
    info = json.loads((folder / "capture.json").read_text(encoding="utf-8"))
    need(info["format"] == "F1" and info["complete"] is True, "Incomplete capture")
    need(info["source"] in ("bench_input", "synthetic"), "Unrecognized provenance")
    for name in ("session", "mount", "hardware_revision"):
        label(info[name])
    for name in ("frames.bin", "samples.csv"):
        need(digest(folder / name) == info["sha256"][name], f"Changed {name}")
    rows = read(folder / "samples.csv", HEADER)
    need(0 < len(rows) == info["accepted"] == info["requested"], "Wrong sample count")
    for field, rail in (("zero_counts", "0"), ("full_scale_counts", "1023")):
        need(info[field] == [sum(row[d] == rail for row in rows) for d in DIGITS], "Incorrect rail counts")
    decoder = Decoder()
    with (folder / "frames.bin").open("rb") as f:
        for row in rows:
            decoded = decoder.accept(f.readline(65))
            need(list(map(str, decoded)) == list(row.values()), "Frame does not match CSV")
        need(not f.read(1) and decoder.elapsed == info["elapsed_ms"], "Capture length mismatch")
    return info, rows
