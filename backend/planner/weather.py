"""Hourly forecasts from Open-Meteo, looked up by place and time."""

from bisect import bisect_left
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

from django.conf import settings
from django.core.cache import cache

from .http import UpstreamError, get_json
from .risk import Weather

FORECAST_DAYS = 15
BATCH_SIZE = 100
CACHE_SECONDS = 15 * 60
FIELDS = ("wind_speed_10m", "wind_gusts_10m", "rain", "showers", "snowfall")
# Open-Meteo counts every location as a call and allows 600 a minute on the free tier.
MAX_CHECKPOINT_CELLS = 300
CELL_SIZES = (0.1, 0.15, 0.2, 0.3, 0.4, 0.6, 1.0)  # degrees


def _snap(point, size):
    return round(round(point[0] / size) * size, 3), round(round(point[1] / size) * size, 3)


class HourlySeries:
    def __init__(self, hourly):
        self.times = hourly["time"]
        self.data = {field: [v or 0.0 for v in hourly[field]] for field in FIELDS}

    def at(self, timestamp):
        i = bisect_left(self.times, timestamp)
        if i >= len(self.times) or timestamp < self.times[0]:
            raise UpstreamError("The forecast does not cover the whole trip. Choose an earlier departure.")
        # Wind is an instant value, so interpolate it between hours.
        t = 0 if i == 0 else (self.times[i] - timestamp) / (self.times[i] - self.times[i - 1])

        def interpolate(field):
            values = self.data[field]
            return values[i] * (1 - t) + values[i - 1] * t if i else values[0]

        # Precipitation is the total of the preceding hour, so the next stamp covers this moment.
        return Weather(
            wind_mph=interpolate("wind_speed_10m"),
            gust_mph=interpolate("wind_gusts_10m"),
            rain_in_hr=self.data["rain"][i] + self.data["showers"][i],
            snow_in_hr=self.data["snowfall"][i],
        )


class Forecast:
    """Forecast for a set of points over a time window, with nearby points sharing one lookup."""

    def __init__(self, points, start, end, sizes=CELL_SIZES):
        for size in sizes:
            cells = {_snap(p, size) for p in points}
            if len(cells) <= MAX_CHECKPOINT_CELLS:
                break
        self.size = size
        dates = (start.strftime("%Y-%m-%d"), (end + timedelta(hours=1)).strftime("%Y-%m-%d"))
        self.series = _load(sorted(cells), dates)

    def at(self, point, moment):
        return self.series[_snap(point, self.size)].at(moment.timestamp())


def _load(cells, dates):
    def key(cell):
        return f"wx:{cell[0]}:{cell[1]}:{dates[0]}:{dates[1]}"

    cached = cache.get_many([key(c) for c in cells])
    found = {c: cached[key(c)] for c in cells if key(c) in cached}
    missing = [c for c in cells if c not in found]
    batches = [missing[i : i + BATCH_SIZE] for i in range(0, len(missing), BATCH_SIZE)]

    def fetch(batch):
        data = get_json(
            settings.OPEN_METEO_URL,
            {
                "latitude": ",".join(str(c[0]) for c in batch),
                "longitude": ",".join(str(c[1]) for c in batch),
                "hourly": ",".join(FIELDS),
                "wind_speed_unit": "mph",
                "precipitation_unit": "inch",
                "timeformat": "unixtime",
                "timezone": "GMT",
                "start_date": dates[0],
                "end_date": dates[1],
            },
            "weather",
        )
        # A single location comes back as an object instead of a list.
        return zip(batch, data if isinstance(data, list) else [data])

    with ThreadPoolExecutor(4) as pool:
        for pairs in pool.map(fetch, batches):
            for cell, item in pairs:
                found[cell] = HourlySeries(item["hourly"])
                cache.set(key(cell), found[cell], CACHE_SECONDS)
    return found


def timezone_at(point):
    data = get_json(
        settings.OPEN_METEO_URL,
        {"latitude": round(point[0], 3), "longitude": round(point[1], 3), "timezone": "auto", "forecast_days": 1},
        "weather",
    )
    return data["timezone"]


def forecast_limit():
    return datetime.now(timezone.utc) + timedelta(days=FORECAST_DAYS)
