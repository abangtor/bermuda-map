"""Correlated receivers share one evidence budget, without moving their coordinates."""


def group_key(scanner):
    # Tuple tags prevent collisions between user group names and scanner IDs.
    return (scanner["floor_id"], "group", scanner["group"]) if scanner.get("group") else (scanner["floor_id"], "scanner", scanner["id"])


def receiver_weights(scanners, reliability=None):
    """Cap a group's total at its freshest member; stale members cannot add evidence."""
    reliability = reliability or {s["id"]: 1.0 for s in scanners}
    groups = {}
    for scanner in scanners:
        groups.setdefault(group_key(scanner), []).append(scanner["id"])
    weights = {}
    for ids in groups.values():
        total = sum(reliability.get(sid, 0) for sid in ids)
        budget = max(reliability.get(sid, 0) for sid in ids)
        weights.update({sid: reliability.get(sid, 0) * budget / total if total else 0 for sid in ids})
    return weights


def independent_receivers(scanners, reliability=None, minimum=0):
    """One actual receiver per group for geometry checks, not an invented centroid."""
    reliability = reliability or {s["id"]: 1.0 for s in scanners}
    groups = {}
    for scanner in scanners:
        if reliability.get(scanner["id"], 0) < minimum:
            continue
        key = group_key(scanner)
        current = groups.get(key)
        if current is None or reliability.get(scanner["id"], 0) > reliability.get(current["id"], 0):
            groups[key] = scanner
    return list(groups.values())


def weighted_quantile(values, fraction=.5):
    """Values are (error, weight); duplicating a grouped receiver adds no mass."""
    ordered = sorted(values)
    threshold = sum(weight for _, weight in ordered) * fraction
    cumulative = 0.0
    for value, weight in ordered:
        cumulative += weight
        if cumulative >= threshold:
            return value
    return ordered[-1][0]
