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
