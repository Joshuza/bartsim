"""Build the green guide signs over the freeways beside the Red Line, two billboards on poles,
and the picture faces of two boards that stand on roofs.

    tools/lidar/.venv/bin/python pipeline/freeway_sign_faces.py
    /Applications/Blender.app/Contents/MacOS/Blender --background \
        --python blender/build_freeway_signs.py -- [--out FOLDER]

A sign bridge is a steel box truss on a post at each end; a cantilever has one post and reaches over the lanes from it.
Its panels hang on the face toward the traffic, plain steel covers the rest of that face, and a walk with a railing runs
along the foot of the panels ([CABCAM] BART's Cab Cam northbound, video yYVpPqd66FA at 318.3 s). The panels' faces and
sizes come from pipeline/freeway_sign_faces.py. A sign over a freeway that crosses the line slantwise is drawn in its
own frame, turned from the line's (turn()). Each sign is its own piece, shown only near it.

[LIDAR] sizes are read from the half-metre grids of USGS 3DEP lidar (data/open_air/west_oakland/lidar_s20000.npz,
red_north/lidar_s23500.npz and red_north/lidar_s39000.npz), the ground's heights too; [ASSUMED] is a guess. Places are (s, l, u) as build_balboa_footbridge.py:
metres along the line, left of our track and over its rail. Writes assets/sf/open_air/freeway_signs_red_north.glb and
freeway_signs_red_south.glb and their models.d entries.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_above_ground import Builder, material  # noqa: E402
from build_balboa_footbridge import Line, bar  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SF = ROOT / "assets" / "sf"
FACES = ROOT / "data" / "open_air" / "tex" / "freeway_signs"
ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []

# Each sign: s of the panels' face; l of each post with the ground's u there [LIDAR]; u of the panels' foot and top; the
# panels from the track side, each a face's key and l of its edge nearer the track; and for a slanting sign, turn, the
# degrees its frame is turned from the line's about (s, 0).
BRIDGES = (
    # The ramp to I-880 south by West Oakland, left of the line and lower than it: its two posts and its top [LIDAR
    # lidar_s20000.npz], its foot by the panels' height [CABCAM 269.75 s]
    {"s": 20400.0, "posts": ((30.8, -8.2), (11.4, -8.2)), "u": (-2.35, 0.7),
     "panels": (("i880s_south", 30.2), ("i880s_sanjose", 21.1))},
    # I-980 north by 27th Street: the panels' top [LIDAR], their foot 10 ft lower [CABCAM]; each panel's place measured
    # along the bridge in the frame at 318.3 s [CABCAM]
    {"s": 23981.5, "posts": ((-4.6, 0.6), (-32.8, 0.3)), "u": (6.05, 9.1),
     "panels": (("i980n_24", -8.8), ("i980n_mlk", -16.6), ("i980n_580", -23.4))},
    # The connector to I-580 as it climbs away from the line: the same build [LIDAR], 2.6 m lower panels; each panel over
    # its lanes, the posts in the median and past the outer shoulder
    {"s": 24219.0, "posts": ((-23.4, 1.5), (-41.3, 2.0)), "u": (8.26, 10.7),
     "panels": (("c580_west", -25.3), ("c580_east", -32.0))},
    # I-80 east on its bridge over the line south of El Cerrito del Norte: a cantilever over the two exit lanes, its post
    # on the bridge's right edge [CABCAM 435.2 to 435.5 s]. The panels' top runs from (39133.0, -10.5) to (39142.0, -2.5)
    # at 16.4 to 16.8 m and their walk stands at 13.8 to 14.1 m [LIDAR lidar_s39000.npz]; the deck is 6.5 m up
    {"s": 39144.8, "turn": -48.4, "posts": ((-16.4, 6.5),), "u": (13.9, 16.6),
     "panels": (("i80e_sanpablo", -3.8), ("i80e_macdonald", -10.0))},
    # I-980 west, left of the line, facing the traffic toward us, so turned half round. At s 24125 the half of the truss
    # nearest the line is plain steel [LIDAR]; which words hang where is ASSUMED from the lanes under them
    {"s": 24125.9, "turn": 180.0, "posts": ((-33.0, -0.7), (-53.5, -0.7)), "u": (5.15, 7.8),
     "panels": (("i980w_18th", -38.2), ("i980w_27th", -45.8))},
    # The next one toward downtown: one panel over the exit lane [CABCAM], its walk and top [LIDAR],
    # on one post ASSUMED at its outer end, as the other end hangs over a lane
    {"s": 23937.0, "turn": 180.0, "posts": ((-41.5, -1.1),), "u": (6.1, 8.65),
     "panels": (("i980w_18th_exit", -31.8),)},
    # SR-24 east past MacArthur: a panel balanced on one post between the freeway and the exit lanes, and an arm over those
    # lanes from a post past their shoulder [LIDAR]; where the two panels hang on the arm is ASSUMED
    {"s": 25684.4, "posts": ((-36.2, 3.2),), "u": (9.15, 11.7), "panels": (("sr24e_claremont", -33.0),)},
    {"s": 25685.5, "posts": ((-60.0, 3.5),), "u": (9.5, 12.1), "panels": (("sr24e_mlk", -48.2), ("sr24e_51st", -54.2))},
    # Over the ramp down to I-980 west, on the bridge: top, walk and deck [LIDAR lidar_s24000.npz]; a stretch of plain steel
    # by the track side post, then the two panels [CABCAM southbound, 75uZBphGvhE at 118.6 s]. Northbound trains see its back
    {"s": 24311.4, "turn": 180.0, "posts": ((-37.1, 7.45), (-51.7, 7.4)), "u": (13.35, 15.95),
     "panels": (("i980w_oakland", -39.6), ("i980w_grand", -45.7))},
)
# The billboards on poles by West Oakland, an advert on each side: s where the board's plane, turned by turn, meets our
# track; l of the edge nearer the left; u of the foot; the pole's l and the ground's u there.
BOARDS = (
    # Right of the track by the blue grey block: its place, length, turn and top [LIDAR lidar_s20000.npz], its height by
    # the length [CABCAM southbound, 168.8 s], its single pole's place ASSUMED at the middle
    {"s": 20225.3, "turn": 18.3, "face": "advert_dark", "l": -12.6, "u": 12.7, "pole": (-21.6, -8.5)},
    # Behind I-880, on a pole at the end nearer the track. It is not in the lidar, so its place is measured from bearings in
    # both Cab Cams with three tower blocks as fixed points, good to about 20 m: s 20558, l 125, and moved from there onto the open ground beside it
    {"s": 20576.0, "face": "advert_blue", "l": 135.0, "u": 13.3, "pole": (120.0, -6.4)},
)
# The faces of the two boards on roofs: s near them; the face; x and y of its foot's left and right corners as a reader sees
# it, and the foot's z. The boards themselves are in untextured models (_billboard_shop in landmarks_east_streets.py, billboard
# in district_west_oakland.py), whose plain faces these hang OUT_M in front of; the corners are those models' own.
WALL_BOARDS = (
    {"face": "advert_west_oakland", "left": (12109.369, 7639.805), "right": (12106.304, 7628.887), "foot": 10.21},
    {"face": "advert_jefferson", "left": (13659.291, 7007.544), "right": (13653.241, 6995.030), "foot": 11.40},
)
OUT_M = 0.12
BOARD_T, POLE_R = 1.3, 0.6  # [ASSUMED] a board's thickness, and its pole
# On a single post in the median of I-280 by Daly City, for the traffic toward us. It is not in the lidar: the Cab Cam
# southbound (75uZBphGvhE at 327.7 s) shows it at the median between the two carriageways. The film (Tunnel Vision, 800 to
# 803 s) shows a second panel on the same post, back to back with it, for the traffic our way. How the sign grows from frame to
# frame puts it at s -3450, good to about 15 m, and its foot 4 m over our rail
SOUTH = ({"s": -3450.0, "turn": 180.0, "plain": True, "posts": ((-42.5, -2.0),), "u": (3.8, 6.24), "panels": (("i280s_eastmoor", -39.3),),
          "behind": (("i280n_19th", -45.7),)},)
MODELS = {"red_north": (BRIDGES, BOARDS, "Guide signs over the freeways beside the Red Line, north"),
          "red_south": (SOUTH, (), "Guide sign beside I-280 by Daly City")}
BEHIND_M = 0.5  # [ASSUMED] between two panels back to back on one post
DEPTH = 1.5  # [LIDAR] the truss from its face to its back
WALK_W, BRACKET_STEP, BRACKET_DROP = 0.9, 1.5, 0.9  # [ASSUMED] the walk's width, and its brackets' spacing and fall
POST_R, CHORD_R, WEB_R, BRACKET_R = 0.3, 0.09, 0.05, 0.04  # [ASSUMED] steel sizes
PANEL_STEP = 2.4  # [ASSUMED] the truss's panels
FOOT_W, FOOT_UP = 1.0, 0.8  # [ASSUMED] the concrete foot under each post, and how far it stands out of the ground
CLEAR_M = 1.68 + 0.5  # half a car's width and room to spare: nothing stands nearer our track
SQUARE = [(0, 0), (1, 0), (1, 1), (0, 1)]


def turn(spec: dict, s: float, l: float) -> tuple[float, float]:
    """(s, l) in a sign's own frame to the line's: turned by spec["turn"] degrees about (spec["s"], 0)."""
    a = np.radians(spec.get("turn", 0.0))
    return spec["s"] + (s - spec["s"]) * np.cos(a) - l * np.sin(a), (s - spec["s"]) * np.sin(a) + l * np.cos(a)


class Frame:
    """The line's at() in a sign's own frame."""

    def __init__(self, track: Line, spec: dict) -> None:
        self.track, self.spec = track, spec

    def at(self, points: list[tuple[float, float, float]]) -> list:
        return self.track.at([(*turn(self.spec, s, l), u) for s, l, u in points])


def span(spec: dict, faces: dict) -> tuple[float, float]:
    """l of the truss's ends: its two posts, or with one post just past the panels' outer edges, and the post if it is outside them."""
    if len(spec["posts"]) == 2:
        return spec["posts"][0][0], spec["posts"][1][0]
    at = spec["posts"][0][0]
    edges = [e for key, l in spec["panels"] for e in (l, l - faces[key]["m"][0])]
    lo, hi = min(at, min(edges) - 0.3), max(at, max(edges) + 0.3)
    return (lo, hi) if at == lo else (hi, lo)


def wall(b: Builder, track: Line | Frame, s: float, l0: float, l1: float, u0: float, u1: float, mat, uv=SQUARE) -> None:
    """An upright rectangle across the line at s. With l0 > l1 it faces back down the line (toward lower s), toward
    traffic driving the way our train goes; with l0 < l1 it faces ahead."""
    first = b.add_verts(track.at([(s, l0, u0), (s, l1, u0), (s, l1, u1), (s, l0, u1)]))
    b.face([first, first + 1, first + 2, first + 3], mat, uv)


def slab(b: Builder, track: Line | Frame, s0: float, s1: float, l0: float, l1: float, u0: float, u1: float, mat) -> None:
    """A box between two s (s0 < s1), two l and two u, all six sides facing out."""
    l0, l1 = max(l0, l1), min(l0, l1)  # so the four corners run anticlockwise seen from above
    first = b.add_verts(track.at([(s, l, u) for u in (u0, u1) for s, l in ((s0, l0), (s0, l1), (s1, l1), (s1, l0))]))
    for ring in ([3, 2, 1, 0], [4, 5, 6, 7], *([k, (k + 1) % 4, 4 + (k + 1) % 4, 4 + k] for k in range(4))):
        b.face([first + i for i in ring], mat, SQUARE)


def truss(b: Builder, track: Line | Frame, s: float, l0: float, l1: float, u0: float, u1: float, steel) -> None:
    """Four chords, and a web of verticals and diagonals on the back, top and bottom of the box."""
    lo, hi = u0 + 0.15, u1 - 0.1
    for f in (0.15, DEPTH):
        for z in (lo, hi):
            bar(b, *track.at([(s + f, l0, z), (s + f, l1, z)]), CHORD_R, steel)
    ls = np.linspace(l0, l1, max(2, round(abs(l1 - l0) / PANEL_STEP) + 1))
    for k, l in enumerate(ls):
        bar(b, *track.at([(s + DEPTH, l, lo), (s + DEPTH, l, hi)]), WEB_R, steel)
        if k == 0:
            continue
        z0, z1 = (lo, hi) if k % 2 else (hi, lo)
        f0, f1 = (0.15, DEPTH) if k % 2 else (DEPTH, 0.15)
        bar(b, *track.at([(s + DEPTH, ls[k - 1], z0), (s + DEPTH, l, z1)]), WEB_R, steel)  # the back
        for z in (lo, hi):  # the top and the bottom
            bar(b, *track.at([(s + f0, ls[k - 1], z), (s + f1, l, z)]), WEB_R, steel)


def walk(b: Builder, track: Line | Frame, s: float, l0: float, l1: float, u: float, steel) -> None:
    """The grating along the foot of the panels, on slanting brackets from the truss: the dark strip with slanted
    strokes under the panels in the Cab Cam [CABCAM]. Nothing on it stands in front of the words."""
    slab(b, track, s - WALK_W, s, l0, l1, u - 0.13, u - 0.05, steel)
    edge = s - WALK_W + 0.05
    for l in np.linspace(l0, l1, max(2, round(abs(l1 - l0) / BRACKET_STEP) + 1)):
        bar(b, *track.at([(s + 0.15, l, u - BRACKET_DROP), (edge, l, u - 0.13)]), BRACKET_R, steel)
    bar(b, *track.at([(edge, l0, u - 0.05), (edge, l1, u - 0.05)]), BRACKET_R, steel)  # the toe along its edge


def post(b: Builder, track: Line | Frame, s: float, l: float, ground: float, top: float, steel, concrete) -> None:
    """A round steel post on a concrete foot."""
    h = FOOT_W / 2
    slab(b, track, s - h, s + h, l + h, l - h, ground - 0.3, ground + FOOT_UP, concrete)
    bar(b, *track.at([(s, l, ground + FOOT_UP), (s, l, top)]), POST_R, steel, 12)


def panel_uv(face: dict) -> list[tuple[float, float]]:
    """Where a face lies in the picture, corner by corner as wall() goes round."""
    x0, y0, x1, y1 = face["uv"]
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def bridge(b: Builder, track: Line, spec: dict, faces: dict, face_mat, steel, concrete) -> None:
    frame = Frame(track, spec)
    s, (u0, u1) = spec["s"], spec["u"]
    la, lb = span(spec, faces)
    for key, l in spec["panels"]:
        w, h = faces[key]["m"]
        wall(b, frame, s, l, l - w, u1 - h, u1, face_mat, panel_uv(faces[key]))
    wall(b, frame, s + 0.08, max(la, lb), min(la, lb), u0, u1, steel)  # plain steel over the rest of the face, and its back
    wall(b, frame, s + 0.1, min(la, lb), max(la, lb), u0, u1, face_mat, panel_uv(faces["back"]))
    if spec.get("plain"):
        for l, ground in spec["posts"]:
            slab(b, frame, s + 0.12, s + 0.42, l + 0.15, l - 0.15, ground - 0.3, u1 - 0.2, steel)
        for key, l in spec.get("behind", ()):  # turned the other way: l is the edge on its reader's left
            w, h = faces[key]["m"]
            wall(b, frame, s + BEHIND_M, l, l + w, u1 - h, u1, face_mat, panel_uv(faces[key]))
            wall(b, frame, s + BEHIND_M - 0.02, l + w, l, u1 - h, u1, face_mat, panel_uv(faces["back"]))
        return
    truss(b, frame, s, la, lb, u0, u1, steel)
    walk(b, frame, s, la, lb, u0, steel)
    for l, ground in spec["posts"]:
        post(b, frame, s + DEPTH / 2, l, ground, u1 + 0.1, steel, concrete)


def billboard(b: Builder, track: Line, spec: dict, faces: dict, face_mat, steel) -> None:
    """A two-sided advert on one pole, a walk along its foot on both sides."""
    frame, s, l, u = Frame(track, spec), spec["s"], spec["l"], spec["u"]
    (w, h), (x0, y0, x1, y1) = faces[spec["face"]]["m"], faces[spec["face"]]["uv"]
    half, uv = BOARD_T / 2, [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    slab(b, frame, s - half, s + half, l, l - w, u, u + h, steel)
    wall(b, frame, s - half - 0.04, l - 0.15, l - w + 0.15, u + 0.15, u + h - 0.15, face_mat, uv)
    wall(b, frame, s + half + 0.04, l - w + 0.15, l - 0.15, u + 0.15, u + h - 0.15, face_mat, uv)
    slab(b, frame, s - half - WALK_W, s + half + WALK_W, l, l - w, u - 0.2, u - 0.08, steel)
    at, ground = spec["pole"]
    bar(b, *frame.at([(s, at, ground - 0.5), (s, at, u + 0.5)]), POLE_R, steel, 12)


def wall_board(b: Builder, spec: dict, faces: dict, face_mat) -> None:
    """The picture on a board that another model holds up."""
    (x0, y0), (x1, y1), h = spec["left"], spec["right"], faces[spec["face"]]["m"][1]
    w = np.hypot(x1 - x0, y1 - y0)
    assert abs(w - faces[spec["face"]]["m"][0]) < 0.05, f"{spec['face']} is {w:.2f} m wide on its roof"
    ox, oy = (y1 - y0) / w * OUT_M, -(x1 - x0) / w * OUT_M  # toward the reader
    z0, z1 = spec["foot"], spec["foot"] + h
    first = b.add_verts(np.array([(x0 + ox, y0 + oy, z0), (x1 + ox, y1 + oy, z0), (x1 + ox, y1 + oy, z1), (x0 + ox, y0 + oy, z1)]))
    b.face([first, first + 1, first + 2, first + 3], face_mat, panel_uv(faces[spec["face"]]))


def nearest_s(track: Line, xy: tuple[float, float]) -> float:
    return float(track.p[np.argmin(np.hypot(track.p[:, 1] - xy[0], track.p[:, 2] - xy[1])), 0])


def reach(spec: dict, faces: dict) -> tuple[float, float]:
    """The least and greatest s on the line of a sign's truss and posts."""
    ls = (*span(spec, faces), *(p[0] for p in spec["posts"]))
    ss = [turn(spec, spec["s"] + d, l)[0] for d in (0.0, DEPTH) for l in ls]
    return min(ss), max(ss)


def check(faces: dict, bridges: tuple, boards: tuple) -> None:
    """Every panel has a face and sits on its truss, and no post stands near our track."""
    for spec in bridges:
        for key, _ in (*spec["panels"], *spec.get("behind", ()), ("back", 0.0)):
            assert key in faces, f"no face drawn for {key}: run pipeline/freeway_sign_faces.py"
        la, lb = span(spec, faces)
        for key, l in spec["panels"]:
            assert min(la, lb) <= l - faces[key]["m"][0] and l <= max(la, lb), f"{key} reaches past its truss"
        for l, _ in spec["posts"]:
            off = abs(turn(spec, spec["s"] + DEPTH / 2, l)[1]) - max(POST_R, FOOT_W / 2)
            assert off > CLEAR_M, "a post stands too near our track"
    for spec in boards:
        w = faces[spec["face"]]["m"][0]
        assert spec["l"] - w < spec["pole"][0] < spec["l"], f"{spec['face']}'s pole is not under it"
        assert min(abs(turn(spec, spec["s"], l)[1]) for l in (spec["l"], spec["l"] - w)) > CLEAR_M, f"{spec['face']} hangs too near our track"


def build(stretch: str) -> list[bpy.types.Object]:
    faces = json.loads(FACES.with_suffix(".json").read_text())
    bridges, boards, _ = MODELS[stretch]
    check(faces, bridges, boards)
    track = Line()
    face_mat = material("freeway_sign_face", image=FACES.with_suffix(".png"), rough=0.5)  # retroreflective sheeting
    steel = material("freeway_sign_steel", colour=(0.58, 0.59, 0.56), rough=0.55)  # [CABCAM] pale galvanised steel
    concrete = material("freeway_sign_concrete", colour=(0.5, 0.49, 0.46), rough=0.9)
    pieces = []
    for spec in bridges:
        b = Builder()
        bridge(b, track, spec, faces, face_mat, steel, concrete)
        obj = b.to_object(f"freeway_signs_{stretch}_{round(spec['s'])}")
        s0, s1 = reach(spec, faces)
        obj["s0"], obj["s1"] = round(s0 - 5.0, 1), round(s1 + 5.0, 1)
        pieces.append(obj)
    dark = material("freeway_billboard_steel", colour=(0.10, 0.10, 0.11), rough=0.6)
    for spec in boards:
        b = Builder()
        billboard(b, track, spec, faces, face_mat, dark)
        obj = b.to_object(f"freeway_signs_{stretch}_{round(spec['s'])}")
        ss = [turn(spec, spec["s"], l)[0] for l in (spec["l"], spec["l"] - faces[spec["face"]]["m"][0])]
        obj["s0"], obj["s1"] = round(min(ss) - 5.0, 1), round(max(ss) + 5.0, 1)
        pieces.append(obj)
    for spec in WALL_BOARDS if boards else ():
        b = Builder()
        wall_board(b, spec, faces, face_mat)
        s = nearest_s(track, spec["left"])
        obj = b.to_object(f"freeway_signs_{stretch}_{round(s)}")
        obj["s0"], obj["s1"] = round(s - 15.0, 1), round(s + 15.0, 1)
        pieces.append(obj)
    return pieces


def main() -> None:
    out = Path(ARGS[ARGS.index("--out") + 1]).resolve() if "--out" in ARGS else None
    for stretch in MODELS:
        export(stretch, out)


def export(stretch: str, out: Path | None) -> None:
    glb = (out or SF / "open_air") / f"freeway_signs_{stretch}.glb"
    entry = (out or SF / "models.d") / f"open_air_freeway_signs_{stretch}.json"
    bpy.ops.wm.read_factory_settings(use_empty=True)
    pieces = build(stretch)
    for obj in pieces:
        obj.select_set(True)
    bpy.ops.export_scene.gltf(filepath=str(glb), export_format="GLB", use_selection=True, export_yup=True, export_extras=True,
                              export_image_format="AUTO", export_animations=False)
    entry.write_text(json.dumps({"url": f"sf/open_air/{glb.name}", "kind": "above_ground", "route": "red",
                                 "name": MODELS[stretch][2],
                                 "s0": min(o["s0"] for o in pieces), "s1": max(o["s1"] for o in pieces)}, indent=1) + "\n")
    print(f"wrote {glb} ({len(pieces)} signs, {sum(len(o.data.polygons) for o in pieces)} faces)")


if __name__ == "__main__":
    main()
