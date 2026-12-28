"""Bakes the light of North Berkeley's ceiling alone and writes it as a model of its own.

The finished station holds many repairs made after its last whole bake, so the station is not baked again: this makes only the parts
north_berkeley_ceiling.py lays out in strips, with the whole station standing round them, and pipeline/graft_ceiling.py puts them into the
finished file. The light picture is laid out by hand from those strips: every beam is one clean rectangle.

  /Applications/Blender.app/Contents/MacOS/Blender --background --python blender/north_berkeley_ceiling_bake.py -- \\
      OUT_DIR [samples] [chunk number ...]
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_station_north_berkeley as B  # noqa: E402
import north_berkeley_ceiling as Ceiling  # noqa: E402

SIZE, PAD = 1024, 5  # pixels: the picture's side, and the room between two strips
GAIN = 1.45  # bake_chunks takes 1.25; these lamps hang lower and light the coffer more evenly
BAY_W, LAMP_BAY = 46.0, 1.35  # watts a bay, set by eye against the photos; how much more a bay with lens lamps gets


def lamps(st, L) -> None:
    """Lamps that follow the bays, in place of the builder's every 4.8 m, which left some bays bright and others dark."""
    import bpy
    import station_kit as K
    for o in list(bpy.data.objects):
        if o.type == "LIGHT" and any(tag in o.name for tag in ("_L_ceiling_", "_L_coffer_", "_L_fascia_")):
            bpy.data.objects.remove(o, do_unlink=True)
    beams = B.bays()
    for k, s in enumerate([beams[0] - B.BEAM_EVERY, *beams]):
        at = s + B.BEAM_EVERY / 2
        if not B.gap()[0] < at < B.gap()[1]:
            continue
        watts = BAY_W * (LAMP_BAY if (k - 1) % B.LAMPS_EVERY == 1 else 1.0)
        for j, l in enumerate((-1.95, -0.65, 0.65, 1.95)):
            K.bake_lamp(st, f"L_bay_{k}_{j}", "POINT", (st.x(at), L.mid + l, B.CEILING - 0.55), watts / 4, B.WHITE, shadow_soft_size=0.6)
    p0, p1 = B.plat()
    for k in range(int((p1 - p0 - 10.0) / B.Signs.BAND_EVERY) + 1):  # the name boards' lamps
        for side, edge, inward in (("r", L.right, 1), ("l", L.left, -1)):
            K.bake_lamp(st, f"L_band_{k}_{side}", "AREA", (st.x(p0 + 5.0 + k * B.Signs.BAND_EVERY), edge + inward * 0.35, B.Signs.LAMP_U[0] - 0.01), 12.0, B.WHITE, shape="RECTANGLE", size=1.4, size_y=0.12)


def pack(sizes: np.ndarray) -> tuple[np.ndarray, np.ndarray, float]:
    """Places rectangles (metres) on shelves in the square: each one's corner in pixels, whether it is turned, pixels a metre."""
    turned = sizes[:, 1] > sizes[:, 0]
    flat = np.where(turned[:, None], sizes[:, ::-1], sizes)
    order = np.argsort(-flat[:, 1], kind="stable")

    def place(k: float) -> np.ndarray | None:
        at, x, y, shelf = np.zeros_like(flat), PAD, PAD, 0.0
        for i in order:
            w, h = flat[i] * k
            if x + w + PAD > SIZE:
                x, y, shelf = PAD, y + shelf + PAD, 0.0
            if x + w + PAD > SIZE or y + h + PAD > SIZE:
                return None
            at[i], x, shelf = (x, y), x + w + PAD, max(shelf, h)
        return at

    low, high = 1.0, 400.0
    while high - low > 0.05:
        k = (low + high) / 2
        low, high = (k, high) if place(k) is not None else (low, k)
    return place(low), turned, low


def lay_out(obj) -> float:
    """The "lightmap" UVs of a joined piece from its strips. Returns pixels a metre."""
    mesh = obj.data
    n = len(mesh.loops)
    strip = np.empty(n * 3, np.float32)
    mesh.attributes[Ceiling.STRIP].data.foreach_get("vector", strip)
    strip = strip.reshape(-1, 3)
    ids, which = np.unique(np.round(strip[:, 2]).astype(int), return_inverse=True)
    low, high = np.full((len(ids), 2), np.inf), np.full((len(ids), 2), -np.inf)
    np.minimum.at(low, which, strip[:, :2])
    np.maximum.at(high, which, strip[:, :2])
    at, turned, k = pack(high - low)
    p = (strip[:, :2] - low[which]) * k
    p = np.where(turned[which][:, None], p[:, ::-1], p) + at[which]
    uv = mesh.uv_layers.get("lightmap") or mesh.uv_layers.new(name="lightmap")
    uv.data.foreach_set("uv", (p / SIZE).astype(np.float32).ravel())
    mesh.uv_layers.active = mesh.uv_layers["UVMap"]
    mesh.uv_layers["UVMap"].active_render = True
    return k


def run(out: Path, samples: int, only: list[int]) -> None:
    import bpy
    import station_kit as K
    import station_open as O
    bpy.ops.wm.read_factory_settings(use_empty=True)
    st = B.build()
    lamps(st, B.layout())
    K.realize(st)
    bounds = O.chunks_of(*B.gap())
    parts: dict[int, list] = {}
    for o in [o for o in st.coll.objects if o.type == "MESH"]:
        if o.get("crisp"):  # fixtures and signs do not light the bake; the lamps do
            o.visible_diffuse = o.visible_glossy = False
        elif Ceiling.STRIP in o.data.attributes and len(o.data.polygons):
            x = (min(v.co.x for v in o.data.vertices) + max(v.co.x for v in o.data.vertices)) / 2
            k = max(0, sum(x >= st.x(b) for b in bounds[1:-1]))
            parts.setdefault(k, []).append(o)
    K.follow_plan(st)
    K.follow_track(st)
    made = {k: K.join(objs, f"ceiling_{k}") for k, objs in sorted(parts.items())}
    for k in only or list(made):
        obj, tag = made[k], f"s{int(bounds[k]):05d}_s{int(bounds[k + 1]):05d}"
        B.log(f"{tag}: {len(obj.data.polygons)} faces, {100 / lay_out(obj):.1f} cm a pixel")
        K.bake_lighting(obj, out / f"light_{tag}.jpg", SIZE, samples, gain=GAIN, light_only=True, blur=1)
        K.lit_materials(obj, K.image(out / f"light_{tag}.jpg"), f"ceiling_{tag}", 1.0, light_only=True)
        obj.name = f"station_{st.key}_{tag}"
        B.log(K.export_glb([obj], out / f"ceiling_{k}.glb", 88))


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--") + 1:]
    run(Path(args[0]).resolve(), int(args[1]) if len(args) > 1 else 64, [int(a) for a in args[2:]])
