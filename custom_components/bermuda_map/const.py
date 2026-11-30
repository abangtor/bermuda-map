"""Shared integration defaults and limits."""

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
    "beacon_height": 1.0,
    "path_loss": 2.5,
    "reference_rssi": -65.0,
    "noise": 6.0,
    "max_speed": 2.0,
    "trail_length": 60,
    "allow_viewers": False,
    "floor_loss": 12.0,
    "floor_loss_calibrated": False,
}
