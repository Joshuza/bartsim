"""Build the footbridge over I-280 south of Balboa Park, its ramp beside BART's track, and BART's screen.

    /Applications/Blender.app/Contents/MacOS/Blender --background \
        --python blender/build_balboa_footbridge.py -- [--out FOLDER]

The bridge crosses the freeway to the west side of our viaduct at s -615. There it turns and comes down in four arms,
one over the other, with a round landing at each turn, and the path goes on under the viaduct. OpenStreetMap has it as
ways 400104482 and 68854102. A screen on BART's viaduct keeps people and things on the ramp away from the trains.

Every size marked [LIDAR] was read from the raw points of USGS 3DEP CA_SanFrancisco_1_B23, [CABCAM] from BART's Cab
Cam (75uZBphGvhE at 300 s south, yYVpPqd66FA at 127 s north), and [ASSUMED] is a guess.

Places are (s, l, u): metres along the line, left of our track (west here) and over its rail. Frames: x east, y north,
z up (NAVD88 metres), as every model of the line. Writes assets/sf/open_air/balboa_footbridge.glb and its models.d entry.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from above_ground_freeway import sweep_line  # noqa: E402
from build_above_ground import Builder, material  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SF = ROOT / "assets" / "sf"
ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
TEX_M = 4.0

# The real southbound track is at l 3.45 here and ours at 4.7, so what stands beside it moves out as far.
BESIDE = 4.7 - 3.45
NEAR_ARM, FAR_ARM, TURN_L, TURN_R = 7.8 + BESIDE, 11.4 + BESIDE, 9.6 + BESIDE, 1.8  # [LIDAR] the arms' middles and the turns
NORTH_TURN, SOUTH_TURN = -590.7, -615.4  # [LIDAR] s of the middles of the turns
RAMP_W, BRIDGE_W = 3.2, 3.1  # [LIDAR]
# [LIDAR] the floor of each arm, from the bridge down to the ground: (s, u)
ARMS = (
    (NEAR_ARM, ((-616.6, 4.65), (-613.5, 4.65), (NORTH_TURN, 2.45))),
    (FAR_ARM, ((NORTH_TURN, 2.45), (-594, 1.8), (-598, 1.1), (-604, 0.15), (-610, -0.9), (SOUTH_TURN, -1.8))),
    (NEAR_ARM, ((SOUTH_TURN, -1.8), (-610, -2.3), (-604, -2.9), (-598, -3.5), (NORTH_TURN, -4.1))),
    (FAR_ARM, ((NORTH_TURN, -4.1), (-594, -4.8), (-598, -5.5), (-607, -7.3))),
)
CAGED_TO = -593.0  # [LIDAR] the cage ends just past the first turn; below it there is a railing
# The bridge runs straight, climbing to the far bank: (s, l, u) of its two ends
BRIDGE = ((-615.1, NEAR_ARM + RAMP_W / 2, 4.65), (-616.95, 84.5, 15.28))  # [LIDAR]

EDGE_M, GIRDER_IN_M = 0.25, 0.35  # [CABCAM] a thin edge over a deeper girder that stands back
BRIDGE_DEPTH, RAMP_DEPTH = 0.7, 0.5  # [ASSUMED]
CAGE_H, CAGE_STRAIGHT, RAILING_H, POST_STEP = 2.7, 1.4, 1.4, 3.0  # [LIDAR], the step between posts [CABCAM]
RAILS_U = (0.15, 0.6, 1.1)  # [CABCAM] three rails each side

# The median pier is a wedge: upright on its south side, sloped on its north side
MEDIAN = {"l": (42.2, 43.3), "low": (-617.7, -607.0, 0.6), "high": (-617.7, -614.3, 8.6)}  # [LIDAR] l; s, s, u low and high
PIERS = ((18.0, -3.5), (70.4, 5.0))  # l and the foot's u: on our bank and behind the far retaining wall, clear of the exit ramp's shoulder [CABCAM]
PIER_W = 1.2  # [ASSUMED]
COLUMN_R = 0.35  # [LIDAR] the raking leg is 0.7 m wide
LEG = ((-622.9, -8.0), (-618.5, -2.1))  # [LIDAR] the slanted leg under the lower landing: (s, u)
# Upright columns between the arms, by s, each up to the highest arm. [CABCAM] one under the bridge's corner and one 11 to 12 m behind it; the last is [ASSUMED]
COLUMNS = (-615.4, -603.0, -590.4)
COLUMN_IN_M = 0.05  # how far a column's head stands in the edge of the arm it carries
COLUMN_FOOT = -8.5

# The guide sign on the bridge's south side, over I-280 north: l of its two ends, u of its foot and top. All
# measured in the 2160p cab film (Tunnel Vision) at 1063.5 s against the bridge's own edge. The tan box beside it reads as
# another panel seen blank; the tan strip lower down in that frame is left out, as nothing shows what carries it.
SIGN_L, SIGN_U, BLANK_L = (35.9, 29.1), (7.8, 11.5), (29.1, 24.6)  # [FILM]
SIGN_OUT, SIGN_T = 0.3, 0.3  # how far the faces stand off the deck's edge [ASSUMED], and the blank box's depth [FILM]
SCREEN_S = (-624.3, -579.7)  # [LIDAR]
SCREEN_L, HOOD_L = 5.85 + BESIDE, 4.85 + BESIDE  # [LIDAR]
SCREEN_U = (-0.6, 1.6, 3.3, 4.0)  # foot [ASSUMED], rail [CABCAM], foot of the hood and its edge [LIDAR]
SCREEN_STEP = 1.5  # [CABCAM]


class Line:
    """The track, as assets/sf/centerline_red.json has it."""

    def __init__(self) -> None:
        self.p = np.array(json.loads((SF / "centerline_red.json").read_text())["points"], float)

    def at(self, places: np.ndarray) -> np.ndarray:
        """x, y, z of rows of (s, l, u)."""
        s, l, u = np.asarray(places, float).reshape(-1, 3).T
        x, y, z = (np.interp(s, self.p[:, 0], self.p[:, k]) for k in (1, 2, 3))
        dx, dy = (np.interp(s + 1, self.p[:, 0], self.p[:, k]) - np.interp(s - 1, self.p[:, 0], self.p[:, k]) for k in (1, 2))
        n = np.hypot(dx, dy)
        return np.column_stack([x - l * dy / n, y + l * dx / n, z + u])


def bar(b: Builder, a: np.ndarray, c: np.ndarray, r: float, mat, sides: int = 4) -> None:
    """A straight bar from a to c with no ends."""
    d = (c - a) / np.linalg.norm(c - a)
    across = np.cross(d, [0, 0, 1.0]) if abs(d[2]) < 0.99 else np.array([1.0, 0, 0])
    across /= np.linalg.norm(across)
    over = np.cross(across, d)
    angle = np.arange(sides) * 2 * math.pi / sides + math.pi / sides
    ring = r * (np.outer(np.cos(angle), across) + np.outer(np.sin(angle), over))
    first, long = b.add_verts(np.vstack([a + ring, c + ring])), np.linalg.norm(c - a) / TEX_M
    wide = 2 * math.pi * r / sides / TEX_M
    for k in range(sides):
        j = (k + 1) % sides
        b.face([first + j, first + k, first + sides + k, first + sides + j], mat,
               [((k + 1) * wide, 0), (k * wide, 0), (k * wide, long), ((k + 1) * wide, long)])


def block(b: Builder, low: np.ndarray, high: np.ndarray, mat) -> None:
    """The four sides between two rings of four corners, anticlockwise from above."""
    first = b.add_verts(np.vstack([low, high]))
    for k in range(4):
        j = (k + 1) % 4
        w, h = np.linalg.norm(low[j] - low[k]) / TEX_M, np.linalg.norm(high[k] - low[k]) / TEX_M
        b.face([first + k, first + j, first + 4 + j, first + 4 + k], mat, [(0, 0), (w, 0), (w, h), (0, h)])


def steps(a: np.ndarray, c: np.ndarray, step: float) -> np.ndarray:
    return np.linspace(a, c, max(2, int(round(np.linalg.norm(np.subtract(c, a)[:2]) / step)) + 1))


def ramp() -> tuple[np.ndarray, int]:
    """(s, l, u) down the middle of the four arms and their three turns, and how many of them are in the cage."""
    rows: list[tuple[float, float, float]] = []
    for k, (l, floor) in enumerate(ARMS):
        s, u = np.array(floor).T
        for a, c in zip(floor, floor[1:]):
            rows += [(x, l, float(np.interp(x, np.sort(s), u[np.argsort(s)]))) for x in steps((a[0], 0), (c[0], 0), 2.0)[:, 0]]
        if k < len(ARMS) - 1:
            end, out, side = floor[-1], 1 if k % 2 == 0 else -1, -1 if k % 2 == 0 else 1
            rows += [(end[0] + out * TURN_R * math.sin(a), TURN_L + side * TURN_R * math.cos(a), end[1]) for a in np.linspace(0, math.pi, 13)[1:-1]]
    keep = [r for r, before in zip(rows, [None, *rows]) if before is None or np.hypot(r[0] - before[0], r[1] - before[1]) > 0.05]
    down = next(k for k, r in enumerate(keep) if r[1] == FAR_ARM and r[0] < CAGED_TO)
    return np.array(keep), down + 1


def arch(wide: float) -> list[tuple[float, float]]:
    """The cage's outline from its right foot over the top to its left foot."""
    h = wide / 2 - 0.08
    top = [(h * math.cos(a), CAGE_STRAIGHT + (CAGE_H - CAGE_STRAIGHT) * math.sin(a)) for a in np.linspace(0, math.pi, 9)]
    return [(h, 0.0), *top, (-h, 0.0)]


def deck(b: Builder, line: np.ndarray, wide: float, depth: float, concrete) -> None:
    h, g = wide / 2, wide / 2 - GIRDER_IN_M
    sweep_line(b, line, [(h, -EDGE_M), (h, 0), (-h, 0), (-h, -EDGE_M), (-g, -EDGE_M), (-g, -depth), (g, -depth), (g, -EDGE_M), (h, -EDGE_M)],
               concrete, TEX_M, closed=True)


def fence(b: Builder, line: np.ndarray, wide: float, caged: bool, mesh, steel) -> None:
    """The cage over a deck, or the railing on its two edges."""
    outline = arch(wide)
    h = outline[0][0]
    sheets = [outline] if caged else [[(h, 0.0), (h, RAILING_H)], [(-h, 0.0), (-h, RAILING_H)]]
    for sheet in sheets:
        sweep_line(b, line, sheet, mesh, TEX_M)
    rails = [(side * h, u) for side in (1, -1) for u in (*RAILS_U, *(() if caged else (RAILING_H,)))] + ([(0.0, CAGE_H)] if caged else [])
    r = 0.025
    for x, u in rails:
        sweep_line(b, line, [(x + r, u - r), (x + r, u + r), (x - r, u + r), (x - r, u - r), (x + r, u - r)], steel, TEX_M)
    ahead = np.gradient(line[:, :2], axis=0)
    run = np.r_[0, np.cumsum(np.hypot(*np.diff(line[:, :2], axis=0).T))]
    for at in np.linspace(0, run[-1], int(run[-1] // POST_STEP) + 2):
        p = np.array([np.interp(at, run, line[:, k]) for k in range(3)])
        t = np.array([np.interp(at, run, ahead[:, k]) for k in (0, 1)])
        left = np.array([-t[1], t[0], 0]) / np.hypot(*t)
        for sheet in sheets:
            ring = [p + x * left + [0, 0, u] for x, u in sheet]
            for a, c in zip(ring, ring[1:]):
                bar(b, a, c, 0.03, steel)


def supports(b: Builder, track: Line, concrete) -> None:
    (s0, s1, u0), (t0, t1, u1), (l0, l1) = MEDIAN["low"], MEDIAN["high"], MEDIAN["l"]
    block(b, track.at([(s0, l1, u0), (s0, l0, u0), (s1, l0, u0), (s1, l1, u0)]), track.at([(t0, l1, u1), (t0, l0, u1), (t1, l0, u1), (t1, l1, u1)]), concrete)
    h = PIER_W / 2
    for l, foot in PIERS:
        s, _, u = bridge_at(l)
        corners = [(s - h, l + h), (s - h, l - h), (s + h, l - h), (s + h, l + h)]
        block(b, *(track.at([(*c, z) for c in corners]) for z in (foot, u - 0.5)), concrete)
    bar(b, *track.at([(LEG[0][0], TURN_L, LEG[0][1]), (LEG[1][0], TURN_L, LEG[1][1])]), COLUMN_R, concrete, 12)
    arm_s, arm_u = zip(*ARMS[0][1])
    for s in COLUMNS:
        top = float(np.interp(s, arm_s, arm_u)) - EDGE_M + COLUMN_IN_M
        bar(b, *track.at([(s, TURN_L, COLUMN_FOOT), (s, TURN_L, top)]), COLUMN_R, concrete, 12)


def bridge_at(l: float) -> np.ndarray:
    a, c = map(np.array, BRIDGE)
    return a + (c - a) * (l - a[1]) / (c[1] - a[1])


def sign(b: Builder, track: Line, face, blank, steel) -> None:
    """The guide sign's green face with its steel back, and the blank box beside it, both turned to the northbound traffic."""
    def board(ends: tuple[float, float], back: float, mat) -> tuple[np.ndarray, np.ndarray]:
        """The front (left to right as its reader sees it, foot then top) and the four corners of its foot and top rings."""
        s = [bridge_at(l)[0] - BRIDGE_W / 2 - SIGN_OUT for l in ends]
        rings = [track.at([(s[1] + back, ends[1], u), (s[0] + back, ends[0], u), (s[0], ends[0], u), (s[1], ends[1], u)]) for u in SIGN_U]
        first = b.add_verts(np.vstack([rings[0][2:], rings[1][:1:-1]]))
        b.face([first, first + 1, first + 2, first + 3], mat, [(0, 0), (1, 0), (1, 1), (0, 1)])
        return rings

    for ends, back, front, rest in ((SIGN_L, 0.08, face, steel), (BLANK_L, SIGN_T, blank, blank)):
        low, high = board(ends, back, front)
        for k in (0, 1, 3):  # the back and the two edges; the front is drawn
            j = (k + 1) % 4
            first = b.add_verts(np.vstack([low[[k, j]], high[[j, k]]]))
            b.face([first, first + 1, first + 2, first + 3], rest, [(0, 0), (1, 0), (1, 1), (0, 1)])
        for ring in (low[::-1], high):  # underside and top
            first = b.add_verts(ring)
            b.face([first, first + 1, first + 2, first + 3], rest, [(0, 0), (1, 0), (1, 1), (0, 1)])


def screen(b: Builder, track: Line, solid, mesh, hood, steel) -> None:
    """BART's screen: a closed panel, a mesh over it, and a hood that leans in over the train."""
    foot, rail, bend, top = SCREEN_U
    s = steps((SCREEN_S[0], 0), (SCREEN_S[1], 0), SCREEN_STEP)[:, 0]
    line = track.at([(x, SCREEN_L, 0) for x in s])
    inward = HOOD_L - SCREEN_L
    for sheet, mat in (([(0, foot), (0, rail)], solid), ([(0, rail), (0, bend)], mesh), ([(0, bend), (inward, top)], hood)):
        sweep_line(b, line, sheet, mat, TEX_M)
    for x, u, r in ((0, rail, 0.05), (0, bend, 0.06), (inward, top, 0.03)):
        sweep_line(b, line, [(x + r, u - r), (x + r, u + r), (x - r, u + r), (x - r, u - r), (x + r, u - r)], steel, TEX_M, closed=True)
    for x in s:
        a, c, d = track.at([(x, SCREEN_L + 0.06, foot), (x, SCREEN_L + 0.06, bend), (x, HOOD_L + 0.04, top)])
        bar(b, a, c, 0.04, solid)
        bar(b, c, d, 0.03, solid)


def build() -> bpy.types.Object:
    track = Line()
    concrete = material("oa_freeway_concrete", image=ROOT / "data" / "open_air" / "tex" / "freeway_concrete.jpg", rough=0.9)  # this name keeps cars off it: pipeline/traffic_clear.py SOLID
    steel = material("footbridge_steel", colour=(0.20, 0.155, 0.12), rough=0.7)  # [CABCAM] brownish grey
    mesh = material("footbridge_mesh", colour=(0.24, 0.19, 0.155), rough=0.9, alpha=0.3, double=True)
    panel = material("screen_panel", colour=(0.07, 0.052, 0.042), rough=0.6, double=True)
    dark = material("screen_mesh", colour=(0.022, 0.019, 0.018), rough=0.6, double=True)  # [CABCAM] it reads as a closed wall
    hood = material("screen_hood", colour=(0.07, 0.066, 0.062), rough=0.5, alpha=0.9, double=True)
    rail = material("screen_rail", colour=(0.45, 0.41, 0.36), rough=0.6)
    b = Builder()
    down, caged = ramp()
    down = track.at(down)
    over = track.at(steps(*BRIDGE, 3.0))
    deck(b, down, RAMP_W, RAMP_DEPTH, concrete)
    deck(b, over, BRIDGE_W, BRIDGE_DEPTH, concrete)
    fence(b, down[:caged], RAMP_W, True, mesh, steel)
    fence(b, down[caged - 1:], RAMP_W, False, mesh, steel)
    fence(b, over, BRIDGE_W, True, mesh, steel)
    supports(b, track, concrete)
    screen(b, track, panel, dark, hood, rail)
    face = material("freeway_sign_face_geneva", image=ROOT / "data" / "open_air" / "tex" / "freeway_sign_geneva.png", rough=0.5)
    sign(b, track, face, material("freeway_sign_blank", colour=(0.55, 0.38, 0.27), rough=0.7), material("freeway_sign_steel", colour=(0.58, 0.59, 0.56), rough=0.55))
    obj = b.to_object("balboa_footbridge")
    obj["s0"], obj["s1"] = SCREEN_S
    return obj


def main() -> None:
    out = Path(ARGS[ARGS.index("--out") + 1]).resolve() if "--out" in ARGS else None
    glb = (out or SF / "open_air") / "balboa_footbridge.glb"
    entry = (out or SF / "models.d") / "open_air_balboa_footbridge.json"
    bpy.ops.wm.read_factory_settings(use_empty=True)
    obj = build()
    obj.select_set(True)
    bpy.ops.export_scene.gltf(filepath=str(glb), export_format="GLB", use_selection=True, export_yup=True, export_extras=True,
                              export_image_format="AUTO", export_jpeg_quality=85, export_animations=False)
    entry.write_text(json.dumps({"url": f"sf/open_air/{glb.name}", "kind": "above_ground", "route": "red", "name": "Footbridge over I-280 and its ramp, s -624 to -580",
                                 "s0": SCREEN_S[0], "s1": SCREEN_S[1]}, indent=1) + "\n")
    print(f"[footbridge] {len(obj.data.polygons)} faces, {glb} ({glb.stat().st_size / 1e6:.2f} MB)")


if __name__ == "__main__":
    main()
