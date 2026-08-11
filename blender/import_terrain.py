"""Import the fetched GSI DEM grid into Blender without vertical exaggeration."""
import sys
from pathlib import Path

import bpy

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from geo_utils import DEM_PATH, DemGrid, local_xy  # noqa: E402


def make_material():
    material = bpy.data.materials.get("GSI Terrain") or bpy.data.materials.new("GSI Terrain")
    material.diffuse_color = (0.19, 0.31, 0.13, 1.0)
    material.use_nodes = True
    material.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.19, 0.31, 0.13, 1.0)
    material.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.9
    return material


def import_terrain(path=DEM_PATH, dem=None):
    dem = dem or DemGrid.load(path)
    vertices = []
    indices = {}
    for row_index, row in enumerate(dem.elevations):
        for column_index, elevation in enumerate(row):
            if elevation is None:
                continue
            lon, lat = dem.lon_lat_at(row_index, column_index)
            x, y = local_xy(lon, lat)
            indices[(row_index, column_index)] = len(vertices)
            vertices.append((x, y, float(elevation)))
    faces = []
    for row_index in range(dem.height - 1):
        for column_index in range(dem.width - 1):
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
    terrain["source"] = dem.payload["source"]
    terrain["z_scale"] = 1.0
    terrain["elevation_min_m"] = dem.payload["min_elevation"]
    terrain["elevation_max_m"] = dem.payload["max_elevation"]
    collection.objects.link(terrain)
    bpy.context.scene.unit_settings.system = "METRIC"
    bpy.context.scene.unit_settings.length_unit = "METERS"
    print(f"GSI terrain import complete: {len(vertices)} vertices, {len(faces)} faces")
    print(f"Elevation min/max: {dem.payload['min_elevation']:.2f} m / {dem.payload['max_elevation']:.2f} m; Z scale: 1.0")
    return terrain


if __name__ == "__main__":
    import_terrain()
