"""Build a lightweight Workbench preview from the complete Zushi blend file.

Run from the repository root with Blender 4.5 LTS::

    blender --background --python blender/build_preview.py

The MASTER file is only read.  The reduced scene is saved to
``output/zushi_preview.blend`` and can optionally be rendered by passing
``--render`` after Blender's ``--`` argument.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT = SCRIPT_DIR.parent
MASTER_PATH = ROOT / "output" / "zushi_digital_twin.blend"
PREVIEW_PATH = ROOT / "output" / "zushi_preview.blend"
VIDEO_PATH = ROOT / "output" / "zushi_preview.mp4"
REPORT_PATH = ROOT / "output" / "zushi_preview_report.json"

# Local metre coordinates, following the principal street route from JR Zushi
# Station to Zushi Beach.  The crop is the union of 200 m buffers around these
# segments rather than a broad rectangular bounding box.
CORRIDOR = (
    (35.5, 146.4),   # CP01 JR Zushi Station east entrance
    (-47.1, 73.5),   # CP02 shopping-street entrance
    (-365.7, 83.5),  # CP03 Nagisa-dori
    (-443.2, 36.0),  # CP04 principal intersection
    (-418.7, -49.3), # CP05 lane entrance
    (-508.2, -128.7),
    (-601.9, -177.8),
    (-604.0, -258.7),
    (-632.1, -301.2),# CP09 beach entrance
    (-487.3, -580.8),# CP10 Zushi Beach
)
CORRIDOR_HALF_WIDTH = 200.0
TERRAIN_STRIDE = 2


def _args():
    return sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []


def _distance_to_segment(point, start, end):
    px, py = point
    ax, ay = start
    bx, by = end
    dx, dy = bx - ax, by - ay
    length_squared = dx * dx + dy * dy
    if length_squared == 0.0:
        return math.hypot(px - ax, py - ay)
    amount = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / length_squared))
    return math.hypot(px - (ax + amount * dx), py - (ay + amount * dy))


def inside_corridor(x, y, margin=0.0):
    limit = CORRIDOR_HALF_WIDTH + margin
    return any(_distance_to_segment((x, y), start, end) <= limit
               for start, end in zip(CORRIDOR, CORRIDOR[1:]))


def segment_inside_corridor(start, end):
    """Conservatively sample a segment at <=10 m for crop decisions."""
    length = math.hypot(end[0] - start[0], end[1] - start[1])
    steps = max(1, int(math.ceil(length / 10.0)))
    return any(inside_corridor(start[0] + (end[0] - start[0]) * index / steps,
                               start[1] + (end[1] - start[1]) * index / steps)
               for index in range(steps + 1))


def object_xy_points(obj):
    matrix = obj.matrix_world
    if obj.type == "MESH":
        return [(co.x, co.y) for vertex in obj.data.vertices for co in [matrix @ vertex.co]]
    if obj.type == "CURVE":
        points = []
        for spline in obj.data.splines:
            if spline.type == "BEZIER":
                points.extend((matrix @ point.co).xy[:] for point in spline.bezier_points)
            else:
                points.extend((matrix @ point.co.xyz).xy[:] for point in spline.points)
        return points
    return [(obj.location.x, obj.location.y)]


def object_intersects_corridor(obj):
    points = object_xy_points(obj)
    if any(inside_corridor(*point) for point in points):
        return True
    return any(segment_inside_corridor(start, end) for start, end in zip(points, points[1:]))


def crop_buildings():
    collection = bpy.data.collections.get("Buildings")
    if collection is None:
        return 0
    for obj in list(collection.objects):
        if not object_intersects_corridor(obj):
            bpy.data.objects.remove(obj, do_unlink=True)
    return len(collection.objects)


def join_meshes_by_material(collection_name):
    """Collapse meshes to one object per material without changing vertices."""
    collection = bpy.data.collections.get(collection_name)
    if collection is None:
        return 0
    groups = {}
    for obj in list(collection.objects):
        if obj.type != "MESH":
            continue
        material = obj.data.materials[0] if obj.data.materials else None
        groups.setdefault(material, []).append(obj)
    for index, (material, objects) in enumerate(groups.items(), 1):
        if not objects:
            continue
        bpy.ops.object.select_all(action="DESELECT")
        for obj in objects:
            obj.select_set(True)
        bpy.context.view_layer.objects.active = objects[0]
        bpy.ops.object.join()
        joined = bpy.context.object
        joined.name = f"{collection_name}_{material.name if material else index}_Preview"
        joined.data.name = f"{joined.name}_Mesh"
    return len(collection.objects)


def _copy_curve_style(source, target):
    target.dimensions = "3D"
    target.resolution_u = 1
    target.bevel_resolution = 0
    target.resolution_u = 1
    target.bevel_depth = source.bevel_depth
    target.resolution_v = 0
    for material in source.materials:
        target.materials.append(material)


def crop_and_merge_curves(collection_name):
    """Trim poly curves to the corridor and merge them into very few objects."""
    collection = bpy.data.collections.get(collection_name)
    if collection is None:
        return 0
    sources = [obj for obj in collection.objects if obj.type == "CURVE"]
    groups = {}
    for obj in sources:
        material = obj.data.materials[0] if obj.data.materials else None
        # Preserve different road widths while still reducing hundreds of objects.
        key = (material, round(obj.data.bevel_depth, 3))
        groups.setdefault(key, []).append(obj)
    for group_index, ((material, width), objects) in enumerate(groups.items(), 1):
        curve = bpy.data.curves.new(f"{collection_name}_Preview_{group_index}_Curve", "CURVE")
        _copy_curve_style(objects[0].data, curve)
        for obj in objects:
            matrix = obj.matrix_world
            for source_spline in obj.data.splines:
                if source_spline.type == "BEZIER":
                    coords = [matrix @ point.co for point in source_spline.bezier_points]
                else:
                    coords = [matrix @ point.co.xyz for point in source_spline.points]
                run = []
                for start, end in zip(coords, coords[1:]):
                    keep = segment_inside_corridor(start.xy, end.xy)
                    if keep:
                        if not run:
                            run.append(start)
                        run.append(end)
                    elif len(run) >= 2:
                        spline = curve.splines.new("POLY")
                        spline.points.add(len(run) - 1)
                        for point, co in zip(spline.points, run):
                            point.co = (*co, 1.0)
                        run = []
                    else:
                        run = []
                if len(run) >= 2:
                    spline = curve.splines.new("POLY")
                    spline.points.add(len(run) - 1)
                    for point, co in zip(spline.points, run):
                        point.co = (*co, 1.0)
        if curve.splines:
            obj = bpy.data.objects.new(f"{collection_name}_Preview_{group_index}", curve)
            collection.objects.link(obj)
        else:
            bpy.data.curves.remove(curve)
    for obj in sources:
        bpy.data.objects.remove(obj, do_unlink=True)
    # Crop any polygon meshes in Water before joining them.
    for obj in list(collection.objects):
        if obj.type == "MESH" and not object_intersects_corridor(obj):
            bpy.data.objects.remove(obj, do_unlink=True)
    join_meshes_by_material(collection_name)
    return len(collection.objects)


def reduce_terrain():
    terrain = bpy.data.objects.get("GSI_Terrain")
    if terrain is None or terrain.type != "MESH":
        return 0, 0
    source_count = len(terrain.data.vertices)
    world = terrain.matrix_world
    samples = {}
    xs, ys = set(), set()
    for vertex in terrain.data.vertices:
        co = world @ vertex.co
        x, y = round(co.x, 4), round(co.y, 4)
        samples[(x, y)] = co.z
        xs.add(x)
        ys.add(y)
    xs, ys = sorted(xs), sorted(ys)
    reduced_xs = xs[::TERRAIN_STRIDE]
    reduced_ys = ys[::TERRAIN_STRIDE]
    vertices, indices = [], {}
    for row, y in enumerate(reduced_ys):
        for column, x in enumerate(reduced_xs):
            z = samples.get((x, y))
            if z is None or not inside_corridor(x, y, margin=15.0):
                continue
            indices[(row, column)] = len(vertices)
            vertices.append((x, y, z))
    faces = []
    for row in range(len(reduced_ys) - 1):
        for column in range(len(reduced_xs) - 1):
            corners = ((row, column), (row, column + 1),
                       (row + 1, column + 1), (row + 1, column))
            if all(corner in indices for corner in corners):
                faces.append(tuple(indices[corner] for corner in corners))
    mesh = bpy.data.meshes.new("GSI_Terrain_Preview_Mesh")
    mesh.from_pydata(vertices, [], faces)
    mesh.materials.clear()
    for material in terrain.data.materials:
        mesh.materials.append(material)
    mesh.update()
    old_mesh = terrain.data
    terrain.data = mesh
    terrain.matrix_world.identity()
    terrain.name = "GSI_Terrain_Preview"
    terrain["preview_stride"] = TERRAIN_STRIDE
    terrain["source_vertex_count"] = source_count
    terrain["preview_vertex_count"] = len(vertices)
    if old_mesh.users == 0:
        bpy.data.meshes.remove(old_mesh)
    return source_count, len(vertices)


def remove_heavy_features():
    for obj in bpy.context.scene.objects:
        for modifier in list(obj.modifiers):
            obj.modifiers.remove(modifier)
        if hasattr(obj, "visible_shadow"):
            obj.visible_shadow = False
        obj.hide_render = False
    for obj in list(bpy.context.scene.objects):
        if obj.type in {"LIGHT", "CAMERA"}:
            bpy.data.objects.remove(obj, do_unlink=True)


def _look_at(camera, target):
    camera.rotation_euler = (Vector(target) - camera.location).to_track_quat("-Z", "Y").to_euler()


def setup_camera_and_render():
    scene = bpy.context.scene
    try:
        scene.render.engine = "BLENDER_WORKBENCH"
    except TypeError:
        scene.render.engine = "BLENDER_WORKBENCH_NEXT"
    scene.display.shading.light = "STUDIO"
    scene.display.shading.show_shadows = False
    scene.display.shading.show_cavity = True
    scene.display.shading.cavity_type = "WORLD"
    scene.render.resolution_x = 640
    scene.render.resolution_y = 360
    scene.render.resolution_percentage = 100
    scene.render.fps = 12
    scene.frame_start = 1
    scene.frame_end = 120
    scene.render.image_settings.file_format = "FFMPEG"
    scene.render.ffmpeg.format = "MPEG4"
    scene.render.ffmpeg.codec = "H264"
    scene.render.ffmpeg.constant_rate_factor = "MEDIUM"
    scene.render.filepath = str(VIDEO_PATH)

    camera_data = bpy.data.cameras.new("Preview_Camera")
    camera = bpy.data.objects.new("Preview_Camera", camera_data)
    bpy.context.scene.collection.objects.link(camera)
    camera_data.lens = 38
    camera_data.clip_end = 5000.0
    scene.camera = camera
    keyframes = (
        (1, (-300.0, -720.0, 850.0), (-300.0, -170.0, 0.0)),
        (34, (115.0, -40.0, 170.0), (20.0, 125.0, 8.0)),
        (82, (-270.0, -170.0, 135.0), (-445.0, 15.0, 5.0)),
        (120, (-510.0, -820.0, 145.0), (-487.0, -580.0, 1.0)),
    )
    for frame, location, target in keyframes:
        camera.location = location
        _look_at(camera, target)
        camera.keyframe_insert("location", frame=frame)
        camera.keyframe_insert("rotation_euler", frame=frame)
    if camera.animation_data and camera.animation_data.action:
        for fcurve in camera.animation_data.action.fcurves:
            for point in fcurve.keyframe_points:
                point.interpolation = "BEZIER"


def purge_orphans():
    for data_blocks in (bpy.data.meshes, bpy.data.curves, bpy.data.materials,
                        bpy.data.cameras, bpy.data.lights):
        for block in list(data_blocks):
            if block.users == 0:
                data_blocks.remove(block)


def build_preview(master_path=MASTER_PATH, output_path=PREVIEW_PATH, render=False):
    master_path, output_path = Path(master_path), Path(output_path)
    if not master_path.exists():
        raise FileNotFoundError(f"MASTER blend not found: {master_path}; run blender/build_scene.py first")
    if Path(bpy.data.filepath).resolve() != master_path.resolve():
        bpy.ops.wm.open_mainfile(filepath=str(master_path))
    original_objects = len(bpy.context.scene.objects)
    original_buildings = len(bpy.data.collections.get("Buildings").objects)
    original_size = master_path.stat().st_size

    remove_heavy_features()
    retained_buildings = crop_buildings()
    join_meshes_by_material("Buildings")
    crop_and_merge_curves("Roads")
    crop_and_merge_curves("Railways")
    crop_and_merge_curves("Water")
    terrain_source_vertices, terrain_preview_vertices = reduce_terrain()
    setup_camera_and_render()
    purge_orphans()

    output_path.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(output_path), compress=True)
    preview_size = output_path.stat().st_size
    report = {
        "master_path": str(master_path),
        "preview_path": str(output_path),
        "master_objects": original_objects,
        "master_buildings": original_buildings,
        "preview_objects": len(bpy.context.scene.objects),
        "retained_buildings_before_join": retained_buildings,
        "terrain_master_vertices": terrain_source_vertices,
        "terrain_preview_vertices": terrain_preview_vertices,
        "terrain_vertex_ratio": terrain_preview_vertices / terrain_source_vertices,
        "master_bytes": original_size,
        "preview_bytes": preview_size,
        "size_ratio": preview_size / original_size,
        "render_engine": bpy.context.scene.render.engine,
        "resolution": [640, 360],
        "fps": 12,
        "frames": [1, 120],
    }
    REPORT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("PREVIEW_REPORT=" + json.dumps(report, ensure_ascii=False))
    if render:
        bpy.ops.render.render(animation=True)
    return report


if __name__ == "__main__":
    build_preview(render="--render" in _args())
