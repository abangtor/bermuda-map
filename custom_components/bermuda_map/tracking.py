"""Bounded map-constrained Bayesian motion, independent of HA and radio scoring."""

from collections import defaultdict
from heapq import heappop, heappush
from math import ceil, exp, floor, hypot

from .geometry import cross, intersect, sub, walkable


def touches(a, b, c, d):
    """Closed intersection: endpoints/collinear walls must not become teleport gaps."""
    r, s = sub(b, a), sub(d, c)
    den = cross(r, s)
    if abs(den) > 1e-9:
        t, u = cross(sub(c, a), s) / den, cross(sub(c, a), r) / den
        return -1e-8 <= t <= 1 + 1e-8 and -1e-8 <= u <= 1 + 1e-8
    if abs(cross(sub(c, a), r)) > 1e-8:
        return False
    # Includes a == b, so point-on-wall checks use the same closed convention.
    if hypot(*r) < 1e-9:
        return abs(cross(sub(a, c), s)) < 1e-8 and all(
            min(c[i], d[i]) - 1e-8 <= a[i] <= max(c[i], d[i]) + 1e-8 for i in (0, 1)
        )
    return all(max(min(a[i], b[i]), min(c[i], d[i])) <=
               min(max(a[i], b[i]), max(c[i], d[i])) + 1e-8 for i in (0, 1))


def barriers(walls):
    """Subtract passable door intervals, independently of their radio loss/material."""
    result = []
    for wall in walls:
        for index, (a, b) in enumerate(zip(wall['points'], wall['points'][1:])):
            openings = sorted((o['start'], o['end']) for o in wall.get('openings', [])
                              if o['segment'] == index and o['passable'])
            start = 0.0
            for low, high in openings + [(1.0, 1.0)]:
                if low > start:
                    result.append((tuple(a[i] + (b[i] - a[i]) * start for i in (0, 1)),
                                   tuple(a[i] + (b[i] - a[i]) * low for i in (0, 1))))
                start = max(start, high)
    return result


class NavigationGrid:
    """Lazy eight-neighbour graph; walls, excluded polygons and walkable gaps block edges."""

    def __init__(self, points, floor_map, resolution, margin, stop):
        self.floor = floor_map
        self.margin = margin
        self.resolution = resolution
        self.bin_size = max(1.0, resolution * 4)
        self.bins = defaultdict(list)
        self.global_segments = []
        self.edges = {}
        # Polygon boundaries also prevent jumping across a thin excluded/nonwalkable gap.
        segments = [(a,b,False) for a,b in barriers(floor_map['walls'])]
        for polygon in floor_map['excluded']:
            segments.extend((a,b,False) for a,b in zip(polygon, polygon[1:] + polygon[:1]))
        for polygon in floor_map['walkable']:
            segments.extend((a,b,True) for a,b in zip(polygon, polygon[1:] + polygon[:1]))
        # Leaving the frame changes walkable-polygon rules when off-map search is on.
        if margin:
            w,h = floor_map['width'],floor_map['height']
            frame = [(0,0),(w,0),(w,h),(0,h)]
            segments.extend((a,b,True) for a,b in zip(frame,frame[1:]+frame[:1]))
        bucket_entries = 0
        for a, b, boundary in segments:
            keys = self.keys(a, b)
            if keys is None or bucket_entries + len(keys) > 200000:
                self.global_segments.append((a, b, boundary))
            else:
                for key in keys:
                    self.bins[key].append((a, b, boundary))
                bucket_entries += len(keys)
        self.points = []
        for i, point in enumerate(points):
            if i % 128 == 0 and stop.is_set():
                break
            # Polygon boundary nodes are conservatively omitted too.
            if self.clear(point, point):
                self.points.append(point)
        xs = {v: i for i, v in enumerate(sorted({p[0] for p in points}))}
        ys = {v: i for i, v in enumerate(sorted({p[1] for p in points}))}
        self.cells = [(xs[p[0]], ys[p[1]]) for p in self.points]
        self.indices = {cell: i for i, cell in enumerate(self.cells)}

    def keys(self, a, b):
        low = [floor((min(a[i], b[i]) - 1e-7) / self.bin_size) for i in (0, 1)]
        high = [floor((max(a[i], b[i]) + 1e-7) / self.bin_size) for i in (0, 1)]
        if (high[0] - low[0] + 1) * (high[1] - low[1] + 1) > 128:
            return None
        return [(x, y) for x in range(low[0], high[0] + 1) for y in range(low[1], high[1] + 1)]

    def clear(self, a, b):
        if not all(walkable(p, self.floor, allow_outside=self.margin > 0)
                   for p in (a, b, ((a[0]+b[0])/2, (a[1]+b[1])/2))):
            return False
        keys = self.keys(a, b)
        segments = (list(self.global_segments) + [s for key in keys for s in self.bins.get(key, ())]) if keys is not None else None
        if segments is None:
            segments = list(self.global_segments) + [s for bucket in self.bins.values() for s in bucket]
        fractions = {0.0,1.0}
        for c,d,boundary in segments:
            if boundary:
                hit = intersect(a,b,c,d)
                if hit is not None:
                    fractions.add(hit[0])
            elif touches(a,b,c,d):
                return False
        fractions = sorted(fractions)
        # Test every interval, not a few samples: union-of-walkable polygons may
        # overlap or have a gap much thinner than the positioning resolution.
        return all(walkable(tuple(a[i]+(b[i]-a[i])*(low+high)/2 for i in (0,1)),
                            self.floor,allow_outside=self.margin>0)
                   for low,high in zip(fractions,fractions[1:]))

    def neighbours(self, index):
        if index not in self.edges:
            x, y = self.cells[index]
            p = self.points[index]
            self.edges[index] = tuple((j, hypot(p[0]-self.points[j][0], p[1]-self.points[j][1]))
                for dx, dy in ((-1,0),(1,0),(0,-1),(0,1),(-1,-1),(-1,1),(1,-1),(1,1))
                if (j := self.indices.get((x+dx,y+dy))) is not None
                and self.clear(p, self.points[j]))
        return self.edges[index]

    def reachable(self, anchor, budget, stop):
        candidates = sorted(range(len(self.points)), key=lambda i: hypot(self.points[i][0]-anchor[0], self.points[i][1]-anchor[1]))
        start = next((i for i in candidates if self.clear(anchor, self.points[i])), None)
        if start is None:
            return {}
        initial = hypot(self.points[start][0]-anchor[0], self.points[start][1]-anchor[1])
        if initial > budget:
            return {}
        distances, queue = {start: initial}, [(initial, start)]
        self.parents = {start: None}
        visited = 0
        while queue:
            distance, index = heappop(queue)
            if distance != distances[index]:
                continue
            visited += 1
            if visited % 128 == 0 and stop.is_set():
                return {}
            for j, length in self.neighbours(index):
                new = distance + length
                if new <= budget and new < distances.get(j, float('inf')):
                    distances[j] = new
                    self.parents[j] = index
                    heappush(queue, (new, j))
        return distances

    def route(self, index):
        result = []
        while index is not None:
            result.append(self.points[index])
            index = self.parents.get(index)
        return list(reversed(result))

    def prior(self, old_weights, distances, dt, memory, stop):
        """Sparse histogram diffusion plus conservative reachable-space exploration.

        No probability travels through a blocked edge. Restrict displayed continuity
        to paths from the previous anchor, even when earlier hypotheses span rooms.
        """
        values = {i: old_weights[i] for i in distances if old_weights[i] > 1e-12}
        for _ in range(min(8, max(1, ceil(dt * 2)))):
            if stop.is_set():
                return {}
            updated = defaultdict(float)
            for i, value in values.items():
                neighbours = [(j, length) for j, length in self.neighbours(i) if j in distances]
                updated[i] += value * (0.6 if neighbours else 1)
                for j, _length in neighbours:
                    updated[j] += value * 0.4 / len(neighbours)
            # Bounded support, while reachable-space exploration retains recovery routes.
            values = dict(sorted(updated.items(), key=lambda p:p[1], reverse=True)[:2048])
        mass = sum(values.values()) or 1
        sigma = max(self.resolution, dt / memory)
        exploration = {i: exp(-0.5 * (d / max(sigma, .1)) ** 2) for i,d in distances.items()}
        total = sum(exploration.values()) or 1
        return {i: 0.85 * values.get(i, 0) / mass + 0.15 * value / total
                for i, value in exploration.items()}
