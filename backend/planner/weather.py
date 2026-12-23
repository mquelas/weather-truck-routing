"""Hourly forecasts from Open-Meteo, looked up by place and time.

The browser downloads the forecast and sends it back. Open-Meteo's free tier is counted per IP
address, and cloud hosts share theirs with other apps that use it up.
"""

from bisect import bisect_left
from datetime import datetime, timedelta, timezone

from .risk import Weather

FORECAST_DAYS = 15
FIELDS = ("wind_speed_10m", "wind_gusts_10m", "rain", "showers", "snowfall")
# Open-Meteo counts every location as a call and allows 600 a minute on the free tier.
MAX_CHECKPOINT_CELLS = 300
CELL_SIZES = (0.1, 0.15, 0.2, 0.3, 0.4, 0.6, 1.0)  # degrees


class ForecastError(Exception):
    """The forecast sent by the browser cannot be used. The message is shown to the user."""


def snap(point, size):
    return round(round(point[0] / size) * size, 3), round(round(point[1] / size) * size, 3)


def cell_size(points):
    """Smallest cell that keeps the lookup within budget. Nearby points share one forecast."""
    for size in CELL_SIZES:
        if len({snap(p, size) for p in points}) <= MAX_CHECKPOINT_CELLS:
            break
    return size


class HourlySeries:
    def __init__(self, times, hourly):
        try:
            self.times = times
            self.data = {field: [float(v or 0) for v in hourly[field]] for field in FIELDS}
        except (KeyError, TypeError, ValueError) as exc:
            raise ForecastError("The forecast is incomplete. Please try again.") from exc
        if not self.times or any(len(values) != len(self.times) for values in self.data.values()):
            raise ForecastError("The forecast is incomplete. Please try again.")

    def at(self, moment):
        timestamp = moment.timestamp()
        i = bisect_left(self.times, timestamp)
        if i >= len(self.times) or timestamp < self.times[0]:
            raise ForecastError("The forecast does not cover the whole trip. Choose an earlier departure.")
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


def parse(points, times, hourly):
    """Pair each requested point with the forecast the browser sent for it, in the same order."""
    if len(points) != len(hourly):
        raise ForecastError("The forecast is incomplete. Please try again.")
    return {point: HourlySeries(times, item) for point, item in zip(points, hourly)}


def forecast_limit():
    return datetime.now(timezone.utc) + timedelta(days=FORECAST_DAYS)
