"""Bounded calibration status/capture contracts without importing the HA runtime."""
import ast
import json
import unittest
from collections import defaultdict
from pathlib import Path
from statistics import median
from types import SimpleNamespace
from test_positioning import model
from bermuda_map.receiver_groups import independent_receivers

source = Path(__file__).resolve().parents[1] / 'custom_components/bermuda_map/runtime.py'
klass = next(n for n in ast.parse(source.read_text()).body if isinstance(n, ast.ClassDef) and n.name == 'Runtime')
methods = [n for n in klass.body if isinstance(n, ast.FunctionDef) and n.name in ('calibration_status', 'capture_tick')]
namespace = {'monotonic_time_coarse': lambda: 110, 'median': median, 'independent_receivers': independent_receivers}
exec(compile(ast.fix_missing_locations(ast.Module(body=methods, type_ignores=[])), str(source), 'exec'), namespace)


class CalibrationProgressTests(unittest.TestCase):
    def session(self):
        capture = dict(x=2, y=3, started=100, duration=12, seen=set(), readings=defaultdict(list))
        return dict(target_id='beacon-a', floor_id='ground', samples=[], capture=capture)

    def test_safe_status_remaining_and_no_server_clock_or_buffers(self):
        obj = SimpleNamespace(calibration=self.session())
        status = namespace['calibration_status'](obj)
        self.assertEqual(status['capture'], dict(x=2, y=3, floor_id='ground', duration=12, remaining=2))
        json.dumps(status)
        obj.calibration['capture']['started'] = 50
        self.assertEqual(namespace['calibration_status'](obj)['capture']['remaining'], 0)
        obj.calibration = None
        self.assertIsNone(namespace['calibration_status'](obj))

    def test_only_server_completion_marks_point_and_reports_failed_capture(self):
        obj = SimpleNamespace(calibration=self.session(), model={'scanners': []}, latest=SimpleNamespace(observations=[]))
        namespace['capture_tick'](obj)
        self.assertIsNotNone(obj.calibration['capture'])
        obj.calibration['capture']['started'] = 90
        namespace['capture_tick'](obj)
        self.assertIsNone(obj.calibration['capture'])
        self.assertEqual(obj.calibration['samples'], [])
        self.assertIn('Not enough', obj.calibration['last_capture'])
        self.assertEqual(obj.calibration['last_point'], dict(x=2, y=3, floor_id='ground'))
        obj.calibration = self.session()
        obj.calibration['capture']['started'] = 90
        obj.model=model()
        obj.calibration['capture']['readings'].update({str(i): [-65, -66] for i in range(3)})
        namespace['capture_tick'](obj)
        self.assertEqual(obj.calibration['last_capture'], 'Point recorded')
        self.assertEqual(len(obj.calibration['samples']), 1)

        obj.calibration = self.session()
        obj.calibration['capture']['started'] = 90
        for scanner in obj.model['scanners']:
            scanner['group'] = 'one-location'
        obj.calibration['capture']['readings'].update({str(i): [-65,-66] for i in range(3)})
        namespace['capture_tick'](obj)
        self.assertEqual(obj.calibration['samples'], [])
        self.assertIn('independent', obj.calibration['last_capture'])
