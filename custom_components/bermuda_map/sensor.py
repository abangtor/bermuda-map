"""Small result-only sensor set; radio matrices never enter Recorder."""

from homeassistant.components.sensor import SensorEntity
from homeassistant.core import callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity import DeviceInfo, EntityCategory

from .const import DOMAIN
from .models import position_percent

OUTPUTS = {
    "position": "Position",
    "area": "Area",
    "quality": "Quality",
    "uncertainty": "Uncertainty",
    "x_percent": "Position X",
    "y_percent": "Position Y",
}


async def async_setup_entry(hass, entry, async_add_entities):
    runtime = entry.runtime_data
    created = set()
    registry = er.async_get(hass)

    @callback
    def add_targets():
        entities = []
        for target in runtime.model["targets"]:
            if target["id"] not in created:
                for kind in OUTPUTS:
                    sensor = PositionSensor(runtime, target, kind)
                    # Upgrade the old opt-in default only for selected targets. Never
                    # override a user's explicit disable or another entry's entities.
                    entity_id = registry.async_get_entity_id(
                        "sensor", DOMAIN, sensor.unique_id
                    )
                    if entity_id is not None:
                        registered = registry.async_get(entity_id)
                        if (
                            registered.config_entry_id == entry.entry_id
                            and registered.disabled_by
                            == er.RegistryEntryDisabler.INTEGRATION
                        ):
                            registry.async_update_entity(entity_id, disabled_by=None)
                    entities.append(sensor)
                created.add(target["id"])
        if entities:
            async_add_entities(entities)

    runtime.entity_listeners.add(add_targets)
    entry.async_on_unload(lambda: runtime.entity_listeners.discard(add_targets))
    add_targets()


class PositionSensor(SensorEntity):
    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_entity_registry_enabled_default = True

    def __init__(self, runtime, target, kind):
        self.runtime = runtime
        self.target_id = target["id"]
        self.kind = kind
        self._attr_unique_id = f"{runtime.entry.entry_id}_{target['id']}_{kind}"
        self._attr_name = OUTPUTS[kind]
        self._attr_icon = (
            "mdi:floor-plan" if kind == "position" else "mdi:map-marker-radius"
        )
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"{runtime.entry.entry_id}_{target['id']}")},
            name=target["name"],
            manufacturer="Bermuda Map",
            model="Indoor Bluetooth target",
        )
        if kind in ("x_percent", "y_percent"):
            self._attr_native_unit_of_measurement = "%"
            self._attr_suggested_display_precision = 2
            self._attr_icon = (
                "mdi:axis-x-arrow" if kind == "x_percent" else "mdi:axis-y-arrow"
            )
        if kind == "uncertainty":
            self._attr_native_unit_of_measurement = "m"
        self._attr_entity_category = (
            EntityCategory.DIAGNOSTIC if kind in ("quality", "uncertainty") else None
        )

    async def async_added_to_hass(self):
        self.runtime.entity_listeners.add(self.async_write_ha_state)
        self.async_on_remove(
            lambda: self.runtime.entity_listeners.discard(self.async_write_ha_state)
        )

    @property
    def available(self):
        target_exists = self.runtime.source_ok and any(
            t["id"] == self.target_id for t in self.runtime.model["targets"]
        )
        if self.kind in ("x_percent", "y_percent"):
            return target_exists and self.native_value is not None
        return target_exists

    @property
    def native_value(self):
        position = self.runtime.position_for(self.target_id)
        if self.kind in ("x_percent", "y_percent"):
            return position_percent(
                position, self.runtime.model["floors"], self.kind[0]
            )
        return (
            position.get("status", "no_data")
            if self.kind == "position"
            else position.get(self.kind)
        )

    @property
    def extra_state_attributes(self):
        if self.kind in ("x_percent", "y_percent"):
            p = self.runtime.position_for(self.target_id)
            return {
                "floor_id": p.get("floor_id"),
                "position_status": p.get("status"),
                "axis": self.kind[0],
                "origin": "top_left",
                "outside_map": p.get("outside_map"),
                "map_revision": p.get("map_revision"),
            }
        if self.kind != "position":
            return None
        p = self.runtime.position_for(self.target_id)
        return {
            key: p.get(key)
            for key in (
                "x",
                "y",
                "floor_id",
                "area_id",
                "age",
                "contributors",
                "uncertainty",
                "map_revision",
                "outside_map",
                "tracking_state",
                "walls_used",
                "wall_loss_max",
                "recovery_updates",
            )
        }
