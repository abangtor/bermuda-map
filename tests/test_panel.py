"""Small registration contract check; no running HA or browser impersonation."""

import ast
import asyncio
import importlib
import sys
import unittest
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import Mock, patch


class PanelTests(unittest.TestCase):
    def test_sidebar_visibility_and_admin_gate_follow_both_options(self):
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
            for show_sidebar in (False, True):
                for allow_viewers in (False, True):
                    with self.subTest(show_sidebar=show_sidebar, allow_viewers=allow_viewers):
                        panel.async_update_panel(object(), show_sidebar, allow_viewers)
                        args = components.frontend.async_register_built_in_panel.call_args.kwargs
                        self.assertEqual(args["show_in_sidebar"], show_sidebar)
                        self.assertEqual(args["require_admin"], not allow_viewers)
                        self.assertTrue(args["update"])
                        self.assertEqual(args["frontend_url_path"], "bermuda-map")
                        self.assertIn("module_url", args["config"]["_panel_custom"])
            panel.async_update_panel(object(), True)
            self.assertTrue(components.frontend.async_register_built_in_panel.call_args.kwargs["require_admin"])

    def test_saving_either_visibility_option_refreshes_panel(self):
        # Exercise the actual save method without booting/importing the HA runtime.
        path = Path(__file__).resolve().parents[1] / "custom_components/bermuda_map/runtime.py"
        klass = next(n for n in ast.parse(path.read_text()).body if isinstance(n, ast.ClassDef) and n.name == "Runtime")
        methods = [n for n in klass.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name in ("model", "save")]
        ns = {"__name__": "bermuda_map.runtime", "__package__": "bermuda_map", "async_update_panel": Mock()}
        module = ast.Module(body=[ast.ClassDef(name="SavedRuntime", bases=[], keywords=[], body=methods, decorator_list=[])], type_ignores=[])
        exec(compile(ast.fix_missing_locations(module), str(path), "exec"), ns)
        schema = ModuleType("bermuda_map.schema")
        schema.validate_map = lambda data: data
        http = ModuleType("bermuda_map.http")
        http.asset_path = Mock()

        async def check():
            obj = ns["SavedRuntime"]()
            obj.closed = False
            obj.hass = object()
            obj.write_lock = asyncio.Lock()
            obj.generation = 0
            obj.stop = Mock()
            obj.source_updated = Mock()
            obj.publish = Mock()
            obj.storage = SimpleNamespace(model={"options": {"show_sidebar": True, "allow_viewers": False}})

            async def save(data, expected):
                obj.storage.model = data
                return data

            obj.storage.save = save
            for show, viewers, changes in ((True, False, False), (True, True, True), (True, False, True), (False, False, True), (False, True, True), (False, True, False)):
                ns["async_update_panel"].reset_mock()
                await obj.save({"floors": [], "options": {"show_sidebar": show, "allow_viewers": viewers}}, 0)
                if changes:
                    ns["async_update_panel"].assert_called_once_with(obj.hass, show, viewers)
                else:
                    ns["async_update_panel"].assert_not_called()

        with patch.dict(sys.modules, {"bermuda_map.schema": schema, "bermuda_map.http": http}):
            asyncio.run(check())



if __name__ == "__main__":
    unittest.main()
