"""HA panel visibility mirrors map viewer authorization."""

from homeassistant.components import frontend
from homeassistant.core import callback

from .const import STATIC_URL


@callback
def async_update_panel(hass, show_sidebar, allow_viewers=False):
    """Hide private maps from non-admin navigation; keep API authorization separate."""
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
        require_admin=not allow_viewers,
        update=True,
        show_in_sidebar=bool(show_sidebar),
    )
