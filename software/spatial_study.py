"""Generate the optional joint-level simulation or audit its records without a physics engine."""

import argparse
from concurrent.futures import ProcessPoolExecutor

from host.refinement import DATA
from host.study import gzip_table, study, write_json
from run import build
from spatial.model import xml
from spatial.schema import BLOCKS, COLUMNS, STEPS, cases, design


def generate(device, out, workers):
    from spatial.plant import job, simulate

    native = device.parent / "spatial_device"
    build("spatial/bridge.cpp", native)
    case = STEPS[0], BLOCKS[1], "pull", "M3"
    (out / "fixture.xml").write_bytes(xml(BLOCKS[1]).encode("utf-8"))
    write_json(out / "design.json", design())
    with gzip_table(out / "sampling.csv.gz", ("phase", *COLUMNS)) as table:
        for phase in ("previous", "current"):
            frames = simulate(native, case, probe=phase)
            print("Sensor timing diagnostic", phase, len(frames), max(r[39] for r in frames), flush=True)
            table.writerows((phase, *f) for f in frames)
    with (
        gzip_table(out / "frames.csv.gz", ("trial", *COLUMNS)) as table,
        ProcessPoolExecutor(workers) as pool,
    ):
        for i, (name, frames) in enumerate(pool.map(job, ((native, c) for c in cases())), start=1):
            table.writerows((name, *f) for f in frames)
            if i % 24 == 0:
                print(i, "of 480 spatial simulations", name, flush=True)


def main():
    from spatial.audit import derive

    parser = argparse.ArgumentParser(description=__doc__)
    flags = parser.add_mutually_exclusive_group()
    flags.add_argument("--check", action="store_true")
    flags.add_argument("--audit", action="store_true")
    parser.add_argument("--workers", type=int, default=1, choices=range(1, 17))
    args = parser.parse_args()
    if args.audit:
        derive(DATA / "spatial")
    else:
        with study("spatial", args.check, False) as (device, out):
            generate(device, out, args.workers)
            derive(out, write=True)


if __name__ == "__main__":
    main()
