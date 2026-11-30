"""Bermuda Map development foundation; positioning/frontend not yet implemented."""
from dataclasses import dataclass
import logging

from awesomeversion import AwesomeVersion
from bluetooth_data_tools import monotonic_time_coarse
from homeassistant.core import HomeAssistant, callback
from homeassistant.config_entries import ConfigEntry
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.loader import async_get_integration

from .bermuda_adapter import UnsupportedSource, snapshot, validate_source
from .const import CONF_SOURCE_ENTRY, DEFAULT_MAX_AGE, SOURCE_DOMAIN
from .models import SourceSnapshot

_LOGGER = logging.getLogger(__name__)


@dataclass
class BermudaMapRuntime:
    """Small observer foundation; full lifecycle is work package W1."""
    source_entry_id: str
    source_version: str
    latest: SourceSnapshot
    source_ok: bool = True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Attach to an already loaded, compatible Bermuda coordinator."""
    source_entry = hass.config_entries.async_get_entry(entry.data[CONF_SOURCE_ENTRY])
    source = getattr(getattr(source_entry, "runtime_data", None), "coordinator", None)
    if source is None:
        raise ConfigEntryNotReady("Load the selected Bermuda integration first")
    integration = await async_get_integration(hass, SOURCE_DOMAIN)
    version = str(integration.manifest.get("version", "0"))
    if not AwesomeVersion("0.8.7") <= AwesomeVersion(version) < AwesomeVersion("0.9.0"):
        raise ConfigEntryNotReady(f"Bermuda {version} is not supported; initial adapter requires 0.8.7–0.8.x")
    try:
        validate_source(source)
        initial = snapshot(source, now=monotonic_time_coarse(), max_age=DEFAULT_MAX_AGE)
    except UnsupportedSource as err:
        raise ConfigEntryNotReady(str(err)) from err
    runtime = entry.runtime_data = BermudaMapRuntime(source_entry.entry_id, version, initial)

    @callback
    def source_updated() -> None:
        try:
            runtime.latest = snapshot(source, now=monotonic_time_coarse(), max_age=DEFAULT_MAX_AGE)
            runtime.source_ok = bool(source.last_update_success)
        except UnsupportedSource:
            runtime.latest = SourceSnapshot((), 0, 0)
            runtime.source_ok = False
            _LOGGER.error("Bermuda source contract changed; reload Bermuda Map after checking compatibility")

    entry.async_on_unload(source.async_add_listener(source_updated))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """HA executes the source subscription cleanup registered during setup."""
    return True
