"""Focused platform/default migration contract; not a live HA acceptance test."""

import asyncio
import importlib
import sys
import unittest
from enum import StrEnum
from pathlib import Path
from types import ModuleType, SimpleNamespace as NS
from unittest.mock import Mock, patch


package = ModuleType("bermuda_map")
package.__path__ = [
    str(Path(__file__).resolve().parents[1] / "custom_components/bermuda_map")
]
sys.modules.setdefault("bermuda_map", package)


class SensorTests(unittest.TestCase):
    def test_selected_targets_enable_defaults_and_migrate_only_old_integration_disables(
        self,
    ):
        class Disabler(StrEnum):
            INTEGRATION = "integration"
            USER = "user"
            CONFIG_ENTRY = "config_entry"
            DEVICE = "device"

        class SensorEntity:
            @property
            def unique_id(self):
                return self._attr_unique_id

        core = ModuleType("homeassistant.core")
        core.callback = lambda fn: fn
        sensors = ModuleType("homeassistant.components.sensor")
        sensors.SensorEntity = SensorEntity
        entity = ModuleType("homeassistant.helpers.entity")
        entity.DeviceInfo = lambda **kwargs: kwargs
        entity.EntityCategory = NS(DIAGNOSTIC="diagnostic")
        registry = NS(
            async_get_entity_id=Mock(),
            async_get=Mock(),
            async_update_entity=Mock(),
            async_remove=Mock(),
        )
        er = ModuleType("homeassistant.helpers.entity_registry")
        er.async_get = lambda hass: registry
        er.RegistryEntryDisabler = Disabler
        helpers = ModuleType("homeassistant.helpers")
        helpers.entity_registry = er
        stubs = {
            "homeassistant": ModuleType("homeassistant"),
            "homeassistant.components": ModuleType("homeassistant.components"),
            "homeassistant.components.sensor": sensors,
            "homeassistant.core": core,
            "homeassistant.helpers": helpers,
            "homeassistant.helpers.entity": entity,
            "homeassistant.helpers.entity_registry": er,
        }
        with patch.dict(sys.modules, stubs):
            module = importlib.import_module("bermuda_map.sensor")
            registered = {
                "entry_a_position": NS(
                    config_entry_id="entry", disabled_by=Disabler.INTEGRATION
                ),
                "entry_a_area": NS(config_entry_id="entry", disabled_by=Disabler.USER),
                "entry_a_quality": NS(
                    config_entry_id="entry", disabled_by=Disabler.CONFIG_ENTRY
                ),
                "entry_a_uncertainty": NS(
                    config_entry_id="entry", disabled_by=Disabler.DEVICE
                ),
                "entry_a_x_percent": NS(config_entry_id="entry", disabled_by=None),
                "entry_a_y_percent": NS(
                    config_entry_id="another-entry", disabled_by=Disabler.INTEGRATION
                ),
                "entry_b_position": NS(
                    config_entry_id="entry", disabled_by=Disabler.INTEGRATION
                ),
            }
            registered["renamed_old_x"] = NS(
                config_entry_id="entry", disabled_by=Disabler.USER
            )
            registered["entry_removed_y_percent"] = NS(
                config_entry_id="entry", disabled_by=Disabler.INTEGRATION
            )
            registered["other_platform_x_percent"] = NS(
                config_entry_id="entry", disabled_by=None
            )
            for uid, item in registered.items():
                item.domain = "sensor"
                item.platform = "bermuda_map"
                item.unique_id = uid
                item.entity_id = uid
            registered["renamed_old_x"].unique_id = "entry_old_x_percent"
            registered["other_platform_x_percent"].unique_id = "entry_other_x_percent"
            registered["other_platform_x_percent"].platform = "another_platform"
            er.async_entries_for_config_entry = lambda reg, eid: [
                item for item in registered.values() if item.config_entry_id == eid
            ]
            registry.async_get_entity_id.side_effect = (
                lambda domain, platform, uid: uid if uid in registered else None
            )
            registry.async_get.side_effect = registered.__getitem__
            runtime = NS(
                model={"targets": [{"id": "a", "name": "Synthetic A"}]},
                entity_listeners=set(),
                source_ok=True,
            )
            entry = NS(entry_id="entry", runtime_data=runtime, async_on_unload=Mock())
            runtime.entry = entry
            add = Mock()
            asyncio.run(module.async_setup_entry(object(), entry, add))
            entities = add.call_args.args[0]
            self.assertEqual(len(entities), 4)
            self.assertTrue(
                all(e._attr_entity_registry_enabled_default for e in entities)
            )
            registry.async_update_entity.assert_called_once_with(
                "entry_a_position", disabled_by=None
            )
            self.assertEqual(
                {call.args[0] for call in registry.async_remove.call_args_list},
                {"entry_a_x_percent", "renamed_old_x", "entry_removed_y_percent"},
            )
            self.assertEqual(
                set(module.OUTPUTS), {"position", "area", "quality", "uncertainty"}
            )
            runtime.model["floors"] = [{"id": "ground", "width": 10, "height": 20}]
            runtime.position_for = Mock(
                return_value={
                    "status": "tracking",
                    "floor_id": "ground",
                    "x": -10,
                    "y": 40,
                }
            )
            position = next(e for e in entities if e.kind == "position")
            attributes = position.extra_state_attributes
            self.assertEqual(
                [attributes[k] for k in ("x", "y", "x_percent", "y_percent")],
                [-10, 40, -100, 200],
            )
            runtime.position_for.assert_called_once_with("a")
            runtime.position_for.return_value = {
                "status": "stale",
                "x": None,
                "y": None,
                "floor_id": "ground",
            }
            self.assertIsNone(position.extra_state_attributes["x_percent"])
            self.assertIsNone(position.extra_state_attributes["y_percent"])
            self.assertTrue(
                all(
                    e.extra_state_attributes is None
                    for e in entities
                    if e.kind != "position"
                )
            )
            queried = [c.args[2] for c in registry.async_get_entity_id.call_args_list]
            self.assertNotIn("entry_b_position", queried)
            listener = next(iter(runtime.entity_listeners))
            listener()
            self.assertEqual(add.call_count, 1)
            self.assertEqual(registry.async_update_entity.call_count, 1)
            runtime.model["targets"].append({"id": "b", "name": "Synthetic B"})
            listener()
            self.assertEqual(add.call_count, 2)
            self.assertEqual(len(add.call_args.args[0]), 4)
            self.assertEqual(
                registry.async_update_entity.call_args.args, ("entry_b_position",)
            )
            runtime.model["targets"] = []
            self.assertTrue(all(not e.available for e in entities))
            entry.async_on_unload.call_args.args[0]()
            self.assertEqual(runtime.entity_listeners, set())
