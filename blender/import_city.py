"""Import generated Zushi GeoJSON layers into an editable Blender scene.

Run from the project root with: blender --python blender/import_city.py
"""
import bpy
import json
import math
from pathlib import Path
from mathutils import Vector

STATION_LAT = 35.2963
STATION_LON = 139.5784
METERS_PER_LATITUDE_DEGREE = 111_320.0
METERS_PER_LONGITUDE_DEGREE = 111_320.0 * math.cos(math.radians(STATION_LAT))
ROOT = Path(__file__).resolve().parents[1] if "__file__" in globals() else Path.cwd()


def local_xy(lon, lat):
    """Approximate WGS84 coordinates as local metres around JR Zushi Station."""
    return ((lon - STATION_LON) * METERS_PER_LONGITUDE_DEGREE,
            (lat - STATION_LAT) * METERS_PER_LATITUDE_DEGREE)


def clean_scene():
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    for collection in list(bpy.data.collections):
        bpy.data.collections.remove(collection)


def make_collection(name):
    collection = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(collection)
    return collection


def move_to_collection(obj, collection):
    for existing in list(obj.users_collection):
        existing.objects.unlink(obj)
    collection.objects.link(obj)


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
    by_type = {"house": 7.0, "residential": 9.0, "apartments": 18.0, "commercial": 12.0, "industrial": 10.0, "school": 12.0}
    return by_type.get(str(properties.get("building", "")).lower(), 9.0)


def polygon_rings(geometry):
    if geometry["type"] == "Polygon":
        return [geometry["coordinates"][0]]
    if geometry["type"] == "MultiPolygon":
        return [polygon[0] for polygon in geometry["coordinates"]]
    return []


def create_building(ring, properties, collection, material):
    if len(ring) < 4:
        return
    points = [local_xy(lon, lat) for lon, lat in ring[:-1]]
    if len(points) < 3:
        return
    height = building_height(properties)
    count = len(points)
    vertices = [(x, y, 0.0) for x, y in points] + [(x, y, height) for x, y in points]
    faces = [tuple(range(count)), tuple(range(count, count * 2))]
    faces.extend((index, (index + 1) % count, (index + 1) % count + count, index + count) for index in range(count))
    mesh = bpy.data.meshes.new("BuildingFootprint")
    mesh.from_pydata(vertices, [], faces)
    mesh.materials.append(material)
    obj = bpy.data.objects.new(properties.get("name") or f"Building_{properties.get('osm_id', 'unknown')}", mesh)
    collection.objects.link(obj)


def create_curve(points, name, collection, material, width):
    if len(points) < 2:
        return
    curve = bpy.data.curves.new(name, "CURVE")
    curve.dimensions = "3D"
    curve.resolution_u = 1
    curve.bevel_depth = width / 2.0
    curve.bevel_resolution = 0
    spline = curve.splines.new("POLY")
    spline.points.add(len(points) - 1)
    for point, (lon, lat) in zip(spline.points, points):
        x, y = local_xy(lon, lat)
        point.co = (x, y, 0.08, 1.0)
    curve.materials.append(material)
    obj = bpy.data.objects.new(name, curve)
    collection.objects.link(obj)


def line_parts(geometry):
    if geometry["type"] == "LineString":
        return [geometry["coordinates"]]
    if geometry["type"] == "MultiLineString":
        return geometry["coordinates"]
    return []


def import_layers():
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
    for feature in read_features("buildings"):
        for ring in polygon_rings(feature["geometry"]):
            create_building(ring, feature.get("properties", {}), buildings, mats["building"])
    road_widths = {"motorway": 9.0, "primary": 7.0, "secondary": 6.0, "tertiary": 5.0, "residential": 4.0, "service": 3.0, "footway": 1.5, "path": 1.2}
    for feature in read_features("roads"):
        props = feature.get("properties", {})
        width = road_widths.get(props.get("highway"), 3.0)
        for points in line_parts(feature["geometry"]):
            create_curve(points, f"Road_{props.get('osm_id', 'unknown')}", roads, mats["road"], width)
    for feature in read_features("railways"):
        props = feature.get("properties", {})
        for points in line_parts(feature["geometry"]):
            create_curve(points, f"Railway_{props.get('osm_id', 'unknown')}", railways, mats["railway"], 1.4)
    for feature in read_features("water"):
        props = feature.get("properties", {})
        for ring in polygon_rings(feature["geometry"]):
            create_building(ring, {**props, "height": "0.03", "name": f"Water_{props.get('osm_id', 'unknown')}"}, water, mats["water"])
        for points in line_parts(feature["geometry"]):
            create_curve(points, f"Waterway_{props.get('osm_id', 'unknown')}", water, mats["water"], 2.0)


def setup_scene():
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.length_unit = "METERS"
    scene.render.engine = "BLENDER_EEVEE_NEXT"
    ground_material = make_material("Ground", (0.16, 0.23, 0.12))
    bpy.ops.mesh.primitive_plane_add(size=3500, location=(0, 0, -0.04))
    ground = bpy.context.object
    ground.name = "Ground"
    ground.data.materials.append(ground_material)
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
    import_layers()
    print("Zushi city import complete")


if __name__ == "__main__":
    main()
