"""What is on the side walls of the Fleet of the Future saloon: the window frames, and round each doorway the
surround, the posts with their rails, the map screen, the poster and the signs.

Imported by fotf_saloon.py; nothing here runs on its own. Where each thing stands comes from fotf_saloon_plan.py.
A `Place` turns "this far to the right, this high, this far out of the wall" into a point of the car, seen by
someone who faces that wall, so that a sign always reads the right way round. x = the car's left, y = toward the
rear, z = up, metres.
"""
from __future__ import annotations

import math
from typing import Callable

import bmesh
from mathutils import Matrix, Vector

from fotf_layout import DOOR_HALF, FLOOR_Z, FRAME_W, POST_Y, SHELL, SILL_HALF, WINDOW_Z, door_opening, half_width, opening, post_face
from fotf_parts import flank_bands, flank_ring
from fotf_saloon_parts import Painter, rounded_rect
from fotf_saloon_plan import CEILING_Z, GLOW, HEATER_X, LIT, SIGNS, STEEL, Plan, screen_end, sign_windows, wall

Place = Callable[[float, float, float], Vector]
Span = tuple[float, float, float, float]  # from the left, to the right, foot, top

OFF = 0.007  # how far a flat sign stands off what it is on: nearer than 5 mm, the two flicker from far away
BESIDE_DOOR = POST_Y[1] + 0.26  # the middle of a poster, from the doorway's middle
SCREEN_FROM_DOOR = POST_Y[1] + 0.31  # the middle of a map screen
BEZEL_OUT = 0.008  # how far the screen's bezel stands off the wall at its corners; the wall bows 4 mm nearer between
WINDOW_RAIL_FROM_DOOR = POST_Y[1] + 0.56
SIDE_POSTERS = ("poster_train", "poster_board", "poster_prepared", "poster_loop")  # real cars do not all carry the same ones
RULE_W = 0.08
RULES = ("rule_food", "rule_smoke", "rule_music", "rule_panhandling")  # from the top [PHOTO] commons_67038466


# ---------------------------------------------------------------- putting flat things on a wall

def on_side(s: int, y: float, face: Callable[[float], float] = wall) -> Place:
    """Places on the side wall, or with `face` on the door posts, measured from y."""
    return lambda u, z, out: Vector((s * (face(z) - out), y - s * u, z))


def on_end(facing: int, y: float) -> Place:
    """Places on an end wall at y that looks toward the rear (+1) or the front (-1), from its middle."""
    return lambda u, z, out: Vector((-facing * u, y + facing * out, z))


def card(pt: Painter, at: Place, span: Span, out: float, mat: int, swatch: str | None = None, box: str | None = None) -> None:
    """A flat picture or a plain patch of colour."""
    u0, u1, z0, z1 = span
    corners = [at(u0, z0, out), at(u1, z0, out), at(u1, z1, out), at(u0, z1, out)]
    pt.quad(corners, at((u0 + u1) / 2, (z0 + z1) / 2, out + 1.0), mat, swatch=swatch, box=box)


def slab(pt: Painter, at: Place, span: Span, back: float, front: float, swatch: str) -> None:
    """A flat board between two distances out of the wall."""
    u0, u1, z0, z1 = span
    pt.loft([[at(u0, z0, k), at(u1, z0, k), at(u1, z1, k), at(u0, z1, k)] for k in (back, front)], LIT, swatch)


def framed_poster(pt: Painter, at: Place, u: float, z0: float, size: tuple[float, float], picture: str) -> None:
    """A poster in the grey metal frame that stands proud round it [PHOTO] commons_90399746, commons_67038466."""
    half, z1, bar = size[0] / 2, z0 + size[1], 0.013
    card(pt, at, (u - half, u + half, z0, z1), 0.010, SIGNS, box=picture)
    for span in ((u - half - bar, u - half, z0 - bar, z1 + bar), (u + half, u + half + bar, z0 - bar, z1 + bar),
                 (u - half, u + half, z0 - bar, z0), (u - half, u + half, z1, z1 + bar)):
        slab(pt, at, span, -0.004, 0.018, "handle")


# ---------------------------------------------------------------- windows

SURROUND = 0.055  # how far a window's surround reaches past its opening, along the car


def build_window_frames(pt: Painter, windows: list) -> None:
    """The deep grey surround of each window [PHOTO] commons_67038466: a rounded frame that stands
    out from the lining and slopes in to the glass."""
    lining = SHELL + 0.012
    for s in (1, -1):
        for y0, y1 in map(opening, windows):
            start = pt.mark()
            frame = (y0 - SURROUND, y1 + SURROUND, WINDOW_Z[0] - 0.085, WINDOW_Z[1] + 0.03)
            flank_bands(pt.bm, frame, 0.17, [(0.0, -lining), (0.008, -lining - 0.022), (0.022, -lining - 0.026), (0.062, -lining + 0.012)], s, LIT, seg=9)  # three pieces a corner looked cut straight from a seat
            bmesh.ops.reverse_faces(pt.bm, faces=pt.new_faces(start))  # seen from inside the car
            pt.paint(start, "surround")


def build_rules(pt: Painter, doors: tuple[float, ...], windows: list) -> None:
    """Four stickers, one under the other, flat on the pillar between the two windows nearest an outer doorway
    [PHOTO] commons_90399746, commons_67038466. Only a pillar with that much wall left between its windows' surrounds."""
    bare = lambda a, b: opening(b)[0] - opening(a)[1] - 2 * SURROUND  # noqa: E731
    pillars = [(a[1] + b[0]) / 2 for a, b in zip(windows[:-1], windows[1:]) if RULE_W < bare(a, b) < 0.2]
    for door in (doors[0], doors[-1]):
        for s in (1, -1):
            near = [y for y in pillars if abs(y - door) < 3.5]
            at = on_side(s, min(near, key=lambda y: abs(y - door)))
            for k, rule in enumerate(RULES):
                top = 2.57 - 0.165 * k
                card(pt, at, (-RULE_W / 2, RULE_W / 2, top - 0.163, top), OFF, SIGNS, box=rule)  # lay_signs.py lays them on the wall's bend


def build_side_signs(pt: Painter, doors: tuple[float, ...], windows: list) -> None:
    """The destination signs that people on the platform read, in the top of a window. Dark here: the simulator draws the
    words on this box of the atlas (sim/src/trainSigns.js). From inside, a pale housing covers the back of the sign
    [PHOTO] commons_90399746, commons_67038466."""
    for y0, y1 in sign_windows(doors, windows):
        a, b = opening((y0, y1))
        for s in (1, -1):
            left = y0 + FRAME_W + 0.03 if s > 0 else y1 - FRAME_W - 0.03  # the reader's left, facing the car
            right = left + s * 0.56
            # 5 mm in front of the pane: behind it the tint put the amber out [PHOTO] commons_83071333
            x0, x1 = (s * (half_width(z) - 0.008) for z in (2.665, 2.750))
            pt.quad([(x0, left, 2.665), (x0, right, 2.665), (x1, right, 2.750), (x1, left, 2.750)], Vector((s * 5.0, (y0 + y1) / 2, 2.7)), GLOW, box="side_sign")
            at, half = on_side(s, (a + b) / 2), (b - a) / 2 - 0.004
            slab(pt, at, (-half, half, 2.57, 2.80), -0.020, 0.012, "wall")
            outer = [at(u, z, -0.027) for u, z in ((-half, 2.57), (half, 2.57), (half, 2.80), (-half, 2.80))]
            pt.quad(outer, at(0.0, 2.7, -1.0), LIT, "black")


# ---------------------------------------------------------------- the doorways

def build_post(pt: Painter, c: float, s: int, e: int) -> None:
    """One door post (fotf_layout.POST_Y): a moulding that follows the wall up to the ceiling, its
    edges rounded, with a darker kick plate, and a steel grab rail in grey sleeves along its
    doorway edge [PHOTO] commons_90399746."""
    near, far = c + e * POST_Y[0], c + e * POST_Y[1]

    def ring(z: float, out: float = 0.0) -> list[Vector]:
        back, face = wall(z) + 0.004, post_face(z) - out
        return [Vector((s * x, y, z)) for x, y in ((back, near - e * out), (face + 0.030, near - e * out), (face + 0.006, near + e * 0.010),
                                                   (face, near + e * 0.036), (face, far - e * 0.036), (face + 0.006, far - e * 0.010),
                                                   (face + 0.030, far + e * out), (back, far + e * out))]
    pt.loft([ring(z) for z in (FLOOR_Z + 0.2, 1.35, 1.55, 1.80, 2.10, 2.45, 2.70, 2.87)], LIT, "panel")
    foot = [ring(z, 0.006) for z in (FLOOR_Z, FLOOR_Z + 0.21)]
    for loop in foot:  # out to the doorway's edge, over the cut end of the duct behind the post
        for k in (0, 1):
            loop[k].y = c + e * (DOOR_HALF - 0.002)
    pt.loft(foot, LIT, "surround")
    y = near + e * 0.016  # out at the doorway's edge, clear of the signs on the post's face
    # The lower elbow meets the post at 1.78 m, level with the plates under the leaves' windows: [REF] the
    # 1 s frame of YouTube -4fLT-KC5Ag and [PHOTO] commons_90399746 have it just below the "Do NOT hold
    # doors" plate (1.81 to 1.89 m). It went down to 1.56 m before.
    rail = [(s * (post_face(z) - out), y, z) for z, out in ((2.62, -0.01), (2.62, 0.070), (2.32, 0.074), (2.08, 0.070), (1.88, 0.066), (1.78, -0.01))]
    grab_rail(pt, rail)


def grab_rail(pt: Painter, rail: list) -> None:
    """A steel rail with a thick grey cast elbow at each end, where it meets the wall or a post [PHOTO] commons_90399746:
    the elbow is nearly twice as thick as the rail and reaches a hand's width along it."""
    pt.tube(rail, 0.0165, STEEL, bend=0.06)
    for a, b in ((0, 1), (-1, -2)):
        foot, knee = Vector(rail[a]), Vector(rail[b])
        along = (Vector(rail[b + (1 if b > 0 else -1)]) - knee).normalized()
        pt.tube([foot, knee, knee + along * 0.13], 0.028, LIT, "handle", bend=0.06)


def build_screen(pt: Painter, c: float, s: int, priority: bool) -> None:
    """The map screen on the wall past a door post; under it, over the lime seats, the priority seating sign
    [PHOTO] commons_67894906, commons_117345939.
    The screen sits nearly flush in the wall panel, in a thin black bezel that leans with the wall
    [VIDEO] data/reference/frames/train/fotf_interior: s5MGqI-1J80 t164.5, OBm9mtqV8xE t29.5, 3-9Tr8_ciac t61.5.
    It was an upright box 3.5 cm deep, which stood 7 cm off the wall at its foot, where the wall leans out."""
    at = on_side(s, c + screen_end(s) * SCREEN_FROM_DOOR)
    slab(pt, at, (-0.285, 0.285, 2.385, 2.735), -0.004, BEZEL_OUT, "black")
    card(pt, at, (-0.27, 0.27, 2.40, 2.72), BEZEL_OUT + OFF, GLOW, box="map")
    if priority:
        card(pt, at, (-0.23, 0.23, 2.14, 2.315), 0.010, SIGNS, box="priority")


def build_sill(pt: Painter, c: float, s: int) -> None:
    """The threshold: a ribbed aluminium plate from the posts' feet out past the skin, toward the platform, with a cream
    line along its inner edge [PHOTO] commons_184221171, commons_90399746. A closed leaf hides its outer 4 cm. Its nose,
    the upright outer edge, is outside the shut leaves: it is built with the door rails in the car's steel
    (fotf_side.build_door_rails), lit by the light out there and not by the saloon's lamps."""
    edge, inner, line = SILL_HALF, post_face(1.0), 0.026
    z = FLOOR_Z + 0.008
    for k in range(4):  # the plate's picture four times along the doorway
        a, b = (c + s * DOOR_HALF * (0.5 * j - 1) for j in (k, k + 1))
        pt.quad([(s * inner, a, z), (s * inner, b, z), (s * edge, b, z), (s * edge, a, z)], Vector((0, c, 3.0)), LIT, box="sill")
    a, b = c - DOOR_HALF, c + DOOR_HALF
    pt.quad([(s * (inner - line), a, z), (s * inner, a, z), (s * inner, b, z), (s * (inner - line), b, z)], Vector((0, c, 3.0)), LIT, "floor_edge")
    x = inner - line  # its upright inner edge
    pt.quad([(s * x, a, FLOOR_Z), (s * x, b, FLOOR_Z), (s * x, b, z), (s * x, a, z)], Vector((0.0, c, z)), LIT, "floor_edge")


def post_signs(pt: Painter, c: float, s: int, middle: bool) -> None:
    """The signs on the posts' faces toward the aisle [PHOTO] commons_90399746: the Emergency Door Release on the post
    beside the poster, the hearing loop over it at the middle door, the key switch and the intercom on the post beside
    the map screen, EXIT and a line that glows in the dark at the foot of both."""
    for e in (-1, 1):
        at = on_side(s, c + e * (sum(POST_Y) / 2 + 0.010), post_face)
        if e == screen_end(s):
            card(pt, at, (-0.048, 0.048, 2.02, 2.40), OFF, SIGNS, box="intercom")
        else:
            card(pt, at, (-0.048, 0.048, 1.98, 2.24), OFF, SIGNS, box="release")
            if middle:
                card(pt, at, (-0.033, 0.033, 2.40, 2.486), OFF, SIGNS, box="hearing")
        card(pt, at, (-0.026, 0.026, FLOOR_Z + 0.24, FLOOR_Z + 0.46), OFF, SIGNS, box="exit")
        for z0, z1 in ((1.47, 1.55), (1.55, 1.80), (1.80, 1.95)):
            edge = -s * e * 0.030
            card(pt, at, (edge - 0.006, edge + 0.006, z0, z1), OFF, GLOW, swatch="glow_strip")


def build_vestibule(pt: Painter, c: float, places: Plan, middle: bool, poster: int) -> None:
    """Around the door at c: the door surround, the posts with their signs, the threshold, and on the wall past the
    posts a map screen on one side, a poster on the other. poster: which of SIDE_POSTERS the left side has."""
    y0, y1, z0, z1 = door_opening(c)
    for s in (1, -1):
        for outer, inner, lift, swatch in (((0.08, 0.06, 0.12), (0.02, 0.01, 0.07), 0.021, "frame"),
                                           ((0.02, 0.01, 0.07), (0.0, 0.0, 0.05), 0.022, "rubber")):
            start = pt.mark()  # the surround: a grey band on the lining, a black rubber edge inside it
            flank_ring(pt.bm, rounded_rect(y0 - outer[0], y1 + outer[0], FLOOR_Z, z1 + outer[1], outer[2]),
                       rounded_rect(y0 - inner[0], y1 + inner[0], FLOOR_Z, z1 + inner[1], inner[2]), -(SHELL + lift), s, LIT)
            pt.paint(start, swatch)
        for e in (-1, 1):
            build_post(pt, c, s, e)
        seats = any(p.colour == "seat_lime" and p.side == s and abs(p.middle - c) < 2 for p in places.pairs)
        build_screen(pt, c, s, seats)
        e = -screen_end(s)
        framed_poster(pt, on_side(s, c + e * BESIDE_DOOR), 0.0, 2.16, (0.35, 0.45), SIDE_POSTERS[(poster + (s < 0)) % len(SIDE_POSTERS)])
        y = c + e * WINDOW_RAIL_FROM_DOOR  # the second grab rail, between the poster and the window [PHOTO] commons_67038466
        grab_rail(pt, [(s * (wall(z) - out), y, z) for z, out in ((2.64, -0.005), (2.64, 0.072), (2.25, 0.076), (1.86, 0.072), (1.80, -0.005))])
        build_sill(pt, c, s)
        # (The red door indicators at the top of the door posts are fotf_door_leaves.door_indicators_*.)
        post_signs(pt, c, s, middle)


def build_pole(pt: Painter, c: float) -> None:
    """The pole inside an outer doorway: one tube that splits into three between hip and head height, a yellow
    band with black ends on each of the three, and grey plastic cups at the floor and ceiling
    [PHOTO] commons_67038466."""
    split, join = FLOOR_Z + 0.95, FLOOR_Z + 1.85
    pt.tube([(0, c, FLOOR_Z), (0, c, CEILING_Z)], 0.019, STEEL, segments=10)
    for x in (-0.085, 0.085):
        pt.tube([(0, c, split), (x, c, split + 0.16), (x, c, join - 0.16), (0, c, join)], 0.016, STEEL, bend=0.08)
    band = FLOOR_Z + 1.42
    for x, r in ((-0.085, 0.0195), (0.0, 0.0225), (0.085, 0.0195)):
        for a, b, colour in ((-0.085, -0.055, "black"), (-0.055, 0.055, "pole_yellow"), (0.055, 0.085, "black")):
            pt.tube([(x, c, band + a), (x, c, band + b)], r, LIT, colour)
    for z, depth, r, r2 in ((FLOOR_Z + 0.015, 0.03, 0.066, 0.062), (FLOOR_Z + 0.085, 0.11, 0.050, 0.030), (CEILING_Z - 0.05, 0.10, 0.030, 0.050)):
        start = pt.mark()
        bmesh.ops.create_cone(pt.bm, cap_ends=True, segments=16, radius1=r, radius2=r2, depth=depth, matrix=Matrix.Translation((0, c, z)))
        pt.paint(start, "handle", LIT)


# ---------------------------------------------------------------- the open spaces

def build_areas(pt: Painter, places: Plan, doors: tuple[float, ...]) -> None:
    """The wheelchair spaces (a symbol on the floor, its top toward the wall [PHOTO] commons_90399746) and the bicycle
    spaces (a steel bar to strap a bicycle to [PHOTO] commons_149504860), each with its sign under the poster."""
    for areas, box, high in ((places.wheelchair, "space", 0.104), (places.bike, "bike", 0.100)):
        for y, s in areas:
            door = min(doors, key=lambda c: abs(c - y))
            at = on_side(s, door + math.copysign(BESIDE_DOOR, y - door))
            card(pt, at, (-0.18, 0.18, 2.03 - high / 2, 2.03 + high / 2), OFF, SIGNS, box=box)
    for y, s in places.wheelchair:
        z, half, x0, x1 = FLOOR_Z + 0.008, 0.25, 0.60, 1.22
        pt.quad([(s * x0, y + s * half, z), (s * x0, y - s * half, z), (s * x1, y - s * half, z), (s * x1, y + s * half, z)],
                Vector((0, y, 3.0)), LIT, box="wheelchair")
    for y, s in places.bike:
        x, top = s * (HEATER_X + 0.035), 1.70  # the bar's feet stand on the duct
        pt.tube([(x, y - 0.5, 1.12), (x, y - 0.5, top), (x, y + 0.5, top), (x, y + 0.5, 1.12)], 0.0165, STEEL, bend=0.10)


def build_walls(pt: Painter, places: Plan, doors: tuple[float, ...], windows: list, first_poster: int) -> None:
    """Everything above, for one car."""
    build_window_frames(pt, windows)
    build_rules(pt, doors, windows)
    build_side_signs(pt, doors, windows)
    for number, c in enumerate(doors):
        middle = number == len(doors) // 2
        build_vestibule(pt, c, places, middle, first_poster + 2 * number + number // 2)
        if not middle:
            build_pole(pt, c)
    build_areas(pt, places, doors)
