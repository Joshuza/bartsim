"""The shared red train board (led_case.py) on its own, once for each platform number, as data/stations/led_case.glb.

pipeline/red_boards.py puts these in place of the plain boxes in the finished station models. Board n stands at x = 10 n,
its middle over z = 0, the height 0 where its clamps meet what is overhead.

    Blender --background --python blender/build_led_case.py"""
import sys
from pathlib import Path
from types import SimpleNamespace

import bpy

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "blender"))
import led_case  # noqa: E402
import station_kit as K  # noqa: E402

NUMBERS, APART = (1, 2, 3, 4), 10.0


def main() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    st = K.Station("led_case", "led case", 0.0, 50.0)
    st.root.location, st.root.rotation_euler = (0, 0, 0), (0, 0, 0)
    M = SimpleNamespace(led=K.material("led_red", (1.0, 0.08, 0.03), 0.5, emit=1.0))
    for n in NUMBERS:
        led_case.board(st, M, f"board_{n}", APART * n, 0.0, 0.0, n)
    bpy.context.view_layer.update()
    for o in bpy.context.scene.objects:
        o.select_set(o.type != "EMPTY")
    out = ROOT / "data" / "stations" / "led_case.glb"
    bpy.ops.export_scene.gltf(filepath=str(out), export_format="GLB", use_selection=True, export_yup=True, export_animations=False)
    print("wrote", out, out.stat().st_size)


main()
