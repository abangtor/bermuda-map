"""Count-only diagnostics; no names, addresses, floor plans or locations."""


async def async_get_config_entry_diagnostics(hass, entry):
    runtime = entry.runtime_data
    return {
        "bermuda_version": runtime.source_version,
        "source_ok": runtime.source_ok,
        "scanner_count": runtime.latest.scanner_count,
        "target_count": len(runtime.model["targets"]),
        "fresh_observation_count": len(runtime.latest.observations),
        "map_revision": runtime.model["revision"],
        "floor_count": len(runtime.model["floors"]),
        "tracked_result_count": len(runtime.positions),
        "solver_cache_bytes": runtime.engine.cache_bytes,
    }
