#!/usr/bin/env python3
"""Fetch essential OpenStreetMap features for the Zushi alpha area."""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

BBOX = (35.2865, 139.5650, 35.3025, 139.5855)
ENDPOINTS = ("https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter")
USER_AGENT = "zushi-digital-twin/0.1 (open data Blender prototype)"
KEEP_TAGS = {"building", "building:levels", "height", "name", "highway", "railway", "natural", "landuse", "water", "waterway", "amenity", "bridge", "tunnel"}


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bbox", nargs=4, type=float, metavar=("S", "W", "N", "E"), default=BBOX)
    parser.add_argument("--timeout", type=int, default=120)
    parser.add_argument("--retries", type=int, default=3)
    return parser.parse_args()


def overpass_query(bbox, timeout):
    south, west, north, east = bbox
    area = f"{south},{west},{north},{east}"
    selectors = "\n  ".join((
        f"way[building]({area});", f"way[highway]({area});", f"way[railway]({area});",
        f"way[natural=coastline]({area});", f"way[natural=water]({area});",
        f"way[water]({area});", f"way[waterway]({area});", f"way[landuse=reservoir]({area});",
    ))
    return f"[out:json][timeout:{timeout}];\n(\n  {selectors}\n);\nout tags geom;"


def download(query, retries):
    last_error = None
    for endpoint in ENDPOINTS:
        for attempt in range(1, retries + 1):
            try:
                request = Request(endpoint, data=query.encode("utf-8"), headers={"User-Agent": USER_AGENT, "Content-Type": "application/x-www-form-urlencoded; charset=utf-8"})
                with urlopen(request, timeout=180) as response:
                    return json.load(response)
            except (HTTPError, URLError, TimeoutError, json.JSONDecodeError) as error:
                last_error = error
                print(f"{endpoint}: attempt {attempt}/{retries} failed: {error}", file=sys.stderr)
                if attempt < retries:
                    time.sleep(2 ** (attempt - 1))
    raise RuntimeError(f"Overpass download failed after retries: {last_error}")


def line_or_polygon(geometry):
    coords = [[point["lon"], point["lat"]] for point in geometry if "lon" in point and "lat" in point]
    if len(coords) < 2:
        return None
    if len(coords) >= 4 and coords[0] == coords[-1]:
        return {"type": "Polygon", "coordinates": [coords]}
    return {"type": "LineString", "coordinates": coords}


def feature(element):
    geometry = line_or_polygon(element.get("geometry", []))
    if geometry is None:
        return None
    tags = element.get("tags", {})
    properties = {key: value for key, value in tags.items() if key in KEEP_TAGS}
    properties.update({"osm_type": element.get("type"), "osm_id": element.get("id")})
    return {"type": "Feature", "properties": properties, "geometry": geometry}


def layer_for(tags):
    if "building" in tags:
        return "buildings"
    if "highway" in tags:
        return "roads"
    if "railway" in tags:
        return "railways"
    if any(key in tags for key in ("water", "waterway")) or tags.get("natural") in {"water", "coastline"} or tags.get("landuse") == "reservoir":
        return "water"
    return None


def write_layers(payload, geojson_dir):
    layers = {name: [] for name in ("buildings", "roads", "railways", "water")}
    for element in payload.get("elements", []):
        layer = layer_for(element.get("tags", {}))
        item = feature(element)
        if layer and item:
            layers[layer].append(item)
    geojson_dir.mkdir(parents=True, exist_ok=True)
    for name, features in layers.items():
        (geojson_dir / f"{name}.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": features}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {name: len(features) for name, features in layers.items()}


def main():
    args = parse_args()
    root = Path(__file__).resolve().parents[1]
    try:
        payload = download(overpass_query(tuple(args.bbox), args.timeout), args.retries)
    except RuntimeError as error:
        print(error, file=sys.stderr)
        return 2
    raw_path = root / "data" / "raw" / "overpass.json"
    raw_path.parent.mkdir(parents=True, exist_ok=True)
    raw_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    counts = write_layers(payload, root / "data" / "geojson")
    print("Fetched OSM features:", ", ".join(f"{name}={count}" for name, count in counts.items()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
