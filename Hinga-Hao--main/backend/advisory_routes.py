"""HTTP endpoints: GET /api/v1/erosion-analysis and GET /api/v1/irrigation-advice."""
import asyncio
import logging

from fastapi import APIRouter, Depends, HTTPException, Query

import store
from auth import current_user
from erosion import ErosionAnalysis, build_erosion_analysis
from irrigation import (
    IrrigationAdvice,
    IrrigationError,
    SoilHydrologyProvider,
    SoilMoistureFeed,
    SoilTexture,
    build_irrigation_advice,
)
from meteo_alerts import MeteoAlertProvider, alerts_for_point
from models import Parcel
from risk import evaluate
from terrain import ElevationUnavailable, TerrainService
from weather import WeatherError, WeatherProvider, get_forecast

log = logging.getLogger("agri.advisory")


def make_advisory_router(
    *,
    terrain: TerrainService,
    meteo: MeteoAlertProvider,
    weather: WeatherProvider,
    moisture: SoilMoistureFeed,
    hydrology: SoilHydrologyProvider,
) -> APIRouter:
    router = APIRouter(prefix="/api/v1", tags=["advisory"])

    def owned(parcel_id: str, user: dict) -> Parcel:
        row = store.get_parcel(parcel_id)
        if row is None or row["user_id"] != user["id"]:
            raise HTTPException(status_code=404, detail="Parcel not found")
        return Parcel.model_validate_json(row["data"])

    @router.get("/erosion-analysis", response_model=ErosionAnalysis)
    async def erosion_analysis(
        parcel_id: str = Query(min_length=1, max_length=64),
        user: dict = Depends(current_user),
    ) -> ErosionAnalysis:
        parcel = owned(parcel_id, user)
        try:
            slope = await asyncio.to_thread(terrain.analyze, parcel)
        except ElevationUnavailable as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

        findings, weather_ok = [], True
        try:
            forecasts = await get_forecast(weather, parcel.centroid.lat, parcel.centroid.lng)
            findings = evaluate(forecasts, parcel.crop)
        except WeatherError as exc:
            # Slope-based advice is still useful without a forecast.
            log.warning("Erosion analysis without forecast: %s", exc)
            weather_ok = False

        official = alerts_for_point(
            await meteo.active_alerts(), parcel.centroid.lat, parcel.centroid.lng
        )
        return build_erosion_analysis(
            parcel.id, slope, findings, official, weather_ok=weather_ok, meteo_status=meteo.status
        )

    @router.get("/irrigation-advice", response_model=IrrigationAdvice)
    async def irrigation_advice(
        parcel_id: str = Query(min_length=1, max_length=64),
        soil_texture: SoilTexture | None = None,
        soil_moisture: float | None = Query(default=None, ge=0.0, le=0.6),
        user: dict = Depends(current_user),
    ) -> IrrigationAdvice:
        """soil_moisture (m3/m3) lets a farmer or sensor override the satellite value."""
        parcel = owned(parcel_id, user)
        try:
            forecasts = await get_forecast(weather, parcel.centroid.lat, parcel.centroid.lng)
            return build_irrigation_advice(
                parcel,
                forecasts,
                moisture,
                hydrology,
                texture=soil_texture,
                moisture_override=soil_moisture,
            )
        except (WeatherError, IrrigationError) as exc:
            raise HTTPException(status_code=502, detail=f"Forecast unavailable: {exc}") from exc

    return router