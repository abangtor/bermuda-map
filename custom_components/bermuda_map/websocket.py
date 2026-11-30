"""Authenticated map API with admin mutations and explicit viewer policy."""

import json
from copy import deepcopy

import probatio as vol
from homeassistant.components import websocket_api
from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError, Unauthorized
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import floor_registry as fr

from .const import DOMAIN
from .http import can_read
from .schema import validate_map


def runtime_for(hass, connection):
    runtime = hass.data.get(DOMAIN)
    if runtime is None:
        raise HomeAssistantError("Bermuda Map is not loaded")
    if not can_read(runtime, connection.user):
        raise Unauthorized
    return runtime


@websocket_api.websocket_command({"type": "bermuda_map/bootstrap"})
@websocket_api.async_response
async def bootstrap(hass, connection, msg):
    runtime = runtime_for(hass, connection)
    connection.send_result(
        msg["id"],
        {
            "entry_id": runtime.entry.entry_id,
            "map": deepcopy(runtime.model),
            "live": runtime.live(),
            "discovered": runtime.metadata(),
            "is_admin": connection.user.is_admin,
            "areas": [
                {"id": a.id, "name": a.name}
                for a in ar.async_get(hass).async_list_areas()
            ],
            "floors": [
                {"id": f.floor_id, "name": f.name}
                for f in fr.async_get(hass).async_list_floors()
            ],
        },
    )


@websocket_api.websocket_command({"type": "bermuda_map/subscribe"})
@websocket_api.async_response
async def subscribe(hass, connection, msg):
    runtime = runtime_for(hass, connection)
    if len(runtime.subscribers) >= 32:
        raise HomeAssistantError("Live subscriber limit reached")

    @callback
    def send():
        if not can_read(runtime, connection.user):
            runtime.subscribers.discard(send)
            connection.send_event(msg["id"], {"access_revoked": True})
            return
        connection.send_event(msg["id"], runtime.live())

    runtime.subscribers.add(send)
    connection.subscriptions[msg["id"]] = lambda: runtime.subscribers.discard(send)
    connection.send_result(msg["id"])
    send()


@websocket_api.websocket_command(
    {
        "type": "bermuda_map/command",
        vol.Required("action"): str,
        vol.Optional("data", default={}): dict,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def command(hass, connection, msg):
    runtime = runtime_for(hass, connection)
    action = msg["action"]
    data = msg["data"]
    try:
        if len(json.dumps(data, allow_nan=False)) > 2 * 1024 * 1024:
            raise ValueError("Map command exceeds 2 MiB")
        if action == "save":
            result = await runtime.save(data["map"], data["expected_revision"])
        elif action == "export":
            result = deepcopy(runtime.model)
        elif action == "import":
            result = validate_map(data["map"])
            if data.get("apply") is True:
                result = await runtime.save(result, data["expected_revision"])
        elif action.startswith("calibration/"):
            result = await runtime.calibration_command(action.split("/", 1)[1], data)
        else:
            raise ValueError("Unknown action")
    except (ValueError, KeyError, TypeError, OverflowError) as err:
        connection.send_error(msg["id"], "invalid_request", str(err))
        return
    connection.send_result(msg["id"], result)


def register(hass):
    for handler in (bootstrap, subscribe, command):
        websocket_api.async_register_command(hass, handler)
