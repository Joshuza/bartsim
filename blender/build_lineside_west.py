"""Build three places beside the line that no map has, each as one small model:

  colma_wash       the long blue metal building over the side track at Colma's north end
  geneva_roofs     the low joined buildings right against the viaduct between Daly City and Balboa Park
  daly_city_loop   the bus loop, car park, hedge and lamps right of the track at Daly City

    /Applications/Blender.app/Contents/MacOS/Blender --background \
        --python blender/build_lineside_west.py -- [--out FOLDER] [NAME ...]

OpenStreetMap has none of them, and the open-air tiles leave them out: both buildings stand within the band kept clear
beside the track bed, and the blue one has a track through it, which is how the planner knows a parked train.

Sizes marked [LIDAR] were read from the half-metre grids of USGS 3DEP lidar (data/open_air/red_south/lidar_s*.npz),
[AERIAL] from the NAIP aerial photo beside them, [CABCAM] from BART's Cab Cam (yYVpPqd66FA north, 75uZBphGvhE south),
[FILM] from the Tunnel Vision film, and [ASSUMED] is a guess.

Places are (s, l, u): metres along the line, left of our track and over its rail, as build_balboa_footbridge.py.
Frames: x east, y north, z up (NAVD88 metres), as every model of the line.
Writes assets/sf/open_air/<name>.glb and assets/sf/models.d/open_air_<name>.json.
"""
from __future__ import annotations

import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import delaunay_2d_cdt

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_above_ground import TEX, Builder, material  # noqa: E402
from build_balboa_footbridge import Line, bar, block  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SF = ROOT / "assets" / "sf"
RIBS = ROOT / "data" / "open_air" / "tex" / "ribbed_blue.png"
ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []

# ------------------------------------------------------------------ Colma's blue building

BLUE, BLUE_ROOF = (0.028, 0.10, 0.23), (0.07, 0.17, 0.31)  # between the [FILM] at 722 s and the duller [CABCAM] north f0194; [AERIAL] the roof
# [LIDAR] the long low part on both sides of the tall shed: (s, l of its middle). Its middle follows the side track inside it.
LOW_SOUTH = ((-4875.0, 17.0), (-4865.0, 17.1), (-4855.0, 17.1), (-4845.0, 17.0), (-4836.0, 16.9))
LOW_NORTH = ((-4817.0, 15.0), (-4811.0, 14.5), (-4805.0, 14.0), (-4799.0, 13.65), (-4793.7, 13.35))
LOW_HALF = 2.95  # [LIDAR]
# [LIDAR] its section: (out from the middle, u). The top curves over, as the film shows.
LOW_WALL_U, LOW_ROOF = 3.6, ((1.0, 3.6), (0.93, 4.0), (0.7, 4.35), (0.35, 4.52), (0.0, 4.57))
SHED = ((-4836.2, 12.75, 24.05), (-4816.8, 11.95, 23.55))  # s, and l of its two long walls: [LIDAR] the roof's edges less the eaves
SHED_WALL_U, SHED_TOP_U, EAVES_M = 8.6, 10.3, 0.75  # [LIDAR] the walls' top and the roof's; the roof stands out, as a train has to pass the wall
ROOF_M = 0.03  # the roof sheet with what holds it
FOOT_U = -1.2  # under the ground everywhere here (u -0.1 to -0.7)
DOOR_HALF, DOOR_U = 1.9, 4.0  # [CABCAM] south 336 s: the track runs out of a dark doorway with a pale frame
FENCE_OUT, FENCE_S = 1.98, (-4905.0, -4806.0)  # [CABCAM] south: level bars beside the other track; clear of a car's 1.64 m
FENCE_BARS, FENCE_BAR_M, FENCE_POST_STEP = (0.25, 0.5, 0.75, 1.0, 1.25), 0.1, 2.5  # [CABCAM]
CABINET = (-4853.0, 1.0)  # [FILM] a cream box on the fence, s and its width

# ------------------------------------------------------------------ the roofs by the viaduct (Geneva Avenue side of I-280)

# [LIDAR] outlines as (s, l), the u of each flat roof
ROOF_LOW = (((-874.5, -11.4), (-847.0, -5.8), (-847.0, -25.8), (-874.5, -22.2)), (-7.7, -7.0))  # its u at the south and north ends
ROOF_NORTH = (((-779.8, -4.6), (-761.5, -4.6), (-761.5, -30.5), (-779.8, -30.5)), (-5.3, -4.85))
# The main roof: a long ridge with a wider one across it. (s, front l, back l)
MAIN_EDGES = ((-846.8, -5.6, -31.2), (-840.0, -4.6, -31.4), (-836.0, -4.4, -35.2), (-817.0, -4.4, -36.8), (-797.0, -4.5, -35.0),
              (-793.0, -4.5, -32.3), (-780.0, -4.6, -32.3))
RIDGE_L, RIDGE_U, FALL = -17.0, ((-846.8, -4.15), (-824.0, -3.4), (-809.0, -2.85), (-780.0, -2.05)), 0.205  # [LIDAR] m down per m out
CROSS_S, CROSS_U, CROSS_FALL = -817.5, -2.35, 0.29
GROUND_U = -12.6  # under the ground everywhere here (u -9 to -11.9)
# [LIDAR] fans and hatches on the roofs: (s, l, half along, half across, u of the top)
UNITS = ((-837.0, -9.3, 3.4, 1.0, -4.0), (-791.0, -8.8, 3.4, 1.0, -2.5), (-766.5, -14.6, 1.4, 1.2, -2.5), (-829.0, -22.0, 0.6, 0.6, -3.6),
         (-803.0, -13.0, 0.6, 0.6, -2.3), (-786.0, -23.0, 0.6, 0.6, -2.6), (-868.0, -18.0, 1.2, 0.9, -6.6), (-858.0, -14.0, 0.6, 0.6, -6.4))

# ------------------------------------------------------------------ Daly City's bus loop

NEAR_GROUND = SF / "ground_red" / "near_s-2500.glb"
# [AERIAL] (s, l). The pavement's outer edge: along our wall, round the car park and back along the street.
PAVED = ((-2432.0, -3.7), (-2322.0, -4.4), (-2314.0, -7.5), (-2316.0, -13.5), (-2340.0, -21.5), (-2366.0, -29.5), (-2388.0, -38.0), (-2414.0, -50.0), (-2432.0, -50.0))
# The walk and planting outside the loop's bend, and those inside it by the hedge
OUTER_WALK = ((-2385.0, -4.2), (-2381.0, -6.2), (-2377.0, -10.0), (-2374.0, -15.0), (-2371.0, -20.0), (-2367.5, -26.0), (-2365.5, -28.8))
INNER_WALK = ((-2430.0, -16.6), (-2410.0, -16.6), (-2396.0, -16.6), (-2390.0, -17.6), (-2385.5, -20.0), (-2382.3, -24.0), (-2380.5, -29.0), (-2380.5, -33.5))
WALK_M, KERB_M, KERB_U = 2.2, 0.16, 0.15
BEDS = (((-2383.0, -4.4), (-2369.5, -4.4), (-2369.5, -9.5), (-2374.6, -9.5), (-2378.9, -5.3)),
        ((-2371.5, -14.0), (-2362.0, -15.8), (-2343.0, -15.8), (-2327.0, -14.5), (-2326.5, -16.8), (-2340.0, -20.6), (-2363.5, -27.6), (-2368.6, -20.5)),
        ((-2430.0, -19.0), (-2396.5, -19.0), (-2391.0, -19.9), (-2387.5, -21.9), (-2384.9, -25.2), (-2383.0, -29.6), (-2383.0, -33.0), (-2389.5, -36.5), (-2391.0, -24.0), (-2398.0, -21.0), (-2430.0, -21.0)))
HEDGE = ((-2430.0, -20.2), (-2397.0, -20.2), (-2391.5, -21.4), (-2388.2, -23.6), (-2386.2, -27.0))
HEDGE_U, HEDGE_HALF = 1.3, 0.55  # [LIDAR] its height; [CABCAM]
DASHES = (((-2430.0, -10.0), (-2396.0, -10.0), (-2388.0, -11.4), (-2382.0, -15.4), (-2377.6, -21.4), (-2374.6, -28.5)),
          ((-2430.0, -7.0), (-2397.0, -7.0), (-2388.5, -8.0)))
DASH_M, GAP_M, LINE_HALF = 2.4, 4.2, 0.06  # [CABCAM]
LAMPS = ((-2392.0, -18.0), (-2381.5, -31.5), (-2365.0, -14.6), (-2333.5, -18.0), (-2398.0, -46.5), (-2414.5, -25.0))  # [LIDAR]
LAMP_M = 9.4  # [LIDAR]; [CABCAM] a square pole with one flat box of a head
LAY_M = 0.06  # the pavement lies this far over the ground as it is drawn


def log(*a: object) -> None:
    print("[lineside]", *a, flush=True)


def ribbed_picture() -> Path:
    """A metre of ribbed metal sheet, three ribs to it [FILM]: the blue, with a dark groove and a bright edge to each rib."""
    n, high = 96, 8
    across = (np.arange(n) % 32) / 32
    tone = np.where(across < 0.12, 0.62, np.where(across < 0.22, 1.22, 1.0))
    shown = np.ones((high, n, 4), np.float32)
    linear = np.array(BLUE)[None, :] * tone[:, None]
    shown[:, :, :3] = np.where(linear <= 0.0031308, linear * 12.92, 1.055 * linear ** (1 / 2.4) - 0.055)
    image = bpy.data.images.new("ribbed_blue", n, high)
    image.pixels.foreach_set(shown.ravel())
    image.filepath_raw, image.file_format = str(RIBS), "PNG"
    image.save()
    return RIBS


def quad(b: Builder, p, mat, uv=((0, 0), (1, 0), (1, 1), (0, 1))) -> None:
    first = b.add_verts(np.array(p))
    b.face([first + k for k in range(len(p))], mat, list(uv)[:len(p)])


def roofing(b: Builder, p, mat, uv=((0, 0), (1, 0), (1, 1), (0, 1))) -> None:
    """A piece of roof with its underside ROOF_M below it: the eaves stand out over the trackway, where a train sees them from below."""
    quad(b, p, mat, uv)
    quad(b, (np.array(p) - [0, 0, ROOF_M])[::-1], mat, uv[::-1])


def wall(b: Builder, track: Line, a, c, low: float, high: tuple[float, float], mat) -> None:
    """An upright face from (s, l) a to c, facing right of that direction, its top at high[0] and high[1]."""
    foot, head = track.at([(*a, low), (*c, low)]), track.at([(*c, high[1]), (*a, high[0])])
    run, top = float(np.hypot(*(foot[1] - foot[0])[:2])), (high[1] - low, high[0] - low)
    quad(b, [*foot, *head], mat, ((0, 0), (run, 0), (run, top[0]), (0, top[1])))


# ------------------------------------------------------------------ Colma

def low_part(b: Builder, track: Line, middle: tuple, sheet, roof) -> None:
    """One low part, a tube of walls and a curved roof along its middle."""
    section = [(1.0, FOOT_U), *LOW_ROOF, *[(-x, u) for x, u in LOW_ROOF[-2::-1]], (-1.0, FOOT_U)]
    for (s0, l0), (s1, l1) in zip(middle, middle[1:]):
        for (x0, u0), (x1, u1) in zip(section, section[1:]):
            upright = x0 == x1
            p = track.at([(s0, l0 + x0 * LOW_HALF, u0), (s0, l0 + x1 * LOW_HALF, u1), (s1, l1 + x1 * LOW_HALF, u1), (s1, l1 + x0 * LOW_HALF, u0)])
            (quad if upright else roofing)(b, p, sheet if upright else roof, ((s0, u0), (s0, u1), (s1, u1), (s1, u0)))


def doorway(b: Builder, track: Line, s: float, l: float, out: float, sheet, dark, frame) -> None:
    """The end of a low part: a dark doorway with a pale frame in the blue sheet. out is -1 for the end that looks south."""
    top = LOW_ROOF[-1][1]
    ring = [(x * LOW_HALF, u) for x, u in ((1.0, FOOT_U), *LOW_ROOF, *[(-x, u) for x, u in LOW_ROOF[-2::-1]], (-1.0, FOOT_U))]
    quad(b, track.at([(s, l + x, u) for x, u in (ring if out < 0 else ring[::-1])]), sheet, [(x, u) for x, u in (ring if out < 0 else ring[::-1])])
    for half, u, mat, step in ((DOOR_HALF + 0.18, min(DOOR_U + 0.15, top - 0.3), frame, 0.03), (DOOR_HALF, DOOR_U, dark, 0.06)):
        x = half * -out
        quad(b, track.at([(s + out * step, l + x, FOOT_U), (s + out * step, l - x, FOOT_U), (s + out * step, l - x, u), (s + out * step, l + x, u)]), mat)


def shed(b: Builder, track: Line, sheet, roof) -> None:
    (s0, near0, far0), (s1, near1, far1) = SHED
    wall(b, track, (s0, far0), (s0, near0), FOOT_U, (SHED_WALL_U, SHED_WALL_U), sheet)
    wall(b, track, (s0, near0), (s1, near1), FOOT_U, (SHED_WALL_U, SHED_WALL_U), sheet)
    wall(b, track, (s1, near1), (s1, far1), FOOT_U, (SHED_WALL_U, SHED_WALL_U), sheet)
    wall(b, track, (s1, far1), (s0, far0), FOOT_U, (SHED_WALL_U, SHED_WALL_U), sheet)
    t = np.linspace(0, 1, 13)
    rise = SHED_WALL_U + (SHED_TOP_U - SHED_WALL_U) * (1 - (2 * t - 1) ** 2)  # an arch across the shed
    ends = []
    for s, near, far, out in ((s0, near0, far0, -1), (s1, near1, far1, 1)):
        ends.append(track.at([(s + out * EAVES_M, near - EAVES_M + (far - near + 2 * EAVES_M) * k, u) for k, u in zip(t, rise)]))
        face = [(s, near + (far - near) * k, u) for k, u in zip(t, rise)]
        quad(b, track.at(face[::-1] if out < 0 else face), sheet, [(l, u) for _, l, u in (face[::-1] if out < 0 else face)])
    for k in range(len(t) - 1):
        roofing(b, [ends[0][k], ends[1][k], ends[1][k + 1], ends[0][k + 1]], roof)


def level_fence(b: Builder, track: Line, steel, cream) -> None:
    """The dark fence of level bars between the other track and the building."""
    other = np.array(json.loads((SF / "centerline_red_other.json").read_text())["points"], float)
    s = np.arange(FENCE_S[0], FENCE_S[1] + 0.1, FENCE_POST_STEP)
    p = np.column_stack([np.interp(s, other[:, 4], other[:, k]) for k in (1, 2, 3)])
    t = np.gradient(p[:, :2], axis=0)
    left = np.column_stack([-t[:, 1], t[:, 0]]) / np.hypot(*t.T)[:, None]
    foot = p + np.column_stack([left * FENCE_OUT, np.zeros(len(s))])
    for i in range(len(s) - 1):
        for u in FENCE_BARS:
            quad(b, [foot[i] + [0, 0, u], foot[i + 1] + [0, 0, u], foot[i + 1] + [0, 0, u + FENCE_BAR_M], foot[i] + [0, 0, u + FENCE_BAR_M]], steel)
    for q in foot:
        bar(b, q + [0, 0, FOOT_U], q + [0, 0, FENCE_BARS[-1] + FENCE_BAR_M], 0.05, steel)
    i = int(np.abs(s - CABINET[0]).argmin())
    along, half = np.r_[t[i] / np.hypot(*t[i]), 0] * CABINET[1] / 2, np.r_[left[i], 0] * 0.2
    c = foot[i] + np.r_[left[i], 0] * 0.3
    box(b, [c - along - half, c + along - half, c + along + half, c - along + half], FOOT_U, 1.35, cream)


def box(b: Builder, ring: list, low: float, high: float, mat) -> None:
    """A closed box on four corners given anticlockwise from above."""
    r = np.array(ring, float)
    block(b, r + [0, 0, low], r + [0, 0, high], mat)
    quad(b, r + [0, 0, high], mat)


def colma_wash() -> tuple[Builder, float, float]:
    track, b = Line(), Builder()
    sheet = material("lineside_blue_sheet", image=ribbed_picture(), rough=0.55, metal=0.2, double=True)
    roof = material("lineside_blue_roof", colour=BLUE_ROOF, rough=0.5, metal=0.2)
    dark = material("lineside_dark", colour=(0.012, 0.012, 0.014), rough=0.9, double=True)
    frame = material("lineside_frame", colour=(0.5, 0.5, 0.48), rough=0.7, double=True)
    steel = material("lineside_fence", colour=(0.07, 0.075, 0.08), rough=0.5, metal=0.5, double=True)
    for part in (LOW_SOUTH, LOW_NORTH):
        low_part(b, track, part, sheet, roof)
    doorway(b, track, *LOW_SOUTH[0], -1, sheet, dark, frame)
    doorway(b, track, *LOW_NORTH[-1], 1, sheet, dark, frame)
    shed(b, track, sheet, roof)
    level_fence(b, track, steel, frame)
    return b, FENCE_S[0], LOW_NORTH[-1][0]


# ------------------------------------------------------------------ the roofs by the viaduct

def main_roof_u(s: np.ndarray, l: np.ndarray) -> np.ndarray:
    along = np.interp(s, *np.array(RIDGE_U).T) - FALL * np.abs(l - RIDGE_L)
    return np.maximum(along, CROSS_U - CROSS_FALL * np.abs(s - CROSS_S))


def geneva_roofs() -> tuple[Builder, float, float]:
    track, b = Line(), Builder()
    white = material("lineside_roof_white", colour=(0.38, 0.365, 0.345), rough=0.85)  # [AERIAL], as build_open_air.py ROOF_GAIN
    grey = material("lineside_roof_grey", colour=(0.135, 0.14, 0.135), rough=0.95)
    render = material("lineside_render", colour=(0.5, 0.485, 0.45), rough=0.9)  # [CABCAM] white walls
    unit = material("lineside_unit", colour=(0.42, 0.43, 0.43), rough=0.6)
    dark = material("lineside_dark", colour=(0.03, 0.033, 0.036), rough=0.4)
    for ring, (south, north) in (ROOF_LOW, ROOF_NORTH):
        ends = ring[0][0], ring[1][0]
        tops = [float(np.interp(s, ends, (south, north))) for s, _ in ring]
        quad(b, track.at([(s, l, u) for (s, l), u in zip(ring[::-1], tops[::-1])]), grey, [(s / 4, l / 4) for s, l in ring[::-1]])
        for k in range(4):  # the walls stand 0.4 m over the roof as a parapet, seen from both sides
            j = (k - 1) % 4
            up = (tops[k] + 0.4, tops[j] + 0.4)
            wall(b, track, ring[k], ring[j], GROUND_U, up, render)
            wall(b, track, ring[j], ring[k], tops[j] - 0.1, up[::-1], render)
    edges = np.array(MAIN_EDGES)
    s = np.unique(np.r_[edges[:, 0], np.arange(-845.0, -780.0, 2.5), CROSS_S])
    front, back = (np.interp(s, edges[:, 0], edges[:, k]) for k in (1, 2))
    l = np.array([np.unique(np.r_[np.linspace(f, RIDGE_L, 6), np.linspace(RIDGE_L, k, 7)])[::-1] for f, k in zip(front, back)])
    u = main_roof_u(s[:, None], l)
    for i in range(len(s) - 1):
        for k in range(l.shape[1] - 1):
            corners = [(i, k), (i, k + 1), (i + 1, k + 1), (i + 1, k)]
            quad(b, track.at([(s[c], l[c, d], u[c, d]) for c, d in corners]), white, [(s[c] / 4, l[c, d] / 4) for c, d in corners])
        wall(b, track, (s[i + 1], front[i + 1]), (s[i], front[i]), GROUND_U, (u[i + 1, 0], u[i, 0]), render)
        wall(b, track, (s[i], back[i]), (s[i + 1], back[i + 1]), GROUND_U, (u[i, -1], u[i + 1, -1]), render)
        if i % 3 == 1:  # [ASSUMED] a shop window or a shutter in every third bay of the street side
            wall(b, track, (s[i] + 0.2, back[i] - 0.05), (s[i + 1] - 0.2, back[i + 1] - 0.05), GROUND_U, (-8.3, -8.3), dark)
    for i, turn in ((0, 1), (-1, -1)):  # the gable ends
        for k in range(l.shape[1] - 1):
            a, c = (k, k + 1) if turn > 0 else (k + 1, k)  # facing out: the south one faced in, and the roof stood open over the grass
            wall(b, track, (s[i], l[i, a]), (s[i], l[i, c]), GROUND_U, (u[i, a], u[i, c]), render)
    for at, across, half_s, half_l, top in UNITS:
        ring = track.at([(at - half_s, across - half_l, 0), (at + half_s, across - half_l, 0), (at + half_s, across + half_l, 0), (at - half_s, across + half_l, 0)])
        box(b, list(ring), top - 2.2, top, unit)
    return b, ROOF_LOW[0][0][0], ROOF_NORTH[0][1][0]


# ------------------------------------------------------------------ Daly City

class Ground:
    """The near ground as the game draws it, and the asphalt that is part of it."""

    def __init__(self) -> None:
        before = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=str(NEAR_GROUND))
        new = [o for o in bpy.data.objects if o not in before]
        bpy.context.view_layer.update()
        verts, faces, self.street = [], [], []
        for o in new:
            if o.type != "MESH":
                continue
            first = len(verts)
            verts += [o.matrix_world @ v.co for v in o.data.vertices]
            faces += [[first + k for k in p.vertices] for p in o.data.polygons]
            self.street += ["asphalt" in o.data.materials[p.material_index].name for p in o.data.polygons]
        for o in new:
            bpy.data.objects.remove(o)
        self.tree = BVHTree.FromPolygons(verts, faces)
        seen = Counter()  # an edge that only one face of the asphalt has is its rim
        for f in (f for f, street in zip(faces, self.street) if street):
            corner = [(round(verts[k].x, 2), round(verts[k].y, 2)) for k in f]
            seen.update(tuple(sorted(e)) for e in zip(corner, corner[1:] + corner[:1]))
        self.rim = np.array([e for e, n in seen.items() if n == 1 and e[0] != e[1]])

    def down(self, x: float, y: float) -> tuple[float, int]:
        """(height, face) of the drawn ground at a place."""
        hit, _, face, _ = self.tree.ray_cast(Vector((x, y, 400.0)), Vector((0, 0, -1)))
        assert hit is not None, f"no ground drawn at {x:.0f}, {y:.0f}"
        return hit.z, face

    def z(self, x: float, y: float) -> float:
        return self.down(x, y)[0]

    def on(self, xy: np.ndarray, up: float) -> np.ndarray:
        return np.array([(x, y, self.z(x, y) + up) for x, y in np.asarray(xy)[:, :2]])


def fine(points, step: float) -> np.ndarray:
    """A path with a point at least every step."""
    p = np.asarray(points, float)
    out = [p[:1]]
    for a, c in zip(p, p[1:]):
        n = max(1, math.ceil(np.hypot(*(c - a)) / step))
        out.append(a + (c - a) * np.arange(1, n + 1)[:, None] / n)
    return np.vstack(out)


def largest(faces: list) -> list:
    """The faces that hang together by their edges, without the scraps left in the cracks of the asphalt around them."""
    by_edge = defaultdict(list)
    for i, f in enumerate(faces):
        for e in zip(f, [*f[1:], f[0]]):
            by_edge[frozenset(e)].append(i)
    best, left = [], set(range(len(faces)))
    while left:
        group, todo = [], [left.pop()]
        while todo:
            i = todo.pop()
            group.append(i)
            near = {j for e in zip(faces[i], [*faces[i][1:], faces[i][0]]) for j in by_edge[frozenset(e)]} & left
            left -= near
            todo += near
        best = max(best, group, key=len)
    return [faces[i] for i in sorted(best)]


def lay(b: Builder, track: Line, ground: Ground, ring, up: float, mat, beside_streets: bool = False, step: float = 2.0, uv_m: float = 6.0) -> None:
    """Lays an outline of (s, l) on the ground, following it. beside_streets: only where the ground has no asphalt of its own."""
    closed = fine([*ring, ring[0]], step)[:-1]
    edge = track.at(np.column_stack([closed, np.zeros(len(closed))]))[:, :2]
    low, high = edge.min(0), edge.max(0)
    gx, gy = np.meshgrid(np.arange(low[0], high[0], step), np.arange(low[1], high[1], step))
    inner = [Vector(p) for p in np.column_stack([gx.ravel(), gy.ravel()])]
    n = len(edge)
    rim = ground.rim[((ground.rim > low) & (ground.rim < high)).all((1, 2))] if beside_streets else np.zeros((0, 2, 2))
    ends = n + len(inner)
    co, _, faces, *_ = delaunay_2d_cdt([Vector(p) for p in [*edge, *inner, *rim.reshape(-1, 2)]], [(ends + 2 * k, ends + 2 * k + 1) for k in range(len(rim))],
                                       [list(range(n))], 1, 1e-3)
    if beside_streets:
        faces = largest([f for f in faces if not ground.street[ground.down(*(sum((co[k] for k in f), Vector((0, 0))) / len(f)))[1]]])
    first = b.add_verts(ground.on(np.array([tuple(p) for p in co]), up))
    for f in faces:
        a, c, d = (co[k] for k in f[:3])
        f = f if (c - a).cross(d - a) > 0 else f[::-1]
        b.face([first + k for k in f], mat, [(co[k][0] / uv_m, co[k][1] / uv_m) for k in f])


def strip(b: Builder, track: Line, ground: Ground, path, inner: float, outer: float, up: float, mat, face=None) -> None:
    """A band beside a path of (s, l), from inner to outer metres left of it, and an upright face down its inner edge."""
    q = fine(path, 1.5)
    p = track.at(np.column_stack([q, np.zeros(len(q))]))[:, :2]
    t = np.gradient(p, axis=0)
    left = np.column_stack([-t[:, 1], t[:, 0]]) / np.hypot(*t.T)[:, None]
    a, c = ground.on(p + inner * left, up), ground.on(p + outer * left, up)
    run = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]
    for i in range(len(p) - 1):
        ring = [a[i], a[i + 1], c[i + 1], c[i]] if outer > inner else [c[i], c[i + 1], a[i + 1], a[i]]
        quad(b, ring, mat, ((run[i] / 4, 0), (run[i + 1] / 4, 0), (run[i + 1] / 4, 0.5), (run[i] / 4, 0.5)))
        if face is not None:
            quad(b, [a[i] - [0, 0, up], a[i + 1] - [0, 0, up], a[i + 1], a[i]], face)


def hedge(b: Builder, track: Line, ground: Ground, leaves, inside) -> None:
    """A clipped hedge: a dark core and a skin of leaves with an uneven top."""
    q = fine(HEDGE, 1.2)
    p = track.at(np.column_stack([q, np.zeros(len(q))]))[:, :2]
    t = np.gradient(p, axis=0)
    left = np.column_stack([-t[:, 1], t[:, 0]]) / np.hypot(*t.T)[:, None]
    wave = np.random.default_rng(1563).uniform(-0.1, 0.1, (len(p), 2))
    run = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]
    for mat, half, up in ((inside, HEDGE_HALF - 0.12, HEDGE_U - 0.12), (leaves, HEDGE_HALF, HEDGE_U)):
        rows = [ground.on(p + side * left, h + 0.0) for side, h in ((half, 0.0), (half, up), (-half, up), (-half, 0.0))]
        rows[1][:, 2] += wave[:, 0]
        rows[2][:, 2] += wave[:, 1]
        v = np.cumsum([0, up, 2 * half, up]) / 1.6
        for i in range(len(p) - 1):
            for k in range(3):
                quad(b, [rows[k][i], rows[k + 1][i], rows[k + 1][i + 1], rows[k][i + 1]], mat,
                     ((run[i] / 1.6, v[k]), (run[i] / 1.6, v[k + 1]), (run[i + 1] / 1.6, v[k + 1]), (run[i + 1] / 1.6, v[k])))


def lamp(b: Builder, foot: np.ndarray, toward: np.ndarray, steel, head) -> None:
    bar(b, foot - [0, 0, 0.3], foot + [0, 0, LAMP_M], 0.1, steel)
    side = np.array([-toward[1], toward[0]])
    c = foot + np.r_[toward * 0.45, LAMP_M - 0.1]
    ring = [np.r_[c[:2] + a * toward * 0.45 + d * side * 0.24, c[2]] for a, d in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    box(b, ring, 0.0, 0.2, head)
    quad(b, np.array(ring)[::-1], head)


def daly_city_loop() -> tuple[Builder, float, float]:
    track, ground, b = Line(), Ground(), Builder()
    asphalt = material("lineside_asphalt", image=ROOT / "data" / "red_line" / "ground" / "street_asphalt.png", rough=0.95)  # as the streets it joins
    concrete = material("lineside_walk", colour=(0.42, 0.41, 0.385), rough=0.9, double=True)
    red = material("lineside_red_kerb", colour=(0.33, 0.028, 0.03), rough=0.7, double=True)
    earth = material("lineside_earth", colour=(0.115, 0.095, 0.065), rough=1.0)
    white = material("lineside_line", colour=(0.62, 0.62, 0.6), rough=0.8, double=True)
    leaves = material("lineside_hedge", image=TEX / "ivy.png", rough=0.85, alpha_clip=True, double=True)
    inside = material("lineside_hedge_core", colour=(0.035, 0.028, 0.015), rough=1.0, double=True)
    steel = material("lineside_lamp", colour=(0.38, 0.4, 0.4), rough=0.5, metal=0.4)
    head = material("lineside_lamp_head", colour=(0.07, 0.065, 0.06), rough=0.6)
    lay(b, track, ground, PAVED, LAY_M, asphalt, beside_streets=True)
    for ring in BEDS:
        lay(b, track, ground, ring, LAY_M + 0.1, earth)
    # each kerb's inner edge is the road's: the outer walk lies left of its path, the inner one right of it
    for path, out in ((OUTER_WALK, 1.0), (INNER_WALK, -1.0)):
        strip(b, track, ground, path, 0.0, out * KERB_M, LAY_M + KERB_U, red, red)
        strip(b, track, ground, path, out * KERB_M, out * WALK_M, LAY_M + KERB_U, concrete)
    for path in DASHES:
        q = fine(path, 0.6)
        run = np.r_[0, np.cumsum(np.hypot(*np.diff(q, axis=0).T))]
        for at in np.arange(0, run[-1] - DASH_M, DASH_M + GAP_M):
            strip(b, track, ground, [[np.interp(d, run, q[:, k]) for k in (0, 1)] for d in (at, at + DASH_M / 2, at + DASH_M)], -LINE_HALF, LINE_HALF, LAY_M + 0.02, white)
    hedge(b, track, ground, leaves, inside)
    for s, l in LAMPS:
        foot, road = track.at([(s, l, 0), (s, l + 5, 0)])
        toward = (road - foot)[:2] / np.hypot(*(road - foot)[:2])
        lamp(b, ground.on([foot], 0.0)[0], toward, steel, head)
    return b, PAVED[0][0], -2312.0


# ------------------------------------------------------------------ export

PLACES = {"colma_wash": (colma_wash, "Blue metal building at Colma's north end"),
          "geneva_roofs": (geneva_roofs, "Low buildings against the viaduct north of Daly City"),
          "daly_city_loop": (daly_city_loop, "Bus loop and car park at Daly City")}


def check() -> None:
    """Nothing of the two buildings reaches a car: the blue one beside the other track, the roofs beside ours."""
    other = np.array(json.loads((SF / "centerline_red_other.json").read_text())["points"], float)
    for s, l in (*LOW_SOUTH, *LOW_NORTH, *[(s, near + LOW_HALF) for s, near, _ in SHED]):
        x, y, _ = Line().at([(s, l - LOW_HALF, 0)])[0]
        assert np.hypot(other[:, 1] - x, other[:, 2] - y).min() > 1.95, f"the blue building stands too near the other track at s {s}"
    assert max(l for _, l, _ in MAIN_EDGES) < -4.2 and main_roof_u(np.array(CROSS_S), np.array(-4.4)) < -1.5
    assert np.isclose(main_roof_u(np.array(-780.0), np.array(RIDGE_L)), -2.05)


def export(name: str, out: Path | None) -> None:
    make, title = PLACES[name]
    b, s0, s1 = make()
    obj = b.to_object(name)
    obj["s0"], obj["s1"] = s0, s1
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    glb = (out or SF / "open_air") / f"{name}.glb"
    bpy.ops.export_scene.gltf(filepath=str(glb), export_format="GLB", use_selection=True, export_yup=True, export_extras=True,
                              export_image_format="AUTO", export_jpeg_quality=85, export_animations=False)
    entry = {"url": f"sf/open_air/{glb.name}", "kind": "above_ground", "route": "red", "name": title, "s0": s0, "s1": s1}
    ((out or SF / "models.d") / f"open_air_{name}.json").write_text(json.dumps(entry, indent=1) + "\n")
    log(f"{name}: {sum(len(p.vertices) - 2 for p in obj.data.polygons):,} triangles, {glb.stat().st_size / 1e6:.2f} MB")


def main() -> None:
    check()
    out = Path(ARGS[ARGS.index("--out") + 1]).resolve() if "--out" in ARGS else None
    for name in [a for a in ARGS if a in PLACES] or PLACES:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        export(name, out)


if __name__ == "__main__":
    main()
