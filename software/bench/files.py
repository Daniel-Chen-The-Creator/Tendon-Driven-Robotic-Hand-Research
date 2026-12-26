"""Small, strict CSV and provenance helpers for bench records."""

import csv
import hashlib
import json
import math
from pathlib import Path
import re


def need(test, reason):
    if not test:
        raise ValueError(reason)


def label(value):
    need(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,79}", value), f"Invalid identifier {value!r}")
    return value


def number(value, low=0, high=math.inf):
    n = float(value)
    need(math.isfinite(n) and low <= n <= high, f"Invalid measurement {value!r}")
    return n


def integer(value, low=0, high=2**32 - 1):
    n = int(value)
    need(str(n) == value and low <= n <= high, f"Invalid integer {value!r}")
    return n


def digest(file):
    h = hashlib.sha256()
    with file.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def inside(root, name):
    path = Path(name)
    need(name and not path.is_absolute(), "A relative path is required")
    result = (root / path).resolve(strict=True)
    need(root.resolve() in result.parents, "Evidence outside study folder")
    return result


def read(file, fields):
    with file.open(encoding="utf-8-sig", newline="") as f:
        rows = csv.DictReader(f, strict=True)
        need(
            rows.fieldnames == list(fields) and len(set(fields)) == len(fields),
            f"Wrong or repeated columns in {file.name}",
        )
        result = list(rows)
    for i, row in enumerate(result, 2):
        need(None not in row and None not in row.values(), f"Wrong field count in {file.name}, row {i}")
    return result


def save(file, rows, fields=None):
    with file.open("x", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fields or list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def write_json(file, data):
    with file.open("x", encoding="utf-8") as f:
        json.dump(data, f, indent=2, allow_nan=False)
        f.write("\n")
