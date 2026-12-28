"""The entrance tower at Richmond station: four walls under one sloping roof, red with a white head that carries the word BART.
It stands in the street right of the northbound track, where the way down to the passage under the tracks begins.

  [LIDAR]   USGS 3DEP point cloud of 2017 to 2018 (public domain), in half-metre cells: the four corners, and the roof falling from
            9.4 m over the rail on the track's side to about 7 m on the far side.
  [CABCAM]  BART's 2025 Cab Cam northbound, 448.4 to 449.2 s: the red and the white and the height where they meet, the joints between
            the red panels, the place and width of the sign on the white, and the wall nearest the track leaning out a little toward its foot.
  [ASSUMED] the word is only on the wall the film shows; the walls go on below the ground to the passage's floor.

Imported by build_station_richmond.py. Places are (s, l, u): s along the track, l left of it, u over the rail. Plain Python draws the
sign's picture and runs the checks:  python3 blender/richmond_pylon.py
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

MARK = Path(__file__).resolve().parent.parent / "data" / "stations" / "richmond" / "tex_proc" / "bart_words.jpg"
# [LIDAR] the corners going round: nearest the track and south, then the film's wall to the far south corner, far north, near north
CORNERS = np.array([(41875.0, -12.6), (41872.6, -15.5), (41875.4, -17.8), (41877.8, -14.9)])
TOP = (9.5, 7.2, 7.1, 9.4)  # [LIDAR][CABCAM]
LEAN = (0.7, 0.3, 0.3, 0.7)  # [CABCAM] how far each corner's foot stands out toward the track
FOOT, MEET = -6.3, 5.9  # the passage's floor [LIDAR]; where the red and the white meet [CABCAM]
JOINT, JOINT_HIGH = 1.57, 0.03  # [CABCAM] from one joint between the red panels to the next; [ASSUMED] its width
RED, WHITE, GROOVE = (0.58, 0.035, 0.065), (0.80, 0.81, 0.82), (0.22, 0.012, 0.022)  # [CABCAM] (225, 72, 88) and (235, 240, 245) in the sun
PICTURE = (1.9, 1.2)  # metres the sign's picture covers, its ground the wall's white
MARK_WIDE, MARK_FROM, MARK_U = 1.7, 0.4, 6.5  # [CABCAM] the sign, from the wall's edge and over the rail
FONT = Path(__file__).resolve().parent.parent / "data" / "fonts" / "OpenSans-w700-100.ttf"
OFF = 0.008  # the joints and the mark stand this far off the wall
BLACK = (16, 17, 19)  # the letters

Quad = tuple[str, np.ndarray, bool]  # the material's name, four corners seen from outside (lower left first), whether it carries the picture


def foot(k: int) -> np.ndarray:
    near = CORNERS[0] - CORNERS[1]
    return CORNERS[k] + near / np.linalg.norm(near) * LEAN[k]


def on_edge(k: int, u: float) -> np.ndarray:
    """The place of corner k's edge at height u."""
    share = (u - FOOT) / (TOP[k] - FOOT)
    return np.array([*(foot(k) * (1 - share) + CORNERS[k] * share), u])


def quads() -> list[Quad]:
    out: list[Quad] = []
    for k in range(4):
        a, b = (k + 1) % 4, k  # seen from outside, the corners follow one another from right to left
        out.append(("pylon_red", np.array([on_edge(a, FOOT), on_edge(b, FOOT), on_edge(b, MEET), on_edge(a, MEET)]), False))
        out.append(("pylon_white", np.array([on_edge(a, MEET), on_edge(b, MEET), on_edge(b, TOP[b]), on_edge(a, TOP[a])]), False))
        along = on_edge(b, MEET) - on_edge(a, MEET)
        outward = np.array([along[1], -along[0], 0]) / np.linalg.norm(along)
        outward *= np.sign(outward[:2] @ (CORNERS[[a, b]].mean(0) - CORNERS.mean(0)))
        for u in np.arange(MEET - JOINT, -3.0, -JOINT):
            low, high = u - JOINT_HIGH / 2, u + JOINT_HIGH / 2
            out.append(("pylon_groove", np.array([on_edge(a, low), on_edge(b, low), on_edge(b, high), on_edge(a, high)]) + outward * OFF, False))
        if k == 0:  # the wall the film shows; its left edge, seen from outside, is the one nearest the track
            side = along / np.linalg.norm(along)
            if np.linalg.norm(on_edge(a, MEET)[:2] - CORNERS[0]) > 1:
                start, side = on_edge(b, MEET), -side
            else:
                start = on_edge(a, MEET)
            low = start + side * (MARK_FROM - (PICTURE[0] - MARK_WIDE) / 2) + outward * OFF
            low[2] = MARK_U
            up = np.array([0, 0, PICTURE[1]])
            out.append(("pylon_mark", np.array([low, low + side * PICTURE[0], low + side * PICTURE[0] + up, low + up]), True))
    out.append(("pylon_white", np.array([[*CORNERS[k], TOP[k]] for k in (0, 1, 2, 3)]), False))
    return [(name, facing_out(q, name), mark) for name, q, mark in out]


def normal(quad: np.ndarray) -> np.ndarray:
    """The way a quad faces in the station's frame, where s, l and u make a right hand."""
    n = np.cross(quad[1] - quad[0], quad[3] - quad[0])
    return n / np.linalg.norm(n)


def facing_out(quad: np.ndarray, name: str) -> np.ndarray:
    middle = np.array([*CORNERS.mean(0), 2.0])
    if normal(quad) @ (quad.mean(0) - middle) > 0:
        return quad
    assert name != "pylon_mark", "the mark would read backwards"
    return quad[::-1]


def draw_mark(px: int = 360) -> None:
    """BART in plain letters on the wall's own white. The real wall carries BART's logo, which the game leaves out."""
    from PIL import Image, ImageDraw, ImageFont
    import procedural_textures as P
    fine = px * 3
    w, h = round(PICTURE[0] * fine), round(PICTURE[1] * fine)
    ink = Image.new("L", (w, h))
    font = ImageFont.truetype(str(FONT), 1000)
    left, _, right, _ = font.getbbox("BART")
    font = ImageFont.truetype(str(FONT), round(1000 * MARK_WIDE * fine / (right - left)))
    left, top, right, low = font.getbbox("BART")
    ImageDraw.Draw(ink).text(((w - left - right) / 2, (h - top - low) / 2), "BART", 255, font)
    part = np.asarray(ink.resize((w // 3, h // 3), Image.LANCZOS))[..., None] / 255
    MARK.parent.mkdir(parents=True, exist_ok=True)
    P.save(np.array(WHITE) * (1 - part) + P.linear(np.array(BLACK, float)) * part, MARK)


def add_quads(st, tag: str, made: list[Quad], looks: dict) -> None:
    """Faces like those of quads() as objects of the station's model."""
    import bmesh
    import station_kit as K
    for k, (name, quad, mark) in enumerate(made):
        bm = bmesh.new()
        uvs = bm.loops.layers.uv.new("UVMap")
        face = bm.faces.new([bm.verts.new((st.x(s), l, u)) for s, l, u in quad])
        for loop, corner in zip(face.loops, ((0, 0), (1, 0), (1, 1), (0, 1))):
            loop[uvs].uv = corner if mark else (0, 0)
        K.mesh_object(st, f"{tag}_{k}", bm, [looks[name]], crisp=True)


def build(st) -> None:
    """The tower in the station's model."""
    import station_kit as K
    add_quads(st, "pylon", quads(), {
        "pylon_red": K.material("ri_pylon_red", RED, 0.5), "pylon_white": K.material("ri_pylon_white", WHITE, 0.5),
        "pylon_groove": K.material("ri_pylon_groove", GROOVE, 0.7), "pylon_mark": K.material("ri_pylon_mark", (1, 1, 1), 0.5, tex=MARK)})


def check() -> None:
    made = quads()
    walls = [q for name, q, _ in made if name in ("pylon_red", "pylon_white")]
    assert len(walls) == 9
    middle = np.array([*CORNERS.mean(0), 2.0])
    assert all(normal(q) @ (q.mean(0) - middle) > 0 for _, q, _ in made), "every face looks out"
    assert all(q[:, 1].max() < -11.0 for _, q, _ in made), "clear of the track and its fence"
    mark = next(q for _, q, m in made if m)
    assert mark[2:, 2].max() < min(TOP[0], TOP[0] + (TOP[1] - TOP[0]) * (MARK_FROM + PICTURE[0]) / np.linalg.norm(CORNERS[0] - CORNERS[1])), "the mark fits under the slope"
    assert normal(mark)[0] < 0 and mark[0, 2] > MEET, "the mark looks south, at a train coming in, and lies on the white"
    sides = np.linalg.norm(np.roll(CORNERS, -1, 0) - CORNERS, axis=1)
    print(f"richmond_pylon: {len(made)} faces, walls {sides.round(2).tolist()} m, mark from u {mark[0, 2]:.2f} to {mark[2, 2]:.2f}; checks passed")


if __name__ == "__main__":
    check()
    draw_mark()
