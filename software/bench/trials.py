"""Prospective blocked design and trial-level analysis. Empty slots have no outcome."""

from collections import Counter
import csv
from itertools import product
import json
import math
import random
import re
from statistics import mean

from bench.capture import DIGITS
from bench.files import digest, inside, integer, label, need, number, read, save, write_json

SEED = 40217
OBJECTS = tuple(f"TEST-{n:02d}" for n in range(1, 5))
CONDITIONS = ("steady", "pull")
METHODS = ("M0", "M1", "FEEDBACK")
SLOTS = ("slot_id", "block", "repeat", "object_id", "condition", "controller")
CATALOG = ("object_id", "specimen_id", "mass_g", "width_mm", "height_mm", "surface", "held_out")
PREDICTIONS = ("slot_id", "model_commit", "predicted_peak_mm", "predicted_within_limit")
IDENTITY = ("hardware_revision", "firmware_commit", "config_id", "calibration_id")
ATTEMPTS = (
    "trial_id",
    "slot_id",
    "replacement_for",
    "operator",
    "session",
    *IDENTITY,
    "object_id",
    "condition",
    "controller",
    "unsupported_ms",
    "dropped",
    "max_drop_mm",
    "excess_deformation",
    "fault_code",
    "invalid_reason",
    "telemetry",
    "telemetry_sha256",
    "video",
    "video_sha256",
)
TELEMETRY = (
    "trial_id",
    "elapsed_ms",
    *(f"adc_{d}" for d in DIGITS),
    *(f"filtered_{d}" for d in DIGITS),
    "command_rotation",
    *(f"command_{d}" for d in DIGITS),
    "state",
    "fault_code",
)
INVALID = ("video_missing", "telemetry_missing", "sync_failure", "fixture_error", "disturbance_error")
STATES = frozenset(("OPEN", "APPROACH", "CONTACT", "HOLD", "RELEASE", "FAULT"))
CONFIG = dict(
    source="pending",
    hardware_revision="",
    firmware_commit="",
    config_id="",
    calibration_id="",
    feedback_mode="",
    limit_mm=None,
    hold_ms=10000,
    seed=SEED,
    methods=list(METHODS),
    pilot_signoff="",
    protocol_id="",
    predictions_included=False,
)


def schedule(methods=METHODS):
    methods = tuple(methods)
    need(methods in (METHODS, METHODS[:2]), "Unexpected design")
    rng = random.Random(SEED)
    rows = []
    for rep in range(1, 6):
        blocks = list(product(OBJECTS, CONDITIONS))
        rng.shuffle(blocks)
        for j, (obj, condition) in enumerate(blocks, 1):
            order = list(methods)
            rng.shuffle(order)
            for mode in order:
                rows.append(
                    dict(
                        slot_id=f"S{len(rows) + 1:03d}",
                        block=str(8 * (rep - 1) + j),
                        repeat=str(rep),
                        object_id=obj,
                        condition=condition,
                        controller=mode,
                    )
                )
    return rows


FORM = """# Pending protocol

Complete this sheet after the development pilot and before assigning held-out trials.
Replace the pending heading and all prompts with the approved procedure.

## Instruments and eligibility

Record the pilot decision, hardware and firmware identifiers, calibration files,
measured actuator limits, guards, release test, disconnect check and stop criteria.

## Objects and placement

Identify held-out specimens, geometry, surface, friction estimate and uncertainty.
Specify the jig, alignment marks, initial hand pose and support removal procedure.

## Measurement

Define video scale, coordinate axis, synchronization event, time zero, uncertainty,
tracking method, occlusion rule and the common travel limit for comparisons.

## Disturbance and outcomes

Specify the pull profile, direction, timing, force measurement and tolerances.
Define the deformation rule, terminal events, invalid reasons and replacement timing.

## Prospective predictions

Identify the model revision and input measurements. Define a common observation window
and censoring rule. State explicitly if no prospective forecasts will be used.

## Review and release

Record the reviewer, decision date, versioned archive and any prospective amendments.
"""


def plan(dest, reduced=False):
    methods = METHODS[:2] if reduced else METHODS
    dest.mkdir(parents=True, exist_ok=False)
    save(dest / "schedule.csv", schedule(methods))
    save(dest / "attempts.csv", [], ATTEMPTS)
    save(dest / "predictions.csv", [], PREDICTIONS)
    save(dest / "objects.csv", [dict(object_id=o) for o in OBJECTS], CATALOG)
    save(dest / "telemetry-header.csv", [], TELEMETRY)
    write_json(dest / "protocol.json", dict(CONFIG, methods=list(methods)))
    (dest / "protocol.md").write_text(FORM, encoding="utf-8")


def commit(value):
    need(re.fullmatch(r"[0-9a-f]{40}", value), "Supply the full software commit")


def inputs(root):
    config = json.loads((root / "protocol.json").read_text(encoding="utf-8"))
    need(
        config.keys() == CONFIG.keys() and config["source"] in ("bench_input", "synthetic"),
        "Pending protocol",
    )
    need(
        config["seed"] == SEED
        and config["hold_ms"] == 10000
        and type(config["predictions_included"]) is bool,
        "Changed protocol constants",
    )
    for name in (*IDENTITY, "pilot_signoff", "protocol_id"):
        label(config[name])
    commit(config["firmware_commit"])
    number(config["limit_mm"], 0.001)
    if "FEEDBACK" in config["methods"]:
        need(config["feedback_mode"] in ("M2", "M2R", "M2P"), "Identify one feedback implementation")
    else:
        need(config["feedback_mode"] == "", "Unexpected feedback in two-method study")
    sop = (root / "protocol.md").read_text(encoding="utf-8").strip()
    need(sop and "Pending protocol" not in sop, "Define measurement and exclusion rules before freeze")
    slots = read(root / "schedule.csv", SLOTS)
    need(slots == schedule(config["methods"]), "Plan differs from blocked schedule")
    catalog = read(root / "objects.csv", CATALOG)
    need([r["object_id"] for r in catalog] == list(OBJECTS), "Incomplete catalog")
    need(len({label(r["specimen_id"]) for r in catalog}) == 4, "Repeated specimen")
    for r in catalog:
        need(r["held_out"] == "1" and r["surface"].strip(), "Held-out specimen description required")
        for k in ("mass_g", "width_mm", "height_mm"):
            number(r[k], 0.001)
    forecast = read(root / "predictions.csv", PREDICTIONS)
    if config["predictions_included"]:
        need([r["slot_id"] for r in forecast] == [s["slot_id"] for s in slots], "Missing forecasts")
        for r in forecast:
            commit(r["model_commit"])
            expected = int(number(r["predicted_peak_mm"]) <= float(config["limit_mm"]))
            need(integer(r["predicted_within_limit"], 0, 1) == expected, "Inconsistent prediction")
    else:
        need(not forecast, "Unexpected forecasts")
    seal = {
        name: digest(root / name)
        for name in ("protocol.json", "protocol.md", "schedule.csv", "objects.csv", "predictions.csv")
    }
    return config, slots, {r["slot_id"]: r for r in forecast}, seal


def freeze(root):
    need(not read(root / "attempts.csv", ATTEMPTS), "Attempts already recorded")
    *_, seal = inputs(root)
    write_json(root / "freeze.json", seal)


def wilson(successes, n):
    need(0 <= successes <= n, "Invalid binomial counts")
    if n == 0:
        return None, None
    z = 1.959963984540054
    p = successes / n
    center = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return round(max(0.0, center - half), 6), round(min(1.0, center + half), 6)


def evidence(root, row, used, valid):
    files = {}
    for field in ("telemetry", "video"):
        name, sha = row[field], row[field + "_sha256"]
        if not name:
            need(not valid and not sha, "Missing recording or checksum")
            continue
        path = inside(root, name)
        need(path.is_file() and path.stat().st_size and digest(path) == sha, "Changed or empty evidence")
        need(sha not in used, "Duplicate recording")
        used.add(sha)
        files[field] = path
    if not valid:
        for field in ("telemetry", "video"):
            need(row["invalid_reason"] != field + "_missing" or field not in files, "Recording is present")
        if "telemetry" in files:
            # A malformed suffix must never erase a fault in an earlier, readable frame.
            try:
                partial = read(files["telemetry"], TELEMETRY)
            except (ValueError, csv.Error) as exc:
                raise ValueError("Damaged telemetry requires manual review before exclusion") from exc
            need(all(r["trial_id"] == row["trial_id"] for r in partial), "Mismatched telemetry")
            need(all(r["state"] in STATES for r in partial), "Unknown telemetry state")
            need(
                all(r["fault_code"] == "NONE" and r["state"] != "FAULT" for r in partial),
                "A recorded fault cannot be excluded",
            )
        return {}
    raw = read(files["telemetry"], TELEMETRY)
    need(raw, "No telemetry")
    duration = integer(row["unsupported_ms"])
    last, last_scored, fault, peak = None, None, "NONE", 0
    for frame in raw:
        need(frame["trial_id"] == row["trial_id"], "Mismatched telemetry")
        t = integer(frame["elapsed_ms"])
        need(t == 0 if last is None else 0 < t - last <= 25, "Missing telemetry or clock reset")
        last = t
        state, code = frame["state"], label(frame["fault_code"])
        need(state in STATES, "Unknown telemetry state")
        need((state == "FAULT") == (code != "NONE"), "Inconsistent state and fault code")
        in_window = t <= duration
        if in_window:
            need(state in ("HOLD", "FAULT"), "Expected HOLD or a terminal fault during the trial")
            need(fault == "NONE" or fault == code, "First fault must remain latched")
            last_scored, fault = t, code
        for d in DIGITS:
            adc = integer(frame["adc_" + d], 0, 1023)
            if in_window:
                peak = max(peak, adc)
            integer(frame["filtered_" + d], -1, 1023)
        for d in ("rotation", *DIGITS):
            integer(frame["command_" + d], 0, 1000)
    need(last_scored is not None and last_scored + 25 >= duration, "Telemetry does not cover unsupported time")
    need(fault == row["fault_code"], "Fault mismatch")
    return dict(peak_adc=peak)


def score(row, limit):
    duration = integer(row["unsupported_ms"])
    drop = integer(row["dropped"], 0, 1)
    deformation = integer(row["excess_deformation"], 0, 1)
    fault = label(row["fault_code"]) != "NONE"
    displacement = number(row["max_drop_mm"])
    within = displacement <= limit
    passed = duration >= 10000 and within and not (drop or deformation or fault)
    return dict(
        success=int(passed),
        within_limit=int(within),
        peak_mm=displacement,
        early=int(duration < 10000),
        dropped=drop,
        deformation=deformation,
        fault=int(fault),
    )


def audit(root):
    config, plans, predictions, seal = inputs(root)
    need(seal == json.loads((root / "freeze.json").read_text(encoding="utf-8")), "Frozen inputs changed")
    slots = {s["slot_id"]: s for s in plans}
    seen, used, latest, completed, invalid = set(), set(), {}, {}, Counter()
    for row in read(root / "attempts.csv", ATTEMPTS):
        tid, slot = label(row["trial_id"]), row["slot_id"]
        need(tid not in seen and slot in slots, "Duplicate trial or unknown slot")
        seen.add(tid)
        need(slot not in completed, "Valid outcomes cannot be replaced")
        need(row["replacement_for"] == latest.get(slot, ""), "Broken replacement link")
        if slot not in latest:
            need(slot == plans[len(latest)]["slot_id"], "Out-of-order first attempt")
        latest[slot] = tid
        need(
            all(row[k] == slots[slot][k] for k in ("object_id", "controller", "condition")),
            "Wrong condition",
        )
        need(all(row[k] == config[k] for k in IDENTITY), "Configuration mismatch")
        label(row["session"])
        label(row["operator"])
        reason = row["invalid_reason"]
        detail = evidence(root, row, used, not reason)
        if reason:
            need(reason in INVALID, "Invalid exclusion reason")
            need(
                row["fault_code"] in ("", "NONE")
                and row["dropped"] in ("", "0")
                and row["excess_deformation"] in ("", "0"),
                "Cannot exclude a known failure",
            )
            need(
                not row["max_drop_mm"] or number(row["max_drop_mm"]) <= float(config["limit_mm"]),
                "Cannot exclude an observed limit crossing",
            )
            invalid[slot] += 1
            continue
        scores = score(row, float(config["limit_mm"]))
        if predictions:
            prediction = predictions[slot]
            detail.update(
                predicted_mm=float(prediction["predicted_peak_mm"]),
                residual_mm=round(scores["peak_mm"] - float(prediction["predicted_peak_mm"]), 6),
                agreement=int(scores["within_limit"] == int(prediction["predicted_within_limit"])),
            )
        completed[slot] = dict(**scores, **detail)
    results = []
    for s in plans:
        slot = s["slot_id"]
        state = "valid" if slot in completed else "invalid" if slot in latest else "missing"
        results.append(
            dict(
                source=config["source"],
                **s,
                latest=latest.get(slot, ""),
                status=state,
                invalid_attempts=invalid[slot],
                **completed.get(slot, {}),
            )
        )
    groups = []
    for obj, condition, method in product(OBJECTS, CONDITIONS, config["methods"]):
        cell = [
            r
            for r in results
            if (r["object_id"], r["condition"], r["controller"]) == (obj, condition, method)
        ]
        valid = [r for r in cell if r["status"] == "valid"]
        n = len(valid)
        successes = sum(r["success"] for r in valid)
        lo, hi = wilson(successes, n)
        groups.append(
            dict(
                source=config["source"],
                object_id=obj,
                condition=condition,
                controller=method,
                planned=len(cell),
                valid=n,
                missing=sum(r["status"] == "missing" for r in cell),
                pending_replacement=sum(r["status"] == "invalid" for r in cell),
                invalid_attempts=sum(r["invalid_attempts"] for r in cell),
                successes=successes if n else None,
                proportion=round(successes / n, 6) if n else None,
                wilson_lower=lo,
                wilson_upper=hi,
                peak_mae_mm=round(mean(abs(r["residual_mm"]) for r in valid), 6)
                if n and predictions
                else None,
                threshold_agreement=mean(r["agreement"] for r in valid) if n and predictions else None,
            )
        )
    return results, groups


def tabulate(root, out):
    slots, groups = audit(root)
    out.mkdir(parents=True, exist_ok=False)
    fields = list(dict.fromkeys(k for row in slots for k in row))
    save(out / "slots.csv", slots, fields)
    save(out / "groups.csv", groups)
    write_json(
        out / "audit.json",
        dict(
            source=slots[0]["source"],
            planned=len(slots),
            valid=sum(g["valid"] for g in groups),
            invalid_attempts=sum(g["invalid_attempts"] for g in groups),
            freeze_sha256=digest(root / "freeze.json"),
            attempts_sha256=digest(root / "attempts.csv"),
        ),
    )
