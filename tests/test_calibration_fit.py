"""Calibration regressions; synthetic data only, no HA or radio access."""
from copy import deepcopy
from unittest import TestCase
from unittest.mock import patch

from test_positioning import model, observations, cal, p


def samples(truth):
    return [dict(x=x, y=y, floor_id='ground', target_id='beacon-a',
                 readings={o.scanner_id: o.rssi for o in observations(truth, (x, y)).observations})
            for x, y in ((2, 2), (8, 2), (2, 8), (8, 8), (5, 5), (3, 6))]


class CalibrationFitTests(TestCase):
    def test_live_ambiguity_policy_does_not_block_static_validation(self):
        truth = model()
        initial = deepcopy(truth)
        initial['targets'][0]['reference_rssi'] = -95
        with patch.object(p.PositionEngine, 'solve', side_effect=AssertionError('live policy used')):
            result = cal.fit(initial, samples(truth))
        self.assertTrue(result['improved'])
        self.assertLess(result['after']['median_rssi_error'], .15)
        self.assertEqual(result['validation'], 'static_same_floor_radio_grid')
        self.assertEqual(initial['targets'][0]['reference_rssi'], -95)

    def test_recalibration_preserves_reference_scanner(self):
        truth = model()
        truth['scanners'][0]['offset'] = 9
        initial = deepcopy(truth)
        initial['targets'][0]['reference_rssi'] -= 8
        result = cal.fit(initial, samples(truth))
        self.assertTrue(result['improved'])
        self.assertEqual(result['map']['scanners'][0]['offset'], 9)

    def test_already_correct_fit_stays_rejected_with_reason(self):
        truth = model()
        result = cal.fit(truth, samples(truth))
        self.assertFalse(result['improved'])
        self.assertIn('current model may already fit', result['reason'])
        self.assertEqual(truth, model())

    def test_repeated_spots_stay_in_one_split(self):
        truth = model()
        points = samples(truth)
        points.extend([deepcopy(points[0]), deepcopy(points[1])])
        result = cal.fit(truth, points)
        self.assertEqual(result['train_points'], 5)
        self.assertEqual(result['holdout_points'], 3)

    def test_bad_holdout_still_blocks_application(self):
        truth = model()
        initial = deepcopy(truth)
        initial['targets'][0]['reference_rssi'] -= 8
        points = samples(truth)
        # Holdout readings contradict the training correction: a fit must not
        # pass simply because its training residuals improved.
        for i in (0, 3):
            points[i]['readings'] = {sid: value - 20 for sid, value in points[i]['readings'].items()}
        result = cal.fit(initial, points)
        self.assertFalse(result['improved'])
        self.assertIn('held-out', result['reason'])
