"""Public HA panel registration; visibility applies to admins and viewers alike."""

from homeassistant.components import frontend
from homeassistant.core import callback

from .const import STATIC_URL


@callback
def async_update_panel(hass, show_sidebar):
    """Keep the direct route/card available when the HA navigation entry is hidden."""
    frontend.async_register_built_in_panel(
        hass,
        component_name="custom",
        sidebar_title="Bermuda Map",
        sidebar_icon="mdi:floor-plan",
        frontend_url_path="bermuda-map",
        config={
            "_panel_custom": {
                "name": "bermuda-map-panel",
                "embed_iframe": False,
                "trust_external": False,
                "handle_safe_area": False,
                "module_url": f"{STATIC_URL}/panel.js",
            }
        },
        require_admin=False,
        update=True,
        show_in_sidebar=bool(show_sidebar),
    )
