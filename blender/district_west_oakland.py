"""West Oakland (the stretch west_oakland, and red_north below s 23000): 7th Street's shops and flats, the sheds, the trailer yards and the old wooden houses behind.
house_districts.py finds this file by its name and says what each part of it does.

What stands where was read off two rides, with the plan's outlines drawn over the pictures:
  [FILM]    Tunnel Vision (2019), data/reference/frames/red/north/red-north_s+018500 to +019500_open_bridge_film.jpg
  [CABCAM]  BART's 2025 ride, video yYVpPqd66FA at 255 to 262 s; the same places, _cabcam.jpg
The buildings are named by their OpenStreetMap numbers. Colours are read by eye from sunlit walls, and every size
not given by the plan is ASSUMED from the pictures or from common practice.

  tools/lidar/.venv/bin/python blender/district_west_oakland.py      runs the check
"""
from __future__ import annotations

from types import SimpleNamespace

import numpy as np

import house_details as details
from billboard_faces import face as billboard_face
import house_fronts as fronts
from house_places import track_points

CONCRETE, TILES = (204, 192, 180), (116, 76, 58)
WHITE, SHADE, GALVANISED = (238, 238, 234), (64, 62, 60), (170, 174, 174)
VIEW_M, EDGE_ON = 200.0, 0.1    # a wall counts as seen from track this near, unless nearly edge-on
CORNICE_M, BRACKET_M = 90.0, 60.0  # how near the track a building gets a cornice, boards and a fire escape, and brackets

YARDS = True  # small things only the lidar knows are trailers and containers here, so house_fronts.py keeps them as such
# Cream, white and grey stucco and boards with a few strong ones: both rides at s 18900 to 19500
PAINTS = {
    "house": ((22, (238, 237, 232)), (18, (234, 226, 206)), (12, (214, 200, 174)), (8, (232, 218, 172)), (13, (204, 206, 206)),
              (9, (150, 152, 152)), (6, (112, 104, 98)), (5, (134, 150, 168)), (3, (166, 176, 152)), (4, (206, 172, 148))),
    # trailers and containers: the post office's yard at s 18850 to 18950 is nearly all white
    "box": ((62, (232, 232, 228)), (16, (196, 198, 198)), (9, (146, 74, 58)), (5, (70, 96, 130)), (4, (176, 110, 70)), (4, (98, 122, 108)))}

# assets/landmarks has models of the post office, the port shed, Esther's Orbit Room, Slim Jenkins Court and the Black
# Panther building, so open_air_drawn.py takes those out before this file is asked
POST_WING, POST_CANOPY, YELLOW, BRICK, BILLBOARD = "w52538635", "l11393_7369_165", "w394485423", "w473389236", "w473388713"

KINDS = {POST_WING: "office", POST_CANOPY: "blank", BILLBOARD: "works", "w374898052": "shop"}
# One building's own paint, where both rides show it. Stronger than house_fronts.MOST_HUE where the pictures are.
# Brick is paler than the pictures: the film's colours turn (168, 98, 80) into orange, and the
# Cab Cam shows the block at s 19340 as about (206, 159, 145) in the sun (north frame f0516).
RED_BRICK = (164, 126, 114)
WEARS = {POST_WING: CONCRETE, POST_CANOPY: (92, 88, 84), "w250958276": (176, 176, 174), YELLOW: (232, 206, 142), BRICK: RED_BRICK, BILLBOARD: (232, 234, 232),
         "w473389361": (238, 230, 232), "w473389838": (118, 108, 100), "w473389271": (236, 232, 212), "w374898051": (226, 224, 212), "w374898050": (238, 238, 238),
         "w473389298": (222, 228, 234), "w473072666": (104, 104, 108), "w473072900": (116, 106, 100), "w473072818": (168, 176, 200), "w473072647": (216, 206, 164),
         "w473072863": (236, 226, 180), "w473072756": (240, 236, 220), "w473072889": RED_BRICK, "w473072719": RED_BRICK, "w374898052": (240, 238, 232),
         "w374898054": (238, 238, 236), "w310586845": (226, 194, 128), "w310586846": RED_BRICK, "w473066672": (240, 234, 214)}


def kind(row: dict, ring: np.ndarray, height: float) -> str | None:
    return KINDS.get(row["id"])


def seen(b, least: float):  # noqa: ANN001, ANN201
    """(number, wall) of every wall this long that a driver on some stretch of open track looks at. Building.walls asks only for the nearest track, which misses the ends a train runs toward."""
    for k, (p, q) in enumerate(zip(b.ring, np.roll(b.ring, -1, axis=0))):
        n = float(np.hypot(*(q - p)))
        if n < least or b.site.around.hidden(b.site.i, p, q) >= b.eave - 1.0:
            continue
        to = track_points() - (p + q) / 2
        away = (to @ np.array([(q - p)[1], -(q - p)[0]])) / n
        far = np.hypot(*to.T)
        if ((far < VIEW_M) & (away > EDGE_ON * far)).any():
            yield k, fronts.plain_wall(b.out, p, q)


def ends(b, k: int) -> tuple:  # noqa: ANN001
    return b.ring[k], b.ring[(k + 1) % len(b.ring)]


def crop(group: str, k: int, x0: float, x1: float, z0: float, z1: float) -> list:
    return fronts.cell_uv(group, k, x0, x1, z1, z0)


def repaint(b, rgb: tuple) -> None:  # noqa: ANN001
    """Give the walls already drawn another paint, and the parts mixed from it. Known limit: looks every face of the tile over; goes away once the district file may name a building's paint."""
    new = {tuple(f * v for v in b.paint): tuple(f * v for v in rgb) for f in (1.0, 0.9, 0.8, 0.5)}
    b.out.rgb[:] = [new.get(c, c) for c in b.out.rgb]
    b.paint = rgb


def lean(w: details.Wall, x0: float, x1: float, low: tuple, high: tuple, rgb: tuple, under: bool = False) -> None:
    """A face leaning out of or back to the wall, between (out, height) low and high, with its two ends."""
    (d0, z0), (d1, z1) = low, high
    w.quad(((x0, d0, z0), (x1, d0, z0), (x1, d1, z1), (x0, d1, z1)), rgb)
    for x, way in ((x0, 1), (x1, -1)):
        end = [(x, 0.0, z0), (x, d0, z0), (x, d1, z1), (x, 0.0, z1)][:4 if d1 else 3]
        w.out.add([w.at(*p) for p in end[::way]], w.plain[:len(end)], rgb)
    if under:
        w.quad(((x0, 0.0, z0), (x1, 0.0, z0), (x1, d0, z0), (x0, d0, z0)), tuple(0.55 * v for v in rgb))


def glazed(w: details.Wall, x0: float, x1: float, z0: float, z1: float, frame: tuple, out: float = 0.05) -> None:
    """A window of its own in its frame, `out` from the wall."""
    w.quad(((x0, out, z0), (x1, out, z0), (x1, out, z1), (x0, out, z1)), (236, 236, 236), crop("short", 0, 3.31, 4.29, 0.91, 2.19))
    for a, c, lo, hi in ((x0 - 0.1, x1 + 0.1, z1, z1 + 0.12), (x0 - 0.15, x1 + 0.15, z0 - 0.12, z0), (x0 - 0.1, x0, z0, z1), (x1, x1 + 0.1, z0, z1)):
        w.box(a, c, lo, hi, out + 0.08, frame, "ftb" if c - a > 0.2 else "flr")


def cornice(w: details.Wall, b) -> None:  # noqa: ANN001
    """The wooden cornice of an Italianate house or shop, on brackets where the front is a house's; one in three has a false front over it."""
    z, rgb = b.eave, WHITE if b.seed % 2 else b.paint
    lean(w, -0.1, w.length + 0.1, (0.16, z - 0.5), (0.5, z - 0.08), rgb, True)
    w.box(-0.1, w.length + 0.1, z - 0.08, z + 0.1, 0.55, rgb, "ft")
    if b.seed % 3 == 0 and w.length > 5:
        a, c = 0.22 * w.length, 0.78 * w.length
        w.box(a, c, z + 0.1, z + 1.15, 0.12, b.paint, "ftlr", -0.12)
        w.box(a - 0.1, c + 0.1, z + 1.15, z + 1.3, 0.25, rgb, "ftb", -0.2)
    for x in np.linspace(0.12, w.length - 0.28, max(3, int(w.length / 1.4))) if b.site.d_track < BRACKET_M and w.length < 14 else ():
        w.box(x, x + 0.16, z - 0.85, z - 0.45, 0.2, rgb, "flr")


def boards(w: details.Wall, b) -> None:  # noqa: ANN001
    """What an old wooden house wears on every wall: corner boards, a frieze under the eaves, a darker foot and a downpipe."""
    trim, n = WHITE if b.seed % 4 else tuple(0.75 * v for v in b.paint), w.length
    w.box(0, n, b.eave - 0.5, b.eave - 0.22, 0.07, trim, "f")
    w.box(0, n, b.base, b.base + 0.55, 0.07, tuple(0.6 * v for v in b.paint), "ft")
    for x in (0.0, n - 0.14):
        w.box(x, x + 0.14, b.base, b.eave - 0.2, 0.08, trim, "f")
    x = 0.4 if b.seed % 2 else n - 0.5
    w.box(x, x + 0.1, b.base, b.eave - 0.2, 0.16, tuple(0.8 * v for v in b.paint), "flr")


def roof_bits(b) -> None:  # noqa: ANN001
    """A vent pipe and a hatch on a small flat roof: the bridge is high enough to look down on it."""
    mid, turn = b.ring.mean(0), (b.ring[1] - b.ring[0]) / max(np.hypot(*(b.ring[1] - b.ring[0])), 1e-6)
    for corner, off, size, up in ((0, 0.45, 0.3, 0.9), (1, 0.4, 0.9, 0.5)):
        at = mid + (b.ring[(b.seed + corner) % len(b.ring)] - mid) * off
        if fronts.inside(at[None], b.ring)[0]:
            details.block(b.out, *at, b.eave, b.eave + up, size, size, turn, GALVANISED, fronts.PLAIN)


def old_house(b) -> None:  # noqa: ANN001
    """The trim of the wooden houses and flats: what a wall wears depends on whether it is the street's."""
    if b.flat:
        roof_bits(b)
    for n, (k, w) in enumerate(seen(b, 4.5)):
        if b.flat and k == b.street():
            cornice(w, b)
        elif n == 0 and b.seed % 3 == 1 and b.eave - b.base > 8.0 and w.length > 8 and b.site.around.free(b.site.i, *ends(b, k), 1.2):
            fire_escape(w, b, 0.3 * w.length)
        elif b.site.around.yard(b.site.i, *ends(b, k)) < b.eave - 1.0:
            boards(w, b)


def dock(w: details.Wall, x: float, z: float, seed: int) -> None:
    """A loading door at truck height: a platform, a steel door and a canopy."""
    w.box(x, x + 3.4, z, z + 1.15, 0.5, details.CONCRETE, "ftlr")
    w.quad(((x + 0.2, 0.06, z + 1.15), (x + 3.2, 0.06, z + 1.15), (x + 3.2, 0.06, z + 3.95), (x + 0.2, 0.06, z + 3.95)), (222, 222, 218), crop("works_ribs", 0, 1.65, 5.65, 0.1, 2.65))
    lean(w, x - 0.3, x + 3.7, (1.5, z + 4.15), (0.0, z + 4.6), ((150, 154, 152), (108, 120, 128), (158, 92, 70))[seed % 3], True)


def shed_top(b) -> None:  # noqa: ANN001
    """The vent along the ridge of a long gabled or hipped shed."""
    ring = fronts.simple(b.ring)
    way = max(ring[1] - ring[0], ring[2] - ring[1], key=lambda v: np.hypot(*v))
    if not b.flat and len(ring) == 4 and b.top - b.eave >= 1.0:
        details.block(b.out, *ring.mean(0), b.top - 0.35, b.top + 0.45, 0.5 * np.hypot(*way), 1.1, way / np.hypot(*way), GALVANISED, fronts.PLAIN, fronts.LOUVRES)


def fire_escape(w: details.Wall, b, x: float) -> None:  # noqa: ANN001
    """Iron landings under the upper windows with a stair between them, black paint on it."""
    iron, step, floors = (58, 56, 56), fronts.STOREY_M, int((b.eave - b.base - 1.5) // fronts.STOREY_M)
    for j in range(1, floors + 1):
        z = b.base + j * step
        w.box(x, x + 4.0, z - 0.08, z, 1.0, iron, "ftblr")
        for rail in (0.5, 1.0):
            w.box(x, x + 4.0, z + rail - 0.04, z + rail, 1.0, iron, "ft", 0.95)
        for post in (x, x + 1.97, x + 3.94):
            w.box(post, post + 0.06, z, z + 1.0, 1.0, iron, "flr", 0.94)
        if j < floors:
            w.quad(((x + 0.4, 0.8, z), (x + 0.7, 0.8, z), (x + 3.5, 0.8, z + step), (x + 3.2, 0.8, z + step)), iron)


def raised_wall(b) -> None:  # noqa: ANN001
    """Under a roof that slopes one way, the high wall goes on blank over the top storey: give it a row of windows."""
    corners = np.concatenate([np.zeros((1, 3))] + [c for c in b.out.co[b.since:] if len(c) == 3])
    for _, w in seen(b, 3.0) if b.row["roof"] == "skillion" else ():
        high = min(corners[np.hypot(*(corners[:, :2] - w.at(x, 0, 0)[:2]).T) < 0.15][:, 2].max(initial=b.eave) for x in (0.0, w.length))
        n = max(1, int(w.length / 3.2)) if high > b.eave + 1.3 else 0
        for x in (np.arange(n) + 0.5) * w.length / max(n, 1):
            glazed(w, x - 0.5, x + 0.5, b.eave + 0.2, min(high - 0.4, b.eave + 1.5), WHITE)


def post_canopy(b) -> None:  # noqa: ANN001
    """The flat white roof over the post office's doors, which the lidar alone knows ([CABCAM] 257.1 s)."""
    for w in (fronts.plain_wall(b.out, *ends(b, k)) for k in range(len(b.ring))):
        w.box(-0.6, w.length + 0.6, b.eave - 0.5, b.eave + 0.1, 0.6, (214, 214, 210), "ftb")


def yellow_front(b) -> None:  # noqa: ANN001
    """The yellow building with brown tile skirts and a small tower at s 19280 ([CABCAM] 257.5 to 257.9 s)."""
    for _, w in seen(b, 10.0):
        for a, c in ((0.16, 0.42), (0.58, 0.94)):
            lean(w, a * w.length, c * w.length, (0.8, b.eave - 0.2), (0.0, b.eave + 0.95), TILES, True)
    turn = (b.ring[2] - b.ring[1]) / np.hypot(*(b.ring[2] - b.ring[1]))
    mid, z = b.ring[1] + turn * 2.2 + np.array([-turn[1], turn[0]]) * 2.2, b.eave + 1.9
    details.block(b.out, *mid, b.eave, z, 4.0, 4.0, turn, b.paint, fronts.PLAIN)
    u, v = turn * 2.6, np.array([-turn[1], turn[0]]) * 2.6
    eaves = (mid - u - v, mid + u - v, mid + u + v, mid + v - u)
    for p, q in zip(eaves, eaves[1:] + eaves[:1]):
        b.out.add([(*p, z), (*q, z), (*mid, z + 1.5)], fronts.PLAIN[:3], TILES)


def brick_flats(b) -> None:  # noqa: ANN001
    """The old brick block at s 19340: two brick stair heads on the roof, pale lines at the floors ([CABCAM] 257.6 s), and a fire escape (ASSUMED)."""
    turn, mid = (b.ring[1] - b.ring[0]) / np.hypot(*(b.ring[1] - b.ring[0])), b.ring.mean(0)
    for off, size, up in ((-7.0, 4.4, 3.4), (9.0, 2.6, 2.4)):
        details.block(b.out, *(mid + turn * off), b.eave, b.top + up, size, size, turn, b.paint, fronts.PLAIN)
    walls = [w for _, w in seen(b, 10.0)]
    for w, z in ((w, z) for w in walls for z in (b.base + 3.6, b.eave - 0.7)):
        w.box(0, w.length, z, z + 0.3, 0.1, (206, 190, 170), "ftb")
    fire_escape(walls[0], b, walls[0].length * 0.4)


def billboard(b) -> None:  # noqa: ANN001
    """The board on the low white roof at s 19400, turned to trains from the tube ([FILM] s 19360, [CABCAM] 258.4 s). Blue with a yellow band and a white one, as there (blender/billboard_faces.py)."""
    w, z = fronts.plain_wall(b.out, np.array([12109.6, 7640.0]), np.array([12106.4, 7628.6])), b.top - 0.6
    w.box(0, w.length, z, z + 4.2, 0.15, WHITE, "ftblr", -0.15)
    w.quad(((w.length, -0.15, z), (0, -0.15, z), (0, -0.15, z + 4.2), (w.length, -0.15, z + 4.2)), SHADE)
    for k, (x0, x1, lo, hi, rgb) in enumerate(billboard_face("west_oakland", w.length - 0.5, 3.7)):  # an invented advert in the real one's colours
        d = 0.17 if k == 0 else 0.19
        w.quad(((0.25 + x0, d, z + 0.25 + lo), (0.25 + x1, d, z + 0.25 + lo), (0.25 + x1, d, z + 0.25 + hi), (0.25 + x0, d, z + 0.25 + hi)), rgb)
    for x in (1.5, w.length - 1.8):
        w.box(x, x + 0.3, b.eave - 1.0, z, -0.2, SHADE, "flr", -0.5)


KNOWN = {POST_CANOPY: post_canopy, YELLOW: yellow_front, BRICK: brick_flats, BILLBOARD: billboard}


def extras(b) -> None:  # noqa: ANN001
    """The building's own paint and parts where it is one a driver knows; else what its kind and age would have."""
    name = b.row["id"]
    if name in WEARS:
        repaint(b, WEARS[name])
    raised_wall(b)
    if name in KNOWN:
        KNOWN[name](b)
    elif b.kind == "works":
        shed_top(b)
        for k, w in seen(b, 14.0) if b.site.d_track < CORNICE_M and b.eave - b.base > 4.7 else ():
            for n in range(min(3, int(w.length // 14))):
                dock(w, 3.0 + 12.0 * n, b.base, b.seed + k)
    elif b.site.d_track < CORNICE_M:
        old_house(b)


def check() -> None:
    out, normal = fronts.Quads(), lambda q: np.cross(q[1] - q[0], q[2] - q[0])
    w = details.Wall(out, np.array([0.0, 0.0]), np.array([10.0, 0.0]), fronts.PLAIN)
    lean(w, 1.0, 9.0, (0.8, 3.0), (0.0, 4.0), TILES, True)
    assert normal(out.co[0])[2] > 0 > normal(out.co[0])[1] and normal(out.co[-1])[2] < 0, "a skirt faces up and out, its underside down"
    assert normal(out.co[1])[0] < 0 < normal(out.co[2])[0], "its ends face apart"

    repaint(SimpleNamespace(out=out, paint=TILES), CONCRETE)
    assert TILES not in out.rgb and CONCRETE in out.rgb
    print("district_west_oakland: ok")


if __name__ == "__main__":
    check()
