"""The shapes of the Bay Area trees and shrubs beside the line, as plain arrays (no bpy), so
blender/above_ground_trees.py can turn them into meshes and a test can check them without Blender.

How a crown is made. The Cab Cam shows dense, dark, rounded masses nearly to the ground, with no sky
showing through:
  lobes   a crown is a dozen or so overlapping lumps set inside the kind's outline (KINDS profile).
  heart   one small closed body of shaded leaves deep in the crown, so the sky never shows through it. Nothing
          of it reaches the crown's surface, where its flat faces showed.
  sprays  over and through each lobe lie folded cards, each a drawn spray of hundreds of small leaves
          (pipeline/open_air_textures.py), facing out of the lobe and tilted at random; and some stand on
          edge (fins), poking out past it, so the crown's outline is ragged from every side. The sim fades a
          card out as it turns edge on (sim/src/textures.js), where it read as a brush stroke.
  light   every normal points out of the crown, partly out of its own lobe, so a crown is lit as one
          soft lumpy volume. Each vertex colour is darker inside the crown and under each lobe, where
          less of the sky reaches.
A kind has two versions: the near one, and a far one (about a quarter of the triangles) for the
trees that stand far enough out from the track that the cab never sees them close (FAR_M).

Everything on a tree reads one picture, leaf_<kind>.png, cut into parts (ATLAS): three sprays, a patch of
leaves without a gap for the hulls, and bark. So a tree model is one mesh with one material, one draw call.

  python3 blender/tree_shapes.py     checks every model and prints its triangles (needs numpy)
"""
from __future__ import annotations

import math
from typing import NamedTuple

import numpy as np

MODEL_H = 10.0        # every model is built 10 m tall and scaled to its crown
COVER_MODEL_H = 1.0   # ground cover is built 1 m tall and placed 0.6 to 1.8 m
ASPECTS = (1.3, 2.2, 3.6)  # crown shapes the models are built at: height over crown radius
FAR_M = 35.0          # trees standing farther than this from the track take the far version
REACH = 1.15          # nothing on a tree stands farther out than this many crown radii
SPLIT_MIN_H, SPLIT_SHARE = 8.0, 0.6  # a crown within this share of a taller tree's drawn radius is part of that tree (one_each)

# Parts of leaf_<kind>.png as (u0, v0, u1, v1), v up: three sprays, the gapless leaves and the bark.
ATLAS = {"spray": ((0.0, 0.5, 0.5, 1.0), (0.5, 0.5, 1.0, 1.0), (0.0, 0.0, 0.5, 0.5)),
         "dense": (0.52, 0.02, 0.86, 0.48), "bark": (0.89, 0.02, 0.99, 0.48)}
BARK_M = 3.0          # the bark part stands for this much trunk, up the tree

# Per kind (after the sources in above_ground_trees.py and the Cab Cam's frames; numbers ASSUMED, set by eye):
#   base     crown bottom as a fraction of the height
#   profile  the crown's outline: (share of the way up the crown, radius over the crown radius), bottom to top
#   lobes    lumps in the crown at each of ASPECTS, near and far version
#   size     a lobe's radius over the crown radius; flat: its height over its width
#   cards    sprays lying on a lobe, near and far; fins: sprays standing out of it, near and far; card: spray width over the lobe's radius
#   core     the heart's radius over the outline's
#   spin     how far a spray may turn from hanging upright, degrees
#   ao       how dark the crown's inside and undersides get (0 none, 1 black)
#   trunk    trunk radius over height; limbs: bare limbs seen under and in the crown, near version
ROUND = ((0.0, 0.45), (0.18, 0.85), (0.42, 1.0), (0.7, 0.86), (0.9, 0.5), (1.0, 0.15))
KINDS = {
    # Coast live oak: a low, wide, dense dome (Wikipedia, Quercus agrifolia).
    "oak": dict(base=0.10, profile=((0.0, 0.7), (0.2, 0.97), (0.45, 1.0), (0.7, 0.85), (0.9, 0.5), (1.0, 0.2)),
                lobes=((12, 13, 15), (5, 6, 7)), size=0.46, flat=0.80, cards=(9, 5), fins=(3, 2), card=1.45, core=0.50, spin=180, ao=0.42, trunk=0.035, limbs=3),
    "street": dict(base=0.20, profile=ROUND, lobes=((12, 13, 15), (5, 6, 7)), size=0.44, flat=0.85, cards=(10, 5), fins=(3, 2), card=1.25, core=0.42,
                   spin=180, ao=0.38, trunk=0.024, limbs=4),
    # Monterey cypress: a few heavy level decks of foliage, widest near the top, flat-topped.
    "cypress": dict(base=0.14, profile=((0.0, 0.5), (0.25, 0.85), (0.6, 1.0), (0.85, 0.85), (1.0, 0.45)),
                    lobes=((12, 14, 16), (6, 7, 8)), size=0.50, flat=0.42, cards=(8, 5), fins=(3, 2), card=1.4, core=0.42, spin=25, ao=0.46, trunk=0.038, limbs=5),
    # Monterey pine: tiers on a straight trunk, broad below, rounded on top.
    "pine": dict(base=0.16, profile=((0.0, 0.75), (0.2, 1.0), (0.5, 0.85), (0.8, 0.55), (1.0, 0.14)),
                 lobes=((13, 15, 17), (6, 7, 8)), size=0.44, flat=0.58, cards=(8, 5), fins=(3, 2), card=1.45, core=0.42, spin=40, ao=0.44, trunk=0.026, limbs=3),
    # Blue gum: tall and open, the foliage in hanging clumps; the pale trunk shows below and between them.
    # The lowest leafy lidar return sits at a median 0.39 of such a crown's height, quartile 0.28;
    # the film's windrows are green nearly to the ground.
    "eucalyptus": dict(base=0.20, profile=((0.0, 0.5), (0.2, 0.75), (0.5, 0.95), (0.75, 1.0), (0.92, 0.7), (1.0, 0.3)),
                       lobes=((12, 14, 16), (6, 7, 8)), size=0.56, flat=1.05, cards=(8, 6), fins=(3, 1), card=1.3, core=0.62, spin=60, ao=0.36, trunk=0.022, limbs=5),
    "shrub": dict(base=0.0, profile=((0.0, 0.85), (0.3, 1.0), (0.65, 0.85), (1.0, 0.35)),
                  lobes=((8, 8, 8), (4, 4, 4)), size=0.50, flat=0.85, cards=(8, 5), fins=(3, 2), card=1.4, core=0.52, spin=180, ao=0.4, trunk=0.0, limbs=0),
    # Low growth on the slopes and verges (the film's bushes and weeds beside the line).
    "groundcover": dict(base=0.0, profile=((0.0, 0.8), (0.4, 1.0), (1.0, 0.4)), lobes=((3, 3, 3), (3, 3, 3)), size=0.62, flat=0.75, cards=(5, 5), fins=(2, 2),
                        card=1.6, core=0.00, spin=180, ao=0.35, trunk=0.0, limbs=0),
}
HEART_SHADE = 0.4  # the heart lies behind the sprays, in their shade
COVER_CARDS = (14, 9)  # sprays over the heart, near and far version
WOOD_SHADE = 0.62  # bark stands in its own crown's shade
PALM_FRONDS, PALM_JOINTS = 20, 4
WEED_CARDS = 4


class Shape(NamedTuple):
    """One mesh: vertices, their uv, normals and colours (linear grey), and triangles."""
    verts: np.ndarray
    uvs: np.ndarray
    normals: np.ndarray
    shade: np.ndarray
    tris: np.ndarray


def joined(parts: list[Shape]) -> Shape:
    start = np.cumsum([0] + [len(p.verts) for p in parts[:-1]])
    return Shape(*(np.concatenate([p[k] for p in parts]) for k in range(4)), np.concatenate([p.tris + s for p, s in zip(parts, start)]))


def unit(v: np.ndarray) -> np.ndarray:
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-9)


def in_part(part: tuple, uv: np.ndarray) -> np.ndarray:
    u0, v0, u1, v1 = part
    return np.array([u0, v0]) + uv * np.array([u1 - u0, v1 - v0])


def frame(axis: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Two unit vectors square to axis and to each other, the second as near to straight up as it can be."""
    side = unit(np.cross([0.0, 0.0, 1.0] if abs(axis[2]) < 0.97 else [1.0, 0.0, 0.0], axis))
    return side, np.cross(axis, side)


# ------------------------------------------------------------ parts of a tree

def tube(a: np.ndarray, b: np.ndarray, r0: float, r1: float, sides: int) -> Shape:
    """A tapered open tube from a to b in bark, at most BARK_M of it a joint."""
    axis = unit(np.asarray(b, float) - a)
    side, other = frame(axis)
    length = float(np.linalg.norm(np.asarray(b) - a))
    turn = 2 * math.pi * np.arange(sides + 1) / sides
    out = np.cos(turn)[:, None] * side + np.sin(turn)[:, None] * other
    u = np.abs(2 * np.arange(sides + 1) / sides - 1)  # there and back, so the bark meets itself
    verts = np.vstack([a + r0 * out, b + r1 * out])
    uv = np.column_stack([np.tile(u, 2), np.repeat([0.0, min(length / BARK_M, 1.0)], sides + 1)])
    k, n = np.arange(sides), sides + 1
    tris = np.vstack([np.column_stack([k, k + 1, k + 1 + n]), np.column_stack([k, k + 1 + n, k + n])])
    return Shape(verts, in_part(ATLAS["bark"], uv), np.vstack([out, out]), np.full(len(verts), WOOD_SHADE), tris)


def body(rings: list[tuple[float, float]], centre: np.ndarray, sides: int, rng) -> Shape:
    """A closed body of gapless leaves: rings of (height, radius) about centre, the first and last of them points.
    Every face takes its own patch of the leaves, all of it: shared round the body, the picture came out as a single
    column of pixels pulled across one face in five."""
    (z0, _), *rings, (z1, _) = rings
    verts = [centre + [0, 0, z0]]
    for j, (z, r) in enumerate(rings):
        turn = 2 * math.pi * (np.arange(sides) + 0.5 * (j % 2)) / sides
        rr = r * rng.uniform(0.6, 1.15, sides)  # ragged, so it never reads as a ball
        verts += list(centre + np.column_stack([rr * np.cos(turn), rr * np.sin(turn), np.full(sides, z)]))
    verts.append(centre + [0, 0, z1])
    tris, last = [], len(verts) - 1
    for k in range(sides):
        nxt = (k + 1) % sides
        tris.append([0, 1 + nxt, 1 + k])
        for j in range(len(rings) - 1):
            lo, hi = 1 + j * sides, 1 + (j + 1) * sides
            tris += [[lo + k, lo + nxt, hi + k], [lo + nxt, hi + nxt, hi + k]]
        tris.append([last, last - sides + k, last - sides + nxt])
    verts = np.array(verts)[np.array(tris).ravel()]
    patch = np.tile([(0.0, 0.0), (1.0, 0.0), (0.5, 1.0)], (len(tris), 1))
    return Shape(verts, in_part(ATLAS["dense"], patch), unit(verts - centre), np.ones(len(verts)), np.arange(len(verts)).reshape(-1, 3))


def spray(at: np.ndarray, facing: np.ndarray, width: float, spin: float, part: tuple, flip: bool, fold: float = 0.2) -> Shape:
    """One card carrying a drawn spray: two triangles folded along the diagonal, two corners set back by fold
    of its width, so it is never seen as a flat sheet. Its top points up the tree, turned by spin."""
    side, up = frame(facing)
    side, up = math.cos(spin) * side + math.sin(spin) * up, -math.sin(spin) * side + math.cos(spin) * up
    corners = np.array([(-0.5, -0.5), (0.5, -0.5), (0.5, 0.5), (-0.5, 0.5)])
    verts = at + width * (corners[:, :1] * side + corners[:, 1:] * up)
    verts[[1, 3]] -= fold * width * facing
    uv = corners + 0.5
    if flip:
        uv = np.column_stack([1 - uv[:, 0], uv[:, 1]])
    return Shape(verts, in_part(part, uv), np.tile(facing, (4, 1)), np.ones(4), np.array([[0, 1, 2], [0, 2, 3]]))


# ------------------------------------------------------------ one tree

def outline(p: dict, share: float) -> float:
    return float(np.interp(share, *np.array(p["profile"]).T))


def lobes_of(p: dict, n: int, H: float, R: float, rng) -> list[tuple[np.ndarray, float]]:
    """(middle, radius) of each lump: spread evenly up the crown and round it by the golden angle, just
    inside its outline. The last one closes the top."""
    base = p["base"] * H
    # Tall narrow crowns need bigger lumps than their radius gives, or a ladder of balls shows.
    size = min(p["size"] * R * max(1.0, (H - base) / (n * 0.42 * p["size"] * R * 2 * p["flat"])) ** 0.5, 0.58 * R)
    out = []
    for k in range(n):
        share = (k + 0.5) / n
        wide = outline(p, share) * R
        r = size * (0.42 + 0.58 * wide / R) * rng.uniform(0.72, 1.18)
        z = np.clip(base + share * (H - base), base + 0.8 * r * p["flat"], H - 0.95 * r * p["flat"])
        away = max(0.0, wide - r) * rng.uniform(0.6, 1.12) * (0.35 if k == n - 1 else 1.0)
        turn = k * 2.39996 + rng.uniform(-0.35, 0.35)
        out.append((np.array([away * math.cos(turn), away * math.sin(turn), z]), r))
    return out


def lit(shape: Shape, p: dict, H: float, R: float, lobe: tuple | None, inside: float) -> Shape:
    """The shape with the crown's normals and shading (see the top of this file). inside: how much darker than a
    spray at the same place (a hull)."""
    base = p["base"] * H
    mid = np.array([0.0, 0.0, base + 0.42 * (H - base)])
    crown_out = (shape.verts - mid) / np.array([R, R, 0.58 * (H - base)])
    out = unit(crown_out)
    under, sunk = 0.5, 0.35
    if lobe is not None:
        c, r = lobe
        own = unit((shape.verts - c) / np.array([r, r, r * p["flat"]]))
        out = unit(0.38 * out + 0.62 * own + np.array([0, 0, 0.12]))
        under = np.clip(0.5 - 0.5 * own[:, 2], 0, 1)
        sunk = np.clip(1.25 - np.linalg.norm((shape.verts - c) / np.array([r, r, r * p["flat"]]), axis=1), 0, 1)  # in the gaps between lumps
    deep = np.clip(1 - np.linalg.norm(crown_out, axis=1), 0, 1)
    low = np.clip(1 - (shape.verts[:, 2] - base) / (H - base), 0, 1)
    dark = p["ao"] * (0.6 * deep + 0.95 * under + 0.35 * low + 0.6 * sunk)
    return shape._replace(normals=out, shade=np.clip(1.15 - dark, 0.22, 1.0) * inside)


def over_heart(p: dict, H: float, R: float, count: int, rng) -> list[Shape]:
    """Sprays round the heart from its foot to its top, so it stays hidden where the lobes leave a gap."""
    base, out = p["base"] * H, []
    for k in range(count):
        share, turn = 0.08 + 0.84 * (k + 0.5) / count, k * 2.39996 + rng.uniform(-0.3, 0.3)
        d = np.array([math.cos(turn), math.sin(turn), rng.uniform(-0.1, 0.35)])
        wide = outline(p, share) * R
        at = np.array([0.0, 0.0, base + share * (H - base)]) + 0.66 * wide * d * [1, 1, 0]
        card = spray(at, unit(d + rng.normal(0, 0.18, 3)), 1.15 * wide + 0.1 * (H - base), math.radians(rng.uniform(-p["spin"], p["spin"])),
                     ATLAS["spray"][rng.integers(3)], bool(rng.integers(2)))
        out.append(lit(card, p, H, R, None, rng.uniform(0.7, 0.85)))
    return out


def within(shape: Shape, H: float, R: float) -> Shape:
    """The shape pulled in to REACH of the crown radius and to the ground and the tree's top, so a tree keeps the room the plan gave it."""
    v = shape.verts.copy()
    far = np.hypot(v[:, 0], v[:, 1])
    v[:, :2] *= np.minimum(1.0, REACH * R / np.maximum(far, 1e-9))[:, None]
    v[:, 2] = np.clip(v[:, 2], -0.04 * H, 1.03 * H)
    return joined([shape._replace(verts=v), corners(H, R)])


def corners(H: float, R: float) -> Shape:
    """Two specks of a millimetre, clear in the picture, at opposite corners of the room a tree may take. Packing for the web
    (sim/scripts/optimize-models.mjs) rounds each model's points to a grid of its own box. With one box for the near, far and
    speck model of a tree they share that grid, so the sim can draw one in place of another at the right size."""
    wide, specks = REACH * R, []
    for at, into in (((-wide, -wide, -0.04 * H), 0.001), ((wide, wide, 1.03 * H), -0.001)):
        verts = np.array(at) + into * np.array([(0.0, 0.0, 0.0), (1.0, 1.0, 0.0), (1.0, 0.0, 1.0)])
        specks.append(Shape(verts, np.full((3, 2), 0.002), np.tile([0.0, 0.0, 1.0], (3, 1)), np.ones(3), np.array([[0, 1, 2]])))
    return joined(specks)


def tree(kind: str, aspect: float, seed: int, far: bool = False) -> Shape:
    """One tree MODEL_H tall with crown radius MODEL_H / aspect."""
    p = KINDS[kind]
    rng = np.random.default_rng(seed)
    H = COVER_MODEL_H if kind == "groundcover" else MODEL_H
    R, base = H / aspect, p["base"] * H
    n = p["lobes"][int(far)][int(np.argmin([abs(a - aspect) for a in ASPECTS]))]
    lobes = lobes_of(p, n, H, R, rng)
    parts = []
    if p["core"]:
        heart = [(base + s * (H - base), p["core"] * outline(p, s) * R * wide) for s, wide in ((0.12, 0), (0.38, 1), (0.66, 1), (0.88, 0))]
        parts.append(lit(body(heart, np.zeros(3), 5, rng), p, H, R, None, HEART_SHADE))
        parts += over_heart(p, H, R, COVER_CARDS[int(far)], rng)
    for c, r in lobes:
        lying, fins = p["cards"][int(far)], p["fins"][int(far)]
        for j in range(lying + fins):
            # Even directions over the lobe (a spiral), more on its outside and top than toward the crown's middle.
            k, of = (j, lying) if j < lying else (j - lying, fins)
            up = 1 - 1.75 * (k + 0.5) / of
            turn = j * 2.39996 + rng.uniform(0, 1.0)
            d = np.array([math.cos(turn) * math.sqrt(1 - up * up), math.sin(turn) * math.sqrt(1 - up * up), up])
            d = unit(d + 0.55 * unit(np.array([c[0], c[1], 0.0])))
            width = p["card"] * r * rng.uniform(0.85, 1.15) * (1.35 if far else 1.0)
            if j < lying:
                at = c + rng.uniform(0.35, 0.8) * r * d * [1, 1, p["flat"]]  # some lie deep in the lobe, behind the gaps
                facing = unit(d * [1, 1, 1 / max(p["flat"], 0.5)] + rng.normal(0, 0.42, 3))
            else:  # on edge: the card holds the way out of the lobe, and faces along its surface
                at = c + 0.75 * r * d * [1, 1, p["flat"]]
                facing = unit(np.cross(d, unit(rng.normal(0, 1, 3))) + 0.25 * d)
                width *= 0.85
            card = spray(at, facing, width, math.radians(rng.uniform(-p["spin"], p["spin"])), ATLAS["spray"][rng.integers(3)], bool(rng.integers(2)))
            parts.append(lit(card, p, H, R, (c, r), rng.uniform(0.78, 1.0)))  # no two neighbours quite alike
    if p["trunk"]:
        r0, top = p["trunk"] * H, np.array([rng.normal(0, 0.02 * H), rng.normal(0, 0.02 * H), base + 0.6 * (H - base)])
        foot = np.array([0.0, 0.0, -0.04 * H])
        fork = foot + (top - foot) * (0.45 if not far else 1.0)
        parts.append(tube(foot, fork, 1.15 * r0, r0 * (0.75 if not far else 0.5), 3 if far else 6))
        if not far:
            parts.append(tube(fork, top, 0.75 * r0, 0.4 * r0, 5))
            for c, r in lobes[:p["limbs"]]:
                parts.append(tube(foot + (top - foot) * rng.uniform(0.3, 0.5), c, 0.42 * r0, 0.16 * r0, 4))
    return within(joined(parts), H, R)


def speck(kind: str, aspect: float, seed: int) -> Shape:
    """The same tree for far down the line, where it is a few pixels tall: the crown's outline as one closed body and three sprays to
    fray it. The sim draws it in place of the others past a few hundred metres (sim/src/treeLevels.js)."""
    p, rng = KINDS.get(kind, KINDS["street"]), np.random.default_rng(seed)
    R = MODEL_H / aspect
    base = p["base"] * MODEL_H if kind != "palm" else 0.72 * MODEL_H
    rings = [(base + s * (MODEL_H - base), 0.88 * outline(p, s) * R * wide) for s, wide in ((0.0, 0), (0.3, 1), (0.72, 1), (1.0, 0))]
    parts = [lit(body(rings, np.zeros(3), 5, rng), p, MODEL_H, R, None, 0.85)]
    for k in range(3):
        turn = 2 * math.pi * k / 3 + rng.uniform(0, 1)
        facing = np.array([math.cos(turn), math.sin(turn), 0.2])
        at = np.array([0.0, 0.0, base + (0.35 + 0.2 * k) * (MODEL_H - base)]) + 0.45 * R * facing * [1, 1, 0]
        parts.append(lit(spray(at, unit(facing), 1.6 * R, 0.0, ATLAS["spray"][k], False), p, MODEL_H, R, None, 0.95))
    if p["trunk"]:
        parts.append(tube(np.array([0.0, 0.0, -0.04 * MODEL_H]), np.array([0.0, 0.0, rings[1][0]]), p["trunk"] * MODEL_H, 0.6 * p["trunk"] * MODEL_H, 3))
    return within(joined(parts), MODEL_H, R)


def weeds(seed: int) -> Shape:
    """A patch of weeds and dry grass 1 m tall: upright cards crossing at random, each a drawn tuft (leaf_weeds.png), standing on the ground."""
    rng = np.random.default_rng(seed)
    parts = []
    for k in range(WEED_CARDS):
        turn, wide = math.pi * (k + rng.uniform(-0.3, 0.3)) / WEED_CARDS, rng.uniform(0.9, 1.3)
        along, at = np.array([math.cos(turn), math.sin(turn), 0.0]), np.append(rng.uniform(-0.28, 0.28, 2), -0.05)
        high = rng.uniform(0.75, 1.0)
        verts = at + np.array([-0.5 * wide * along, 0.5 * wide * along, 0.5 * wide * along + [0, 0, high], -0.5 * wide * along + [0, 0, high]])
        verts[2:, :2] += rng.uniform(-0.15, 0.15, 2)  # leaning
        uv = np.array([(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)])
        # Lit as the ground is, from above: a card's own normal would turn every second one dark.
        parts.append(Shape(verts, in_part(ATLAS["spray"][k % 3], uv), np.tile([0.0, 0.0, 1.0], (4, 1)), np.array([0.5, 0.5, 1.0, 1.0]), np.array([[0, 1, 2], [0, 2, 3]])))
    return joined(parts)


def palm(aspect: float, seed: int, far: bool = False) -> Shape:
    """A palm MODEL_H tall: a slightly leaning trunk and a head of fronds arching out and down from its top, each a bent
    strip carrying one drawn frond (leaf_palm.png). Washingtonia robusta, Syagrus romanzoffiana, Phoenix canariensis (Wikipedia)."""
    rng = np.random.default_rng(seed)
    R = MODEL_H / aspect
    top = np.array([rng.normal(0, 0.15), rng.normal(0, 0.15), MODEL_H - 0.4 * R])
    parts = [tube(np.array([0.0, 0.0, -0.4]), top, 0.24, 0.17, 4 if far else 7)]
    joints = 2 if far else PALM_JOINTS
    count = PALM_FRONDS // 2 if far else PALM_FRONDS
    for k in range(count):
        turn = 2 * math.pi * (k * 0.618 + rng.uniform(-0.03, 0.03))
        out, side = np.array([math.cos(turn), math.sin(turn), 0.0]), np.array([-math.sin(turn), math.cos(turn), 0.0])
        rise = 1.15 - 1.5 * k / count + rng.uniform(-0.1, 0.1)  # young fronds stand up, old ones hang
        f = np.linspace(0, 1, joints + 1)
        long = R * (0.95 - 0.18 * abs(rise - 0.4))
        spine = top + np.outer(long * f, out) + np.outer(R * (rise * f - 0.85 * f ** 2), [0, 0, 1.0])
        half = 0.17 * R * (1.5 if far else 1.0)
        verts = np.vstack([spine - half * side, spine + half * side])
        uv = np.vstack([np.column_stack([np.zeros(joints + 1), f]), np.column_stack([np.ones(joints + 1), f])])
        j, n = np.arange(joints), joints + 1
        tris = np.vstack([np.column_stack([j, j + n, j + n + 1]), np.column_stack([j, j + n + 1, j + 1])])
        normals = unit(np.tile(spine - (top - [0, 0, 0.35 * R]), (2, 1)))
        shade = np.tile(0.45 + 0.5 * f + 0.15 * min(rise, 0.0), 2)
        parts.append(Shape(verts, in_part(ATLAS["spray"][k % 3], uv), normals, np.clip(shade, 0.2, 1.0), tris))
    return within(joined(parts), MODEL_H, R)


def one_each(trees: list[dict], slack: float) -> list[dict]:
    """The trees without those that stand inside a taller one as it is drawn, up to slack times narrower than its model. The lidar
    cuts a tall gum into a dozen crowns a metre or two wide; each was drawn as a tree, and at s 37980 they grew into one lump."""
    tall = sorted((t for t in trees if t["height"] >= SPLIT_MIN_H), key=lambda t: -t["height"])
    at = np.array([(t["x"], t["y"]) for t in tall]).reshape(-1, 2)
    inside = np.zeros(len(tall), bool)
    for i, t in enumerate(tall):
        if not inside[i]:
            drawn = max(t["radius"], t["height"] / max(ASPECTS) / slack)
            inside[i + 1:] |= np.hypot(*(at[i + 1:] - at[i]).T) < SPLIT_SHARE * drawn
    gone = {id(t) for t, within_one in zip(tall, inside) if within_one}
    return [t for t in trees if id(t) not in gone]


def check() -> None:
    stand = [{"x": x, "y": 0.0, "height": h, "radius": r} for x, h, r in ((0.0, 20.0, 1.3), (2.0, 18.0, 1.3), (6.0, 18.0, 1.3), (2.0, 3.0, 1.0))]
    assert one_each(stand, 1.25) == [stand[0], stand[2], stand[3]], "a tall tree cut in two is one; its neighbour and a bush stay"
    assert one_each([], 1.25) == [], "a tile without trees"
    for kind in (*KINDS, "palm"):
        counts = []
        for far in (False, True):
            for aspect in {"shrub": (1.0,), "groundcover": (0.7,)}.get(kind, ASPECTS):
                s = palm(aspect, 1, far) if kind == "palm" else tree(kind, aspect, 1, far)
                H = COVER_MODEL_H if kind == "groundcover" else MODEL_H
                assert np.hypot(*s.verts[:-6, :2].T).max() <= REACH * H / aspect + 1e-6, f"{kind} reaches past its crown radius"  # its last six points are corners()
                assert s.verts[:, 2].max() > 0.85 * H, f"{kind} {aspect} stops at {s.verts[:, 2].max():.1f} of {H} m"
                assert s.tris.max() < len(s.verts) == len(s.uvs) == len(s.normals) == len(s.shade)
                assert s.uvs.min() >= 0 and s.uvs.max() <= 1 and np.allclose(np.linalg.norm(s.normals, axis=1), 1, atol=1e-6)
                counts.append(len(s.tris))
        print(kind, "near and far triangles", counts)
        if kind != "groundcover":
            far_off = speck(kind, 2.2, 1)
            assert len(far_off.tris) < 36 and far_off.verts[:, 2].max() > 0.9 * MODEL_H, f"{kind} far down the line: light, and as tall"
            levels = [palm(2.2, 1, f) if kind == "palm" else tree(kind, 2.2, 1, f) for f in (False, True)] + [far_off]
            boxes = [np.float32([s.verts.min(0), s.verts.max(0)]) for s in levels]
            assert all((b == boxes[0]).all() for b in boxes), f"the models of a {kind} fill the same box, so one can stand in for another"
    faces = body([(-1.0, 0.0), (0.0, 1.0), (1.0, 0.0)], np.zeros(3), 5, np.random.default_rng(1))
    spans = np.ptp(faces.uvs[faces.tris], axis=1).min(axis=1)
    assert spans.min() > 0.3, "every face of a heart shows a whole patch of leaves, none a streak"
    grass = weeds(1)
    assert np.hypot(*grass.verts[:, :2].T).max() < 1.2 and 0.7 < grass.verts[:, 2].max() < 1.05
    print("speck", len(far_off.tris), "weeds", len(grass.tris))


if __name__ == "__main__":
    check()
