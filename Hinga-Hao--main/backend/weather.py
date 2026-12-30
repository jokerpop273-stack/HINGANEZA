import logging
import time
from datetime import date, datetime, timedelta, timezone
from typing import Protocol

import httpx
from pydantic import BaseModel

log = logging.getLogger("agri.weather")

KIGALI_TZ = timezone(timedelta(hours=2))  # Rwanda is UTC+2 all year
CACHE_TTL_S = 3 * 3600
FORECAST_DAYS = 3


class WeatherError(Exception):
    pass


class DailyForecast(BaseModel):
    day: date
    precip_mm: float
    max_hourly_precip_mm: float
    wind_max_ms: float
    gust_max_ms: float
    temp_max_c: float | None = None
    temp_min_c: float | None = None
    hourly_precip_mm: list[float] = []  # 24 values, local hours 00-23


class WeatherProvider(Protocol):
    name: str

    async def fetch(self, lat: float, lng: float) -> list[DailyForecast]: ...


def _parse_open_meteo(data: dict) -> list[DailyForecast]:
    try:
        daily = data["daily"]
        hourly = data["hourly"]
        by_day: dict[str, list[float]] = {}
        for stamp, value in zip(hourly["time"], hourly["precipitation"]):
            by_day.setdefault(stamp[:10], []).append(value or 0.0)

        result = []
        for i, day in enumerate(daily["time"]):
            per_hour = by_day.get(day, [])
            result.append(
                DailyForecast(
                    day=date.fromisoformat(day),
                    precip_mm=daily["precipitation_sum"][i] or 0.0,
                    max_hourly_precip_mm=max(per_hour, default=0.0),
                    wind_max_ms=daily["wind_speed_10m_max"][i] or 0.0,
                    gust_max_ms=daily["wind_gusts_10m_max"][i] or 0.0,
                    temp_max_c=daily["temperature_2m_max"][i],
                    temp_min_c=daily["temperature_2m_min"][i],
                    hourly_precip_mm=per_hour,
                )
            )
        return result
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise WeatherError("Unexpected response from the weather service") from exc


class OpenMeteoProvider:
    name = "open-meteo"
    url = "https://api.open-meteo.com/v1/forecast"

    async def fetch(self, lat: float, lng: float) -> list[DailyForecast]:
        params = {
            "latitude": lat,
            "longitude": lng,
            "daily": "precipitation_sum,wind_speed_10m_max,wind_gusts_10m_max,"
            "temperature_2m_max,temperature_2m_min",
            "hourly": "precipitation",
            "wind_speed_unit": "ms",
            "timezone": "Africa/Kigali",
            "forecast_days": FORECAST_DAYS,
        }
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                response = await client.get(self.url, params=params)
                response.raise_for_status()
                data = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise WeatherError(f"Weather service unavailable: {exc}") from exc
        return _parse_open_meteo(data)


_cache: dict[tuple[float, float], tuple[float, list[DailyForecast]]] = {}


async def get_forecast(provider: WeatherProvider, lat: float, lng: float) -> list[DailyForecast]:
    """Forecast for the ~11 km grid cell containing (lat, lng), cached for 3 hours."""
    key = (round(lat, 1), round(lng, 1))
    hit = _cache.get(key)
    now = time.monotonic()
    if hit and now - hit[0] < CACHE_TTL_S:
        return hit[1]
    data = await provider.fetch(key[0], key[1])
    _cache[key] = (now, data)
    return data


def simulated_forecast(scenario: str) -> list[DailyForecast]:
    """Synthetic forecast for testing alerts without waiting for real weather."""
    today = datetime.now(KIGALI_TZ).date()
    days = [
        DailyForecast(
            day=today + timedelta(days=i),
            precip_mm=2.4,
            max_hourly_precip_mm=0.1,
            wind_max_ms=3.0,
            gust_max_ms=6.0,
            temp_max_c=26.0,
            temp_min_c=14.0,
            hourly_precip_mm=[0.1] * 24,
        )
        for i in range(3)
    ]
    if scenario == "storm":
        storm = [2.0] * 24
        storm[14] = 24.0
        days[1] = days[1].model_copy(
            update={
                "precip_mm": round(sum(storm), 1),
                "max_hourly_precip_mm": 24.0,
                "wind_max_ms": 9.0,
                "gust_max_ms": 15.5,
                "hourly_precip_mm": storm,
            }
        )
    elif scenario == "heat":
        days[1] = days[1].model_copy(update={"temp_max_c": 35.0})
    return days