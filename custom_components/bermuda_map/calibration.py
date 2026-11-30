"""Constrained grouped radio calibration with whole-point holdout validation."""

from copy import deepcopy
from statistics import median

from .positioning import prediction


def fit(model, samples):
    """Fit one target, fixed path exponent, reference scanner and grouped materials."""
    if len(samples) < 5:
        raise ValueError("Capture at least five distinct known points")
    target_id = samples[0]["target_id"]
    if any(s["target_id"] != target_id for s in samples):
        raise ValueError("One target per calibration session")
    floor_id = samples[0]["floor_id"]
    if any(s["floor_id"] != floor_id for s in samples):
        raise ValueError("One floor per calibration session")
    if len({(s["x"], s["y"]) for s in samples}) < 5:
        raise ValueError("Use five different locations")
    train = [s for i, s in enumerate(samples) if i % 3 != 0]
    held = [s for i, s in enumerate(samples) if i % 3 == 0]
    candidate = deepcopy(model)
    floor = next(f for f in candidate["floors"] if f["id"] == floor_id)
    target = next(t for t in candidate["targets"] if t["id"] == target_id)
    scanners = {s["id"]: s for s in candidate["scanners"] if s["floor_id"] == floor_id}
    ids = {sid for point in train for sid in point["readings"] if sid in scanners}
    if len(ids) < 3:
        raise ValueError("Calibration requires readings from three placed scanners")
    anchor = sorted(ids)[0]
    scanners[anchor]["offset"] = 0.0
    groups = sorted({w["material"] for w in floor["walls"]})[:6]

    def errors(points, m):
        f = next(f for f in m["floors"] if f["id"] == floor_id)
        t = next(t for t in m["targets"] if t["id"] == target_id)
        ss = {s["id"]: s for s in m["scanners"]}
        return [
            abs(
                r
                - prediction(
                    (p["x"], p["y"]), ss[sid], f, m["options"], t["reference_rssi"]
                )
            )
            for p in points
            for sid, r in p["readings"].items()
            if sid in scanners
        ]

    def objective():
        es = errors(train, candidate)
        return sum(min(e * e, 24 * e) for e in es) / max(1, len(es)) + 0.1 * sum(
            scanners[s]["offset"] ** 2 for s in ids if s != anchor
        )

    params = [(target, "reference_rssi", -100, -30)] + [
        (scanners[s], "offset", -20, 20) for s in sorted(ids) if s != anchor
    ]
    for step in (4, 2, 1, 0.5):
        for _ in range(3):
            for obj, key, lo, hi in params:
                original = obj[key]
                best = objective()
                choice = original
                for value in (max(lo, original - step), min(hi, original + step)):
                    obj[key] = value
                    cost = objective()
                    if cost < best:
                        best = cost
                        choice = value
                obj[key] = choice
            for group in groups:
                walls = [w for w in floor["walls"] if w["material"] == group]
                originals = [w["loss"] for w in walls]
                base = median(originals)
                best = objective()
                choice = None
                for value in (max(0, base - step), min(30, base + step)):
                    for wall in walls:
                        wall["loss"] = value
                    cost = objective()
                    if cost < best:
                        best = cost
                        choice = value
                for wall, value in zip(walls, originals):
                    wall["loss"] = value if choice is None else choice
    before = errors(held, model)
    after = errors(held, candidate)
    if not before or not after:
        raise ValueError("No held-out observations")

    def summary(es):
        return {
            "median_rssi_error": round(median(es), 2),
            "p90_rssi_error": round(
                sorted(es)[min(len(es) - 1, int(0.9 * len(es)))], 2
            ),
        }

    # Also compare reconstructed held-out position error using a small grid.
    from math import hypot
    from threading import Event

    from .models import Observation, SourceSnapshot
    from .positioning import PositionEngine

    def position_errors(m):
        errs = []
        for p in held:
            observations = tuple(
                Observation(target_id, sid, sid, r, 100, 0)
                for sid, r in p["readings"].items()
            )
            result = (
                PositionEngine()
                .solve(m, SourceSnapshot(observations, len(scanners), 1), 100, Event())
                .get(target_id)
            )
            if result and result["x"] is not None:
                errs.append(hypot(result["x"] - p["x"], result["y"] - p["y"]))
        return errs

    before_pos = position_errors(model)
    after_pos = position_errors(candidate)
    improved = (
        median(after) < median(before)
        and bool(after_pos)
        and bool(before_pos)
        and median(after_pos) <= median(before_pos)
    )
    target["calibrated"] = improved
    return {
        "map": candidate,
        "improved": improved,
        "reference_scanner": anchor,
        "train_points": len(train),
        "holdout_points": len(held),
        "before": {
            **summary(before),
            "median_position_error": round(median(before_pos), 2)
            if before_pos
            else None,
        },
        "after": {
            **summary(after),
            "median_position_error": round(median(after_pos), 2) if after_pos else None,
        },
    }


def fit_floor_model(model, samples):
    """Estimate one shared slab-loss parameter; keep calibrated beacon/receiver offsets fixed."""
    if len(samples) < 5 or len({(p["x"], p["y"]) for p in samples}) < 5:
        raise ValueError("Capture at least five different points")
    target = next(t for t in model["targets"] if t["id"] == samples[0]["target_id"])
    if not target["calibrated"]:
        raise ValueError("Apply ordinary beacon/scanner calibration first")
    ordered = sorted(model["floors"], key=lambda f: f["elevation"])
    index = {f["id"]: i for i, f in enumerate(ordered)}
    source_floor = next(f for f in ordered if f["id"] == samples[0]["floor_id"])
    floor = {**source_floor, "_index": index[source_floor["id"]]}
    scanners = {
        s["id"]: {
            **s,
            "_floor_index": index[s["floor_id"]],
            "_elevation": next(
                f["elevation"] for f in ordered if f["id"] == s["floor_id"]
            ),
        }
        for s in model["scanners"]
    }
    train = [p for i, p in enumerate(samples) if i % 3 != 0]
    held = [p for i, p in enumerate(samples) if i % 3 == 0]

    def estimates(points):
        values = []
        for p in points:
            for sid, rssi in p["readings"].items():
                scanner = scanners.get(sid)
                if not scanner:
                    continue
                floors = abs(scanner["_floor_index"] - floor["_index"])
                if not floors:
                    continue
                baseline = prediction(
                    (p["x"], p["y"]),
                    scanner,
                    floor,
                    {**model["options"], "floor_loss": 0},
                    target["reference_rssi"],
                )
                values.append((baseline - rssi, floors))
        return values

    a, b = estimates(train), estimates(held)
    if len(a) < 6 or len(b) < 3:
        raise ValueError("Need cross-floor readings at training and held-out points")
    value = max(0, min(40, median(loss / n for loss, n in a)))
    before = median(abs(loss - n * model["options"]["floor_loss"]) for loss, n in b)
    after = median(abs(loss - n * value) for loss, n in b)
    improved = after <= before and after < 8
    candidate = deepcopy(model)
    candidate["options"]["floor_loss"] = round(value, 2)
    candidate["options"]["floor_loss_calibrated"] = improved
    return {
        "map": candidate,
        "improved": improved,
        "kind": "floor_loss",
        "train_points": len(train),
        "holdout_points": len(held),
        "before": {"median_rssi_error": round(before, 2)},
        "after": {"median_rssi_error": round(after, 2)},
        "floor_loss": round(value, 2),
    }
