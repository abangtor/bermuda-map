"""Small deterministic regressions for radio walls and continuity, not RF accuracy claims."""
from copy import deepcopy
from dataclasses import replace
from math import dist
import random
from threading import Event
import unittest

from test_positioning import model, observations, p, m, schema
from bermuda_map.tracking import NavigationGrid, touches


def wall_map(door=False):
    data = model()
    data['floors'][0]['walls'] = [dict(id='divider', points=[[5,0],[5,10]],
        material='brick', loss=12, thickness=.15, openings=[
            dict(segment=0,start=.3,end=.5,loss=1,passable=True)] if door else [])]
    return data


def navigation(data):
    f = data['floors'][0]
    engine = p.PositionEngine()
    return NavigationGrid(engine.grid(f,.5,data['options']['outside_margin']),f,.5,data['options']['outside_margin'],Event())


class TrackingTests(unittest.TestCase):
    def test_doors_are_real_routes_not_soft_wall_penalties(self):
        data = wall_map()
        nav = navigation(data)
        closed = nav.reachable((3,4),20,Event())
        self.assertTrue(all(nav.points[i][0]<5 for i in closed))
        data = wall_map(True)
        nav = navigation(data)
        opened = nav.reachable((3,4),20,Event())
        other = min((i for i in opened if nav.points[i][0]>7), key=opened.get)
        route = [(3,4)]+nav.route(other)
        self.assertTrue(all(nav.clear(a,b) for a,b in zip(route,route[1:])))
        data['floors'][0]['walls'][0]['openings'][0]['passable'] = False
        nav = navigation(data)
        self.assertFalse(nav.clear((4,4),(6,4)))
        self.assertTrue(touches((4,10),(6,10),(5,0),(5,10)))
        self.assertTrue(touches((5,2),(5,8),(5,0),(5,10)))

    def test_thin_exclusions_and_diagonal_corner_cutting_are_blocked(self):
        data = model()
        data['floors'][0]['excluded'] = [[[4.99,0],[5.01,0],[5.01,10],[4.99,10]]]
        nav = navigation(data)
        self.assertFalse(nav.clear((4.75,4.75),(5.25,5.25)))
        self.assertTrue(all(nav.points[i][0]<5 for i in nav.reachable((3,4),20,Event())))
        data = model()
        data['floors'][0]['walkable'] = [[[0,0],[5.01,0],[5.01,10],[0,10]],
            [[4.99,0],[10,0],[10,10],[4.99,10]]]
        self.assertTrue(navigation(data).clear((4.75,4.75),(5.25,5.25)))
        data['floors'][0]['walkable'][0][1][0] = 4.99
        data['floors'][0]['walkable'][0][2][0] = 4.99
        data['floors'][0]['walkable'][1][0][0] = 5.01
        data['floors'][0]['walkable'][1][3][0] = 5.01
        self.assertFalse(navigation(data).clear((4.75,4.75),(5.25,5.25)))

    def test_radio_wall_loss_actually_changes_inference(self):
        data = wall_map()
        truth = (3,4)
        snapshot = observations(data,truth)
        wall = p.PositionEngine().solve(data,snapshot,100,Event())['beacon-a']
        no_walls = deepcopy(data)
        no_walls['floors'][0]['walls'] = []
        ignored = p.PositionEngine().solve(no_walls,snapshot,100,Event())['beacon-a']
        self.assertLess(dist((wall['x'],wall['y']),truth),.75)
        self.assertGreater(dist((ignored['x'],ignored['y']),truth),1)
        self.assertEqual(wall['walls_used'],1)
        self.assertEqual(wall['wall_loss_max'],12)
        self.assertEqual({d['wall_loss'] for d in wall['scanner_diagnostics']},{0,12})

    def test_stationary_noisy_signal_is_not_a_wandering_dot(self):
        data = wall_map()
        data['options']['noise'] = 6
        engine = p.PositionEngine()
        rng = random.Random(42)
        tracked, independent = [], []
        for n in range(24):
            snapshot = observations(data,(3,4),100+n)
            obs = tuple(replace(o,rssi=o.rssi+rng.gauss(0,5)+(14 if n%8==0 and i==1 else 0)) for i,o in enumerate(snapshot.observations))
            snapshot = m.SourceSnapshot(obs,4,1)
            for estimator,points in ((engine,tracked),(p.PositionEngine(),independent)):
                r = estimator.solve(data,snapshot,101+n,Event())['beacon-a']
                if r['x'] is not None:
                    points.append((r['x'],r['y']))
        travel = lambda points: sum(dist(a,b) for a,b in zip(points,points[1:]))
        self.assertLess(travel(tracked),travel(independent)/2)
        self.assertLess(travel(tracked),8)
        self.assertTrue(all(x<5 for x,y in tracked))
        self.assertLess(dist(tracked[-1],(3,4)),2.5)

    def test_unreachable_jump_needs_fresh_consistent_evidence_not_repeats(self):
        data = wall_map()
        engine = p.PositionEngine()
        outputs = []
        for n in range(10):
            snapshot = observations(data,(3,4) if n<3 else (8,4),100+n)
            r = engine.solve(data,snapshot,101+n,Event())['beacon-a']
            outputs.append(r)
            if r['status']=='reacquiring':
                self.assertIsNone(r['x'])
                self.assertFalse(r['trail'])
                before = r['recovery_updates']
                repeat = engine.solve(data,snapshot,101+n+.1,Event())['beacon-a']
                self.assertEqual(repeat['recovery_updates'],before)
        self.assertTrue(any(r['status']=='reacquiring' for r in outputs))
        self.assertTrue(any(r['tracking_state']=='reacquired' for r in outputs))
        self.assertGreater(outputs[-1]['x'],6)
        first = next(r for r in outputs if r['tracking_state']=='reacquired')
        self.assertEqual(len(first['trail']),1)  # no line teleporting through a wall

    def test_real_motion_can_pass_through_door_and_async_updates_keep_prior(self):
        data = wall_map(True)
        engine = p.PositionEngine()
        results = []
        for n in range(18):
            point = (min(8,3+max(0,n-3)*.5),4)
            r = engine.solve(data,observations(data,point,100+n),101+n,Event())['beacon-a']
            results.append(r)
        self.assertGreater(results[-1]['x'],6.5)
        self.assertLess(dist((results[-1]['x'],results[-1]['y']),(8,4)),1.5)
        self.assertFalse(any(r['tracking_state']=='reacquired' for r in results))
        nav = navigation(data)
        for a,b in zip(results[-1]['trail'],results[-1]['trail'][1:]):
            self.assertTrue(nav.clear(a,b))
        # Only an older scanner updates; latest stamp is unchanged, but prior stays active.
        snap = observations(data,(8,4),120)
        snap = m.SourceSnapshot(tuple(replace(o,stamp=119 if i else 120) for i,o in enumerate(snap.observations)),4,1)
        engine.solve(data,snap,121,Event())
        new = m.SourceSnapshot(tuple(replace(o,stamp=119.5) if i==1 else o for i,o in enumerate(snap.observations)),4,1)
        r = engine.solve(data,new,121.5,Event())['beacon-a']
        self.assertEqual(r['tracking_state'],'map_constrained')
        self.assertEqual(r['new_readings'],1)

    def test_old_receivers_cannot_turn_one_fresh_scanner_into_a_position(self):
        data = wall_map()
        snapshot = observations(data,(3,4),100)
        snapshot = m.SourceSnapshot(tuple(replace(o,stamp=100 if i==0 else 88)
            for i,o in enumerate(snapshot.observations)),4,1)
        r = p.PositionEngine().solve(data,snapshot,101,Event())['beacon-a']
        self.assertEqual(r['effective_contributors'],1)
        self.assertIsNone(r['x'])
        self.assertEqual(r['status'],'insufficient_geometry')

    def test_outside_search_and_revision_and_cancellation_remain_safe(self):
        data = model()
        data['options']['outside_margin'] = 100
        data['floors'][0]['walkable'] = [[[0,0],[10,0],[10,10],[0,10]]]
        nav = navigation(data)
        self.assertTrue(nav.clear((.25,4),(-.25,4)))
        engine = p.PositionEngine()
        engine.solve(data,observations(data,(3,4)),100,Event())
        data['revision'] += 1
        data['floors'][0]['walls'] = wall_map()['floors'][0]['walls']
        engine.solve(data,observations(data,(3,4),101),102,Event())
        self.assertIsNotNone(engine.navigation)
        self.assertFalse(next(iter(engine.navigation.values())).clear((3,4),(8,4)))
        stop = Event();stop.set()
        self.assertEqual(p.PositionEngine().solve(data,observations(data,(3,4)),100,stop),{})
        self.assertEqual(schema.options({})['reacquire_updates'],3)
        with self.assertRaises(ValueError):schema.options({'reacquire_updates':2.5})
        with self.assertRaises(ValueError):schema.options({'tracking_memory':0})
