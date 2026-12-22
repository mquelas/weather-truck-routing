"""Small geometry helpers. Points are (lat, lon) tuples and distances are miles."""

from math import asin, atan2, cos, degrees, radians, sin, sqrt

EARTH_RADIUS_MILES = 3958.8


def haversine(a, b):
    lat1, lon1, lat2, lon2 = map(radians, (*a, *b))
    h = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin((lon2 - lon1) / 2) ** 2
    return 2 * EARTH_RADIUS_MILES * asin(min(1, sqrt(h)))


def heading(a, b):
    """Compass bearing from a to b, in whole degrees."""
    x = (b[1] - a[1]) * cos(radians((a[0] + b[0]) / 2))
    return round(degrees(atan2(x, b[0] - a[0]))) % 360


def decode_polyline(encoded, precision=6):
    factor, points, index, lat, lon = 10**precision, [], 0, 0, 0
    while index < len(encoded):
        deltas = []
        for _ in range(2):
            shift = result = 0
            while True:
                byte = ord(encoded[index]) - 63
                index += 1
                result |= (byte & 0x1F) << shift
                shift += 5
                if byte < 0x20:
                    break
            deltas.append(~(result >> 1) if result & 1 else result >> 1)
        lat += deltas[0]
        lon += deltas[1]
        points.append((lat / factor, lon / factor))
    return points


def offset_point(start, end, base, fraction):
    """Move `base` perpendicular to start->end by `fraction` of the straight distance."""
    scale = cos(radians(base[0])) or 1e-6
    dx, dy = (end[1] - start[1]) * scale, end[0] - start[0]
    return base[0] + dx * fraction, base[1] - dy * fraction / scale


def simplify(points, tolerance=0.0004):
    """Iterative Douglas-Peucker. Tolerance is in degrees (0.0004 is roughly 45 m)."""
    if len(points) < 3:
        return list(points)
    keep = [False] * len(points)
    keep[0] = keep[-1] = True
    stack = [(0, len(points) - 1)]
    while stack:
        first, last = stack.pop()
        (y1, x1), (y2, x2) = points[first], points[last]
        dx, dy = x2 - x1, y2 - y1
        length = dx * dx + dy * dy
        worst, split = tolerance**2, None
        for i in range(first + 1, last):
            y, x = points[i]
            t = max(0, min(1, ((x - x1) * dx + (y - y1) * dy) / length)) if length else 0
            distance = (x - x1 - t * dx) ** 2 + (y - y1 - t * dy) ** 2
            if distance > worst:
                worst, split = distance, i
        if split is not None:
            keep[split] = True
            stack += [(first, split), (split, last)]
    return [p for p, k in zip(points, keep) if k]
