"""Strict bounded map validation, independent of HA and imported user paths."""

import re
from copy import deepcopy
from math import ceil, isfinite

from .const import DEFAULT_OPTIONS
from .geometry import search_bounds


def number(value, minimum=-10000, maximum=10000):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("Expected a number")
    if not isfinite(value) or not minimum <= value <= maximum:
        raise ValueError(f"Number must be finite and between {minimum} and {maximum}")
    return float(value)


def text(value, limit=160):
    if not isinstance(value, str) or len(value) > limit:
        raise ValueError("Invalid or excessively long text")
    return value


def integer(value, minimum, maximum):
    value = number(value, minimum, maximum)
    if not value.is_integer():
        raise ValueError("Expected a whole number")
    return int(value)


def boolean(value):
    if not isinstance(value, bool):
        raise ValueError("Expected true/false")
    return value


def ident(value):
    value = text(value)
    if not value or not re.fullmatch(r"[A-Za-z0-9_.:-]+", value):
        raise ValueError("Invalid identifier")
    return value


def points(values, minimum=2, maximum=256):
    if not isinstance(values, list) or not minimum <= len(values) <= maximum:
        raise ValueError("Invalid point count")
    return (
        [
            [number(v[0]), number(v[1])]
            for v in values
            if isinstance(v, list) and len(v) == 2
        ]
        if all(isinstance(v, list) and len(v) == 2 for v in values)
        else _bad()
    )


def _bad():
    raise ValueError("Invalid coordinates")


def options(data):
    if not isinstance(data, dict) or set(data) - set(DEFAULT_OPTIONS):
        raise ValueError("Unknown option")
    result = dict(DEFAULT_OPTIONS)
    bounds = {
        "max_age": (2, 120),
        "interval": (1, 30),
        "entity_interval": (2, 300),
        "resolution": (0.25, 2),
        "outside_margin": (0, 100),
        "beacon_height": (0, 5),
        "path_loss": (1, 6),
        "reference_rssi": (-110, -20),
        "noise": (2, 20),
        "max_speed": (0.1, 10),
        "tracking_memory": (0.5, 10),
        "reacquire_updates": (2, 8),
        "trail_length": (0, 300),
        "floor_loss": (0, 40),
    }
    for key, value in data.items():
        if key in (
            "allow_viewers",
            "floor_loss_calibrated",
            "show_sidebar",
            "show_editor_sidebar",
        ):
            if not isinstance(value, bool):
                raise ValueError(f"{key} must be true/false")
            result[key] = value
        else:
            result[key] = number(value, *bounds[key])
    result["reacquire_updates"] = integer(result["reacquire_updates"], 2, 8)
    result["trail_length"] = integer(result["trail_length"], 0, 300)
    return result


def empty_map():
    return {
        "schema_version": 1,
        "revision": 0,
        "name": "Home",
        "floors": [
            {
                "id": "ground",
                "name": "Ground floor",
                "width": 20.0,
                "height": 15.0,
                "elevation": 0.0,
                "background": None,
                "rooms": [],
                "walls": [],
                "walkable": [],
                "excluded": [],
                "ha_floor_id": "",
            }
        ],
        "scanners": [],
        "targets": [],
        "options": dict(DEFAULT_OPTIONS),
    }


def validate_map(data):
    if not isinstance(data, dict) or data.get("schema_version") != 1:
        raise ValueError("Expected map schema_version 1")
    floors = data.get("floors", [])
    if not isinstance(floors, list) or not 1 <= len(floors) <= 8:
        raise ValueError("Use 1–8 floors")
    result = {
        "schema_version": 1,
        "revision": integer(data.get("revision", 0), 0, 1e9),
        "name": text(data.get("name", "Home")),
        "options": options(data.get("options", {})),
        "floors": [],
        "scanners": [],
        "targets": [],
    }
    ids = set()
    segments = 0
    for floor in floors:
        fid = ident(floor["id"])
        if fid in ids:
            raise ValueError("Duplicate floor ID")
        ids.add(fid)
        width = number(floor.get("width", 20), 1, 200)
        height = number(floor.get("height", 15), 1, 200)
        resolution = result["options"]["resolution"]
        x0, y0, x1, y1 = search_bounds(
            {"width": width, "height": height}, result["options"]["outside_margin"]
        )
        if ceil((x1 - x0) / resolution) * ceil((y1 - y0) / resolution) > 20000:
            raise ValueError(
                "Search exceeds 20,000 grid cells; increase resolution or reduce dimensions/outside margin"
            )
        out = {
            "id": fid,
            "name": text(floor.get("name", fid)),
            "width": width,
            "height": height,
            "elevation": number(floor.get("elevation", 0), -100, 1000),
            "ha_floor_id": text(floor.get("ha_floor_id", "")),
            "background": None,
            "rooms": [],
            "walls": [],
            "walkable": [],
            "excluded": [],
        }
        bg = floor.get("background")
        if bg is not None:
            out["background"] = {
                "asset_id": ident(bg["asset_id"]),
                "x": number(bg.get("x", 0)),
                "y": number(bg.get("y", 0)),
                "width": number(bg["width"], 0.01, 1000),
                "height": number(bg["height"], 0.01, 1000),
                "opacity": number(bg.get("opacity", 0.5), 0, 1),
            }
        for field in ("walkable", "excluded"):
            vals = floor.get(field, [])
            if not isinstance(vals, list) or len(vals) > 128:
                raise ValueError("Too many polygons")
            out[field] = [points(p, 3) for p in vals]
        rooms = floor.get("rooms", [])
        if not isinstance(rooms, list) or len(rooms) > 128:
            raise ValueError("Too many rooms")
        roomids = set()
        for room in rooms:
            rid = ident(room["id"])
            if rid in roomids:
                raise ValueError("Duplicate room ID")
            roomids.add(rid)
            out["rooms"].append(
                {
                    "id": rid,
                    "name": text(room.get("name", rid)),
                    "area_id": text(room.get("area_id", "")),
                    "points": points(room["points"], 3),
                }
            )
        walls = floor.get("walls", [])
        if not isinstance(walls, list) or len(walls) > 2000:
            raise ValueError("Too many walls")
        wallids = set()
        for wall in walls:
            wid = ident(wall["id"])
            if wid in wallids:
                raise ValueError("Duplicate wall ID")
            wallids.add(wid)
            ps = points(wall["points"])
            segments += len(ps) - 1
            openings = []
            for op in wall.get("openings", []):
                if len(openings) >= 32:
                    raise ValueError("Too many openings")
                seg = integer(op["segment"], 0, len(ps) - 2)
                start = number(op["start"], 0, 1)
                end = number(op["end"], 0, 1)
                if start >= end:
                    raise ValueError("Opening start must precede end")
                if not isinstance(op.get("passable", op.get("kind") != "window"), bool):
                    raise ValueError("Invalid opening")
                for flag in ("hinge_flipped", "swing_flipped"):
                    if not isinstance(op.get(flag, False), bool):
                        raise ValueError("Door orientation must be boolean")
                kind = op.get("kind", "door" if op.get("passable", True) else "window")
                if kind not in ("door", "window", "opening"):
                    raise ValueError("Unknown opening type")
                if any(o["segment"] == seg and start < o["end"] - 1e-9 and end > o["start"] + 1e-9 for o in openings):
                    raise ValueError("Wall openings must not overlap")
                openings.append(
                    {
                        "kind": kind,
                        "segment": seg,
                        "start": start,
                        "end": end,
                        "loss": number(op.get("loss", 2 if kind == "window" else 0), 0, 60),
                        "passable": op.get("passable", kind != "window"),
                        "hinge_flipped": op.get("hinge_flipped", False),
                        "swing_flipped": op.get("swing_flipped", False),
                    }
                )
            out["walls"].append(
                {
                    "id": wid,
                    "points": ps,
                    "material": text(wall.get("material", "custom")),
                    "loss": number(wall.get("loss", 4), 0, 60),
                    "thickness": number(wall.get("thickness", 0.15), 0, 5),
                    "openings": openings,
                }
            )
        result["floors"].append(out)
    if segments > 2000:
        raise ValueError("Maximum 2,000 wall segments")
    for field, limit in (("scanners", 64), ("targets", 32)):
        vals = data.get(field, [])
        if not isinstance(vals, list) or len(vals) > limit:
            raise ValueError(f"Too many {field}")
        seen = set()
        for item in vals:
            iid = text(item["id"])
            if not iid or iid in seen:
                raise ValueError(f"Duplicate/empty {field} ID")
            seen.add(iid)
            fid = item.get("floor_id")
            if fid is not None and fid not in ids:
                raise ValueError("Unknown floor")
            common = {"id": iid, "name": text(item.get("name", iid)), "floor_id": fid}
            if field == "scanners":
                if fid is None:
                    raise ValueError("Assign a floor to each placed scanner")
                floor = next(f for f in result["floors"] if f["id"] == fid)
                common.update(
                    x=number(item["x"], 0, floor["width"]),
                    y=number(item["y"], 0, floor["height"]),
                    z=number(item.get("z", 1.2), 0, 10),
                    offset=number(item.get("offset", 0), -30, 30),
                    group=text(item.get("group", ""), 80).strip(),
                )
            else:
                if fid is None and not result["options"]["floor_loss_calibrated"]:
                    raise ValueError(
                        "Calibrate floor loss before enabling automatic floor selection"
                    )
                color = item.get("color", "#ffb74d")
                if not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
                    raise ValueError("Use a hex color")
                common.update(
                    color=color,
                    reference_rssi=number(
                        item.get("reference_rssi", result["options"]["reference_rssi"]),
                        -110,
                        -20,
                    ),
                    calibrated=boolean(item.get("calibrated", False)),
                )
            result[field].append(common)
    group_floors = {}
    for scanner in result["scanners"]:
        group = scanner["group"]
        if group and group_floors.setdefault(group, scanner["floor_id"]) != scanner["floor_id"]:
            raise ValueError("Scanner groups must stay on one floor")
    return deepcopy(result)
