"""Development-only M2 gain sweep using the Python reference and the same forward model."""
from pathlib import Path

from host.metrics import START, END, aggregate, measures
from host.validate import reference_update
from sim.experiment import COUNTS_PER_STEP, gap_delta
from sim.model import FINGERS, TICK_MS, Finger

DIVISORS = (48, 40, 38, 36, 34, 32, 30, 28, 24, 16, 12, 8, 6, 4)
AMPLITUDES = (.5, .75, 1., 1.25, 1.5, 1.75, 2.)


def candidate(channel, cycle, divisor, scale=1.0):
    finger = Finger(channel, cycle)
    anchor = None
    above = command = q4 = rate = clipped = 0
    commands, adcs = [], []
    for tick in range(END):
        ms = tick * TICK_MS
        adc, load, _, _ = finger.read(ms, scale * gap_delta("disturbed", ms))
        if not 0 <= adc < 800:
            raise ValueError(f"Invalid candidate sample at {ms} ms")
        if anchor is None:
            above = above + 1 if adc >= 300 else 0
            if above == 3:
                anchor, q4 = command, adc * 16
            elif command < 600:
                command += 10
            else:
                raise ValueError("Gain sweep expects contact before the approach limit")
        else:
            q4, command, feedback = reference_update(q4, adc, command, anchor, divisor)
            if tick >= START:
                rate += feedback[2]
                clipped += feedback[3]
        adcs.append(adc)
        commands.append(command)
        finger.servo.advance(command, load)
    return dict(condition="disturbed", rate_limited_ticks=rate, saturated_ticks=clipped,
                **measures(adcs, commands, "disturbed"))


def sweep(cycles):
    return [dict(source="synthetic", counts_per_step=d, selected=int(d == COUNTS_PER_STEP),
                 **aggregate([candidate(ch, cycle, d)
                              for cycle in range(1, cycles + 1) for ch in FINGERS]))
            for d in DIVISORS]


def sensitivity(cycles):
    """Vary the two physical gap offsets together after fixing the gain."""
    return [dict(source="synthetic", mode="M2", scale=s, cycle=cycle, finger=ch["name"],
                 **candidate(ch, cycle, COUNTS_PER_STEP, s))
            for s in AMPLITUDES for cycle in range(1, cycles + 1) for ch in FINGERS]


def plot(rows, path: Path):
    """Aligned categorical bars keep nonuniform gain steps explicit."""
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="1100" height="570" viewBox="0 0 1100 570" '
           'role="img" aria-labelledby="title desc">',
           '<title id="title">Gain selection for the M2 contact controller</title>',
           '<desc id="desc">Mean absolute error and missed returns for fourteen controller gains. '
           'The selected divisor of 32 has the lowest mean error among settings with no misses.</desc>',
           '<rect width="100%" height="100%" fill="white"/>',
           '<g font-family="Helvetica Neue, Arial, sans-serif" fill="#171719" text-anchor="middle">']

    def label(x, y, title, size=14, style=""):
        svg.append(f'<text x="{x}" y="{y}" font-size="{size}" {style}>{title}</text>')

    left = 'text-anchor="start"'
    label(44, 48, "Gain selection", 29, left + ' font-weight="600"')
    label(1056, 48, "Synthetic gap steps · 20 scenes · 5 fingers per scene", 15, 'text-anchor="end"')
    for i, row in enumerate(rows):
        x = 82 + i * 72
        if row["selected"]:
            svg.append(f'<rect x="{x-33}" y="105" width="66" height="365" rx="6" fill="#e5f5ff"/>')
        for base, val, scale in [(237, row["mae_adc"], 6.4),
                                 (421, row["recovery_opportunities"] - row["recovered"], 2.5)]:
            h = val * scale
            color = "#6dbcf3" if row["selected"] else "#232326"
            svg.append(f'<rect x="{x-15}" y="{base-h}" width="30" height="{h}" fill="{color}"/>')
            label(x, base - h - 9, f"{val:.1f}" if base == 237 else str(val))
        label(x, 457, row["counts_per_step"], 16, 'font-weight="600"' if row["selected"] else "")
    for y in (237, 421):
        svg.append(f'<path d="M44 {y}H1056" stroke="#bbbbbe" fill="none"/>')
    label(44, 93, "Mean absolute error (ADC counts)", 17, left)
    label(44, 280, "Intervals without ten consecutive samples in band (out of 400)", 17, left)
    label(550, 508, "Gain divisor D (ADC counts per 1‰ step)", 16, 'font-weight="600"')
    label(550, 542, "Smaller divisors increase the requested step. The shaded column marks the selected setting.", 14)
    path.write_text("\n".join(svg + ["</g></svg>"]) + "\n", encoding="utf-8")
