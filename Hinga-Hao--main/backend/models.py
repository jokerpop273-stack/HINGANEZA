import re
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

RWANDA_LAT = (-2.9, -1.0)
RWANDA_LNG = (28.8, 30.95)

CropName = Literal[
    "maize", "beans", "cassava", "potato", "banana", "coffee", "tea", "rice", "sorghum", "other"
]
LayerName = Literal["ndvi", "soil_moisture", "vigor"]
Priority = Literal["high", "medium", "low"]

# Assumed UPI format: province/district/sector/cell/parcel, e.g. 1/03/05/01/1234.
# Verify against a real land title.
UPI_PATTERN = re.compile(r"^\d/\d{2}/\d{2}/\d{2}/\d{1,6}$")


def normalize_upi(raw: str) -> str:
    return re.sub(r"\s+", "", raw).replace("\\", "/").replace("-", "/")


class SoilNPK(BaseModel):
    """Soil nutrient levels in mg/kg."""

    n: float | None = Field(None, ge=0, le=10000)
    p: float | None = Field(None, ge=0, le=10000)
    k: float | None = Field(None, ge=0, le=10000)


class PolygonGeometry(BaseModel):
    """GeoJSON Polygon with a single exterior ring, positions as [lng, lat]."""

    type: Literal["Polygon"] = "Polygon"
    coordinates: list[list[list[float]]]

    @field_validator("coordinates")
    @classmethod
    def validate_ring(cls, rings: list[list[list[float]]]) -> list[list[list[float]]]:
        if len(rings) != 1:
            raise ValueError("Exactly one exterior ring is required")
        ring = rings[0]
        if len(ring) < 4:
            raise ValueError("A closed ring needs at least 4 positions")
        for pos in ring:
            if len(pos) != 2:
                raise ValueError("Each position must be [lng, lat]")
            lng, lat = pos
            if not (
                RWANDA_LNG[0] <= lng <= RWANDA_LNG[1]
                and RWANDA_LAT[0] <= lat <= RWANDA_LAT[1]
            ):
                raise ValueError("Position is outside Rwanda's bounds")
        if ring[0] != ring[-1]:
            raise ValueError("Ring must be closed (first == last position)")
        return rings


class Centroid(BaseModel):
    lat: float
    lng: float


class AdminCodes(BaseModel):
    province: str
    district: str
    sector: str
    cell: str
    parcel_no: str


class ParcelCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    upi: str = Field(max_length=40)
    name: str | None = Field(None, max_length=80)
    crop: CropName = "maize"
    soil: SoilNPK | None = None
    sms_opt_in: bool = False  # SMS goes to the verified login number
    # Optional GPS position from the farmer's phone, used instead of the UPI lookup.
    lat: float | None = Field(None, ge=RWANDA_LAT[0], le=RWANDA_LAT[1])
    lng: float | None = Field(None, ge=RWANDA_LNG[0], le=RWANDA_LNG[1])

    @model_validator(mode="after")
    def check_position(self):
        if (self.lat is None) != (self.lng is None):
            raise ValueError("Send both lat and lng, or neither")
        return self

    @field_validator("upi")
    @classmethod
    def check_upi(cls, value: str) -> str:
        cleaned = normalize_upi(value)
        if not UPI_PATTERN.match(cleaned):
            raise ValueError(
                "UPI must look like 1/03/05/01/1234 (province/district/sector/cell/parcel)"
            )
        return cleaned


class Parcel(BaseModel):
    id: str
    upi: str
    name: str
    crop: CropName
    soil: SoilNPK | None = None
    admin: AdminCodes
    centroid: Centroid
    geometry: PolygonGeometry | None = None
    area_ha: float | None = None
    source: str
    is_mock: bool
    created_at: datetime
    sms_enabled: bool = False
    phone_masked: str | None = None


class SatelliteCell(BaseModel):
    min_lat: float
    min_lng: float
    max_lat: float
    max_lng: float
    value: float


class SatelliteStats(BaseModel):
    min: float
    max: float
    mean: float


class SatelliteResponse(BaseModel):
    layer: LayerName
    unit: str
    source: str
    is_mock: bool
    grid: int
    cells: list[SatelliteCell]
    stats: SatelliteStats
    generated_at: datetime


class ChatRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    message: str = Field(min_length=1, max_length=1000)
    parcel_id: str | None = None
    crop: CropName | None = None
    soil: SoilNPK | None = None


class Recommendation(BaseModel):
    title: str
    detail: str
    priority: Priority


class ChatContext(BaseModel):
    parcel_name: str | None = None
    crop: str | None = None
    ndvi: float | None = None
    soil: SoilNPK | None = None


class ChatResponse(BaseModel):
    reply: str
    recommendations: list[Recommendation]
    context: ChatContext
    engine: str
    generated_at: datetime