"""Run read-only checks from any working directory. No hardware or network required."""

import argparse
from datetime import date, timedelta
import hashlib
from pathlib import Path
import re
import shutil
import subprocess
import sys
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
MANIFESTS = {
    "data": (33, "6277d194cee15640a81a3cdb583e5fcf445e8f1f96e58e22fac1b26ccd0c3950"),
    "studies": (30, "64ff3936d9f9200599f21a7bfd891686805e00b302457de0d974a11a1a2c726b"),
}
EXTENSIONS = {
    "transients": (4, "367ac91d5cfc5b08e9073ef86c845f76e5abc84150151ec1750362d3f0607643"),
    "spatial": (8, "85178394024971d0236a74330aadbd05c4c4be0e072e23c29853c814008d5413"),
    "timing": (4, "5df244ce6b20800c980dd149ba26a89c67b770d80de2fd4c78ee57c43a702f6b"),
    "motion-viewer": (1, "df2252da26371d6717f4f2dd9ab36577d0c992a233362d33ef7a47a69e574e61"),
    "motion": (8, "d8e7b6a0324c2592b981b76ed48bd34e5fcea8a18334360b33cbcd56aa73e8ef"),
    "ablation": (4, "cd30a8f2ff1924c8d9581f549533ff13d6c5631e72a9e25c778b4c42dfc4e876"),
    "pulse": (2, "a45867dc4f9015aa222a29e3c9165526e4858a08b137216b807a66ad79532c6c"),
}


def check(test, message):
    if not test:
        raise ValueError(message)


def checksum(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def provenance(root, manifests):
    files = set()
    for group, (count, digest) in manifests.items():
        manifest = root / f"docs/reports/{group}.sha256"
        check(checksum(manifest) == digest, f"Changed manifest {manifest.name}")
        records = manifest.read_text(encoding="utf-8").splitlines()
        check(len(records) == count, f"Wrong count in {manifest.name}")
        for row in records:
            expected, relative = row.split("  ", 1)
            path = (root / relative).resolve()
            check((root / "results/simulation").resolve() in path.parents, "Unexpected output path")
            check(path not in files, f"Repeated file {relative}")
            check(checksum(path) == expected, f"Changed data file {relative}")
            files.add(path)
    return len(files)


def interval(week):
    start = date(2026, 10, 26) + timedelta(weeks=week - 1)
    end = start + timedelta(days=6)
    month = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
    first = f"{month[start.month - 1]} {start.day}"
    if start.year != end.year:
        first += f", {start.year}"
    return f"{first} – {month[end.month - 1]} {end.day}, {end.year}"


def documents(root):
    journal = root / "docs/weeks_journals"
    index = (journal / "README.md").read_text(encoding="utf-8")
    for week in range(1, 21):
        name = f"week{week}.md"
        period = interval(week)
        check(f"]({name}) | {period} |" in index, f"Wrong journal index entry for {name}")
        header = (journal / name).read_text(encoding="utf-8").splitlines()[:5]
        check(any(line.rstrip().endswith(period) for line in header), f"Wrong dates in {name}")
    links = 0
    for page in (root / "README.md", *root.glob("docs/**/*.md"), *root.glob("software/**/*.md")):
        for ref in re.findall(r"\]\(([^)\n]+)\)", page.read_text(encoding="utf-8")):
            link = urlsplit(ref.strip("<>"))
            if link.scheme or not link.path:
                continue
            dest = (page.parent / unquote(link.path)).resolve()
            check(root in dest.parents and dest.exists(), f"Broken local link in {page.name} to {ref}")
            links += 1
    return links


def run(*args):
    print("+", *args, flush=True)
    subprocess.run(args, cwd=ROOT, check=True)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--full", action="store_true", help="also rescore the archived studies")
    cli.add_argument("--sanitize", action="store_true", help="enable native ASan and UBSan")
    opts = cli.parse_args()
    if not shutil.which("node"):
        cli.error("The replay tests require Node.js. The reference version is 24.")
    print(f"Verified {provenance(ROOT, {**MANIFESTS, **EXTENSIONS})} data files", flush=True)
    print(f"Verified 20 journal intervals and {documents(ROOT)} local document links", flush=True)
    tests = sorted((ROOT / "software/tests").glob("*.test.js"))
    check(tests, "Missing replay tests")
    run(sys.executable, "software/run.py", "--test-only", *(["--sanitize"] if opts.sanitize else []))
    run("node", "--test", *(str(path.relative_to(ROOT)) for path in tests))
    if opts.full:
        run(sys.executable, "software/ablation.py", "--audit")
        run(sys.executable, "software/pulse.py", "--check")
        run(sys.executable, "software/motion_study.py", "--audit")
        run(sys.executable, "software/motion_replay.py", "--check")
        run(sys.executable, "software/timing.py", "--audit")
        run(sys.executable, "software/spatial_study.py", "--audit")
        run(sys.executable, "software/transients.py", "--audit")
        for study in ("results", "reconstruction", "refinement", "studies"):
            run(sys.executable, f"software/check_{study}.py")
        for artifact in ("analysis", "replay"):
            run(sys.executable, f"software/study_{artifact}.py", "--check")
    print("All requested checks passed.")


if __name__ == "__main__":
    main()
