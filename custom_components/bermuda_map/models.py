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
        )
    return result
