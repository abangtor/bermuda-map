"""Local-only Bermuda observation bridge, position engine and bundled map UI."""

from pathlib import Path

from awesomeversion import AwesomeVersion
from homeassistant.components import frontend, panel_custom
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EVENT_HOMEASSISTANT_STOP
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers import issue_registry as ir
from homeassistant.loader import async_get_integration

from .const import DOMAIN, PLATFORMS, SOURCE_DOMAIN, STATIC_URL, VERSION
from .http import AssetsView
from .runtime import Runtime
from .websocket import register


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    integration = await async_get_integration(hass, SOURCE_DOMAIN)
    version = str(integration.manifest.get("version", "0"))
    if not AwesomeVersion("0.8.7") <= AwesomeVersion(version) < AwesomeVersion("0.9.0"):
        ir.async_create_issue(
            hass,
            DOMAIN,
            "unsupported_version",
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key="source_unavailable",
            translation_placeholders={
                "reason": f"Bermuda {version} is unsupported; install a release from the 0.8.x line (at least 0.8.7)"
            },
        )
        raise ConfigEntryNotReady(
            f"Bermuda {version} is unsupported; requires 0.8.7–0.8.x"
        )
    ir.async_delete_issue(hass, DOMAIN, "unsupported_version")
    runtime = Runtime(hass, entry, version)
    await runtime.start()
    entry.runtime_data = runtime
    hass.data[DOMAIN] = runtime

    async def shutdown(_event):
        await runtime.close()

    entry.async_on_unload(
        hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, shutdown)
    )
    card_registered = False
    try:
        if not hass.data.get(f"{DOMAIN}_static_{VERSION}"):
            await hass.http.async_register_static_paths(
                [
                    StaticPathConfig(
                        STATIC_URL,
                        str(Path(__file__).parent / "frontend"),
                        False,
                    )
                ]
            )
            hass.data[f"{DOMAIN}_static_{VERSION}"] = True
        if not hass.data.get(f"{DOMAIN}_registered"):
            hass.http.register_view(AssetsView())
            register(hass)
            hass.data[f"{DOMAIN}_registered"] = True
        frontend.add_extra_js_url(hass, f"{STATIC_URL}/card.js")
        card_registered = True
        await panel_custom.async_register_panel(
            hass,
            frontend_url_path="bermuda-map",
            webcomponent_name="bermuda-map-panel",
            sidebar_title="Bermuda Map",
            sidebar_icon="mdi:floor-plan",
            module_url=f"{STATIC_URL}/panel.js",
            embed_iframe=False,
            require_admin=False,
        )
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    except Exception:
        await runtime.close()
        hass.data.pop(DOMAIN, None)
        frontend.async_remove_panel(hass, "bermuda-map", warn_if_unknown=False)
        if card_registered:
            frontend.remove_extra_js_url(hass, f"{STATIC_URL}/card.js")
        raise
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    await entry.runtime_data.close()
    hass.data.pop(DOMAIN, None)
    frontend.async_remove_panel(hass, "bermuda-map", warn_if_unknown=False)
    frontend.remove_extra_js_url(hass, f"{STATIC_URL}/card.js")
    return True


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Keep saved maps/private assets deliberately; removal is not destructive purge."""
