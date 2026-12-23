"""Builds a trip plan in two steps, because the browser fetches the forecast in between.

`find_trip` finds the routes and lists the points and dates that need a forecast.
`build_plan` turns that forecast into risk levels, a recommendation and the corridor heatmap.
"""

import secrets
from datetime import timedelta, timezone
from math import ceil, floor
from zoneinfo import ZoneInfo

from django.core.cache import cache

from . import routing, weather
from .geo import simplify
from .risk import LABELS, Level, assess, severity

HEATMAP_HOURS = 48
MAX_HEATMAP_CELLS = 220
TRIP_SECONDS = 15 * 60  # how long the browser has to come back with the forecast


class PlanError(Exception):
    """The trip cannot be planned as entered. The message is shown to the user."""


def checkpoint_miles(distance, interval):
    """0, interval, 2*interval ... plus the destination, without a tiny last step."""
    miles = [float(m) for m in range(0, int(distance) + 1, interval)]
    if len(miles) > 1 and distance - miles[-1] < interval * 0.1:
        miles.pop()
    return miles + [distance]


def spans(miles):
    """Miles each checkpoint stands for: halfway to its neighbours. They add up to the trip."""
    edges = [miles[0]] + [(a + b) / 2 for a, b in zip(miles, miles[1:])] + [miles[-1]]
    return [b - a for a, b in zip(edges, edges[1:])]


def rank_key(route):
    """Order from the brief. No Travel comes first because such a route cannot be driven.

    Average risk is compared to one decimal, so a negligible weather difference
    does not beat a meaningfully faster trip.
    """
    miles = route["miles_by_level"]
    return (
        round(miles["no_travel"], 1),
        round(miles["severe"], 1),
        round(miles["high"], 1),
        round(route["average_risk"], 1),
        route["duration_s"],
    )


def _summarise(route, index, checkpoints):
    miles_by_level = {level.name.lower(): 0.0 for level in Level}
    weighted = 0.0
    for checkpoint, span in zip(checkpoints, spans([c["mile"] for c in checkpoints])):
        miles_by_level[Level(checkpoint["level"]).name.lower()] += span
        weighted += checkpoint["level"] * span
    return {
        "id": index,
        "name": route.name,
        "distance_mi": round(route.distance, 1),
        "duration_s": round(route.duration),
        "average_risk": round(weighted / route.distance, 3) if route.distance else 0,
        "max_level": max(c["level"] for c in checkpoints),
        "miles_by_level": {name: round(value, 1) for name, value in miles_by_level.items()},
        "geometry": [[round(lat, 5), round(lon, 5)] for lat, lon in simplify(route.points)],
        "checkpoints": checkpoints,
    }


def distinguish_names(routes):
    """Two routes can use the same main highways, so tell them apart by their position."""
    by_name = {}
    for route in routes:
        by_name.setdefault(route.name, []).append(route)
    for name, group in by_name.items():
        if len(group) == 1:
            continue
        start, end = group[0].points[0], group[0].points[-1]
        east_west = abs(end[1] - start[1]) > abs(end[0] - start[0])
        axis, words = (0, ("north", "south")) if east_west else (1, ("east", "west"))
        group.sort(key=lambda r: r.at_mile(r.distance / 2)[0][axis], reverse=True)
        labels = words if len(group) == 2 else (words[0], "middle", words[1])
        for route, label in zip(group, labels):
            route.name = f"{name} ({label})"


def _duration_text(seconds):
    minutes = round(seconds / 60)
    return f"{minutes // 60} h {minutes % 60:02d} min" if minutes >= 60 else f"{minutes} min"


def recommend(routes):
    """Rank the routes in place and explain the choice."""
    ranked = sorted(routes, key=rank_key)
    for position, route in enumerate(ranked, 1):
        route["rank"] = position
    best, fastest = ranked[0], min(routes, key=lambda r: r["duration_s"])
    miles = best["miles_by_level"]
    drivable = miles["no_travel"] == 0
    if not drivable:
        return {
            "route_id": best["id"],
            "drivable": False,
            "title": "Do not depart as planned",
            "detail": (
                f"Every route reaches No Travel conditions. The least affected has "
                f"{miles['no_travel']:.0f} mi of them. Try another departure time or a lighter load."
            ),
        }
    if miles["severe"] or miles["high"]:
        exposure = f"{miles['severe']:.0f} severe and {miles['high']:.0f} high-risk miles, the least of the options"
    else:
        exposure = "No severe or high-risk miles"
    extra = best["duration_s"] - fastest["duration_s"]
    if best is fastest:
        time = "and it is also the fastest"
    else:
        time = f"for {_duration_text(extra)} more than the fastest route"
    return {
        "route_id": best["id"],
        "drivable": True,
        "title": f"Take {best['name']}",
        "detail": f"{exposure}, {time}.",
    }


def corridor_cells(routes):
    """Regular grid around the routes. The step grows with the trip to keep the lookup small."""
    path = [r.at_mile(m)[0] for r in routes for m in range(0, int(r.distance) + 1, 5)]
    for step in (0.1, 0.15, 0.2, 0.25, 0.3, 0.4, 0.5, 0.6, 0.8, 1.0, 1.25, 1.5, 2.0):
        cells = set()
        for lat, lon in path:
            y, x = lat / step, lon / step
            # One step to each side always includes the four cells the heatmap blends.
            cells.update(
                (i, j) for i in range(ceil(y - 1), floor(y + 1) + 1) for j in range(ceil(x - 1), floor(x + 1) + 1)
            )
        # Fill the space between routes, so a storm there is visible too.
        rows = {}
        for i, j in cells:
            rows.setdefault(i, []).append(j)
        cells = {(i, j) for i, js in rows.items() for j in range(min(js), max(js) + 1)}
        if len(cells) <= MAX_HEATMAP_CELLS:
            break
    return step, sorted(cells)


def find_trip(origin, destination, departure_local, zone, load_lb, interval):
    """`departure_local` is a naive datetime in the origin's local time."""
    departure = departure_local.replace(tzinfo=ZoneInfo(zone)).astimezone(timezone.utc)
    limit = weather.forecast_limit()
    if departure < limit - timedelta(days=weather.FORECAST_DAYS, hours=1):
        raise PlanError("The departure time has already passed at the origin.")
    if departure > limit:
        raise PlanError(f"Forecasts only reach {weather.FORECAST_DAYS} days ahead. Choose an earlier departure.")

    start, end = (origin["lat"], origin["lon"]), (destination["lat"], destination["lon"])
    routes = routing.find_routes(start, end, load_lb)
    if routes[0].distance < 1:
        raise PlanError("Origin and destination are too close together.")
    distinguish_names(routes)
    arrival = departure + timedelta(seconds=max(r.duration for r in routes))
    if arrival > limit:
        raise PlanError("The trip ends after the forecast window. Choose an earlier departure.")

    # One list of (mile, point, eta) per route.
    stops = []
    for route in routes:
        miles = checkpoint_miles(route.distance, interval)
        located = [(mile, *route.at_mile(mile)) for mile in miles]
        stops.append([(mile, point, departure + timedelta(seconds=seconds)) for mile, point, seconds in located])
    size = weather.cell_size([point for route_stops in stops for _, point, _ in route_stops])
    step, cells = corridor_cells(routes)
    cells = {cell: (round(cell[0] * step, 3), round(cell[1] * step, 3)) for cell in cells}
    hours = min(HEATMAP_HOURS, int((limit - departure).total_seconds() // 3600))

    points = {weather.snap(point, size) for route_stops in stops for _, point, _ in route_stops}
    points = sorted(points | set(cells.values()))
    last = max(arrival + timedelta(hours=1), departure + timedelta(hours=hours))
    trip = {
        "origin": origin,
        "destination": destination,
        "departure": departure,
        "timezone": zone,
        "load_lb": load_lb,
        "interval_mi": interval,
        "routes": routes,
        "stops": stops,
        "size": size,
        "step": step,
        "cells": cells,
        "hours": hours,
        "points": points,
    }
    trip_id = secrets.token_urlsafe(16)
    cache.set(trip_id, trip, TRIP_SECONDS)
    return {
        "trip_id": trip_id,
        "points": points,
        "start_date": departure.strftime("%Y-%m-%d"),
        "end_date": last.strftime("%Y-%m-%d"),
    }


def _checkpoint(mile, point, eta, conditions, load_lb):
    level, reasons = assess(conditions, load_lb)
    return {
        "mile": round(mile, 1),
        "lat": round(point[0], 5),
        "lon": round(point[1], 5),
        "eta": eta.isoformat(timespec="seconds"),
        "wind_mph": round(conditions.wind_mph, 1),
        "gust_mph": round(conditions.gust_mph, 1),
        "rain_in_hr": round(conditions.rain_in_hr, 3),
        "snow_in_hr": round(conditions.snow_in_hr, 3),
        "level": int(level),
        "reasons": reasons,
    }


def _heatmap(trip, forecast):
    moments = [trip["departure"] + timedelta(hours=h) for h in range(trip["hours"] + 1)]
    return {
        "step": trip["step"],
        "hours": trip["hours"],
        "cells": [
            {"i": i, "j": j, "severity": [round(severity(forecast[point].at(m), trip["load_lb"]), 2) for m in moments]}
            for (i, j), point in trip["cells"].items()
        ],
    }


def build_plan(trip_id, time, hourly):
    """`hourly` holds one Open-Meteo forecast per point listed by `find_trip`, in that order.

    They all share the timestamps in `time`.
    """
    trip = cache.get(trip_id)
    if trip is None:
        raise PlanError("This search has expired. Compare the routes again.")
    forecast = weather.parse(trip["points"], time, hourly)
    results = []
    for i, (route, stops) in enumerate(zip(trip["routes"], trip["stops"])):
        checkpoints = [
            _checkpoint(mile, point, eta, forecast[weather.snap(point, trip["size"])].at(eta), trip["load_lb"])
            for mile, point, eta in stops
        ]
        results.append(_summarise(route, i, checkpoints))

    warnings = []
    if len(results) < routing.ROUTE_COUNT:
        warnings.append(f"Only {len(results)} sufficiently different route(s) exist for this trip.")
    return {
        "origin": trip["origin"],
        "destination": trip["destination"],
        "departure": trip["departure"].isoformat(timespec="seconds"),
        "timezone": trip["timezone"],
        "load_lb": trip["load_lb"],
        "interval_mi": trip["interval_mi"],
        "levels": [LABELS[level] for level in Level],
        "recommendation": recommend(results),
        "routes": results,
        "heatmap": _heatmap(trip, forecast),
        "warnings": warnings,
    }
