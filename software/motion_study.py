"""Paired synthetic study of a bounded marker controller on a planar five-digit grasp."""

import argparse
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, dataclass, replace
import hashlib
from itertools import product

from host.comparison import write_csv
from host.metrics import END, START
from host.refinement import DATA, NAMES, require
from host.study import gzip_table, native_check, study, write_json
from mechanics import outcome
from run import build
from sim.coupled import MODES, OBJECTS, simulate
from sim.motion import Acquisition, FIXED, MISSING, Marker, replay
from sim.uncertainty import FRAMES, geometries, sensor_seed

PRIMARY = 40222
STRESS = 40221
ARMS = (*MODES, *FIXED, "M3")
BLOCKS = (
    *OBJECTS,
    *(
        replace(OBJECTS[1], key=key, mass=m, mu=mu)
        for key, m, mu in (
            ("T1", 0.08, 0.15),
            ("T2", 0.12, 0.225),
            ("T3", 0.16, 0.30),
            ("E", 0.14, 0.265),
            ("F", 0.18, 0.34),
            ("G", 0.21, 0.375),
        )
    ),
)
PROBES = tuple(o for o in BLOCKS if o.key in ("B", "E", "F", "G"))
STRESS_ARMS = ("F410", "F425", "M3")
SAVED = ("V1-3", "V4-3")
LOADS = ("steady", "pull")
COLUMNS = (
    "trial",
    "t_ms",
    "pull_mn",
    "x_um",
    "drop_um",
    "tilt_mdeg",
    "caught",
    "marker_um",
    "reference_adc",
    "active",
    *(
        f"{kind}_{name}"
        for kind in ("normal_mn", "observed_adc", "command", "filtered", "flags")
        for name in NAMES
    ),
)


@dataclass(frozen=True)
class Protocol:
    name: str
    marker: Acquisition = Acquisition()
    fsr: tuple = (0, 0, 0)
    onset_ms: int = 3200
    pull_n: float = 0.70
    substeps: int = 40

    def pulse(self, time, disturbed):
        return self.pull_n if disturbed and self.onset_ms <= time < self.onset_ms + 200 else 0.0


NOMINAL = Protocol("primary")
FINE = Protocol("fine", substeps=80)
CHALLENGES = (
    Protocol("replication"),
    Protocol("lag80", Acquisition(lag=4)),
    Protocol("noise250", Acquisition(noise_um=250)),
    Protocol("bias_minus", Acquisition(bias_um=-150)),
    Protocol("bias_plus", Acquisition(bias_um=150)),
    Protocol("interrupted", Acquisition(blank=((70, 85), (155, 175)))),
    Protocol("blind", Acquisition(blank=((START, END),))),
    Protocol("fsr_minus", fsr=(8, -12, 2)),
    Protocol("fsr_plus", fsr=(8, 12, 2)),
    Protocol("early", onset_ms=2400),
    Protocol("late", onset_ms=4600),
    Protocol("strong", pull_n=1.05),
)


def grid():
    fresh = geometries(PRIMARY)
    probes = geometries(STRESS)
    sample = [p for p in fresh if p.key in SAVED]
    require(len(sample) == len(SAVED), "Invalid trajectory selection")
    yield from product((NOMINAL,), BLOCKS, LOADS, fresh, ARMS)
    yield from product(CHALLENGES, PROBES, ("pull",), probes, STRESS_ARMS)
    yield from product((FINE,), BLOCKS, LOADS, sample, ARMS)


def design():
    return dict(
        source="Synthetic planar simulation. No measured grasp records.",
        development="40216, repeat 3, development only. 40220 excluded after integration checks.",
        primary_seed=PRIMARY,
        challenge_seed=STRESS,
        blocks=[asdict(obj) for obj in BLOCKS],
        protocols=[asdict(p) for p in (NOMINAL, *CHALLENGES, FINE)],
        primary_arms=ARMS,
        challenge_arms=STRESS_ARMS,
        challenge_objects=[x.key for x in PROBES],
        placement_keys=SAVED,
        saved="primary only, one frame every 20 ms per selected trial",
        marker_seed="1000 * placement seed + 10 * jitter phase + 7",
        movement="Two delivered readings >= 500 um. Ramp 410 to 455 at 12 counts/tick. Three missing clears.",
        primary_outcome="No crossing above 5 mm from support removal at 1400 ms to release at 11400 ms.",
        catch="Stop integration at 20 mm. Trigger counts exclude activation at or after the catch.",
        marker_units="Integer um. -99999 indicates absent. No marker supplied to M0, M1, M2R or M2P.",
        reference="0 denotes open-loop or latched command. Filter unavailable is -1.",
        variation="Mean absolute command path length per digit during HOLD, in thousandths of full closure.",
        native="Every trial checked against C++ using the observed samples, one process per trial.",
        frames=FRAMES,
        columns=COLUMNS,
    )


def identity(case):
    protocol, obj, load, p, arm = case
    return "-".join((protocol.name, obj.key, load, p.key, arm))


def opportunity(history, caught_ms):
    """Potential trigger on the shared untreated history, before censoring."""
    for i in range(START + 1, END):
        if caught_ms is not None and i * 20 >= caught_ms:
            break
        if history[i - 1][0] >= 500 and history[i][0] >= 500:
            return i
    return None


def trajectory(trial, traces, frames, history):
    for i, f in enumerate(frames):
        yield (
            trial,
            f[0],
            *(round(v * 1000) for v in f[1:5]),
            f[6],
            *history[i],
            *(round(v * 1000) for v in f[7:12]),
            *(t[i][j] for j in (1, 2, 3, 4) for t in traces),
        )


def run_case(args):
    legacy, native, case = args
    protocol, obj, load, p, arm = case
    trial = identity(case)
    controller = None if arm in MODES else Marker(arm, sensor_seed(p, 7), protocol.marker)
    try:
        body, traces, contacts, frames = simulate(
            p,
            obj,
            arm if controller is None else "M2P",
            load == "pull",
            protocol.substeps,
            protocol.fsr if any(protocol.fsr) else None,
            observer=controller,
            pulse=protocol.pulse,
        )
        if controller:
            replay(native, controller, traces, contacts)
            history = controller.history
        else:
            native_check(legacy, arm, traces, contacts)
            history = [(MISSING, 400 if arm in ("M2P", "M2R") else 0, 0)] * FRAMES
        scores = outcome(body, traces, frames)
    except Exception as err:
        raise RuntimeError(f"Trial {trial} failed") from err
    eligible = opportunity(history, body.caught_ms)
    trigger = next(
        (
            i * 20
            for i, (_, _, active) in enumerate(history)
            if active and (body.caught_ms is None or i * 20 < body.caught_ms)
        ),
        None,
    )
    stop = eligible if eligible is not None else END
    # Compare the entire sampled untreated prefix and the first eligible measurement.
    before = hashlib.sha256()
    for i in range(stop + 1):
        before.update(str((frames[i], history[i][0], tuple(t[i][1] for t in traces))).encode())
        if i < stop:
            before.update(str(tuple(t[i][2:] for t in traces)).encode())
    risk = [i for i in range(START, END) if not frames[i][6]]
    row = dict(
        trial=trial,
        protocol=protocol.name,
        seed=p.seed,
        block=obj.key,
        load=load,
        placement=p.key,
        arm=arm,
        marker_seed=sensor_seed(p, 7) if controller else None,
        eligible_ms=eligible * 20 if eligible is not None else None,
        trigger_ms=trigger,
        prefix=before.hexdigest(),
        within_5mm=scores["within_5mm"],
        crossing_ms=body.crossed_ms,
        caught=int(body.caught),
        catch_ms=body.caught_ms,
        max_drop_mm=scores["max_drop_mm"],
        max_abs_tilt_deg=scores["max_abs_tilt_deg"],
        max_pad_slip_mm=scores["max_pad_slip_mm"],
        peak_finger_normal_n=scores["peak_finger_normal_n"],
        pre_catch_total_n=scores["pre_catch_total_n"],
        variation=scores["variation"],
        risk_ticks=len(risk),
        active_ticks=sum(history[i][2] for i in risk),
        missing_ticks=sum(history[i][0] == MISSING for i in risk) if controller else None,
        saturated_digit_ticks=sum(bool(t[i][4] & 2) for i in risk for t in traces),
    )
    saved = protocol == NOMINAL and p.key in SAVED
    return row, list(trajectory(trial, traces, frames, history)) if saved else []


def generate(device, out, workers):
    native = device.parent / "motion_device"
    build("sim/motion_device.cpp", native)
    if workers < 1 or workers > 16:
        raise ValueError("Choose 1 to 16 worker processes")
    cases = list(grid())
    rows = []
    with gzip_table(out / "traces.csv.gz", COLUMNS) as table, ProcessPoolExecutor(workers) as pool:
        tasks = ((device, native, case) for case in cases)
        for row, trace in pool.map(run_case, tasks, chunksize=2):
            rows.append(row)
            table.writerows(trace)
            if len(rows) % 160 == 0:
                print(len(rows), "/", len(cases), row["trial"], flush=True)
    write_csv(out / "trials.csv", rows)
    write_json(out / "design.json", design())


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--audit", action="store_true")
    mode.add_argument("--check", action="store_true")
    cli.add_argument("--workers", type=int, default=1)
    args = cli.parse_args()
    if args.audit:
        from host.motion_analysis import derive

        derive(DATA / "motion", write=False)
    else:
        with study("motion", args.check, False) as (device, out):
            generate(device, out, args.workers)
            from host.motion_analysis import derive

            derive(out, write=True)


if __name__ == "__main__":
    main()
