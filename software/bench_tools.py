"""Prepare a study, capture passive FSR data, characterize sensors or audit trial records."""

import argparse
import csv
from pathlib import Path
import sys

from bench.calibrate import calibrate
from bench.capture import DIGITS, capture, serial_reader, verified
from bench.demo import exercise
from bench.trials import freeze, plan, tabulate


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    p = commands.add_parser("demo", help="exercise the complete FSR workflow with synthetic inputs")
    p.add_argument("out", type=Path)
    p = commands.add_parser("plan", help="create an empty prospective study")
    p.add_argument("out", type=Path)
    p.add_argument("--two-methods", action="store_true", help="prospective M0/M1 amendment")
    p = commands.add_parser("capture", help="record passive F1 frames in a new directory")
    source = p.add_mutually_exclusive_group(required=True)
    source.add_argument("--port", help="explicit POSIX serial device of an isolated passive logger")
    source.add_argument("--stream", type=Path, help="offline F1 file, always marked synthetic")
    p.add_argument("--samples", type=int, required=True)
    for name in ("session", "mount", "revision"):
        p.add_argument("--" + name, required=True)
    p.add_argument("out", type=Path)
    p = commands.add_parser("inspect", help="verify every frame and the capture manifest")
    p.add_argument("folder", type=Path)
    p = commands.add_parser("calibrate", help="fit and check reference-load sweeps")
    p.add_argument("sheet", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--finger", choices=(*DIGITS, "all"), default="all")
    p = commands.add_parser("freeze", help="record hashes of complete prospective inputs")
    p.add_argument("folder", type=Path)
    p = commands.add_parser("analyze", help="check evidence and score all slots")
    p.add_argument("folder", type=Path)
    p.add_argument("out", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "demo":
            exercise(args.out)
        elif args.command == "plan":
            plan(args.out, args.two_methods)
        elif args.command == "capture":
            metadata = (args.session, args.mount, args.revision)
            if args.stream:
                with args.stream.open("rb") as f:
                    capture(lambda: f.readline(65), args.out, args.samples, "synthetic", *metadata)
            else:
                with serial_reader(args.port) as readline:
                    capture(readline, args.out, args.samples, "bench_input", *metadata)
        elif args.command == "inspect":
            info, rows = verified(args.folder)
            print(
                info["source"],
                len(rows),
                "frames,",
                info["elapsed_ms"],
                "ms",
                "zero counts",
                info["zero_counts"],
                "full scale",
                info["full_scale_counts"],
            )
            return
        elif args.command == "calibrate":
            calibrate(args.sheet, args.out, args.finger)
        elif args.command == "freeze":
            freeze(args.folder)
        else:
            tabulate(args.folder, args.out)
    except (ValueError, OSError, KeyError, TypeError, csv.Error) as error:
        sys.exit(f"{args.command} failed: {error}")
    print("Saved", args.folder / "freeze.json" if args.command == "freeze" else args.out)


if __name__ == "__main__":
    main()
