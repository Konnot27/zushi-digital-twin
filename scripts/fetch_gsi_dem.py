#!/usr/bin/env python3
"""Download and crop GSI DEM10B PNG elevation tiles for the Zushi area."""
from __future__ import annotations

import argparse
import json
import math
import struct
import sys
import zlib
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

BBOX = (35.2865, 139.5650, 35.3025, 139.5855)
ZOOM = 14
TILE_SIZE = 256
SOURCE = "https://cyberjapandata.gsi.go.jp/xyz/dem_png/{z}/{x}/{y}.png"
USER_AGENT = "zushi-digital-twin/0.2 (GSI open-data terrain prototype)"


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bbox", nargs=4, type=float, metavar=("S", "W", "N", "E"), default=BBOX)
    parser.add_argument("--zoom", type=int, default=ZOOM)
    parser.add_argument("--output", type=Path)
    return parser.parse_args()


def world_pixel(lon, lat, zoom):
    scale = TILE_SIZE * (1 << zoom)
    lat = max(min(lat, 85.05112878), -85.05112878)
    x = (lon + 180.0) / 360.0 * scale
    sin_lat = math.sin(math.radians(lat))
    y = (0.5 - math.log((1 + sin_lat) / (1 - sin_lat)) / (4 * math.pi)) * scale
    return x, y


def pixel_lon_lat(x, y, zoom):
    scale = TILE_SIZE * (1 << zoom)
    lon = x / scale * 360.0 - 180.0
    lat = math.degrees(math.atan(math.sinh(math.pi * (1.0 - 2.0 * y / scale))))
    return lon, lat


def decode_png_rgb(payload):
    """Decode a non-interlaced 8-bit RGB/RGBA PNG using only the stdlib."""
    if payload[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("not a PNG file")
    offset = 8
    compressed = bytearray()
    width = height = color_type = bit_depth = interlace = None
    while offset < len(payload):
        length = struct.unpack(">I", payload[offset:offset + 4])[0]
        kind = payload[offset + 4:offset + 8]
        data = payload[offset + 8:offset + 8 + length]
        offset += 12 + length
        if kind == b"IHDR":
            width, height, bit_depth, color_type, _, _, interlace = struct.unpack(">IIBBBBB", data)
        elif kind == b"IDAT":
            compressed.extend(data)
        elif kind == b"IEND":
            break
    if bit_depth != 8 or color_type not in (2, 6) or interlace != 0:
        raise ValueError(f"unsupported PNG format: depth={bit_depth}, color={color_type}, interlace={interlace}")
    channels = 3 if color_type == 2 else 4
    stride = width * channels
    raw = zlib.decompress(bytes(compressed))
    rows = []
    previous = bytearray(stride)
    cursor = 0
    for _ in range(height):
        filter_type = raw[cursor]
        cursor += 1
        scanline = bytearray(raw[cursor:cursor + stride])
        cursor += stride
        for index in range(stride):
            left = scanline[index - channels] if index >= channels else 0
            above = previous[index]
            upper_left = previous[index - channels] if index >= channels else 0
            if filter_type == 1:
                scanline[index] = (scanline[index] + left) & 255
            elif filter_type == 2:
                scanline[index] = (scanline[index] + above) & 255
            elif filter_type == 3:
                scanline[index] = (scanline[index] + ((left + above) // 2)) & 255
            elif filter_type == 4:
                estimate = left + above - upper_left
                distances = (abs(estimate - left), abs(estimate - above), abs(estimate - upper_left))
                predictor = (left, above, upper_left)[distances.index(min(distances))]
                scanline[index] = (scanline[index] + predictor) & 255
            elif filter_type != 0:
                raise ValueError(f"unsupported PNG filter: {filter_type}")
        rows.append([tuple(scanline[i:i + 3]) for i in range(0, stride, channels)])
        previous = scanline
    return width, height, rows


def rgb_elevation(rgb):
    encoded = (rgb[0] << 16) + (rgb[1] << 8) + rgb[2]
    if encoded == 1 << 23:
        return None
    if encoded > 1 << 23:
        encoded -= 1 << 24
    return encoded * 0.01


def fetch_tile(zoom, tile_x, tile_y):
    url = SOURCE.format(z=zoom, x=tile_x, y=tile_y)
    request = Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urlopen(request, timeout=60) as response:
            return url, response.read()
    except (HTTPError, URLError, TimeoutError) as error:
        raise RuntimeError(f"failed to fetch {url}: {error}") from error


def build_dem(bbox, zoom):
    south, west, north, east = bbox
    left, top = world_pixel(west, north, zoom)
    right, bottom = world_pixel(east, south, zoom)
    x0, x1 = math.floor(left), math.ceil(right)
    y0, y1 = math.floor(top), math.ceil(bottom)
    tiles = {}
    source_urls = []
    for tile_y in range(y0 // TILE_SIZE, y1 // TILE_SIZE + 1):
        for tile_x in range(x0 // TILE_SIZE, x1 // TILE_SIZE + 1):
            url, payload = fetch_tile(zoom, tile_x, tile_y)
            width, height, pixels = decode_png_rgb(payload)
            if (width, height) != (TILE_SIZE, TILE_SIZE):
                raise RuntimeError(f"unexpected tile dimensions at {url}: {width}x{height}")
            tiles[(tile_x, tile_y)] = pixels
            source_urls.append(url)
    elevations = []
    valid = []
    for pixel_y in range(y0, y1 + 1):
        row = []
        for pixel_x in range(x0, x1 + 1):
            pixels = tiles[(pixel_x // TILE_SIZE, pixel_y // TILE_SIZE)]
            elevation = rgb_elevation(pixels[pixel_y % TILE_SIZE][pixel_x % TILE_SIZE])
            row.append(elevation)
            if elevation is not None:
                valid.append(elevation)
        elevations.append(row)
    if not valid:
        raise RuntimeError("GSI returned no valid elevations inside the requested bounding box")
    west_lon, north_lat = pixel_lon_lat(x0, y0, zoom)
    east_lon, south_lat = pixel_lon_lat(x1, y1, zoom)
    return {
        "schema": "zushi-gsi-dem-grid-v1",
        "source": "GSI DEM10B PNG elevation tiles",
        "source_urls": source_urls,
        "zoom": zoom,
        "requested_bbox": {"south": south, "west": west, "north": north, "east": east},
        "grid": {
            "width": x1 - x0 + 1,
            "height": y1 - y0 + 1,
            "pixel_x_start": x0,
            "pixel_y_start": y0,
            "west": west_lon,
            "north": north_lat,
            "east": east_lon,
            "south": south_lat,
        },
        "elevation_unit": "metre",
        "z_scale": 1.0,
        "min_elevation": min(valid),
        "max_elevation": max(valid),
        "valid_samples": len(valid),
        "missing_samples": (x1 - x0 + 1) * (y1 - y0 + 1) - len(valid),
        "elevations": elevations,
    }


def main():
    args = parse_args()
    south, west, north, east = args.bbox
    if not (-90 <= south < north <= 90 and -180 <= west < east <= 180):
        print("invalid bbox: expected S < N and W < E", file=sys.stderr)
        return 2
    output = args.output or Path(__file__).resolve().parents[1] / "data" / "terrain" / "gsi_dem.json"
    try:
        dem = build_dem(tuple(args.bbox), args.zoom)
    except (RuntimeError, ValueError, zlib.error) as error:
        print(error, file=sys.stderr)
        return 2
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(dem, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"Wrote {dem['grid']['width']}x{dem['grid']['height']} DEM grid to {output}")
    print(f"Elevation min/max: {dem['min_elevation']:.2f} m / {dem['max_elevation']:.2f} m")
    print(f"Valid/missing samples: {dem['valid_samples']} / {dem['missing_samples']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
