"""Exercise the passive bench pipeline on known artificial frames."""

from random import Random

from bench.calibrate import SEGMENTS, calibrate
from bench.capture import DIGITS, capture
from bench.files import save


def exercise(dest):
    """Generate repeatable test signals in a fresh folder. No device is opened."""
    dest.mkdir(parents=True, exist_ok=False)
    rng = Random(40218)
    segments = []
    for i, digit in enumerate(DIGITS):
        for ix, (split, repeat) in enumerate((("fit", 1), ("fit", 2), ("validation", 1), ("remount", 1))):
            name = f"{digit}-{split}-{repeat}"
            mount = "fixture-B" if split == "remount" else "fixture-A"
            frames = []
            for j, load in enumerate((0, 0.5, 1, 1.5, 1.5, 1, 0.5, 0)):
                unloading = j >= 4
                first = len(frames)
                for t in range(100):
                    # Arbitrary test fixture. No coefficients represent a physical sensor.
                    y = [12 + k + rng.randint(-2, 2) for k in range(5)]
                    y[i] += round(
                        (255 + 6 * i) * load**0.74
                        + (10 if unloading else 0)
                        + t * 0.045
                        + (15 if split == "remount" else ix)
                    )
                    row = ",".join(map(str, ("F1", len(frames), 20 * (len(frames) + 1), *y))).encode(
                        "ascii"
                    )
                    frames.append(row + b"," + str(sum(row) % 256).encode() + b"\r\n")
                segments.append(
                    dict(
                        capture=name,
                        finger=digit,
                        partition=split,
                        repeat=repeat,
                        direction="down" if unloading else "up",
                        reference_n=load,
                        first=first,
                        stop=len(frames),
                        standard_id="artificial",
                    )
                )
            capture(
                iter(frames).__next__, dest / name, len(frames), "synthetic", "offline", mount, "fixture"
            )
    save(dest / "segments.csv", segments, SEGMENTS)
    calibrate(dest / "segments.csv", dest / "analysis")
