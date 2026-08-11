#!/usr/bin/env python3
"""Validate generated Zushi GeoJSON layers without third-party packages."""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

BBOX = (35.2865, 139.5650, 35.3025, 139.5855)
FILES = ("buildings.geojson", "roads.geojson", "railways.geojson", "water.geojson")


def coordinates(value):
    if isinstance(value, (list, tuple)):
        if len(value) >= 2 and all(isinstance(number, (int, float)) for number in value[:2]):
            yield value[0], value[1]
        else:
            for child in value:
                yield from coordinates(child)


def valid_feature(feature):
    geometry = feature.get("geometry") if isinstance(feature, dict) else None
    return isinstance(feature, dict) and feature.get("type") == "Feature" and isinstance(geometry, dict) and isinstance(geometry.get("type"), str) and "coordinates" in geometry


def within_bbox(feature):
    south, west, north, east = BBOX
    points = list(coordinates(feature["geometry"]["coordinates"]))
    return bool(points) and all(west <= lon <= east and south <= lat <= north for lon, lat in points)


def main():
    root = Path(__file__).resolve().parents[1]
    invalid = False
    for filename in FILES:
        path = root / "data" / "geojson" / filename
        try:
            document = json.loads(path.read_text(encoding="utf-8"))
            if document.get("type") != "FeatureCollection" or not isinstance(document.get("features"), list):
                raise ValueError("not a GeoJSON FeatureCollection")
            features = document["features"]
            if not all(valid_feature(item) for item in features):
                raise ValueError("contains an invalid feature")
            geometry_types = Counter(item["geometry"]["type"] for item in features)
            outside = sum(not within_bbox(item) for item in features)
            print(f"{filename}: features={len(features)}, geometries={dict(geometry_types)}, within_bbox={outside == 0}, outside={outside}")
        except (OSError, json.JSONDecodeError, ValueError, TypeError) as error:
            invalid = True
            print(f"{filename}: INVALID: {error}", file=sys.stderr)
    return 1 if invalid else 0


if __name__ == "__main__":
    raise SystemExit(main())
