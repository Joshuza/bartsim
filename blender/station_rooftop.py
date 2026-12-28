"""What lies on top of a station's flat canopy: weathered roofing in strips, a raised edge, drains, a pipe
and vents. From the camera beside the train the roofs were blank pale sheets.

  python3 blender/station_rooftop.py      draws the roofing picture (data/stations/rooftop/roof.jpg)
  covering(st, name, s, l, top)           from a station's builder, once its canopy is modelled

Sources:
  [AERIAL]  USGS NAIP Plus, public domain, as stored in data/red_line/ground/near_s35000.jpg, near_s38000.jpg and
            near_s41500.jpg: the roofs of both El Cerrito stations and Richmond are mid grey, blotched, not white.
  [PHOTO]   Commons "Daly City station from footbridge, March 2018": roofing in strips, dark where water stands.
  [GUESS]   the sizes and places of the edge, drains, pipe and vents.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PICTURE = ROOT / "data" / "stations" / "rooftop" / "roof.jpg"
TILE_M = 8.0  # the picture's side
CURB_W, CURB_H = 0.18, 0.10
CLEAR = 0.015  # over the builder's own roof face, so the two do not fight for the same place


def draw() -> None:
    import numpy as np
    import procedural_textures as P
    px, strips = 64, 8
    img = P.concrete((TILE_M, TILE_M), px, P.albedo((150, 149, 144), 0.17), 606, patch=0.16, holes=0, grain=0.04)
    n = img.shape[0]
    across = (np.arange(n) + 0.5) / n * strips
    tone = np.random.default_rng(606).normal(1.0, 0.07, strips)[np.floor(across).astype(int)]
    lap = 1 - 0.40 * np.exp(-((np.minimum(across % 1, 1 - across % 1) * TILE_M / strips * px) ** 2) / 2.0)
    ends = 1 - 0.30 * np.exp(-(((np.arange(n) + 0.5 - n * 0.37) / 1.4) ** 2))  # where one length of roofing meets the next
    wet = np.clip(P.noise(n, n, (0.7 * px, 1.1 * px), 607) - 0.4, 0, 1)
    P.save(img * (tone * lap)[:, None, None] * ends[None, :, None] * (1 - 0.45 * wet)[..., None], PICTURE)
    print(f"[rooftop] wrote {PICTURE}")


def _material(name: str, colour: tuple[float, float, float], rough: float, tex: Path | None = None):
    """One material however many canopies a station has."""
    import bpy
    import station_kit as K
    return bpy.data.materials.get(K.PREFIX + name) or K.material(name, colour, rough, tex=tex)


def covering(st, name: str, s: tuple[float, float], l: tuple[float, float], top: float, vents: int = 2) -> None:
    """Roofing over the rectangle s by l at height top, with what stands on it."""
    import station_kit as K
    (a, b), (l0, l1) = s, l
    mid, up = (l0 + l1) / 2, top + CLEAR
    roofing = _material("rooftop_felt", (1, 1, 1), 0.95, PICTURE)
    metal = _material("rooftop_metal", (0.34, 0.35, 0.35), 0.55)
    K.sweep(st, f"{name}_felt", [(l0, up), (l1, up)], a, b, roofing, (mid, top + 20.0), tile=(TILE_M, TILE_M))
    for k, (edge, d) in enumerate(((l0, 1), (l1, -1))):
        K.sweep(st, f"{name}_curb_{k}", [(edge, up), (edge, top + CURB_H), (edge + d * CURB_W, top + CURB_H), (edge + d * CURB_W, up)], a, b, metal,
                (edge + d * CURB_W / 2, top - 5.0), tile=(2.0, 1.0))
    for k, (x0, x1) in enumerate(((a, a + CURB_W), (b - CURB_W, b))):
        K.box(st, f"{name}_curb_end_{k}", (x0, x1), l, (up, top + CURB_H), metal, drop="z-")
    K.pipe(st, f"{name}_pipe", [(st.x(a + 2.0), mid + 0.9, top + 0.09), (st.x(b - 2.0), mid + 0.9, top + 0.09)], 0.04, metal)
    for k in range(vents):
        x = a + (b - a) * (k + 0.5) / vents
        K.box(st, f"{name}_vent_{k}", (x - 0.4, x + 0.4), (mid - 0.6, mid + 0.2), (up, top + 0.45), metal, drop="z-")
        K.box(st, f"{name}_vent_cap_{k}", (x - 0.52, x + 0.52), (mid - 0.72, mid + 0.32), (top + 0.45, top + 0.52), metal)
        K.cylinder(st, f"{name}_drain_{k}", x + 6.0, l0 + 0.8, (up, top + 0.05), 0.15, metal, 10, caps=True)


def bolder(st, extra: float = 0.012) -> None:
    """Thickens the station's lettering. Open Sans at its normal weight is too thin to read from the cab
    against a lit panel; BART's signs use a heavier Frutiger. The signs' own fonts (sign_lettering.py, files named
    by their weight) are heavy already and stay as they are. Call before the chunks are made."""
    for o in st.coll.objects:
        if o.type == "FONT" and "-w" not in Path(o.data.font.filepath).name:
            o.data.offset = extra * o.data.size


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    draw()
