"""Shared local coordinates and GSI DEM sampling for Zushi Blender scripts."""
from __future__ import annotations

import json
import math
from pathlib import Path

STATION_LAT = 35.2963
STATION_LON = 139.5784
METERS_PER_LATITUDE_DEGREE = 111_320.0
METERS_PER_LONGITUDE_DEGREE = 111_320.0 * math.cos(math.radians(STATION_LAT))
ROOT = Path(__file__).resolve().parents[1]
DEM_PATH = ROOT / "data" / "terrain" / "gsi_dem.json"


def local_xy(lon, lat):
    """Approximate WGS84 coordinates as local metres around JR Zushi Station."""
    return ((lon - STATION_LON) * METERS_PER_LONGITUDE_DEGREE,
            (lat - STATION_LAT) * METERS_PER_LATITUDE_DEGREE)


def lon_lat_from_local(x, y):
    return (STATION_LON + x / METERS_PER_LONGITUDE_DEGREE,
            STATION_LAT + y / METERS_PER_LATITUDE_DEGREE)


def interpolate(start, end, index, count):
    return start if count <= 1 else start + (end - start) * index / (count - 1)


class DemGrid:
    """A GSI elevation grid with bilinear sampling in lon/lat or local XY."""

    def __init__(self, payload):
        if payload.get("z_scale") != 1.0 or payload.get("elevation_unit") != "metre":
            raise ValueError("DEM must contain unscaled metre elevations (z_scale=1.0)")
        self.payload = payload
        self.grid = payload["grid"]
        self.elevations = payload["elevations"]
        self.width = self.grid["width"]
        self.height = self.grid["height"]

    @classmethod
    def load(cls, path=DEM_PATH):
        path = Path(path)
        if not path.exists():
            raise FileNotFoundError(f"DEM not found: {path}; run scripts/fetch_gsi_dem.py first")
        with path.open(encoding="utf-8") as handle:
            return cls(json.load(handle))

    def lon_lat_at(self, row, column):
        return (interpolate(self.grid["west"], self.grid["east"], column, self.width),
                interpolate(self.grid["north"], self.grid["south"], row, self.height))

    def elevation_lon_lat(self, lon, lat):
        """Bilinearly interpolate metres; ignore missing corners and return None off-grid."""
        west, east = self.grid["west"], self.grid["east"]
        north, south = self.grid["north"], self.grid["south"]
        if not (west <= lon <= east and south <= lat <= north):
            return None
        column = (lon - west) / (east - west) * (self.width - 1)
        row = (north - lat) / (north - south) * (self.height - 1)
        c0, r0 = int(math.floor(column)), int(math.floor(row))
        c1, r1 = min(c0 + 1, self.width - 1), min(r0 + 1, self.height - 1)
        tx, ty = column - c0, row - r0
        samples = (
            (self.elevations[r0][c0], (1.0 - tx) * (1.0 - ty)),
            (self.elevations[r0][c1], tx * (1.0 - ty)),
            (self.elevations[r1][c0], (1.0 - tx) * ty),
            (self.elevations[r1][c1], tx * ty),
        )
        valid = [(float(value), weight) for value, weight in samples if value is not None]
        if not valid:
            return None
        weight_sum = sum(weight for _, weight in valid)
        if weight_sum == 0.0:
            return valid[0][0]
        return sum(value * weight for value, weight in valid) / weight_sum

    def elevation_xy(self, x, y):
        return self.elevation_lon_lat(*lon_lat_from_local(x, y))

    def elevation_or_zero(self, lon, lat):
        elevation = self.elevation_lon_lat(lon, lat)
        return 0.0 if elevation is None else elevation


def densify_lon_lat(points, maximum_spacing=10.0):
    """Add samples so no local-XY segment is longer than maximum_spacing metres."""
    if len(points) < 2:
        return list(points)
    result = [points[0]]
    for start, end in zip(points, points[1:]):
        x0, y0 = local_xy(*start)
        x1, y1 = local_xy(*end)
        divisions = max(1, int(math.ceil(math.hypot(x1 - x0, y1 - y0) / maximum_spacing)))
        for index in range(1, divisions + 1):
            fraction = index / divisions
            result.append((start[0] + (end[0] - start[0]) * fraction,
                           start[1] + (end[1] - start[1]) * fraction))
    return result
