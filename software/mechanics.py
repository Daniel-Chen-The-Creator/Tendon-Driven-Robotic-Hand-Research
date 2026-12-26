"""Run the shared rigid-body simulation and repeat every case with a second time step."""

import argparse
from dataclasses import asdict, replace
from itertools import product
from statistics import mean, median

from host.comparison import write_csv
from host.metrics import START, END, variation
from host.refinement import NAMES, require
from host.study import REFERENCE, gzip_table, native_check, study, write_json
from sim.coupled import (
    CATCH_MM,
    GRAVITY,
    HEIGHTS,
    LIMIT_MM,
    MODES,
    NORMAL_C,
    OBJECTS,
    PADS,
    PALM_K,
    PULSE_MS,
    PULSE_N,
    SHEAR_C,
    SHEAR_K,
    SIDES,
    simulate,
)
from sim.uncertainty import STRESSES, SETTINGS, geometries

SEED = 40216
MASSES = (0.08, 0.12, 0.16, 0.20, 0.24)
FRICTIONS = (0.15, 0.225, 0.30, 0.375, 0.45)
FIELDS = (
    "source",
    "scenario",
    "mode",
    "t_ms",
    "pull_n",
    "x_mm",
    "drop_mm",
    "tilt_deg",
    "speed_mm_s",
    "caught",
    *(f"{kind}_{name}" for kind in ("normal_n", "shear_n", "slip_mm") for name in PADS),
    *(f"{k}_{name}" for k in ("adc", "closure", "filtered", "flags") for name in NAMES),
)


def outcome(body, traces, frames):
    signal = [s[0] for tr in traces for s in tr[START:END]]
    exposure = [sum(f[7:12]) for f in frames[START:END]]
    # Include unloaded readings after a catch. Also give the conditional pre-catch average.
    at_risk = [v for f, v in zip(frames[START:END], exposure) if not f[6]]
    require(at_risk and body.max_tilt < 15 and body.max_x < 10, "Outside face-contact model envelope")
    return dict(
        within_5mm=int(body.crossed_ms is None),
        crossing_ms=body.crossed_ms,
        caught=int(body.caught),
        catch_ms=body.caught_ms,
        max_drop_mm=round(body.max_drop, 5),
        max_abs_x_mm=round(body.max_x, 5),
        max_abs_tilt_deg=round(body.max_tilt, 5),
        max_pad_slip_mm=round(1000 * max(body.slip), 5),
        max_friction_fraction=round(body.max_ratio, 6),
        peak_finger_normal_n=round(body.max_normal, 5),
        mean_total_normal_n=round(mean(exposure), 5),
        pre_catch_total_n=round(mean(at_risk), 5),
        samples_before_catch=len(at_risk),
        in_band_pct=round(100 * sum(388 <= x <= 412 for x in signal) / len(signal), 3),
        adc_mae=round(mean(abs(x - 400) for x in signal), 4),
        variation=round(mean(variation([s[2] for s in t[START:END]]) for t in traces), 3),
    )


def groups(rows):
    for obj, condition, mode in product(OBJECTS, ("steady", "pull"), MODES):
        group = [r for r in rows if (r["object"], r["condition"], r["mode"]) == (obj.key, condition, mode)]
        require(len(group) == 20, "Missing placement")
        yield dict(
            source="synthetic",
            object=obj.key,
            condition=condition,
            mode=mode,
            trials=len(group),
            within_5mm=sum(r["within_5mm"] for r in group),
            caught=sum(r["caught"] for r in group),
            median_peak_drop_mm=round(median(r["max_drop_mm"] for r in group), 5),
            **{
                k: round(mean(r[k] for r in group), 5)
                for k in (
                    "peak_finger_normal_n",
                    "pre_catch_total_n",
                    "in_band_pct",
                    "adc_mae",
                    "variation",
                )
            },
        )


def sensitivity(device, placements):
    """Vary only mass and friction within each geometry, placement, condition and mode."""
    positions = [p for p in placements if p.key.endswith("-3")]
    require(len(positions) == 4, "Missing sensitivity placement")
    rows = []
    for mass, mu, pull, p, mode in product(MASSES, FRICTIONS, (False, True), positions, MODES):
        obj = replace(OBJECTS[1], mass=mass, mu=mu)
        body, traces, contacts, frames = simulate(p, obj, mode, pull)
        native_check(device, mode, traces, contacts)
        rows.append(
            dict(
                source="synthetic",
                geometry=obj.key,
                mass_kg=mass,
                mu=mu,
                condition="pull" if pull else "steady",
                placement=p.key,
                mode=mode,
                **outcome(body, traces, frames),
            )
        )
        if len(rows) % 160 == 0:
            print(len(rows), "of 800 fixed-geometry sensitivity runs", flush=True)
    return rows


def sensor_interaction(device, out, placements, trials):
    """Exploratory follow-up on the block with intermediate, uncaught threshold crossings."""
    obj = OBJECTS[1]
    nominal = {(r["scenario"], r["mode"]): r for r in trials}
    fields = (*FIELDS, *(f"observed_{d}" for d in NAMES))
    rows, summary = [], []
    with gzip_table(out / "interaction_samples.csv.gz", fields) as log:
        for ix, stress in enumerate(STRESSES):
            noise, drift, lag = stress
            for pull, mode in product((False, True), SETTINGS):
                condition = "pull" if pull else "steady"
                group = dict(
                    source="synthetic",
                    object=obj.key,
                    condition=condition,
                    mode=mode,
                    stress=ix,
                    noise_adc=noise,
                    drift_adc=drift,
                    delay_ms=lag * 20,
                )
                cell = []
                for p in placements:
                    key = f"{obj.key}-{condition}-{p.key}"
                    scenario = f"I{ix:02d}-{key}"
                    body, traces, contacts, frames = simulate(p, obj, mode, pull, stress=stress)
                    native_check(device, mode, traces, contacts)
                    result = outcome(body, traces, frames)
                    if ix == 0:
                        require(
                            all(nominal[key, mode][k] == v for k, v in result.items()),
                            "Clean replay changed",
                        )
                    cell.append(
                        dict(
                            **group,
                            scenario=scenario,
                            placement=p.key,
                            **result,
                            observed_mae=round(
                                mean(abs(s[1] - 400) for tr in traces for s in tr[START:END]), 4
                            ),
                        )
                    )
                    if ix:
                        for i, f in enumerate(frames):
                            log.writerow(
                                (
                                    "synthetic",
                                    scenario,
                                    mode,
                                    f[0],
                                    f[1],
                                    *(round(v, 6) for v in f[2:]),
                                    *(tr[i][j] for j in (0, 2, 3, 4, 1) for tr in traces),
                                )
                            )
                rows.extend(cell)
                summary.append(
                    dict(
                        **group,
                        trials=len(cell),
                        within_5mm=sum(r["within_5mm"] for r in cell),
                        caught=sum(r["caught"] for r in cell),
                        **{
                            k: round(mean(r[k] for r in cell), 5)
                            for k in (
                                "max_drop_mm",
                                "peak_finger_normal_n",
                                "adc_mae",
                                "observed_mae",
                                "variation",
                            )
                        },
                    )
                )
            print(len(rows), "of 1120 block B sensor interaction runs", flush=True)
    write_csv(out / "interaction.csv", rows)
    write_csv(out / "interaction_groups.csv", summary)


def generate(device, out):
    placements = geometries(SEED)
    trials, convergence, refined = [], [], []
    write_csv(
        out / "placements.csv",
        [
            dict(
                source="synthetic",
                placement=p.key,
                phase=p.phase,
                stiffness_n_mm=p.k,
                seed=p.seed,
                **{f"gap_{d}_mm": v for d, v in zip(NAMES, p.gaps)},
            )
            for p in placements
        ],
    )
    with gzip_table(out / "samples.csv.gz", FIELDS) as log:
        for obj, disturbed, p, mode in product(OBJECTS, (False, True), placements, MODES):
            condition = "pull" if disturbed else "steady"
            key = f"{obj.key}-{condition}-{p.key}"
            base = dict(
                source="synthetic",
                scenario=key,
                object=obj.key,
                condition=condition,
                placement=p.key,
                mode=mode,
            )
            body, traces, contacts, frames = simulate(p, obj, mode, disturbed, 40)
            native_check(device, mode, traces, contacts)
            result = outcome(body, traces, frames)
            trials.append(dict(**base, **result))
            for index, f in enumerate(frames):
                log.writerow(
                    (
                        "synthetic",
                        key,
                        mode,
                        f[0],
                        f[1],
                        *(round(v, 6) for v in f[2:]),
                        *(tr[index][j] for j in (0, 2, 3, 4) for tr in traces),
                    )
                )
            coarse = simulate(p, obj, mode, disturbed, 20)[0]
            convergence.append(
                dict(
                    **base,
                    coarse_drop_mm=round(coarse.max_drop, 5),
                    fine_drop_mm=result["max_drop_mm"],
                    difference_mm=round(abs(coarse.max_drop - body.max_drop), 6),
                    outcome_changed=int((coarse.crossed_ms is None) != (body.crossed_ms is None)),
                    catch_changed=int(coarse.caught != body.caught),
                )
            )
            if (
                abs(body.max_drop - LIMIT_MM) <= 0.5
                or abs(coarse.max_drop - body.max_drop) >= 0.1
                or convergence[-1]["outcome_changed"]
                or convergence[-1]["catch_changed"]
            ):
                fine = simulate(p, obj, mode, disturbed, 80)[0]
                refined.append(
                    dict(
                        **base,
                        nominal_drop_mm=result["max_drop_mm"],
                        quarter_drop_mm=round(fine.max_drop, 5),
                        difference_mm=round(abs(fine.max_drop - body.max_drop), 6),
                        outcome_changed=int((fine.crossed_ms is None) != (body.crossed_ms is None)),
                        catch_changed=int(fine.caught != body.caught),
                    )
                )
            if len(trials) % 40 == 0:
                print(len(trials), "of 640 paired resolution checks", flush=True)
    write_csv(out / "trials.csv", trials)
    write_csv(out / "groups.csv", list(groups(trials)))
    write_csv(out / "resolution.csv", convergence)
    write_csv(out / "refined.csv", refined)
    write_csv(out / "sensitivity.csv", sensitivity(device, placements))
    sensor_interaction(device, out, placements, trials)
    write_json(
        out / "design.json",
        dict(
            source="synthetic",
            reference=REFERENCE,
            placement_seed=SEED,
            objects=[asdict(o) for o in OBJECTS],
            gravity_m_s2=GRAVITY,
            pulse_n=PULSE_N,
            pulse_ms=PULSE_MS,
            common_hold_ms=[1400, 11400],
            step_ms=0.5,
            coarse_ms=1.0,
            sample_ms=20,
            pad_order=PADS,
            sides=SIDES,
            pad_z_m=HEIGHTS,
            palm_n_m=PALM_K,
            shear_n_m=SHEAR_K,
            shear_ns_m=SHEAR_C,
            normal_ns_m=NORMAL_C,
            threshold_mm=LIMIT_MM,
            catch_mm=CATCH_MM,
            threshold_changes=sum(r["outcome_changed"] for r in convergence),
            catch_changes=sum(r["catch_changed"] for r in convergence),
            quarter_ms_runs=len(refined),
            sweep_geometry="B",
            sweep_repetition=3,
            sweep_masses_kg=MASSES,
            sweep_friction=FRICTIONS,
            interaction_object="B",
            noise_drift_lag_ticks=STRESSES,
            max_peak_difference_mm=max(r["difference_mm"] for r in convergence),
        ),
    )
    print("PASS: 640 paired time steps, 800 sensitivity runs, 1120 interaction runs and native replay")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--sanitize", action="store_true")
    args = parser.parse_args()
    with study("mechanics", args.check, args.sanitize) as (device, out):
        generate(device, out)


if __name__ == "__main__":
    main()
