"""Erosion and terrace planner: slope + rain forecast + official alerts -> advice."""
from datetime import date, datetime, timezone
from typing import Literal

from pydantic import BaseModel

from i18n import Localized, say
from meteo_alerts import MeteoAlert
from risk import LEVEL_RANK, LEVELS, Finding
from terrain import RiskLevel, SlopeStats
from weather import KIGALI_TZ

# Hazards produced by risk.evaluate() that mean rain-driven runoff.
RAIN_HAZARDS = {"heavy_rain", "erosion"}
# Official alert hazards that count as erosion triggers.
OFFICIAL_RAIN_HAZARDS = {"heavy_rain", "flood"}
OFFICIAL_RANK = {"minor": 1, "moderate": 2, "severe": 3, "extreme": 3}
MAX_RANK = len(LEVELS)

Level = Literal["watch", "warning", "severe"]
Priority = Literal["high", "medium", "low"]

# What to recommend for each slope class: (action code, priority).
ACTIONS: dict[str, list[tuple[str, Priority]]] = {
    "high": [
        ("terraces", "high"),
        ("contour_ridges", "high"),
        ("drainage", "high"),
        ("cover_crops", "medium"),
        ("grass_strips", "medium"),
    ],
    "medium": [("contour_ridges", "medium"), ("cover_crops", "medium"), ("grass_strips", "low")],
    "low": [("maintain", "low")],
}


class ErosionAction(BaseModel):
    code: str
    priority: Priority
    title: Localized
    detail: Localized


class Trigger(BaseModel):
    source: Literal["forecast", "meteo_rwanda"]
    level: Level
    when: date | None = None
    detail: Localized


class ErosionAnalysis(BaseModel):
    parcel_id: str
    risk: RiskLevel
    risk_label: Localized
    slope: SlopeStats
    advisory_active: bool          # True = rain threatens a medium/high-risk parcel
    advisory_level: Level | None = None
    advisory: Localized
    triggers: list[Trigger]
    actions: list[ErosionAction]
    notes: list[Localized]
    weather_status: Literal["ok", "unavailable"]
    meteo_status: str
    generated_at: datetime


# ---- helpers ---------------------------------------------------------------
def _fmt(day: date) -> str:
    return f"{day.day:02d}/{day.month:02d}"


def _onset_day(alert: MeteoAlert) -> date:
    today = datetime.now(KIGALI_TZ).date()
    if alert.onset is None:
        return today
    return max(today, alert.onset.astimezone(KIGALI_TZ).date())


def _official_rank(alert: MeteoAlert) -> int:
    """Rank of an official alert; unknown severities count as the lowest level."""
    return OFFICIAL_RANK.get(alert.severity, 1)


def _official_level(alert: MeteoAlert) -> Level:
    return LEVELS[_official_rank(alert) - 1]


def _slope_adjusted(rank: int, risk: RiskLevel) -> int:
    """The same rain is more dangerous on a steep slope, so bump high-risk parcels one level."""
    return min(MAX_RANK, rank + 1) if risk == "high" else rank


# ---- analysis --------------------------------------------------------------
def collect_triggers(findings: list[Finding], official: list[MeteoAlert]) -> list[Trigger]:
    """Rain events (model forecast or official alerts) that can wash soil off a slope."""
    triggers: list[Trigger] = []

    for f in findings:
        if f.hazard == "heavy_rain":
            key = "erosion.trigger.rain_daily"
        elif f.hazard == "erosion":
            key = "erosion.trigger.rain_hourly"
        else:
            continue
        triggers.append(
            Trigger(
                source="forecast",
                level=f.level,
                when=f.forecast_date,
                detail=say(key, value=f"{f.value:g}", date=_fmt(f.forecast_date)),
            )
        )

    for alert in official:
        if alert.hazard not in OFFICIAL_RAIN_HAZARDS:
            continue
        triggers.append(
            Trigger(
                source="meteo_rwanda",
                level=_official_level(alert),
                when=_onset_day(alert),
                detail=say("erosion.trigger.meteo", event=alert.event, severity=alert.severity),
            )
        )

    return sorted(triggers, key=lambda t: (-LEVEL_RANK[t.level], t.when or date.max))


def build_actions(risk: RiskLevel) -> list[ErosionAction]:
    return [
        ErosionAction(
            code=code,
            priority=priority,
            title=say(f"erosion.rec.{code}.title"),
            detail=say(f"erosion.rec.{code}.detail"),
        )
        for code, priority in ACTIONS[risk]
    ]


def build_erosion_analysis(
    parcel_id: str,
    slope: SlopeStats,
    findings: list[Finding],
    official: list[MeteoAlert],
    *,
    weather_ok: bool,
    meteo_status: str,
) -> ErosionAnalysis:
    risk = slope.risk
    triggers = collect_triggers(findings, official)
    active = bool(triggers) and risk in ("medium", "high")

    level: Level | None = None
    if active:
        rank = _slope_adjusted(max(LEVEL_RANK[t.level] for t in triggers), risk)
        level = LEVELS[rank - 1]
        advisory = say(f"erosion.advisory.{risk}", slope=f"{slope.mean_deg:g}")
    elif not weather_ok and risk != "low":
        advisory = say("erosion.advisory.no_weather")
    elif risk == "low":
        advisory = say("erosion.advisory.low")
    else:
        advisory = say("erosion.advisory.none")

    notes = [say("erosion.note.resolution", res=slope.resolution_m)]
    if slope.is_mock:
        notes.append(say("erosion.note.mock"))

    return ErosionAnalysis(
        parcel_id=parcel_id,
        risk=risk,
        risk_label=say(f"erosion.risk.{risk}"),
        slope=slope,
        advisory_active=active,
        advisory_level=level,
        advisory=advisory,
        triggers=triggers,
        actions=build_actions(risk),
        notes=notes,
        weather_status="ok" if weather_ok else "unavailable",
        meteo_status=meteo_status,
        generated_at=datetime.now(timezone.utc),
    )


def apply_terrain(
    findings: list[Finding],
    risk: RiskLevel | None,
    mean_slope_deg: float,
    official: list[MeteoAlert],
) -> list[Finding]:
    """Used by the alert loop: add one 'slope_erosion' finding per rainy day for medium/high-risk parcels.

    The plain hourly 'erosion' finding is dropped on such parcels because the slope-aware
    alert replaces it. Flat (low-risk) parcels are returned unchanged.
    """
    if risk not in ("medium", "high"):
        return findings

    # Highest rain severity per day, from the forecast and from official alerts.
    rank_by_day: dict[date, int] = {}
    for f in findings:
        if f.hazard in RAIN_HAZARDS:
            rank_by_day[f.forecast_date] = max(rank_by_day.get(f.forecast_date, 0), LEVEL_RANK[f.level])
    for alert in official:
        if alert.hazard in OFFICIAL_RAIN_HAZARDS:
            day = _onset_day(alert)
            rank_by_day[day] = max(rank_by_day.get(day, 0), _official_rank(alert))

    slope_value = round(mean_slope_deg, 1)
    extra = [
        Finding("slope_erosion", LEVELS[_slope_adjusted(rank, risk) - 1], day, slope_value, "deg")
        for day, rank in rank_by_day.items()
    ]
    kept = [f for f in findings if f.hazard != "erosion"]
    return sorted(kept + extra, key=lambda f: (-LEVEL_RANK[f.level], f.forecast_date))