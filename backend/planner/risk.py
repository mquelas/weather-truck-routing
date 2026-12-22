"""Weather risk rules from the assessment brief. Pure functions, no I/O."""

from dataclasses import dataclass
from enum import IntEnum
from math import floor


class Level(IntEnum):
    LOW = 0
    MODERATE = 1
    HIGH = 2
    SEVERE = 3
    NO_TRAVEL = 4


LABELS = {
    Level.LOW: "Low",
    Level.MODERATE: "Moderate",
    Level.HIGH: "High",
    Level.SEVERE: "Severe",
    Level.NO_TRAVEL: "No Travel",
}

# Lower bounds of Moderate, High, Severe and No Travel.
WIND_MPH = (25, 35, 45, 55)
RAIN_IN_HR = (0.10, 0.25, 0.50, 1.00)
SNOW_IN_HR = (0.5, 1.0, 2.0, 3.0)


@dataclass(frozen=True)
class Weather:
    wind_mph: float
    gust_mph: float
    rain_in_hr: float
    snow_in_hr: float


def wind_level(mph):
    # The bands are continuous, so 34.6 mph is Moderate and does not fall between 34 and 35.
    return Level(sum(mph >= bound for bound in WIND_MPH))


def _precipitation_level(rate, bounds):
    # The brief defines No Travel as strictly above the last bound (>1.00 rain, >3.0 snow).
    return Level(sum(rate >= bound for bound in bounds[:3]) + (rate > bounds[3]))


def rain_level(rate):
    return _precipitation_level(rate, RAIN_IN_HR)


def snow_level(rate):
    return _precipitation_level(rate, SNOW_IN_HR)


def loaded_wind_level(mph, load_lb):
    """Wind level after the load rules, which can only raise it."""
    level = wind_level(mph)
    if level == Level.SEVERE and load_lb > 30_000:
        return Level.NO_TRAVEL
    if level == Level.HIGH and load_lb > 40_000:
        return Level.SEVERE
    return level


def shown(value, digits):
    """Format a value rounded down, so the text never reaches a band the level did not."""
    return f"{floor(value * 10**digits + 1e-9) / 10**digits:.{digits}f}"


def assess(weather, load_lb):
    """Return (level, reasons). The worst single condition decides the level."""
    base_wind = wind_level(weather.wind_mph)
    wind = loaded_wind_level(weather.wind_mph, load_lb)
    conditions = [
        (wind, f"Wind {shown(weather.wind_mph, 0)} mph" + (f" with {load_lb:,} lb load" if wind > base_wind else "")),
        (rain_level(weather.rain_in_hr), f"Rain {shown(weather.rain_in_hr, 2)} in/hr"),
        (snow_level(weather.snow_in_hr), f"Snow {shown(weather.snow_in_hr, 2)} in/hr"),
    ]
    level = max(condition[0] for condition in conditions)
    reasons = [text for value, text in conditions if value == level and value > Level.LOW]
    return level, reasons


def _position(value, bounds):
    """Place a value on the 0-4 scale, linearly between thresholds, for smooth heatmap colours."""
    previous = 0
    for index, bound in enumerate(bounds):
        if value < bound:
            return index + (value - previous) / (bound - previous)
        previous = bound
    return 4.0


def severity(weather, load_lb):
    """Continuous 0-4 score that never disagrees downwards with `assess`."""
    score = max(
        _position(weather.wind_mph, WIND_MPH),
        _position(weather.rain_in_hr, RAIN_IN_HR),
        _position(weather.snow_in_hr, SNOW_IN_HR),
    )
    return max(score, float(assess(weather, load_lb)[0]))
