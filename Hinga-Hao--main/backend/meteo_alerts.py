"""Meteo Rwanda severe-weather alerts: parsing, matching and providers.

ASSUMPTION: I could not find public documentation for a Meteo Rwanda alert feed, so the
payload below is a guess. When you get the real specification, only `parse_alert_payload`
(and `_parse_one`) need to change.

Assumed JSON:
{"alerts": [{
    "id": "MR-2026-101",
    "event": "Heavy rain",                         # free text
    "severity": "Orange",                          # minor|moderate|severe|extreme or yellow|orange|red
    "onset": "2026-10-22T06:00:00+02:00",          # optional
    "expires": "2026-10-23T06:00:00+02:00",        # optional
    "description": "...",                          # optional
    "area": {"bbox": [min_lng, min_lat, max_lng, max_lat]}   # or {"polygon": [[lng, lat], ...]}
}]}
A missing "area" means the whole country. An unreadable "area" makes the alert be skipped,
because guessing "whole country" would send false warnings.
"""
import json
import logging
import os
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Literal, Protocol

import httpx
from pydantic import BaseModel

from weather import KIGALI_TZ

log = logging.getLogger("agri.meteo")

Hazard = Literal["heavy_rain", "flood", "strong_wind", "other"]
Severity = Literal["minor", "moderate", "severe", "extreme"]

SEVERITY_WORDS: dict[str, Severity] = {
    "minor": "minor", "yellow": "minor",
    "moderate": "moderate", "orange": "moderate",
    "severe": "severe", "red": "severe",
    "extreme": "extreme",
}
# Order matters: the first match wins. English and Kinyarwanda keywords.
HAZARD_KEYWORDS: list[tuple[Hazard, tuple[str, ...]]] = [
    ("flood", ("flood", "umwuzure")),
    ("heavy_rain", ("rain", "downpour", "shower", "thunder", "imvura")),
    ("strong_wind", ("wind", "gale", "storm", "umuyaga")),
]
HORIZON = timedelta(hours=72)


class MeteoAlertError(Exception):
    """The alert feed could not be read or had an unusable top-level shape."""


class AlertArea(BaseModel):
    bbox: list[float] | None = None          # [min_lng, min_lat, max_lng, max_lat]
    polygon: list[list[float]] | None = None  # [[lng, lat], ...]


class MeteoAlert(BaseModel):
    id: str
    event: str
    hazard: Hazard
    severity: Severity
    onset: datetime | None = None
    expires: datetime | None = None
    description: str | None = None
    area: AlertArea | None = None  # None = nationwide


# ---------------------------------------------------------------------------
# Parsing
# ---------------------------------------------------------------------------
def _parse_dt(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=KIGALI_TZ)


def _hazard_of(text: str) -> Hazard | None:
    lowered = text.lower()
    return next((h for h, words in HAZARD_KEYWORDS if any(w in lowered for w in words)), None)


def _parse_area(raw: Any) -> AlertArea | None:
    if not isinstance(raw, dict):
        return None
    bbox = raw.get("bbox")
    if isinstance(bbox, list) and len(bbox) == 4:
        try:
            return AlertArea(bbox=[float(v) for v in bbox])
        except (TypeError, ValueError):
            return None
    polygon = raw.get("polygon")
    if isinstance(polygon, list) and len(polygon) >= 3:
        try:
            return AlertArea(polygon=[[float(x), float(y)] for x, y in polygon])
        except (TypeError, ValueError):
            return None
    return None


def _parse_one(raw: Any) -> MeteoAlert | None:
    """Return an alert, None for an all-clear entry, or raise ValueError for a bad one."""
    if not isinstance(raw, dict):
        raise ValueError("alert is not an object")
    event = str(raw.get("event") or raw.get("title") or "").strip()
    if not event:
        raise ValueError("missing event")
    word = str(raw.get("severity") or "").strip().lower()
    if word == "green":
        return None
    severity = SEVERITY_WORDS.get(word)
    if severity is None:
        raise ValueError(f"unknown severity {word!r}")
    description = str(raw.get("description") or "").strip() or None
    hazard = _hazard_of(event) or _hazard_of(description or "") or "other"
    raw_area = raw.get("area")
    area = _parse_area(raw_area) if raw_area else None
    if raw_area and area is None:
        raise ValueError("unreadable area")
    return MeteoAlert(
        id=str(raw.get("id") or f"{event}-{word}"),
        event=event,
        hazard=hazard,
        severity=severity,
        onset=_parse_dt(raw.get("onset")),
        expires=_parse_dt(raw.get("expires")),
        description=description,
        area=area,
    )


def parse_alert_payload(payload: Any) -> list[MeteoAlert]:
    """Parse a feed payload. One bad entry is skipped (and logged); it never hides the others."""
    items = payload.get("alerts") if isinstance(payload, dict) else payload
    if not isinstance(items, list):
        raise MeteoAlertError("Alert payload must be a list or an object with an 'alerts' list")
    alerts: list[MeteoAlert] = []
    for index, raw in enumerate(items):
        try:
            alert = _parse_one(raw)
        except (ValueError, TypeError) as exc:
            log.warning("Skipping alert #%d: %s", index, exc)
            continue
        if alert:
            alerts.append(alert)
    return alerts


# ---------------------------------------------------------------------------
# Matching alerts to a location
# ---------------------------------------------------------------------------
def _in_polygon(lng: float, lat: float, polygon: list[list[float]]) -> bool:
    """Ray casting point-in-polygon test (polygon points are [lng, lat])."""
    inside = False
    j = len(polygon) - 1
    for i, (xi, yi) in enumerate(polygon):
        xj, yj = polygon[j]
        if (yi > lat) != (yj > lat) and lng < (xj - xi) * (lat - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def alert_affects(alert: MeteoAlert, lat: float, lng: float, now: datetime) -> bool:
    if alert.expires and alert.expires < now:
        return False
    if alert.onset and alert.onset > now + HORIZON:
        return False
    area = alert.area
    if area is None:
        return True
    if area.bbox:
        min_lng, min_lat, max_lng, max_lat = area.bbox
        return min_lng <= lng <= max_lng and min_lat <= lat <= max_lat
    if area.polygon:
        return _in_polygon(lng, lat, area.polygon)
    return False


def alerts_for_point(
    alerts: list[MeteoAlert], lat: float, lng: float, now: datetime | None = None
) -> list[MeteoAlert]:
    now = now or datetime.now(KIGALI_TZ)
    return [a for a in alerts if alert_affects(a, lat, lng, now)]


# ---------------------------------------------------------------------------
# Providers
# ---------------------------------------------------------------------------
class MeteoAlertProvider(Protocol):
    name: str
    status: str  # "ok" | "unavailable" | "not_configured"

    async def active_alerts(self) -> list[MeteoAlert]: ...


class NullMeteoAlertProvider:
    name = "none"
    status = "not_configured"

    async def active_alerts(self) -> list[MeteoAlert]:
        return []


class FileMeteoAlertProvider:
    """Reads alerts from a JSON file: handy for testing before a real feed exists."""

    name = "file"

    def __init__(self, path: Path):
        self._path = path
        self.status = "ok"

    async def active_alerts(self) -> list[MeteoAlert]:
        try:
            alerts = parse_alert_payload(json.loads(self._path.read_text(encoding="utf-8")))
        except (OSError, ValueError, MeteoAlertError) as exc:
            log.warning("Could not read alert file %s: %s", self._path, exc)
            self.status = "unavailable"
            return []
        self.status = "ok"
        return alerts


class HttpMeteoAlertProvider:
    """Polls a JSON endpoint. Caches results and backs off for 60 s after a failure."""

    name = "http"

    def __init__(self, url: str, api_key: str | None, key_header: str, ttl_s: int = 600):
        self._url, self._api_key, self._key_header, self._ttl = url, api_key, key_header, ttl_s
        self._cache: tuple[float, list[MeteoAlert]] | None = None
        self.status = "ok"

    async def active_alerts(self) -> list[MeteoAlert]:
        now = time.monotonic()
        if self._cache and now - self._cache[0] < self._ttl:
            return self._cache[1]
        headers = {self._key_header: self._api_key} if self._api_key else {}
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                response = await client.get(self._url, headers=headers)
                response.raise_for_status()
                alerts = parse_alert_payload(response.json())
        except (httpx.HTTPError, ValueError, MeteoAlertError) as exc:
            log.warning("Meteo Rwanda alert feed failed: %s", exc)
            self.status = "unavailable"
            stale = self._cache[1] if self._cache else []
            self._cache = (now - self._ttl + 60, stale)  # retry in 60 seconds
            return stale
        self._cache = (now, alerts)
        self.status = "ok"
        return alerts


def build_meteo_provider() -> MeteoAlertProvider:
    url, file_path = os.getenv("METEO_ALERTS_URL"), os.getenv("METEO_ALERTS_FILE")
    if url:
        return HttpMeteoAlertProvider(
            url, os.getenv("METEO_ALERTS_KEY"), os.getenv("METEO_ALERTS_KEY_HEADER", "X-API-Key")
        )
    if file_path:
        return FileMeteoAlertProvider(Path(file_path))
    log.info("No Meteo Rwanda alert feed configured (METEO_ALERTS_URL / METEO_ALERTS_FILE)")
    return NullMeteoAlertProvider()