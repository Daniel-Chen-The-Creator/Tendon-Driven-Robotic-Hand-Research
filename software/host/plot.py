"""Render the index finger from a validated hand simulation as a standalone SVG."""

import csv
from pathlib import Path


def write_plot(csv_path: Path, output_path: Path) -> None:
    """Compare the same first cycle at two time scales, with shared y axes."""
    traces = {"M0": [], "M1": []}
    with csv_path.open(encoding="utf-8", newline="") as log:
        for row in csv.DictReader(log):
            if row["cycle"] == "1" and row["finger"] == "index":
                traces[row["mode"]].append((
                    int(row["t_ms"]), int(row["command_permille"]), int(row["fsr_adc"])
                ))
    if not all(traces.values()):
        raise ValueError("Plot requires index finger cycle 1 for both M0 and M1")

    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1080" height="636" '
        'viewBox="0 0 1080 636" role="img" aria-labelledby="title desc">',
        '<title id="title">Index finger control comparison, synthetic cycle 1</title>',
        '<desc id="desc">Commanded closure and simulated fingertip readings during '
        'the first 1.5 seconds and the complete 13-second cycle.</desc>',
        '<rect width="100%" height="100%" fill="white"/>',
        '<g font-family="system-ui, sans-serif" fill="#152e43">',
    ]

    def label(x, y, text, size=14, anchor="start", color="#526478", weight=400):
        svg.append(f'<text x="{x}" y="{y}" font-size="{size}" text-anchor="{anchor}" '
                   f'fill="{color}" font-weight="{weight}">{text}</text>')

    grid = 'stroke="#dfe7ed" stroke-width="1"'
    threshold = 'stroke="#73538e" stroke-width="1.5" stroke-dasharray="4 4"'
    styles = {
        "M1": 'stroke="#007b71" stroke-width="3.5"',
        "M0": 'stroke="#b54a1e" stroke-width="3" stroke-dasharray="9 6"',
    }
    label(40, 34, "SYNTHETIC DATA   /   INDEX FINGER   /   CYCLE 1", 13, color="#007b71", weight=700)
    label(40, 73, "Fixed closure vs. contact stop", 28, color="#152e43", weight=700)
    for x, mode, name in [(604, "M0", "Fixed closure"), (820, "M1", "Contact stop")]:
        svg.append(f'<path d="M{x} 61h42" {styles[mode]}/>')
        label(x + 52, 66, f"{mode}  {name}", 15, color="#152e43", weight=600)

    height = 154
    label(40, 144, "Commanded closure (‰)", 16, color="#152e43", weight=600)
    label(40, 372, "Simulated fingertip signal (ADC counts)", 16, color="#152e43", weight=600)
    svg.append(f'<path d="M454 367h36" {threshold}/>')
    label(500, 372, "M1 threshold = 300", color="#73538e")
    for left, width, title, ticks in [
        (92, 570, "Closing detail", range(0, 1501, 250)),
        (746, 290, "Full cycle", (0, 3000, 6000, 9000, 13000)),
    ]:
        end_ms = ticks[-1]
        label(left + width, 144, title, anchor="end", weight=600)
        for channel, top, levels in [(1, 163, (0, 200, 400, 600)), (2, 392, (0, 300, 600, 900, 1023))]:
            def x(ms):
                return left + width * ms / end_ms

            def y(value):
                return top + height * (1 - value / levels[-1])

            for ms in ticks:
                svg.append(f'<path d="M{x(ms)} {top}v{height}" {grid}/>')
                if channel == 2:
                    label(x(ms), top + height + 24, f"{ms / 1000:g}", anchor="middle")
            for level in levels:
                style = threshold if channel == 2 and level == 300 else grid
                svg.append(f'<path d="M{left} {y(level)}h{width}" {style}/>')
                label(left - 12, y(level) + 5, level, anchor="end")
            for mode, style in styles.items():
                points = " ".join(f"{x(s[0]):.2f},{y(s[channel]):.2f}"
                                  for s in traces[mode] if s[0] <= end_ms)
                svg.append(f'<polyline points="{points}" fill="none" stroke-linejoin="round" {style}/>')
        label(left + width / 2, 605, "Time (s)", anchor="middle", weight=600)
    svg.append("</g></svg>")
    output_path.write_text("\n".join(svg) + "\n", encoding="utf-8")
