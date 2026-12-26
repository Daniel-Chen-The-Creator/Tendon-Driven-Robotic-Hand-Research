"""Render the English technical reports from the audited synthetic datasets.

Requires ReportLab. The simulation and its audits do not import this module.
"""

import argparse
import csv
import hashlib
from io import BytesIO
import json
from pathlib import Path
from statistics import mean, median

from reportlab.lib.colors import Color, HexColor
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs/reports"
BASE = ROOT / "results/simulation"
STUDY = BASE / "comparison"
RECON = BASE / "reconstruction"
REV = BASE / "refinement"
W, H, L, R = 612, 792, 52, 560
WIDTH = R - L
INK, BODY, GRAY, PALE, SKY, RULE, WHITE = map(HexColor, (
    "#101012", "#27282b", "#585a5e", "#e2f3ff", "#56ace3", "#d4d8dd", "#ffffff"))
SOFT = HexColor("#f5f6f7")


def fonts():
    system = Path("/System/Library/Fonts/HelveticaNeue.ttc")
    for name, idx, style in (("Text", 0, "Regular"), ("Medium", 10, "Bold"), ("Bold", 1, "Bold")):
        if system.is_file():
            face = TTFont(name, str(system), subfontIndex=idx)
        else:
            path = Path("/usr/share/fonts/truetype/liberation2") / ("LiberationSans-"+style+".ttf")
            if not path.is_file():
                raise RuntimeError("Install Helvetica Neue (macOS) or Liberation Sans (Linux)")
            face = TTFont(name, str(path))
        pdfmetrics.registerFont(face)
    mono = (Path("/System/Library/Fonts/Menlo.ttc") if system.is_file() else
            Path("/usr/share/fonts/truetype/liberation2/LiberationMono-Regular.ttf"))
    pdfmetrics.registerFont(TTFont("Mono", str(mono), subfontIndex=0))


def read_csv(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def trace(path, scene, digit):
    data = {m: [] for m in ("M0", "M1", "M2")}
    with path.open(encoding="utf-8", newline="") as stream:
        for r in csv.DictReader(stream):
            if r["cycle"] == str(scene) and r["finger"] == digit:
                data[r["mode"]].append((int(r["t_ms"]) % 13000 / 1000, int(r["fsr_adc"]),
                                        int(r["command_permille"])))
    return data


class Paper:
    def __init__(self, title, header, count):
        self.buffer = BytesIO()
        self.c = Canvas(self.buffer, pagesize=(W, H), pageCompression=1, invariant=1, lang="en")
        self.c.setTitle(title)
        self.c.setAuthor("Tendon-Driven Robotic Hand Research")
        self.c.setSubject("Offline simulation of five independent fingertip signals")
        self.header, self.count, self.num = header, count, 0

    def page(self, section, bookmark):
        if self.num:
            self.c.showPage()
        self.num += 1
        self.c.bookmarkPage(str(self.num))
        self.c.addOutlineEntry(bookmark, str(self.num), 0)
        self.text(L, 37, self.header, 9.4, "Medium")
        self.text(R, 37, section, 9.4, "Text", GRAY, "right")
        self.line(L, 50, R, 50)
        self.line(L, 742, R, 742)
        self.text(L, 760, "Tendon-Driven Robotic Hand Research", 8.7, "Text", GRAY)
        self.text(R, 760, f"{self.num}   /   {self.count}", 8.7, "Medium", INK, "right")

    def finish(self):
        if self.num != self.count:
            raise ValueError("Report length changed")
        self.c.save()
        return self.buffer.getvalue()

    def text(self, x, y, value, size=10.8, font="Text", color=INK, align="left", width=None):
        value = str(value)
        extent = pdfmetrics.stringWidth(value, font, size)
        if width and extent > width:
            size *= width / extent
        self.c.setFillColor(color)
        self.c.setFont(font, size)
        draw = {"left": self.c.drawString, "right": self.c.drawRightString,
                "center": self.c.drawCentredString}[align]
        draw(x, H-y, value)

    def para(self, y, value, size=11.1, lead=16.2, width=WIDTH, x=L, color=BODY, end=731):
        lines, words = [], []
        for word in value.split():
            if pdfmetrics.stringWidth(" ".join(words + [word]), "Text", size) > width and words:
                lines.append(" ".join(words))
                words = []
            words.append(word)
        lines.append(" ".join(words))
        if y + lead*(len(lines)-1) > end:
            raise ValueError(f"Page {self.num} text extends to {y + lead*(len(lines)-1):.1f} "
                             f"past {end}: {value[:42]}")
        for line in lines:
            self.text(x, y, line, size, "Text", color)
            y += lead
        return y

    def title(self, text):
        self.text(L, 99, text, 30, "Medium", width=WIDTH)

    def sub(self, y, text):
        self.text(L, y, text, 15.6, "Medium")

    def note(self, y, text, end=731):
        self.para(y, text, 9.6, 13.6, color=GRAY, end=end)

    def rect(self, x, y, w, h, color):
        self.c.setFillColor(color)
        self.c.rect(x, H-y-h, w, h, stroke=0, fill=1)

    def line(self, x, y, x2, y2, color=RULE, width=.65, dash=()):
        self.c.setStrokeColor(color)
        self.c.setLineWidth(width)
        self.c.setDash(dash)
        self.c.line(x, H-y, x2, H-y2)
        self.c.setDash()

    def path(self, points, color=INK, width=1.5, dash=()):
        self.c.saveState()
        self.c.setLineJoin(1)
        self.c.setLineCap(1)
        self.c.setStrokeColor(color)
        self.c.setLineWidth(width)
        self.c.setDash(dash)
        path = self.c.beginPath()
        for i, (x, y) in enumerate(points):
            (path.moveTo if not i else path.lineTo)(x, H-y)
        self.c.drawPath(path, fill=0, stroke=1)
        self.c.restoreState()

    def dot(self, x, y, color=INK, radius=2.8):
        self.c.setFillColor(color)
        self.c.circle(x, H-y, radius, fill=1, stroke=0)

    def table(self, top, widths, labels, rows, *, height=25, highlights=(), left=(0,), size=10.3):
        if sum(widths) != WIDTH:
            raise ValueError(sum(widths))
        for i, row in enumerate([labels, *rows]):
            y, x = top + i*height, L
            if i-1 in highlights:
                self.rect(L, y, WIDTH, height, PALE)
            if i == 0:
                self.line(L, y, R, y, INK, .9)
            for j, (value, w) in enumerate(zip(row, widths)):
                self.text(x+6 if j in left else x+w-6, y+height/2+3.5, value,
                          size if i else size-.7, "Medium" if not i or j == 0 else "Text",
                          INK if i else GRAY, "left" if j in left else "right", width=w-12)
                x += w
            self.line(L, y+height, R, y+height, RULE if i != len(rows) else GRAY)
        return top + height*(len(rows)+1)

    def legend(self, y, modes=(0, 1, 2)):
        names = ["M0   Fixed closure", "M1   Contact stop", "M2   Contact maintenance"]
        x = L
        for i in modes:
            color, width, dash = STYLES[i]
            self.line(x, y-3, x+24, y-3, color, width, dash)
            self.text(x+31, y, names[i], 9.7, "Medium")
            x += 155

    def signal(self, data, top, bottom, ts, ticks, *, field=1, modes=(0, 1, 2), span=None,
               shade=True, labels=True, xticks=True):
        left, right = L + 35, R - 9
        start, stop = span or (ts[0], ts[-1])
        x = lambda v: left + (v-start) * (right-left) / (stop-start)
        y = lambda v: bottom - (v-ticks[0]) * (bottom-top) / (ticks[-1]-ticks[0])
        if shade:
            for a, b, label in ((3.2, 5.2, "+0.65 mm"), (7, 9, "−0.55 mm")):
                if a < stop and b > start:
                    lo, hi = max(start, a), min(stop, b)
                    self.rect(x(lo), top, x(hi)-x(lo), bottom-top, PALE)
                    if labels:
                        self.text(x((lo+hi)/2), top-8, label, 9.3, "Medium", INK, "center")
        for v in ticks:
            self.text(left-9, y(v)+3, v, 9.1, "Text", GRAY, "right")
            self.line(left, y(v), right, y(v))
        if xticks:
            for t in ts:
                self.text(x(t), bottom+16, f"{t:g}", 9.3, "Text", GRAY, "center")
            self.text((left+right)/2, bottom+33, "Cycle time (s)", 9.5, "Medium", GRAY, "center")
        if field == 1:
            self.line(left, y(400), right, y(400), GRAY, .8, (2, 3))
        for m in modes:
            pts = [(x(t[0]), y(t[field])) for t in data["M"+str(m)] if start <= t[0] <= stop]
            if not pts or any(p[1] < top-.1 or p[1] > bottom+.1 for p in pts):
                raise ValueError("Plot bounds")
            self.path(pts, *STYLES[m])


STYLES = [(HexColor("#77797d"), 1.5, ()), (INK, 1.6, (5, 3)), (SKY, 2.25, ())]


def overview(p, meta):
    p.page("Abstract", "Abstract and signal trajectories")
    p.text(L, 109, "Bounded feedback for", 38, "Medium")
    p.text(L, 152, "fingertip contact control", 38, "Medium", width=WIDTH)
    p.text(L, 187, "A paired simulation of a five-finger tendon-driven hand", 16.4, "Text", GRAY)
    p.sub(239, "Abstract")
    d = meta["stats"]["disturbed"]
    p.para(263, "We investigated whether feedback restores a fingertip signal after a change in contact gap. "
           "We compared fixed closure, contact stop and bounded feedback across 20 combinations of "
           "gap and stiffness. Each controller ran with and without two prescribed gap changes. "
           f"During the disturbed 10 s hold, mean absolute error fell from {d['M1']['mae_adc']:.2f} "
           f"counts under contact stop to {d['M2']['mae_adc']:.2f} under feedback. "
           "Feedback required additional motion. In a second set of placements, M2 missed two of "
           "400 returns. Revised feedback recovered both, with more rate limiting. The model "
           "cannot establish grasp retention or physical force.", 11.55, 17.05, end=376)
    p.legend(410)
    p.text(L, 442, "Raw ADC counts", 9.5, "Medium", GRAY)
    p.signal(trace(STUDY / "disturbed.csv", 1, "index"), 462, 622,
             [0, 2, 4, 6, 8, 10, 12, 13], [0, 200, 400, 600, 800])
    p.note(687, "Figure 1.  Index finger, scene 1. Shading marks the two changes in contact gap. "
           "The dotted line marks the 400-count target. M1 retains its contact command throughout "
           "both steps. M2 changes its command after each transition. All traces are synthetic.")


def design(p):
    p.page("Methods", "Matched contact models")
    p.title("Matched contact models")
    p.para(132, "Earlier work on open-source underactuated hands describes modular fingers and "
           "fabrication choices [1, 2]. Here the six-channel architecture follows the project’s "
           "mechanical reference [3]. Five independent simulated fingers provide contact signals. "
           "Thumb rotation follows a separate preset. The model has no shared moving object.", end=192)
    p.sub(224, "Contact and sensing")
    p.para(248, "Let θ be shaft angle in radians, x tendon travel in mm, g the initial gap and δ the "
           "imposed change in gap. A linear spring maps positive compression to a model load F. "
           "The radius, slack and stiffness k are assumptions of the simulation.", end=292)
    p.rect(L, 309, WIDTH, 48, PALE)
    p.text(L+17, 338, "x = max(0, 8θ − 0.6)", 13.6, "Medium")
    p.text(L+237, 338, "F = k max(0, x − g − δ)", 13.6, "Medium")
    p.text(R-13, 337, "(1)", 10, "Text", GRAY, "right")
    p.para(382, "A log-log interpolation of approximate FSR 402 curve readings [4] supplies resistance "
           "for a 10 kΩ divider. The model adds deterministic jitter of ±2 counts after 10-bit quantization. "
           "Shaft motion has a 40 ms lag and a load-dependent speed cap. Each 20 ms tick samples "
           "the state before applying the next command.", end=440)
    p.sub(478, "Pairing and timing")
    p.table(496, [158, 350], ["Factor", "Values in the simulation"], [
        ["Base gap (mm)", "Thumb 2.8, index 3.2, middle 2.3, ring 3.6, little 4.2"],
        ["Common offset (mm)", "−0.40, −0.20, 0, +0.20, +0.40"],
        ["Stiffness (N/mm)", "0.60, 0.70, 0.80, 0.90"],
        ["Gap steps", "+0.65 mm at 3.20-5.20 s and −0.55 mm at 7.00-9.00 s"],
        ["Common HOLD window", "1.40 s inclusive to 11.40 s exclusive, 500 samples per finger"],
        ["Release", "Starts at 11.40 s. The final sample is at 12.98 s."]],
        height=23, left=(0, 1))
    p.note(681, "Table 1.  Five common offsets crossed with four stiffnesses define 20 scenes. Each scene "
           "starts open and runs for 13 s under three controllers and two conditions. Gap steps act "
           "on contact geometry before signal generation. Timing and jitter match across controllers.")


def controller(p):
    p.page("Methods", "Controller and gain selection")
    p.title("Controller and gain selection")
    p.para(131, "M0 advances 10‰ per tick to 600‰ of a virtual span. M1 and M2 advance at the same "
           "rate until three consecutive raw samples reach 300 counts. Each finger then stores its "
           "command C. M1 holds C. M2 makes its first correction one tick later.", end=180)
    p.sub(209, "Incremental control law")
    p.para(233, "At confirmation, set q = 16a for raw ADC sample a and command u = C. Each new "
           "sample receives one quarter of the filter weight. At tick t, error e determines the signed "
           "step r in thousandths of the command span. D sets the gain.", end=274)
    lines = [
        "q(t) = floor((3q(t−1) + 16a(t) + 2) / 4)       e = 400 − floor((q(t) + 8) / 16)",
        "r = sign(e) × ceil(max(0, |e| − 12) / D)",
        "u(t) = clip(u(t−1) + clip(r, −3, 3), max(20, C − 70), min(600, C + 70))"]
    p.rect(L, 294, WIDTH, 94, SOFT)
    for i, line in enumerate(lines):
        p.text(L+15, 318+i*25, line, 11.5, "Medium", width=443)
        p.text(R-13, 318+i*25, f"({i+2})", 9.6, "Text", GRAY, "right")
    p.para(411, "The deadband includes 388 and 412. A rate clip is counted only for a request above "
           "3‰ in magnitude. A travel clip means the rate-limited step would exceed a bound. "
           "Only the applied command carries forward. Raw fault checks precede filtering.", end=456)
    p.sub(487, "Divisor selection")
    gains = read_csv(STUDY / "gains.csv")
    x0, step = 109, 32.1
    p.text(L, 513, "D", 9.1, "Medium", GRAY)
    p.text(L, 549, "MAE", 9.1, "Medium", GRAY)
    p.text(L, 599, "Misses", 9.1, "Medium", GRAY)
    for i, row in enumerate(gains):
        x = x0 + step*i
        selected = row["selected"] == "1"
        if selected:
            p.rect(x-15.2, 499, 30.4, 121, PALE)
        p.text(x, 513, row["counts_per_step"], 9.8, "Bold" if selected else "Medium", INK, "center")
        mae = float(row["mae_adc"])
        misses = 400 - int(row["recovered"])
        p.text(x, 534, f"{mae:.1f}", 9, "Text", INK, "center")
        p.rect(x-8.5, 563-mae*1.55, 17, mae*1.55, SKY if selected else INK)
        p.text(x, 580, misses, 9, "Text", INK, "center")
        if misses:
            p.rect(x-8.5, 613-misses*.62, 17, misses*.62, INK)
    for y in (563, 613):
        p.line(x0-16, y, R, y)
    p.note(639, "Figure 2.  Fourteen divisors tested on the same disturbed grid. Bars show mean absolute "
           "error (MAE, ADC counts) and intervals without a ten-sample return, out of 400.", end=657)
    p.para(686, "D = 32 minimized error among settings with all 400 returns, no travel clipping and "
           "no command motion in the final 600 ms of each plateau. D = 12 gave lower error "
           "(12.97 counts) but missed 30 intervals. The grid was also used for evaluation.", 10.8, 15.5)


def outcomes(p, meta):
    p.page("Results", "Target tracking across scenes")
    p.title("Target tracking across scenes")
    p.para(131, "For each finger, mean absolute error (MAE) averages |a − 400| over 500 raw HOLD "
           "samples. We then average the five digits within a scene and give each scene equal weight. "
           "The same reference is used for all three modes. Only M2 regulates that reference.", end=174)
    rows = []
    for condition, name in (("steady", "Steady"), ("disturbed", "Gap steps")):
        for mode, d in meta["stats"][condition].items():
            rows.append([name, mode, f"{d['mae_adc']:.3f}", f"{d['in_band_pct']:.2f}%",
                         f"{d['below_300_ms']:,}", f"{d['min_adc']}-{d['max_adc']}",
                         f"{d['variation_permille']:.2f}"])
    p.table(196, [79, 49, 68, 69, 86, 84, 73],
            ["Condition", "Mode", "MAE", "In band", "Below 300", "Range", "Variation"],
            rows, height=24.3, highlights=(2, 5), left=(0, 1))
    p.note(387, "Table 2.  Each row contains 100 finger cycles. MAE and range use ADC counts. In-band "
           "time includes 388-412. Below 300 gives mean duration in ms. Variation is the mean sum "
           "of absolute command changes in ‰ during HOLD.", end=420)
    p.sub(459, "Paired reduction in error under gap steps")
    p.text(L, 482, "Stiffness (N/mm)", 9.3, "Medium", GRAY)
    p.text(R, 482, "Initial gap offset (mm)", 9.3, "Medium", GRAY, "right")
    pairs = [r for r in read_csv(STUDY / "paired.csv") if r["condition"] == "disturbed"]
    diffs = [float(r["M1_minus_M2_mae_adc"]) for r in pairs]
    for i in range(5):
        v = float(pairs[i]["gap_offset_mm"])
        p.text(193+i*81, 503, f"{v:+.2f}".replace("-", "−") if v else "0", 10, "Medium", GRAY, "center")
    for i, d in enumerate(diffs):
        row, col = divmod(i, 5)
        x, y = 193+col*81, 511+row*26
        if not col:
            p.text(L+3, y+16, f"{float(pairs[i]['stiffness_n_per_mm']):.2f}", 10.5, "Medium")
        alpha = .20 + .80*(d-min(diffs))/(max(diffs)-min(diffs))
        p.rect(x-39.6, y, 79.2, 24.5, Color(1-.36*alpha, 1-.14*alpha, 1))
        p.text(x, y+16, f"{d:.2f}", 10.5, "Medium", INK, "center")
    p.note(635, "Figure 3.  Each cell gives scene MAE for M1 minus scene MAE for M2, in counts. "
           "Darker cells indicate a larger reduction. The median reduction was 38.23 counts.", end=656)
    p.para(686, f"All 20 differences were positive under disturbance, with a mean of {mean(diffs):.2f} "
           "counts. Under steady conditions M2 had lower error in 17 scenes. M1 had lower error "
           "in scenes 1, 3 and 5, all at the lowest stiffness.", 10.8, 15.5)


def transient(p):
    p.page("Results", "Transient response and return times")
    p.title("Transient response and return times")
    p.para(130, "M2 spent 209 ms below 300 counts per disturbed finger cycle, compared with 1,948 ms "
           "for M1. Its lowest reading was also lower, at 165 versus 223. The example below shows "
           "how a smaller command before the first step can expose a finger to a larger initial dip.", end=175)
    data = trace(STUDY / "disturbed.csv", 18, "pinky")
    p.legend(197, modes=(1, 2))
    p.text(L, 221, "Raw ADC counts", 9.4, "Medium", GRAY)
    ts = (3, 3.2, 3.4, 3.6, 3.8, 4)
    p.signal(data, 236, 330, ts, [100, 200, 300, 400, 500], modes=(1, 2), xticks=False)
    p.text(L, 354, "Closure command (‰)", 9.4, "Medium", GRAY)
    p.signal(data, 367, 427, ts, [400, 440, 480], field=2, modes=(1, 2), labels=False)
    p.note(481, "Figure 4.  Little finger in scene 18. Immediately before the step, M2 requested "
           "422‰ and M1 requested 440‰. At 3.20 s the raw signals fell to 165 and 263 counts, "
           "respectively. The filtered M2 controller then increased closure.", end=514)
    summary = [r for r in read_csv(STUDY / "summary.csv") if r["condition"] == "disturbed"]
    rows = []
    for edge, kind in zip((3200, 5200, 7000, 9000), ("Widen gap", "Restore", "Narrow gap", "Restore")):
        key = f"recovery_{edge}_ms"
        lags = [int(r[key]) for r in summary if r["mode"] == "M2" and r[key]]
        hits = sum(1 for r in summary if r["mode"] == "M1" and r[key])
        rows.append([f"{edge/1000:.2f} s", kind, f"{hits}/100", f"{len(lags)}/100",
                     f"{median(lags):.0f}", f"{min(lags)}-{max(lags)}"])
    p.table(533, [70, 105, 72, 72, 95, 94],
            ["Edge", "Transition", "M1 returns", "M2 returns", "M2 median (ms)", "M2 span (ms)"],
            rows, height=22.3, left=(0, 1))
    p.note(666, "Table 3.  A return starts at the first of ten consecutive raw samples in band before "
           "the next edge or release. The tenth reading follows 180 ms later. M2 returned in all "
           "400 intervals (median 500 ms, maximum 780 ms). M1 qualified immediately after 72 restorations. "
           "M0 never entered the band. The criterion does not require staying in band until release.")


def sensitivity(p):
    p.page("Discussion", "Disturbance amplitude and limits")
    p.title("Disturbance amplitude and limits")
    p.para(131, "With the divisor fixed at 32, we scaled both gap steps together and reran the Python "
           "reference controller over the same 20 scenes. Each scale contains 100 finger cycles. "
           "At unit scale, all 100 summaries matched the corresponding native C++ outcomes.", end=174)
    rows = read_csv(STUDY / "sensitivity.csv")
    scales = sorted({float(r["scale"]) for r in rows})
    matrix = []
    for scale in scales:
        sel = [r for r in rows if float(r["scale"]) == scale]
        hits = sum(bool(v) for r in sel for k, v in r.items() if k.startswith("recovery_"))
        matrix.append([f"{scale:.2f}×", f"{mean(float(r['mae_adc']) for r in sel):.3f}", hits,
                       f"{sum(int(r['saturated_ticks']) for r in sel):,}",
                       f"{mean(float(r['variation_permille']) for r in sel):.2f}"])
    p.text(L, 197, "Intervals meeting the return criterion (out of 400)", 10.2, "Medium")
    xx = lambda i: 94 + i*74
    yy = lambda n: 344 - (n-160)*.48
    for n in (200, 250, 300, 350, 400):
        p.text(L, yy(n)+3, n, 9.3, "Text", GRAY)
        p.line(82, yy(n), R-8, yy(n))
    p.path([(xx(i), yy(r[2])) for i, r in enumerate(matrix)], INK, 1.5)
    for i, row in enumerate(matrix):
        x, y = xx(i), yy(row[2])
        p.dot(x, y, SKY if i == 2 else INK, 4.1 if i == 2 else 3.1)
        p.text(x, y-10, row[2], 9.5, "Medium", INK, "center")
        p.text(x, 353, row[0], 9.5, "Medium", GRAY, "center")
    p.note(379, "Figure 5.  Both pulses scale in proportion to the horizontal axis. The blue point marks "
           "the original amplitude. The line connects the seven tested settings.", end=399)
    p.table(419, [91, 85, 93, 120, 119],
            ["Scale", "MAE", "Returns", "Travel clips", "Variation (‰)"],
            matrix, height=21.7, highlights=(2,))
    p.note(614, "Table 4.  Travel clips count affected updates among 50,000 HOLD samples per scale. "
           "At 1.25×, three intervals missed the criterion even though no travel bound was active.", end=641)
    p.sub(663, "Control effort and generalization")
    p.para(686, "At unit scale M2 limited 494 requested steps. Its command remained constant over "
           "the final 600 ms of every plateau. At twice the amplitude it reached the travel limits "
           "13,847 times and qualified in 203 intervals. The nominal result is amplitude dependent.",
           10.8, 15.5)


def inference(p):
    p.page("Secondary analysis", "Reconstruction and virtual trials")
    p.title("Reconstruction and virtual trials")
    rec = json.loads((RECON / "summary.json").read_text(encoding="utf-8"))
    p.para(131, "We used M0 alone to estimate five gaps and one stiffness per scene. The fit minimized "
           "squared ADC residuals using the logged approach travel and the same sensor curve. An absolute "
           "median change of at least 12 counts across 100 M0 signals defined a transition during HOLD. "
           "The fitted changes were +0.6515 and −0.5494 mm. All four transition times matched.", end=192)
    p.sub(223, "Prediction of withheld signals")
    rows = []
    for c, label in (("steady", "Steady"), ("disturbed", "Gap steps")):
        for mode, d in rec["prediction_errors"][c].items():
            rows.append([label, mode, f"{d['prediction_mae_adc']:.3f}",
                         f"{d['prediction_rmse_adc']:.3f}", d["peak_abs_error_adc"],
                         f"{d['different_commands']:,}"])
    p.table(241, [84, 62, 65, 68, 77, 152],
            ["Condition", "Mode", "MAE", "RMSE", "Peak", "Different commands"], rows,
            height=22.6, left=(0, 1))
    p.note(376, "Table 5.  Prediction errors compare simulated and withheld ADC readings, both raw, "
           "across 50,000 HOLD samples per row. RMSE is root mean square error. The final column "
           "counts samples for which the reconstructed command differed from the recorded command.", end=410)
    p.para(437, "M2 reached a 36-count prediction error in scenes 7 and 9. Low mean error is "
           "consistent with a shared plant, transfer curve and jitter sequence. This comparison "
           "cannot establish how accurately the model represents a physical finger.", 10.9, 15.5, end=477)
    p.sub(510, "New placements")
    p.para(533, "Four virtual profiles and five seeded placements per profile were tested under both "
           "conditions and all three controllers. Each placement was matched across six trials. "
           "The order of the 40 blocks and the three modes within each block was randomized.", 10.9, 15.5, end=578)
    rows = [[m, r["trials"], f"{r['mae_adc']:.3f}", f"{r['in_band_pct']:.2f}%",
             f"{r['returns']}/{r['opportunities']}"] for m, r in rec["virtual_trials"]["disturbed"].items()]
    p.table(589, [84, 65, 140, 109, 110],
            ["Mode", "Trials", "Target MAE (counts)", "In band", "Returns"], rows,
            height=21.5, highlights=(2,))
    p.note(696, "Table 6.  Disturbed subset of 120 additional synthetic trials. M2 missed two returns "
           "at the first step. SIM-058 (ring) and SIM-070 (middle) each reached only eight consecutive "
           "in-band samples. Both later registered 413 counts, one above the upper boundary.")


def revision_summary(p):
    p.page("Controller revision", "Paired evaluation of revised feedback")
    p.title("Recovery under revised feedback")
    p.para(131, "In both missed intervals the original M2 filter read 386 at 3.60 s. The raw signal "
           "had already reached 400 or 401. One further command increment advanced the simulated "
           "pulse width by one tick. A reading of 413 broke each run at 3.68 s. The same excursion "
           "recurred every 100 ms through 5.18 s.", end=192)
    p.sub(226, "A smaller internal deadband")
    p.para(250, "M2R weights the new reading by 1/2, reduces the internal half-width from 12 to 10 "
           "counts and divides excess error by 12 instead of 32. The rate and travel bounds are "
           "unchanged. Both affected fingers began a qualifying run at 3.52 s and reached the tenth "
           "reading at 3.70 s. Each stayed within 388 to 412 counts for 84 consecutive readings.", end=312)
    meta = json.loads((REV / "metrics.json").read_text(encoding="utf-8"))
    rows = []
    for cohort, label in (("grid", "Grid"), ("reconstructed", "Reconstructed")):
        for mode in ("M2", "M2R"):
            r = meta["groups"][cohort+"-disturbed"][mode]
            rows.append([label, mode, f"{r['mae_adc']:.3f}", f"{r['in_band_pct']:.2f}%",
                         f"{r['recovered']}/400", int(r["recovery_median_ms"]), f"{r['rate_limited_ticks']:,}"])
    p.table(341, [110, 50, 59, 67, 63, 76, 83],
            ["Placement", "Mode", "MAE", "In band", "Returns", "Onset (ms)", "Rate clips"],
            rows, height=24, left=(0, 1), highlights=(1, 3))
    p.note(483, "Table 7.  Each row comprises 20 disturbed placements, 100 finger cycles and 50,000 "
           "HOLD readings. MAE is in raw ADC counts. Onset is the median delay to the first reading "
           "of a qualifying run among returns. Neither mode triggered travel clipping.", end=526)
    p.sub(558, "Limits of the revision")
    p.para(582, "The same 40 placements informed parameter selection. On 20 new placements, M2R "
           "returned in 400 of 400 intervals at the fitted amplitude and at 1.25 times that amplitude. "
           "At twice the amplitude, M2R returned in 202 intervals and M2 in 201. Travel clipping "
           "occurred in every remaining M2R miss on the new placements.", end=651)
    p.note(686, "The accompanying report, Contact recovery under bounded feedback, gives the individual "
           "traces, a single-increment intervention, the 30-setting screen and all seven amplitude "
           "comparisons. These are matched simulations under a common plant model.")


def discussion(p):
    p.page("Conclusion and references", "Interpretation and reproducibility")
    p.title("Interpretation and reproducibility")
    p.para(132, "Compared with contact stop, M2 reduced mean target error under disturbance at the "
           "cost of additional motion and a deeper initial dip. Across the 40 disturbed placements "
           "used for selection, M2R reduced the five-finger mean error by 1.982 to 4.103 counts "
           "relative to M2. With steady geometry, M2R improved 25 placements, tied 10 and increased "
           "error in five. The physical retention question in the handbook [5] remains open.", end=210)
    p.sub(245, "Scope of inference")
    p.para(269, "The gain sweep and the primary comparison share a deterministic grid. Repeated samples "
           "within a cycle are dependent. The second study varies placement within the same model. "
           "Neither study estimates a population success rate. Independent physical testing would "
           "require installed-sensor calibration, repeated placements and a displacement record. "
           "Friction, compliance between fingers, slip, drift and power limits remain unmodeled.", end=344)
    p.sub(381, "Reproduction")
    p.para(404, "Use Python 3.9 or later and a C++11 compiler. Run each row from the repository root, "
           "from left to right. The three rows cover the original comparison, reconstruction and "
           "controller revision. The verification supplement documents the audits.", 10.9, 15.5, end=442)
    p.rect(L, 453, WIDTH, 75, SOFT)
    for i, cmd in enumerate(("python3 software/run.py", "python3 software/check_results.py",
                             "python3 software/reconstruct.py", "python3 software/check_reconstruction.py",
                             "python3 software/refine.py", "python3 software/check_refinement.py")):
        p.text(L+12+220*(i % 2), 473+(i//2)*21, cmd, 9.3, "Mono", width=262)
    p.sub(558, "References")
    refs = [
        "R. R. Ma, L. U. Odhner and A. M. Dollar. A Modular, Open-Source 3D Printed Underactuated "
        "Hand. IEEE International Conference on Robotics and Automation, 2013, pp. 2722-2728.",
        "R. R. Ma and A. M. Dollar. Yale OpenHand Project. Optimizing Open-Source Hand Designs for Ease "
        "of Fabrication and Adoption. IEEE Robotics & Automation Magazine, March 2017, pp. 32-40. "
        "doi 10.1109/MRA.2016.2639034.",
        "JulianLee-07. Robotic-Hand. Mechanical design and six-servo layout. github.com/JulianLee-07/Robotic-Hand.",
        "Interlink Electronics. FSR 400 Series Integration Guide, Fig. 2. Approximate graph readings and "
        "model assumptions are recorded separately in software/sim/profile.json.",
        "Five-Finger Tendon-Driven Robotic Hand. A 20-Week Academic Learning, Engineering, and "
        "Experimental Research Handbook, pp. 2-3, 13-17 and 24."]
    y = 582
    for i, ref in enumerate(refs, 1):
        p.text(L, y, f"[{i}]", 9.3, "Medium")
        y = p.para(y, ref, 9.25, 12.6, width=WIDTH-24, x=L+24, color=BODY) + 6


def paper():
    p = Paper("Bounded feedback for fingertip contact control", "Fingertip contact control", 9)
    meta = json.loads((STUDY / "metrics.json").read_text(encoding="utf-8"))
    overview(p, meta)
    design(p)
    controller(p)
    outcomes(p, meta)
    transient(p)
    sensitivity(p)
    inference(p)
    revision_summary(p)
    discussion(p)
    return p.finish()


def supplement():
    p = Paper("Verification of the contact-control simulation", "Simulation verification", 3)
    p.page("Reference data", "M0 and M1 reference data")
    p.title("M0 and M1 reference data")
    p.para(131, "The original experiment comprises 20 matched scenes per controller, five finger "
           "signals per frame and 650 frames per cycle. Its 130,000 rows reappear in the steady "
           "comparison. They contribute no additional independent observations.", end=178)
    p.sub(209, "Independent stopping")
    p.legend(236, modes=(0, 1))
    p.text(L, 261, "Index command (‰)", 9.4, "Medium", GRAY)
    data = trace(BASE / "traces.csv", 1, "index")
    p.signal(data, 276, 383, [0, .2, .4, .6, .8, 1, 1.2, 1.4],
             [0, 200, 400, 600], field=2, modes=(0, 1), shade=False)
    p.note(440, "Figure S1.  In scene 1 both modes start at 10‰. The index command stops at 360‰ "
           "under M1 at 720 ms. M0 reaches 600‰ at 1,180 ms. The plotted variable is requested "
           "closure. The modeled shaft has a finite response time.", end=476)
    entries = [r for r in read_csv(BASE / "summary.csv") if r["cycle"] == "1" and r["mode"] == "M1"]
    profile = json.loads((ROOT / "software/sim/profile.json").read_text(encoding="utf-8"))
    rows = []
    for entry, ch in zip(entries, profile["fingers"]):
        rows.append(["Little" if ch["name"] == "pinky" else ch["name"].title(), ch["pwm"], ch["adc"],
                     entry["contact_confirm_ms"], entry["held_permille"], entry["mean_hold_adc"]])
    p.table(502, [85, 57, 63, 100, 90, 113],
            ["Digit", "PWM", "ADC pin", "Contact (ms)", "Closure (‰)", "Mean HOLD ADC"],
            rows, height=24)
    p.note(669, "Table S1.  First M1 scene in the original synthetic study. Contact is the third "
           "scheduled sample at or above 300 ADC counts. Thumb rotation uses channel 0 and has no "
           "contact feedback. All five flexion commands returned to zero after release.")

    p.page("Verification record", "Regression tests and repeatability")
    p.title("Regression tests and repeatability")
    p.para(131, "The archive contained 27 regular files. All 26 entries listed in the supplied manifest "
           "passed verification. The original test suite passed. Running the expanded baseline "
           "tests on the original implementation exposed five failing test methods, with 21 assertion "
           "failures and one unexpected exception across the affected cases.", end=191)
    p.sub(222, "Corrections")
    fixes = [
        ("Frame boundaries", "The adapter rejects incomplete, oversized and noncanonical requests before "
         "stepping. The host checks reply framing, exact echoes, state consistency and command granularity."),
        ("Process exit", "When a reply or process exit exceeds the host deadline, the host terminates the "
         "unresponsive child before leaving the process context."),
        ("Recorded telemetry", "The validator reconstructs pre-update shaft motion, sensor values, travel, "
         "resistance, rotation and load. It also checks the last frame after release."),
        ("M2 limit tests", "The rate flag now has separate assertions for a request of exactly 3‰ and a "
         "request of 6‰ clipped to 3‰. The replay test checks the English interface and the embedded data.")]
    for i, (label, desc) in enumerate(fixes):
        y = 246+i*53
        p.line(L, y-6, R, y-6)
        p.text(L, y+11, label, 10.3, "Medium")
        p.para(y+11, desc, 10, 13.25, width=368, x=L+140, end=y+42)
    p.line(L, 452, R, 452)
    p.sub(486, "Verification results")
    p.para(510, "All 18 C++ tests, 48 Python tests and seven JavaScript tests passed. The JavaScript "
           "tests exercised both English replays with a simulated document. Original audits checked "
           "390,000 comparison samples, 200,000 withheld HOLD readings and 78,000 virtual trial "
           "frames. The revised study adds the checks on the following page.", 10.8, 15.4, end=583)
    p.text(L, 612, "Original fixture", 9.5, "Medium", GRAY)
    p.text(L+110, 612, "SHA-256", 9.5, "Medium", GRAY)
    p.line(L, 621, R, 621, INK)
    for i, name in enumerate(("traces.csv", "summary.csv", "index.svg", "replay.html")):
        y = 638 + i*17
        digest = hashlib.sha256((BASE / name).read_bytes()).hexdigest()
        p.text(L, y, name, 9.7, "Medium")
        p.text(L+110, y, digest, 9.5, "Mono", width=WIDTH-110)
    p.note(714, "Table S2.  All four digests match the original reference. Every value is synthetic.")
    p.page("Controller revision", "Trace and replay verification")
    p.title("Trace and replay verification")
    p.para(131, "The revision preserves the four original fixtures, nine comparison files and nine "
           "reconstruction files. The archived manifest at commit 7017d21 identifies all 22 files. "
           "The current manifest adds 11 exports in a separate directory.", end=181)
    p.table(205, [154, 69, 102, 90, 93], ["Native runs", "Pairs", "Cycles", "Fingers", "Samples"],
            [["Original grid", 40, 160, 800, "520,000"], ["Reconstruction", 40, 160, 800, "520,000"],
             ["New placements", 140, 280, "1,400", "910,000"], ["Total", 220, 600, "3,000", "1,950,000"]],
            highlights=(3,), height=23.5)
    p.note(346, "Table S3.  A pair denotes one matched scenario. Grid and reconstruction scenarios "
           "include M0, M1, M2 and M2R. New placements include M2 and M2R. The last two columns "
           "count finger cycles and 20 ms finger samples, respectively.", end=387)
    p.sub(419, "Independent checks")
    p.para(443, "A Python reference rebuilt each command, state, feedback flag and modeled reading "
           "without using the native decisions. It shares the forward model. Time, digit, state, raw "
           "and filtered counts, command and fault matched the historical records in 240 repeated "
           "cycles. The two diagnostic traces and the parameter screen are separate from these runs.",
           10.8, 15.5, end=510)
    p.para(535, "The replay decoder reproduced 8,800 interval scores. Automated checks covered 220 "
           "scenarios and five digits, time navigation, playback and both directions of outcome change. "
           "Offscreen WebKit renders at 320, 390, 850 and 1,110 pixels checked the layout separately.",
           10.8, 15.5, end=596)
    p.sub(629, "Repeatability")
    p.para(653, "Clean builds with Python 3.9.6 and 3.11.5 regenerated all 33 files byte for byte. "
           "The native programs also ran with AddressSanitizer and UndefinedBehaviorSanitizer. "
           "These checks assess software behavior. There were no hardware measurements.",
           10.8, 15.5)
    return p.finish()


def intervention_panel(p, left, top, width, rows, digit, label):
    """Align the lagging filter and the first out-of-band reading to actual sample times."""
    x = lambda ms: left + 23 + (ms-3520)*(width-32)/260
    y = lambda adc: top + (420-adc)*132/70
    p.text(left, top-17, label+"   "+digit, 11.5, "Medium")
    p.rect(x(3520), y(412), x(3780)-x(3520), y(388)-y(412), PALE)
    for adc in (350, 370, 388, 400, 412):
        p.line(x(3520), y(adc), x(3780), y(adc), RULE, .45)
        p.text(left+17, y(adc)+3, adc, 8.3, "Text", GRAY, "right")
    for ms in (3520, 3600, 3680, 3780):
        p.text(x(ms), top+149, f"{ms/1000:.2f}", 8.6, "Text", GRAY, "center")
    sample = [r for r in rows if r["pair_id"] == label and r["mode"] == "M2"
              and 3520 <= int(r["t_ms"]) <= 3780]
    for field, color, dash in (("filtered_adc", SKY, (3, 2)), ("raw_adc", INK, ())):
        p.path([(x(int(r["t_ms"])), y(int(r[field]))) for r in sample], color, 1.65, dash)
    for ms, value, color in ((3600, 386, SKY), (3680, 413, INK)):
        p.dot(x(ms), y(value), color, 2.9)
    p.text(x(3600)+6, y(386)+13, "386", 9, "Medium", INK)
    p.text(x(3680), y(413)-7, "413", 9, "Medium", INK, "center")


def paper_cases(p):
    p.page("Matched simulation", "Contact recovery under bounded feedback")
    p.text(L, 105, "Contact recovery under", 36, "Medium")
    p.text(L, 147, "bounded feedback", 36, "Medium")
    p.text(L, 178, "Two missed returns in a five-finger tendon-driven hand model", 15, "Text", GRAY)
    p.para(218, "In 20 reconstructed placements, the original controller (M2) returned to its target "
           "range in 398 of 400 intervals. Both misses followed a 0.6515 mm increase in contact gap. "
           "A revised controller (M2R) restored both runs without changing the scoring rule. The "
           "comparison uses simulated fingertip readings from an analog-to-digital converter (ADC).",
           11.15, 16.3, end=282)
    p.sub(316, "Two interrupted runs")
    p.line(L, 336, L+22, 336, INK, 1.65)
    p.text(L+29, 339, "Raw ADC", 9.4, "Medium")
    p.line(L+115, 336, L+137, 336, SKY, 1.65, (3, 2))
    p.text(L+144, 339, "M2 filter", 9.4, "Medium")
    p.rect(L+237, 330, 21, 11, PALE)
    p.text(L+265, 339, "Scoring band", 9.4, "Medium")
    p.text(R, 339, "Cycle time (s)", 9.4, "Text", GRAY, "right")
    records = read_csv(REV / "case_traces.csv")
    intervention_panel(p, L, 390, 240, records, "Ring finger", "SIM-058")
    intervention_panel(p, L+267, 390, 241, records, "Middle finger", "SIM-070")
    p.note(564, "Figure 1.  After a gap step at 3.20 s, both raw signals entered the inclusive 388 to "
           "412 band at 3.52 s. At 3.60 s the lagging filter was still below the band. A reading of "
           "413 at 3.68 s ended each eight-sample run. The two traces share a 20 ms sampling period.",
           end=607)
    p.sub(642, "Recovery criterion")
    p.para(665, "A return requires ten consecutive raw readings in band before the next transition or "
           "release. Onset is the first of those samples. Confirmation is the tenth, 180 ms later. "
           "M2R began both qualifying runs after 320 ms and confirmed them after 500 ms. Each "
           "run lasted for all 84 remaining samples in the interval.", 10.9, 15.6)


def paper_probe(p):
    p.page("Mechanism", "One additional PWM tick")
    p.title("One additional PWM tick")
    p.para(130, "Both cases used profile V4 with stiffness 0.90004 N/mm. The ring finger confirmed "
           "contact at 800 ms and the middle finger at 660 ms. Their contact commands were 400 "
           "and 330 thousandths of the virtual span (‰), respectively. Both trials used the same "
           "gap step and neither finger reached its travel clamp.", end=195)
    p.sub(218, "The command at 3.60 s")
    data = read_csv(REV / "case_traces.csv")
    probes = read_csv(REV / "probe.csv")
    digits = read_csv(REV / "digits.csv")
    rows, results = [], []
    for key, digit in (("SIM-058", "ring"), ("SIM-070", "middle")):
        for mode in ("M2", "M2R"):
            trial = [r for r in data if r["pair_id"] == key and r["mode"] == mode]
            before, now = trial[19:21]
            change = lambda k: before[k]+" to "+now[k] if before[k] != now[k] else now[k]
            rows.append([key, mode, now["raw_adc"], now["filtered_adc"], change("command_permille"),
                         change("pwm_ticks"), trial[24]["raw_adc"]])
            record = next(r for r in digits if r["pair_id"] == key and r["mode"] == mode
                          and r["finger"] == digit)
            values = [int(r["raw_adc"]) for r in trial[-30:]]
            results.append([key, mode, max(int(r["consecutive"]) for r in trial),
                            f"{min(values)} to {max(values)}", f"{float(record['mae_adc']):.3f}",
                            record["variation_permille"], record["rate_limited_ticks"]])
    p.table(237, [73, 53, 50, 65, 96, 84, 87],
            ["Case", "Mode", "Raw", "Filter", "Closure (‰)", "PWM ticks", "Raw at 3.68 s"],
            rows, height=22.5, left=(0, 1), highlights=(1, 3))
    p.note(371, "Table 1.  Counts precede the command update. Closure and pulse-width modulation (PWM) "
           "entries show both commands when the value changed from 3.58 to 3.60 s. The tick count "
           "is relative to virtual open. No pulse was sent to a servo.", end=412)
    p.sub(440, "Single-step intervention")
    tails = []
    for key in ("SIM-058", "SIM-070"):
        values = [int(r["raw_adc"]) for r in probes if r["pair_id"] == key][-30:]
        tails.append(f"{min(values)} to {max(values)}")
    p.para(463, "A diagnostic Python run held the 3.58 s command for one more sample, then resumed "
           "M2 feedback. The final 600 ms spanned "+tails[0]+" counts for the ring finger and "+
           tails[1]+" for the middle finger. Both runs qualified. This isolates the effect of one "
           "increment within the model. The intervention is excluded from the controller comparison.",
           10.7, 15.4, end=522)
    p.table(542, [73, 53, 66, 86, 69, 87, 74],
            ["Case", "Mode", "Longest", "Tail (ADC)", "MAE", "Variation (‰)", "Rate clips"],
            results, height=22, left=(0, 1), highlights=(1, 3))
    p.note(674, "Table 2.  Longest run and final 600 ms range refer to the first interval, [3.20, 5.20) s. "
           "M2 recorded 413 every 100 ms for 16 excursions in each case. Error relative to 400, "
           "command variation and rate clipping cover the full 10 s HOLD. Time below 300 remained "
           "300 ms for each finger under both controllers.")

def paper_selection(p):
    p.page("Controller design", "Feedback and parameter selection")
    p.title("Feedback and parameter selection")
    p.para(131, "Each finger closes by 10‰ per 20 ms until three consecutive readings reach 300. "
           "That command becomes the anchor C. The filter initializes at the confirming reading. "
           "From the next sample, both controllers regulate the deviation from 400 counts. Neither "
           "receives the disturbance times, trial identities or contact geometry.", end=192)
    p.rect(L, 211, WIDTH, 93, SOFT)
    for j, line in enumerate((
            "q(t) = round((1 - a) q(t-1) + 16 a x(t))",
            "e(t) = 400 - round(q(t) / 16)",
            "du   = sign(e) min(3, ceil(max(0, |e| - b) / D))",
            "u(t) = clamp(u(t-1) + du, max(20, C - 70), min(600, C + 70))")):
        p.text(L+12, 231+19*j, line, 10.3, "Mono")
    p.note(324, "The raw count x enters an exponential filter with four fractional bits and half-up "
           "rounding. The new-sample weight is a, the internal half-width is b and D converts excess "
           "error to a closure increment. Only the applied command carries forward.", end=364)
    p.sub(394, "Screening on the original placements")
    p.para(418, "A Python reference evaluated 30 combinations on 20 grid and 20 reconstructed "
           "placements with gap steps. Six met all criteria. M2R gave the lowest mean absolute error "
           "(MAE) among them. Native runs reproduced the M2 and M2R summaries.", 10.7, 15.3, end=463)
    sweep = read_csv(REV / "tuning.csv")
    rows = []
    for name, args in (("M2", (4,12,32)), ("Weight only", (2,12,32)), ("Band only", (4,10,32)),
                       ("Divisor only", (4,12,12)), ("M2R", (2,10,12)), ("Higher gain", (2,10,8))):
        v = next(r for r in sweep if tuple(int(r[k]) for k in ("smoothing","control_band","divisor")) == args)
        rows.append([name, f"1/{args[0]}", *args[1:], f"{float(v['mae_adc']):.3f}",
                     v["recovered"]+"/800", f"{float(v['variation_permille']):.3f}",
                     f"{int(v['rate_limited_ticks']):,}"])
    p.table(477, [99, 42, 32, 32, 61, 78, 88, 76],
            ["Setting", "a", "b", "D", "MAE", "Returns", "Variation (‰)", "Rate clips"],
            rows, height=22.1, highlights=(4,))
    p.note(655, "Table 3.  Eligible settings recovered every interval, avoided travel clipping, kept "
           "all raw samples in band and commands constant over the last 600 ms of each plateau, and "
           "did not exceed M2 mean command variation. The screen used 1,000 plateaus and 100,000 "
           "HOLD samples. A rate clip means a request exceeded 3‰. Reducing only the internal "
           "half-width recovered both misses but increased mean command variation.")


def paper_scales(p):
    p.page("Sensitivity", "Limits on new placements")
    p.title("Limits on new placements")
    p.para(131, "A second seed (40214) generated 20 placements outside the parameter screen. Each "
           "of four profiles supplied five placements. Both controllers used the same gap, stiffness "
           "and jitter for each pair. The two fitted changes of +0.6515 and −0.5494 mm were scaled "
           "together. Each scale reused the same placements.", end=191)
    p.sub(217, "Raw readings in the target band")
    p.line(L, 238, L+24, 238, INK, 1.55, (4, 3))
    p.text(L+31, 241, "M2", 9.5, "Medium")
    p.line(L+92, 238, L+116, 238, SKY, 2.1)
    p.text(L+123, 241, "M2R", 9.5, "Medium")
    p.text(R, 241, "Disturbance scale", 9.4, "Text", GRAY, "right")
    meta = json.loads((REV / "metrics.json").read_text(encoding="utf-8"))
    keys = sorted(k for k in meta["groups"] if k.startswith("challenge-"))
    x = lambda j: L+34+(R-L-50)*j/6
    y = lambda v: 373-(v-40)*1.8
    for n in (40,60,80,100):
        p.line(x(0), y(n), x(6), y(n))
        p.text(x(0)-7, y(n)+3, f"{n}%", 8.9, "Text", GRAY, "right")
    for j, key in enumerate(keys):
        p.text(x(j), 389, key.split("-")[1], 9.3, "Text", GRAY, "center")
    for m, color, size, dash in (("M2",INK,1.55,(4,3)), ("M2R",SKY,2.1,())):
        pts = [(x(j), y(meta["groups"][key][m]["in_band_pct"])) for j,key in enumerate(keys)]
        p.path(pts, color, size, dash)
        for a,b in pts:
            p.dot(a, b, color, 2.7)
    p.note(411, "Figure 2.  Each point represents 50,000 HOLD samples. The fraction in band uses "
           "every raw reading. An interval can qualify even if later readings leave the band.", end=438)
    rows = []
    for key in keys:
        a,b = (meta["groups"][key][m] for m in ("M2","M2R"))
        c = meta["paired_returns"][key]
        rows.append([key.split("-")[1], f"{a['mae_adc']:.3f}", f"{b['mae_adc']:.3f}",
                     a["recovered"], b["recovered"], c["gained"], c["lost"], f"{b['saturated_ticks']:,}"])
    p.table(450, [55, 65, 67, 59, 61, 54, 48, 99],
            ["Scale", "M2 MAE", "M2R MAE", "M2 returns", "M2R returns", "Gains", "Losses", "M2R travel clips"],
            rows, height=20.4, highlights=(5,), size=9.9)
    p.note(632, "Table 4.  Each controller had 400 opportunities per scale. A gain means only M2R "
           "returned. A loss means only M2 returned. Clips count individual saturated commands.", end=657)
    p.para(677, "At 1.75 times the fitted amplitude, M2R gained four intervals and lost two. The "
           "little finger in V2-1 and index in V3-3 settled at 387 to 391 counts. All 322 M2R misses "
           "across the seven scales included travel clipping. The results depend on this plant and "
           "cannot establish physical force or object retention.", 10.4, 14.3)


def revision_paper():
    p = Paper("Contact recovery under bounded feedback", "M2 controller study", 4)
    paper_cases(p)
    paper_probe(p)
    paper_selection(p)
    paper_scales(p)
    return p.finish()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="compare locally rendered PDFs with the saved copies")
    args = parser.parse_args()
    for line in (OUT / "data.sha256").read_text(encoding="utf-8").splitlines():
        sha, name = line.split("  ", 1)
        if hashlib.sha256((ROOT / name).read_bytes()).hexdigest() != sha:
            raise ValueError(f"Review report interpretations after a data change in {name}")
    fonts()
    docs = {"contact-control.pdf": paper(), "m2-refinement.pdf": revision_paper(),
            "verification.pdf": supplement()}
    for name, content in docs.items():
        if args.check:
            if (OUT / name).read_bytes() != content:
                raise ValueError(f"Rendered PDF differs from {name}. Check ReportLab version and fonts.")
            print("Reproduced", name)
        else:
            (OUT / name).write_bytes(content)
            print("Wrote", name, len(content), "bytes")


if __name__ == "__main__":
    main()
