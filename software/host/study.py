"""Shared, deterministic I/O for the two simulation studies. No hardware interfaces."""

from contextlib import contextmanager
import csv
import gzip
import hashlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

from host.metrics import END
from host.refinement import BASE, DATA, NAMES, require
from run import build
from sim.model import TICK_MS
from sim.uncertainty import FRAMES

REFERENCE = "fbf04ba2706bc43fd2536e1a01ae54da71a6cf6d"
HASH = "6277d194cee15640a81a3cdb583e5fcf445e8f1f96e58e22fac1b26ccd0c3950"


def verify_reference():
    manifest = BASE / "docs/reports/data.sha256"
    require(hashlib.sha256(manifest.read_bytes()).hexdigest() == HASH, "Reference manifest mismatch")
    for line in manifest.read_text(encoding="utf-8").splitlines():
        sha, name = line.split("  ")
        require(hashlib.sha256((BASE / name).read_bytes()).hexdigest() == sha, f"Reference changed: {name}")


@contextmanager
def study(name, check, sanitize):
    """Validate the old exports before generating any records. Publish only completed runs."""
    verify_reference()
    dest = DATA / name
    with tempfile.TemporaryDirectory(prefix="hand-study-") as tmp:
        root = Path(tmp)
        device, out = root / "controller", root / name
        build("sim/device.cpp", device, sanitize)
        out.mkdir()
        yield device, out
        verify_reference()
        if check:
            for path in sorted(out.iterdir()):
                require((dest / path.name).read_bytes() == path.read_bytes(), f"Mismatch in {path.name}")
            print("PASS: reproduced", name, "byte for byte")
        else:
            dest.mkdir(exist_ok=True)
            for path in out.iterdir():
                shutil.move(str(path), str(dest / path.name))
            print("Published simulation at", dest)


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf-8")


@contextmanager
def gzip_table(path, columns):
    with (
        path.open("wb") as stream,
        gzip.GzipFile(fileobj=stream, filename="", mode="wb", compresslevel=5, mtime=0) as z,
        io.TextIOWrapper(z, encoding="utf-8", newline="") as txt,
    ):
        writer = csv.writer(txt, lineterminator="\n")
        writer.writerow(columns)
        yield writer


def native_check(device, mode, traces, contact):
    """Replay all sensor inputs through the production CLI in one batch from reset.

    Each Python row contains (plant, observed, command, filtered or -1, flags).
    Equality at every tick establishes the native closed loop for this deterministic plant.
    """
    require(
        len(traces) == len(contact) == len(NAMES) and all(len(t) == FRAMES for t in traces),
        "Expected five complete trajectories",
    )
    extended = mode in ("M2R", "M2P", "R_HISTORY", "P_PLAIN")
    version = "V2" if extended else "V1"
    requests, expected = [], []
    for i, frame in enumerate(zip(*traces)):
        action = "CLOSE" if i == 0 else "OPEN" if i == END else "TICK"
        msg = f"{version} {i * TICK_MS} {action} " + " ".join(str(row[1]) for row in frame)
        requests.append(msg)
        replies = []
        for (_, _, u, f, flags), confirmed in zip(frame, contact):
            if i >= END:
                state = "RELEASE" if u else "OPEN"
            elif mode == "M0":
                state = "HOLD" if u == 600 else "APPROACH"
            else:
                state = "CONTACT" if i == confirmed else "APPROACH" if i < confirmed else "HOLD"
            reply = f"{state} {u} NONE"
            if extended:
                reply += f" {f} {400 - f if f >= 0 else 0} {flags & 1} {flags >> 1}"
            replies.append(reply)
        expected.append(msg + " " + " ".join(replies))
    run = subprocess.run(
        [str(device), mode],
        input="\n".join(requests) + "\n",
        text=True,
        capture_output=True,
        check=True,
        timeout=15,
    )
    lines = run.stdout.splitlines()
    require(len(lines) == FRAMES, f"{mode} incomplete native output")
    if lines != expected:
        i = next(i for i, (a, b) in enumerate(zip(lines, expected)) if a != b)
        raise ValueError(f"{mode}, tick {i}: expected {expected[i]}, got {lines[i]}")
