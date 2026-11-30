"""Constrained grouped radio calibration with whole-point holdout validation."""

from copy import deepcopy
from math import hypot, log1p
from statistics import median

from .positioning import prediction
from .receiver_groups import receiver_weights, independent_receivers, weighted_quantile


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
    # Repeated captures at one location must never leak into the other split.
    locations = list(dict.fromkeys((s["x"], s["y"]) for s in samples))
    held_locations = set(locations[::3])
    train = [s for s in samples if (s["x"], s["y"]) not in held_locations]
    held = [s for s in samples if (s["x"], s["y"]) in held_locations]
    candidate = deepcopy(model)
    floor = next(f for f in candidate["floors"] if f["id"] == floor_id)
    target = next(t for t in candidate["targets"] if t["id"] == target_id)
    scanners = {s["id"]: s for s in candidate["scanners"] if s["floor_id"] == floor_id}
    ids = {sid for point in train for sid in point["readings"] if sid in scanners}
    if len(independent_receivers([scanners[sid] for sid in sorted(ids)])) < 3:
        raise ValueError("Calibration requires readings from three independent scanner locations/groups")
    anchor = sorted(ids)[0]
    # Fix the existing anchor offset, not an invented zero: recalibration must
    # not destroy an already valid receiver correction.
    initial_offsets = {sid: scanners[sid]["offset"] for sid in ids}
    if any(len(independent_receivers([scanners[sid] for sid in point["readings"] if sid in ids])) < 3 for point in held):
        raise ValueError("Held-out spots need three independent scanner locations/groups also seen at training spots; capture more spots with overlapping coverage")
    groups = sorted({w["material"] for w in floor["walls"]})[:6]

    def errors(points, m):
        f = next(f for f in m["floors"] if f["id"] == floor_id)
        t = next(t for t in m["targets"] if t["id"] == target_id)
        ss = {s["id"]: s for s in m["scanners"]}
        result = []
        for point in points:
            weights = receiver_weights([ss[sid] for sid in point["readings"] if sid in scanners])
            result.extend((abs(r - prediction((point["x"], point["y"]), ss[sid], f,
                m["options"], t["reference_rssi"])), weights[sid])
                for sid, r in point["readings"].items() if sid in scanners)
        return result

    # Remove large common transmitter bias analytically before local refinement.
    # The old bounded coordinate walk could exhaust its passes before reaching it.
    initial_weights = {id(point): receiver_weights([scanners[sid] for sid in point["readings"] if sid in scanners]) for point in train}
    residuals = [
        (r - prediction((p["x"], p["y"]), scanners[sid], floor,
                       candidate["options"], target["reference_rssi"]), initial_weights[id(p)][sid])
        for p in train for sid, r in p["readings"].items() if sid in scanners
    ]
    target["reference_rssi"] = max(-100, min(-30,
        target["reference_rssi"] + weighted_quantile(residuals)))

    def objective():
        weighted, total = 0.0, 0.0
        for point in train:
            weights = receiver_weights([scanners[sid] for sid in point["readings"] if sid in scanners])
            for sid, weight in weights.items():
                error = abs(point["readings"][sid] - prediction((point["x"], point["y"]),
                    scanners[sid], floor, candidate["options"], target["reference_rssi"]))
                weighted += weight * min(error * error, 24 * error)
                total += weight
        return weighted / max(1, total) + 0.02 * sum(
            (scanners[s]["offset"] - initial_offsets[s]) ** 2 for s in ids if s != anchor
        )

    params = [(target, "reference_rssi", -100, -30)] + [
        (scanners[s], "offset", -20, 20) for s in sorted(ids) if s != anchor
    ]
    for step in (4, 2, 1, 0.5, 0.25):
        for _ in range(12):
            previous_cost = objective()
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
            if previous_cost - objective() < 1e-6:
                break
    before = errors(held, model)
    after = errors(held, candidate)
    if not before or not after:
        raise ValueError("No held-out observations")

    def summary(es):
        return {
            "median_rssi_error": round(weighted_quantile(es), 2),
            "p90_rssi_error": round(
                weighted_quantile(es, .9), 2
            ),
        }

    # Validate static radio reconstruction on the SAME known floor/grid for
    # every held-out point. Live tracking intentionally withholds coordinates on
    # ambiguous signals; that policy must not make all calibration unverifiable.
    from .positioning import PositionEngine

    engine = PositionEngine()
    grid = engine.grid(floor, model["options"]["resolution"],
                       model["options"].get("outside_margin", 0))
    if not grid:
        raise ValueError("No walkable calibration grid; check floor bounds and excluded areas")

    def position_errors(m):
        f = next(f for f in m["floors"] if f["id"] == floor_id)
        t = next(t for t in m["targets"] if t["id"] == target_id)
        ss = {s["id"]: s for s in m["scanners"] if s["id"] in ids}
        predicted = {sid: [prediction(q, scanner, f, m["options"], t["reference_rssi"])
                           for q in grid] for sid, scanner in ss.items()}
        noise = max(1, m["options"]["noise"])
        errs = []
        for point in held:
            readings = [(sid, r) for sid, r in point["readings"].items() if sid in ss]
            # Robust RF-only estimate, without movement priors or true-position
            # tie breaking. Never omit a difficult held-out spot from the score.
            weights = receiver_weights([ss[sid] for sid, _ in readings])
            def cost(i):
                return sum(weights[sid] * log1p(((r-predicted[sid][i])/noise)**2 / 4)
                           for sid, r in readings)
            q = grid[min(range(len(grid)), key=cost)]
            errs.append(hypot(q[0]-point["x"], q[1]-point["y"]))
        return errs

    before_pos = position_errors(model)
    after_pos = position_errors(candidate)
    # Allow only grid quantization, not arbitrary degradation in metre accuracy.
    tolerance = model["options"]["resolution"] / 2
    rssi_gain = weighted_quantile(before) - weighted_quantile(after)
    position_gain = median(before_pos) - median(after_pos)
    if rssi_gain < 0.1:
        reason = ("No meaningful held-out signal improvement (less than 0.1 dB). "
                  "The current model may already fit, or the captures are noisy. "
                  "Add well-separated spots on both sides of walls; keep beacon height and orientation consistent.")
    elif position_gain < -tolerance:
        reason = ("Signal fit improved but held-out positions got worse beyond half a grid cell. "
                  "Check map scale, scanner locations/heights and wall losses; add spots in different rooms.")
    else:
        reason = ("Held-out signal error improved and static position error did not worsen "
                  "beyond half a grid cell. Review the errors, then Apply.")
    improved = rssi_gain >= 0.1 and position_gain >= -tolerance
    target["calibrated"] = improved
    return {
        "map": candidate,
        "improved": improved,
        "reason": reason,
        "validation": "static_same_floor_radio_grid",
        "position_tolerance_m": tolerance,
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
            weights = receiver_weights([scanners[sid] for sid in p["readings"] if sid in scanners])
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
                values.append((baseline - rssi, floors, weights[sid]))
        return values

    a, b = estimates(train), estimates(held)
    if sum(w for _, _, w in a) < 6 - 1e-9 or sum(w for _, _, w in b) < 3 - 1e-9:
        raise ValueError("Need cross-floor readings at training and held-out points")
    value = max(0, min(40, weighted_quantile([(loss / n, w) for loss, n, w in a])))
    before = weighted_quantile([(abs(loss - n * model["options"]["floor_loss"]), w) for loss, n, w in b])
    after = weighted_quantile([(abs(loss - n * value), w) for loss, n, w in b])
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
