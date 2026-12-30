from dataclasses import dataclass
from datetime import date

from weather import DailyForecast

LEVELS = ("watch", "warning", "severe")
LEVEL_RANK = {"watch": 1, "warning": 2, "severe": 3}

# Illustrative thresholds (watch, warning, severe).
# Calibrate with Meteo Rwanda / RAB before real use.
RAIN_DAILY_MM = (30.0, 50.0, 80.0)  # total rain per day
RAIN_HOURLY_MM = (10.0, 20.0, 30.0)  # peak hourly intensity (erosion risk)
HEAT_C = (30.0, 32.0, 34.0)  # daily maximum temperature
GUST_DEFAULT_MS = (10.0, 14.0, 18.0)  # wind gusts in m/s
GUST_BY_CROP_MS = {"banana": (8.0, 11.0, 15.0)}  # banana is more wind-sensitive


@dataclass(frozen=True)
class Finding:
    hazard: str
    level: str
    forecast_date: date
    value: float
    unit: str


def level_for(value: float, limits: tuple[float, float, float]) -> str | None:
    level = None
    for name, limit in zip(LEVELS, limits):
        if value >= limit:
            level = name
    return level


def evaluate(forecasts: list[DailyForecast], crop: str | None) -> list[Finding]:
    gust_limits = GUST_BY_CROP_MS.get(crop or "", GUST_DEFAULT_MS)
    findings: list[Finding] = []

    for day in forecasts:
        checks = (
            ("heavy_rain", day.precip_mm, RAIN_DAILY_MM, "mm", 1.0),
            ("erosion", day.max_hourly_precip_mm, RAIN_HOURLY_MM, "mm/h", 1.0),
            ("strong_wind", day.gust_max_ms, gust_limits, "km/h", 3.6),
            ("heat", day.temp_max_c, HEAT_C, "C", 1.0),
        )
        for hazard, raw, limits, unit, factor in checks:
            if raw is None:
                continue
            level = level_for(raw, limits)
            if level:
                findings.append(Finding(hazard, level, day.day, round(raw * factor, 1), unit))

    findings.sort(key=lambda f: (-LEVEL_RANK[f.level], f.forecast_date))
    return findings