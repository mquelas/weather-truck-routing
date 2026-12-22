"""Three distinct truck routes, from two free OpenStreetMap routing servers.

Valhalla knows truck restrictions and truck speeds, but its public server caps a request at
1,500 km and often returns fewer alternatives than asked. OSRM has no such cap but only knows
cars. So OSRM sketches long trips and detours, and Valhalla drives each sketch as a truck.
"""

import json
from bisect import bisect_right
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from math import cos, floor, radians

from django.conf import settings

from .geo import decode_polyline, haversine, heading, offset_point
from .http import UpstreamError, get_json

ROUTE_COUNT = 3
TRACTOR_TRAILER_TARE_LB = 33_000
LB_PER_METRIC_TON = 2204.62
MAX_SHARED_FRACTION = 0.85
MAX_DETOUR_RATIO = 1.6
DETOUR_OFFSETS = (0.15, -0.15, 0.28, -0.28)
MAX_REQUEST_MILES = 870  # 1,400 km, safely under Valhalla's cap
MAX_ANCHOR_GAP_MILES = 600
U_TURNS = (12, 13)  # Valhalla maneuver types


@dataclass
class Route:
    points: list
    miles: list  # cumulative miles at each point
    seconds: list  # cumulative driving seconds at each point
    name: str = ""
    u_turns: int = 0

    @property
    def distance(self):
        return self.miles[-1]

    @property
    def duration(self):
        return self.seconds[-1]

    def at_mile(self, mile):
        """Return ((lat, lon), seconds) at a distance along the route."""
        mile = max(0, min(mile, self.distance))
        i = min(bisect_right(self.miles, mile), len(self.miles) - 1)
        span = self.miles[i] - self.miles[i - 1]
        t = (mile - self.miles[i - 1]) / span if span else 0
        (lat1, lon1), (lat2, lon2) = self.points[i - 1], self.points[i]
        seconds = self.seconds[i - 1] + t * (self.seconds[i] - self.seconds[i - 1])
        return (lat1 + t * (lat2 - lat1), lon1 + t * (lon2 - lon1)), seconds


def _route_name(maneuvers):
    lengths = defaultdict(float)
    for maneuver in maneuvers:
        names = maneuver.get("street_names") or []
        numbered = [n for n in names if any(c.isdigit() for c in n)]
        if numbered:
            lengths[numbered[0]] += maneuver["length"]
    main = sorted(lengths, key=lengths.get, reverse=True)[:2]
    return " and ".join(main) or "Local roads"


def parse_trip(trip):
    points, miles, seconds, maneuvers = [], [0.0], [0.0], []
    for leg in trip["legs"]:
        shape = decode_polyline(leg["shape"])
        maneuvers += leg["maneuvers"]
        if not points:
            points.append(shape[0])
        # Valhalla times each maneuver, so ETAs reflect slow city streets and fast interstates.
        for maneuver in leg["maneuvers"]:
            first, last = maneuver["begin_shape_index"], maneuver["end_shape_index"]
            steps = [haversine(shape[i], shape[i + 1]) for i in range(first, last)]
            total = sum(steps)
            for offset, step in enumerate(steps):
                share = step / total if total else 1 / len(steps)
                points.append(shape[first + offset + 1])
                miles.append(miles[-1] + share * maneuver["length"])
                seconds.append(seconds[-1] + share * maneuver["time"])
    u_turns = sum(m.get("type") in U_TURNS for m in maneuvers)
    return Route(points, miles, seconds, _route_name(maneuvers), u_turns)


def _stop(point, bearing=None):
    stop = {"lat": point[0], "lon": point[1]}
    if bearing is not None:
        # The heading keeps the stop on the right side of a divided highway.
        stop |= {"type": "through", "heading": bearing, "heading_tolerance": 60}
    return stop


def _valhalla(stops, load_lb, alternates=0):
    """One request. Returns the raw trips, best first."""
    query = {
        "locations": stops,
        "costing": "truck",
        "costing_options": {"truck": {"weight": round((load_lb + TRACTOR_TRAILER_TARE_LB) / LB_PER_METRIC_TON, 1)}},
        "alternates": alternates,
        "units": "miles",
    }
    data = get_json(f"{settings.VALHALLA_URL}/route", {"json": json.dumps(query, separators=(",", ":"))}, "routing", 45)
    return [data["trip"]] + [a["trip"] for a in data.get("alternates", [])]


def split_stops(stops):
    """Split into chunks that each fit one Valhalla request and share their end stops."""
    chunks, current, length = [], [stops[0]], 0
    for a, b in zip(stops, stops[1:]):
        gap = haversine((a["lat"], a["lon"]), (b["lat"], b["lon"]))
        if length + gap > MAX_REQUEST_MILES and len(current) > 1:
            chunks.append(current)
            current, length = [a], 0
        current.append(b)
        length += gap
    return chunks + [current]


def _drive_as_truck(stops, load_lb):
    legs = []
    for chunk in split_stops(stops):
        # Chunk ends are real stops, everything between them is only passed through.
        ends = [{k: v for k, v in s.items() if k != "type"} for s in (chunk[0], chunk[-1])]
        legs += _valhalla([ends[0], *chunk[1:-1], ends[1]], load_lb)[0]["legs"]
    return parse_trip({"legs": legs})


def _sketch(points, alternatives=0):
    """Car routes from OSRM, used only as a shape to follow."""
    path = ";".join(f"{lon:.5f},{lat:.5f}" for lat, lon in points)
    data = get_json(
        f"{settings.OSRM_URL}/route/v1/driving/{path}",
        {"overview": "simplified", "geometries": "polyline6", "alternatives": alternatives or "false"},
        "routing",
    )
    sketches = []
    for item in data["routes"]:
        shape = decode_polyline(item["geometry"])
        miles = [0.0]
        for a, b in zip(shape, shape[1:]):
            miles.append(miles[-1] + haversine(a, b))
        sketches.append(Route(shape, miles, miles))
    return sketches


def anchor_miles(distance, via_mile=None):
    """Where to pin a truck route to its sketch.

    A detour is pinned just before and after its via point, never on it. That lets Valhalla skip
    the out-and-back spur that appears when the via point is not on the highway itself.
    """
    pins = []
    if via_mile is not None:
        margin = min(25, max(3, distance * 0.03))
        pins = [m for m in (via_mile - margin, via_mile + margin) if 0 < m < distance]
    result, edges = [], [0, *pins, distance]
    for a, b in zip(edges, edges[1:]):
        steps = int((b - a) // MAX_ANCHOR_GAP_MILES) + 1
        result += [a + (b - a) * i / steps for i in range(1, steps)]
        if b != distance:
            result.append(b)
    return result


def _follow(sketch, origin, destination, load_lb, via=None):
    via_mile = None
    if via is not None:
        nearest = min(range(len(sketch.points)), key=lambda i: haversine(sketch.points[i], via))
        via_mile = sketch.miles[nearest]
    stops = [_stop(origin)]
    for mile in anchor_miles(sketch.distance, via_mile):
        # Use a real vertex: points between simplified vertices may be off the road.
        i = max(1, min(bisect_right(sketch.miles, mile), len(sketch.points) - 2))
        stops.append(_stop(sketch.points[i], heading(sketch.points[i], sketch.points[i + 1])))
    return _drive_as_truck([*stops, _stop(destination)], load_lb)


def _cells(route, size=0.05):
    """Coarse grid cells the route passes through, sampled every mile."""
    cells = set()
    for mile in range(int(route.distance) + 1):
        (lat, lon), _ = route.at_mile(mile)
        cells.add((floor(lat / size), floor(lon * cos(radians(lat)) / size)))
    return cells


def shared_fraction(route, other):
    """Share of `route` that runs along `other`, allowing one cell of tolerance."""
    mine, theirs = _cells(route), _cells(other)
    near = sum(any((x + dx, y + dy) in theirs for dx in (-1, 0, 1) for dy in (-1, 0, 1)) for x, y in mine)
    return near / len(mine)


def _is_new(candidate, routes):
    return all(shared_fraction(candidate, route) <= MAX_SHARED_FRACTION for route in routes)


def _base_routes(origin, destination, load_lb):
    if haversine(origin, destination) <= MAX_REQUEST_MILES:
        trips = _valhalla([_stop(origin), _stop(destination)], load_lb, alternates=ROUTE_COUNT - 1)
        return [parse_trip(trip) for trip in trips[:ROUTE_COUNT]]
    sketches = _sketch([origin, destination], alternatives=ROUTE_COUNT)
    return [_follow(s, origin, destination, load_lb) for s in sketches[:ROUTE_COUNT]]


def find_routes(origin, destination, load_lb):
    """Return up to three distinct routes, the provider's best first."""
    routes = _base_routes(origin, destination, load_lb)
    if len(routes) == ROUTE_COUNT:
        return routes

    main = routes[0]
    middle, _ = main.at_mile(main.distance / 2)

    def sketch_detour(offset):
        via = offset_point(origin, destination, middle, offset)
        try:
            return via, _sketch([origin, via, destination])[0]
        except UpstreamError:
            return None  # the via point fell in a lake, across a border, etc.

    with ThreadPoolExecutor(2) as pool:
        detours = [d for d in pool.map(sketch_detour, DETOUR_OFFSETS) if d]
    spare = []
    for via, sketch in sorted(detours, key=lambda d: d[1].distance):
        if len(routes) == ROUTE_COUNT:
            break
        if sketch.distance > main.distance * MAX_DETOUR_RATIO or not _is_new(sketch, routes):
            continue
        try:
            route = _follow(sketch, origin, destination, load_lb, via)
        except UpstreamError:
            continue
        if route.duration <= main.duration * MAX_DETOUR_RATIO and _is_new(route, routes):
            (spare if route.u_turns > main.u_turns else routes).append(route)
    # A route with a U-turn is still better than a missing option.
    for route in spare:
        if len(routes) < ROUTE_COUNT and _is_new(route, routes):
            routes.append(route)
    return routes
