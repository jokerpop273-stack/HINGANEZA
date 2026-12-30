import asyncio
from dotenv import load_dotenv

load_dotenv()  # Loads environment variables from .env
import contextlib
import hashlib
import logging
import math
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Protocol

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

import doctor_store
import store
from advisory_routes import make_advisory_router
from alerts import AlertService
from auth import current_user, make_auth_router
from doctor_routes import maintenance_loop, make_doctor_router
from ejochat import EjoChatError, build_client, build_prompt
from irrigation import CallableMoistureFeed, TextureTableProvider
from meteo_alerts import build_meteo_provider
from models import (
    AdminCodes,
    Centroid,
    ChatContext,
    ChatRequest,
    ChatResponse,
    LayerName,
    Parcel,
    ParcelCreate,
    PolygonGeometry,
    Recommendation,
    SatelliteCell,
    SatelliteResponse,
    SatelliteStats,
    SoilNPK,
)
from notify import build_sms_sender, mask_phone
from risk import evaluate
from terrain import TerrainService, build_elevation_source
from vision import build_vision_client
from weather import OpenMeteoProvider, WeatherError, get_forecast

logging.basicConfig(level=logging.INFO, format="%(levelname)s  %(name)s: %(message)s")
log = logging.getLogger("agri.main")

sms_sender = build_sms_sender()
weather_provider = OpenMeteoProvider()
terrain_service = TerrainService(build_elevation_source())
meteo_provider = build_meteo_provider()
ejo_client = build_client()
vision_client = build_vision_client()
alerts_service = AlertService(
    weather=weather_provider,
    sms=sms_sender,
    terrain=terrain_service,
    meteo=meteo_provider,
)


@asynccontextmanager
async def lifespan(_: FastAPI):
    store.init_db()
    doctor_store.init_doctor_tables()
    tasks = [
        asyncio.create_task(alerts_service.run_forever()),
        asyncio.create_task(maintenance_loop()),
    ]
    yield
    for task in tasks:
        task.cancel()
    for task in tasks:
        with contextlib.suppress(asyncio.CancelledError):
            await task


app = FastAPI(
    title="Rwanda Smart Agri Decision Support System",
    version="0.4.0",
    lifespan=lifespan,
)

ALLOWED_ORIGINS = [
    "http://127.0.0.1:5173",
    "http://localhost:5173",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(make_auth_router(sms_sender))
app.include_router(alerts_service.router)
app.include_router(make_doctor_router(vision=vision_client, ejo=ejo_client, sms=sms_sender))


# ---------------------------------------------------------------------------
# Spatial helpers
# ---------------------------------------------------------------------------
def polygon_area_ha(ring: list[list[float]]) -> float:
    """Planar area (shoelace) after a local equirectangular projection."""
    lat0 = sum(p[1] for p in ring) / len(ring)
    kx = 111_320 * math.cos(math.radians(lat0))
    ky = 110_540
    pts = [(p[0] * kx, p[1] * ky) for p in ring]
    twice_area = 0.0
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        twice_area += x1 * y2 - x2 * y1
    return abs(twice_area) / 2 / 10_000


# ---------------------------------------------------------------------------
# UPI resolver (swap MockUpiResolver for the real land-registry lookup)
# ---------------------------------------------------------------------------
class ResolvedParcel(BaseModel):
    centroid: Centroid
    geometry: PolygonGeometry | None
    source: str
    is_mock: bool


class UpiResolver(Protocol):
    def resolve(self, upi: str) -> ResolvedParcel | None:
        """Return the parcel location, or None if the UPI does not exist."""
        ...


class MockUpiResolver:
    """Fake but repeatable location per UPI, for development only."""

    def resolve(self, upi: str) -> ResolvedParcel | None:
        digest = hashlib.sha256(upi.encode()).digest()
        a = int.from_bytes(digest[:4], "big") / 2**32
        b = int.from_bytes(digest[4:8], "big") / 2**32
        lat = -2.75 + a * 1.55
        lng = 29.1 + b * 1.6
        h = 0.0005
        ring = [
            [lng - h, lat - h],
            [lng + h, lat - h],
            [lng + h, lat + h],
            [lng - h, lat + h],
            [lng - h, lat - h],
        ]
        return ResolvedParcel(
            centroid=Centroid(lat=lat, lng=lng),
            geometry=PolygonGeometry(coordinates=[ring]),
            source="mock-upi-resolver",
            is_mock=True,
        )


upi_resolver: UpiResolver = MockUpiResolver()


# ---------------------------------------------------------------------------
# Mock satellite data (replace with the RSA feed)
# ---------------------------------------------------------------------------
LAYER_META = {
    "ndvi": {"base": 0.55, "amp": 0.35, "phase": 0.0, "unit": "NDVI (0-1)"},
    "soil_moisture": {"base": 0.38, "amp": 0.25, "phase": 1.7, "unit": "Volumetric fraction (0-1)"},
    "vigor": {"base": 0.60, "amp": 0.30, "phase": 3.1, "unit": "Vigor index (0-1)"},
}


def mock_index(layer: str, lat: float, lng: float) -> float:
    meta = LAYER_META[layer]
    wave = 0.6 * math.sin(lat * 95 + meta["phase"]) * math.cos(lng * 95 - meta["phase"])
    wave += 0.4 * math.sin(lat * 230 + lng * 170 + meta["phase"])
    return round(min(0.95, max(0.05, meta["base"] + meta["amp"] * wave)), 3)


# The advisory router needs mock_index, so it is mounted here, after the helper exists.
app.include_router(
    make_advisory_router(
        terrain=terrain_service,
        meteo=meteo_provider,
        weather=weather_provider,
        # Simulated feed: swap for a real soil-moisture product (RSA / RwaSIS) later.
        moisture=CallableMoistureFeed(
            lambda lat, lng: round(0.05 + 0.35 * mock_index("soil_moisture", lat, lng), 3),
            name="mock-soil-moisture",
            is_mock=True,
        ),
        hydrology=TextureTableProvider(),
    )
)


# ---------------------------------------------------------------------------
# Routes: health
# ---------------------------------------------------------------------------
@app.get("/health")
def health() -> dict:
    return {
        "status": "ok",
        "service": "rwanda-smart-agri-dss",
        "time": datetime.now(timezone.utc).isoformat(),
    }


# ---------------------------------------------------------------------------
# Routes: parcels (each farmer sees only their own)
# ---------------------------------------------------------------------------
def owned_parcel(parcel_id: str, user: dict) -> Parcel:
    row = store.get_parcel(parcel_id)
    if row is None or row["user_id"] != user["id"]:
        raise HTTPException(status_code=404, detail="Parcel not found")
    return Parcel.model_validate_json(row["data"])


@app.get("/api/v1/parcels", response_model=list[Parcel])
def list_parcels(user: dict = Depends(current_user)) -> list[Parcel]:
    return [Parcel.model_validate_json(r["data"]) for r in store.list_parcels(user["id"])]


@app.get("/api/v1/parcels/{parcel_id}", response_model=Parcel)
def get_parcel(parcel_id: str, user: dict = Depends(current_user)) -> Parcel:
    return owned_parcel(parcel_id, user)


@app.post("/api/v1/parcels", response_model=Parcel, status_code=201)
def create_parcel(payload: ParcelCreate, user: dict = Depends(current_user)) -> Parcel:
    if payload.lat is not None:
        resolved = ResolvedParcel(
            centroid=Centroid(lat=payload.lat, lng=payload.lng),
            geometry=None,
            source="farmer-gps",
            is_mock=False,
        )
    else:
        resolved = upi_resolver.resolve(payload.upi)
    if resolved is None:
        raise HTTPException(status_code=404, detail="UPI not found in the land registry")

    province, district, sector, cell, parcel_no = payload.upi.split("/")
    area_ha = (
        round(polygon_area_ha(resolved.geometry.coordinates[0]), 4)
        if resolved.geometry
        else None
    )

    parcel = Parcel(
        id=str(uuid.uuid4()),
        upi=payload.upi,
        name=payload.name or f"UPI {payload.upi}",
        crop=payload.crop,
        soil=payload.soil,
        admin=AdminCodes(
            province=province, district=district, sector=sector, cell=cell, parcel_no=parcel_no
        ),
        centroid=resolved.centroid,
        geometry=resolved.geometry,
        area_ha=area_ha,
        source=resolved.source,
        is_mock=resolved.is_mock,
        created_at=datetime.now(timezone.utc),
        sms_enabled=payload.sms_opt_in,
        phone_masked=mask_phone(user["phone"]) if payload.sms_opt_in else None,
    )

    saved = store.insert_parcel(
        parcel.id, user["id"], parcel.upi, parcel.created_at.isoformat(), parcel.model_dump_json()
    )
    if not saved:
        raise HTTPException(status_code=409, detail="This UPI has already been added")
    return parcel


# ---------------------------------------------------------------------------
# Routes: satellite layers
# ---------------------------------------------------------------------------
@app.get("/api/v1/satellite/ndvi", response_model=SatelliteResponse)
def get_satellite_layer(
    layer: LayerName = "ndvi",
    min_lat: float = Query(..., ge=-90, le=90),
    min_lng: float = Query(..., ge=-180, le=180),
    max_lat: float = Query(..., ge=-90, le=90),
    max_lng: float = Query(..., ge=-180, le=180),
    grid: int = Query(12, ge=4, le=30),
) -> SatelliteResponse:
    if min_lat >= max_lat or min_lng >= max_lng:
        raise HTTPException(status_code=422, detail="Bounding box min values must be below max values")
    if (max_lat - min_lat) > 6 or (max_lng - min_lng) > 6:
        raise HTTPException(status_code=422, detail="Requested area is too large; zoom in")

    dlat = (max_lat - min_lat) / grid
    dlng = (max_lng - min_lng) / grid
    cells: list[SatelliteCell] = []
    for i in range(grid):
        for j in range(grid):
            c_min_lat = min_lat + i * dlat
            c_min_lng = min_lng + j * dlng
            value = mock_index(layer, c_min_lat + dlat / 2, c_min_lng + dlng / 2)
            cells.append(
                SatelliteCell(
                    min_lat=c_min_lat,
                    min_lng=c_min_lng,
                    max_lat=c_min_lat + dlat,
                    max_lng=c_min_lng + dlng,
                    value=value,
                )
            )

    values = [c.value for c in cells]
    return SatelliteResponse(
        layer=layer,
        unit=LAYER_META[layer]["unit"],
        source="mock-generator",
        is_mock=True,
        grid=grid,
        cells=cells,
        stats=SatelliteStats(
            min=min(values), max=max(values), mean=round(sum(values) / len(values), 3)
        ),
        generated_at=datetime.now(timezone.utc),
    )


# ---------------------------------------------------------------------------
# Routes: agronomic chat (EjoChat when configured, rule-based engine as fallback)
# ---------------------------------------------------------------------------
# Illustrative thresholds (mg/kg). Calibrate against local lab/RAB guidance.
SOIL_LOW = {"n": 20.0, "p": 15.0, "k": 100.0}

CROP_ALIASES = {
    "maize": "maize", "corn": "maize", "bean": "beans", "beans": "beans",
    "cassava": "cassava", "potato": "potato", "potatoes": "potato",
    "banana": "banana", "bananas": "banana",
    "coffee": "coffee", "tea": "tea", "rice": "rice", "sorghum": "sorghum",
}

PRIORITY_ORDER = {"high": 0, "medium": 1, "low": 2}


def rwanda_season(month: int) -> str:
    if month in (9, 10, 11, 12, 1):
        return "Season A (about Sep-Jan)"
    if 2 <= month <= 6:
        return "Season B (about Feb-Jun)"
    return "Season C (dry season; best suited to marshland or irrigated plots)"


def detect_crop(message: str) -> str | None:
    for word in message.lower().replace(",", " ").replace("?", " ").split():
        if word in CROP_ALIASES:
            return CROP_ALIASES[word]
    return None


def build_advice(
    message: str,
    crop: str | None,
    soil: SoilNPK | None,
    ndvi: float | None,
) -> list[Recommendation]:
    text = message.lower()
    recs: list[Recommendation] = []

    wants_fertilizer = any(w in text for w in ("fertil", "npk", "nutrient", "manure", "soil"))
    wants_planting = any(w in text for w in ("plant", "sow", "season", "when"))
    wants_pest = any(w in text for w in ("pest", "disease", "insect", "worm", "blight"))
    wants_water = any(w in text for w in ("water", "irrigat", "dry", "rain", "drought"))

    if ndvi is not None:
        if ndvi < 0.3:
            recs.append(Recommendation(
                title="Possible crop stress",
                detail=f"NDVI at this parcel is {ndvi:.2f} (low). Scout the field within a few days for drought stress, pest damage or nutrient deficiency.",
                priority="high"))
        elif ndvi < 0.55:
            recs.append(Recommendation(
                title="Moderate vegetation vigor",
                detail=f"NDVI is {ndvi:.2f}. Check weeding, moisture and plant spacing, and re-check next week.",
                priority="medium"))
        else:
            recs.append(Recommendation(
                title="Vegetation looks healthy",
                detail=f"NDVI is {ndvi:.2f}. Keep up current practices and keep monitoring.",
                priority="low"))

    if soil is not None:
        labels = {"n": "Nitrogen", "p": "Phosphorus", "k": "Potassium"}
        fixes = {
            "n": "Apply nitrogen in split doses (urea, or well-decomposed manure/compost) rather than all at once.",
            "p": "Apply a phosphorus source such as DAP/TSP or compost at planting.",
            "k": "Apply potassium (e.g. KCl) or add manure and crop residues.",
        }
        for key in ("n", "p", "k"):
            value = getattr(soil, key)
            if value is not None and value < SOIL_LOW[key]:
                recs.append(Recommendation(
                    title=f"Low {labels[key]}",
                    detail=f"{labels[key]} is {value:g} mg/kg, below the {SOIL_LOW[key]:g} mg/kg guide level. {fixes[key]}",
                    priority="high" if key == "n" else "medium"))
        if not any(r.title.startswith("Low ") for r in recs):
            recs.append(Recommendation(
                title="Nutrient levels adequate",
                detail="N, P and K are at or above the guide levels; maintain with organic matter and crop rotation.",
                priority="low"))
    elif wants_fertilizer:
        recs.append(Recommendation(
            title="Get a soil test first",
            detail="No NPK data is available. A soil test avoids over- or under-applying fertilizer and saves cost.",
            priority="medium"))

    if wants_planting:
        season = rwanda_season(datetime.now(timezone.utc).month)
        crop_text = f" for {crop}" if crop else ""
        recs.append(Recommendation(
            title="Planting window",
            detail=f"It is currently {season}. Plant{crop_text} at the onset of steady rains, use certified seed, and confirm the recommended spacing with your local RAB extension officer.",
            priority="medium"))

    if wants_pest:
        recs.append(Recommendation(
            title="Scout and identify before spraying",
            detail="Walk the field in a zigzag pattern, inspect leaf undersides, and photograph symptoms. Use integrated pest management and ask your extension officer before applying chemicals.",
            priority="high"))

    if wants_water:
        recs.append(Recommendation(
            title="Moisture management",
            detail="Mulch to hold soil moisture, build terraces or contour ridges on slopes to reduce runoff, and irrigate early morning or late evening if water is available.",
            priority="medium"))

    if not recs:
        recs.append(Recommendation(
            title="Share more context",
            detail="Select a parcel on the map or ask about fertilizer, planting time, pests or water, and I can tailor the advice.",
            priority="low"))

    return sorted(recs, key=lambda r: PRIORITY_ORDER[r.priority])


async def weather_risks(parcel: Parcel, crop: str | None) -> list[str] | None:
    """English one-line risk descriptions, or None if the forecast is unavailable."""
    try:
        forecasts = await get_forecast(
            weather_provider, parcel.centroid.lat, parcel.centroid.lng
        )
    except WeatherError:
        return None
    return [
        f"{f.hazard} ({f.level}) on {f.forecast_date.isoformat()}: {f.value:g} {f.unit}"
        for f in evaluate(forecasts, crop)
    ][:6]


@app.post("/api/v1/chat/recommend", response_model=ChatResponse)
async def chat_recommend(
    payload: ChatRequest, user: dict = Depends(current_user)
) -> ChatResponse:
    parcel = owned_parcel(payload.parcel_id, user) if payload.parcel_id else None

    crop = payload.crop or (parcel.crop if parcel else None) or detect_crop(payload.message)
    soil = payload.soil or (parcel.soil if parcel else None)
    # Satellite values are simulated, so they must not drive advice. Restore with the real feed.
    ndvi = None
    context = ChatContext(
        parcel_name=parcel.name if parcel else None, crop=crop, ndvi=ndvi, soil=soil
    )

    if ejo_client is not None:
        # NDVI is mock data for now, so it is deliberately NOT sent to EjoChat.
        risks = await weather_risks(parcel, crop) if parcel else None
        prompt = build_prompt(
            payload.message,
            crop=crop,
            soil=soil.model_dump(exclude_none=True) if soil else None,
            area_ha=parcel.area_ha if parcel else None,
            season=rwanda_season(datetime.now(timezone.utc).month),
            risks=risks,
        )
        try:
            reply = await ejo_client.ask(prompt)
            return ChatResponse(
                reply=reply,
                recommendations=[],
                context=context,
                engine="ejochat",
                generated_at=datetime.now(timezone.utc),
            )
        except EjoChatError as exc:
            log.warning("EjoChat failed, using the rules engine instead: %s", exc)

    recs = build_advice(payload.message, crop, soil, ndvi)
    intro = (
        f"Here is my advice for {parcel.name}" + (f" ({crop})" if crop else "") + "."
        if parcel
        else "Here is my general advice" + (f" for {crop}" if crop else "") + "."
    )
    reply = f"{intro} I found {len(recs)} recommendation{'s' if len(recs) != 1 else ''}, most urgent first."

    return ChatResponse(
        reply=reply,
        recommendations=recs,
        context=context,
        engine="rules-v1",
        generated_at=datetime.now(timezone.utc),
    )