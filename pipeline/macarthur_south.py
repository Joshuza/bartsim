"""The yard south of MacArthur's platforms: the two walks with railings, their stairs down the abutment, the
lamps beside them and the mouth of the concrete house, with the land under the bridges cut down to the street.

Places are s along the Red Line's track toward Richmond, l metres left of it, u metres over the drawn rail.
Sources:
  [OSM]    ways 1076899660 to 1076899671: the emergency walks (l 4.0 and 24.0, s 25036 to 25103), their stairs (s 25034 to
           25028), the cross walk at s 25028 and its stair at l 26, the house (s 25020 to 25027, l 17 to 24).
  [LIDAR]  USGS 3DEP CA_AlamedaCo_2_2021: the land between the tracks stands at rail level up to s 25032, a ledge 3.3 m
           under the rail reaches to s 25027, the street lies 6 m under it from there on. The house's roof is 2.1 m under it.
  [PHOTO]  Commons, "MacArthur station from flyover ramp 1" and "ramp 3", May 2019 (looked at only): grey railings of two
           bars, a post lamp with a white cap by each walk's ends, the stairs set into the abutment, a black opening over
           most of the house's street side, a red-brown roof edge.
  [GUESS]  sizes not listed above.

  tools/lidar/.venv/bin/python pipeline/macarthur_south.py OUT_DIR
Reads the live ground tile and bridge model, writes OUT_DIR/macarthur_south.glb, macarthur_south.json (its models.d entry),
near_s25000.glb and aerial_red_s24961.glb. Writes nothing live. Run it again after build_red_ground.py or build_red_aerial.py
made those two anew; on models it has already cut it stops.
"""
from __future__ import annotations

import json
import struct
import sys
from pathlib import Path

import numpy as np

from lay_signs import Glb

ROOT = Path(__file__).resolve().parents[1]
SF = ROOT / "assets" / "sf"
NAME = "macarthur_south"
STREET, LAND, LEDGE = 21.45, -0.80, -3.30  # NAVD88 m of the street; over the rail: the land between the tracks and the ledge
TOP_S, LEDGE_S, EASE = 25031.6, 25026.8, (25008.0, 25014.0)  # the abutment's upper and lower face; where the land comes down to the street
CUT_S, SIDES = 25034.6, (-2.3, 31.0)  # the land is cut from here south, between these
WALKS = {"east": (4.0, 5.85, -1), "west": (24.0, 22.6, 1)}  # a walk's l, its stair's l, the side of the nearer outer track
WALK_S, WALK_HALF, WALK_U = (25036.4, 25103.0), 0.62, -0.62
FEET = {"east": 8.9, "west": 19.8}  # l of the foot of the platform's own emergency steps
STAIR_S = (25034.4, 25028.4)
HOUSE = ((25020.2, 25026.9), (16.9, 24.4), 25.51)
CAP = (25016.0, 25019.4)  # the crosshead over the street
CAP_L, DECKS = (24.0, 25.32), ((-1.8, 1.8), (10.2, 18.3), (27.0, 30.6))

LINE = np.array(json.loads((SF / "centerline_red.json").read_text())["points"], float)
LINE = LINE[(LINE[:, 0] > 24900) & (LINE[:, 0] < 25200)]


def rail(s: float) -> float:
    return float(np.interp(s, LINE[:, 0], LINE[:, 3]))


def spot(s: float, l: float, z: float) -> np.ndarray:
    """s, l and a height as the game's x east, y up, z south."""
    at = lambda q: np.array([np.interp(q, LINE[:, 0], LINE[:, k]) for k in (1, 2)])  # noqa: E731
    way = at(s + 1) - at(s - 1)
    way /= np.hypot(*way)
    x, y = at(s) + np.array([-way[1], way[0]]) * l
    return np.array([x, z, -y])


def places(points: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """s and l of points in the game's axes."""
    x = np.stack([points[:, 0], -points[:, 2]], 1)
    k = np.linalg.norm(x[:, None] - LINE[None, :, 1:3], axis=2).argmin(1).clip(1, len(LINE) - 2)
    way = LINE[k + 1, 1:3] - LINE[k - 1, 1:3]
    way /= np.linalg.norm(way, axis=1)[:, None]
    d = x - LINE[k, 1:3]
    return LINE[k, 0] + (d * way).sum(1), way[:, 0] * d[:, 1] - way[:, 1] * d[:, 0]


class Shape:
    """Faces by material, with a picture laid on them in metres."""

    def __init__(self) -> None:
        self.faces: dict[str, list] = {}

    def quad(self, material: str, corners: list, out: np.ndarray, tile: float = 3.0) -> None:
        p = np.array(corners, float)
        normal = np.cross(p[1] - p[0], p[2] - p[0])
        if normal @ out < 0:
            p, normal = p[::-1], -normal
        normal /= np.linalg.norm(normal)
        along = p[1] - p[0] if abs(normal[1]) > 0.7 else np.cross([0.0, 1.0, 0.0], normal)
        along = along / np.linalg.norm(along)
        uv = np.stack([p @ along, p @ np.cross(normal, along)], 1)
        uv = (uv - np.floor(uv.min(0) / tile) * tile) / tile
        self.faces.setdefault(material, []).append((p, normal, uv))

    def solid(self, material: str, s: tuple, l: tuple, low, high, drop: str = "", step: float = 6.0) -> None:
        """A block between s, l and two heights; low and high: metres, or functions of s. drop: faces left out, of s- s+ l- l+ u- u+."""
        low, high = (h if callable(h) else (lambda s, h=h: h) for h in (low, high))
        n = max(1, int(np.ceil((s[1] - s[0]) / step)))
        cuts = np.linspace(*s, n + 1)
        for k, (a, b) in enumerate(zip(cuts, cuts[1:])):
            c = lambda q, w, h: spot(q, w, h(q))  # noqa: E731
            middle = np.mean([c(q, w, h) for q in (a, b) for w in l for h in (low, high)], 0)
            sides = {"l-": [c(a, l[0], low), c(b, l[0], low), c(b, l[0], high), c(a, l[0], high)],
                     "l+": [c(a, l[1], low), c(b, l[1], low), c(b, l[1], high), c(a, l[1], high)],
                     "u-": [c(a, l[0], low), c(b, l[0], low), c(b, l[1], low), c(a, l[1], low)],
                     "u+": [c(a, l[0], high), c(b, l[0], high), c(b, l[1], high), c(a, l[1], high)]}
            if k == 0:
                sides["s-"] = [c(a, l[0], low), c(a, l[1], low), c(a, l[1], high), c(a, l[0], high)]
            if k == n - 1:
                sides["s+"] = [c(b, l[0], low), c(b, l[1], low), c(b, l[1], high), c(b, l[0], high)]
            for side, corners in sides.items():
                if side not in drop.split():
                    self.quad(material, corners, np.mean(corners, 0) - middle)

    def bar(self, material: str, a: np.ndarray, b: np.ndarray, half: float) -> None:
        """A square bar between two points, open at its ends."""
        way = (b - a) / np.linalg.norm(b - a)
        one = np.cross(way, [0.0, 1.0, 0.0] if abs(way[1]) < 0.9 else [1.0, 0.0, 0.0])
        one *= half / np.linalg.norm(one)
        two = np.cross(way, one)
        for p, q in ((one, two), (two, -one), (-one, -two), (-two, one)):
            self.quad(material, [a + p + q, b + p + q, b + p - q, a + p - q], p)

    def railing(self, line: list[tuple], every: float = 2.4) -> None:
        """[PHOTO] two bars on posts over a line of (s, l, height of the floor)."""
        for (s0, l0, z0), (s1, l1, z1) in zip(line, line[1:]):
            long = float(np.hypot(s1 - s0, l1 - l0))
            n = max(1, round(long / every))
            foot = [spot(s0 + (s1 - s0) * k / n, l0 + (l1 - l0) * k / n, z0 + (z1 - z0) * k / n) for k in range(n + 1)]
            for k, p in enumerate(foot):
                self.bar("ms_rail", p, p + [0, 1.07, 0], 0.025)
                for up in (0.55, 1.05) if k else ():
                    self.bar("ms_rail", foot[k - 1] + [0, up, 0], p + [0, up, 0], 0.022)


def stair(shape: Shape, s: tuple[float, float], l: float, high: float, low: float, half: float = 0.6) -> None:
    """A concrete stair down toward the street with solid sides and a railing on each."""
    count = round((high - low) / 0.172)
    deep, rise = (s[0] - s[1]) / count, (high - low) / count
    for k in range(count - 1):
        a = s[0] - (k + 1) * deep
        shape.solid("ms_walk", (a, a + deep), (l - half, l + half), low, high - (k + 1) * rise, "u- s+ l- l+")
    slope = lambda up: lambda q: high + up - (s[0] - q) * (high - low) / (s[0] - s[1])  # noqa: E731
    for d in (-1, 1):
        shape.solid("ms_concrete", (s[1], s[0]), tuple(sorted((l + d * half, l + d * (half + 0.18)))), low, slope(0.22), "u-")
        edge = l + d * (half + 0.09)
        shape.railing([(s[0], edge, high + 0.2), (s[1], edge, low + 0.2)])


def lamp(shape: Shape, s: float, l: float, foot: float) -> None:
    """[PHOTO] a slim post with a lantern under a wide white cap."""
    p = spot(s, l, foot)
    shape.bar("ms_rail", p, p + [0, 3.0, 0], 0.04)
    for (r0, y0), (r1, y1), material in (((0.10, 3.0), (0.14, 3.28), "ms_glass"), ((0.30, 3.28), (0.05, 3.48), "ms_cap"), ((0.05, 3.281), (0.30, 3.28), "ms_cap")):
        for k in range(8):
            a, b = 2 * np.pi * k / 8, 2 * np.pi * (k + 1) / 8
            ring = lambda t, r, y: p + [r * np.cos(t), y, r * np.sin(t)]  # noqa: E731, B023
            out = np.array([np.cos((a + b) / 2), -5.0 if y0 > y1 else 0.3, np.sin((a + b) / 2)])
            shape.quad(material, [ring(a, r0, y0), ring(b, r0, y0), ring(b, r1, y1), ring(a, r1, y1)], out)


def yard() -> Shape:
    shape, over = Shape(), lambda u: lambda s: rail(s) + u
    lo, hi = SIDES
    # the abutment: land at rail level behind the upper face, the ledge, the lower face, and the walls that hold the land at the sides
    notches = sorted((l - 0.78, l + 0.78) for _, l, _ in WALKS.values())
    edges = [lo, *(x for pair in notches for x in pair), hi]
    for a, b in zip(edges[::2], edges[1::2]):
        shape.solid("ms_concrete", (TOP_S, CUT_S), (a, b), over(LEDGE - 0.1), over(LAND + 0.02), "u- s+")
    shape.solid("ms_concrete", (LEDGE_S, CUT_S), (lo, hi), STREET - 0.4, over(LEDGE), "u- s+ l- l+")
    for a, b in notches:
        shape.solid("ms_concrete", (CUT_S, CUT_S + 0.1), (a, b), over(LEDGE - 0.1), over(LAND + 0.02), "u- s+ l- l+")
    for d, l in ((-1, lo), (1, hi)):
        shape.solid("ms_concrete", (EASE[0], CUT_S), tuple(sorted((l, l + d * 0.3))), STREET - 0.6, over(LAND - 0.05), "u- s-")
    for name, (l, down, track) in WALKS.items():
        floor, (s0, s1) = over(WALK_U), WALK_S
        shape.solid("ms_walk", (s0 - 1.25, s1), (l - WALK_HALF, l + WALK_HALF), over(WALK_U - 0.3), floor, "u-")
        turn = tuple(sorted((l - track * WALK_HALF, down - track * 0.7)))  # to the stair's head
        shape.solid("ms_walk", (s0 - 2.0, s0 - 0.0), turn, over(WALK_U - 0.3), floor, "u-" + (" l-" if track < 0 else " l+"))
        foot = tuple(sorted((l - track * WALK_HALF, FEET[name])))  # to the platform's own steps
        shape.solid("ms_walk", (s1 - 1.2, s1), foot, over(WALK_U - 0.3), floor, "u-" + (" l-" if track < 0 else " l+"))
        z = lambda s: rail(s) + WALK_U  # noqa: E731
        near, far = l + track * (WALK_HALF - 0.05), l - track * (WALK_HALF - 0.05)
        shape.railing([(s1, near, z(s1)), (s0 - 1.2, near, z(s0 - 1.2))])
        shape.railing([(s1 - 1.25, far, z(s1)), (s0, far, z(s0)), (s0, down - track * 0.69, z(s0)), (STAIR_S[0], down - track * 0.69, z(s0))])
        shape.railing([(s0 - 1.2, near, z(s0)), (s0 - 1.2, down + track * 0.69, z(s0))])
        stair(shape, STAIR_S, down, z(STAIR_S[0]), rail(STAIR_S[1]) + LEDGE)
        for s in (25037.6, 25066.0, 25094.0):
            lamp(shape, s, l + track * 0.78, rail(s) + LAND)
    # the ledge's own railing, open where its stair goes down to the street [OSM]
    z = rail(LEDGE_S) + LEDGE
    shape.railing([(LEDGE_S + 0.1, 2.0, z), (LEDGE_S + 0.1, 25.2, z)])
    stair(shape, (LEDGE_S, 25019.4), 26.0, z, STREET + 0.02)
    # the bridge's crosshead over the street, one for each deck on its own column, as the photos show open air between the decks
    for a, b in DECKS:
        shape.solid("ms_concrete", (25016.8, 25018.4), (a, b), CAP_L[0], CAP_L[1])
        if a != DECKS[1][0]:  # the middle one stands on the column that is there
            m = (a + b) / 2
            shape.solid("ms_concrete", (25016.9, 25018.3), (m - 0.7, m + 0.7), STREET - 0.6, CAP_L[0], "u- u+")
    house(shape)
    return shape


def house(shape: Shape) -> None:
    """[PHOTO] the black mouth over most of the house's street side, and the red-brown edge round its flat roof."""
    (s0, s1), (l0, l1), top = HOUSE
    shape.solid("ms_dark", (s0 - 0.03, s0 + 0.05), (l0 + 0.85, l1 - 0.85), STREET - 0.1, top - 0.85, "u- s+")
    for s, l in (((s0 - 0.08, s0 + 0.12), (l0 - 0.08, l1 + 0.08)), ((s1 - 0.12, s1 + 0.08), (l0 - 0.08, l1 + 0.08)),
                 ((s0 + 0.12, s1 - 0.12), (l0 - 0.08, l0 + 0.12)), ((s0 + 0.12, s1 - 0.12), (l1 - 0.12, l1 + 0.08))):
        shape.solid("ms_roof_edge", s, l, top - 0.18, top + 0.10)


MATERIALS = {"ms_concrete": ((0.66, 0.66, 0.645), 0.9, True), "ms_walk": ((0.84, 0.835, 0.815), 0.9, True), "ms_rail": ((0.46, 0.47, 0.47), 0.55, False),
             "ms_dark": ((0.012, 0.012, 0.013), 0.95, False), "ms_roof_edge": ((0.13, 0.050, 0.036), 0.85, False),
             "ms_cap": ((0.75, 0.75, 0.73), 0.6, False), "ms_glass": ((0.55, 0.55, 0.50), 0.4, False)}


def model(shape: Shape, picture: tuple[bytes, str]) -> bytes:
    """The faces as one binary glTF round their own middle, one part a material."""
    middle = np.concatenate([p for faces in shape.faces.values() for p, _, _ in faces]).mean(0).round()
    blob, views, reads, parts = bytearray(), [], [], []

    def add(data: bytes, **view) -> int:
        views.append({"buffer": 0, "byteOffset": len(blob), "byteLength": len(data), **view})
        blob.extend(data + b"\0" * (-len(data) % 4))
        return len(views) - 1

    def read(values: np.ndarray, kind: str, component: int, target: int, **more) -> int:
        reads.append({"bufferView": add(values.tobytes(), target=target), "componentType": component, "count": len(values), "type": kind, **more})
        return len(reads) - 1

    for k, name in enumerate(MATERIALS):
        faces = shape.faces[name]
        p = np.concatenate([f[0] for f in faces]).astype(np.float64) - middle
        p = p.astype(np.float32)
        normal = np.concatenate([np.repeat(f[1][None], 4, 0) for f in faces]).astype(np.float32)
        tri = (np.arange(len(faces))[:, None] * 4 + np.array([0, 1, 2, 0, 2, 3])).astype(np.uint32).reshape(-1, 1)
        attributes = {"POSITION": read(p, "VEC3", 5126, 34962, min=p.min(0).tolist(), max=p.max(0).tolist()), "NORMAL": read(normal, "VEC3", 5126, 34962)}
        if MATERIALS[name][2]:
            attributes["TEXCOORD_0"] = read(np.concatenate([f[2] for f in faces]).astype(np.float32), "VEC2", 5126, 34962)
        parts.append({"attributes": attributes, "indices": read(tri, "SCALAR", 5125, 34963), "material": k})
    image = add(picture[0])
    materials = [{"name": name, "pbrMetallicRoughness": {"baseColorFactor": [*rgb, 1], "metallicFactor": 0, "roughnessFactor": rough,
                                                         **({"baseColorTexture": {"index": 0}} if textured else {})}} for name, (rgb, rough, textured) in MATERIALS.items()]
    doc = {"asset": {"version": "2.0", "generator": "pipeline/macarthur_south.py"}, "scene": 0, "scenes": [{"nodes": [0]}],
           "nodes": [{"name": NAME, "mesh": 0, "translation": middle.tolist()}], "meshes": [{"name": NAME, "primitives": parts}], "materials": materials,
           "textures": [{"source": 0, "sampler": 0}], "samplers": [{"magFilter": 9729, "minFilter": 9987, "wrapS": 10497, "wrapT": 10497}],
           "images": [{"name": "board_formed_concrete", "mimeType": picture[1], "bufferView": image}],
           "accessors": reads, "bufferViews": views, "buffers": [{"byteLength": len(blob)}]}
    text = json.dumps(doc, separators=(",", ":")).encode()
    text += b" " * (-len(text) % 4)
    return struct.pack("<III", 0x46546C67, 2, 28 + len(text) + len(blob)) + struct.pack("<II", len(text), 0x4E4F534A) + text + struct.pack("<II", len(blob), 0x004E4942) + bytes(blob)


# ================================================================ the land and the bridge that were there

def split(polygon: np.ndarray, value: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """A convex polygon (rows of numbers) cut where value is 0: the part below and the part above."""
    below, above = [], []
    for k in range(len(polygon)):
        p, q, a, b = polygon[k], polygon[(k + 1) % len(polygon)], value[k], value[(k + 1) % len(polygon)]
        if a <= 0:
            below.append(p)
        if a >= 0:
            above.append(p)
        if a * b < 0:
            cut = p + (q - p) * a / (a - b)
            below.append(cut)
            above.append(cut)
    return np.array(below), np.array(above)


def cut_land(glb: Glb) -> int:
    """Every ground and street triangle in the yard comes down to the street; what stays is cut along the yard's edge."""
    moved = 0
    for mesh in glb.json["meshes"]:
        for part in mesh["primitives"]:
            keys = list(part["attributes"])
            cols = [glb.read(part["attributes"][k]).astype(np.float64) for k in keys]
            at = np.cumsum([0, *(c.shape[1] for c in cols)])
            rows, order = np.hstack(cols), glb.read(part["indices"]).reshape(-1, 3)
            y = at[keys.index("POSITION")] + 1
            floor = STREET - (0 if "street" in glb.json["materials"][part["material"]]["name"] else 0.04)  # the bare land goes under the paving laid on it
            points = rows[:, y - 1:y + 2]
            close = np.linalg.norm(points[order].mean(1)[:, [0, 2]] - spot(25020, 14, 0)[[0, 2]], axis=1) < 120
            inside = np.zeros(len(order), bool)
            s, l = places(points[order[close]].reshape(-1, 3))
            s, l = s.reshape(-1, 3), l.reshape(-1, 3)
            inside[close] = (s.max(1) > EASE[0]) & (s.min(1) < CUT_S) & (l.max(1) > SIDES[0]) & (l.min(1) < SIDES[1])
            if not inside.any():
                continue
            new = []
            for tri in order[inside]:
                pieces = [rows[tri]]
                for axis, edge in ((0, EASE[0]), (0, EASE[1]), (0, CUT_S), (1, SIDES[0]), (1, SIDES[1])):
                    pieces = [half for piece in pieces for half in split(piece, places(piece[:, y - 1:y + 2])[axis] - edge) if len(half) > 2]
                for piece in pieces:
                    piece = piece.copy()
                    s, l = places(piece[:, y - 1:y + 2])
                    if EASE[0] < s.mean() < CUT_S and SIDES[0] < l.mean() < SIDES[1]:
                        share = ((s - EASE[0]) / (EASE[1] - EASE[0])).clip(0, 1)
                        lift = piece[:, y] - np.minimum(piece[:, y], floor)
                        moved += bool((lift * share).max() > 0.05)
                        piece[:, y] -= lift * share
                    new += [piece[[0, k, k + 1]] for k in range(1, len(piece) - 1)]
            new = np.concatenate(new)
            all_rows = np.vstack([rows, new])
            count = len(all_rows)
            kind = np.uint32 if count > 65535 else glb.read(part["indices"]).dtype
            order = np.concatenate([order[~inside].reshape(-1), np.arange(len(rows), count)]).astype(kind).reshape(-1, 1)
            for k, key in enumerate(keys):
                part["attributes"][key] = glb.add(part["attributes"][key], all_rows[:, at[k]:at[k + 1]].astype(cols_type(glb, part, key)), 34962)
            part["indices"] = glb.add(part["indices"], order, 34963)
    return moved


def cols_type(glb: Glb, part: dict, key: str) -> np.dtype:
    return glb.read(part["attributes"][key]).dtype


def cut_crosshead(glb: Glb) -> int:
    """The one crosshead from side to side goes; yard() has one under each deck."""
    gone = 0
    for part in (p for m in glb.json["meshes"] for p in m["primitives"]):
        points, order = glb.read(part["attributes"]["POSITION"]), glb.read(part["indices"]).reshape(-1, 3)
        corners = points[order]
        close = np.linalg.norm(corners.mean(1)[:, [0, 2]] - spot(25017.6, 14, 0)[[0, 2]], axis=1) < 25
        s, _ = places(corners[close].reshape(-1, 3))
        s = s.reshape(-1, 3)
        head = np.zeros(len(order), bool)
        high = corners[close][..., 1]
        head[close] = (s.min(1) > CAP[0]) & (s.max(1) < CAP[1]) & (high.min(1) > 23.8) & (high.max(1) < 25.6)
        if head.any():
            gone += int(head.sum())
            part["indices"] = glb.add(part["indices"], order[~head].reshape(-1, 1), 34963)
    return gone


def squeeze(glb: Glb) -> None:
    """Leaves out the buffer views nothing uses any more."""
    used = sorted({a["bufferView"] for a in used_reads(glb)} | {i["bufferView"] for i in glb.json.get("images", [])})
    body, views = bytearray(), []
    for k in used:
        v = glb.json["bufferViews"][k]
        start = v.get("byteOffset", 0)
        views.append({**v, "byteOffset": len(body)})
        body += glb.body[start:start + v["byteLength"]] + b"\0" * (-v["byteLength"] % 4)
    turn = {old: new for new, old in enumerate(used)}
    for a in used_reads(glb):
        a["bufferView"] = turn[a["bufferView"]]
    for i in glb.json.get("images", []):
        i["bufferView"] = turn[i["bufferView"]]
    glb.json["bufferViews"], glb.body = views, body


def used_reads(glb: Glb) -> list[dict]:
    """The accessors in use; the others are taken out, so that each view is renumbered once."""
    parts = [p for m in glb.json["meshes"] for p in m["primitives"]]
    used = sorted({k for p in parts for k in (p["indices"], *p["attributes"].values())})
    turn = {old: new for new, old in enumerate(used)}
    for p in parts:
        p["indices"], p["attributes"] = turn[p["indices"]], {key: turn[k] for key, k in p["attributes"].items()}
    glb.json["accessors"] = [glb.json["accessors"][k] for k in used]
    return glb.json["accessors"]


def main() -> None:
    out = Path(sys.argv[1]).resolve()
    assert out != SF and SF not in out.parents, "a trial folder, not the live one"
    out.mkdir(parents=True, exist_ok=True)
    ground, bridge = Glb(SF / "ground_red" / "near_s25000.glb"), Glb(SF / "aerial_red_s24961.glb")
    image = bridge.json["images"][bridge.json["textures"][bridge.json["materials"][0]["pbrMetallicRoughness"]["baseColorTexture"]["index"]]["source"]]
    view = bridge.json["bufferViews"][image["bufferView"]]
    picture = bytes(bridge.body[view.get("byteOffset", 0):view.get("byteOffset", 0) + view["byteLength"]]), image["mimeType"]
    moved, gone = cut_land(ground), cut_crosshead(bridge)
    assert moved and gone, f"nothing to cut (land {moved}, crosshead {gone}): these models are cut already"
    for glb, name in ((ground, "near_s25000.glb"), (bridge, "aerial_red_s24961.glb")):
        squeeze(glb)
        glb.write(out / name)
    shape = yard()
    (out / f"{NAME}.glb").write_bytes(model(shape, picture))
    entry = {"url": f"sf/{NAME}.glb", "kind": "above_ground", "route": "red", "name": "The yard south of MacArthur: walks, stairs and the concrete house", "s0": 25000.0, "s1": 25110.0}
    (out / f"{NAME}.json").write_text(json.dumps(entry, indent=1) + "\n")
    print(f"land {moved} pieces down, crosshead {gone} triangles out, yard {sum(map(len, shape.faces.values())) * 2} triangles, picture {len(picture[0])} bytes")


if __name__ == "__main__":
    main()
