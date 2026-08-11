#!/usr/bin/env python3
"""Generate a field-capture GeoJSON by snapping planned anchors to OSM roads."""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "blender"))

from geo_utils import DemGrid, local_xy  # noqa: E402

ROAD_PATH = ROOT / "data" / "geojson" / "roads.geojson"
BUILDING_PATH = ROOT / "data" / "geojson" / "buildings.geojson"
OUTPUT_PATH = ROOT / "data" / "geojson" / "capture_points.geojson"

# Anchors express semantic targets. The generator snaps each one to the nearest
# OSM road vertex and adds DEM/building context from the checked-out data.
CAPTURE_SPECS = (
    ("CP01", 35.297632, 139.578866, "JR逗子駅東口・駅前広場", "駅前", "video", "駅舎を背に海側へ。最後に左右へゆっくりパン", "駅舎、改札への入口、バス・タクシー動線、駅前看板、舗装、街路樹", 1, 1),
    ("CP02", 35.297340, 139.577820, "駅前商店街入口", "商店街入口", "photo", "駅側から通りの奥（海側）／反対向きも1枚", "商店街の入口サイン、連続する庇、ファサード高さ、歩道幅、路上設備", 1, 2),
    ("CP03", 35.297083, 139.574366, "なぎさ通り東側", "なぎさ通り", "video", "海側へ直進しながら。開始時に駅側も5秒", "店舗の連続性、看板、庇、道路断面、駐停車、自転車、電柱・電線", 1, 3),
    ("CP04", 35.296800, 139.573700, "なぎさ通り主要交差点", "特徴的な交差点", "photo", "交差点の四隅から対角方向。海側と駅側を各1枚", "角地建物、信号・標識、横断歩道、隅切り、路面表示、見通し", 1, 4),
    ("CP05", 35.295790, 139.573787, "なぎさ通りから入る路地", "路地", "video", "路地入口から海側へ10〜15m歩く", "路地幅、側溝、塀、室外機、電柱、玄関のセットバック、路面素材", 2, 5),
    ("CP06", 35.295150, 139.572750, "新宿側の住宅地", "住宅地", "photo", "道路軸に沿って海側・駅側。左右の立面も各1枚", "住宅の階数、屋根、塀・生垣、駐車場、植栽、電線、道路境界", 2, 6),
    ("CP07", 35.294720, 139.571810, "住宅地の折れ・小交差点", "特徴的な交差点", "photo", "進行方向の海側と、左右の分岐を水平に", "道路の折れ、交差部形状、カーブミラー、標識、角地の塀、坂の勾配", 2, 7),
    ("CP08", 35.293980, 139.571770, "海への見通しが開く地点", "海が見え始める地点", "video", "駅側から海側へ歩き、海が見えた瞬間に停止して5秒", "海の見え方、道路縦断、空の抜け、建物高さ、電柱、植栽、光の変化", 1, 8),
    ("CP09", 35.293594, 139.571443, "国道134号手前・海岸入口", "海岸入口", "photo", "海側正面、駅側振り返り、左右の国道を各1枚", "入口サイン、横断動線、ガードレール、信号、歩道、砂・植生、国道との高低差", 1, 9),
    ("CP10", 35.291083, 139.573037, "逗子海岸・汀線方向", "海岸", "video", "海岸入口から汀線へ。最後に東西へゆっくりパン", "砂浜勾配、護岸、海の高さ感、山並み、海岸施設、植生、漂着物", 1, 10),
    ("CP11", 35.297480, 139.574920, "池田通り踏切周辺", "鉄道・道路境界", "photo", "踏切に正対。安全な位置から線路左右と道路両方向", "遮断機、警報機、線路高さ、舗装、架線柱、歩行者幅、周辺看板", 2, 11),
    ("CP12", 35.294540, 139.577990, "逗子銀座通り中景", "商店街", "video", "駅側から田越川側へ一定速度で歩く", "ファサード、店舗間口、庇、看板密度、歩道幅、荷捌き、街路灯", 2, 12),
    ("CP13", 35.292100, 139.579590, "田越川・橋周辺", "河川・橋", "photo", "橋上から上流・下流。橋を横から1枚", "水位、護岸、橋桁、欄干、河川沿い建物、植生、道路との高さ関係", 3, 13),
    ("CP14", 35.293550, 139.575430, "住宅地の細街路", "路地", "photo", "路地の中心軸を海側・駅側。左右の境界も各1枚", "細街路幅、側溝、塀、玄関、電柱、ゴミ置場、植木鉢、舗装補修", 3, 14),
)


def coordinates(geometry):
    if geometry["type"] == "LineString":
        return geometry["coordinates"]
    if geometry["type"] == "MultiLineString":
        return [point for line in geometry["coordinates"] for point in line]
    return []


def ring_centroid(geometry):
    if geometry["type"] != "Polygon" or not geometry["coordinates"]:
        return None
    ring = geometry["coordinates"][0]
    if len(ring) < 4:
        return None
    points = ring[:-1]
    return sum(p[0] for p in points) / len(points), sum(p[1] for p in points) / len(points)


def distance_m(a, b):
    ax, ay = local_xy(*a)
    bx, by = local_xy(*b)
    return math.hypot(ax - bx, ay - by)


def road_vertices(features):
    result = []
    for feature in features:
        props = feature.get("properties", {})
        highway = props.get("highway")
        if highway in {"steps", "motorway"}:
            continue
        for point in coordinates(feature["geometry"]):
            result.append((tuple(point), props))
    return result


def main():
    if not ROAD_PATH.exists() or not BUILDING_PATH.exists():
        print("OSM GeoJSON is missing; run scripts/fetch_osm.py first", file=sys.stderr)
        return 2
    roads = json.loads(ROAD_PATH.read_text(encoding="utf-8"))["features"]
    buildings = json.loads(BUILDING_PATH.read_text(encoding="utf-8"))["features"]
    vertices = road_vertices(roads)
    centroids = [point for feature in buildings if (point := ring_centroid(feature["geometry"]))]
    dem = DemGrid.load()
    features = []
    for point_id, lat, lon, name, category, media, direction, checklist, priority, route_order in CAPTURE_SPECS:
        anchor = (lon, lat)
        nearest, road = min(vertices, key=lambda item: distance_m(anchor, item[0]))
        snap_distance = distance_m(anchor, nearest)
        off_road = category == "海岸"
        snapped = anchor if off_road else nearest
        if not off_road and snap_distance > 45.0:
            raise RuntimeError(f"{point_id} is {snap_distance:.1f} m from the nearest OSM road")
        elevation = dem.elevation_lon_lat(*snapped)
        nearby_buildings = sum(distance_m(snapped, center) <= 60.0 for center in centroids)
        properties = {
            "id": point_id,
            "name": name,
            "category": category,
            "purpose": f"{category}の景観要素と、Blender再現に必要な寸法・素材・高さ関係を記録する",
            "media": media,
            "recommended_direction": direction,
            "checklist": checklist,
            "priority": priority,
            "route_order": route_order,
            "latitude": round(snapped[1], 7),
            "longitude": round(snapped[0], 7),
            "dem_elevation_m": None if elevation is None else round(elevation, 2),
            "nearest_osm_road": road.get("name") or road.get("highway") or "unnamed road",
            "anchor_snap_distance_m": round(snap_distance, 1),
            "off_road_capture": off_road,
            "buildings_within_60m": nearby_buildings,
        }
        features.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": list(snapped)},
                         "properties": properties})
    collection = {
        "type": "FeatureCollection",
        "name": "Zushi field capture points",
        "bbox": [139.5650, 35.2865, 139.5855, 35.3025],
        "metadata": {
            "generated_from": ["data/geojson/roads.geojson", "data/geojson/buildings.geojson", "data/terrain/gsi_dem.json"],
            "method": "semantic anchors snapped to nearest OSM road vertex; GSI DEM and 60 m building density appended",
            "crs": "WGS84 (EPSG:4326)",
        },
        "features": features,
    }
    OUTPUT_PATH.write_text(json.dumps(collection, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {len(features)} capture points to {OUTPUT_PATH}")
    print("Priorities:", ", ".join(f"P{level}={sum(f['properties']['priority'] == level for f in features)}" for level in (1, 2, 3)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
