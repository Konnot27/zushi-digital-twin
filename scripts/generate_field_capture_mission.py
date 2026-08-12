#!/usr/bin/env python3
"""Generate the optimized field-capture GeoJSON and checklist from the imagery audit."""
from __future__ import annotations

import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AUDIT_PATH = ROOT / "data" / "imagery" / "open_imagery_index.json"
GEOJSON_PATH = ROOT / "data" / "geojson" / "field_capture_required.geojson"
CSV_PATH = ROOT / "data" / "field_capture" / "checklist.csv"

ROUTE = ["CP01", "CP02", "CP12", "CP13", "CP14", "CP11", "CP03", "CP04", "CP05", "CP06", "CP07", "CP08", "CP09", "CP10"]

SPECS = {
    "CP01": (4, 20, "海側、駅側、バス・タクシー乗場左右", "東口広場の全方向、歩道幅、乗場設備、現況看板", "駅前広場、道路断面、路上設備、現況テクスチャ", "雨滴で舗装・看板色が変わる"),
    "CP02": (6, 30, "入口正面、左右斜め、道路反対側、駅側、海側", "商店街入口、庇、連続ファサード、看板、歩道幅、路上設備", "商店街入口モデル、店舗立面、歩道・庇断面", "庇下の明暗、看板反射、歩行者混雑"),
    "CP03": (6, 40, "海側walk、駅側、左右ファサード、道路反対側", "店舗の連続面、電柱・電線、歩道幅、舗装、駐停車帯", "なぎさ通り連続ファサード、道路カーブ、路上設備", "舗装色、外壁色、看板、歩行動画"),
    "CP04": (8, 30, "四隅から対角、海側、駅側、左右道路", "交差点四隅、信号、横断歩道、隅切り、角地建物、標識", "交差点形状、交通設備、角地建物配置", "路面表示、信号灯、混雑時の全景"),
    "CP05": (5, 30, "入口正面、路地内海側walk、駅側、左右境界", "路地幅、側溝、塀、室外機、電柱、セットバック、舗装", "路地断面、住宅境界、小物配置", "側溝・舗装、濡れた塀、歩行動画"),
    "CP06": (8, 30, "海側、駅側、左右各正面・斜め、道路反対側", "住宅階数、屋根、外壁、塀、生垣、駐車場、電柱・電線", "住宅ボリューム、屋根、外壁素材、敷地境界", "屋根・外壁色、植栽、遠景"),
    "CP07": (8, 20, "海側、駅側、左右分岐、四隅から対角", "道路の折れ、勾配、カーブミラー、標識、角地塀、路面", "小交差点形状、勾配、道路設備", "勾配と路面境界、ミラー反射"),
    "CP08": (4, 40, "駅側から海側walk、見え始めで停止、振り返り、左右", "海の出現位置、道路縦断、空の抜け、建物高さ、電柱、植栽", "海へのビューコリドー、カメラ視線、道路縦断", "海・遠景の視認性、歩行動画"),
    "CP09": (4, 20, "2018年画像の反対向き、海側、駅側、入口正面", "反対方向、海岸入口、現況ガードレール・標識・横断動線", "国道134号設備、海岸入口、道路接続", "路面・標識色、海側の視認性"),
    "CP10": (5, 30, "入口から汀線walk、海側、駅側、東西、砂浜断面", "現在の入口、護岸、設備位置、砂浜勾配、汀線との高さ関係", "海岸地形、護岸、設備、遠景背景", "海面・遠景、砂色、設備素材"),
    "CP11": (8, 20, "踏切正面、線路左右、道路両方向、設備左右斜め", "遮断機、警報機、架線柱、線路高さ、舗装、歩行者幅、看板", "踏切・線路・架線設備、道路との高さ関係", "濡れたレール・舗装、安全確保"),
    "CP12": (4, 30, "未撮影側ファサード、道路反対側、駅側walk、田越川側walk", "通りの連続面、両方向、歩道幅、街路灯、店舗間の接続", "銀座通り連続ファサード、歩道・街路灯", "店舗看板・外壁色、歩行動画"),
    "CP13": (8, 20, "橋上から上下流、橋の左右側面、道路両方向、護岸", "水位、護岸、橋桁、欄干、河川沿い建物、植栽、高低差", "河川断面、橋梁、護岸、水面", "増水時は水位比較不可、橋上撮影の安全"),
    "CP14": (6, 30, "海側、駅側、左右境界、道路反対側、路地walk", "現況の路地幅、建物、塀、電柱、側溝、舗装、小物", "細街路断面、住宅境界、生活小物", "舗装・側溝、植栽、歩行動画"),
}


def rows_for(cp, spec, route_order):
    photo_count, video_seconds, direction, missing, target, rain = spec
    mission_class = "主対象" if cp["assessment"] == "C" else "差分補完"
    priority = "P1-必須" if cp["assessment"] == "C" else "P2-補完必須"
    common = {"cp_id": cp["cp_id"], "priority": priority, "required": "true",
              "direction": direction, "missing_elements": missing, "blender_target": target,
              "completed": "false", "notes": f"route={route_order}; {mission_class}; 雨天注意: {rain}"}
    return [
        {**common, "media": "photo", "duration_or_count": f"{photo_count}枚"},
        {**common, "media": "video", "duration_or_count": f"{video_seconds}秒"},
        {**common, "priority": "P3-余裕があれば", "required": "false", "media": "photo",
         "direction": "対象へ正対したディテール", "duration_or_count": "2枚",
         "missing_elements": "素材、固定金物、路上小物の接写",
         "blender_target": "高解像度テクスチャと小物モデル"},
    ]


def main():
    audit = json.loads(AUDIT_PATH.read_text(encoding="utf-8"))
    by_id = {cp["cp_id"]: cp for cp in audit["capture_points"]}
    if set(by_id) != set(SPECS) or set(by_id) != set(ROUTE):
        raise RuntimeError("audit CP IDs do not match mission specifications")
    features = []
    checklist = []
    for order, cp_id in enumerate(ROUTE, 1):
        cp = by_id[cp_id]
        photo_count, video_seconds, direction, missing, target, rain = SPECS[cp_id]
        if cp["assessment"] not in {"B", "C"}:
            continue
        mission_class = "主対象" if cp["assessment"] == "C" else "差分補完"
        properties = {
            "cp_id": cp_id, "name": cp["cp_name"], "audit_grade": cp["assessment"],
            "mission_class": mission_class, "route_order": order, "required": True,
            "priority": "P1-必須" if cp["assessment"] == "C" else "P2-補完必須",
            "photo_count": photo_count, "video_seconds": video_seconds,
            "direction": direction, "missing_elements": missing, "blender_target": target,
            "already_confirmed_on_web": cp["discernible_attributes"],
            "rain_sensitive": rain, "folder": f"data/field_capture/{cp_id}/",
            "photo_filename_example": f"{cp_id}_facade_left_01.jpg",
            "video_filename_example": f"{cp_id}_seaside_walk_01.mp4",
        }
        features.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": [cp["longitude"], cp["latitude"]]},
                         "properties": properties})
        checklist.extend(rows_for(cp, SPECS[cp_id], order))
    output = {
        "type": "FeatureCollection", "name": "Zushi required field capture mission",
        "metadata": {"source": "data/imagery/open_imagery_index.json", "route": ROUTE,
                     "rule": "C points are primary; B points capture only elements missing from the Web audit; A points are omitted."},
        "features": features,
    }
    GEOJSON_PATH.parent.mkdir(parents=True, exist_ok=True)
    GEOJSON_PATH.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    CSV_PATH.parent.mkdir(parents=True, exist_ok=True)
    fields = ["cp_id", "priority", "required", "media", "direction", "duration_or_count",
              "missing_elements", "blender_target", "completed", "notes"]
    with CSV_PATH.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(checklist)
    print(f"Wrote {len(features)} mission points and {len(checklist)} checklist rows")
    print(f"Required photos: {sum(f['properties']['photo_count'] for f in features)}; optional photos: {len(features) * 2}; video: {sum(f['properties']['video_seconds'] for f in features)} seconds")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
