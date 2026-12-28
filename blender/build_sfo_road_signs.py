"""Build the blue signs and the tall light masts over the roads into San Francisco Airport. BART passes 100 to 200 m north of them.

    tools/lidar/.venv/bin/python pipeline/sfo_sign_faces.py
    /Applications/Blender.app/Contents/MacOS/Blender --background \
        --python blender/build_sfo_road_signs.py -- [--out FOLDER] [--faces FOLDER]

[PHOTO] is read from the two photos named in pipeline/sfo_sign_faces.py, whose cameras were matched to the model: the signs'
order, the spans, the lamp heads and the masts' heights. Each place was then moved onto the nearest free ground, or onto its
ramp's edge, in data/open_air/red_south/freeway.json, since the photos fix a far sign only to about 10 m. [ASSUMED] is a guess.

A sign has its own frame: s along the traffic from its middle, l to the traffic's left, u the height above sea level as
everywhere in the game. One picture holds the faces and the plain colours, so the whole file is one draw.
Writes assets/sf/open_air/sfo_road_signs.glb and its models.d entry.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_above_ground import Builder, material  # noqa: E402
from build_balboa_footbridge import bar  # noqa: E402
from build_freeway_signs import DEPTH, slab, truss, wall  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SF = ROOT / "assets" / "sf"
ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
S_RANGE = (-16400.0, -15300.0)  # the stretch of line the signs are drawn from
ROOM_M = 0.25  # the least space between a post or mast and a road at its own level

# Each sign: middle (x, y), the traffic's heading in degrees from east, l and foot of each post, u of the panels' foot, the
# panels from the left as (face, l of its left edge, tab or None), and whether the frame is a box truss or two plain bars.
SIGNS = (
    # Over the road in from US 101
    {"at": (3616, -13595), "heading": 14, "posts": ((1.0, 2.3), (-15.0, 2.3)), "u": 8.4, "box": True,
     "panels": (("hourly_wide", -1.0, "domestic"), ("arriving", -6.3, "domestic"), ("departing", -10.6, "domestic"))},
    # Beside the gore where the road to the garages leaves. In the photo it has a post in the gore; the map's roads leave no
    # room there, so here it reaches over from its right post
    {"at": (3719, -13590), "heading": 20, "posts": ((-4.55, 2.0),), "u": 7.7, "box": False, "reach": 5.4,
     "panels": (("domestic_terminals", 3.7, "domestic"), ("hourly_mcdonnell", 0.25, "international"))},
    # The long bridge over all the lanes before the terminal
    {"at": (3768, -13570), "heading": 18, "posts": ((14.0, 2.2), (-17.2, 2.2)), "u": 9.6, "box": True,
     "panels": (("hourly", 11.6, "domestic"), ("arriving", 5.9, "domestic"), ("departing", 0.4, "domestic"),
                ("mcdonnell", -8.4, None), ("hourly", -11.8, "international"))},
    # The low road to the lower level
    {"at": (3769, -13593), "heading": 20, "posts": ((4.6, 2.3), (-6.4, 2.3)), "u": 10.0, "box": False,
     "panels": (("buses", 2.6, None), ("blank", -0.6, None))},
    # The upper ramp by the garage
    {"at": (3742, -13627), "heading": 21, "posts": ((6.2, 14.6), (-7.0, 14.6)), "u": 21.0, "box": False,
     "panels": (("arriving", 5.6, "international"), ("departing", 0.9, "international"), ("hourly", -3.0, "international"))},
    # The upper ramp where it reaches the terminal
    {"at": (3830, -13600), "heading": 18, "posts": ((4.6, 15.4), (-5.6, 15.4)), "u": 21.8, "box": False,
     "panels": (("departing", 2.5, "international"), ("hourly_right", -1.4, "international"))},
)
BLANK_M = (2.2, 1.8)  # the blue panel with no words beside "Buses and Shuttles" [PHOTO]
MASTS = ((3614.2, -13611.2, 27.5), (3640.0, -13556.5, 30.0), (3715.0, -13562.0, 37.0), (3780.0, -13543.0, 38.0),
         (3900.0, -13576.0, 38.0))  # x, y and top [PHOTO]
MAST_FOOT, MAST_R = 1.8, (0.28, 0.15)  # u of the foot, a little in the ground; radius at the foot and the top
HEAD_R, LAMPS = 1.25, 6  # the ring of dome lamps round a mast's top: five or six show in the photos
POST_R, FRAME_R = 0.2, 0.09  # [ASSUMED] steel sizes
FOOT_W, FOOT_UP = 0.9, 0.5  # [ASSUMED] the concrete foot of a post that stands on the ground
ON_GROUND_U = 5.0  # a post whose foot is lower than this stands on the ground, the others on a ramp's edge


class Paint(Builder):
    """A Builder with one material: a colour is a spot in the picture, given in the material's place."""

    def __init__(self, mat: bpy.types.Material) -> None:
        super().__init__()
        self.paint = mat

    def face(self, idx: list[int], mat, uv: list[tuple[float, float]]) -> None:  # noqa: ANN001
        super().face(idx, self.paint, uv if mat is self.paint else [mat] * len(idx))


class Frame:
    """A sign's own places (s, l, u) to the game's x, y, z."""

    def __init__(self, at: tuple[float, float], heading: float) -> None:
        self.x, self.y = at
        self.c, self.s = math.cos(math.radians(heading)), math.sin(math.radians(heading))

    def at(self, points) -> np.ndarray:  # noqa: ANN001
        s, l, u = np.asarray(points, float).reshape(-1, 3).T
        return np.column_stack([self.x + s * self.c - l * self.s, self.y + s * self.s + l * self.c, u])


def post(b: Paint, frame: Frame, s: float, l: float, foot: float, top: float, plain: dict) -> None:
    bar(b, *frame.at([(s, l, foot), (s, l, top)]), POST_R, plain["steel"], 8)
    if foot < ON_GROUND_U:
        h = FOOT_W / 2
        slab(b, frame, s - h, s + h, l + h, l - h, foot - 0.5, foot + FOOT_UP, plain["concrete"])


def sign(b: Paint, spec: dict, faces: dict, plain: dict) -> None:
    frame, foot, steel = Frame(spec["at"], spec["heading"]), spec["u"], plain["steel"]
    size = {**{k: f["m"] for k, f in faces.items()}, "blank": BLANK_M}
    top = foot + max(size[key][1] for key, *_ in spec["panels"])
    ls = [l for l, _ in spec["posts"]]
    l0, l1 = (max(ls), min(ls)) if len(ls) == 2 else (spec["reach"], ls[0])
    for key, l, tab in spec["panels"]:
        w, h = size[key]
        uv = faces[key]["uv"] if key in faces else None
        wall(b, frame, 0, l, l - w, foot, foot + h, b.paint if uv else plain["blue"], corners(uv) if uv else None)
        wall(b, frame, 0.05, l - w, l, foot, foot + h, steel)  # its back
        if tab:
            t = faces[f"tab_{tab}"]
            wt, ht = t["m"]
            wall(b, frame, 0, l - (w - wt) / 2, l - (w + wt) / 2, foot + h, foot + h + ht, b.paint, corners(t["uv"]))
            wall(b, frame, 0.05, l - (w + wt) / 2, l - (w - wt) / 2, foot + h, foot + h + ht, steel)
    if spec["box"]:
        truss(b, frame, 0, l0, l1, foot - 0.15, top + 0.1, steel)
        slab(b, frame, -0.7, 0, l0, l1, foot - 0.2, foot - 0.08, steel)  # the walk under the panels
        for l, u in spec["posts"]:
            for s in (0.15, DEPTH):
                post(b, frame, s, l, u, top, plain)
    else:
        for u in (foot - 0.12, top):
            bar(b, *frame.at([(0.2, l0, u), (0.2, l1, u)]), FRAME_R, steel)
        for l, u in spec["posts"]:
            post(b, frame, 0.3, l, u, top + 0.1, plain)


def corners(uv: list[float]) -> list[tuple[float, float]]:
    x0, y0, x1, y1 = uv
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def turned(b: Paint, x: float, y: float, rings: list[tuple[float, float]], sides: int, colour) -> None:  # noqa: ANN001
    """A round thing about an upright line: its rings as (radius, height), from the bottom up."""
    a = np.arange(sides) * 2 * math.pi / sides
    first = b.add_verts(np.vstack([np.column_stack([x + r * np.cos(a), y + r * np.sin(a), np.full(sides, z)]) for r, z in rings]))
    for k in range(len(rings) - 1):
        for i in range(sides):
            j, n = (i + 1) % sides, first + k * sides
            b.face([n + i, n + j, n + j + sides, n + i + sides], colour, None)
    last = first + (len(rings) - 1) * sides
    b.face([last + i for i in range(sides)], colour, None)
    b.face([first + i for i in reversed(range(sides))], colour, None)


def mast(b: Paint, x: float, y: float, top: float, plain: dict) -> None:
    """A tapering pole with a ring of dome lamps under a flat cap."""
    turned(b, x, y, [(MAST_R[0], MAST_FOOT), (MAST_R[1], top - 0.9)], 8, plain["steel"])
    turned(b, x, y, [(0.75, top - 0.35), (0.65, top - 0.1), (0.3, top)], 8, plain["lamp"])
    turned(b, x, y, [(0.3, top - 0.95), (0.3, top - 0.35)], 6, plain["steel"])
    for k in range(LAMPS):
        a = 2 * math.pi * (k + 0.5) / LAMPS
        lx, ly = x + HEAD_R * math.cos(a), y + HEAD_R * math.sin(a)
        turned(b, lx, ly, [(0.42, top - 1.3), (0.36, top - 0.95), (0.13, top - 0.72)], 6, plain["lamp"])
        bar(b, np.array([x, y, top - 0.75]), np.array([lx, ly, top - 0.75]), 0.05, plain["steel"], 3)


def roads() -> list[tuple[np.ndarray, float]]:
    """Every carriageway near the signs: its points (x, y, z) and half its width."""
    out = []
    for stretch in ("red_south", "red_millbrae"):
        for way in json.loads((ROOT / "data" / "open_air" / stretch / "freeway.json").read_text())["carriageways"]:
            p = np.array([q[:3] for q in way["points"]], float)
            if ((p[:, 0] > 3500) & (p[:, 0] < 4000) & (p[:, 1] > -13760) & (p[:, 1] < -13400)).any():
                out.append((p, way["width"] / 2))
    return out


def room(ways: list, x: float, y: float, low: float, high: float) -> float:
    """From (x, y) to the nearest edge of a road whose surface passes between two heights."""
    best = np.inf
    for p, half in ways:
        a, d = p[:-1], np.diff(p, axis=0)
        t = np.clip(((x - a[:, 0]) * d[:, 0] + (y - a[:, 1]) * d[:, 1]) / np.maximum((d[:, :2] ** 2).sum(1), 1e-9), 0, 1)
        q = a + t[:, None] * d
        hit = (q[:, 2] > low) & (q[:, 2] < high)
        if hit.any():
            best = min(best, np.hypot(q[hit, 0] - x, q[hit, 1] - y).min() - half)
    return best


def check(faces: dict) -> None:
    """Every panel has a face and hangs within its frame, no post or mast stands on a road, and every sign is high enough."""
    ways = roads()
    for x, y, top in MASTS:
        assert room(ways, x, y, 0, top) > MAST_R[0] + ROOM_M, f"the mast at {x}, {y} stands on a road: {room(ways, x, y, 0, top):.2f}"
    for spec in SIGNS:
        frame, ls = Frame(spec["at"], spec["heading"]), [l for l, _ in spec["posts"]]
        l0, l1 = (max(ls), min(ls)) if len(ls) == 2 else (spec["reach"], ls[0])
        edge = l0
        for key, l, tab in spec["panels"]:
            w, h = faces[key]["m"] if key in faces else BLANK_M
            assert l <= edge + 1e-6 and l - w >= l1 - 1e-6, f"{key} at {spec['at']} is out of its frame or over its neighbour"
            assert tab is None or f"tab_{tab}" in faces, tab
            edge = l - w
        for l, foot in spec["posts"]:
            for s in ((0.15, DEPTH) if spec["box"] else (0.3,)):
                x, y, _ = frame.at([(s, l, 0)])[0]
                gap = room(ways, x, y, foot - 1, spec["u"] + 3)
                assert gap > POST_R + (ROOM_M if foot < ON_GROUND_U else 0), f"a post of the sign at {spec['at']}, l {l}, stands on a road: {gap:.2f}"
        for l in np.linspace(l0, l1, 9):  # 4.9 m, the least height over a road in California (Highway Design Manual 309.2)
            x, y, _ = frame.at([(0, l, 0)])[0]
            assert room(ways, x, y, spec["u"] - 4.9, spec["u"] + 2.6) > 0, f"the sign at {spec['at']} is too low over the road at l {l:.1f}"


def main() -> None:
    out = Path(ARGS[ARGS.index("--out") + 1]).resolve() if "--out" in ARGS else None
    tex = Path(ARGS[ARGS.index("--faces") + 1]).resolve() if "--faces" in ARGS else ROOT / "data" / "open_air" / "tex"
    sheet = json.loads((tex / "sfo_signs.json").read_text())
    check(sheet["faces"])
    bpy.ops.wm.read_factory_settings(use_empty=True)
    b = Paint(material("sfo_road_sign", image=tex / "sfo_signs.png", rough=0.55))
    for spec in SIGNS:
        sign(b, spec, sheet["faces"], sheet["plain"])
    for x, y, top in MASTS:
        mast(b, x, y, top, sheet["plain"])
    obj = b.to_object("sfo_road_signs")
    obj["s0"], obj["s1"] = S_RANGE
    obj.select_set(True)
    glb = (out or SF / "open_air") / "sfo_road_signs.glb"
    bpy.ops.export_scene.gltf(filepath=str(glb), export_format="GLB", use_selection=True, export_yup=True, export_extras=True,
                              export_image_format="AUTO", export_animations=False)
    entry = (out or SF / "models.d") / "open_air_sfo_road_signs.json"
    entry.write_text(json.dumps({"url": f"sf/open_air/{glb.name}", "kind": "above_ground", "route": "red",
                                 "name": "Blue road signs and light masts at San Francisco Airport",
                                 "s0": S_RANGE[0], "s1": S_RANGE[1]}, indent=1) + "\n")
    print(f"wrote {glb} ({len(SIGNS)} signs, {len(MASTS)} masts, {sum(len(p.vertices) - 2 for p in obj.data.polygons)} triangles)")


if __name__ == "__main__":
    main()
