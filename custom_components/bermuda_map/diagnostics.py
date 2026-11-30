"""Count-only diagnostics: no household names, MACs, floor plans or raw packets."""
from homeassistant.core import HomeAssistant
from homeassistant.config_entries import ConfigEntry


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: ConfigEntry):
    runtime = entry.runtime_data
    return {
        "development_foundation": True,
        "bermuda_version": runtime.source_version,
        "source_ok": runtime.source_ok,
        "scanner_count": runtime.latest.scanner_count,
        "target_count": runtime.latest.target_count,
        "fresh_observation_count": len(runtime.latest.observations),
        "positioning_implemented": False,
    }
