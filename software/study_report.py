"""Render the simulation manuscript after checking both data manifests."""

import argparse
import csv
import gzip
from hashlib import sha256
from statistics import mean

from report import GRAY, H, INK, L, OUT, PALE, Paper, R, ROOT, RULE, SKY, SOFT, WIDTH, fonts, read_csv
from host.study import verify_reference
from host.refinement import DATA, require

ROBUST, MECH = DATA / "robustness", DATA / "mechanics"
MODES = ("M0", "M1", "M2R", "M2P")
DEST = OUT / "grasp-study-draft.pdf"


def validate():
    verify_reference()
    lines = (OUT / "studies.sha256").read_text(encoding="ascii").splitlines()
    files = {
        str(f.relative_to(ROOT))
        for d in (ROBUST, MECH)
        for f in d.iterdir()
        if f.suffix in (".csv", ".json", ".gz", ".html")
    }
    require(len(lines) == len(files) == 30, "Unexpected study files")
    for line in lines:
        expected, name = line.split("  ", 1)
        require(
            name in files and sha256((ROOT / name).read_bytes()).hexdigest() == expected,
            "Review manuscript after a data change in " + name,
        )
        files.remove(name)


class Manuscript(Paper):
    def __init__(self):
        super().__init__(
            "Contact recovery and object motion in a tendon-driven hand",
            "Tendon-driven grasping    /    Research draft",
            8,
        )
        self.c.setSubject(
            "Simulation of bounded contact regulation, sensor error and planar grasp dynamics"
        )
        self.pairs = {(r["factor"], r["value"]): r for r in read_csv(ROBUST / "paired.csv")}
        self.all = self.pairs["pooled", "all"]
        self.groups = {(r["group"], r["mode"]): r for r in read_csv(ROBUST / "groups.csv")}
        self.trials = read_csv(MECH / "trials.csv")
        self.cells = {(r["object"], r["condition"], r["mode"]): r for r in read_csv(MECH / "groups.csv")}
        self.grid = read_csv(MECH / "sensitivity.csv")
        self.inter = {
            (int(r["stress"]), r["condition"], r["mode"]): r
            for r in read_csv(MECH / "interaction_groups.csv")
        }

    def prose(self, y, value, end=731):
        return self.para(y, value, 10.9, 15.5, end=end)

    def link(self, y, idx, value, url):
        self.text(L, y, f"[{idx}]", 9.2, "Medium")
        bottom = self.para(y, value, 9.2, 12.3, width=WIDTH - 22, x=L + 22, end=730)
        if url:
            self.c.linkURL(url, (L + 22, H - bottom + 9, R, H - y + 11), relative=0, thickness=0)
        return bottom + 3


def overview(p):
    p.page("01    /    Abstract and motivation", "Abstract and motivation")
    p.text(L, 100, "Contact recovery and object motion", 30, "Medium", width=WIDTH)
    p.text(L, 137, "in a tendon-driven hand", 30, "Medium", width=WIDTH)
    p.text(
        L,
        166,
        "A paired simulation of five-finger control under disturbance and sensor error",
        12,
        "Text",
        GRAY,
        width=WIDTH,
    )
    p.line(L, 190, R, 190)
    p.sub(220, "Abstract")
    r = p.all
    a, b = [int(r[m + "_plant_returns"]) for m in MODES[2:]]
    n = int(r["intervals"])
    y = p.prose(
        244,
        "A hand can maintain a fingertip signal while an object moves through the grasp. We examined "
        "this distinction with a bounded contact controller (M2R) and a variant that anticipates the "
        "response to recent commands (M2P). In a gap perturbation study, the model signal returned "
        f"to the target band in {a:,} of {n:,} intervals with M2R ({100 * a / n:.2f}%) and {b:,} with M2P "
        f"({100 * b / n:.2f}%). The difference depended on the sign of sensor drift. Among the "
        f"{int(r['joint_returns']):,} intervals in which both controllers recovered, M2P began its qualifying "
        f"run a median of {int(r['median_paired_lag_ms'])} ms later.",
        end=357,
    )
    p.prose(
        y + 6,
        "In a separate planar contact model, both feedback controllers kept downward travel within "
        "5 mm in 40 of 160 runs. Fixed closure met this criterion in 155 runs and produced substantially "
        "higher peak normal loads. These simulations support separate evaluation of contact regulation "
        "and object motion. An assembled hand, installed-sensor calibration and physical trials remain "
        "necessary to test whether either result transfers to hardware.",
        end=455,
    )
    p.sub(486, "Research question")
    p.prose(
        510,
        "How much does feedback improve recovery after a gap change, and does a smaller signal error "
        "predict lower displacement under gravity? A tendon-driven hand presents a specific difficulty. "
        "Each finger can stop or adjust its own command, while changes in the block pose redistribute "
        "load among all contacting fingers.",
        end=576,
    )
    p.prose(
        587,
        "Ma, Odhner and Dollar described a printable underactuated hand with a shared actuator [1]. "
        "The present study uses the five flexion channels and separate thumb rotation of the project "
        "design [2]. We fix thumb rotation and compare four supervisory strategies. Chen et al. identified "
        "friction and incipient slip as distinct sensing problems [3]. Here each force-sensitive resistor "
        "(FSR) supplies a normal-load proxy. The independent block coordinate provides a separate test "
        "of whether stable readings coincide with stable object position.",
        end=701,
    )
    p.line(L, 703, R, 703)
    p.text(L, 722, "Evidence status", 9.5, "Medium")
    p.text(
        L + 86,
        722,
        "All reported observations are synthetic. No physical trials have been recorded.",
        9.5,
        "Text",
        GRAY,
    )


def controller(p):
    p.page("02    /    Methods", "Controller and perturbation design")
    p.title("Bounded contact regulation")
    p.prose(
        128,
        "The controller samples five channels every 20 ms. M0 closes to 600 units. M1 closes each "
        "finger until three consecutive readings reach 300 counts, then holds its command. M2R and "
        "M2P use the same confirmation rule. They store the command a at contact and begin adjusting "
        "it one sample later. One unit is a thousandth of the virtual command span.",
        end=194,
    )
    p.sub(219, "Control law")
    p.prose(
        243,
        "Let y denote the analog-to-digital converter (ADC) reading. We average y with the last estimate "
        "using four fractional bits. Let f be its rounded integer output and u the applied command. "
        "M2P uses the difference between the most recent command and the command four updates earlier.",
        end=296,
    )
    p.rect(L, 306, WIDTH, 80, PALE)
    for i, line in enumerate(
        (
            "M2R     e(t) = 400 − f(t)                          b = 10, d = 12",
            "M2P     e(t) = 400 − f(t) − 2[u(t−1) − u(t−5)]    b =  6, d = 10",
            "Step    sign(e) × min(3, ceil(max(0, |e| − b) / d))",
        )
    ):
        p.text(L + 14, 327 + 23 * i, line, 10.1, "Mono", width=WIDTH - 28)
    p.prose(
        410,
        "The allowable interval is [a − 70, a + 70] intersected with [20, 600]. Missing history is "
        "initialized at a. The rate cap and travel window apply to both controllers. The original "
        "M2 revision settings and all published M0, M1, M2 and M2R traces remain available for replication.",
        end=469,
    )
    p.sub(489, "Selection and evaluation")
    p.prose(
        513,
        "We screened 25 settings on eight development placements (seed 40214), three amplitudes and "
        "five sensor profiles. We required at least the baseline number of clean returns, zero command "
        "motion over the last 600 ms of each clean plateau, and no increase in mean command variation. "
        "The eligible setting with the most returns won, with mean absolute error as the tie breaker. "
        "M2P recovered in 1,926 of 2,400 development intervals. M2R recovered in 1,837.",
        end=594,
    )
    p.prose(
        615,
        "Evaluation used 20 new placements (seed 40215), six amplitudes and 14 sensor profiles. "
        "The 10 s hold began at 1.40 s. A 0.6515 mm gap increase at 3.20 s and a 0.5494 mm decrease "
        "at 7.00 s each lasted two seconds. Both used the same multiplier. Each edge started "
        "one recovery interval per digit. All 3,360 cycles were checked against the C++ controller.",
        end=695,
    )
    p.note(
        717,
        "The two gap values come from an earlier fit to synthetic M0 traces. They have no physical calibration.",
    )


def amplitude(p):
    p.page("03    /    Signal recovery", "Disturbance amplitude and saturation")
    p.title("Recovery under larger gap steps")
    p.prose(
        127,
        "Recovery requires ten consecutive model readings from 388 through 412 counts before the "
        "next edge or release. Onset is the time from the edge to the first reading of that run. "
        "Each amplitude contributes 5,600 intervals per controller across all sensor profiles.",
        end=173,
    )
    rows = [r for (factor, _), r in p.pairs.items() if factor == "scale"]
    left, right, top, bottom = L + 32, R - 19, 206, 353

    def x(i):
        return left + (right - left) * i / 5

    def y(n):
        return bottom - (n - 40) * (bottom - top) / 60

    for v in (40, 55, 70, 85, 100):
        p.text(left - 9, y(v) + 3, f"{v}%", 9, "Text", GRAY, "right")
        p.line(left, y(v), right, y(v))
    for i, row in enumerate(rows):
        p.text(x(i), bottom + 17, f"{float(row['value']):.2f}×", 9.5, "Text", GRAY, "center")
    for mode, color, dash, offset in (("M2R", INK, (5, 3), 58), ("M2P", SKY, (), 0)):
        p.line(R - offset - 57, 189, R - offset - 37, 189, color, 1.8, dash)
        p.text(R - offset - 31, 192, mode, 9.1, "Medium")
        points = [(x(i), y(int(row[mode + "_plant_returns"]) / 56)) for i, row in enumerate(rows)]
        p.path(points, color, 2, dash)
        for a, b in points:
            p.dot(a, b, color, 2.9)
    p.note(
        393,
        "Figure 1. Share of intervals meeting the model-signal criterion at each gap multiplier. Each point pools "
        "matched observations from the same set of placements. The vertical axis begins at 40%.",
        end=417,
    )
    p.sub(448, "Paired changes")
    p.prose(
        471,
        "M2P gained 1,901 intervals and lost 469 relative to M2R. At 2.00×, the totals were 3,313 "
        "and 3,108, respectively. At 2.25×, they fell to 2,904 and 2,725. Across individual placements "
        "the pooled advantage ranged from 2.56 to 5.60 percentage points. Shared noise sequences and "
        "repeated digits make these descriptive contrasts dependent.",
        end=540,
    )
    p.sub(561, "What limited recovery at twice the nominal amplitude?")
    p.prose(
        585,
        "Without added sensor error, each controller recovered in 206 of 400 intervals. All 194 misses "
        "ended at the relative travel limit. A static calculation using the most favorable servo tolerance "
        "and jitter excluded the target in 179 of them. The remaining 15 had possible overlap. For M2P, "
        "seven of those never entered the band in the final 600 ms and eight entered intermittently. "
        "None produced a sustained return.",
        end=674,
    )
    p.note(
        698,
        "The envelope evaluates settled positions at both command limits. Overlap alone cannot establish "
        "reachability after pulse quantization, transient motion or a change of sensor bias.",
        end=729,
    )


def sensors(p):
    p.page("04    /    Sensor sensitivity", "Sensor bias, noise and latency")
    p.title("The effect of sensor bias")
    p.prose(
        129,
        "The model signal includes a repeatable jitter of up to two counts. We added integer uniform "
        "noise, a linear bias ramp during the hold and a fixed delay before control. The main grid "
        "crosses noise half-ranges of 0 and 8 counts with final biases of −12, 0 and +12 counts and "
        "delays of 0 and 40 ms. Two additional profiles isolate larger noise and longer delay.",
        end=192,
    )
    p.sub(220, "Isolated perturbations")
    rows = []
    for i, name in (
        (0, "No added error"),
        (2, "Bias to −12"),
        (4, "Bias to +12"),
        (6, "Noise ±8"),
        (12, "Noise ±16"),
        (1, "Delay 40 ms"),
        (13, "Delay 80 ms"),
    ):
        r = p.pairs["stress", f"{i:02d}"]
        rows.append(
            [
                name,
                *[f"{int(r[m + '_plant_returns']):,}" for m in MODES[2:]],
                f"{int(r['net']):+d}" if int(r["net"]) else "0",
                *[f"{float(r[m + '_variation']):.1f}" for m in MODES[2:]],
            ]
        )
    p.table(
        238,
        [126, 75, 75, 56, 87, 89],
        ["Sensor profile", "M2R hits", "M2P hits", "Change", "M2R motion", "M2P motion"],
        rows,
        height=23,
        highlights=(1, 2),
        size=10.1,
    )
    p.note(
        443,
        "Table 1. Each row contains 2,400 model-signal intervals per controller. Motion is the mean sum of "
        "absolute closure increments per finger over the hold, expressed in normalized command units.",
        end=469,
    )
    p.sub(497, "Drift direction and observability")
    p.prose(
        521,
        "Pooling the four profiles with negative drift gave M2P 1,550 additional returns in 9,600 "
        "opportunities. Positive drift cost it 120 in 9,600. The six profiles with zero drift contributed "
        "a net gain of two in 14,400. The overall ranking therefore depends on the mixture of errors. "
        "M2P also required more command motion under the strongest isolated noise.",
        end=585,
    )
    p.prose(
        612,
        "Using the readings available to the controller changed the ranking. M2R met the criterion in "
        "25,455 intervals and M2P in 25,404. In 3,033 M2R intervals and 1,597 M2P intervals, the delivered "
        "signal qualified while the model signal did not. An independent displacement measurement "
        "will be needed to evaluate grasp stability.",
        end=682,
    )
    p.note(
        701,
        "For the 22,845 paired returns, M2P was earlier in 3,925 intervals, later in 16,005 and tied in 2,915. "
        "Only intervals in which both controllers recovered enter this comparison.",
        end=729,
    )


def geometry(p):
    p.page("05    /    Planar mechanics", "Shared object and contact model")
    p.title("A shared moving object")
    p.prose(
        128,
        "Five driven pads and two passive palm supports contact the sides of a rigid rectangular block. "
        "A jig fixes the pose until 1.40 s. The block then translates horizontally and vertically and pitches "
        "in the contact plane. Gravity acts downward. A second condition adds 0.70 N at the center from "
        "3.20 to 3.40 s. The support returns at 11.40 s.",
        end=190,
    )
    left, top = 147, 214
    p.rect(left, top, 70, 148, PALE)
    p.path(
        [(left, top), (left + 70, top), (left + 70, top + 148), (left, top + 148), (left, top)], INK, 1.1
    )
    for s, z, name in [
        (-1, -16, "Palm"),
        (-1, -4, "Thumb"),
        (-1, 16, "Palm"),
        (1, -21, "Index"),
        (1, -7, "Middle"),
        (1, 7, "Ring"),
        (1, 21, "Little"),
    ]:
        x = left if s < 0 else left + 70
        y = top + 74 + z * 1.5
        p.line(x + 2 * s, y, x + 20 * s, y, GRAY if name == "Palm" else INK, 3.4)
        p.text(x + 25 * s, y + 3.3, name, 9.4, "Text", GRAY, "right" if s < 0 else "left")
    p.dot(left + 35, top + 74, INK, 2.7)
    p.line(left + 35, top + 76, left + 35, top + 117, INK, 1.3)
    p.path([(left + 31, top + 112), (left + 35, top + 117), (left + 39, top + 112)], INK, 1.2)
    p.text(left + 35, top + 135, "mg", 10.5, "Medium", INK, "center")
    p.text(308, 230, "Virtual blocks", 13, "Medium")
    for i, (obj, mass, w, h, mu) in enumerate(
        [
            ("A", 80, 40, 90, 0.45),
            ("B", 180, 45, 100, 0.30),
            ("C", 240, 50, 100, 0.32),
            ("D", 210, 42, 88, 0.16),
        ]
    ):
        y = 277 + 24 * i
        for x, v in zip((312, 380, 488, 550), (obj, f"{mass} g", f"{w} × {h} mm", f"{mu:.2f}")):
            p.text(x, y, v, 10.1, "Text", INK, "left" if x == 312 else "right")
        p.line(308, y + 8, R, y + 8)
    for x, v in zip((312, 380, 488, 550), ("ID", "Mass", "Width × height", "Friction")):
        p.text(x, 254, v, 9.1, "Medium", GRAY, "left" if x == 312 else "right")
    p.line(308, 261, R, 261, INK)
    p.note(
        391,
        "Figure 2. Initial contact layout and hypothetical block properties. The two palm contacts allow the "
        "thumb side to share the load. The block dimensions set inertia and finite face boundaries.",
        end=417,
    )
    p.sub(446, "Contact forces and integration")
    p.prose(
        469,
        "At each pad the normal force is a nonnegative spring and damper response to penetration and "
        "approach speed. Finger stiffness spans 600–900 N/m. Each palm spring is 1,800 N/m. The block "
        "accelerates under the sum of the seven contact forces, gravity and any applied pull. Pad moments "
        "act about the center with inertia m(w² + h²)/12.",
        end=537,
    )
    p.prose(
        557,
        "The tangential spring accumulates relative travel [5]. We project its extension to the Coulomb "
        "limit, add viscous damping and bound the resulting traction by the local friction coefficient times "
        "normal load. The discarded extension accumulates as a slip proxy. The block pose supplies the "
        "common displacement used to update all contacts.",
        end=628,
    )
    p.prose(
        642,
        "We integrate velocity then pose at 0.5 ms with interpolated pad motion. Crossing 5 mm downward "
        "defines a displacement event. At 20 mm a catch terminates motion and unloads the pads. The peak "
        "is consequently capped. Counts continue through release, including the unloaded period.",
        end=721,
    )


def trajectory(p):
    p.page("06    /    Mechanical results", "Displacement and normal load")
    p.title("Displacement and contact load")
    p.prose(
        127,
        "Each block was evaluated in 20 placements under both conditions (seed 40216). The table "
        "counts runs with no downward excursion above 5 mm. We report the largest instantaneous normal "
        "load on any driven pad within each run, averaged over all 160 runs per controller.",
        end=178,
    )
    rows = []
    for m in MODES:
        group = [r for r in p.trials if r["mode"] == m]
        values = [sum(int(p.cells[obj, c, m]["within_5mm"]) for c in ("steady", "pull")) for obj in "ABCD"]
        rows.append(
            [
                m,
                *values,
                sum(values),
                sum(int(r["caught"]) for r in group),
                f"{mean(float(r['peak_finger_normal_n']) for r in group):.2f} N",
            ]
        )
    p.table(
        193,
        [82, 51, 51, 51, 51, 68, 68, 86],
        ["Mode", "A", "B", "C", "D", "Total", "Caught", "Mean peak"],
        rows,
        height=23,
        highlights=(3,),
    )
    p.note(
        327,
        "Table 2. Each block column contains 40 runs. A catch is a subset of displacement events. Loads "
        "come from the mechanical model and have no calibration against a physical sensor.",
        end=352,
    )
    p.sub(378, "Block B during a pull")
    traces = {m: [] for m in MODES}
    with gzip.open(MECH / "samples.csv.gz", "rt", encoding="ascii") as log:
        for row in csv.DictReader(log):
            if row["scenario"] == "B-pull-V1-1":
                traces[row["mode"]].append((int(row["t_ms"]), float(row["drop_mm"])))
            if row["scenario"].startswith("B-pull-V1-2"):
                break
    require(all(len(v) == 650 for v in traces.values()), "Illustrated case missing")

    def x(t):
        return L + 34 + ((t - 1300) / 2300) * (WIDTH - 54)

    def y(v):
        return 545 - v * 6.1

    p.rect(x(3200), y(20), x(3400) - x(3200), 122, PALE)
    for z in (0, 5, 10, 15, 20):
        p.line(x(1300), y(z), x(3600), y(z), GRAY if z == 5 else RULE, 0.7, (4, 3) if z == 5 else ())
        p.text(L + 24, y(z) + 3, z, 9, "Text", GRAY, "right")
    for i, (m, color, dash) in enumerate(
        (("M0", GRAY, ()), ("M1", GRAY, (2, 3)), ("M2R", INK, (5, 3)), ("M2P", SKY, ()))
    ):
        points = [(x(t), y(v)) for t, v in traces[m] if 1300 <= t <= 3600]
        p.path(points, color, 1.9 if m != "M1" else 1.3, dash)
        px = L + 213 + i * 76
        p.line(px, 401, px + 23, 401, color, 1.8, dash)
        p.text(px + 28, 404, m, 9.2, "Medium")
    p.text(L, 404, "Downward travel (mm)", 9.4, "Medium", GRAY)
    for v in (1400, 1800, 2200, 2600, 3000, 3400, 3600):
        p.text(x(v), 562, f"{v / 1000:.1f} s", 9, "Text", GRAY, "center")
    p.note(
        585,
        "Figure 3. Placement V1-1. The jig releases at 1.40 s. Shading denotes the pull. Both feedback "
        "trajectories had already exceeded 5 mm before the pull began. M1 reached the catch first.",
        end=615,
    )
    p.prose(
        644,
        "The corresponding steady run illustrates why a contact metric can be misleading. M2P kept "
        "94.24% of the five fingers’ hold readings in band while the block moved down 6.99 mm. M0 "
        "recorded no in-band samples and a peak excursion of 0.68 mm. Its higher load could also "
        "deform a compliant object, a mechanism the rigid block cannot represent.",
        end=722,
    )


def heatmap(p, x, top, condition):
    masses = (0.08, 0.12, 0.16, 0.20, 0.24)
    mus = (0.15, 0.225, 0.30, 0.375, 0.45)
    p.text(x, top, condition.capitalize(), 12, "Medium")
    p.text(x, top + 22, "Mass", 9, "Text", GRAY)
    p.text(x + 138, top, "Friction coefficient", 9, "Text", GRAY, "center")
    for j, mu in enumerate(mus):
        p.text(x + 60 + 40 * j, top + 22, f"{mu:g}", 9, "Medium", GRAY, "center")
    for i, mass in enumerate(masses):
        y = top + 29 + 22 * i
        p.text(x, y + 14, f"{mass * 1000:.0f} g", 9.4, "Text", GRAY)
        for j, mu in enumerate(mus):
            subset = [
                r
                for r in p.grid
                if r["condition"] == condition
                and r["mode"] == "M2P"
                and float(r["mass_kg"]) == mass
                and float(r["mu"]) == mu
            ]
            require(len(subset) == 4, "Grid cell")
            n = sum(int(r["within_5mm"]) for r in subset)
            p.rect(x + 41 + 40 * j, y, 38, 20, (SOFT, PALE, PALE, PALE, SKY)[n])
            p.text(x + 60 + 40 * j, y + 14, str(n), 10, "Medium", INK, "center")


def sensitivity(p):
    p.page("07    /    Sensitivity analysis", "Mass, friction and sensor error")
    p.title("Mass, friction and timing")
    p.prose(
        128,
        "The four primary blocks differ in several properties. To isolate mass and friction we held "
        "block B dimensions fixed, crossed five masses with five friction coefficients and repeated each "
        "condition at four placements across all four controllers. The grid comprises 800 runs.",
        end=181,
    )
    heatmap(p, L, 208, "steady")
    heatmap(p, L + 266, 208, "pull")
    p.note(
        370,
        "Figure 4. M2P runs within 5 mm out of four placements per cell. No additional sensor errors were "
        "applied. At 160 g and a coefficient of 0.30, the count fell from four to three under pull.",
        end=400,
    )
    p.prose(
        422,
        "M2R met the displacement criterion in 59 of 100 steady runs and 50 under pull. M2P met it "
        "in 58 and 49, respectively. The corresponding counts were 100 and 96 for M0 and 60 and 27 for "
        "M1. These outcomes depend on the assumed spring properties and friction law.",
        end=481,
    )
    p.sub(502, "Sensor effects in the coupled model")
    p.prose(
        525,
        "After inspecting the primary outcomes, we selected B for an exploratory study because some runs "
        "crossed 5 mm without reaching the catch. All 1,120 runs across the 14 sensor profiles exceeded "
        "5 mm. Under steady loading, both controllers reached the catch in 5 of 20 clean runs. With "
        "80 ms of added delay, M2R reached it in 20 and M2P in 15. With isolated ±8-count noise the "
        "counts were 5 and 10. The clean condition repeats 80 primary runs.",
        end=606,
    )
    p.sub(630, "Time-step sensitivity")
    p.prose(
        654,
        "Changing the integration step from 1 to 0.5 ms preserved both event classifications in all "
        "640 primary runs. The maximum peak difference was 0.234 mm. In 33 selected runs, a further "
        "reduction to 0.25 ms preserved both classifications but changed one peak by 0.359 mm. "
        "These checks address the decisions. They leave uncertainty in the continuous trajectories.",
        end=728,
    )


def closing(p):
    p.page("08    /    Discussion and protocol", "Discussion and physical validation plan")
    p.title("Implications for physical testing")
    p.prose(
        129,
        "Recent command history improved the pooled signal criterion chiefly under negative drift. "
        "Neither feedback strategy improved the 5 mm outcome relative to fixed closure in the primary "
        "block study. Higher modeled loading accompanied the displacement advantage of M0. We cannot "
        "rank hardware strategies without measuring surface damage, slip and actuator limits.",
        end=201,
    )
    p.sub(226, "Proposed validation")
    p.prose(
        249,
        "The hand has yet to be assembled. The passive logger and single-servo diagnostic compile for "
        "a Classic Nano. Output is disabled in the distributed diagnostic. Before a pilot, characterize each "
        "installed FSR using known loads, separate loading and unloading sweeps and a held-out repeat [4]. "
        "Measure drift, remount sensitivity and clock alignment. Report ADC counts until a force conversion "
        "has been validated for the intended pad geometry and load range.",
        end=329,
    )
    p.prose(
        351,
        "Use development objects to select one feedback implementation and define the pull, displacement "
        "limit and deformation rule. Freeze all decisions and object-specific predictions before testing four "
        "held-out objects [6]. Within each object and condition, randomize M0, M1 and the selected feedback "
        "method over five blocks. This yields 120 planned valid trials. Retain invalid recordings and link "
        "replacements. A valid failure remains in its assigned slot.",
        end=436,
    )
    p.prose(
        455,
        "Score the 10 s unsupported hold from video and synchronized telemetry. Report per-cell counts "
        "and 95% Wilson intervals [7]. Compare measured and predicted peak travel by trial with signed "
        "residuals and mean absolute error under a common observation rule. This comparison is pending. "
        "The virtual blocks have no measured counterparts.",
        end=524,
    )
    p.sub(552, "References")
    refs = [
        (
            "R. R. Ma, L. U. Odhner and A. M. Dollar. A modular, open-source 3D printed underactuated hand. "
            "Proc. IEEE ICRA, 2013, pp. 2722–2728.",
            "https://www.eng.yale.edu/grablab/pubs/ma_icra2013.pdf",
        ),
        (
            "JulianLee-07. Robotic-Hand. Mechanical design, servo layout and fabrication files. GitHub.",
            "https://github.com/JulianLee-07/Robotic-Hand",
        ),
        (
            "W. Chen et al. Tactile sensors for friction estimation and incipient slip detection. "
            "IEEE Sensors Journal 18(22), 2018. doi 10.1109/JSEN.2018.2868340.",
            "https://doi.org/10.1109/JSEN.2018.2868340",
        ),
        (
            "Interlink Electronics. FSR 400 Series Integration Guide. Figure 2 and sections on mechanical "
            "integration and measurement repeatability.",
            "https://www.interlinkelectronics.com/downloads/integration-guides/fsr-400-series-integration-guide.pdf",
        ),
        (
            "P. A. Cundall and O. D. L. Strack. A discrete numerical model for granular assemblies. "
            "Géotechnique 29(1), 1979, pp. 47–65. doi 10.1680/geot.1979.29.1.47.",
            "https://doi.org/10.1680/geot.1979.29.1.47",
        ),
        (
            "Five-Finger Tendon-Driven Robotic Hand. Academic execution handbook, pp. 2–3, 17 and 24. "
            "Repository edition, 20-week protocol.",
            None,
        ),
        (
            "NIST. Dataplot reference manual. Proportion confidence limits, Wilson score method.",
            "https://www.itl.nist.gov/div898/software/dataplot/refman1/auxillar/propconf.htm",
        ),
    ]
    y = 574
    for i, (name, url) in enumerate(refs, 1):
        y = p.link(y, i, name, url)


def build():
    validate()
    fonts()
    p = Manuscript()
    for render in (overview, controller, amplitude, sensors, geometry, trajectory, sensitivity, closing):
        render(p)
    return p.finish()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    body = build()
    if args.check:
        require(DEST.read_bytes() == body, "Report differs. Verify the fonts and ReportLab version.")
    else:
        DEST.write_bytes(body)
    print("PASS:", DEST.name, len(body), "bytes")
