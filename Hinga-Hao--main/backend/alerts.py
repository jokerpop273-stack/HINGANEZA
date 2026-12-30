import asyncio
import logging
import os
import uuid
from datetime import date, datetime, timezone
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

import store
from auth import current_user
from models import Parcel
from notify import SmsSender
from risk import LEVEL_RANK, Finding, evaluate
from erosion import apply_terrain
from meteo_alerts import MeteoAlertProvider, alerts_for_point
from terrain import ElevationUnavailable, TerrainService
from texts import HELP_RW, advice_for, build_message, build_sms, day_label, sms_item, title_for
from weather import (
    KIGALI_TZ,
    DailyForecast,
    WeatherError,
    WeatherProvider,
    get_forecast,
    simulated_forecast,
)

log = logging.getLogger("agri.alerts")

SmsStatus = Literal["sent", "failed", "skipped"]


class RiskOut(BaseModel):
    hazard: str
    level: str
    forecast_date: date
    value: float
    unit: str
    title_rw: str
    message_rw: str
    advice_rw: list[str]


class Alert(RiskOut):
    id: str
    parcel_id: str
    sms_status: SmsStatus = "skipped"
    simulated: bool = False
    read: bool = False
    created_at: datetime


class ParcelWeather(BaseModel):
    parcel_id: str
    provider: str
    forecasts: list[DailyForecast]
    risks: list[RiskOut]


def describe(finding: Finding, parcel: Any) -> RiskOut:
    when = day_label(finding.forecast_date, datetime.now(KIGALI_TZ).date())
    return RiskOut(
        hazard=finding.hazard,
        level=finding.level,
        forecast_date=finding.forecast_date,
        value=finding.value,
        unit=finding.unit,
        title_rw=title_for(finding.hazard, finding.level),
        message_rw=build_message(finding.hazard, finding.level, finding.value, when, parcel.name),
        advice_rw=advice_for(finding.hazard, parcel.crop) + [HELP_RW],
    )


def _owned(parcel_id: str, user: dict) -> dict:
    row = store.get_parcel(parcel_id)
    if row is None or row["user_id"] != user["id"]:
        raise HTTPException(status_code=404, detail="Parcel not found")
    return row


class AlertService:
    def __init__(
        self,
        weather: WeatherProvider,
        sms: SmsSender,
        terrain: TerrainService | None = None,
        meteo: MeteoAlertProvider | None = None,
        *,
        interval_s: int = 3 * 3600,
        sms_min_level: str = "warning",
    ):
        self._weather = weather
        self._sms = sms
        self._terrain = terrain
        self._meteo = meteo
        self._interval_s = interval_s
        self._sms_min_rank = LEVEL_RANK[sms_min_level]

        self.router = APIRouter(prefix="/api/v1", tags=["weather and alerts"])
        self._add_routes()

    # ---- core logic ------------------------------------------------------
    async def check_parcel(
        self,
        parcel: Parcel,
        phone: str | None,
        forecasts: list[DailyForecast],
        *,
        simulated: bool = False,
    ) -> list[Alert]:
        fresh: list[tuple[Finding, Alert]] = []
        for finding in await self._findings(parcel, forecasts):
            key = f"{parcel.id}|{finding.hazard}|{finding.forecast_date.isoformat()}|{int(simulated)}"
            previous = store.get_level(key)
            if previous and LEVEL_RANK[previous] >= LEVEL_RANK[finding.level]:
                continue  # already alerted at this severity or higher

            alert = Alert(
                **describe(finding, parcel).model_dump(),
                id=str(uuid.uuid4()),
                parcel_id=parcel.id,
                simulated=simulated,
                created_at=datetime.now(timezone.utc),
            )
            store.set_level(key, parcel.id, finding.level)
            store.insert_alert(
                alert.id, parcel.id, alert.created_at.isoformat(), alert.model_dump_json()
            )
            fresh.append((finding, alert))

        await self._send_sms(parcel, phone, fresh)
        return [alert for _, alert in fresh]

    async def _findings(self, parcel: Parcel, forecasts: list[DailyForecast]) -> list[Finding]:
        """Forecast findings, made slope-aware (terraces/erosion) for sloping parcels."""
        # 1. Generate base crop findings from weather forecasts
        findings = evaluate(forecasts, parcel.crop)

        # 2. Fetch official Meteo Rwanda alerts if service is configured
        official = []
        if self._meteo is not None:
            try:
                active = await self._meteo.active_alerts()
                if active and hasattr(parcel, "centroid") and parcel.centroid:
                    official = alerts_for_point(active, parcel.centroid.lat, parcel.centroid.lng)
            except Exception as exc:
                log.warning("Failed to fetch official meteo alerts for parcel %s: %s", parcel.id, exc)

        # 3. Analyze terrain/slope risk
        if self._terrain is None:
            return findings

        try:
            slope = await asyncio.to_thread(self._terrain.analyze, parcel)
            return apply_terrain(findings, slope.risk, slope.mean_deg, official)
        except ElevationUnavailable as exc:
            log.warning("No slope data for parcel %s: %s", parcel.id, exc)
            return findings
        except Exception as exc:
            log.error("Unexpected error analyzing terrain for parcel %s: %s", parcel.id, exc)
            return findings

    async def _send_sms(
        self, parcel: Parcel, phone: str | None, fresh: list[tuple[Finding, Alert]]
    ) -> None:
        urgent = [(f, a) for f, a in fresh if LEVEL_RANK[f.level] >= self._sms_min_rank]
        if not phone or not urgent:
            return

        today = datetime.now(KIGALI_TZ).date()
        top = urgent[0][0]
        items = [sms_item(f.hazard, f.value, day_label(f.forecast_date, today)) for f, _ in urgent[:3]]
        action = advice_for(top.hazard, parcel.crop)[0]
        text = build_sms(parcel.name, top.level, items, action)

        try:
            await self._sms.send(phone, text)
            status: SmsStatus = "sent"
        except Exception:  # noqa: BLE001 - log and mark as failed, never crash the loop
            log.exception("SMS failed for parcel %s", parcel.id)
            status = "failed"

        for _, alert in urgent:
            alert.sms_status = status
            store.update_alert(alert.id, alert.model_dump_json())

    async def check_all(self, user_id: str | None = None) -> int:
        created = 0
        for row in store.list_parcels(user_id):
            parcel = Parcel.model_validate_json(row["data"])
            phone = row["phone"] if parcel.sms_enabled else None
            try:
                forecasts = await get_forecast(
                    self._weather, parcel.centroid.lat, parcel.centroid.lng
                )
            except WeatherError as exc:
                log.warning("Skipping parcel %s: %s", parcel.id, exc)
                continue
            created += len(await self.check_parcel(parcel, phone, forecasts))
        return created

    async def run_forever(self) -> None:
        await asyncio.sleep(10)  # let the server finish starting
        while True:
            try:
                created = await self.check_all()
                log.info("Weather check finished, %d new alert(s)", created)
            except Exception:  # noqa: BLE001
                log.exception("Weather check failed")
            await asyncio.sleep(self._interval_s)

    # ---- routes ----------------------------------------------------------
    def _add_routes(self) -> None:
        router = self.router

        @router.get("/parcels/{parcel_id}/weather", response_model=ParcelWeather)
        async def parcel_weather(
            parcel_id: str, user: dict = Depends(current_user)
        ) -> ParcelWeather:
            parcel = Parcel.model_validate_json(_owned(parcel_id, user)["data"])
            try:
                forecasts = await get_forecast(
                    self._weather, parcel.centroid.lat, parcel.centroid.lng
                )
            except WeatherError as exc:
                raise HTTPException(status_code=502, detail=str(exc)) from exc
            return ParcelWeather(
                parcel_id=parcel.id,
                provider=self._weather.name,
                forecasts=forecasts,
                risks=[describe(f, parcel) for f in evaluate(forecasts, parcel.crop)],
            )

        @router.get("/alerts", response_model=list[Alert])
        def list_alerts(
            parcel_id: str | None = None,
            unread_only: bool = False,
            user: dict = Depends(current_user),
        ) -> list[Alert]:
            items = [Alert.model_validate_json(d) for d in store.list_alerts(user["id"], parcel_id)]
            if unread_only:
                items = [a for a in items if not a.read]
            return items

        @router.post("/alerts/{alert_id}/read", response_model=Alert)
        def mark_read(alert_id: str, user: dict = Depends(current_user)) -> Alert:
            row = store.get_alert(alert_id)
            if row is None or row["user_id"] != user["id"]:
                raise HTTPException(status_code=404, detail="Alert not found")
            alert = Alert.model_validate_json(row["data"])
            alert.read = True
            store.update_alert(alert.id, alert.model_dump_json())
            return alert

        @router.post("/alerts/check-now")
        async def check_now(user: dict = Depends(current_user)) -> dict:
            return {"created": await self.check_all(user["id"])}

        @router.post("/alerts/simulate/{parcel_id}", response_model=list[Alert])
        async def simulate(
            parcel_id: str,
            scenario: Literal["storm", "heat"] = "storm",
            user: dict = Depends(current_user),
        ) -> list[Alert]:
            if os.getenv("ALLOW_SIMULATION", "1") != "1":
                raise HTTPException(status_code=404, detail="Not found")
            row = _owned(parcel_id, user)
            parcel = Parcel.model_validate_json(row["data"])
            phone = row["phone"] if parcel.sms_enabled else None
            store.clear_simulated_levels(parcel_id)
            return await self.check_parcel(
                parcel, phone, simulated_forecast(scenario), simulated=True
            )