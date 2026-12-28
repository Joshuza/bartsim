"""The guard posts and wires along the outer edges of the aerial through West Oakland.

Read off the film
against the 1.676 m gauge: pale posts just outside each girder's kerb, leaning out, their tops 0.95 m above
the rail, with thin wires strung through them. The 2025 Cab Cam (s20000_north.jpg) shows the same wires. No
post stands beside a platform. The spacing comes out at 2.8 to 3 m when the third rail's brackets are taken
as 3.048 m apart; the thickness and the number of wires are ASSUMED by eye.
"""
import math

import bpy
import numpy as np

POSTS_FROM, POSTS_TO = 18060.0, 21145.0  # [FILM] before this the ramp's own fences stand; after it the tunnel's cut starts
POST_EVERY = 3.0
POST_W = 0.09
POST_FOOT, POST_TOP = -0.62, 0.95        # metres above the top of rail; the foot is let into the slab's wing
POST_STAND_OFF, POST_LEAN = 0.05, 0.18   # the foot's gap from the kerb's outer face; how much farther out the top is
WIRES = (0.30, 0.52, 0.74, 0.93)         # how far up the post each wire runs
WIRE_T = 0.014

# The posts, the wires and the walkway between the tracks share one material that reads its colour from a small
# palette, so each stretch of aerial draws them in one go: as four materials they cost 0.77 ms a frame.
KIT = "edge_kit"
KIT_COLOURS = {"post": (0.42, 0.40, 0.36),   # [FILM] s 18250 and 20000: as pale as the third rail's cover
               "wire": (0.06, 0.055, 0.05),  # dark against the sky
               # [CABCAM] the walk between the tracks: planks lying along it, as dark as the slab beside them and greyer:
               # sRGB (98, 68, 51) against the slab's (118, 58, 39) in the graded film at s -1400
               "plank": (0.125, 0.085, 0.06),
               "gap": (0.02, 0.018, 0.016)}
SWATCH = 32  # pixels to a side of each colour, wide enough that packing the picture does not blend them


def kit_material(material) -> bpy.types.Material:
    """The shared material, made with build_west_oakland.material and given the palette as its picture."""
    mat = material(KIT, (1, 1, 1), 0.85)
    srgb = lambda v: 12.92 * v if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055  # noqa: E731
    row = np.concatenate([np.tile([*map(srgb, c), 1.0], (SWATCH, 1)) for c in KIT_COLOURS.values()])
    picture = bpy.data.images.new("edge_palette", len(row), SWATCH)
    picture.pixels.foreach_set(np.tile(row, (SWATCH, 1)).astype(np.float32).ravel())
    picture.pack()
    nodes = mat.node_tree.nodes
    tex = nodes.new("ShaderNodeTexImage")
    tex.image = picture
    mat.node_tree.links.new(tex.outputs["Color"], next(n for n in nodes if n.type == "BSDF_PRINCIPLED").inputs["Base Color"])
    return mat


def into_kit(parts: dict) -> dict:
    """A Builder's parts with the kit's four gathered into one, each looking up the middle of its own swatch."""
    kit = [(verts, faces, np.tile([(k + 0.5) / len(KIT_COLOURS), 0.5], (len(verts), 1)))
           for k, name in enumerate(KIT_COLOURS) for verts, faces, _ in parts.get(name, [])]
    rest = {name: pieces for name, pieces in parts.items() if name not in KIT_COLOURS}
    return {**rest, KIT: kit} if kit else rest


def edge_posts(b, a: float, c: float, edge: float, moves: float = 0.0) -> None:
    """Posts and wires from a to c along the outer face of a kerb `edge` metres left (negative: right) of
    b's track. `moves` is build_west_oakland.Builder's k: 1 where the kerb belongs to the other track."""
    if c - a < POST_EVERY:
        return
    out = math.copysign(1.0, edge)
    foot = edge + out * (POST_STAND_OFF + POST_W / 2)
    for s in np.arange(math.ceil(a / POST_EVERY) * POST_EVERY, c, POST_EVERY):
        post(b, s, foot + moves * b.beside(s), out)
    for w in WIRES:
        u, l = POST_FOOT + w * (POST_TOP - POST_FOOT), foot + out * w * POST_LEAN
        low, high = (l, u - WIRE_T / 2, moves), (l, u + WIRE_T / 2, moves)
        b.sweep("wire", a, c, [low, high], (1.0, 1.0))
        b.sweep("wire", a, c, [high, low], (1.0, 1.0))


def post(b, s: float, foot: float, out: float) -> None:
    """One square post at s that leans outward; its foot is hidden in the wing, so it has no underside."""
    _, left, _ = b.track.frame(s)
    left = np.array([left[0], left[1], 0.0]) / np.linalg.norm(left[:2])
    ahead, base, h = np.array([left[1], -left[0], 0.0]), b.track.pos(s), POST_W / 2
    corners = ((-h, -h), (h, -h), (h, h), (-h, h))  # along the track, across it
    ring = [base + d * ahead + (foot + x + dx) * left + np.array([0, 0, u])
            for u, dx in ((POST_FOOT, 0.0), (POST_TOP, out * POST_LEAN)) for d, x in corners]
    faces = [(k, (k + 1) % 4, 4 + (k + 1) % 4, 4 + k) for k in range(4)] + [(4, 5, 6, 7)]
    b.add("post", np.array(ring), faces, np.zeros((8, 2)))
