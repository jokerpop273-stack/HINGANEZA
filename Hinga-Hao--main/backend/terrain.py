"""Elevation access and slope analysis for the erosion planner.

Elevation source is chosen at start-up from environment variables:
  DEM_DIR   folder of SRTM .hgt tiles (standard library only, no extra packages)
  DEM_PATH  a single GeoTIFF or other raster GDAL can read (needs: pip install rasterio)
  neither   simulated terrain, for development only
"""
import logging
import math
import os
import sys
import threading
from array import array
from pathlib import Path
from typing import Literal, Protocol

from pydantic import BaseModel

from models import Parcel

log = logging.getLogger("agri.terrain")

HIGH_SLOPE_DEG = 15.0    # above this: high erosion risk
MEDIUM_SLOPE_DEG = 5.0  # from this up to HIGH_SLOPE_DEG: medium
SRTM_VOID = -32768
MAX_GRID = 60            # samples per side, keeps very large parcels cheap
MAX_TILES_IN_MEMORY = 4
M_PER_DEG_LAT = 110_540.0
M_PER_DEG_LNG_EQ = 111_320.0

RiskLevel = Literal["low", "medium", "high"]


class ElevationUnavailable(Exception):
    """No usable elevation data covers the requested location."""


class ElevationSource(Protocol):
    name: str
    is_mock: bool

    def step_deg(self, lat: float, lng: float) -> float:
        """Native grid spacing in degrees at this location."""
        ...

    def elevation(self, lat: float, lng: float) -> float | None:
        """Metres above sea level, None for a void cell. Raises ElevationUnavailable if uncovered."""
        ...


class SlopeStats(BaseModel):
    mean_deg: float
    max_deg: float
    steep_share: float  # fraction of sampled cells steeper than HIGH_SLOPE_DEG
    cells: int
    resolution_m: float
    source: str
    is_mock: bool
    risk: RiskLevel


# ---------------------------------------------------------------------------
# Sources
# ---------------------------------------------------------------------------
class HgtElevationSource:
    """SRTM .hgt tiles (raw big-endian int16 grids, 1 or 3 arc-second).

    Tile names follow the lower-left corner, e.g. Kigali (-1.94, 30.06) is S02E030.hgt.
    Rwanda needs six tiles: S03/S02 x E028/E029/E030. A 1 arc-second tile is ~26 MB in memory.
    """

    name = "srtm-hgt"
    is_mock = False

    def __init__(self, directory: Path):
        self._dir = directory
        self._tiles: dict[str, tuple[array, int]] = {}
        self._lock = threading.Lock()

    @staticmethod
    def _tile_name(lat: float, lng: float) -> str:
        la, lo = math.floor(lat), math.floor(lng)
        return f"{'N' if la >= 0 else 'S'}{abs(la):02d}{'E' if lo >= 0 else 'W'}{abs(lo):03d}"

    def _read(self, name: str) -> tuple[array, int]:
        path = self._dir / f"{name}.hgt"
        if not path.is_file():
            raise ElevationUnavailable(f"Elevation tile {name}.hgt not found in {self._dir}")
        data = array("h")
        with path.open("rb") as fh:
            data.fromfile(fh, path.stat().st_size // 2)
        if sys.byteorder == "little":
            data.byteswap()  # files are big-endian
        size = math.isqrt(len(data))
        if size * size != len(data):
            raise ElevationUnavailable(f"{name}.hgt is not a square SRTM grid")
        return data, size

    def _tile(self, lat: float, lng: float) -> tuple[array, int]:
        name = self._tile_name(lat, lng)
        with self._lock:
            tile = self._tiles.get(name)
            if tile is None:
                tile = self._read(name)
                self._tiles[name] = tile
                while len(self._tiles) > MAX_TILES_IN_MEMORY:
                    self._tiles.pop(next(iter(self._tiles)))  # drop the oldest
            return tile

    def step_deg(self, lat: float, lng: float) -> float:
        return 1.0 / (self._tile(lat, lng)[1] - 1)

    def elevation(self, lat: float, lng: float) -> float | None:
        data, size = self._tile(lat, lng)
        row = round((math.floor(lat) + 1 - lat) * (size - 1))  # row 0 is the tile's north edge
        col = round((lng - math.floor(lng)) * (size - 1))
        value = data[row * size + col]
        return None if value == SRTM_VOID else float(value)


class RasterioElevationSource:
    """Any raster GDAL can open (GeoTIFF etc.) in geographic coordinates (EPSG:4326)."""

    name = "rasterio-dem"
    is_mock = False

    def __init__(self, path: Path):
        try:
            import rasterio  # optional dependency, imported lazily
        except ImportError as exc:
            raise RuntimeError(
                "DEM_PATH is set but rasterio is not installed. Run: python -m pip install rasterio"
            ) from exc

        self._ds = rasterio.open(path)
        if not self._ds.crs or not self._ds.crs.is_geographic:
            raise RuntimeError("The DEM must use geographic coordinates (EPSG:4326)")
        self._lock = threading.Lock()  # rasterio datasets are not thread-safe

    def step_deg(self, lat: float, lng: float) -> float:
        return abs(self._ds.res[1])

    def elevation(self, lat: float, lng: float) -> float | None:
        b = self._ds.bounds
        if not (b.left <= lng <= b.right and b.bottom <= lat <= b.top):
            raise ElevationUnavailable("Location is outside the DEM raster")
        with self._lock:
            value = next(self._ds.sample([(lng, lat)]))[0]
        if self._ds.nodata is not None and value == self._ds.nodata:
            return None
        return float(value)


class MockElevationSource:
    """Smooth made-up terrain with slopes from flat to ~28 degrees. Development only."""

    name = "mock-terrain"
    is_mock = True

    def step_deg(self, lat: float, lng: float) -> float:
        return 1.0 / 3600  # 1 arc-second

    def elevation(self, lat: float, lng: float) -> float | None:
        return (
            1600
            + 450 * math.sin(lat * 95) * math.cos(lng * 95)
            + 40 * math.sin(lat * 400 + lng * 300)
        )


def build_elevation_source() -> ElevationSource:
    dem_path, dem_dir = os.getenv("DEM_PATH"), os.getenv("DEM_DIR")
    if dem_path:
        log.info("Using raster DEM %s", dem_path)
        return RasterioElevationSource(Path(dem_path))
    if dem_dir:
        log.info("Using SRTM tiles from %s", dem_dir)
        return HgtElevationSource(Path(dem_dir))
    log.warning("No DEM configured (DEM_DIR / DEM_PATH); using SIMULATED terrain")
    return MockElevationSource()


# ---------------------------------------------------------------------------
# Slope maths
# ---------------------------------------------------------------------------
def classify(mean_slope_deg: float) -> RiskLevel:
    if mean_slope_deg > HIGH_SLOPE_DEG:
        return "high"
    if mean_slope_deg >= MEDIUM_SLOPE_DEG:
        return "medium"
    return "low"


def slope_cells(elev: list[list[float | None]], dx_m: float, dy_m: float) -> list[float]:
    """Slope in degrees for every interior cell (rows run north to south).

    Uses central differences on the four neighbours. Cells with a void neighbour are skipped.
    """
    slopes: list[float] = []
    for i in range(1, len(elev) - 1):
        for j in range(1, len(elev[0]) - 1):
            north, south = elev[i - 1][j], elev[i + 1][j]
            east, west = elev[i][j + 1], elev[i][j - 1]
            if None in (north, south, east, west):
                continue
            dz_dx = (east - west) / (2 * dx_m)
            dz_dy = (north - south) / (2 * dy_m)
            slopes.append(math.degrees(math.atan(math.hypot(dz_dx, dz_dy))))
    return slopes


def _bounds(parcel: Parcel) -> tuple[float, float, float, float]:
    """(min_lat, min_lng, max_lat, max_lng) of the parcel, or a small box around its centre."""
    if parcel.geometry:
        ring = parcel.geometry.coordinates[0]
        lngs, lats = [p[0] for p in ring], [p[1] for p in ring]
        return min(lats), min(lngs), max(lats), max(lngs)
    c, pad = parcel.centroid, 0.0004
    return c.lat - pad, c.lng - pad, c.lat + pad, c.lng + pad


class TerrainService:
    """Computes (and caches) slope statistics per parcel. DEM data does not change, so caching is safe."""

    def __init__(self, source: ElevationSource):
        self._source = source
        self._cache: dict[str, SlopeStats] = {}

    def analyze(self, parcel: Parcel) -> SlopeStats:
        """Blocking: call with asyncio.to_thread from async code."""
        cached = self._cache.get(parcel.id)
        if cached:
            return cached

        min_lat, min_lng, max_lat, max_lng = _bounds(parcel)
        mid_lat, mid_lng = (min_lat + max_lat) / 2, (min_lng + max_lng) / 2
        base = self._source.step_deg(mid_lat, mid_lng)
        step_lat = max(base, (max_lat - min_lat) / (MAX_GRID - 3))
        step_lng = max(base, (max_lng - min_lng) / (MAX_GRID - 3))
        rows = max(3, math.ceil((max_lat - min_lat) / step_lat) + 3)
        cols = max(3, math.ceil((max_lng - min_lng) / step_lng) + 3)

        top, left = max_lat + step_lat, min_lng - step_lng  # one cell of margin on each side
        elev = [
            [self._source.elevation(top - r * step_lat, left + c * step_lng) for c in range(cols)]
            for r in range(rows)
        ]
        dx = step_lng * M_PER_DEG_LNG_EQ * math.cos(math.radians(mid_lat))
        dy = step_lat * M_PER_DEG_LAT
        slopes = slope_cells(elev, dx, dy)
        if len(slopes) < 3:
            raise ElevationUnavailable("Elevation data has gaps here (too few valid cells)")

        mean = sum(slopes) / len(slopes)
        stats = SlopeStats(
            mean_deg=round(mean, 1),
            max_deg=round(max(slopes), 1),
            steep_share=round(sum(1 for s in slopes if s > HIGH_SLOPE_DEG) / len(slopes), 2),
            cells=len(slopes),
            resolution_m=round(max(dx, dy)),
            source=self._source.name,
            is_mock=self._source.is_mock,
            risk=classify(mean),
        )
        self._cache[parcel.id] = stats
        return stats