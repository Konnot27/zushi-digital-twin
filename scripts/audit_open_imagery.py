#!/usr/bin/env python3
"""Audit reusable open imagery within 100 m of each field capture point."""
from __future__ import annotations

import argparse
import html
import json
import math
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
INPUT_PATH = ROOT / "data" / "geojson" / "capture_points.geojson"
OUTPUT_PATH = ROOT / "data" / "imagery" / "open_imagery_index.json"
USER_AGENT = "zushi-digital-twin-open-imagery-audit/0.1 (github.com/Konnot27/zushi-digital-twin)"
RADIUS_M = 100
COMMONS_API = "https://commons.wikimedia.org/w/api.php"
KARTAVIEW_API = "https://api.openstreetcam.org/2.0/photo/"
MAPILLARY_API = "https://graph.mapillary.com/images"

# Content relevance was reviewed from titles/metadata and, for the KartaView
# street frame, its heading and direct image. Proximity alone is not sufficient.
MANUAL_ASSESSMENTS = {
    "CP01": {"grade": "B", "attributes": ["建物階数", "屋根形状", "外壁色・素材", "看板", "植栽", "道路舗装"],
             "relevant": ["53514450", "34604188", "107161515", "107161505", "156582578", "156582586", "45049315"],
             "reason": "駅前・駅舎・なぎさ通りの再利用可能写真があるが、東口広場の全方向と現況細部が不足"},
    "CP02": {"grade": "C", "attributes": [], "relevant": [],
             "reason": "近傍21件は主に駅構内・鉄道車両で、商店街入口のファサードを判別できない"},
    "CP03": {"grade": "C", "attributes": [], "relevant": [], "reason": "100m圏に公開画像なし"},
    "CP04": {"grade": "C", "attributes": [], "relevant": [], "reason": "100m圏に公開画像なし"},
    "CP05": {"grade": "C", "attributes": [], "relevant": [], "reason": "100m圏に公開画像なし"},
    "CP06": {"grade": "C", "attributes": [], "relevant": [], "reason": "100m圏に公開画像なし"},
    "CP07": {"grade": "C", "attributes": [], "relevant": [], "reason": "100m圏に公開画像なし"},
    "CP08": {"grade": "C", "attributes": [], "relevant": [],
             "reason": "近傍2件は店舗内ドアと学校写真で、海への見通しを判別できない"},
    "CP09": {"grade": "B", "attributes": ["電柱・電線", "植栽", "道路舗装", "ガードレール"],
             "relevant": ["329495977"],
             "reason": "3.4m地点のKartaView街路フレームがあるが2018年の単一方向のみ"},
    "CP10": {"grade": "B", "attributes": ["植栽", "海岸設備"],
             "relevant": ["53463598", "119418738", "46643498"],
             "reason": "海岸・湾の再利用可能写真があるが、撮影年・方向が限定され現在設備の連続記録がない"},
    "CP11": {"grade": "C", "attributes": [], "relevant": [], "reason": "100m圏に公開画像なし"},
    "CP12": {"grade": "B", "attributes": ["建物階数", "外壁色・素材", "店舗ファサード", "看板", "道路舗装"],
             "relevant": ["83614805", "121348579", "112704242", "93356059"],
             "reason": "郵便局・店舗の個別写真はあるが、通りの連続面と両方向が不足"},
    "CP13": {"grade": "C", "attributes": [], "relevant": [], "reason": "100m圏に公開画像なし"},
    "CP14": {"grade": "C", "attributes": ["屋根形状", "外壁色・素材", "植栽"], "relevant": ["45540868"],
             "reason": "5.9m地点の写真はあるが2001年撮影で、現況の細街路再現には古すぎる"},
}

PRIORITY_TARGETS = [
    {"priority": 1, "cp_ids": ["CP01"], "target": "JR逗子駅前・駅舎外観",
     "usable_for": ["駅舎量塊", "屋根", "外壁", "駅前看板", "植栽"],
     "limit": "東口広場の歩道幅・路上設備は現地補完が必要"},
    {"priority": 2, "cp_ids": ["CP10"], "target": "逗子海岸・新宿湾の景観骨格",
     "usable_for": ["砂浜と海の関係", "遠景", "一部海岸設備", "植栽"],
     "limit": "現況設備と海岸入口の連続形状は現地補完が必要"},
    {"priority": 3, "cp_ids": ["CP12"], "target": "逗子銀座通りの郵便局・個別店舗",
     "usable_for": ["個別ファサード", "外壁色", "看板"],
     "limit": "通り全体の連続ファサードと道路断面は現地補完が必要"},
    {"priority": 4, "cp_ids": ["CP09"], "target": "国道134号手前の道路区間",
     "usable_for": ["舗装", "ガードレール", "電柱・電線", "植栽"],
     "limit": "2018年の単一フレームのため現況確認が必要"},
]


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=INPUT_PATH)
    parser.add_argument("--output", type=Path, default=OUTPUT_PATH)
    parser.add_argument("--radius", type=int, default=RADIUS_M)
    parser.add_argument("--cp", help="Audit only one capture-point ID")
    parser.add_argument("--merge", action="store_true", help="Replace audited CPs in an existing output")
    parser.add_argument("--assess-existing", action="store_true", help="Apply manual assessments without API calls")
    return parser.parse_args()


def request_json(url, params=None, headers=None):
    if params:
        url = f"{url}?{urlencode(params)}"
    last_error = None
    for attempt in range(3):
        request = Request(url, headers={"User-Agent": USER_AGENT, **(headers or {})})
        try:
            with urlopen(request, timeout=45) as response:
                return json.load(response)
        except (HTTPError, URLError, TimeoutError, OSError, json.JSONDecodeError) as error:
            last_error = error
            if attempt < 2:
                delay = 10 * (attempt + 1) if isinstance(error, HTTPError) and error.code == 429 else 2 ** attempt
                time.sleep(delay)
    raise RuntimeError(f"request failed after retries: {last_error}")


def distance_m(lat1, lon1, lat2, lon2):
    radius = 6_371_000.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return radius * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def plain_text(value):
    text = value.get("value", "") if isinstance(value, dict) else str(value or "")
    return html.unescape(re.sub(r"<[^>]+>", "", text)).strip() or None


def commons_images(point, radius):
    lat, lon = point["latitude"], point["longitude"]
    search = request_json(COMMONS_API, {
        "action": "query", "format": "json", "list": "geosearch", "gsprimary": "all",
        "gsnamespace": 6, "gsradius": radius, "gscoord": f"{lat}|{lon}", "gslimit": 50,
    })
    nearby = search.get("query", {}).get("geosearch", [])
    if not nearby:
        return []
    distances = {item["pageid"]: item for item in nearby}
    details = request_json(COMMONS_API, {
        "action": "query", "format": "json", "pageids": "|".join(str(item["pageid"]) for item in nearby),
        "prop": "imageinfo|coordinates", "iiprop": "url|extmetadata|commonmetadata", "iilimit": 1,
    })
    results = []
    for raw in details.get("query", {}).get("pages", {}).values():
        info = (raw.get("imageinfo") or [{}])[0]
        metadata = info.get("extmetadata", {})
        geo = distances.get(raw.get("pageid"), {})
        image_lat = geo.get("lat")
        image_lon = geo.get("lon")
        license_name = plain_text(metadata.get("LicenseShortName"))
        results.append({
            "source": "Wikimedia Commons",
            "image_id": str(raw.get("pageid")),
            "image_url": info.get("descriptionurl"),
            "direct_image_url": info.get("url"),
            "title": raw.get("title"),
            "latitude": image_lat,
            "longitude": image_lon,
            "capture_date": plain_text(metadata.get("DateTimeOriginal")) or plain_text(metadata.get("DateTime")),
            "camera_direction_deg": None,
            "creator": plain_text(metadata.get("Artist")) or plain_text(metadata.get("Credit")),
            "attribution": plain_text(metadata.get("Credit")) or plain_text(metadata.get("Attribution")),
            "license": license_name,
            "license_url": plain_text(metadata.get("LicenseUrl")),
            "distance_from_cp_m": round(float(geo.get("dist", distance_m(lat, lon, image_lat, image_lon))), 1),
        })
    return sorted(results, key=lambda item: item["distance_from_cp_m"])


def kartaview_images(point, radius):
    payload = request_json(KARTAVIEW_API, {
        "lat": point["latitude"], "lng": point["longitude"], "zoomLevel": 18,
        "join": "sequence", "orderBy": "id", "orderDirection": "desc",
    })
    results = []
    for raw in payload.get("result", {}).get("data", []) or []:
        lat = raw.get("lat") or raw.get("latitude")
        lon = raw.get("lng") or raw.get("longitude")
        if lat is None or lon is None:
            continue
        distance = distance_m(point["latitude"], point["longitude"], float(lat), float(lon))
        if distance > radius:
            continue
        image_id = raw.get("id") or raw.get("photoId")
        sequence = raw.get("sequence") or {}
        creator = (sequence.get("username") or raw.get("username") or raw.get("userName") or
                   (f"KartaView user {sequence.get('userId')}" if sequence.get("userId") else None))
        results.append({
            "source": "KartaView", "image_id": str(image_id),
            "image_url": f"https://api.openstreetcam.org/2.0/photo/{image_id}",
            "direct_image_url": raw.get("imageProcUrl") or raw.get("fileurlProc"),
            "title": None, "latitude": float(lat), "longitude": float(lon),
            "capture_date": raw.get("shotDate") or raw.get("dateAdded") or raw.get("dateProcessed") or raw.get("timestamp"),
            "camera_direction_deg": raw.get("heading") or raw.get("gpsHeading"),
            "creator": creator, "attribution": "© Grab and KartaView Contributors",
            "license": "CC BY-SA 4.0", "license_url": "https://creativecommons.org/licenses/by-sa/4.0/",
            "distance_from_cp_m": round(distance, 1),
        })
    return sorted(results, key=lambda item: item["distance_from_cp_m"])


def mapillary_images(point, radius, token):
    lat, lon = point["latitude"], point["longitude"]
    lat_delta = radius / 111_320.0
    lon_delta = radius / (111_320.0 * math.cos(math.radians(lat)))
    payload = request_json(MAPILLARY_API, {
        "bbox": f"{lon-lon_delta},{lat-lat_delta},{lon+lon_delta},{lat+lat_delta}",
        "fields": "id,computed_geometry,captured_at,compass_angle,creator,thumb_original_url", "limit": 100,
        "access_token": token,
    })
    results = []
    for raw in payload.get("data", []):
        coords = raw.get("computed_geometry", {}).get("coordinates", [None, None])
        image_lon, image_lat = coords[0], coords[1]
        if image_lat is None:
            continue
        distance = distance_m(lat, lon, image_lat, image_lon)
        if distance > radius:
            continue
        captured_at = raw.get("captured_at")
        if captured_at:
            captured_at = datetime.fromtimestamp(captured_at / 1000, tz=timezone.utc).isoformat()
        creator = raw.get("creator") or {}
        image_id = str(raw["id"])
        results.append({
            "source": "Mapillary", "image_id": image_id,
            "image_url": f"https://www.mapillary.com/app/?pKey={image_id}&focus=photo",
            "direct_image_url": raw.get("thumb_original_url"), "title": None,
            "latitude": image_lat, "longitude": image_lon, "capture_date": captured_at,
            "camera_direction_deg": raw.get("compass_angle"),
            "creator": creator.get("username") or creator.get("id"),
            "attribution": "Mapillary contributor; see image page for creator attribution",
            "license": "CC BY-SA", "license_url": "https://help.mapillary.com/hc/en-us/articles/115001770409-CC-BY-SA-license-for-open-data",
            "distance_from_cp_m": round(distance, 1),
        })
    return sorted(results, key=lambda item: item["distance_from_cp_m"])


def main():
    args = parse_args()
    if args.assess_existing:
        output = json.loads(args.output.read_text(encoding="utf-8"))
        for audit in output["capture_points"]:
            assessment = MANUAL_ASSESSMENTS[audit["cp_id"]]
            relevant_ids = set(assessment["relevant"])
            audit["assessment"] = assessment["grade"]
            audit["assessment_reason"] = assessment["reason"]
            audit["discernible_attributes"] = assessment["attributes"]
            audit["relevant_image_ids"] = assessment["relevant"]
            for image in audit["images"]:
                image["content_relevant_to_cp"] = image["image_id"] in relevant_ids
        output["assessment_method"] = "Manual content-relevance review after 100 m metadata search; proximity-only images do not improve a grade."
        output["priority_targets"] = PRIORITY_TARGETS
        output["generated_at"] = datetime.now(timezone.utc).isoformat()
        args.output.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"Applied manual assessments to {args.output}")
        return 0
    points = json.loads(args.input.read_text(encoding="utf-8"))["features"]
    if args.cp:
        points = [feature for feature in points if feature["properties"]["id"] == args.cp]
        if not points:
            print(f"unknown capture point: {args.cp}", file=sys.stderr)
            return 2
    token = os.environ.get("MAPILLARY_ACCESS_TOKEN")
    service_status = {
        "Mapillary": {"status": "available_with_user_token" if token else "not_queried_no_access_token",
                       "note": "Graph API requires an access token; no account registration or token acquisition was performed."},
        "KartaView": {"status": "queried", "note": "Public nearby-photo API; no API key used."},
        "Wikimedia Commons": {"status": "queried", "note": "Public MediaWiki Action API; per-file license metadata retained."},
    }
    audits = []
    for feature in points:
        props = feature["properties"]
        point = {"id": props["id"], "name": props["name"], "latitude": props["latitude"],
                 "longitude": props["longitude"]}
        errors = []
        images = []
        for source, function in (("KartaView", kartaview_images), ("Wikimedia Commons", commons_images)):
            try:
                images.extend(function(point, args.radius))
            except (HTTPError, URLError, TimeoutError, OSError, ValueError, RuntimeError) as error:
                errors.append({"source": source, "error": f"{type(error).__name__}: {error}"})
        if token:
            try:
                images.extend(mapillary_images(point, args.radius, token))
            except (HTTPError, URLError, TimeoutError, OSError, ValueError, RuntimeError) as error:
                errors.append({"source": "Mapillary", "error": f"{type(error).__name__}: {error}"})
        assessment = MANUAL_ASSESSMENTS[point["id"]]
        relevant_ids = set(assessment["relevant"])
        for image in images:
            image["content_relevant_to_cp"] = image["image_id"] in relevant_ids
        audits.append({
            "cp_id": point["id"], "cp_name": point["name"], "latitude": point["latitude"],
            "longitude": point["longitude"], "search_radius_m": args.radius,
            "assessment": assessment["grade"], "assessment_reason": assessment["reason"],
            "discernible_attributes": assessment["attributes"],
            "relevant_image_ids": assessment["relevant"],
            "image_count": len(images),
            "source_counts": {source: sum(item["source"] == source for item in images)
                              for source in ("Mapillary", "KartaView", "Wikimedia Commons")},
            "images": sorted(images, key=lambda item: (item["distance_from_cp_m"], item["source"])),
            "errors": errors,
        })
        print(f"{point['id']}: {assessment['grade']}, images={len(images)}, errors={len(errors)}")
        time.sleep(1.0)
    output = {
        "schema": "zushi-open-imagery-audit-v1", "generated_at": datetime.now(timezone.utc).isoformat(),
        "input": str(args.input.relative_to(ROOT)), "search_radius_m": args.radius,
        "image_files_downloaded": False,
        "google_street_view": "not queried, downloaded, saved, or used for textures",
        "service_status": service_status,
        "license_notes": {
            "Mapillary": "CC BY-SA; creator attribution must be taken from each image page before reuse.",
            "KartaView": "CC BY-SA 4.0; credit © Grab and KartaView Contributors.",
            "Wikimedia Commons": "License varies by file; use each record's license, creator, attribution, and file page.",
        },
        "assessment_method": "Manual content-relevance review after 100 m metadata search; proximity-only images do not improve a grade.",
        "priority_targets": PRIORITY_TARGETS,
        "capture_points": audits,
    }
    if args.merge and args.output.exists():
        existing = json.loads(args.output.read_text(encoding="utf-8"))
        replacements = {audit["cp_id"]: audit for audit in audits}
        output["capture_points"] = [replacements.get(audit["cp_id"], audit)
                                    for audit in existing.get("capture_points", [])]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote audit to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
