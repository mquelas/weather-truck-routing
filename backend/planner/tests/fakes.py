"""Offline stand-ins for the third-party APIs, shaped like their real responses."""

from datetime import datetime, timedelta, timezone

from planner.geo import haversine


def encode_polyline(points, precision=6):
    out, previous = [], (0, 0)
    for lat, lon in points:
        current = (round(lat * 10**precision), round(lon * 10**precision))
        for value, last in zip(current, previous):
            delta = value - last
            delta = ~(delta << 1) if delta < 0 else delta << 1
            while delta >= 0x20:
                out.append(chr((0x20 | (delta & 0x1F)) + 63))
                delta >>= 5
            out.append(chr(delta + 63))
        previous = current
    return "".join(out)


def trip(points, road="I 80", mph=60):
    length = sum(haversine(a, b) for a, b in zip(points, points[1:]))
    return {
        "legs": [
            {
                "shape": encode_polyline(points),
                "maneuvers": [
                    {
                        "begin_shape_index": 0,
                        "end_shape_index": len(points) - 1,
                        "length": length,
                        "time": length / mph * 3600,
                        "street_names": [road],
                    }
                ],
            }
        ],
        "summary": {"length": length, "time": length / mph * 3600},
    }


def line(start, end, bend=0.0, count=200):
    """A path from start to end that bulges north by `bend` degrees in the middle."""
    points = []
    for i in range(count + 1):
        t = i / count
        points.append((start[0] + t * (end[0] - start[0]) + bend * 4 * t * (1 - t), start[1] + t * (end[1] - start[1])))
    return points


def hourly(start_date, end_date, wind=lambda ts: 5.0, rain=lambda ts: 0.0, snow=lambda ts: 0.0):
    first = datetime.fromisoformat(start_date).replace(tzinfo=timezone.utc)
    last = datetime.fromisoformat(end_date).replace(tzinfo=timezone.utc) + timedelta(hours=23)
    times = [int(first.timestamp()) + 3600 * h for h in range(int((last - first).total_seconds() // 3600) + 1)]
    return {
        "time": times,
        "wind_speed_10m": [wind(t) for t in times],
        "wind_gusts_10m": [wind(t) * 1.4 for t in times],
        "rain": [rain(t) for t in times],
        "showers": [0.0 for _ in times],
        "snowfall": [snow(t) for t in times],
    }
