"""Bounded RSSI grid posterior with wall loss, temporal prior and uncertainty."""

from array import array
from collections import OrderedDict
from copy import deepcopy
from dataclasses import replace
from math import ceil, exp, hypot, log10, sqrt
from statistics import median

from .geometry import crossing, inside, search_bounds, spread, walkable


def prediction(point, scanner, floor, options, reference):
    distance = sqrt(
        (point[0] - scanner["x"]) ** 2
        + (point[1] - scanner["y"]) ** 2
        + (
            floor.get("elevation", 0)
            + options["beacon_height"]
            - scanner.get("_elevation", floor.get("elevation", 0))
            - scanner["z"]
        )
        ** 2
    )
    return (
        reference
        + scanner["offset"]
        - 10 * options["path_loss"] * log10(max(0.3, distance))
        - crossing(point, (scanner["x"], scanner["y"]), floor["walls"])
        - options.get("floor_loss", 12)
        * abs(
            floor.get("_index", 0) - scanner.get("_floor_index", floor.get("_index", 0))
        )
    )


def huber(r):
    r = abs(r)
    return 0.5 * r * r if r <= 1.5 else 1.5 * (r - 0.75)


class PositionEngine:
    """Worker-owned state; immutable source snapshots cross the HA thread boundary."""

    def __init__(self, cache_limit=48 * 1024 * 1024):
        self.cache_limit = cache_limit
        self.floor_engines = {}
        self.rssi_windows = {}
        self.cache = OrderedDict()
        self.cache_bytes = 0
        self.history = {}
        self.revision = None

    def grid(self, floor, resolution, margin_percent=0):
        x0, y0, x1, y1 = search_bounds(floor, margin_percent)
        nx = ceil((x1 - x0) / resolution)
        ny = ceil((y1 - y0) / resolution)
        if nx * ny > 20000:
            raise ValueError("Search exceeds grid limit")
        points = []
        for y in range(ny):
            for x in range(nx):
                point = (
                    min(x0 + (x + 0.5) * resolution, x1),
                    min(y0 + (y + 0.5) * resolution, y1),
                )
                if walkable(point, floor, allow_outside=margin_percent > 0):
                    points.append(point)
        return points

    def predictions(self, grid, scanner, floor, options, stop):
        key = (
            self.revision,
            floor["id"],
            scanner["id"],
            options["resolution"],
            options.get("outside_margin", 0),
        )
        if key in self.cache:
            self.cache.move_to_end(key)
            return self.cache[key]
        values = array("f")
        for i, point in enumerate(grid):
            if i % 128 == 0 and stop.is_set():
                return None
            values.append(prediction(point, scanner, floor, options, 0))
        while self.cache and self.cache_bytes + len(values) * 4 > self.cache_limit:
            _, old = self.cache.popitem(last=False)
            self.cache_bytes -= len(old) * 4
        self.cache[key] = values
        self.cache_bytes += len(values) * 4
        return values

    def solve(self, model, snapshot, now, stop):
        revision = (model["revision"], model.get("_source_generation", 0))
        if self.revision != revision:
            self.cache.clear()
            self.cache_bytes = 0
            self.history.clear()
            self.rssi_windows.clear()
            self.floor_engines.clear()
            self.revision = revision
        options = model["options"]
        results = {}
        for target in model["targets"]:
            if stop.is_set():
                break
            if target["floor_id"] is None:
                results[target["id"]] = self.automatic_floor(
                    model, target, snapshot, now, stop
                )
                continue
            floor = deepcopy(
                next(f for f in model["floors"] if f["id"] == target["floor_id"])
            )
            floor["_index"] = next(
                i
                for i, f in enumerate(
                    sorted(model["floors"], key=lambda f: f["elevation"])
                )
                if f["id"] == floor["id"]
            )
            floor_meta = {
                f["id"]: (i, f["elevation"])
                for i, f in enumerate(
                    sorted(model["floors"], key=lambda f: f["elevation"])
                )
            }
            placements = {
                s["id"]: {
                    **s,
                    "_floor_index": floor_meta[s["floor_id"]][0],
                    "_elevation": floor_meta[s["floor_id"]][1],
                }
                for s in model["scanners"]
                if model.get("_auto_floor") or s["floor_id"] == floor["id"]
            }
            obs = [
                o
                for o in snapshot.observations
                if o.target_id == target["id"]
                and o.scanner_id in placements
                and now - o.stamp <= options["max_age"]
            ]
            old = self.history.get(target["id"])
            base = {
                "target_id": target["id"],
                "floor_id": floor["id"],
                "x": None,
                "y": None,
                "area": None,
                "area_id": None,
                "uncertainty": None,
                "quality": "unknown",
                "contributors": len(obs),
                "age": None,
                "map_revision": model["revision"],
                "trail": [],
                "modes": [],
            }
            if not obs:
                base["status"] = "stale" if old else "no_data"
                results[target["id"]] = base
                continue
            stamp = max(o.stamp for o in obs)
            age = max(0, now - stamp)
            base["age"] = round(age, 1)
            signature = tuple(sorted((o.scanner_id, o.stamp) for o in obs))
            if old and signature == old["signature"]:
                results[target["id"]] = {**old["result"], "age": round(age, 1)}
                continue
            filtered = []
            for observation in obs:
                key = (observation.target_id, observation.scanner_id)
                window = [
                    pair
                    for pair in self.rssi_windows.get(key, [])
                    if now - pair[0] <= options["max_age"]
                ]
                if not window or observation.stamp > window[-1][0]:
                    window.append((observation.stamp, observation.rssi))
                window = window[-3:]
                self.rssi_windows[key] = window
                filtered.append(
                    replace(observation, rssi=median(value for _, value in window))
                )
            obs = filtered
            grid = self.grid(
                floor, options["resolution"], options.get("outside_margin", 0)
            )
            if not grid:
                base["status"] = "no_walkable_space"
                results[target["id"]] = base
                continue
            predicted = []
            for o in obs:
                values = self.predictions(
                    grid, placements[o.scanner_id], floor, options, stop
                )
                if values is None:
                    return results
                predicted.append((o, values))
            scores = []
            previous = old["result"] if old else None
            dt = stamp - old["stamp"] if old else 999
            use_prior = (
                previous
                and previous["x"] is not None
                and 0 < dt < options["max_age"]
                and previous["status"] in ("tracking", "uncalibrated")
            )
            sigma = max(1.0, options["max_speed"] * dt) if use_prior else 0
            for index, point in enumerate(grid):
                if index % 128 == 0 and stop.is_set():
                    return results
                cost = 0.0
                for o, values in predicted:
                    weight = max(0.1, 1 - (now - o.stamp) / options["max_age"])
                    cost += weight * huber(
                        (o.rssi - (values[index] + target["reference_rssi"]))
                        / options["noise"]
                    )
                if use_prior:
                    distance = hypot(point[0] - previous["x"], point[1] - previous["y"])
                    cost += min(8, 0.5 * (distance / sigma) ** 2)
                    if crossing(
                        (previous["x"], previous["y"]),
                        point,
                        floor["walls"],
                        movement=True,
                    ):
                        cost += 4
                scores.append(cost)
            best = min(range(len(grid)), key=scores.__getitem__)
            minimum = scores[best]
            weights = [exp(min(0, minimum - score)) for score in scores]
            total = sum(weights)
            order = sorted(range(len(grid)), key=lambda i: weights[i], reverse=True)
            bestpoint = grid[best]
            mass = 0.0
            region = []
            for index in order:
                region.append(grid[index])
                mass += weights[index] / total
                if mass >= 0.8:
                    break
            uncertainty = (
                max(hypot(p[0] - bestpoint[0], p[1] - bestpoint[1]) for p in region)
                + options["resolution"]
            )
            alternatives = [
                i
                for i in order[: max(1, len(order) // 3)]
                if hypot(grid[i][0] - bestpoint[0], grid[i][1] - bestpoint[1])
                > max(2, options["resolution"] * 3)
                and scores[i] - minimum < 0.35
            ]
            enough = spread([placements[o.scanner_id] for o in obs])
            status = (
                "insufficient_geometry"
                if not enough
                else "ambiguous"
                if alternatives
                else "tracking"
            )
            if status == "tracking" and not target["calibrated"]:
                status = "uncalibrated"
            # Local refinement affects display point only; posterior uncertainty stays conservative.
            if len(obs) >= 3:
                step = options["resolution"] / 2
                refined = [
                    (bestpoint[0] + dx * step, bestpoint[1] + dy * step)
                    for dx in (-1, 0, 1)
                    for dy in (-1, 0, 1)
                ]
                x0, y0, x1, y1 = search_bounds(floor, options.get("outside_margin", 0))
                refined = [
                    p
                    for p in refined
                    if x0 <= p[0] <= x1
                    and y0 <= p[1] <= y1
                    and walkable(
                        p, floor, allow_outside=options.get("outside_margin", 0) > 0
                    )
                ]

                def local_cost(p):
                    cost = sum(
                        max(0.1, 1 - (now - o.stamp) / options["max_age"])
                        * huber(
                            (
                                o.rssi
                                - prediction(
                                    p,
                                    placements[o.scanner_id],
                                    floor,
                                    options,
                                    target["reference_rssi"],
                                )
                            )
                            / options["noise"]
                        )
                        for o in obs
                    )
                    if use_prior:
                        cost += min(
                            8,
                            0.5
                            * (
                                hypot(p[0] - previous["x"], p[1] - previous["y"])
                                / sigma
                            )
                            ** 2,
                        )
                        if crossing(
                            (previous["x"], previous["y"]),
                            p,
                            floor["walls"],
                            movement=True,
                        ):
                            cost += 4
                    return cost

                if refined:
                    bestpoint = min(refined, key=local_cost)
            room_masses = [
                (
                    sum(
                        weights[i] for i, p in enumerate(grid) if inside(p, r["points"])
                    )
                    / total,
                    r,
                )
                for r in floor["rooms"]
            ]
            room = max(room_masses, key=lambda x: x[0]) if room_masses else None
            old_room = next(
                (
                    r
                    for r in room_masses
                    if previous
                    and r[1]["id"] == previous.get("room_id")
                    and r[0] > 0.45
                ),
                None,
            )
            if old_room and (not room or room[0] < 0.8):
                room = old_room
            trail = (
                list(old["result"]["trail"]) if old and dt < options["max_age"] else []
            )
            if enough:
                trail.append([round(bestpoint[0], 2), round(bestpoint[1], 2)])
            limit = options["trail_length"]
            trail = trail[-limit:] if limit else []
            base.update(
                status=status,
                outside_map=(
                    not (
                        0 <= bestpoint[0] <= floor["width"]
                        and 0 <= bestpoint[1] <= floor["height"]
                    )
                )
                if enough
                else None,
                x=round(bestpoint[0], 2) if enough else None,
                y=round(bestpoint[1], 2) if enough else None,
                uncertainty=round(uncertainty, 2),
                quality="low"
                if status != "tracking" or uncertainty > 4
                else "moderate"
                if uncertainty > 2
                else "good",
                room_id=room[1]["id"]
                if room and (room[0] > 0.65 or room is old_room)
                else None,
                area=room[1]["name"]
                if room and (room[0] > 0.65 or room is old_room)
                else None,
                area_id=room[1]["area_id"]
                if room and (room[0] > 0.65 or room is old_room)
                else None,
                trail=trail,
                modes=[
                    [round(grid[i][0], 2), round(grid[i][1], 2)]
                    for i in ([best] + alternatives[:1])
                ],
                model_cost=round(minimum / max(1, len(obs)), 4),
                residual_rms=round(
                    sqrt(
                        sum(
                            (
                                o.rssi
                                - prediction(
                                    bestpoint,
                                    placements[o.scanner_id],
                                    floor,
                                    options,
                                    target["reference_rssi"],
                                )
                            )
                            ** 2
                            for o in obs
                        )
                        / len(obs)
                    ),
                    2,
                ),
            )
            self.history[target["id"]] = {
                "signature": signature,
                "stamp": stamp,
                "result": base,
            }
            results[target["id"]] = base
        return results

    def automatic_floor(self, model, target, snapshot, now, stop):
        unknown = {
            "target_id": target["id"],
            "floor_id": None,
            "x": None,
            "y": None,
            "area": None,
            "area_id": None,
            "uncertainty": None,
            "quality": "unknown",
            "contributors": 0,
            "age": None,
            "map_revision": model["revision"],
            "trail": [],
            "modes": [],
            "status": "unknown_floor",
        }
        if not model["options"].get("floor_loss_calibrated"):
            return unknown
        candidates = []
        for floor in model["floors"]:
            if stop.is_set():
                return unknown
            ids = {s["id"] for s in model["scanners"] if s["floor_id"] == floor["id"]}
            heard = {
                o.scanner_id
                for o in snapshot.observations
                if o.target_id == target["id"]
                and o.scanner_id in ids
                and now - o.stamp <= model["options"]["max_age"]
            }
            if len(heard) < 3:
                continue
            key = floor["id"]
            if key not in self.floor_engines:
                self.floor_engines[key] = PositionEngine(cache_limit=2 * 1024 * 1024)
            candidate = {
                **model,
                "targets": [{**target, "floor_id": floor["id"]}],
                "_auto_floor": True,
            }
            value = (
                self.floor_engines[key]
                .solve(candidate, snapshot, now, stop)
                .get(target["id"], {})
            )
            if "model_cost" in value:
                candidates.append(value)
        if len(candidates) < 2:
            return unknown
        candidates.sort(key=lambda p: p["model_cost"])
        best = candidates[0]
        if candidates[1]["model_cost"] - best["model_cost"] < 0.5:
            unknown.update(
                status="ambiguous_floor",
                contributors=best["contributors"],
                age=best["age"],
            )
            return unknown
        return {**best, "floor_selection": "automatic"}
