"""Build and exercise the native controller on a Mac or Linux, offline."""

import argparse
import csv
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from check_results import verify_baseline
from host.logger import CYCLES, record
from host.comparison import compare
from host.plot import write_plot
from host.replay import write_replay
from host.validate import validate
from sim.model import PROFILE

HERE = Path(__file__).resolve().parent
OUTPUT = HERE.parent / "results" / "simulation"


def build(source, target, sanitize=False):
    cmd = [os.environ.get("CXX", "c++"), "-std=c++11", "-Wall", "-Wextra", "-Werror", "-pedantic"]
    if sanitize:
        cmd += ["-O1", "-g", "-fsanitize=address,undefined", "-fno-omit-frame-pointer",
                "-fno-sanitize-recover=all"]
    if sys.platform == "darwin":
        sdk = subprocess.check_output(["xcrun", "--show-sdk-path"], text=True).strip()
        headers = Path(sdk) / "usr/include/c++/v1"
        if (headers / "iostream").is_file():
            cmd += ["-isystem", str(headers)]
    subprocess.run(cmd + [str(HERE / source), "-o", str(target)], check=True)


def simulate(device, work):
    print(f"Running {PROFILE['id']} • two modes × {CYCLES} cycles × five fingers", flush=True)
    log = work / "traces.csv"
    record(device, log)
    summary = validate(log)
    with (work / "summary.csv").open("w", encoding="utf-8", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=list(summary[0]))
        writer.writeheader()
        writer.writerows(summary)
    write_plot(log, work / "index.svg")
    write_replay(log, work / "replay.html")
    verify_baseline(work)
    OUTPUT.mkdir(parents=True, exist_ok=True)
    for name in ("traces.csv", "summary.csv", "index.svg", "replay.html"):
        shutil.move(str(work / name), str(OUTPUT / name))
    print(f"PASS: {len(summary)} synthetic finger cycles, 10 s HOLD windows and release.")
    print("First M1 cycle — contact confirmation and latched closure")
    for row in summary:
        if row["mode"] == "M1" and row["cycle"] == 1:
            print(f"  {row['finger']:7} {row['contact_confirm_ms']:4} ms   {row['held_permille']}‰")
    print("Replay:", OUTPUT / "replay.html")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--test-only", action="store_true", help="skip the full simulated run")
    parser.add_argument("--baseline-only", action="store_true", help="run only the original paired M0/M1 fixture")
    parser.add_argument("--sanitize", action="store_true",
                        help="instrument all native binaries with AddressSanitizer and UBSan")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="hand-sim-") as tmp:
        work = Path(tmp)
        tests = work / "controller_test"
        device = work / "device"
        build("tests/controller_test.cpp", tests, args.sanitize)
        subprocess.run([str(tests)], check=True)
        build("sim/device.cpp", device, args.sanitize)
        os.environ["HAND_TEST_DEVICE"] = str(device)
        motion = work / "motion_device"
        build("sim/motion_device.cpp", motion, args.sanitize)
        os.environ["HAND_TEST_MOTION"] = str(motion)
        spatial = work / "spatial_device"
        build("spatial/bridge.cpp", spatial, args.sanitize)
        os.environ["HAND_TEST_SPATIAL"] = str(spatial)
        suite = unittest.defaultTestLoader.discover(str(HERE / "tests"))
        if suite.countTestCases() == 0:
            raise RuntimeError("No host tests discovered")
        if not unittest.TextTestRunner(verbosity=1).run(suite).wasSuccessful():
            sys.exit(1)
        if not args.test_only:
            simulate(device, work)
            if not args.baseline_only:
                compare(device, work / "comparison", OUTPUT / "traces.csv")
                dest = OUTPUT / "comparison"
                dest.mkdir(exist_ok=True)
                for path in (work / "comparison").iterdir():
                    shutil.move(str(path), str(dest / path.name))
                print("Three-mode replay:", dest / "replay.html")


if __name__ == "__main__":
    main()
