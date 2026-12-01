"""Small receiver-group and typed opening regressions, synthetic fixtures only."""
from copy import deepcopy
from threading import Event
from unittest import TestCase
import importlib

from test_positioning import model, observations, p, g, schema
from test_calibration_fit import samples

rg = importlib.import_module('bermuda_map.receiver_groups')
cal = importlib.import_module('bermuda_map.calibration')


class GroupAndOpeningTests(TestCase):
    def test_group_duplication_does_not_add_evidence_or_precision(self):
        data = model()
        data['scanners'][0]['group'] = 'Switch cluster'
        point = (3.25, 6.25)
        original = p.PositionEngine().solve(data, observations(data, point), 100, Event())['beacon-a']
        for i in range(8):
            data['scanners'].append({**data['scanners'][0], 'id': f'copy-{i}'})
        grouped = p.PositionEngine().solve(data, observations(data, point), 100, Event())['beacon-a']
        self.assertEqual((original['x'], original['y']), (grouped['x'], grouped['y']))
        self.assertEqual(original['uncertainty'], grouped['uncertainty'])
        self.assertAlmostEqual(original['model_cost'], grouped['model_cost'], places=3)
        self.assertEqual(grouped['effective_contributors'], 4)
        weights = [d['weight'] for d in grouped['scanner_diagnostics'] if d['group']]
        self.assertLessEqual(sum(weights), 1.005)

    def test_one_group_cannot_fake_three_independent_positions(self):
        data = model()
        for scanner in data['scanners']:
            scanner['group'] = 'one-location'
        result = p.PositionEngine().solve(data, observations(data, (3, 3)), 100, Event())['beacon-a']
        self.assertEqual(result['status'], 'insufficient_geometry')
        self.assertIsNone(result['x'])
        self.assertEqual(result['effective_contributors'], 1)
        with self.assertRaisesRegex(ValueError, 'independent'):
            cal.fit(data, samples(data))

    def test_stale_and_missing_members_do_not_inflate_group(self):
        scanners = model()['scanners'][:2]
        for scanner in scanners:
            scanner['group'] = 'cluster'
        weights = rg.receiver_weights(scanners, {'0': 1, '1': .1})
        self.assertAlmostEqual(sum(weights.values()), 1)
        self.assertGreater(weights['0'], weights['1'])
        self.assertEqual(rg.receiver_weights(scanners[:1]), {'0': 1})

    def test_group_survives_validation_and_cross_floor_groups_are_rejected(self):
        data = model()
        data['scanners'][0]['group'] = data['scanners'][1]['group'] = 'Switches'
        validated = schema.validate_map(data)
        self.assertEqual(validated['scanners'][1]['group'], 'Switches')
        data['floors'].append({**deepcopy(data['floors'][0]), 'id': 'upper'})
        data['scanners'][1]['floor_id'] = 'upper'
        with self.assertRaisesRegex(ValueError, 'one floor'):
            schema.validate_map(data)

    def test_window_changes_radio_but_blocks_movement_and_legacy_doors_load(self):
        data = model()
        data['floors'][0]['walls'] = [dict(id='w', points=[[5,0],[5,10]], loss=12,
            openings=[dict(kind='window', segment=0, start=.4, end=.6)])]
        wall = schema.validate_map(data)['floors'][0]['walls'][0]
        self.assertEqual(g.crossing((1,5),(9,5),[wall]), 2)
        self.assertTrue(g.crossing((1,5),(9,5),[wall], movement=True))
        del data['floors'][0]['walls'][0]['openings'][0]['kind']
        wall = schema.validate_map(data)['floors'][0]['walls'][0]
        self.assertEqual(wall['openings'][0]['kind'], 'door')
        self.assertFalse(g.crossing((1,5),(9,5),[wall], movement=True))
        data['floors'][0]['walls'][0]['openings'] *= 2
        with self.assertRaisesRegex(ValueError, 'overlap'):
            schema.validate_map(data)

    def test_door_orientation_survives_validation_without_changing_physics(self):
        data = model()
        opening = dict(kind='door', segment=0, start=.4, end=.6, loss=1, passable=True)
        data['floors'][0]['walls'] = [dict(id='w', points=[[5,0],[5,10]], loss=12,
                                        openings=[opening])]
        legacy = schema.validate_map(data)['floors'][0]['walls'][0]['openings'][0]
        self.assertFalse(legacy['hinge_flipped'])
        self.assertFalse(legacy['swing_flipped'])
        for hinge in (False, True):
            for swing in (False, True):
                opening.update(hinge_flipped=hinge, swing_flipped=swing)
                validated = schema.validate_map(schema.validate_map(data))
                wall = validated['floors'][0]['walls'][0]
                self.assertEqual(wall['openings'][0], {**legacy, **opening})
                self.assertEqual(g.crossing((1,5),(9,5),[wall]), 1)
                self.assertFalse(g.crossing((1,5),(9,5),[wall], movement=True))
        for flag in ('hinge_flipped', 'swing_flipped'):
            for value in ('false', 1, None, []):
                invalid = deepcopy(data)
                invalid['floors'][0]['walls'][0]['openings'][0][flag] = value
                with self.assertRaisesRegex(ValueError, 'orientation'):
                    schema.validate_map(invalid)

    def test_calibration_validation_is_invariant_to_copies_in_a_group(self):
        truth = model()
        truth['scanners'][0]['group'] = 'cluster'
        initial = deepcopy(truth)
        initial['targets'][0]['reference_rssi'] = -75
        result = cal.fit(initial, samples(truth))
        for i in range(5):
            truth['scanners'].append({**truth['scanners'][0], 'id': f'copy-{i}'})
        initial = deepcopy(truth)
        initial['targets'][0]['reference_rssi'] = -75
        grouped = cal.fit(initial, samples(truth))
        self.assertTrue(grouped['improved'])
        self.assertEqual(result['before'], grouped['before'])
        self.assertEqual(result['after'], grouped['after'])

        # Slab calibration uses the same group budget across floors.
        truth['floors'].append({**deepcopy(truth['floors'][0]), 'id': 'upper', 'elevation': 3})
        for scanner in truth['scanners']:
            scanner['floor_id'] = 'upper'
        captures = samples(truth)
        for capture in captures:
            capture['readings'] = {scanner['id']: p.prediction((capture['x'],capture['y']),
                {**scanner, '_floor_index':1, '_elevation':3},
                {**truth['floors'][0], '_index':0}, truth['options'], -65)
                for scanner in truth['scanners']}
        truth['options']['floor_loss'] = 20
        result = cal.fit_floor_model(truth, captures)
        self.assertTrue(result['improved'])
        self.assertAlmostEqual(result['floor_loss'], 12, places=2)
