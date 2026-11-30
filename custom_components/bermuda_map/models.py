"""Immutable, HA-independent source records."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Observation:
    target_id: str
    scanner_id: str
    source_id: str
    rssi: float
    stamp: float
    age: float


@dataclass(frozen=True, slots=True)
class SourceSnapshot:
    observations: tuple[Observation, ...]
    scanner_count: int
    target_count: int


def current_position(position, *, elapsed, max_age, source_ok=True):
    """Expire a result at delivery time, including time spent in the solver queue.

    Do not mutate the worker's history; age is measured against the solve's input
    clock, not against when its possibly slow executor future completed.
    """
    if not position:
        return {}
    result = dict(position)
    if result.get("age") is not None:
        result["age"] = round(max(0.0, result["age"] + max(0.0, elapsed)), 1)
    if not source_ok or result.get("age") is not None and result["age"] > max_age:
        result.update(
            status="stale",
            x=None,
            y=None,
            area=None,
            area_id=None,
            quality="unknown",
            contributors=0,
            uncertainty=None,
            trail=[],
            modes=[],
            outside_map=None,
            tracking_state="stale",
            scanner_diagnostics=[],
            recovery_updates=0,
        )
    return result


def position_percent(position, floors, axis):
    """Map-relative coordinate; deliberately do not clamp negative or >100 values."""
    from math import isfinite

    if axis not in ("x", "y"):
        raise ValueError("Axis must be x or y")
    if position.get("status") in (
        "stale",
        "no_data",
        "unknown_floor",
        "ambiguous_floor",
    ):
        return None
    floor = next((f for f in floors if f["id"] == position.get("floor_id")), None)
    value = position.get(axis)
    dimension = floor.get("width" if axis == "x" else "height") if floor else None
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not isfinite(value)
        or isinstance(dimension, bool)
        or not isinstance(dimension, (int, float))
        or not isfinite(dimension)
        or dimension <= 0
    ):
        return None
    percent = value / dimension * 100.0
    return round(percent, 2) if isfinite(percent) else None
