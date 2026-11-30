"""Focused deterministic geometry, solver, calibration and import guards."""

import importlib
import sys
import unittest
from copy import deepcopy
from pathlib import Path
from threading import Event
from types import ModuleType

package = ModuleType("bermuda_map")
package.__path__ = [
    str(Path(__file__).resolve().parents[1] / "custom_components/bermuda_map")
]
sys.modules.setdefault("bermuda_map", package)
schema = importlib.import_module("bermuda_map.schema")
g = importlib.import_module("bermuda_map.geometry")
p = importlib.import_module("bermuda_map.positioning")
m = importlib.import_module("bermuda_map.models")
cal = importlib.import_module("bermuda_map.calibration")


def model():
    data = schema.empty_map()
    floor = data["floors"][0]
    floor["width"] = floor["height"] = 10
    data["options"].update(noise=2, resolution=0.5, beacon_height=1)
    data["targets"] = [
        {
            "id": "beacon-a",
            "name": "Synthetic",
            "floor_id": "ground",
            "reference_rssi": -65,
            "calibrated": True,
            "color": "#ffb74d",
        }
    ]
    data["scanners"] = [
        {
            "id": str(i),
            "name": str(i),
            "floor_id": "ground",
            "x": x,
            "y": y,
            "z": 1,
            "offset": 0,
        }
        for i, (x, y) in enumerate(((0, 0), (10, 0), (0, 10), (10, 10)))
    ]
    return schema.validate_map(data)


def observations(data, point, stamp=99):
    floor = data["floors"][0]
    target = data["targets"][0]
    obs = tuple(
        m.Observation(
            target["id"],
            s["id"],
            "source",
            p.prediction(point, s, floor, data["options"], target["reference_rssi"]),
            stamp,
            1,
        )
        for s in data["scanners"]
    )
    return m.SourceSnapshot(obs, len(obs), 1)


class CoreTests(unittest.TestCase):
    def test_wall_opening_radio_and_movement(self):
        wall = {"points": [[5, 0], [5, 10]], "loss": 12, "openings": []}
        self.assertEqual(g.crossing((1, 5), (9, 5), [wall]), 12)
        self.assertTrue(g.crossing((1, 5), (9, 5), [wall], movement=True))
        wall["openings"] = [
            {"segment": 0, "start": 0.4, "end": 0.6, "loss": 1, "passable": True}
        ]
        self.assertEqual(g.crossing((1, 5), (9, 5), [wall]), 1)
        self.assertFalse(g.crossing((1, 5), (9, 5), [wall], movement=True))

    def test_solver_reconstructs_and_repeated_samples_do_not_add_trail(self):
        data = model()
        engine = p.PositionEngine()
        obs = observations(data, (3.25, 6.25))
        result = engine.solve(data, obs, 100, Event())["beacon-a"]
        self.assertAlmostEqual(result["x"], 3.25, delta=0.5)
        self.assertAlmostEqual(result["y"], 6.25, delta=0.5)
        repeat = engine.solve(data, obs, 101, Event())["beacon-a"]
        self.assertEqual(result["trail"], repeat["trail"])
        self.assertGreater(repeat["age"], result["age"])

    def test_stale_and_insufficient_geometry_are_not_precise_dots(self):
        data = model()
        engine = p.PositionEngine()
        single = observations(data, (3, 3))
        single = m.SourceSnapshot(single.observations[:1], 1, 1)
        result = engine.solve(data, single, 100, Event())["beacon-a"]
        self.assertEqual(result["status"], "insufficient_geometry")
        self.assertIsNone(result["x"])
        stale = engine.solve(data, single, 200, Event())["beacon-a"]
        self.assertEqual(stale["status"], "stale")
        self.assertIsNone(stale["x"])

    def test_grid_and_nonfinite_import_caps(self):
        data = model()
        data["floors"][0]["width"] = 200
        data["floors"][0]["height"] = 200
        with self.assertRaises(ValueError):
            schema.validate_map(data)
        data = model()
        data["scanners"][0]["x"] = float("nan")
        with self.assertRaises(ValueError):
            schema.validate_map(data)

    def test_auto_floor_requires_calibration_and_comparative_evidence(self):
        data = model()
        data["targets"][0]["floor_id"] = None
        with self.assertRaises(ValueError):
            schema.validate_map(data)
        data["options"]["floor_loss_calibrated"] = True
        data = schema.validate_map(data)
        value = p.PositionEngine().solve(
            data, observations(data, (3, 3)), 100, Event()
        )["beacon-a"]
        self.assertEqual(value["status"], "unknown_floor")
        self.assertIsNone(value["x"])

    def test_delivery_time_expires_slow_worker_results(self):
        raw = {
            "status": "tracking",
            "age": 2.0,
            "x": 3,
            "y": 4,
            "area": "Test",
            "contributors": 3,
            "trail": [[3, 4]],
            "modes": [[3, 4]],
            "uncertainty": 1,
        }
        result = m.current_position(raw, elapsed=20, max_age=15)
        self.assertEqual(result["status"], "stale")
        self.assertEqual(result["age"], 22)
        self.assertIsNone(result["x"])
        self.assertFalse(result["trail"])
        self.assertEqual(raw["x"], 3)

    def test_source_failure_clears_fresh_location(self):
        result = m.current_position(
            {"status": "tracking", "age": 1, "x": 1, "y": 2},
            elapsed=0,
            max_age=15,
            source_ok=False,
        )
        self.assertEqual(result["status"], "stale")
        self.assertIsNone(result["y"])

    def test_import_does_not_coerce_confidence_flags_or_fractional_indexes(self):
        data = model()
        data["targets"][0]["calibrated"] = "false"
        with self.assertRaises(ValueError):
            schema.validate_map(data)
        data = model()
        data["revision"] = 1.5
        with self.assertRaises(ValueError):
            schema.validate_map(data)
        with self.assertRaises(ValueError):
            schema.options({"trail_length": 2.5})

    def test_position_percentage_origin_extents_and_unclamped_values(self):
        floors = [{"id": "test", "width": 20, "height": 10}]
        for x, y, expected in (
            (0, 0, (0, 0)),
            (20, 10, (100, 100)),
            (-20, -10, (-100, -100)),
            (40, 20, (200, 200)),
            (5, 7.5, (25, 75)),
        ):
            position = {"floor_id": "test", "status": "tracking", "x": x, "y": y}
            self.assertEqual(
                (
                    m.position_percent(position, floors, "x"),
                    m.position_percent(position, floors, "y"),
                ),
                expected,
            )

    def test_position_percentage_rejects_missing_or_stale_coordinates(self):
        floors = [{"id": "test", "width": 20, "height": 10}]
        self.assertIsNone(m.position_percent({}, floors, "x"))
        self.assertIsNone(
            m.position_percent(
                {"floor_id": "test", "x": 0, "status": "stale"}, floors, "x"
            )
        )
        self.assertIsNone(
            m.position_percent({"floor_id": "other", "x": 5}, floors, "x")
        )
        self.assertIsNone(
            m.position_percent({"floor_id": "test", "x": float("nan")}, floors, "x")
        )
        self.assertTrue(schema.options({})["show_sidebar"])
        self.assertFalse(schema.options({"show_sidebar": False})["show_sidebar"])
        self.assertFalse(
            schema.options({"show_editor_sidebar": False})["show_editor_sidebar"]
        )
        with self.assertRaises(ValueError):
            schema.options({"show_sidebar": "false"})

    def test_opt_in_outside_search_produces_negative_percent_coordinates(self):
        data = model()
        point = (-4.25, 5.25)
        self.assertEqual(data["options"]["outside_margin"], 0)
        baseline = p.PositionEngine().solve(
            data, observations(data, point), 100, Event()
        )["beacon-a"]
        self.assertGreaterEqual(baseline["x"], 0)
        data["options"]["outside_margin"] = 100
        data["floors"][0]["walkable"] = [[[0, 0], [10, 0], [10, 10], [0, 10]]]
        data = schema.validate_map(data)
        result = p.PositionEngine().solve(
            data, observations(data, point), 100, Event()
        )["beacon-a"]
        self.assertAlmostEqual(result["x"], point[0], delta=0.75)
        self.assertAlmostEqual(result["y"], point[1], delta=0.75)
        self.assertTrue(result["outside_map"])
        self.assertLess(m.position_percent(result, data["floors"], "x"), 0)

    def test_outside_margin_retains_grid_caps_and_excluded_regions(self):
        data = model()
        data["floors"][0]["width"] = 50
        data["floors"][0]["height"] = 50
        schema.validate_map(data)
        data["options"]["outside_margin"] = 100
        with self.assertRaises(ValueError):
            schema.validate_map(data)
        with self.assertRaises(ValueError):
            schema.options({"outside_margin": 101})
        floor = model()["floors"][0]
        floor["walkable"] = [[[0, 0], [10, 0], [10, 10], [0, 10]]]
        self.assertFalse(g.walkable((-2, 2), floor))
        self.assertTrue(g.walkable((-2, 2), floor, allow_outside=True))
        floor["excluded"] = [[[-3, 1], [-1, 1], [-1, 3], [-3, 3]]]
        self.assertFalse(g.walkable((-2, 2), floor, allow_outside=True))

    def test_heldout_calibration_improves_synthetic_reference(self):
        truth = model()
        initial = deepcopy(truth)
        initial["targets"][0]["reference_rssi"] = -73
        samples = []
        for point in ((2, 2), (8, 2), (2, 8), (8, 8), (5, 5), (3, 6)):
            obs = observations(truth, point)
            samples.append(
                {
                    "x": point[0],
                    "y": point[1],
                    "floor_id": "ground",
                    "target_id": "beacon-a",
                    "readings": {o.scanner_id: o.rssi for o in obs.observations},
                }
            )
        result = cal.fit(initial, samples)
        self.assertTrue(result["improved"])
        self.assertLess(
            result["after"]["median_rssi_error"], result["before"]["median_rssi_error"]
        )
        self.assertEqual(initial["targets"][0]["reference_rssi"], -73)


if __name__ == "__main__":
    unittest.main()
