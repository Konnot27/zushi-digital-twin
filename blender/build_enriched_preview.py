"""Add lightweight visual-enrichment placeholders to the Zushi preview.

No street-view or photographic textures are downloaded or embedded.  The
rules are intentionally deterministic and use only the repository's capture
points, open-imagery audit conclusions, and geometry already in the preview.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from geo_utils import ROOT, local_xy  # noqa: E402

INPUT_PATH = ROOT / "output" / "zushi_preview.blend"
OUTPUT_PATH = ROOT / "output" / "zushi_preview_enriched.blend"
VIDEO_PATH = ROOT / "output" / "zushi_preview_enriched.mp4"
REPORT_PATH = ROOT / "output" / "zushi_preview_enriched_report.json"
CAPTURE_PATH = ROOT / "data" / "geojson" / "capture_points.geojson"
AUDIT_PATH = ROOT / "data" / "imagery" / "open_imagery_index.json"


def args_after_separator():
    return sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []


def material(name, color, roughness=0.75, metallic=0.0):
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.diffuse_color = (*color, 1.0)
    mat.metallic = metallic
    mat.roughness = roughness
    return mat


def collection(name):
    result = bpy.data.collections.get(name)
    if result is None:
        result = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(result)
    return result


def link_only(obj, target):
    for source in list(obj.users_collection):
        source.objects.unlink(obj)
    target.objects.link(obj)


def add_box(name, location, size, mat, target):
    bpy.ops.mesh.primitive_cube_add(location=location)
    obj = bpy.context.object
    obj.name = name
    obj.scale = (size[0] / 2, size[1] / 2, size[2] / 2)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    obj.data.materials.append(mat)
    link_only(obj, target)
    return obj


def add_cylinder(name, location, radius, depth, mat, target, vertices=8):
    bpy.ops.mesh.primitive_cylinder_add(vertices=vertices, radius=radius, depth=depth, location=location)
    obj = bpy.context.object
    obj.name = name
    obj.data.materials.append(mat)
    link_only(obj, target)
    return obj


def add_ico(name, location, radius, mat, target):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=radius, location=location)
    obj = bpy.context.object
    obj.name = name
    obj.scale.z = 0.8
    obj.data.materials.append(mat)
    link_only(obj, target)
    return obj


def add_polyline(name, splines, bevel, mat, target):
    curve = bpy.data.curves.new(f"{name}_Curve", "CURVE")
    curve.dimensions = "3D"
    curve.resolution_u = 1
    curve.bevel_depth = bevel
    curve.bevel_resolution = 0
    curve.materials.append(mat)
    for coords in splines:
        if len(coords) < 2:
            continue
        spline = curve.splines.new("POLY")
        spline.points.add(len(coords) - 1)
        for point, co in zip(spline.points, coords):
            point.co = (*co, 1.0)
    obj = bpy.data.objects.new(name, curve)
    target.objects.link(obj)
    return obj


def add_polygon(name, coords, mat, target):
    mesh = bpy.data.meshes.new(f"{name}_Mesh")
    mesh.from_pydata(coords, [], [tuple(range(len(coords)))])
    mesh.materials.append(mat)
    obj = bpy.data.objects.new(name, mesh)
    target.objects.link(obj)
    return obj


def load_context():
    payload = json.loads(CAPTURE_PATH.read_text(encoding="utf-8"))
    cps = {}
    for feature in payload["features"]:
        props = feature["properties"]
        x, y = local_xy(*feature["geometry"]["coordinates"])
        cps[props["id"]] = {**props, "x": x, "y": y, "z": props.get("dem_elevation_m", 0.0)}
    audit = json.loads(AUDIT_PATH.read_text(encoding="utf-8"))
    assessments = {item["cp_id"]: item["assessment"] for item in audit["capture_points"]}
    return cps, assessments


def distance(point, cp):
    return math.hypot(point[0] - cp["x"], point[1] - cp["y"])


def enrich_building_materials(cps, mats):
    buildings = bpy.data.collections.get("Buildings")
    if not buildings:
        return {}
    counts = {"commercial": 0, "residential": 0, "public_station": 0, "coastal": 0, "roof_faces": 0}
    slots = [mats[key] for key in ("commercial", "residential", "public_station", "coastal", "roof")]
    slot_index = {mat.name: index for index, mat in enumerate(slots)}
    for obj in buildings.objects:
        if obj.type != "MESH":
            continue
        obj.data.materials.clear()
        for mat in slots:
            obj.data.materials.append(mat)
        for polygon in obj.data.polygons:
            center = obj.matrix_world @ polygon.center
            if polygon.normal.z > 0.65:
                polygon.material_index = slot_index[mats["roof"].name]
                counts["roof_faces"] += 1
                continue
            point = (center.x, center.y)
            if distance(point, cps["CP01"]) < 155:
                category = "public_station"
            elif min(distance(point, cps[key]) for key in ("CP02", "CP03", "CP04")) < 125:
                category = "commercial"
            elif min(distance(point, cps[key]) for key in ("CP08", "CP09", "CP10")) < 150:
                category = "coastal"
            else:
                category = "residential"
            polygon.material_index = slot_index[mats[category].name]
            counts[category] += 1
    return counts


def route_points(cps):
    return [(cps[f"CP{index:02d}"]["x"], cps[f"CP{index:02d}"]["y"],
             cps[f"CP{index:02d}"]["z"] + 0.14) for index in range(1, 11)]


def offset_route(points, offset):
    result = []
    for index, point in enumerate(points):
        before = points[max(0, index - 1)]
        after = points[min(len(points) - 1, index + 1)]
        dx, dy = after[0] - before[0], after[1] - before[1]
        length = math.hypot(dx, dy) or 1.0
        result.append((point[0] - dy / length * offset, point[1] + dx / length * offset, point[2]))
    return result


def ribbon(name, points, half_width, offset, mat, target, z_offset=0.0):
    center = offset_route(points, offset)
    left = offset_route(center, half_width)
    right = offset_route(center, -half_width)
    vertices = [(x, y, z + z_offset) for x, y, z in left + right]
    count = len(center)
    faces = [(index, index + 1, count + index + 1, count + index) for index in range(count - 1)]
    mesh = bpy.data.meshes.new(f"{name}_Mesh")
    mesh.from_pydata(vertices, [], faces)
    mesh.materials.append(mat)
    obj = bpy.data.objects.new(name, mesh)
    target.objects.link(obj)
    return obj


def improve_surfaces(cps, mats, counts):
    target = collection("Enriched_Surfaces")
    route = route_points(cps)
    ribbon("Main_Route_Asphalt", route, 3.0, 0.0, mats["asphalt"], target, 0.04)
    ribbon("Sidewalk_Left", route[:-1], 1.35, 4.6, mats["sidewalk"], target, 0.09)
    ribbon("Sidewalk_Right", route[:-1], 1.35, -4.6, mats["sidewalk"], target, 0.09)
    ribbon("Road_Shoulder_Left", route[:-1], 0.42, 3.35, mats["shoulder"], target, 0.07)
    ribbon("Road_Shoulder_Right", route[:-1], 0.42, -3.35, mats["shoulder"], target, 0.07)
    beach = cps["CP10"]
    add_polygon("Zushi_Beach_Sand", [
        (beach["x"] - 250, beach["y"] - 55, 0.30), (beach["x"] + 250, beach["y"] - 55, 0.30),
        (beach["x"] + 310, beach["y"] - 230, 0.18), (beach["x"] - 310, beach["y"] - 230, 0.18),
    ], mats["sand"], target)
    add_polygon("Sagami_Bay_Water", [
        (beach["x"] - 520, beach["y"] - 220, 0.12), (beach["x"] + 520, beach["y"] - 220, 0.12),
        (beach["x"] + 620, beach["y"] - 850, 0.12), (beach["x"] - 620, beach["y"] - 850, 0.12),
    ], mats["water"], target)
    # Lightweight river/revetment cue near the audited CP13 bridge area.
    river = cps["CP13"]
    add_box("Tagoe_River_Revetment", (river["x"], river["y"], 1.2), (120, 5, 2.4), mats["revetment"], target)
    counts.update({"road_surface": 1, "sidewalks": 2, "shoulders": 2, "sand_beach": 1,
                   "water_surface": 1, "river_revetment": 1})


def style_existing_layers(mats):
    """Keep background context subdued and remove tube-like legacy waterways."""
    roads = bpy.data.collections.get("Roads")
    if roads:
        for obj in roads.objects:
            if obj.type == "CURVE":
                obj.data.bevel_depth *= 0.35
                obj.data.materials.clear()
                obj.data.materials.append(mats["asphalt"])
    water = bpy.data.collections.get("Water")
    if water:
        for obj in list(water.objects):
            if obj.type == "CURVE":
                bpy.data.objects.remove(obj, do_unlink=True)
            elif obj.type == "MESH":
                obj.data.materials.clear()
                obj.data.materials.append(mats["water"])


def add_street_elements(cps, mats, counts):
    target = collection("Enriched_Street_Elements")
    route = route_points(cps)
    pole_positions = []
    for segment_index, (start, end) in enumerate(zip(route[1:9], route[2:10])):
        for fraction in (0.2, 0.55, 0.88):
            x = start[0] + (end[0] - start[0]) * fraction
            y = start[1] + (end[1] - start[1]) * fraction
            z = start[2] + (end[2] - start[2]) * fraction
            side = 7.0 if (segment_index + int(fraction * 10)) % 2 else -7.0
            dx, dy = end[0] - start[0], end[1] - start[1]
            length = math.hypot(dx, dy) or 1.0
            x, y = x - dy / length * side, y + dx / length * side
            add_cylinder(f"Utility_Pole_{len(pole_positions)+1:02d}", (x, y, z + 5.5),
                         0.22, 11.0, mats["pole"], target)
            pole_positions.append((x, y, z + 10.2))
    wire_splines = []
    for start, end in zip(pole_positions, pole_positions[1:]):
        if math.hypot(end[0] - start[0], end[1] - start[1]) < 90:
            mid = ((start[0] + end[0]) / 2, (start[1] + end[1]) / 2,
                   (start[2] + end[2]) / 2 - 0.8)
            wire_splines.extend(((start, mid, end),
                                 ((start[0], start[1], start[2] - 0.45),
                                  (mid[0], mid[1], mid[2] - 0.45),
                                  (end[0], end[1], end[2] - 0.45))))
    add_polyline("Simplified_Overhead_Wires", wire_splines, 0.045, mats["wire"], target)

    for cp_id in ("CP04", "CP09"):
        cp = cps[cp_id]
        for index, (ox, oy) in enumerate(((-7, -7), (7, 7))):
            add_cylinder(f"Signal_{cp_id}_{index+1}_Pole", (cp["x"] + ox, cp["y"] + oy, cp["z"] + 3.2),
                         0.16, 6.4, mats["metal"], target)
            head = add_box(f"Signal_{cp_id}_{index+1}_Head", (cp["x"] + ox, cp["y"] + oy, cp["z"] + 6.1),
                           (0.65, 0.42, 1.8), mats["signal"], target)
            head.rotation_euler.z = math.radians(45 if index else -45)
    for index, cp_id in enumerate(("CP02", "CP03", "CP04", "CP07", "CP09"), 1):
        cp = cps[cp_id]
        add_cylinder(f"Road_Sign_{index:02d}_Post", (cp["x"] + 6, cp["y"] - 5, cp["z"] + 1.7),
                     0.08, 3.4, mats["metal"], target)
        add_box(f"Road_Sign_{index:02d}", (cp["x"] + 6, cp["y"] - 5, cp["z"] + 3.1),
                (1.15, 0.12, 0.8), mats["sign_blue"], target)

    guard_points = offset_route(route_points(cps)[8:10], 8.5)
    add_polyline("Beach_Entrance_Guardrail", [[(x, y, z + 1.0) for x, y, z in guard_points]],
                 0.08, mats["metal"], target)
    for index, point in enumerate(guard_points):
        add_cylinder(f"Guardrail_Post_{index+1:02d}", (point[0], point[1], point[2] + 0.55),
                     0.08, 1.1, mats["metal"], target)

    tree_cps = ("CP01", "CP02", "CP03", "CP05", "CP06", "CP07", "CP08", "CP09")
    tree_count = 0
    for cp_index, cp_id in enumerate(tree_cps):
        cp = cps[cp_id]
        for side in (-1, 1):
            x, y = cp["x"] + side * 10, cp["y"] + (5 if cp_index % 2 else -5)
            add_cylinder(f"Tree_{tree_count+1:02d}_Trunk", (x, y, cp["z"] + 2.0),
                         0.32, 4.0, mats["trunk"], target)
            add_ico(f"Tree_{tree_count+1:02d}_Crown", (x, y, cp["z"] + 5.0),
                    2.6, mats["foliage"], target)
            tree_count += 1
    shrub_count = 12
    for index in range(shrub_count):
        cp = cps["CP09"] if index < 6 else cps["CP10"]
        add_ico(f"Coastal_Shrub_{index+1:02d}",
                (cp["x"] - 22 + (index % 6) * 8, cp["y"] - 15 - (index // 6) * 22, cp["z"] + 0.8),
                1.25, mats["shrub"], target)

    cp9, cp10 = cps["CP09"], cps["CP10"]
    add_box("Beach_Entrance_Gateway_Left", (cp9["x"] - 7, cp9["y"] - 8, cp9["z"] + 2.1),
            (0.7, 0.7, 4.2), mats["coastal_blue"], target)
    add_box("Beach_Entrance_Gateway_Right", (cp9["x"] + 7, cp9["y"] - 8, cp9["z"] + 2.1),
            (0.7, 0.7, 4.2), mats["coastal_blue"], target)
    add_box("Beach_Entrance_Header", (cp9["x"], cp9["y"] - 8, cp9["z"] + 4.0),
            (14.5, 0.7, 0.7), mats["coastal_blue"], target)
    add_box("Beach_Bench", (cp10["x"] + 20, cp10["y"] - 12, 0.85),
            (3.5, 0.9, 0.35), mats["wood"], target)
    counts.update({"utility_poles": len(pole_positions), "wire_runs": len(wire_splines),
                   "traffic_signals": 4, "road_signs": 5, "guardrails": 1,
                   "guardrail_posts": len(guard_points), "street_trees": tree_count,
                   "shrubs": shrub_count, "benches": 1, "beach_entrance_equipment": 3})


def add_facade_cues(cps, mats, counts):
    target = collection("Enriched_Facades")
    signs = 0
    awnings = 0
    for cp_id, total in (("CP01", 3), ("CP02", 6), ("CP03", 7), ("CP04", 4), ("CP09", 2)):
        cp = cps[cp_id]
        for index in range(total):
            angle = index / max(1, total - 1) * math.pi
            x = cp["x"] + math.cos(angle) * (14 + (index % 2) * 7)
            y = cp["y"] + math.sin(angle) * 13 - 6
            z = cp["z"] + 4.0 + (index % 2) * 1.4
            sign = add_box(f"Facade_Sign_{cp_id}_{index+1:02d}", (x, y, z), (5.2, 0.25, 1.25),
                           mats["sign_warm"] if index % 2 else mats["sign_blue"], target)
            sign.rotation_euler.z = angle - math.pi / 2
            signs += 1
            if cp_id in {"CP02", "CP03", "CP04"}:
                awning = add_box(f"Awning_{cp_id}_{index+1:02d}", (x, y - 0.8, z - 1.55),
                                 (4.8, 1.8, 0.25), mats["awning"], target)
                awning.rotation_euler.z = sign.rotation_euler.z
                awnings += 1
    counts.update({"facade_sign_placeholders": signs, "awnings": awnings})


def add_gable_roofs(cps, mats, counts):
    """Add a few low-poly pitched-roof cues in the residential priority zone."""
    target = collection("Enriched_Roofs")
    centers = []
    building_collection = bpy.data.collections.get("Buildings")
    if building_collection:
        vertices = []
        for obj in building_collection.objects:
            if obj.type == "MESH":
                vertices.extend(obj.matrix_world @ vertex.co for vertex in obj.data.vertices)
        for cp_id in ("CP06", "CP07", "CP08"):
            cp = cps[cp_id]
            nearby = [co for co in vertices if math.hypot(co.x - cp["x"], co.y - cp["y"]) < 55]
            if nearby:
                centers.append((sum(co.x for co in nearby) / len(nearby),
                                sum(co.y for co in nearby) / len(nearby), max(co.z for co in nearby)))
    for index, (x, y, z) in enumerate(centers):
        vertices = [(x - 6, y - 4, z + .1), (x + 6, y - 4, z + .1),
                    (x + 6, y + 4, z + .1), (x - 6, y + 4, z + .1),
                    (x - 6, y, z + 3.0), (x + 6, y, z + 3.0)]
        faces = [(0, 1, 5, 4), (3, 4, 5, 2), (0, 4, 3), (1, 2, 5)]
        mesh = bpy.data.meshes.new(f"Residential_Gable_{index+1}_Mesh")
        mesh.from_pydata(vertices, [], faces)
        mesh.materials.append(mats["roof_accent"])
        obj = bpy.data.objects.new(f"Residential_Gable_{index+1}", mesh)
        target.objects.link(obj)
    counts["pitched_roof_cues"] = len(centers)


def configure_render(cps):
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.display.shading.light = "STUDIO"
    scene.display.shading.color_type = "MATERIAL"
    scene.display.shading.show_shadows = True
    scene.display.shading.show_cavity = True
    scene.display.shading.cavity_type = "BOTH"
    scene.render.resolution_x = 960
    scene.render.resolution_y = 540
    scene.render.resolution_percentage = 100
    scene.render.fps = 12
    scene.frame_start = 1
    scene.frame_end = 144
    scene.render.image_settings.file_format = "FFMPEG"
    scene.render.ffmpeg.format = "MPEG4"
    scene.render.ffmpeg.codec = "H264"
    scene.render.ffmpeg.constant_rate_factor = "MEDIUM"
    scene.render.filepath = str(VIDEO_PATH)
    camera = scene.camera
    camera.data.lens = 34
    camera.data.clip_end = 5000
    keyframes = (
        (1, "CP01", (70, -55, 70), "CP02"),
        (34, "CP02", (24, 24, 16), None),
        (70, "CP04", (45, -45, 38), "CP05"),
        (106, "CP07", (21, 22, 15), None),
        (144, "CP09", (18, 28, 23), "CP10"),
    )
    if camera.animation_data:
        camera.animation_data_clear()
    for frame, cp_id, offset, look_id in keyframes:
        cp = cps[cp_id]
        camera.location = (cp["x"] + offset[0], cp["y"] + offset[1], cp["z"] + offset[2])
        if look_id:
            look = cps[look_id]
            target = Vector((look["x"], look["y"], look["z"] + 3.0))
        else:
            target = Vector((cp["x"], cp["y"], cp["z"] + 4.0))
        camera.rotation_euler = (target - camera.location).to_track_quat("-Z", "Y").to_euler()
        camera.keyframe_insert("location", frame=frame)
        camera.keyframe_insert("rotation_euler", frame=frame)
    for fcurve in camera.animation_data.action.fcurves:
        for keyframe in fcurve.keyframe_points:
            keyframe.interpolation = "BEZIER"


def create_materials():
    values = {
        "commercial": ((0.76, 0.45, 0.24), .7, 0), "residential": ((0.72, 0.69, 0.61), .85, 0),
        "public_station": ((0.55, 0.66, 0.68), .65, 0), "coastal": ((0.79, 0.77, 0.66), .9, 0),
        "roof": ((0.22, 0.25, 0.27), .85, 0), "roof_accent": ((0.34, 0.16, 0.11), .9, 0),
        "asphalt": ((0.095, 0.105, 0.115), .95, 0), "sidewalk": ((0.43, 0.40, 0.36), .9, 0),
        "shoulder": ((0.70, 0.68, 0.60), .9, 0), "sand": ((0.72, 0.59, 0.38), 1, 0),
        "water": ((0.035, 0.28, 0.48), .35, .05), "revetment": ((0.34, 0.36, 0.36), .95, 0),
        "pole": ((0.19, 0.18, 0.16), .9, 0), "wire": ((0.025, 0.025, 0.025), .8, 0),
        "metal": ((0.55, 0.57, 0.57), .45, .25), "signal": ((0.10, 0.12, 0.10), .65, 0),
        "sign_blue": ((0.04, 0.25, 0.55), .5, 0), "sign_warm": ((0.72, 0.20, 0.08), .6, 0),
        "awning": ((0.83, 0.66, 0.31), .8, 0), "trunk": ((0.25, 0.13, 0.065), 1, 0),
        "foliage": ((0.12, 0.36, 0.13), 1, 0), "shrub": ((0.19, 0.43, 0.20), 1, 0),
        "coastal_blue": ((0.05, 0.42, 0.62), .55, 0), "wood": ((0.37, 0.20, 0.08), .9, 0),
    }
    return {key: material(f"Enriched_{key.title()}", *value) for key, value in values.items()}


def build(input_path=INPUT_PATH, output_path=OUTPUT_PATH, render=False):
    input_path, output_path = Path(input_path), Path(output_path)
    if not input_path.exists():
        raise FileNotFoundError(f"Preview not found: {input_path}; run blender/build_preview.py first")
    if Path(bpy.data.filepath).resolve() != input_path.resolve():
        bpy.ops.wm.open_mainfile(filepath=str(input_path))
    base_objects, base_size = len(bpy.context.scene.objects), input_path.stat().st_size
    cps, assessments = load_context()
    mats, elements = create_materials(), {}
    building_categories = enrich_building_materials(cps, mats)
    style_existing_layers(mats)
    improve_surfaces(cps, mats, elements)
    add_street_elements(cps, mats, elements)
    add_facade_cues(cps, mats, elements)
    add_gable_roofs(cps, mats, elements)
    configure_render(cps)
    for obj in bpy.context.scene.objects:
        for modifier in list(obj.modifiers):
            obj.modifiers.remove(modifier)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(output_path), compress=True)
    report = {
        "input": str(input_path), "output": str(output_path),
        "base_objects": base_objects, "enriched_objects": len(bpy.context.scene.objects),
        "base_bytes": base_size, "enriched_bytes": output_path.stat().st_size,
        "building_material_face_counts": building_categories, "street_element_counts": elements,
        "priority_capture_points": [
            {"id": f"CP{i:02d}", "name": cps[f"CP{i:02d}"]["name"],
             "category": cps[f"CP{i:02d}"]["category"], "audit_assessment": assessments[f"CP{i:02d}"]}
            for i in range(1, 11)
        ],
        "render": {"engine": "BLENDER_WORKBENCH", "resolution": [960, 540],
                   "fps": 12, "frames": 144, "seconds": 12},
        "imagery_policy": "No Google Street View or photographic textures queried, downloaded, saved, or embedded.",
    }
    REPORT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("ENRICHED_REPORT=" + json.dumps(report, ensure_ascii=False))
    if render:
        bpy.ops.render.render(animation=True)
    return report


if __name__ == "__main__":
    build(render="--render" in args_after_separator())
