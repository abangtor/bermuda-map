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
            async_get_entity_id=Mock(), async_get=Mock(), async_update_entity=Mock()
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
            self.assertEqual(len(entities), 6)
            self.assertTrue(
                all(e._attr_entity_registry_enabled_default for e in entities)
            )
            registry.async_update_entity.assert_called_once_with(
                "entry_a_position", disabled_by=None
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
            self.assertEqual(len(add.call_args.args[0]), 6)
            self.assertEqual(
                registry.async_update_entity.call_args.args, ("entry_b_position",)
            )
            runtime.model["targets"] = []
            self.assertTrue(all(not e.available for e in entities))
            entry.async_on_unload.call_args.args[0]()
            self.assertEqual(runtime.entity_listeners, set())
