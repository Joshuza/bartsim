"""The shared kit for landmarks: the buildings and bridges a local would know by sight, modelled after the
real ones. landmarks_west.py and landmarks_east.py build with it.

HOW TO ADD ONE
 1. Name it in blender/landmark_wants_<side>.json, then run pipeline/landmark_sites.py (see there). That gives its
    real outline, its ground height and its height from the lidar.
 2. Write a function that draws it, and register it:

      @landmark("transamerica", refs=["https://..."], near_m=900, show_m=14000)
      def transamerica(m):
          m.walls(m.site.outline, 0, 30, OFFICE)      # walls with windows, 30 m high
          m.flat(m.site.outline, 30, GRAVEL)          # its roof
          if m.near: m.roof_plant(m.site.outline, 30) # only in the close-up model

    The function runs twice: m.near is True for the close-up model and False for the far one. The same calls
    work in both. From far away walls() draws plain stripes of wall and glass instead of real windows.
 3. Build and look (one small Blender job):
      /Applications/Blender.app/Contents/MacOS/Blender --background --python-exit-code 1 \\
          --python blender/landmarks_west.py -- transamerica [--shots data/landmarks/shots]

COORDINATES  Metres. x east, y north, z up, measured from the landmark's own spot on the ground (site.at,
             site.ground), so z = 0 is the ground there. site.outline is already in these.
COLOURS      Linear RGB as painted in real life (white paint about 0.75, concrete 0.45, brick 0.2). They go on
             the corners of the faces. Every landmark shares the same few materials (MATERIALS), so a whole
             skyline costs the graphics card little more than one building.
WINDOWS      A Style says how a wall looks. kind is one of
               punched  separate windows set back into the wall
               bands    long strips of window between strips of wall
               curtain  glass all over, with thin metal bars
               deck     an open car park: low walls with dark gaps between
             Some panes are lit and some have their blinds down, picked by the landmark's own seed.

WHAT IT WRITES
  assets/landmarks/<id>.glb and <id>_far.glb
  assets/landmarks/landmarks.d/<id>.json, one entry each, and assets/landmarks/landmarks.json, all of them
  together, which sim/src/landmarks.js reads:
    {"id", "name", "near": "landmarks/x.glb", "far": "landmarks/x_far.glb",
     "at": [x east, y north, z up],   where the model stands
     "radius": 60,                    how far it reaches from there
     "nearM": 900,                    the camera closer than this sees the close-up model
     "showM": 14000,                  and farther than this sees nothing
     "hide": [[[x, y], ...], ...],    the sim leaves out the plain buildings standing on these outlines
     "hideMeshes": ["port_cranes"]}   and whole older meshes by name or by material, where there are any
"""
from __future__ import annotations

import json
import math
import os
import random
import struct
import sys
import traceback
from dataclasses import dataclass, field
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector
from mathutils.geometry import tessellate_polygon

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets" / "landmarks"
DATA = ROOT / "data" / "landmarks"
FONT = ROOT / "data" / "fonts" / "OpenSans[wdth,wght].ttf"
BOLD_FONT = ROOT / "data" / "fonts" / "Arimo-w700.ttf"  # open font (SIL OFL), for letters painted on walls
NEAR_TRIANGLES, FAR_TRIANGLES = 30_000, 3_000  # the most a model may have
SINK_M = 3.0  # walls carry on this far below the ground, so none floats on a slope

# name: (roughness, metal, glow). Colour comes from the faces.
MATERIALS = {"matte": (0.85, 0.0, 0.0), "concrete": (0.85, 0.0, 0.0), "metal": (0.42, 0.7, 0.0), "glass": (0.12, 0.45, 0.0), "lit": (0.6, 0.0, 0.9),
             "floodlit": (0.85, 0.0, 0.0),  # a wall with lamps on it after dark (sim/src/landmarkGlass.js)
             "street_paint": (0.85, 0.0, 0.0),  # lines on paving, which the sim draws as if a little nearer (landmarks.js)
             "container": (0.6, 0.0, 0.0),  # painted box steel; the sim shades its ribs and weather (containerSteel.js)
          "yard_paving": (0.9, 0.0, 0.0)}  # a terminal's asphalt, which the sim draws a little nearer, as it does street_paint

# Built of bare concrete or block: their "matte" goes out as lm_concrete, which the sim weathers more than paint (wallWear.js).
BARE = frozenset(("childrens_garage", "colma_garage", "daly_city_bart_garage", "daly_city_garage", "del_norte_garage", "macarthur_garage", "millbrae_garage",
                  "richmond_garage", "richmond_warehouse", "richmond_warehouse_end", "sfo_garages", "usps_garage", "usps_oakland"))

# Glass by day: what a pane takes its colour from. Mostly the dark room behind, some blinds, a few lamps on.
DARK_GLASS, BLUE_GLASS, GREEN_GLASS, BRONZE_GLASS = (0.055, 0.07, 0.085), (0.09, 0.15, 0.21), (0.08, 0.14, 0.13), (0.10, 0.07, 0.05)
DECK_LAP = 0.05  # an open storey's dark back and ends reach this far past its ceiling: edge to edge, a hairline of sky showed there
HUNG = 0.42  # share of the windows with a blind part of the way down, curtains, or a sash standing open. ASSUMED
CLOTHS = ((0.60, 0.59, 0.55), (0.50, 0.47, 0.40), (0.42, 0.41, 0.37), (0.30, 0.27, 0.23), (0.33, 0.25, 0.20))
BLIND, LAMP = (0.42, 0.41, 0.37), (0.62, 0.48, 0.27)
CONCRETE, WHITE, GRAVEL, STEEL, ASPHALT = (0.42, 0.41, 0.38), (0.72, 0.71, 0.68), (0.30, 0.29, 0.27), (0.45, 0.47, 0.49), (0.09, 0.09, 0.09)


@dataclass(frozen=True)
class Style:
    """How a wall looks. Sizes in metres; shares are of one storey or one window bay."""
    kind: str = "punched"
    wall: tuple = CONCRETE
    glass: tuple = DARK_GLASS
    frame: tuple = STEEL
    bay: float = 3.2
    storey: float = 3.4
    win_w: float = 0.6     # share of the bay
    win_h: float = 0.5     # share of the storey
    sill: float = 0.28     # share of the storey below the window
    depth: float = 0.25    # how far the glass sits back
    fin: float = 0.12      # curtain, bands: how far the bars stand out, and half their width
    fin_every: int = 1     # a bar every so many bays
    blinds: float = 0.12   # share of the panes
    lamps: float = 0.05
    far_storeys: int = 1   # the far model draws this many storeys as one stripe


@dataclass
class Site:
    """One entry of data/landmarks/sites_<side>.json, in the landmark's own coordinates."""
    raw: dict
    at: np.ndarray = field(init=False)
    ground: float = field(init=False)

    def __post_init__(self) -> None:
        self.at = np.array(self.raw["at"], float)
        self.ground = float(self.raw["ground"] if self.raw["ground"] is not None else 0.0)

    @property
    def parts(self) -> list[dict]:
        """Every outline there: {"outline", "holes", "height", "lidar", "osm", "area"}, the largest first."""
        moved = [{**p, "outline": anticlockwise(np.array(p["outline"]) - self.at),
                  "holes": [anticlockwise(np.array(h) - self.at) for h in p["holes"]]} for p in self.raw["parts"]]
        return sorted(moved, key=lambda p: -p["area"])

    @property
    def outline(self) -> np.ndarray:
        return self.parts[0]["outline"]

    def up(self, z: float) -> float:
        """A height above sea level (the lidar's), as a height above this landmark's ground."""
        return z - self.ground


# ------------------------------------------------------------------ outlines

def anticlockwise(ring) -> np.ndarray:
    ring = np.asarray(ring, float)
    x, y = ring.T
    return ring if (x * np.roll(y, -1) - np.roll(x, -1) * y).sum() > 0 else ring[::-1]


def rect(w: float, d: float, centre=(0.0, 0.0), turn_deg: float = 0.0) -> np.ndarray:
    """A rectangle, w along its own x and d along its own y, turned anticlockwise."""
    c, s = math.cos(math.radians(turn_deg)), math.sin(math.radians(turn_deg))
    corners = np.array([(-w, -d), (w, -d), (w, d), (-w, d)]) / 2
    return corners @ np.array([[c, s], [-s, c]]) + centre


def ellipse(w: float, d: float, sides: int = 32, centre=(0.0, 0.0), turn_deg: float = 0.0, square: float = 2.0) -> np.ndarray:
    """An oval w by d. square above 2 gives rounded corners on a squarer shape (4 is a squircle)."""
    t = np.linspace(0, 2 * math.pi, sides, endpoint=False) + math.pi / sides
    p = np.column_stack([np.sign(np.cos(t)) * np.abs(np.cos(t)) ** (2 / square) * w / 2, np.sign(np.sin(t)) * np.abs(np.sin(t)) ** (2 / square) * d / 2])
    c, s = math.cos(math.radians(turn_deg)), math.sin(math.radians(turn_deg))
    return p @ np.array([[c, s], [-s, c]]) + centre


def inset(ring: np.ndarray, by: float) -> np.ndarray:
    """The outline moved in by so many metres (out when negative): a setback, or the inside of a parapet."""
    ring = anticlockwise(ring)
    before, after = ring - np.roll(ring, 1, axis=0), np.roll(ring, -1, axis=0) - ring
    n0 = np.column_stack([-before[:, 1], before[:, 0]]) / np.linalg.norm(before, axis=1)[:, None]
    n1 = np.column_stack([-after[:, 1], after[:, 0]]) / np.linalg.norm(after, axis=1)[:, None]
    mid = n0 + n1
    return ring + by * mid / np.maximum((mid * n0).sum(1), 0.35)[:, None]


def simpler(ring: np.ndarray, within: float) -> np.ndarray:
    """The outline without corners that stand less than this far off the line between their neighbours."""
    keep = list(range(len(ring)))
    while len(keep) > 4:
        p = ring[keep]
        a, b = np.roll(p, 1, axis=0), np.roll(p, -1, axis=0)
        ab = b - a
        off = np.abs(ab[:, 0] * (p - a)[:, 1] - ab[:, 1] * (p - a)[:, 0]) / np.maximum(np.linalg.norm(ab, axis=1), 1e-6)
        k = int(off.argmin())
        if off[k] >= within:
            break
        keep.pop(k)
    return ring[keep]


def longest_turn(ring: np.ndarray) -> float:
    """The direction of the longest wall, in degrees: which way the building faces."""
    d = np.roll(ring, -1, axis=0) - ring
    v = d[np.linalg.norm(d, axis=1).argmax()]
    return math.degrees(math.atan2(v[1], v[0]))


def mix(a, b, share: float) -> tuple:
    return tuple(x + (y - x) * share for x, y in zip(a, b))


# ------------------------------------------------------------------ the model

class Model:
    """Collects faces for one landmark at one level of detail. Every face has its own corners, so edges stay crisp."""

    def __init__(self, key: str, site: Site, near: bool) -> None:
        self.key, self.site, self.near = key, site, near
        self.rng = random.Random(key)
        self.faces: dict[str, list] = {}  # material: [(corners, colour, corner normals or None)]

    # ---- single faces
    def quad(self, mat: str, corners, rgb, normals=None) -> None:
        """One flat face. Give its corners anticlockwise as seen from outside."""
        self.faces.setdefault(mat, []).append((np.asarray(corners, float), rgb, normals))

    def flat(self, ring, z: float, rgb, mat: str = "matte", holes=(), down: bool = False) -> None:
        """A level surface on an outline: a roof, a deck, or with down=True an underside."""
        rings = [anticlockwise(ring), *[anticlockwise(h)[::-1] for h in holes]]
        pts = np.vstack(rings)
        for tri in tessellate_polygon([[Vector((x, y, 0.0)) for x, y in r] for r in rings]):
            a, b, c = pts[list(tri)]
            if (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]) < 0:
                b, c = c, b
            if down:
                b, c = c, b
            self.quad(mat, [(*a, z), (*b, z), (*c, z)], rgb)

    def panel(self, p, q, z0: float, z1: float, rgb, mat: str = "matte", out: float = 0.0) -> None:
        """An upright rectangle from p to q, facing right of that direction, moved out of the wall by `out`."""
        p, q = np.asarray(p, float), np.asarray(q, float)
        d = (q - p) / max(np.linalg.norm(q - p), 1e-9)
        n = np.array([d[1], -d[0]]) * out
        p, q = p + n, q + n
        self.quad(mat, [(*p, z0), (*q, z0), (*q, z1), (*p, z1)], rgb)

    # ---- solids
    def skin(self, ring, z0: float, z1: float, rgb, mat: str = "matte", top=None) -> None:
        """Plain walls all round an outline, up to the same outline or to another one (top) with as many corners."""
        a = anticlockwise(ring)
        b = a if top is None else np.asarray(top, float)
        for i in range(len(a)):
            j = (i + 1) % len(a)
            self.quad(mat, [(*a[i], z0), (*a[j], z0), (*b[j], z1), (*b[i], z1)], rgb)

    def block(self, ring, z0: float, z1: float, rgb, mat: str = "matte", top_rgb=None, under: bool = False) -> None:
        """A solid with plain walls and a flat top."""
        self.skin(ring, z0, z1, rgb, mat)
        self.flat(ring, z1, top_rgb or rgb, mat)
        if under:
            self.flat(ring, z0, rgb, mat, down=True)

    def box(self, centre, size, rgb, mat: str = "matte", turn_deg: float = 0.0, under: bool = True) -> None:
        """A box by its middle (x, y, bottom z) and its size (along x, along y, up)."""
        self.block(rect(size[0], size[1], centre[:2], turn_deg), centre[2], centre[2] + size[2], rgb, mat, under=under)

    def beam(self, a, b, w: float, rgb, mat: str = "metal", h: float | None = None) -> None:
        """A straight square bar between two points: w wide and h deep (as deep as wide unless given). No ends."""
        a, b = np.asarray(a, float), np.asarray(b, float)
        along = (b - a) / np.linalg.norm(b - a)
        side = np.cross(along, (0, 0, 1.0)) if abs(along[2]) < 0.99 else np.array([1.0, 0, 0])
        side /= np.linalg.norm(side)
        up = np.cross(side, along)
        s, u = side * w / 2, up * (h or w) / 2
        ring = [-s - u, s - u, s + u, -s + u]
        for k in range(4):
            p, q = ring[k], ring[(k + 1) % 4]
            self.quad(mat, [a + q, a + p, b + p, b + q], rgb)

    def tube(self, points, radius, rgb, mat: str = "metal", sides: int = 8) -> None:
        """A round bar through a list of points: a cable, a pipe, a mast. radius may be one number per point."""
        pts = np.asarray(points, float)
        r = np.broadcast_to(np.asarray(radius, float), len(pts))
        t = np.gradient(pts, axis=0)
        t /= np.linalg.norm(t, axis=1)[:, None]
        ref = np.array([1.0, 0, 0]) if abs(t[:, 2]).mean() > 0.9 else np.array([0, 0, 1.0])
        side = np.cross(t, ref)
        side /= np.linalg.norm(side, axis=1)[:, None]
        up = np.cross(side, t)
        ang = np.linspace(0, 2 * math.pi, sides, endpoint=False)
        n = side[:, None] * np.cos(ang)[None, :, None] + up[:, None] * np.sin(ang)[None, :, None]
        rings = pts[:, None] + n * r[:, None, None]
        for i in range(len(pts) - 1):
            for k in range(sides):
                j = (k + 1) % sides
                self.quad(mat, [rings[i, j], rings[i, k], rings[i + 1, k], rings[i + 1, j]], rgb, [n[i, j], n[i, k], n[i + 1, k], n[i + 1, j]])

    def loft(self, rings, rgb, mat: str = "matte", smooth: bool = True, colours=None) -> None:
        """A skin through outlines stacked up: [(outline, z), ...], all with as many corners. colours, one per storey
        of the stack, overrides rgb. smooth rounds the look of the corners, for curved towers."""
        co = [np.column_stack([np.asarray(r, float), np.full(len(r), z)]) for r, z in rings]
        n = len(co[0])
        normal = []
        for k, ring in enumerate(co):
            lo, hi = co[max(k - 1, 0)], co[min(k + 1, len(co) - 1)]
            v = np.cross(np.roll(ring, -1, axis=0) - np.roll(ring, 1, axis=0), hi - lo)
            normal.append(v / np.maximum(np.linalg.norm(v, axis=1), 1e-9)[:, None])
        for k in range(len(co) - 1):
            for i in range(n):
                j = (i + 1) % n
                ns = [normal[k][i], normal[k][j], normal[k + 1][j], normal[k + 1][i]] if smooth else None
                colour = colours[k] if colours else rgb
                self.quad(mat, [co[k][i], co[k][j], co[k + 1][j], co[k + 1][i]], colour(i) if callable(colour) else colour, ns)

    # ---- walls with windows
    def pane(self, style: Style) -> tuple[tuple, str]:
        """One window's colour and material: dark, or with its blinds down, or with a lamp on."""
        pick = self.rng.random()
        if pick < style.lamps:
            return LAMP, "matte"
        if pick < style.lamps + style.blinds:
            return mix(style.glass, BLIND, self.rng.uniform(0.5, 1.0)), "glass"  # behind the glass, which still shines
        shade = self.rng.uniform(0.75, 1.3)
        return tuple(min(c * shade, 1.0) for c in style.glass), "glass"

    def glazing(self, p, q, a: float, b: float, style: Style, out: float = 0.0) -> None:
        """The pane of one window from p to q, a to b high. Close up no two are alike: some have a blind part of the way down, some
        curtains drawn to the sides, a few stand open at the foot. What hangs there lies in the pane's own plane, beside the clear glass."""
        colour, mat = self.pane(style)
        pick = self.rng.random()
        wide = float(np.hypot(*(np.asarray(q, float) - p)))
        if not self.near or mat == "matte" or not style.blinds or pick >= HUNG or wide < 0.5 or b - a < 0.8:
            self.panel(p, q, a, b, colour, mat, out)
            return
        clear = tuple(min(c * self.rng.uniform(0.75, 1.3), 1.0) for c in style.glass)
        cloth = mix(style.glass, CLOTHS[self.rng.randrange(len(CLOTHS))], self.rng.uniform(0.65, 0.95))
        if pick < 0.6 * HUNG:
            cut = b - (b - a) * self.rng.choice((0.3, 0.45, 0.6, 0.8))
            self.panel(p, q, cut, b, cloth, "glass", out)
            self.panel(p, q, a, cut, clear, "glass", out)
        elif pick < 0.9 * HUNG:
            s = self.rng.uniform(0.18, 0.34)
            u, v = p + (np.asarray(q) - p) * s, q - (np.asarray(q) - p) * s
            for c, d, rgb in ((p, u, cloth), (u, v, clear), (v, q, cloth)):
                self.panel(c, d, a, b, rgb, "glass", out)
        else:
            cut = a + (b - a) * self.rng.uniform(0.15, 0.4)
            self.panel(p, q, cut, b, clear, "glass", out)
            self.panel(p, q, a, cut, (0.012, 0.012, 0.013), "matte", out)

    def walls(self, ring, z0: float, z1: float, style: Style, holes=(), skip=()) -> None:
        """Walls with windows all round an outline (and its courtyards). skip: numbers of the sides to leave out."""
        for loop in [anticlockwise(ring), *[anticlockwise(h)[::-1] for h in holes]]:
            for i, p in enumerate(loop):
                q = loop[(i + 1) % len(loop)]
                if i not in skip and np.hypot(*(q - p)) > 0.3:
                    self.wall(p, q, z0, z1, style)

    def wall(self, p, q, z0: float, z1: float, style: Style) -> None:
        """One wall from p to q, facing right of that direction, with whole storeys and whole bays fitted to it."""
        p, q = np.asarray(p, float), np.asarray(q, float)
        length = float(np.hypot(*(q - p)))
        rows = max(1, round((z1 - z0) / style.storey))
        if not self.near:
            self._far_wall(p, q, z0, z1, rows, style)
        elif length < style.bay * 0.6:
            self.panel(p, q, z0, z1, style.wall)
        else:
            {"punched": self._punched, "bands": self._bands, "curtain": self._curtain, "deck": self._deck}[style.kind](
                p, q, z0, (z1 - z0) / rows, rows, max(1, round(length / style.bay)), style)

    def _far_wall(self, p, q, z0, z1, rows, st) -> None:
        """Stripes of wall and glass in one plane: nothing stands proud, so nothing flickers from kilometres away."""
        glass = {"punched": st.win_w, "bands": 1.0, "curtain": 1.0, "deck": 1.0}[st.kind]
        share = {"curtain": 0.8, "deck": 0.55}.get(st.kind, st.win_h)
        pane = mix(st.wall, (0.03, 0.03, 0.03) if st.kind == "deck" else mix(st.glass, BLIND, st.blinds * 0.7), glass)
        mat = "glass" if st.kind in ("curtain", "bands") else "matte"
        rows = max(1, round(rows / st.far_storeys))
        h = (z1 - z0) / rows
        for k in range(rows):
            low = z0 + k * h
            self.panel(p, q, low, low + h * (1 - share), st.frame if st.kind == "curtain" else st.wall)
            self.panel(p, q, low + h * (1 - share), low + h, pane, mat)

    def _punched(self, p, q, z0, h, rows, bays, st) -> None:
        step = (q - p) / bays
        d = step / np.hypot(*step)
        back = np.array([-d[1], d[0]]) * st.depth
        lo, hi = (1 - st.win_w) / 2, (1 + st.win_w) / 2
        edge = mix(st.wall, (0, 0, 0), 0.2)
        for r in range(rows):
            low, a, b, high = z0 + r * h, z0 + r * h + st.sill * h, z0 + r * h + (st.sill + st.win_h) * h, z0 + (r + 1) * h
            self.panel(p, q, low, a, st.wall)
            self.panel(p, q, b, high, st.wall)
            self.panel(p, p + step * lo, a, b, st.wall)
            for k in range(bays):
                u, v = p + step * (k + lo), p + step * (k + hi)
                self.panel(v, p + step * (k + 1 + lo) if k < bays - 1 else q, a, b, st.wall)
                self.glazing(u + back, v + back, a, b, st)
                self.quad("matte", [(*u, a), (*v, a), (*(v + back), a), (*(u + back), a)], st.wall)             # sill
                self.quad("matte", [(*(u + back), b), (*(v + back), b), (*v, b), (*u, b)], edge)                # head
                self.quad("matte", [(*u, a), (*(u + back), a), (*(u + back), b), (*u, b)], edge)                # sides
                self.quad("matte", [(*(v + back), a), (*v, a), (*v, b), (*(v + back), b)], edge)

    def _fins(self, p, q, z0, z1, bays, st, out_from: float) -> None:
        """Upright bars on a glass wall, three faces each."""
        step = (q - p) / bays
        d = step / np.hypot(*step)
        n = np.array([d[1], -d[0]])
        for k in range(0, bays + 1, st.fin_every):
            c, w = p + step * k, d * st.fin * 0.5
            a, b = c - w + n * out_from, c + w + n * out_from
            a2, b2 = c - w + n * st.fin, c + w + n * st.fin
            for u, v in ((a, a2), (a2, b2), (b2, b)):
                self.quad("metal", [(*u, z0), (*v, z0), (*v, z1), (*u, z1)], st.frame)

    def _bands(self, p, q, z0, h, rows, bays, st) -> None:
        step = (q - p) / bays
        d = step / np.hypot(*step)
        back = np.array([-d[1], d[0]]) * st.depth
        for r in range(rows):
            low, a, b, high = z0 + r * h, z0 + r * h + st.sill * h, z0 + r * h + (st.sill + st.win_h) * h, z0 + (r + 1) * h
            self.panel(p, q, low, a, st.wall)
            self.panel(p, q, b, high, st.wall)
            self.quad("matte", [(*p, a), (*q, a), (*(q + back), a), (*(p + back), a)], st.wall)
            self.quad("matte", [(*(p + back), b), (*(q + back), b), (*q, b), (*p, b)], mix(st.wall, (0, 0, 0), 0.3))
            for k in range(bays):
                colour, mat = self.pane(st)
                self.panel(p + step * k + back, p + step * (k + 1) + back, a, b, colour, mat)
        if st.fin > 0:
            self._fins(p, q, z0, z0 + rows * h, bays, st, -st.depth)

    def _curtain(self, p, q, z0, h, rows, bays, st) -> None:
        step = (q - p) / bays
        for r in range(rows):
            low = z0 + r * h
            for k in range(bays):
                colour, mat = self.pane(st)
                self.panel(p + step * k, p + step * (k + 1), low + 0.22 * h, low + h, colour, mat)
            self.panel(p, q, low, low + 0.22 * h, st.frame, "metal")
        if st.fin > 0:
            self._fins(p, q, z0, z0 + rows * h, bays, st, 0.0)

    def _deck(self, p, q, z0, h, rows, bays, st) -> None:
        step = (q - p) / bays
        d = step / np.hypot(*step)
        back = np.array([-d[1], d[0]]) * 4.0  # the gap shows this much of the floor and ceiling inside
        dark = (0.02, 0.02, 0.022)
        for r in range(rows):
            low, a, high = z0 + r * h, z0 + (r + 1 - 0.55) * h, z0 + (r + 1) * h
            self.panel(p, q, low, a, st.wall)
            self.quad("matte", [(*p, a), (*q, a), (*(q + back), a), (*(p + back), a)], mix(st.wall, dark, 0.55))
            self.quad("matte", [(*(p + back), high), (*(q + back), high), (*q, high), (*p, high)], mix(st.wall, dark, 0.75))
            self.panel(p + back, q + back, a, high + DECK_LAP, dark)
            for u, v in ((p + d * 0.05, p + back + d * 0.05), (q + back - d * 0.05, q - d * 0.05)):  # its two ends, or you would see through the corner
                self.quad("matte", [(*u, a), (*v, a), (*v, high + DECK_LAP), (*u, high + DECK_LAP)], dark)
        for k in range(0, bays + 1, st.fin_every):
            c = p + step * k - back * 0.05
            self.panel(c - d * 0.3, c + d * 0.3, z0, z0 + rows * h, mix(st.wall, dark, 0.25), out=-0.3)

    # ---- tops
    def parapet(self, ring, z: float, height: float, rgb, thick: float = 0.4) -> None:
        """A low wall round a roof's edge."""
        ring = anticlockwise(ring)
        inner = inset(ring, thick)
        self.skin(ring, z, z + height, rgb)
        if not self.near:
            return
        for i in range(len(ring)):
            j = (i + 1) % len(ring)
            self.quad("matte", [(*ring[i], z + height), (*ring[j], z + height), (*inner[j], z + height), (*inner[i], z + height)], rgb)
            self.quad("matte", [(*inner[j], z), (*inner[i], z), (*inner[i], z + height), (*inner[j], z + height)], rgb)

    def roof_plant(self, ring, z: float, count: int = 6, height: float = 3.0, rgb=(0.36, 0.36, 0.35)) -> None:
        """Lift heads, fans and ducts: boxes of a few sizes that stand inside the roof's outline."""
        ring = np.asarray(ring, float)
        lo, hi = ring.min(0), ring.max(0)
        turn, size = longest_turn(ring), min(hi - lo)
        for _ in range(count * 6):
            if count == 0:
                return
            c = np.array([self.rng.uniform(lo[0], hi[0]), self.rng.uniform(lo[1], hi[1])])
            w, d, h = (self.rng.uniform(0.08, 0.2) * size for _ in range(3))
            foot = rect(w + 2, d + 2, c, turn)
            if all(inside(ring, p) for p in foot):
                shade = self.rng.uniform(0.75, 1.25)
                self.block(rect(w, d, c, turn), z, z + min(max(h, 1.2), height) * (0.6 + 0.3 * shade), tuple(v * shade for v in rgb))  # no two tops level: boxes that overlap would flicker
                count -= 1

    def roof_bits(self, ring, z: float, most: int = 40, holes=()) -> None:
        """What stands on any flat roof: packaged air conditioners on their curbs with the duct beside them, the plumbing's pipes, low
        skylights and a hatch, in rows along the building. ASSUMED sizes: a rooftop unit about 2.2 by 1.4 by 1.1 m, a vent 0.4 m high."""
        if not self.near:
            return
        ring = np.asarray(ring, float)
        turn = longest_turn(ring)
        c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
        way, side = np.array([c, s]), np.array([-s, c])
        lo, hi = (ring @ way).min(), (ring @ way).max()
        near, far = (ring @ side).min(), (ring @ side).max()
        spots = [(u, v) for u in np.arange(lo + 2.5, hi - 2.0, 6.0) for v in np.arange(near + 2.0, far - 1.5, 5.0)]
        self.rng.shuffle(spots)
        for u, v in spots[:most]:
            at = way * (u + self.rng.uniform(-1.2, 1.2)) + side * (v + self.rng.uniform(-0.8, 0.8))
            if not all(inside(ring, p) and not any(inside(np.asarray(h, float), p) for h in holes) for p in rect(4.6, 3.4, at, turn)):
                continue
            pick, grey = self.rng.random(), self.rng.uniform(0.42, 0.62)
            if pick < 0.24:
                self.box((*at, z), (2.5, 1.7, 0.25), (0.20, 0.20, 0.19), turn_deg=turn, under=False)
                self.box((*at, z + 0.25), (2.2, 1.4, self.rng.uniform(0.9, 1.2)), (grey, grey, 0.97 * grey), turn_deg=turn, under=False)
                fan = at + way * 0.45
                self.box((*fan, z + 1.0), (0.95, 0.95, 0.52), (0.07, 0.07, 0.07), turn_deg=turn, under=False)
                self.box((*(at - way * 1.75), z + 0.1), (1.3, 0.55, 0.5), (0.9 * grey,) * 3, turn_deg=turn, under=False)
            elif pick < 0.44:
                self.box((*at, z), (1.3, 1.3, 0.28), (0.55, 0.55, 0.53), turn_deg=turn, under=False)
                self.box((*at, z + 0.28), (1.1, 1.1, 0.14), (0.52, 0.57, 0.60), "glass", turn, under=False)
            elif pick < 0.50:
                self.box((*at, z), (1.0, 0.9, 0.55), (0.34, 0.33, 0.31), turn_deg=turn, under=False)
            else:
                for k in range(self.rng.randint(1, 3)):
                    p = at + way * (0.7 * k) + side * self.rng.uniform(-0.6, 0.6)
                    tall = self.rng.uniform(0.35, 0.75)
                    self.tube([(*p, z), (*p, z + tall)], 0.07, (0.30, 0.30, 0.30), "matte", 5)
                    self.box((*p, z + tall), (0.26, 0.26, 0.12), (0.45, 0.45, 0.44), turn_deg=turn)

    def sign(self, text: str, middle, facing_deg: float, height: float, rgb, mat: str = "matte", thick: float = 0.2, width: float | None = None, weight: str | None = None) -> None:
        """Letters standing upright with their middle at (x, y, z), seen from the facing direction (0 is east, 90
        north). height is the capitals'. width squeezes the line to that many metres."""
        if not self.near and height < 2.0:
            return
        curve = bpy.data.curves.new("sign", "FONT")
        curve.body, curve.align_x, curve.align_y, curve.resolution_u = text, "CENTER", "CENTER", 2 if self.near else 1
        curve.font = bpy.data.fonts.load(str(FONT), check_existing=True)
        curve.extrude = thick / 2 if self.near else 0.0
        obj = bpy.data.objects.new("sign", curve)
        bpy.context.scene.collection.objects.link(obj)
        mesh = obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh()
        co = np.array([v.co[:] for v in mesh.vertices])
        polys = [list(p.vertices) for p in mesh.polygons]
        obj.to_mesh_clear()
        bpy.data.objects.remove(obj)
        bpy.data.curves.remove(curve)
        grow = height / 0.714  # Open Sans capitals are 0.714 of its size (its OS/2 table)
        wide = width / (np.ptp(co[:, 0]) * grow) if width else 1.0
        f = math.radians(facing_deg)
        along, out = np.array([-math.sin(f), math.cos(f), 0.0]), np.array([math.cos(f), math.sin(f), 0.0])
        at = np.asarray(middle, float) + co[:, :1] * grow * wide * along + (co[:, 1:2] * grow) * np.array([0, 0, 1.0]) + co[:, 2:3] * out
        for poly in polys:
            self.quad(mat, at[poly], rgb)

    def triangles(self) -> int:
        return sum(len(c) - 2 for faces in self.faces.values() for c, _, _ in faces)


def inside(ring: np.ndarray, p) -> bool:
    a, b = ring, np.roll(ring, -1, axis=0)
    cross = (a[:, 1] > p[1]) != (b[:, 1] > p[1])
    if not cross.any():
        return False
    a, b = a[cross], b[cross]
    return bool((p[0] < a[:, 0] + (p[1] - a[:, 1]) * (b[:, 0] - a[:, 0]) / (b[:, 1] - a[:, 1])).sum() % 2)


# ------------------------------------------------------------------ to Blender and out

def material(name: str) -> bpy.types.Material:
    full = f"lm_{name}"
    if full in bpy.data.materials:
        return bpy.data.materials[full]
    rough, metal, glow = MATERIALS[name]
    mat = bpy.data.materials.new(full)
    if mat.node_tree is None or not mat.node_tree.nodes:
        mat.use_nodes = True
    nt = mat.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    colour = nt.nodes.new("ShaderNodeVertexColor")
    colour.layer_name = "Col"
    nt.links.new(colour.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value, bsdf.inputs["Metallic"].default_value = rough, metal
    if glow:
        bsdf.inputs["Emission Color"].default_value, bsdf.inputs["Emission Strength"].default_value = (1.0, 0.93, 0.8, 1.0), glow
    mat.use_backface_culling = True
    return mat


def to_object(m: Model) -> bpy.types.Object:
    """One mesh with a material slot per material used, colours and normals on its corners."""
    name = f"lm_{m.key}_{'near' if m.near else 'far'}"
    mesh = bpy.data.meshes.new(name)
    co, faces, mats, colours, normals = [], [], [], [], []
    for slot, (mat, rows) in enumerate(sorted(m.faces.items())):
        mesh.materials.append(material("concrete" if mat == "matte" and m.key in BARE else mat))
        for corners, rgb, ns in rows:
            first = len(co)
            co.extend(map(tuple, corners))
            faces.append(list(range(first, first + len(corners))))
            mats.append(slot)
            colours.extend([(*rgb, 1.0)] * len(corners))
            if ns is None:
                v = np.cross(corners[1] - corners[0], corners[2] - corners[0]) if len(corners) == 3 else np.cross(corners[2] - corners[0], corners[3] - corners[1])
                ns = [v / max(np.linalg.norm(v), 1e-12)] * len(corners)
            normals.extend(map(tuple, ns))
    mesh.from_pydata(co, [], faces)
    assert len(mesh.loops) == len(colours), "a face was dropped: two of its corners are the same"
    mesh.polygons.foreach_set("material_index", np.array(mats, np.int32))
    mesh.color_attributes.new("Col", "FLOAT_COLOR", "CORNER").data.foreach_set("color", np.array(colours, np.float32).ravel())
    mesh.polygons.foreach_set("use_smooth", np.ones(len(faces), bool))
    mesh.normals_split_custom_set(normals)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def export(obj: bpy.types.Object, path: Path) -> int:
    """Write one model; returns its triangles as counted in the file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fresh = path.with_suffix(".new.glb")  # the sim may be reading the old one
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    wanted = dict(filepath=str(fresh), export_format="GLB", use_selection=True, export_yup=True, export_texcoords=False, export_normals=True,
                  export_materials="EXPORT", export_vertex_color="MATERIAL", export_extras=True, export_apply=False, export_cameras=False,
                  export_lights=False, export_animations=False)
    known = bpy.ops.export_scene.gltf.get_rna_type().properties.keys()
    bpy.ops.export_scene.gltf(**{k: v for k, v in wanted.items() if k in known})
    raw = fresh.read_bytes()
    gltf = json.loads(raw[20:20 + struct.unpack_from("<I", raw, 12)[0]])
    prims = [p for me in gltf["meshes"] for p in me["primitives"]]
    assert all({"POSITION", "NORMAL", "COLOR_0"} <= set(p["attributes"]) for p in prims), "the colours or normals were not written"
    os.replace(fresh, path)
    return sum(gltf["accessors"][p["indices"]]["count"] for p in prims) // 3


def write_manifest() -> int:
    """landmarks.json from every entry in landmarks.d, both sides', so two builders never overwrite each other."""
    entries = [json.loads(p.read_text()) for p in sorted((OUT / "landmarks.d").glob("*.json"))]
    entries = [e for e in entries if all((OUT / Path(e[k]).name).is_file() for k in ("near", "far"))]
    fresh = OUT / f"landmarks.{os.getpid()}.tmp"
    fresh.write_text(json.dumps({"landmarks": entries}, indent=1) + "\n")
    os.replace(fresh, OUT / "landmarks.json")
    return len(entries)


REGISTRY: dict[str, dict] = {}


def landmark(key: str, refs: list[str], near_m: float = 700.0, show_m: float = 6000.0, hide: bool = True, hide_more=(), hide_meshes=()):
    """Register a landmark's drawing function. refs: pages or photos it was checked against. hide: whether the sim
    leaves out the plain buildings on its outlines. hide_more: more outlines, in the sim's own coordinates. hide_meshes: older
    meshes this one stands in for, by name or by material name."""
    def keep(draw):
        assert key not in REGISTRY, f"{key} is registered twice"
        REGISTRY[key] = dict(draw=draw, refs=refs, near_m=near_m, show_m=show_m, hide=hide, hide_more=list(hide_more), hide_meshes=list(hide_meshes))
        return draw
    return keep


def build(key: str, site: Site, shots: Path | None) -> None:
    spec = REGISTRY[key]
    counts, reach, objs = {}, 0.0, []
    for near in (True, False):
        m = Model(key, site, near)
        spec["draw"](m)
        obj = to_object(m)
        objs.append(obj)
        name = f"{key}.glb" if near else f"{key}_far.glb"
        counts[name] = export(obj, OUT / name)
        most = NEAR_TRIANGLES if near else FAR_TRIANGLES
        assert counts[name] <= most, f"{name} has {counts[name]:,} triangles; the most is {most:,}"
        co = np.array([v.co[:] for v in obj.data.vertices])
        reach = max(reach, float(np.hypot(co[:, 0], co[:, 1]).max()))
    entry = {"id": key, "name": site.raw["name"], "near": f"landmarks/{key}.glb", "far": f"landmarks/{key}_far.glb",
             "at": [*site.at.tolist(), site.ground], "radius": round(reach, 1), "nearM": spec["near_m"], "showM": spec["show_m"],
             "hide": ([p["outline"] for p in site.raw["parts"]] if spec["hide"] else []) + spec["hide_more"], "hideMeshes": spec["hide_meshes"], "refs": spec["refs"]}
    (OUT / "landmarks.d").mkdir(parents=True, exist_ok=True)
    fresh = OUT / "landmarks.d" / f"{key}.{os.getpid()}.tmp"  # put in place whole, as another builder may be reading the list
    fresh.write_text(json.dumps(entry) + "\n")
    os.replace(fresh, OUT / "landmarks.d" / f"{key}.json")
    print(f"[landmarks] {key}: {counts}, radius {reach:.0f} m", flush=True)
    if shots:
        for obj in objs:
            picture(obj, shots)
    for obj in objs:
        mesh = obj.data
        bpy.data.objects.remove(obj)
        bpy.data.meshes.remove(mesh)


# ------------------------------------------------------------------ pictures to judge them by

SHOT_TURNS = {"a": 215.0, "b": 35.0}  # the camera stands this way from the model, in degrees from east


def picture(obj: bpy.types.Object, folder: Path, size=(900, 900)) -> None:
    """Two quick pictures of a model in afternoon sun, from opposite corners."""
    scene = bpy.context.scene
    if "lm_sun" not in bpy.data.objects:
        sun = bpy.data.objects.new("lm_sun", bpy.data.lights.new("lm_sun", "SUN"))
        sun.data.energy, sun.rotation_euler = 3.5, (math.radians(58), 0, math.radians(-115))
        ground = bpy.data.meshes.new("lm_ground")
        ground.from_pydata([(-9e3, -9e3, 0), (9e3, -9e3, 0), (9e3, 9e3, 0), (-9e3, 9e3, 0)], [], [(0, 1, 2, 3)])
        for o in (sun, bpy.data.objects.new("lm_cam", bpy.data.cameras.new("lm_cam")), bpy.data.objects.new("lm_ground", ground)):
            scene.collection.objects.link(o)
        scene.world = bpy.data.worlds.new("lm_sky")
        scene.world.use_nodes = True
        next(n for n in scene.world.node_tree.nodes if n.type == "BACKGROUND").inputs[0].default_value = (0.45, 0.62, 0.85, 1.0)
        for engine in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
            try:
                scene.render.engine = engine
                break
            except TypeError:
                continue
        scene.view_settings.view_transform = "Standard"
    cam = bpy.data.objects["lm_cam"]
    scene.camera, cam.data.clip_end, cam.data.angle = cam, 50_000, math.radians(35)
    scene.render.resolution_x, scene.render.resolution_y = size
    for other in scene.objects:
        if other.name.startswith("lm_") and other.name.endswith(("_near", "_far")):
            other.hide_render = other is not obj
    box = np.array([obj.matrix_world @ Vector(c) for c in obj.bound_box])
    lo, hi = box.min(0), box.max(0)
    lo[2] = max(lo[2], 0.0)
    middle, span = (lo + hi) / 2, np.linalg.norm(hi - lo)
    folder.mkdir(parents=True, exist_ok=True)
    for tag, turn in SHOT_TURNS.items():
        a = math.radians(turn)
        cam.location = Vector(middle) + Vector((math.cos(a), math.sin(a), 0.28)) * span * 1.65
        cam.rotation_euler = (Vector(middle) - cam.location).to_track_quat("-Z", "Y").to_euler()
        scene.render.filepath = str(folder / f"{obj.name[3:]}_{tag}.png")
        bpy.ops.render.render(write_still=True)


def main(side: str) -> None:
    """Build the landmarks named after `--` (all of that side's when none is named). `--shots FOLDER` also takes
    pictures, and `--to FOLDER` writes the models there and leaves the game's own files alone."""
    global OUT
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    shots = Path(args[args.index("--shots") + 1]) if "--shots" in args else None
    names = [a for i, a in enumerate(args) if not a.startswith("--") and (i == 0 or args[i - 1] not in ("--shots", "--to"))]
    if "--to" in args:
        OUT = Path(args[args.index("--to") + 1]).resolve()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sites = json.loads((DATA / f"sites_{side}.json").read_text())
    failed = []
    for key in names or REGISTRY:  # one that fails is named at the end, and the others are still built
        try:
            build(key, Site(sites[key]), shots)
        except Exception:
            traceback.print_exc()
            failed.append(key)
    print(f"[landmarks] {write_manifest()} in {OUT}/landmarks.json", flush=True)
    assert not failed, f"not built: {', '.join(failed)}"


def check() -> None:
    """The kit's own test: Blender --background --python-exit-code 1 --python blender/landmark_kit.py"""
    square = rect(20, 10)
    assert np.allclose(np.ptp(inset(square, 2), axis=0), (16, 6)) and np.allclose(np.ptp(inset(square, -1), axis=0), (22, 12))
    assert len(simpler(np.array([(0, 0), (5, 0.1), (10, 0), (10, 10), (0, 10)]), 0.5)) == 4
    assert inside(square, (0, 0)) and not inside(square, (11, 0))
    site = Site({"name": "test", "at": [100.0, 50.0], "ground": 10.0, "parts": []})
    for kind in ("punched", "bands", "curtain", "deck"):
        for near in (True, False):
            m = Model("test", site, near)
            m.walls(square, 0, 34, Style(kind=kind))
            for corners, _, _ in (f for rows in m.faces.values() for f in rows):  # no upright face looks into the building
                v = np.cross(corners[1] - corners[0], corners[2] - corners[0])
                mid = corners.mean(0)
                flat_on = abs(v[2]) < 1e-6 and (abs(abs(mid[0]) - 10) < 0.02 or abs(abs(mid[1]) - 5) < 0.02) and np.linalg.norm(v) > 1
                assert not flat_on or v[0] * mid[0] / 100 + v[1] * mid[1] / 25 > 0, (kind, near, corners)
    m = Model("test", site, True)
    m.flat(square, 5, WHITE, holes=[rect(4, 4)])
    area = sum(np.linalg.norm(np.cross(c[1] - c[0], c[2] - c[0])) / 2 for c, _, _ in m.faces["matte"])
    assert abs(area - (200 - 16)) < 1e-6, area
    m.sign("BART", (0, 0, 10), 0, 3, WHITE)
    m.tube([(0, 0, 0), (0, 0, 9)], 1, WHITE)
    bars = Model("test", site, True)
    bars.tube([(0, 0, 0), (0, 0, 9)], 1, WHITE)
    bars.beam((0, 0, 0), (0, 0, 9), 2, WHITE)
    for c, _, _ in bars.faces["metal"]:  # bars and tubes look out
        assert np.cross(c[1] - c[0], c[2] - c[0]) @ (c.mean(0) * (1, 1, 0)) > 0, c
    deck = Model("test", site, True)
    deck.wall((0, 0), (20, 0), 0, 3, Style(kind="deck"))
    ends = [np.cross(c[1] - c[0], c[2] - c[0])[0] * (10 - c.mean(0)[0]) for c, _, _ in deck.faces["matte"] if np.ptp(c[:, 0]) < 1e-9 and np.ptp(c[:, 1]) > 3]
    assert len(ends) == 2 and min(ends) > 0, ends  # an open storey is closed at both ends, seen from inside it
    obj = to_object(m)
    assert len(obj.data.polygons) == sum(len(r) for r in m.faces.values())
    print("[landmarks] the kit's self-check passed")


if __name__ == "__main__":
    bpy.ops.wm.read_factory_settings(use_empty=True)
    check()
