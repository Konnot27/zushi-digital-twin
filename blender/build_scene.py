"""Build the complete terrain-draped Zushi scene in one Blender invocation."""
import sys
from pathlib import Path

import bpy

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from geo_utils import DemGrid, ROOT  # noqa: E402
from import_city import clean_scene, import_layers, setup_scene  # noqa: E402
from import_terrain import import_terrain  # noqa: E402

OUTPUT_PATH = ROOT / "output" / "zushi_digital_twin.blend"


def build_scene(output_path=OUTPUT_PATH):
    dem = DemGrid.load()
    clean_scene()
    setup_scene()
    import_terrain(dem=dem)
    counts = import_layers(dem=dem)
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(output_path))
    print(f"Saved complete Zushi scene to {output_path}")
    return counts


if __name__ == "__main__":
    build_scene()
