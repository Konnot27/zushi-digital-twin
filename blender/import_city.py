"""Import Zushi GeoJSON layers and drape them onto the GSI DEM terrain."""
import json
import math
import statistics
import sys
from pathlib import Path

import bpy
from mathutils import Vector

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from geo_utils import DEM_PATH, ROOT, DemGrid, densify_lon_lat, local_xy  # noqa: E402

ROAD_OFFSET = 0.08
RAILWAY_OFFSET = 0.12
WATER_OFFSET = 0.03


def clean_scene():
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    for collection in list(bpy.data.collections):
        bpy.data.collections.remove(collection)


def make_collection(name):
    collection = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(collection)
    return collection


def make_material(name, color):
    material = bpy.data.materials.new(name)
    material.diffuse_color = (*color, 1.0)
    material.use_nodes = True
    material.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (*color, 1.0)
    material.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.8
    return material


def read_features(layer):
    path = ROOT / "data" / "geojson" / f"{layer}.geojson"
    if not path.exists():
        print(f"Skipping {layer}: {path} does not exist")
        return []
    with path.open(encoding="utf-8") as handle:
        return json.load(handle).get("features", [])


def building_height(properties):
    raw_height = str(properties.get("height", "")).lower().replace("m", "").strip()
    try:
        value = float(raw_height)
        if value > 0:
            return value
    except ValueError:
        pass
    try:
        levels = float(str(properties.get("building:levels", "")))
        if levels > 0:
            return levels * 3.0
    except ValueError:
        pass
    by_type = {"house": 7.0, "residential": 9.0, "apartments": 18.0, "commercial": 12.0,
               "industrial": 10.0, "school": 12.0}
    return by_type.get(str(properties.get("building", "")).lower(), 9.0)


def polygon_rings(geometry):
    if geometry["type"] == "Polygon":
        return [geometry["coordinates"][0]]
    if geometry["type"] == "MultiPolygon":
        return [polygon[0] for polygon in geometry["coordinates"]]
    return []


def line_parts(geometry):
    if geometry["type"] == "LineString":
        return [geometry["coordinates"]]
    if geometry["type"] == "MultiLineString":
        return geometry["coordinates"]
    return []


def representative_ground(ring, dem, default=0.0):
    """Use the median of footprint vertices plus centroid for a stable level base."""
    open_ring = ring[:-1] if ring and ring[0] == ring[-1] else ring
    if not open_ring:
        return default
    centroid = (sum(point[0] for point in open_ring) / len(open_ring),
                sum(point[1] for point in open_ring) / len(open_ring))
    samples = [dem.elevation_lon_lat(*point) for point in [*open_ring, centroid]]
    valid = [value for value in samples if value is not None]
    return statistics.median(valid) if valid else default


def create_prism(ring, base_z, height, name, collection, material):
    if len(ring) < 4:
        return None
    points = [local_xy(lon, lat) for lon, lat in ring[:-1]]
    if len(points) < 3:
        return None
    count = len(points)
    vertices = [(x, y, base_z) for x, y in points] + [(x, y, base_z + height) for x, y in points]
    faces = [tuple(reversed(range(count))), tuple(range(count, count * 2))]
    faces.extend((index, (index + 1) % count, (index + 1) % count + count, index + count)
                 for index in range(count))
    mesh = bpy.data.meshes.new(f"{name}_Mesh")
    mesh.from_pydata(vertices, [], faces)
    mesh.materials.append(material)
    obj = bpy.data.objects.new(name, mesh)
    obj["ground_elevation_m"] = base_z
    collection.objects.link(obj)
    return obj


def create_building(ring, properties, dem, collection, material):
    ground = representative_ground(ring, dem)
    name = properties.get("name") or f"Building_{properties.get('osm_id', 'unknown')}"
    return create_prism(ring, ground, building_height(properties), name, collection, material)


def create_draped_curve(points, name, dem, collection, material, width, offset, flat_elevation=None):
    samples = densify_lon_lat(points)
    if len(samples) < 2:
        return None
    curve = bpy.data.curves.new(name, "CURVE")
    curve.dimensions = "3D"
    curve.resolution_u = 1
    curve.bevel_depth = width / 2.0
    curve.bevel_resolution = 0
    spline = curve.splines.new("POLY")
    spline.points.add(len(samples) - 1)
    elevations = []
    for point, (lon, lat) in zip(spline.points, samples):
        x, y = local_xy(lon, lat)
        elevation = (dem.elevation_or_zero(lon, lat) + offset
                     if flat_elevation is None else flat_elevation)
        elevations.append(elevation)
        point.co = (x, y, elevation, 1.0)
    curve.materials.append(material)
    obj = bpy.data.objects.new(name, curve)
    obj["draped_to_gsi_dem"] = flat_elevation is None
    obj["surface_offset_m"] = offset
    obj["elevation_min_m"] = min(elevations)
    obj["elevation_max_m"] = max(elevations)
    collection.objects.link(obj)
    return obj


def water_ground(ring, properties, dem):
    """Keep coast/sea at zero; place inland water on its local terrain level."""
    if properties.get("natural") == "coastline":
        return 0.0
    return representative_ground(ring, dem, default=0.0)


def import_layers(dem=None):
    dem = dem or DemGrid.load(DEM_PATH)
    buildings = make_collection("Buildings")
    roads = make_collection("Roads")
    railways = make_collection("Railways")
    water = make_collection("Water")
    mats = {
        "building": make_material("Building", (0.62, 0.50, 0.38)),
        "road": make_material("Road", (0.12, 0.12, 0.12)),
        "railway": make_material("Railway", (0.32, 0.22, 0.15)),
        "water": make_material("Water", (0.08, 0.35, 0.60)),
    }
    counts = {"buildings": 0, "roads": 0, "railways": 0, "water": 0}
    for feature in read_features("buildings"):
        props = feature.get("properties", {})
        for ring in polygon_rings(feature["geometry"]):
            if create_building(ring, props, dem, buildings, mats["building"]):
                counts["buildings"] += 1
    road_widths = {"motorway": 9.0, "primary": 7.0, "secondary": 6.0, "tertiary": 5.0,
                   "residential": 4.0, "service": 3.0, "footway": 1.5, "path": 1.2}
    for feature in read_features("roads"):
        props = feature.get("properties", {})
        width = road_widths.get(props.get("highway"), 3.0)
        for points in line_parts(feature["geometry"]):
            if create_draped_curve(points, f"Road_{props.get('osm_id', 'unknown')}", dem, roads,
                                    mats["road"], width, ROAD_OFFSET):
                counts["roads"] += 1
    for feature in read_features("railways"):
        props = feature.get("properties", {})
        for points in line_parts(feature["geometry"]):
            if create_draped_curve(points, f"Railway_{props.get('osm_id', 'unknown')}", dem, railways,
                                    mats["railway"], 1.4, RAILWAY_OFFSET):
                counts["railways"] += 1
    for feature in read_features("water"):
        props = feature.get("properties", {})
        for ring in polygon_rings(feature["geometry"]):
            name = f"Water_{props.get('osm_id', 'unknown')}"
            if create_prism(ring, water_ground(ring, props, dem), WATER_OFFSET, name, water, mats["water"]):
                counts["water"] += 1
        for points in line_parts(feature["geometry"]):
            flat_elevation = WATER_OFFSET if props.get("natural") == "coastline" else None
            if create_draped_curve(points, f"Waterway_{props.get('osm_id', 'unknown')}", dem, water,
                                    mats["water"], 2.0, WATER_OFFSET, flat_elevation=flat_elevation):
                counts["water"] += 1
    print("Draped city layers:", ", ".join(f"{name}={count}" for name, count in counts.items()))
    return counts


def setup_scene():
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.length_unit = "METERS"
    scene.render.engine = "BLENDER_EEVEE_NEXT"
    bpy.ops.object.light_add(type="SUN", location=(0, 0, 600))
    sun = bpy.context.object
    sun.name = "Sun"
    sun.data.energy = 2.0
    sun.rotation_euler = (math.radians(25), math.radians(-20), math.radians(25))
    bpy.ops.object.camera_add(location=(0, -1800, 1500))
    camera = bpy.context.object
    camera.name = "Corridor_Camera"
    camera.data.lens = 42
    camera.rotation_euler = (Vector((0, 0, 0)) - camera.location).to_track_quat("-Z", "Y").to_euler()
    scene.camera = camera


def main():
    clean_scene()
    setup_scene()
    dem = DemGrid.load()
    import_layers(dem)
    print("Zushi draped city import complete")


if __name__ == "__main__":
    main()
