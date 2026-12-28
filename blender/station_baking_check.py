"""Checks that a bake never keeps a piece whose lightmap layout has changed.

    /Applications/Blender.app/Contents/MacOS/Blender --background --python-exit-code 1 --python blender/station_baking_check.py

Two plain floors are "baked" with grey light. Then the station is built again with BAKE_CHUNKS=none, which keeps both pieces.
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bpy  # noqa: E402
import station_baking as S  # noqa: E402
import station_kit as K  # noqa: E402
from station_film import write_image  # noqa: E402

BOUNDS = [29870.0, 29890.0, 29910.0]


def grey_light(obj, path: Path, *rest, **settings):
    write_image(np.full((16, 16, 3), 0.5), path, quality=90)
    return S.image(path)


def build(folder: Path, chunks: str | None, shift: float = 0.0, baked_glb: str | None = None) -> str:
    """One build. shift moves every place in the lightmap, as when Blender packs the faces another way. Returns why it stopped, or ''."""
    for name, value in (("BAKE_CHUNKS", chunks), ("BAKED_GLB", baked_glb)):
        os.environ.pop(name, None)
        if value is not None:
            os.environ[name] = value
    bpy.ops.wm.read_factory_settings(use_empty=True)
    st = K.Station("check", "Check", BOUNDS[0], BOUNDS[-1])
    K.sweep(st, "floor", [(0.0, 0.0), (4.0, 0.0)], BOUNDS[0], BOUNDS[-1], K.material("check", (1, 1, 1), 0.5), (2.0, 3.0))
    K.sweep(st, "lamp", [(0.0, 3.0), (0.2, 3.0)], BOUNDS[0], BOUNDS[-1], K.material("check_lamp", (1, 1, 1), 0.5, emit=1.0), (0.1, 0.0), crisp=True)
    pack = S.lightmap_uv

    def moved(obj, *rest, **settings):
        pack(obj, *rest, **settings)
        layer = obj.data.uv_layers["lightmap"].data
        uv = np.empty(len(layer) * 2, np.float32)
        layer.foreach_get("uv", uv)
        layer.foreach_set("uv", uv * (1 - shift))

    S.lightmap_uv, S.bake_lighting = moved, grey_light
    try:
        S.bake_chunks(st, BOUNDS, folder, light_only=True, min_used=0.0)
    except AssertionError as stopped:
        return str(stopped) or "stopped"
    finally:
        S.lightmap_uv = pack
    return ""


def check() -> None:
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        assert build(folder, None) == ""
        assert build(folder, "none") == "", "the same layout is kept"
        assert "BAKED_GLB" in build(folder, "none", shift=0.1), "another layout must stop the build"
        assert "BAKED_GLB" in build(folder, "s29890_s29910", shift=0.1), "also when only the other piece is baked"
        assert build(folder, "none", shift=0.1, baked_glb="last.glb") == "", "BAKED_GLB supplies the layout"
        for note in folder.glob("*.shape"):  # as older builds wrote them: the mesh alone
            note.write_text(note.read_text().split()[0])
        assert "older" in build(folder, "none"), "an old note does not know the layout"
        for note in folder.glob("*.shape"):
            note.write_text("another mesh")
        assert "bake it too" in build(folder, "none"), "a changed shape needs a bake"
        assert build(folder, "none", baked_glb="last.glb") == "", "with BAKED_GLB lightmap_keep.py compares the shapes, at the export"
    print("station_baking_check passed")


check()
