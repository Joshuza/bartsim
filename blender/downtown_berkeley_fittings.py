"""What stands on Downtown Berkeley's island and hangs over its tracks (build_station_downtown_berkeley.py): the brick
wall that closes the south end, the sloped coffers, the brick piers with their benches, the round brick drum, the
boarding plates beside the door tiles, and the pipe along the vault.

[VISIT] 17 photos of the platform and the concourse taken on a visit. They are not published, because
there are people in them: this file holds what was read from them, never the pictures. Lengths along the platform were counted
on the floor's joints (about 1.2 m) and the door tiles (5.11 m between a car's doors).
[GUESS] everything not marked.

Self-check, no Blender needed: python3 blender/downtown_berkeley_fittings.py
"""
from __future__ import annotations

import math

import downtown_berkeley_climbs as W
import station_details as D
import station_kit as K
import station_open as O

try:
    import bmesh
except ImportError:  # the layout and its check also run in system Python
    bmesh = None

PLAT, CEILING = W.PLAT, W.CEILING
STRIP_IN = O.COPING_W + O.STRIP_W  # from the platform's edge to the inner side of the yellow strip
BRICK_TILE = (1.88, 1.008)  # metres one picture of brick covers: 8 bricks by 12 courses (proc_downtown_berkeley.BRICK_M)
PIER_WIDE = 0.95  # [VISIT] across the platform
PIER_LONG = 3.0  # [VISIT] the second pier from the south wall
SOUTH_PIERS = ((5.0, 6.8), (14.6, 17.6))  # [VISIT] metres from the south wall
LOUVRE = (CEILING - 0.80, CEILING - 0.06)  # [VISIT] dark louvres along the top of the piers' long sides
DRUM_R, DRUM_PAST = 1.1, 8.0  # [VISIT] the drum, and how far past the top of the first stair its middle stands
# [VISIT] a bench from the side, (out from the brick, over the platform): a tall back, a seat that gets thinner to the front
BENCH = ((0.0, 0.98), (0.12, 0.98), (0.16, 0.465), (0.64, 0.455), (0.64, 0.375), (0.0, 0.14))
VAULT_PIPE = (1.70, 3.94)  # [CABCAM] the pipe along the vault, metres out from the track's middle and over the rail
COFFER_TOP = (0.26, 1.20)  # [VISIT] the flat top of a coffer along and across, where its lamp hangs
PLATE = (1.21, 0.30)  # [VISIT] a boarding plate with its yellow ends, along and across
SIGNS_PX = 1024  # signs.jpg is drawn on a square this many units wide, two pixels to a unit
SLOTS = {  # where each drawing lies in signs.jpg, in units from the top left: (x, y, width, height)
    "station_right": (0, 0, 800, 80), "station_left": (0, 80, 800, 80),
    "station_right_stairs": (0, 160, 800, 80), "station_left_stairs": (0, 240, 800, 80),
    "south": (0, 330, 1024, 69), "richmond": (0, 410, 480, 69),
    "danger_gate": (0, 600, 260, 195), "label": (0, 805, 50, 196), "hose": (270, 600, 340, 401), "plate": (620, 600, 400, 99), "danger": (620, 710, 400, 300)}


def picture(st: K.Station, name: str, slot: str, at: tuple[float, float, float], size: tuple[float, float], mat, *,
            along: int = 0, across: int = 0, crisp: bool = True) -> None:
    """A drawing from signs.jpg upright at (s, l, u), its middle. along +1 or -1: it faces +l or -l; across: +s or -s."""
    x, y, w, h = (v / SIGNS_PX for v in SLOTS[slot])
    (s, l, u), (wide, high) = at, size
    corner, right = ((st.x(s) + along * wide / 2, l, u + high / 2), (-along * wide, 0, 0)) if along else \
                    ((st.x(s), l - across * wide / 2, u + high / 2), (0, across * wide, 0))
    K.picture(st, name, corner, right, (0, 0, -high), mat, crisp=crisp, uv=(x, 1 - y - h, x + w, 1 - y))


def piers(p0: float) -> list[tuple[float, float]]:
    """(s0, s1) of every brick pier: two by the south wall, then one between two openings where there is room.
    The drum takes the place after the first stair."""
    out = [(p0 + a, p0 + b) for a, b in SOUTH_PIERS]
    ends = [*[v for o in W.OPENINGS[1:] for v in o.s], W.ELEVATOR[0]][1:]
    for a, b in zip(ends[::2], ends[1::2]):
        if b - a > PIER_LONG + 5.0:
            mid = (a + b) / 2
            out.append((mid - PIER_LONG / 2, mid + PIER_LONG / 2))
    return out


def drum_s() -> float:
    return W.OPENINGS[0].top + DRUM_PAST


# ================================================================ Blender

def south_end(st: K.Station, M, start: float, p0: float, right: float, left: float) -> None:
    """[VISIT] a brick wall right across the platform's south end, to the inner side of both yellow strips, with a steel
    fire hose cabinet, an outlet, a yellow label at each corner and a grey gate at each track. The southbound side has a
    warning board on the brick; the northbound side has a painted patch there and the board on its gate. Sizes were counted
    in bricks on IMG_4239 to 4241; the boards are the usual 24 by 18 inches. Behind the wall the island's box is solid."""
    r, l = right + STRIP_IN, left - STRIP_IN
    face = p0 + 0.15
    K.box(st, "south_wall", (p0 - 0.35, face), (r, l), (PLAT, CEILING + 0.02), M.brick, BRICK_TILE, drop="z-")
    K.box(st, "south_wall_foot", (face, face + 0.02), (r, l), (PLAT, PLAT + 0.10), M.coping, (0.6, 0.15), drop="z-")
    K.long_box(st, "south_core", (start, p0 - 0.35), (r + 0.4, l - 0.4), (-0.45, CEILING + 0.02), M.fascia, (3.0, 3.0))
    K.sweep(st, "south_soffit", [(right - 0.3, CEILING), (left + 0.3, CEILING)], start, p0, M.ceiling, ((r + l) / 2, 0.0), tile=(2.0, 2.0))
    mid = r + 3.6
    K.box(st, "hose_case", (face, face + 0.03), (mid - 0.5, mid + 0.5), (PLAT + 0.55, PLAT + 1.73), M.steel, drop="x-")
    picture(st, "hose_front", "hose", (face + 0.034, mid, PLAT + 1.14), (1.0, 1.18), M.prints, across=1, crisp=False)
    for name, half, out, mat in (("frame", 0.09, 0.010, M.steel), ("dark", 0.065, 0.013, M.dark)):
        K.box(st, f"south_outlet_{name}", (face, face + out), (r + 2.79 - half, r + 2.79 + half), (PLAT + 0.34 - half, PLAT + 0.34 + half), mat, drop="x-")
    K.box(st, "south_patch", (face, face + 0.012), (r + 0.35, r + 1.35), (PLAT + 0.95, PLAT + 1.95), M.patch, drop="x-")
    for k, (edge, sgn, wall) in enumerate(((right, 1, r), (left, -1, l))):
        picture(st, f"south_label_{k}", "label", (face + 0.008, wall + sgn * 0.19, PLAT + 0.405), (0.125, 0.49), M.prints, across=1, crisp=False)
        x, inner = p0 + 0.05, wall - sgn * 0.02
        end_gate(st, M, f"south_gate_{k}", x, edge + sgn * 0.10, inner, sgn)
        if k:
            picture(st, "danger", "danger", (face + 0.012, wall + sgn * 0.335, PLAT + 1.70), (0.61, 0.457), M.prints, across=1, crisp=False)
        else:
            K.box(st, "danger_gate_back", (x + 0.021, x + 0.025), tuple(sorted((inner - sgn * 0.62, inner - sgn * 0.01))), (PLAT + 0.43, PLAT + 0.887), M.steel, drop="x+")
            picture(st, "danger_gate", "danger_gate", (x + 0.026, inner - sgn * 0.315, PLAT + 0.6585), (0.61, 0.457), M.prints, across=1, crisp=False)


def end_gate(st: K.Station, M, name: str, x: float, outer: float, inner: float, sgn: int) -> None:
    """[VISIT] the grey gate between an end wall and the platform's edge: a frame with a round outer corner and six bars."""
    low, top, bend = PLAT + 0.15, PLAT + 1.05, 0.22
    height = lambda l: top - bend + math.sqrt(max(0.0, bend ** 2 - max(0.0, bend - abs(l - outer)) ** 2))  # noqa: E731  a round outer corner
    turn = [(st.x(x), outer + sgn * bend * (1 - math.cos(a)), top - bend + bend * math.sin(a)) for a in (math.pi / 2 * j / 5 for j in range(6))]
    K.pipe(st, f"{name}_frame", [(st.x(x), outer, PLAT), *turn, (st.x(x), inner, top), (st.x(x), inner, PLAT)], 0.02, M.louvre)
    K.pipe(st, f"{name}_low", [(st.x(x), outer, low), (st.x(x), inner, low)], 0.02, M.louvre)
    for j in range(1, 6):
        ll = outer + (inner - outer) * j / 6
        K.pipe(st, f"{name}_bar_{j}", [(st.x(x), ll, low), (st.x(x), ll, height(ll))], 0.011, M.louvre)


def north_end(st: K.Station, M, p1: float, end: float, right: float, left: float) -> None:
    """[CABCAM] yYVpPqd66FA 379.5 s, leaving northbound: the island's north end is a brick wall across it, like the south
    end, with each track running on into its own box. Behind the wall the space between the tracks is solid out to the
    headwall (it was an open dark floor between low walls). The gates are the south end's; the wall is plain."""
    r, l = right + STRIP_IN, left - STRIP_IN
    face = p1 - 0.15
    K.box(st, "north_wall", (face, p1 + 0.35), (r, l), (PLAT, CEILING + 0.02), M.brick, BRICK_TILE, drop="z-")
    K.box(st, "north_wall_foot", (face - 0.02, face), (r, l), (PLAT, PLAT + 0.10), M.coping, (0.6, 0.15), drop="z-")
    K.long_box(st, "north_core", (p1 + 0.35, end), (r + 0.4, l - 0.4), (-0.45, CEILING + 0.02), M.fascia, (3.0, 3.0))
    K.sweep(st, "north_soffit", [(right - 0.3, CEILING), (left + 0.3, CEILING)], p1, end, M.ceiling, ((r + l) / 2, 0.0), tile=(2.0, 2.0))
    for k, (edge, sgn, wall) in enumerate(((right, 1, r), (left, -1, l))):
        end_gate(st, M, f"north_gate_{k}", p1 - 0.05, edge + sgn * 0.10, wall - sgn * 0.02, sgn)


def coffers(st: K.Station, M, rows: list[tuple[float, float]], cols: list[tuple[float, float]], deep: float) -> None:
    """[VISIT] each coffer slopes in on four sides to a narrow top with one lamp across the platform; every other row is lit.
    The lit ones draw their own light (texture coffer_lit.jpg), so they can change without a new bake."""
    for lit in (True, False):
        bm = bmesh.new()
        uvl = bm.loops.layers.uv.new("UVMap")
        for a, b in rows[0 if lit else 1::2]:
            for l0, l1 in cols:
                low, top, mid, lc = CEILING + 0.05, CEILING + deep, (a + b) / 2, (l0 + l1) / 2
                th, tw = COFFER_TOP[0] / 2, min(COFFER_TOP[1], l1 - l0 - 0.3) / 2
                base = [bm.verts.new((st.x(s), l, low)) for s, l in ((a, l0), (b, l0), (b, l1), (a, l1))]
                peak = [bm.verts.new((st.x(s), l, top)) for s, l in ((mid - th, lc - tw), (mid + th, lc - tw), (mid + th, lc + tw), (mid - th, lc + tw))]
                for quad in [peak, *[[base[k], base[(k + 1) % 4], peak[(k + 1) % 4], peak[k]] for k in range(4)]]:
                    face = bm.faces.new(quad)
                    face.normal_update()
                    if face.normal.z > 0:
                        face.normal_flip()
                    for loop in face.loops:
                        co = loop.vert.co
                        loop[uvl].uv = ((co.x - st.x(a)) / (b - a), (co.y - l0) / (l1 - l0))
        K.mesh_object(st, f"coffers_{'lit' if lit else 'dark'}", bm, [M.coffer_lit if lit else M.coffer], crisp=lit)
        for j, (l0, l1) in enumerate(cols):
            lc, half = (l0 + l1) / 2, min(COFFER_TOP[1], l1 - l0 - 0.3) / 2
            a, b = rows[0 if lit else 1]
            mid, u = (a + b) / 2, CEILING + deep
            lamp = K.box(st, f"coffer_{'lamp' if lit else 'tray'}_{j}", (mid - 0.055, mid + 0.055), (lc - half, lc + half), (u - 0.08, u - 0.03), M.lamp if lit else M.tray, crisp=True, drop="z+")
            K.array(lamp, len(rows[0 if lit else 1::2]), 2 * (rows[1][0] - rows[0][0]))


def _louvres(st: K.Station, M, name: str, s: tuple[float, float], l: float, out: int) -> None:
    """[VISIT] a dark opening in a steel frame with upright plates across it, along the top of a pier."""
    K.box(st, f"{name}_dark", s, tuple(sorted((l, l + out * 0.012))), LOUVRE, M.dark)
    for k, u in enumerate(LOUVRE):
        K.box(st, f"{name}_rail_{k}", s, tuple(sorted((l, l + out * 0.05))), (u - 0.03, u + 0.03), M.louvre)
    n = max(3, round((s[1] - s[0]) / 0.24))
    for k in range(n + 1):
        x = s[0] + 0.03 + (s[1] - s[0] - 0.06) * k / n
        K.box(st, f"{name}_plate_{k}", (x - 0.03, x + 0.03), tuple(sorted((l, l + out * 0.045))), LOUVRE, M.louvre, drop="z- z+")


def pier(st: K.Station, M, name: str, s: tuple[float, float], mid: float, fitted: bool) -> None:
    """[VISIT] a brick pier on a low concrete foot, a bench along each long side, louvres over it. fitted: with the red
    call box and the camera on its north end."""
    half = PIER_WIDE / 2
    K.box(st, name, s, (mid - half, mid + half), (PLAT, CEILING), M.brick, BRICK_TILE, drop="z- z+")
    K.prism(st, f"{name}_foot", [(mid - half - 0.09, PLAT), (mid + half + 0.09, PLAT), (mid + half + 0.005, PLAT + 0.13), (mid - half - 0.005, PLAT + 0.13)],
            (s[0] - 0.06, s[1] + 0.06), M.plinth, drop_top=False)
    for j, out in enumerate((-1, 1)):
        l = mid + out * half
        _louvres(st, M, f"{name}_louvre_{j}", (s[0] + 0.2, s[1] - 0.2), l, out)
        K.prism(st, f"{name}_bench_{j}", [(l + out * d, PLAT + u) for d, u in BENCH], (s[0] + 0.15, s[1] - 0.15), M.bench, drop_top=False, tile=(1.5, 0.75))
    if fitted:
        x = st.x(s[1])
        K.pipe(st, f"{name}_call_pipe", [(x + 0.02, mid + 0.05, CEILING), (x + 0.02, mid + 0.05, PLAT + 2.45), (x + 0.02, mid - 0.02, PLAT + 2.2), (x + 0.02, mid - 0.02, PLAT + 1.35)], 0.014, M.red)
        K.box(st, f"{name}_call", (s[1], s[1] + 0.07), (mid - 0.08, mid + 0.06), (PLAT + 1.18, PLAT + 1.36), M.red, drop="x-")
        K.lathe(st, f"{name}_camera", [(0.0, -0.10), (0.05, -0.09), (0.08, -0.04), (0.09, 0.02), (0.09, 0.07), (0.0, 0.07)], s[1] + 0.10, mid + 0.08, CEILING - 0.35, M.white, steps=10)


def drum(st: K.Station, M, s: float, mid: float) -> None:
    """[VISIT] the round brick drum past the first stair, with a ring of steel louvres over the brick."""
    brick = K.cylinder(st, "drum", s, mid, (PLAT, LOUVRE[0]), DRUM_R, M.brick, 32)
    around, up = round(2 * math.pi * DRUM_R / BRICK_TILE[0]), (LOUVRE[0] - PLAT) / BRICK_TILE[1]
    for loop in brick.data.uv_layers["UVMap"].data:
        loop.uv = (loop.uv[0] * around, loop.uv[1] * up)
    K.cylinder(st, "drum_ring", s, mid, (LOUVRE[0], CEILING), DRUM_R - 0.02, M.louvre, 32)
    K.cylinder(st, "drum_foot", s, mid, (PLAT, PLAT + 0.12), DRUM_R + 0.05, M.plinth, 32, caps=True)
    for k in range(24):
        if k % 6 == 5:  # a plain stretch between the groups of louvres
            continue
        a = 2 * math.pi * k / 24
        slot = K.box(st, f"drum_slot_{k}", (s - 0.075, s + 0.075), (mid - 0.01, mid + 0.01), (LOUVRE[0] + 0.10, LOUVRE[1] - 0.06), M.dark)
        slot.data.transform(_turn(st.x(s), mid, a))


def _turn(x: float, l: float, a: float):
    from mathutils import Matrix
    return Matrix.Translation((x, l, 0)) @ Matrix.Rotation(a, 4, "Z") @ Matrix.Translation((-x, -l + DRUM_R - 0.02, 0))


def boarding_plates(st: K.Station, M, s: tuple[float, float], right: float, left: float) -> None:
    """[VISIT] inside every black door tile a black plate between two yellow bars: the outer arrows point in to the door,
    the two between them point out."""
    ends = D.door_marks(s[1], *s)[0]
    wide, deep = PLATE
    x0, y, w, h = (v / SIGNS_PX for v in SLOTS["plate"])
    for side, edge, inward, marks in (("r", right, 1, ends), ("l", left, -1, [s[0] + s[1] - m for m in ends])):
        near = edge + inward * (STRIP_IN + 0.01)
        for k, at in enumerate(marks):  # the top of the drawing lies toward the track
            K.picture(st, f"board_plate_{side}_{k}", (st.x(at) + inward * wide / 2, near, PLAT + 0.004), (-inward * wide, 0, 0), (0, inward * deep, 0), M.prints,
                      crisp=False, uv=(x0, 1 - y - h, x0 + w, 1 - y))


def over_track(st: K.Station, M, side: str, track: float, sgn: int, s: tuple[float, float], every: float, under) -> None:
    """[VISIT] a pipe along the vault's lower fold on brackets, and the short stubs of old hangers. sgn: +1 where the wall is
    on the track's low-l side; every: the brackets' spacing; under(d): the vault's height d metres out from the track."""
    d, u = VAULT_PIPE
    K.pipe(st, f"vault_pipe_{side}", [(st.x(s[0]), track - sgn * d, u), (st.x(s[1]), track - sgn * d, u)], 0.035, M.pipe)
    bracket = K.box(st, f"vault_bracket_{side}", (s[0] + 1.2, s[0] + 1.26), tuple(sorted((track - sgn * (d - 0.04), track - sgn * (d + 0.10)))), (u - 0.06, u + 0.09), M.pipe)
    stub = K.box(st, f"vault_stub_{side}", (s[0] + 2.4, s[0] + 2.44), (track - 0.02, track + 0.02), (under(0.0) - 0.22, under(0.0) + 0.02), M.pipe, drop="z+")
    count = int((s[1] - s[0]) / every) - 1
    K.array(bracket, count, every)
    K.array(stub, count // 2, 2 * every)


def on_the_beams(st: K.Station, M, s: tuple[float, float], right: float, left: float) -> None:
    """[VISIT] a conduit under each edge beam, and on it red and white alarms and, now and then, a camera."""
    for side, l in (("r", right + 0.05), ("l", left - 0.05)):
        K.pipe(st, f"beam_conduit_{side}", [(st.x(s[0]), l, CEILING - 0.03), (st.x(s[1]), l, CEILING - 0.03)], 0.014, M.steel)
        inward = 0.16 if side == "r" else -0.16
        for k in range(int((s[1] - s[0] - 8.0) / 12.0) + 1):
            x = s[0] + 8.0 + 12.0 * k + (3.0 if side == "l" else 0.0)
            K.cylinder(st, f"alarm_{side}_{k}", x, l + inward, (CEILING - 0.09, CEILING), 0.055, M.red, 10, caps=True)
            K.cylinder(st, f"alarm_{side}_{k}_cap", x, l + inward, (CEILING - 0.15, CEILING - 0.09), 0.045, M.white, 10, caps=True)
            if k % 4 == 1:
                K.lathe(st, f"camera_{side}_{k}", [(0.0, -0.17), (0.06, -0.15), (0.09, -0.09), (0.10, -0.02), (0.03, 0.0), (0.025, 0.14)], x + 2.0, l + 2 * inward, CEILING - 0.13, M.louvre, steps=12)


def self_check() -> None:
    import json
    p = next(s for s in json.loads((K.ROOT / "assets" / "sf" / "centerline_red.json").read_text())["stations"] if s["name"] == "Downtown Berkeley")
    p0, p1 = p["s_platform_start"], p["s_platform_end"]
    solid = [*piers(p0), (drum_s() - DRUM_R, drum_s() + DRUM_R), W.ELEVATOR]
    assert len(piers(p0)) == 8, piers(p0)
    for a, b in solid:
        assert p0 < a < b < p1 and all(b + 0.8 < o.s[0] or a - 0.8 > o.s[1] for o in W.OPENINGS), f"{a:.1f} to {b:.1f} stands under an opening"
    solid.sort()
    assert all(b + 2.0 < c for (_, b), (c, _) in zip(solid, solid[1:])), solid
    boxes = [(x, y, x + w, y + h) for x, y, w, h in SLOTS.values()]
    assert all(max(b) <= SIGNS_PX for b in boxes) and all(a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1] for i, a in enumerate(boxes) for b in boxes[:i]), "drawings overlap"
    print("downtown_berkeley_fittings: self-check passed; piers", [f"{a:.1f}" for a, _ in piers(p0)], "drum", round(drum_s(), 1))


if __name__ == "__main__":
    self_check()
