"""Build San Francisco airport's airfield from the plan of pipeline/airfield.py: the ground, its paving, and the
runways' and taxiways' paint, as one file beside the far ground it takes the place of there.

Writes assets/sf/ground_red/airfield.glb and its models.d entry. Build the far ground again after the first time
(build_red_ground.py -- --part south, then --part millbrae), so that it leaves these cells out.

  /Applications/Blender.app/Contents/MacOS/Blender --background --python-exit-code 1 --python blender/build_airfield.py
"""
import sys
from pathlib import Path

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_red_ground as red  # noqa: E402
from fresh import require_fresh  # noqa: E402

PLAN = red.ROOT / "data" / "airfield"
GRASS_TILE_M = 1280.0
SEEN = (-18579.88, 0.0)  # with the far ground on either side of it, "south" and "millbrae": without it they have a hole


def main() -> None:
    if "--to" in sys.argv:  # a trial
        red.OUT = red.MODELS_D = Path(sys.argv[sys.argv.index("--to") + 1])
    require_fresh([PLAN / "plan.npz"], red.ROOT / "pipeline" / "airfield.py", "pipeline/airfield.py")
    bpy.ops.wm.read_factory_settings(use_empty=True)
    plan = np.load(PLAN / "plan.npz")
    # The names decide how the sim paints them: sim/src/config.js paintGain and groundDetail.js
    grass = red.material("red_ground_far_airfield", (1, 1, 1), PLAN / "grass.png", repeat=True)
    verge = red.material("red_ground_far_airfield_verge", (1, 1, 1), PLAN / "verge.png")
    paving = red.material("red_ground_near_street_airfield", (1, 1, 1), PLAN / "paving.png")
    white, yellow = red.material("street_paint_white", red.PAINT_WHITE), red.material("street_paint_yellow", red.PAINT_YELLOW)
    objects = [red.ground_object(f"airfield_{name}", plan[f"{name}_v"].astype(float), plan[f"{name}_f"], box, mat)
               for name, mat, box in (("ground", grass, np.array([0, 0, GRASS_TILE_M, GRASS_TILE_M])), ("verge", verge, plan["verge_box"]), ("paving", paving, plan["box"]),
                                      ("white", white, plan["box"]), ("yellow", yellow, plan["box"]))]
    triangles = sum(len(o.data.polygons) for o in objects)
    size = red.export(objects, "airfield", {"kind": "terrain", "route": "red", "name": "SFO's airfield", "s0": SEEN[0], "s1": SEEN[1]})
    red.log(f"airfield: {size:.2f} MB, {triangles:,} triangles")


if __name__ == "__main__":
    main()
