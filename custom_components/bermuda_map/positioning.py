"""Robust RSSI likelihood and map-constrained sequential histogram tracking."""

from array import array
from collections import OrderedDict
from copy import deepcopy
from dataclasses import replace
from math import ceil, exp, hypot, log, log10, log1p, sqrt
from statistics import median

from .geometry import crossing, inside, search_bounds, spread, walkable
from .tracking import NavigationGrid
from .receiver_groups import receiver_weights, independent_receivers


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



class PositionEngine:
    """Worker-owned state; immutable source snapshots cross the HA thread boundary."""

    def __init__(self, cache_limit=48 * 1024 * 1024):
        self.cache_limit = cache_limit
        self.floor_engines = {}
        self.navigation = {}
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
            self.navigation.clear()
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
            previous_stamps = dict(old["signature"]) if old else {}
            new_readings = sum(o.stamp > previous_stamps.get(o.scanner_id, 0) for o in obs)
            filtered, noise = [], {}
            memory = options.get("tracking_memory", 3.0)
            for observation in obs:
                key = (observation.target_id, observation.scanner_id)
                state = self.rssi_windows.get(key, {})
                window = [pair for pair in state.get("samples", [])
                          if now - pair[0] <= min(options["max_age"], 4.0)]
                if not window or observation.stamp > window[-1][0]:
                    window.append((observation.stamp, observation.rssi))
                window = window[-5:]
                center = median(value for _, value in window)
                jitter = 1.4826 * median(abs(value-center) for _,value in window)
                delta = observation.stamp - state.get("stamp", observation.stamp - 10)
                alpha = 1 - exp(-max(0, delta) / max(.25, memory / 3))
                estimate = state.get("filtered", center)
                if delta > 0:
                    estimate += alpha * (center - estimate)
                self.rssi_windows[key] = dict(samples=window, stamp=observation.stamp,
                                              filtered=estimate)
                noise[observation.scanner_id] = sqrt(options["noise"] ** 2 + min(15, jitter) ** 2)
                filtered.append(replace(observation, rssi=estimate))
            obs = filtered
            key = (floor["id"], options["resolution"], options.get("outside_margin", 0))
            if key not in self.navigation:
                points = self.grid(floor, options["resolution"], options.get("outside_margin", 0))
                navigation = NavigationGrid(points, floor, options["resolution"],
                    options.get("outside_margin", 0), stop)
                if stop.is_set():
                    return results
                self.navigation[key] = navigation
            nav = self.navigation[key]
            grid = nav.points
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
            previous = old["result"] if old else None
            anchor = old.get("anchor") if old else None
            dt = max(.05, now - old["clock"]) if old else 999
            use_prior = bool(anchor and old.get("posterior") is not None
                and dt < options["max_age"] and now-old["stamp"] < options["max_age"])
            reliability = {o.scanner_id: exp(-max(0, now-o.stamp) / max(1, options["max_age"] / 2)) for o in obs}
            receivers = [placements[o.scanner_id] for o in obs]
            grouped_weights = receiver_weights(receivers, reliability)
            age_weights = [grouped_weights[o.scanner_id] for o in obs]
            independent = independent_receivers(receivers, reliability, minimum=.35)
            new_groups = independent_receivers([placements[o.scanner_id] for o in obs
                if o.stamp > previous_stamps.get(o.scanner_id, 0)])
            group_count = len(independent_receivers(receivers))

            def radio_cost(values):
                residuals = [o.rssi-v-target["reference_rssi"] for o,v in zip(obs, values)]
                # A tightly regularized common power offset absorbs modest body/orientation
                # changes; it must not explain away the scanner-to-scanner wall pattern.
                bias = max(-6, min(6, sum(w*max(-12, min(12, r)) for w,r in zip(age_weights,residuals)) /
                    (sum(age_weights) + (options["noise"] / 3) ** 2))) if group_count>=4 else 0
                cost = .5 * (bias / 3) ** 2
                cost += sum(w * 2.5 * log1p(((r-bias)/noise[o.scanner_id]) ** 2 / 4)
                            for o,w,r in zip(obs,age_weights,residuals))
                return cost, bias

            radio_scores = []
            for index in range(len(grid)):
                if index % 128 == 0 and stop.is_set():
                    return results
                radio_scores.append(radio_cost([values[index] for _,values in predicted])[0])
            global_best = min(range(len(grid)), key=radio_scores.__getitem__)
            distances, prior = {}, {}
            recovery = None
            reacquiring = False
            reacquired = False
            if use_prior:
                budget = max(options["resolution"] * 1.5, options["max_speed"] * dt)
                distances = nav.reachable(anchor, budget, stop)
                prior = nav.prior(old["posterior"], distances, dt, memory, stop)
                if stop.is_set():
                    return results
                local_best = min(distances, key=radio_scores.__getitem__) if distances else None
                mismatch = local_best is None or (global_best not in distances and
                    radio_scores[local_best] - radio_scores[global_best] > max(2.5, group_count*.5))
                if mismatch:
                    point = grid[global_best]
                    last = old.get("recovery")
                    consistent = last and hypot(point[0]-last["point"][0],point[1]-last["point"][1]) < max(2,options["resolution"]*3)
                    recovery = {"point": point, "count": last["count"] if consistent else 0,
                                "since": last["since"] if consistent else now}
                    if len(new_groups) >= min(2,group_count):
                        recovery["count"] += 1
                    reacquired = (recovery["count"] >= options.get("reacquire_updates",3)
                                  and now-recovery["since"] >= 2 and len(independent)>=3)
                    if reacquired:
                        use_prior = False
                        recovery = None
                    else:
                        reacquiring = True
            # Only the fraction of genuinely new receiver observations reinforces history.
            novelty = max(1 / max(1,group_count), len(new_groups) / max(1,group_count))
            scores = [score * novelty - log(max(prior.get(i,0),1e-300))
                      if use_prior and i in distances else
                      float("inf") if use_prior else score
                      for i,score in enumerate(radio_scores)]
            if use_prior and not distances:
                # No legal continuation: do not produce a through-wall jump while waiting.
                scores = list(radio_scores)
                reacquiring = True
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
            usable = independent
            enough = spread(usable)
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

                if use_prior and distances:
                    refined = [p for p in refined if nav.clear(bestpoint,p)
                        and nav.clear(anchor,p)
                        and hypot(p[0]-anchor[0],p[1]-anchor[1]) <= budget]
                else:
                    refined = [p for p in refined if nav.clear(bestpoint,p)]
                if refined:
                    # Keep temporal posterior's winning cell; refine only locally, never
                    # shortcut a doorway or hop a wall to improve the radio residual.
                    bestpoint = min(refined, key=lambda p: radio_cost([
                        prediction(p,placements[o.scanner_id],floor,options,0) for o in obs])[0])
            # Motion smoothing cannot turn uncertain radio data into false precision.
            radio_minimum = radio_scores[global_best]
            radio_weights = [exp(min(0,radio_minimum-value)) for value in radio_scores]
            radio_mass, radio_region = 0.0, []
            radio_total = sum(radio_weights)
            for i in sorted(range(len(grid)), key=radio_weights.__getitem__, reverse=True):
                radio_region.append(grid[i])
                radio_mass += radio_weights[i]
                if radio_mass >= radio_total * .8:
                    break
            uncertainty = max(uncertainty, max(hypot(q[0]-bestpoint[0],q[1]-bestpoint[1])
                for q in radio_region) + options["resolution"])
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
            if reacquired:
                trail = []
            if enough and not reacquiring and use_prior and best in distances and not nav.clear(anchor,bestpoint):
                trail.extend([round(x,2),round(y,2)] for x,y in nav.route(best))
            if enough and not reacquiring:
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
                if enough and not reacquiring
                else None,
                x=round(bestpoint[0], 2) if enough and not reacquiring else None,
                y=round(bestpoint[1], 2) if enough and not reacquiring else None,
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
                model_cost=round(radio_scores[best] / max(1, sum(age_weights)), 4),
                tracking_state="reacquiring" if reacquiring else "reacquired" if reacquired else "map_constrained" if use_prior else "initializing",
                walls_used=len(floor["walls"]),
                wall_loss_max=round(max(crossing(bestpoint,(placements[o.scanner_id]["x"],placements[o.scanner_id]["y"]),floor["walls"]) for o in obs),2),
                radio_bias=round(radio_cost([prediction(bestpoint,placements[o.scanner_id],floor,options,0) for o in obs])[1],2),
                scanner_diagnostics=[{
                    "scanner_id": o.scanner_id,
                    "group": placements[o.scanner_id].get("group", ""),
                    "wall_loss": round(crossing(bestpoint,(placements[o.scanner_id]["x"],placements[o.scanner_id]["y"]),floor["walls"]),2),
                    "residual": round(o.rssi-prediction(bestpoint,placements[o.scanner_id],floor,options,target["reference_rssi"]),2),
                    "noise": round(noise[o.scanner_id],2),
                    "weight": round(weight,3),
                } for o,weight in zip(obs,age_weights)],
                effective_contributors=len(usable),
                receiver_groups=group_count,
                new_readings=new_readings,
                reachable_cells=len(distances) if use_prior else len(grid),
                recovery_updates=recovery["count"] if recovery else 0,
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
            if reacquiring:
                base.update(status="reacquiring", area=None, area_id=None, room_id=None,
                            trail=[], quality="low")
            self.history[target["id"]] = {
                "signature": signature,
                "stamp": stamp,
                "clock": now,
                "anchor": (anchor if reacquiring else tuple(bestpoint)) if enough else None,
                "posterior": array("f", (w / total for w in weights)),
                "recovery": recovery,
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
            if len(independent_receivers([s for s in model["scanners"] if s["id"] in heard])) < 3:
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
