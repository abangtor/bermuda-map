"""One HA runtime: source rebinding, bounded worker and viewer subscriptions."""

import asyncio
import logging
from collections import defaultdict
from copy import deepcopy
from datetime import timedelta
from statistics import median
from threading import Event

from bluetooth_data_tools import monotonic_time_coarse
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import callback
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.util import dt as dt_util

from .bermuda_adapter import UnsupportedSource, snapshot, validate_source
from .calibration import fit, fit_floor_model
from .const import CONF_SOURCE_ENTRY, DOMAIN
from .models import SourceSnapshot, current_position
from .panel import async_update_panel
from .positioning import PositionEngine
from .receiver_groups import independent_receivers
from .storage import MapStorage

_LOGGER = logging.getLogger(__name__)


class Runtime:
    def __init__(self, hass, entry, version):
        self.hass = hass
        self.entry = entry
        self.source_version = version
        self.storage = MapStorage(hass, entry.entry_id)
        self.latest = SourceSnapshot((), 0, 0)
        self.positions = {}
        self.position_clock = 0.0
        self.source_ok = False
        self.source = None
        self.unsubscribe = None
        self.subscribers = set()
        self.entity_listeners = set()
        self.engine = PositionEngine()
        self.task = None
        self.closed = False
        self.dirty = False
        self.stop = Event()
        self.generation = 0
        self.last_job = 0
        self.last_entities = 0
        self.source_entry = None
        self.work_lock = asyncio.Lock()
        self.write_lock = asyncio.Lock()
        self.calibration = None
        self.last_calibration_map = None
        self.issue = None

    @property
    def model(self):
        return self.storage.model

    async def start(self):
        await self.storage.load()
        self.source_entry = self.hass.config_entries.async_get_entry(
            self.entry.data[CONF_SOURCE_ENTRY]
        )
        if self.source_entry:
            self.entry.async_on_unload(
                self.source_entry.async_on_state_change(self.source_changed)
            )
        self.entry.async_on_unload(
            async_track_time_interval(self.hass, self.tick, timedelta(seconds=1))
        )
        self.entry.async_on_unload(self.entry.add_update_listener(self.options_updated))
        self.source_changed()

    async def options_updated(self, hass, entry):
        self.publish()

    def repair(self, reason):
        if reason == self.issue:
            return
        self.issue = reason
        if reason:
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                "source_unavailable",
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key="source_unavailable",
                translation_placeholders={"reason": reason},
            )
        else:
            ir.async_delete_issue(self.hass, DOMAIN, "source_unavailable")

    @callback
    def source_changed(self):
        if self.closed:
            return
        source_entry = self.hass.config_entries.async_get_entry(
            self.entry.data[CONF_SOURCE_ENTRY]
        )
        new = (
            getattr(getattr(source_entry, "runtime_data", None), "coordinator", None)
            if (source_entry and source_entry.state == ConfigEntryState.LOADED)
            else None
        )
        if new is self.source:
            if new is None:
                self.repair("The selected Bermuda entry is not loaded")
            return
        if self.unsubscribe:
            self.unsubscribe()
            self.unsubscribe = None
        self.source = new
        self.generation += 1
        self.stop.set()
        if new is None:
            self.source_ok = False
            self.latest = SourceSnapshot((), 0, 0)
            self.positions = {}
            self.repair("The selected Bermuda entry is not loaded")
            self.publish(force_entities=True)
            return
        try:
            validate_source(new)
            self.unsubscribe = new.async_add_listener(self.source_updated)
            self.source_updated()
        except UnsupportedSource as err:
            self.source_ok = False
            self.repair(str(err))
            self.publish()

    @callback
    def source_updated(self):
        if self.closed or self.source is None:
            return
        previously_ok = self.source_ok
        try:
            targets = frozenset(t["id"] for t in self.model["targets"])
            self.latest = snapshot(
                self.source,
                now=monotonic_time_coarse(),
                max_age=self.model["options"]["max_age"],
                targets=targets,
            )
            self.source_ok = bool(self.source.last_update_success)
            self.repair(
                None if self.source_ok else "Bermuda has reported an update failure"
            )
        except (UnsupportedSource, AttributeError) as err:
            self.source_ok = False
            self.latest = SourceSnapshot((), 0, 0)
            self.repair(str(err))
        if previously_ok and not self.source_ok:
            self.publish(force_entities=True)
        self.capture_tick()
        self.request_compute()

    @callback
    def tick(self, _now):
        if self.closed:
            return
        self.source_changed()
        # Re-read ages even if no source callback fires; never freeze a fresh position.
        if self.source:
            self.source_updated()
        else:
            self.publish()

    def metadata(self):
        scanners = []
        targets = []
        if self.source:
            for key, device in tuple(self.source.devices.items()):
                item = {
                    "id": str(getattr(device, "unique_id", None) or key),
                    "name": str(
                        getattr(device, "name_by_user", None)
                        or getattr(device, "name", key)
                    )[:160],
                }
                if getattr(device, "is_scanner", False):
                    item["id"] = str(getattr(device, "address", key))
                    scanners.append(item)
                elif getattr(device, "create_sensor", False):
                    targets.append(item)
        return {"scanners": scanners[:128], "targets": targets[:128]}

    def position_for(self, target_id, now=None):
        now = monotonic_time_coarse() if now is None else now
        return current_position(
            self.positions.get(target_id),
            elapsed=now - self.position_clock,
            max_age=self.model["options"]["max_age"],
            source_ok=self.source_ok,
        )

    def live(self):
        now = monotonic_time_coarse()
        return {
            "schema_version": 1,
            "unloaded": self.closed,
            "source_ok": self.source_ok,
            "source_version": self.source_version,
            "positions": {
                target: self.position_for(target, now) for target in self.positions
            },
            "map_revision": self.model["revision"],
            "server_time": dt_util.utcnow().isoformat(),
            "readings": [
                {
                    "target_id": o.target_id,
                    "scanner_id": o.scanner_id,
                    "rssi": o.rssi,
                    "age": round(max(0, now - o.stamp), 1),
                }
                for o in self.latest.observations
                if now - o.stamp <= self.model["options"]["max_age"]
            ],
            "calibration": self.calibration_status(),
        }

    def calibration_status(self):
        if not self.calibration:
            return None
        s = self.calibration
        return {
            "target_id": s["target_id"],
            "floor_id": s["floor_id"],
            "points": len(s["samples"]),
            "capturing": s.get("capture") is not None,
            "last_capture": s.get("last_capture"),
            "last_point": s.get("last_point"),
            "capture": (
                {
                    "x": s["capture"]["x"],
                    "y": s["capture"]["y"],
                    "floor_id": s["floor_id"],
                    "duration": s["capture"]["duration"],
                    "remaining": round(
                        max(0, s["capture"]["duration"]
                            - (monotonic_time_coarse() - s["capture"]["started"])), 2
                    ),
                } if s.get("capture") else None
            ),
            "fit": {k: v for k, v in s.get("fit", {}).items() if k != "map"},
        }

    @callback
    def publish(self, *, force_entities=False):
        if self.closed:
            return
        for listener in tuple(self.subscribers):
            try:
                listener()
            except Exception:
                _LOGGER.exception("Live subscriber failed")
        now = monotonic_time_coarse()
        if (
            force_entities
            or now - self.last_entities >= self.model["options"]["entity_interval"]
        ):
            self.last_entities = now
            for listener in tuple(self.entity_listeners):
                try:
                    listener()
                except Exception:
                    _LOGGER.exception("Result entity listener failed")

    @callback
    def request_compute(self):
        self.dirty = True
        if not self.task or self.task.done():
            self.task = self.entry.async_create_background_task(
                self.hass, self.compute(), "Bermuda Map estimator", eager_start=False
            )

    async def compute(self):
        while self.dirty and not self.closed:
            self.dirty = False
            wait = self.model["options"]["interval"] - (
                monotonic_time_coarse() - self.last_job
            )
            while wait > 0 and not self.closed:
                await asyncio.sleep(min(wait, 0.5))
                wait = self.model["options"]["interval"] - (
                    monotonic_time_coarse() - self.last_job
                )
            if self.closed:
                return
            model = deepcopy(self.model)
            model["_source_generation"] = self.generation
            generation = self.generation
            source = self.latest if self.source_ok else SourceSnapshot((), 0, 0)
            self.stop = Event()
            stop = self.stop
            self.last_job = monotonic_time_coarse()
            try:
                async with self.work_lock:
                    result = await self.hass.async_add_executor_job(
                        self.engine.solve, model, source, self.last_job, stop
                    )
                if (
                    not self.closed
                    and generation == self.generation
                    and model["revision"] == self.model["revision"]
                    and not stop.is_set()
                ):
                    self.positions = result
                    self.position_clock = self.last_job
                    self.publish()
            except Exception:
                _LOGGER.exception(
                    "Position calculation failed; invalid results discarded"
                )
                self.positions = {}
                self.publish()

    async def save(self, data, expected):
        from .schema import validate_map

        async with self.write_lock:
            if self.closed:
                raise ValueError("Bermuda Map is unloading; retry after reload")
            # Reject uploads referencing unavailable/unowned background assets.
            validated = validate_map(data)
            from .http import asset_path

            for floor in validated["floors"]:
                if floor["background"]:
                    path = asset_path(self.hass, floor["background"]["asset_id"])
                    if not await self.hass.async_add_executor_job(path.is_file):
                        raise ValueError(
                            "Background asset missing; upload it before saving"
                        )
            if self.closed:
                raise ValueError("Bermuda Map is unloading; retry after reload")
            previous_panel = (
                self.model["options"]["show_sidebar"],
                self.model["options"]["allow_viewers"],
            )
            model = await self.storage.save(validated, expected)
            panel_options = (
                model["options"]["show_sidebar"],
                model["options"]["allow_viewers"],
            )
            if previous_panel != panel_options:
                async_update_panel(self.hass, *panel_options)
            self.generation += 1
            self.stop.set()
            self.positions = {}
            self.source_updated()
            self.publish(force_entities=True)
            return model

    def capture_tick(self):
        session = self.calibration
        if not session or not session.get("capture"):
            return
        capture = session["capture"]
        now = monotonic_time_coarse()
        allowed = {s["id"] for s in self.model["scanners"]}
        for o in self.latest.observations:
            if (
                o.target_id != session["target_id"]
                or o.scanner_id not in allowed
                or o.stamp < capture["started"]
            ):
                continue
            key = (o.scanner_id, o.stamp)
            if key not in capture["seen"]:
                capture["seen"].add(key)
                capture["readings"][o.scanner_id].append(o.rssi)
        if now - capture["started"] >= capture["duration"]:
            readings = {
                sid: median(vals)
                for sid, vals in capture["readings"].items()
                if len(vals) >= 2
            }
            receivers = [s for s in self.model["scanners"] if s["id"] in readings]
            if len(independent_receivers(receivers)) >= 3:
                session["samples"].append(
                    {
                        "x": capture["x"],
                        "y": capture["y"],
                        "target_id": session["target_id"],
                        "floor_id": session["floor_id"],
                        "readings": readings,
                    }
                )
                session["last_capture"] = "Point recorded"
            else:
                session["last_capture"] = (
                    "Not enough new observations from three independent scanner locations/groups; try again"
                )
            session["last_point"] = {
                "x": capture["x"], "y": capture["y"], "floor_id": session["floor_id"]
            }
            session["capture"] = None

    async def calibration_command(self, action, data):
        from .schema import number

        if self.closed:
            raise ValueError("Bermuda Map is unloading")
        if action == "start":
            target = next(
                (t for t in self.model["targets"] if t["id"] == data.get("target_id")),
                None,
            )
            if target is None:
                raise ValueError("Select a configured target")
            if target["floor_id"] is None:
                raise ValueError("Assign a known floor for calibration")
            self.calibration = {
                "target_id": target["id"],
                "floor_id": target["floor_id"],
                "revision": self.model["revision"],
                "samples": [],
            }
        elif action == "cancel":
            self.calibration = None
        elif action == "revert":
            if self.last_calibration_map is None:
                raise ValueError("No calibration to revert in this session")
            await self.save(self.last_calibration_map, self.model["revision"])
            self.last_calibration_map = None
        else:
            s = self.calibration
            if s is None:
                raise ValueError("Start a calibration session first")
            if s["revision"] != self.model["revision"]:
                raise ValueError("Map changed; restart calibration")
            if action == "capture":
                if len(s["samples"]) >= 24 or s.get("capture"):
                    raise ValueError("Capture active or session limit reached")
                floor = next(
                    f for f in self.model["floors"] if f["id"] == s["floor_id"]
                )
                s.pop("fit", None)  # New measurements invalidate the previous fit.
                s["capture"] = {
                    "x": number(data["x"], 0, floor["width"]),
                    "y": number(data["y"], 0, floor["height"]),
                    "started": monotonic_time_coarse(),
                    "duration": number(data.get("duration", 12), 5, 30),
                    "seen": set(),
                    "readings": defaultdict(list),
                }
            elif action in ("fit", "floor_fit"):
                if s.get("capture"):
                    raise ValueError("Wait for capture to finish")
                async with self.work_lock:
                    fitted = await self.hass.async_add_executor_job(
                        fit_floor_model if action == "floor_fit" else fit,
                        deepcopy(self.model),
                        deepcopy(s["samples"]),
                    )
                if self.calibration is not s or s["revision"] != self.model["revision"]:
                    raise ValueError(
                        "Calibration cancelled or map changed; discard fit"
                    )
                s["fit"] = fitted
            elif action == "apply":
                if not s.get("fit", {}).get("improved"):
                    raise ValueError(s.get("fit", {}).get("reason", "Fit validation did not improve; review the before/after errors and capture more well-separated spots"))
                before = deepcopy(self.model)
                await self.save(s["fit"]["map"], s["revision"])
                self.last_calibration_map = before
                self.calibration = None
            else:
                raise ValueError("Unknown calibration action")
        self.publish()
        return self.calibration_status()

    async def close(self):
        if self.closed:
            return
        self.closed = True
        self.stop.set()
        self.generation += 1
        async with self.write_lock:
            pass  # Drain admitted Store writes before completing unload.
        if self.unsubscribe:
            self.unsubscribe()
            self.unsubscribe = None
        if self.task and not self.task.done():
            # Worker checks its stop flag in bounded chunks; await rather than abandon it.
            await self.task
        for listener in tuple(self.subscribers):
            try:
                listener()
            except Exception:
                pass
        self.subscribers.clear()
        self.entity_listeners.clear()
        self.calibration = None
