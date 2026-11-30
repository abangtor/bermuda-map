"""Small 2D radio/movement geometry; openings replace wall crossings."""


def inside(p, polygon):
    x, y = p
    hit = False
    for a, b in zip(polygon, polygon[1:] + polygon[:1]):
        if (a[1] > y) != (b[1] > y) and x < (b[0] - a[0]) * (y - a[1]) / (
            b[1] - a[1]
        ) + a[0]:
            hit = not hit
    return hit


def cross(a, b):
    return a[0] * b[1] - a[1] * b[0]


def sub(a, b):
    return (a[0] - b[0], a[1] - b[1])


def intersect(a, b, c, d):
    """Return ray and wall fractions, treating wall end as half-open."""
    r = sub(b, a)
    s = sub(d, c)
    den = cross(r, s)
    if abs(den) < 1e-9:
        return None
    t = cross(sub(c, a), s) / den
    u = cross(sub(c, a), r) / den
    if 1e-7 < t < 1 - 1e-7 and -1e-9 <= u < 1 - 1e-9:
        return t, max(0, u)
    return None


def crossing(a, b, walls, *, movement=False):
    loss = 0.0
    seen = []
    for wall in walls:
        for i, (c, d) in enumerate(zip(wall["points"], wall["points"][1:])):
            if max(a[0], b[0]) < min(c[0], d[0]) or min(a[0], b[0]) > max(c[0], d[0]):
                continue
            if max(a[1], b[1]) < min(c[1], d[1]) or min(a[1], b[1]) > max(c[1], d[1]):
                continue
            hit = intersect(a, b, c, d)
            if hit is None:
                continue
            t, u = hit
            if any(abs(t - old) < 1e-7 for old in seen):
                continue
            seen.append(t)
            op = next(
                (
                    o
                    for o in wall.get("openings", [])
                    if o["segment"] == i and o["start"] <= u <= o["end"]
                ),
                None,
            )
            if movement:
                if op is None or not op["passable"]:
                    return True
            else:
                loss += op["loss"] if op else wall["loss"]
    return False if movement else loss


def search_bounds(floor, margin_percent=0):
    """Search frame expands the map, never changes its percent-coordinate origin."""
    margin = margin_percent / 100.0
    return (
        -floor["width"] * margin,
        -floor["height"] * margin,
        floor["width"] * (1 + margin),
        floor["height"] * (1 + margin),
    )


def walkable(p, floor, *, allow_outside=False):
    outside = not (0 <= p[0] <= floor["width"] and 0 <= p[1] <= floor["height"])
    allowed = (
        (allow_outside and outside)
        or not floor["walkable"]
        or any(inside(p, poly) for poly in floor["walkable"])
    )
    return allowed and not any(inside(p, poly) for poly in floor["excluded"])


def spread(scanners):
    """True when at least three scanner positions provide non-collinear geometry."""
    if len(scanners) < 3:
        return False
    a = scanners[0]
    return any(
        abs(
            cross(
                sub((b["x"], b["y"]), (a["x"], a["y"])),
                sub((c["x"], c["y"]), (a["x"], a["y"])),
            )
        )
        > 1
        for b in scanners[1:]
        for c in scanners[2:]
    )
