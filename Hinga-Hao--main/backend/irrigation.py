"""Smart irrigation advice: soil water + 24/48 h rain forecast -> one clear decision.

Rules (checked in this order):
  1. Soil above field capacity            -> skip (saturated)
  2. Rain in next 24 h >= 10 mm           -> skip ("rain expected tomorrow" / "tonight")
  3. Rain in next 48 h >= 10 mm           -> wait, or irrigate lightly if the soil is already dry
  4. Soil below the critical level        -> irrigate tonight
  5. Soil close to the critical level     -> monitor
  6. otherwise                            -> no irrigation needed
The critical level is wilting point + 50% of plant-available water (a common management
allowed depletion setting). Calibrate per crop with RAB guidance.
"""
from dataclasses import dataclass
from datetime import datetime
from typing import Callable, Literal, Protocol

from pydantic import BaseModel

from i18n import Localized, say
from models import Parcel
from weather import KIGALI_TZ, DailyForecast

RAIN_SKIP_MM = 10.0
HEAVY_RAIN_MM = 40.0
MAD_FRACTION = 0.5
APPROACHING_BAND = 0.3  # "monitor" zone: within 30% of the critical-to-field-capacity range

SoilTexture = Literal["sand", "sandy_loam", "loam", "clay_loam", "clay"]
Decision = Literal["irrigate", "irrigate_light", "skip", "wait", "monitor", "none"]
MoistureStatus = Literal["saturated", "adequate", "approaching", "dry"]

# Typical (field capacity, wilting point) in m3/m3. Approximate textbook values: replace
# with RwaSIS / lab data per parcel when available.
TEXTURE_TABLE: dict[str, tuple[float, float]] = {
    "sand": (0.12, 0.05),
    "sandy_loam": (0.21, 0.09),
    "loam": (0.31, 0.14),
    "clay_loam": (0.36, 0.20),
    "clay": (0.42, 0.27),
}


class IrrigationError(Exception):
    """The forecast is unusable for an irrigation decision."""


# ---------------------------------------------------------------------------
# Soil water retention
# ---------------------------------------------------------------------------
class SoilHydrology(BaseModel):
    texture: SoilTexture
    field_capacity: float
    wilting_point: float
    critical: float
    source: str
    assumed: bool  # True when the texture was not supplied and a default was used


class SoilHydrologyProvider(Protocol):
    def get(self, lat: float, lng: float, texture: SoilTexture | None) -> SoilHydrology: ...


class TextureTableProvider:
    """Stand-in for RwaSIS: looks up typical water retention for a soil texture class."""

    DEFAULT: SoilTexture = "loam"

    def get(self, lat: float, lng: float, texture: SoilTexture | None) -> SoilHydrology:
        key: SoilTexture = texture or self.DEFAULT
        field_capacity, wilting = TEXTURE_TABLE[key]
        return SoilHydrology(
            texture=key,
            field_capacity=field_capacity,
            wilting_point=wilting,
            critical=round(wilting + MAD_FRACTION * (field_capacity - wilting), 3),
            source="texture-table",
            assumed=texture is None,
        )


# ---------------------------------------------------------------------------
# Current soil moisture
# ---------------------------------------------------------------------------
class SoilMoistureFeed(Protocol):
    name: str
    is_mock: bool

    def volumetric(self, lat: float, lng: float) -> float:
        """Volumetric water content (m3/m3) at this location."""
        ...


class CallableMoistureFeed:
    """Wraps any function (lat, lng) -> m3/m3 as a feed. Swap for a real satellite product."""

    def __init__(self, fn: Callable[[float, float], float], name: str, is_mock: bool):
        self._fn, self.name, self.is_mock = fn, name, is_mock

    def volumetric(self, lat: float, lng: float) -> float:
        return self._fn(lat, lng)


# ---------------------------------------------------------------------------
# Rain windows
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class RainWindows:
    next_24h_mm: float
    next_48h_mm: float
    when: Literal["tonight", "tomorrow"]  # where most of the next-24h rain falls
    hours_available: int


def rain_windows(forecasts: list[DailyForecast], now: datetime) -> RainWindows:
    days = sorted(forecasts, key=lambda f: f.day)
    if not days:
        raise IrrigationError("No forecast available")
    if any(len(d.hourly_precip_mm) != 24 for d in days):
        raise IrrigationError("Hourly rain forecast is incomplete")

    series = [mm for d in days for mm in d.hourly_precip_mm]
    today_start = (now.date() - days[0].day).days * 24
    idx = max(0, today_start + now.hour)
    window = series[idx : idx + 48]
    if len(window) < 24:
        raise IrrigationError("Forecast covers less than 24 hours")

    tomorrow_start = today_start + 24
    rest_of_today = sum(series[idx:tomorrow_start])
    tomorrow_part = sum(series[tomorrow_start : idx + 24])
    return RainWindows(
        next_24h_mm=round(sum(window[:24]), 1),
        next_48h_mm=round(sum(window), 1),
        when="tomorrow" if tomorrow_part > rest_of_today else "tonight",
        hours_available=len(window),
    )


# ---------------------------------------------------------------------------
# Decision logic (pure functions, easy to unit-test)
# ---------------------------------------------------------------------------
def moisture_status(vwc: float, soil: SoilHydrology) -> MoistureStatus:
    if vwc > soil.field_capacity:
        return "saturated"
    if vwc < soil.critical:
        return "dry"
    if vwc < soil.critical + APPROACHING_BAND * (soil.field_capacity - soil.critical):
        return "approaching"
    return "adequate"


def decide(vwc: float, soil: SoilHydrology, rain: RainWindows) -> tuple[Decision, Localized]:
    r24, r48 = f"{rain.next_24h_mm:g}", f"{rain.next_48h_mm:g}"
    if vwc > soil.field_capacity:
        return "skip", say("irrigation.saturated")
    if rain.next_24h_mm >= RAIN_SKIP_MM:
        return "skip", say(f"irrigation.skip_rain_{rain.when}", rain_mm=r24)
    if rain.next_48h_mm >= RAIN_SKIP_MM:
        if vwc < soil.critical:
            return "irrigate_light", say("irrigation.irrigate_light", rain_mm=r48)
        return "wait", say("irrigation.wait_rain_48h", rain_mm=r48)
    status = moisture_status(vwc, soil)
    if status == "dry":
        return "irrigate", say("irrigation.irrigate_tonight")
    if status == "approaching":
        return "monitor", say("irrigation.monitor")
    return "none", say("irrigation.none")


# ---------------------------------------------------------------------------
# Response
# ---------------------------------------------------------------------------
class SoilReport(BaseModel):
    volumetric: float
    critical: float
    field_capacity: float
    wilting_point: float
    status: MoistureStatus
    texture: SoilTexture
    source: str
    is_mock: bool


class RainReport(BaseModel):
    next_24h_mm: float
    next_48h_mm: float
    hours_available: int


class IrrigationAdvice(BaseModel):
    parcel_id: str
    decision: Decision
    headline: Localized
    tips: list[Localized]
    soil: SoilReport
    rain: RainReport
    notes: list[Localized]
    generated_at: datetime


def build_irrigation_advice(
    parcel: Parcel,
    forecasts: list[DailyForecast],
    feed: SoilMoistureFeed,
    hydrology: SoilHydrologyProvider,
    *,
    texture: SoilTexture | None = None,
    moisture_override: float | None = None,
    now: datetime | None = None,
) -> IrrigationAdvice:
    now = now or datetime.now(KIGALI_TZ)
    lat, lng = parcel.centroid.lat, parcel.centroid.lng
    soil = hydrology.get(lat, lng, texture)

    if moisture_override is not None:
        vwc, source, is_mock = moisture_override, "farmer-input", False
    else:
        vwc, source, is_mock = feed.volumetric(lat, lng), feed.name, feed.is_mock

    rain = rain_windows(forecasts, now)
    decision, headline = decide(vwc, soil, rain)

    tips: list[Localized] = []
    if rain.next_24h_mm >= HEAVY_RAIN_MM:
        tips.append(say("irrigation.heavy_rain_drain", rain_mm=f"{rain.next_24h_mm:g}"))
    if decision in ("irrigate", "irrigate_light"):
        tips.append(say("irrigation.tip_time"))

    notes: list[Localized] = []
    if soil.assumed:
        notes.append(say("irrigation.note.default_texture", texture=soil.texture))
    if is_mock:
        notes.append(say("irrigation.note.mock_moisture"))

    return IrrigationAdvice(
        parcel_id=parcel.id,
        decision=decision,
        headline=headline,
        tips=tips,
        soil=SoilReport(
            volumetric=round(vwc, 3),
            critical=soil.critical,
            field_capacity=soil.field_capacity,
            wilting_point=soil.wilting_point,
            status=moisture_status(vwc, soil),
            texture=soil.texture,
            source=source,
            is_mock=is_mock,
        ),
        rain=RainReport(
            next_24h_mm=rain.next_24h_mm,
            next_48h_mm=rain.next_48h_mm,
            hours_available=rain.hours_available,
        ),
        notes=notes,
        generated_at=datetime.now(KIGALI_TZ),
    )