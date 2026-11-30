"""Read-only Bermuda 0.8.x adapter. No HA imports, mutation or entity reads."""

from collections.abc import Mapping
from math import isfinite

from .models import Observation, SourceSnapshot


class UnsupportedSource(ValueError):
    """The inspected source contract is unavailable."""


def validate_source(coordinator):
    """Fail closed instead of assuming that changed internals are compatible."""
    if not isinstance(getattr(coordinator, "devices", None), Mapping):
        raise UnsupportedSource("Bermuda coordinator.devices is not a mapping")
    if not callable(getattr(coordinator, "async_add_listener", None)):
        raise UnsupportedSource("Bermuda coordinator listener interface is unavailable")


def snapshot(
    coordinator,
    *,
    now: float,
    max_age: float = 15.0,
    targets: frozenset[str] | None = None,
) -> SourceSnapshot:
    """Copy latest fresh RSSI per logical target/scanner, not every raw packet."""
    validate_source(coordinator)
    latest: dict[tuple[str, str], Observation] = {}
    scanners = 0
    target_count = 0
    for key, device in tuple(coordinator.devices.items()):
        if getattr(device, "is_scanner", False):
            scanners += 1
            continue
        target = str(getattr(device, "unique_id", None) or key)
        if targets is not None and target not in targets:
            continue
        target_count += 1
        adverts = getattr(device, "adverts", None)
        if not isinstance(adverts, Mapping):
            raise UnsupportedSource("Bermuda device.adverts is not a mapping")
        for advert in tuple(adverts.values()):
            scanner = getattr(advert, "scanner_address", None)
            source = getattr(advert, "device_address", None)
            try:
                rssi = float(advert.rssi)
                stamp = float(advert.stamp)
            except (AttributeError, TypeError, ValueError):
                continue
            if not scanner or not source or not isfinite(rssi) or not isfinite(stamp):
                continue
            if rssi <= -127 or rssi >= 0 or stamp <= 0 or stamp > now + 1.0:
                continue
            age = max(0.0, now - stamp)
            if age > max_age:
                continue
            obs = Observation(target, str(scanner), str(source), rssi, stamp, age)
            pair = (target, str(scanner))
            if pair not in latest or latest[pair].stamp < stamp:
                latest[pair] = obs
    return SourceSnapshot(
        tuple(sorted(latest.values(), key=lambda o: (o.target_id, o.scanner_id))),
        scanners,
        target_count,
    )
