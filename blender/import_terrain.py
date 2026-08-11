"""Import the fetched GSI DEM grid into Blender without vertical exaggeration.

Run after ``blender/import_city.py`` or by itself from the project root:
    blender --python blender/import_terrain.py
"""
import json
import math
from pathlib import Path

import bpy

STATION_LAT = 35.2963
STATION_LON = 139.5784
METERS_PER_LATITUDE_DEGREE = 111_320.0
METERS_PER_LONGITUDE_DEGREE = 111_320.0 * math.cos(math.radians(STATION_LAT))
ROOT = Path(__file__).resolve().parents[1] if "__file__" in globals() else Path.cwd()
DEM_PATH = ROOT / "data" / "terrain" / "gsi_dem.json"


def local_xy(lon, lat):
    """Use the exact same local-metre transform as import_city.py."""
    return ((lon - STATION_LON) * METERS_PER_LONGITUDE_DEGREE,
            (lat - STATION_LAT) * METERS_PER_LATITUDE_DEGREE)


def interpolate(start, end, index, count):
    return start if count <= 1 else start + (end - start) * index / (count - 1)


def make_material():
    material = bpy.data.materials.get("GSI Terrain") or bpy.data.materials.new("GSI Terrain")
    material.diffuse_color = (0.19, 0.31, 0.13, 1.0)
    material.use_nodes = True
    material.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.19, 0.31, 0.13, 1.0)
    material.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.9
    return material


def import_terrain(path=DEM_PATH):
    if not path.exists():
        raise FileNotFoundError(f"DEM not found: {path}; run scripts/fetch_gsi_dem.py first")
    with path.open(encoding="utf-8") as handle:
        dem = json.load(handle)
    if dem.get("z_scale") != 1.0 or dem.get("elevation_unit") != "metre":
        raise ValueError("DEM must contain unscaled metre elevations (z_scale=1.0)")
    grid = dem["grid"]
    width, height = grid["width"], grid["height"]
    vertices = []
    indices = {}
    for row_index, row in enumerate(dem["elevations"]):
        lat = interpolate(grid["north"], grid["south"], row_index, height)
        for column_index, elevation in enumerate(row):
            if elevation is None:
                continue
            lon = interpolate(grid["west"], grid["east"], column_index, width)
            x, y = local_xy(lon, lat)
            indices[(row_index, column_index)] = len(vertices)
            vertices.append((x, y, float(elevation)))
    faces = []
    for row_index in range(height - 1):
        for column_index in range(width - 1):
            corners = ((row_index, column_index), (row_index, column_index + 1),
                       (row_index + 1, column_index + 1), (row_index + 1, column_index))
            if all(corner in indices for corner in corners):
                faces.append(tuple(indices[corner] for corner in corners))
    old = bpy.data.objects.get("GSI_Terrain")
    if old is not None:
        bpy.data.objects.remove(old, do_unlink=True)
    collection = bpy.data.collections.get("Terrain")
    if collection is None:
        collection = bpy.data.collections.new("Terrain")
        bpy.context.scene.collection.children.link(collection)
    mesh = bpy.data.meshes.new("GSI_Terrain_Mesh")
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    mesh.materials.append(make_material())
    terrain = bpy.data.objects.new("GSI_Terrain", mesh)
    terrain["source"] = dem["source"]
    terrain["z_scale"] = 1.0
    terrain["elevation_min_m"] = dem["min_elevation"]
    terrain["elevation_max_m"] = dem["max_elevation"]
    collection.objects.link(terrain)
    bpy.context.scene.unit_settings.system = "METRIC"
    bpy.context.scene.unit_settings.length_unit = "METERS"
    print(f"GSI terrain import complete: {len(vertices)} vertices, {len(faces)} faces")
    print(f"Elevation min/max: {dem['min_elevation']:.2f} m / {dem['max_elevation']:.2f} m; Z scale: 1.0")
    return terrain


if __name__ == "__main__":
    import_terrain()
