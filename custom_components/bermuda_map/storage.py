"""HA-managed versioned map storage and optimistic write conflicts."""

from copy import deepcopy

from homeassistant.helpers.storage import Store

from .const import DOMAIN
from .schema import empty_map, integer, validate_map


class MapStorage:
    def __init__(self, hass, entry_id):
        self.store = Store(hass, 1, f"{DOMAIN}.{entry_id}", private=True)
        self.model = empty_map()
        self.previous = None

    async def load(self):
        data = await self.store.async_load()
        if data:
            self.model = validate_map(data)

    async def save(self, data, expected_revision):
        expected_revision = integer(expected_revision, 0, 1e9)
        if expected_revision != self.model["revision"]:
            raise ValueError("revision_conflict: reload before saving")
        model = validate_map(data)
        model["revision"] = self.model["revision"] + 1
        await self.store.async_save(model)
        self.previous = self.model
        self.model = model
        return deepcopy(model)
