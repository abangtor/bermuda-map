"""Small registration contract check; no running HA or browser impersonation."""

import importlib
import sys
import unittest
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import Mock, patch


class PanelTests(unittest.TestCase):
    def test_hidden_sidebar_keeps_route_and_applies_without_admin_exception(self):
        package = ModuleType("bermuda_map")
        package.__path__ = [
            str(Path(__file__).resolve().parents[1] / "custom_components/bermuda_map")
        ]
        sys.modules.setdefault("bermuda_map", package)
        components = ModuleType("homeassistant.components")
        components.frontend = SimpleNamespace(async_register_built_in_panel=Mock())
        core = ModuleType("homeassistant.core")
        core.callback = lambda fn: fn
        with patch.dict(
            sys.modules,
            {
                "homeassistant": ModuleType("homeassistant"),
                "homeassistant.components": components,
                "homeassistant.core": core,
            },
        ):
            panel = importlib.import_module("bermuda_map.panel")
            panel.async_update_panel(object(), False)
            args = components.frontend.async_register_built_in_panel.call_args.kwargs
            self.assertFalse(args["show_in_sidebar"])
            self.assertFalse(args["require_admin"])
            self.assertEqual(args["frontend_url_path"], "bermuda-map")
            self.assertIn("module_url", args["config"]["_panel_custom"])
            panel.async_update_panel(object(), True)
            self.assertTrue(
                components.frontend.async_register_built_in_panel.call_args.kwargs[
                    "show_in_sidebar"
                ]
            )


if __name__ == "__main__":
    unittest.main()
