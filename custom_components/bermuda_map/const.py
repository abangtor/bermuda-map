"""Shared integration defaults and limits."""

VERSION = "0.1.0-dev.13"
STATIC_URL = f"/bermuda_map_static/{VERSION}"
DOMAIN = "bermuda_map"
SOURCE_DOMAIN = "bermuda"
CONF_SOURCE_ENTRY = "bermuda_entry_id"
DEFAULT_MAX_AGE = 15.0
PLATFORMS = ["sensor"]
DEFAULT_OPTIONS = {
    "max_age": 15.0,
    "interval": 2.0,
    "entity_interval": 10.0,
    "resolution": 0.5,
    "outside_margin": 0.0,
    "beacon_height": 1.0,
    "path_loss": 2.5,
    "reference_rssi": -65.0,
    "noise": 6.0,
    "max_speed": 2.0,
    "tracking_memory": 3.0,
    "reacquire_updates": 3,
    "trail_length": 60,
    "allow_viewers": False,
    "show_sidebar": True,
    "show_editor_sidebar": True,
    "floor_loss": 12.0,
    "floor_loss_calibrated": False,
}
