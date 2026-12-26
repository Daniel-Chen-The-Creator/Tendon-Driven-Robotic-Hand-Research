"""Build a standalone, network-free viewer for the two new simulation studies."""

import argparse
from base64 import b64encode
import gzip
from io import BytesIO
import json
from pathlib import Path
import struct

from check_studies import ERRORS, M, PLACEMENTS, R, SCALES, blocks
from host.refinement import NAMES, records, require
from host.study import verify_reference

TEMPLATE = Path(__file__).parent / "host/study_view.html"
FILE = M / "replay.html"
PACK = struct.Struct("<650h")
PADS = [*NAMES, "palm_upper", "palm_lower"]
DIGITAL = [(k + "_" + d, 1) for d in NAMES for k in ("plant", "observed", "closure", "filtered", "flags")]
MECHANICAL = [("x_mm", 1000), ("drop_mm", 1000), ("tilt_deg", 1000), ("speed_mm_s", 10), ("caught", 1)]
MECHANICAL.extend(
    (k + "_" + d, 100 if k == "slip_mm" else 1000) for k in ("normal_n", "shear_n", "slip_mm") for d in PADS
)


def packed(frame, fields):
    buffer = BytesIO()
    with gzip.GzipFile(filename="", mode="wb", fileobj=buffer, compresslevel=6, mtime=0) as out:
        for name, factor in fields:
            if name in frame:
                data = frame[name]
            elif name.startswith(("plant_", "observed_")):
                data = frame["adc_" + name.split("_", 1)[1]]
            else:
                raise KeyError(name)
            values = tuple(map(int, data)) if factor == 1 else tuple(round(factor * float(s)) for s in data)
            require(min(values) >= -32768 and max(values) <= 32767, "Signed replay range")
            out.write(PACK.pack(values[0], *(v - u for u, v in zip(values, values[1:]))))
    return b64encode(buffer.getvalue()).decode("ascii")


def sensor_data():
    response = {}
    for scale in SCALES:
        for (key, mode), frame in blocks(R / f"scale-{scale}.csv.gz"):
            response.setdefault(key, {})[mode] = packed(frame, DIGITAL)
    require(len(response) == 1680 and all(len(r) == 2 for r in response.values()), "Sensor coverage")
    return response


def movement_data():
    motion = {}
    for name in ("samples", "interaction_samples"):
        for (key, mode), frame in blocks(M / (name + ".csv.gz")):
            motion.setdefault(key, {})[mode] = packed(frame, MECHANICAL + DIGITAL)
    require(len(motion) == 680 and sum(map(len, motion.values())) == 1680, "Movement coverage")
    return motion


def metadata():
    design = json.loads((M / "design.json").read_text())
    response = {}
    for r in records(R / "groups.csv"):
        response.setdefault(r["group"], {})[r["mode"]] = [
            int(r[k]) for k in ("plant_returns", "observed_returns", "m2p_gains", "m2p_losses")
        ]
    for r in records(R / "reach.csv"):
        response[r["group"]][r["mode"]].append(int(r["misses_outside"]))
    outcomes = {}
    for name in ("trials", "interaction"):
        for r in records(M / (name + ".csv")):
            if r.get("stress") == "0":
                continue
            outcomes.setdefault(r["scenario"], {})[r["mode"]] = [
                float(r[k]) if r[k] else None
                for k in (
                    "max_drop_mm",
                    "crossing_ms",
                    "catch_ms",
                    "peak_finger_normal_n",
                    "max_pad_slip_mm",
                    "in_band_pct",
                )
            ]
    sweep = {}
    for r in records(M / "sensitivity.csv"):
        key = r["mode"] + "-" + r["condition"]
        i = design["sweep_masses_kg"].index(float(r["mass_kg"]))
        j = design["sweep_friction"].index(float(r["mu"]))
        cell = sweep.setdefault(key, [[0] * 5 for _ in range(5)])[i]
        cell[j] += int(r["within_5mm"])
    return dict(
        source="synthetic",
        frames=650,
        delta_ms=20,
        names=NAMES,
        placement=PLACEMENTS,
        scales=SCALES,
        stress=ERRORS,
        digital=DIGITAL,
        mechanical=MECHANICAL,
        design=design,
        response=response,
        outcomes=outcomes,
        grid=sweep,
    )


def build():
    verify_reference()
    data = metadata()
    data["signals"] = sensor_data()
    data["motion"] = movement_data()
    content = json.dumps(data, separators=(",", ":"), allow_nan=False)
    require("<" not in content, "Invalid embedded dataset")
    template = TEMPLATE.read_text(encoding="utf-8")
    require(template.count("@@STUDY@@") == 1, "Missing dataset location")
    return template.replace("@@STUDY@@", content).encode("utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    html = build()
    if args.check:
        require(html == FILE.read_bytes(), "Viewer differs from current exports")
    else:
        FILE.write_bytes(html)
    print("PASS: 5,040 replay trajectories in", len(html), "bytes")
