"""North Berkeley station, the island in its underground box as seen from the cab, built and baked in
Blender.

What it makes: the box from 20 m before to 20 m past the platform (STATION_BOX_M, where the tunnels
take over); its walls of pale upright panels between orange-brown pilasters over a dark base; the dark
open space over each track with its steel trusses; the island's cream louvred ceiling with a dark
fascia along each edge that carries a lamp line and the name boards; the island in red quarry tiles
with drum benches, a white enclosure, the elevator near the south end and LED boards; the open well with two
stairs over its middle, an escalator beyond each end and the hall above (north_berkeley_climbs.py); the headwalls round the two tunnel mouths. Baked with Cycles lamps as 12th Street
(build_station_red_oakland.py) and exported as assets/sf/stations/red_north_berkeley.glb in chunks
station_north_berkeley_sNNNNN_sNNNNN, registered in assets/sf/models.d/station_red_north_berkeley.json
(kind station, route red).

How to run it, through the heavy slot like every Blender job:
  python3 blender/procedural_textures.py north_berkeley
  /usr/bin/time -l /Applications/Blender.app/Contents/MacOS/Blender --background \\
      --python blender/build_station_north_berkeley.py [-- --no-bake]
  python3 blender/build_station_north_berkeley.py        # self-check, plain Python

Station frame: s along assets/sf/centerline_red.json, l metres left of the Richmond-bound track, u
metres above its top of rail.

Facts, and where they come from:
  [WIKI]    Wikipedia, "North Berkeley station": underground under Sacramento Street, one island
            platform between two tracks.
  [CABCAM]  BART's 2025 Cab Cam, Red Line from Millbrae to Richmond (yYVpPqd66FA), 389 to 393 s
            (data/stations/red_survey/north_berkeley/cc_sheet.jpg): the island on the left in glossy
            red-brown tiles, pale upright panels on the wall right of our track with an orange-brown
            pilaster now and then, black open space with steel trusses over the track, the island's
            cream ceiling with a dark edge, white enclosures standing on the island.
  [PHOTO]   Commons (data/stations/red_survey/north_berkeley/photos_sheet.jpg): "North Berkeley BART
            station 2016 1.jpg" and "North Berkeley BART station platform January 2026.jpg" (the cream
            louvred ceiling, the dark sloping fascias with lamps and tilted NORTH BERKELEY boards, the
            panels and pilasters over a dark base, a round stone bench, LED boards), "Platform
            elevator at North Berkeley station, April 2018.JPG" (the elevator in white walls with
            dark bronze frames, red quarry tiles in running bond).
  [SRC]     station_open.py: BART's 1.66 m edge and 1.07 m platform; tunnel_common.py: the tunnel box
            (BOX_LEFT, BOX_RIGHT, BOX_TOP) the headwalls open onto.
  [ASSUMED] not visible in the frames or photos; chosen to look right. The other track stays where
            centerline_red_other.json lays it (red_line_stations.py's 8.5 m island).
"""
from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))

import led_case as LedCase  # noqa: E402
import north_berkeley_ceiling as Ceiling  # noqa: E402
import north_berkeley_climbs as W  # noqa: E402
import north_berkeley_fittings as Fit  # noqa: E402
import north_berkeley_signs as Signs  # noqa: E402
from station_spacing import spaced  # noqa: E402
from station_files import platform_ends, write_station  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
CENTERLINE = ROOT / "assets" / "sf" / "centerline_red.json"
OTHER_LINE = ROOT / "assets" / "sf" / "centerline_red_other.json"
NAME, KEY, GLB_NAME = "North Berkeley", "north_berkeley", "red_north_berkeley"
TEX = ROOT / "data" / "stations" / KEY / "tex_proc"

EDGE, PLAT = 1.66, 1.07  # [SRC]
BOX_M = 20.0  # [SRC] tunnel_common.STATION_BOX_M
BOX_LEFT, BOX_RIGHT, BOX_TOP = 2.75, -2.25, 4.45  # [SRC] tunnel_common: the tunnel box round a track
DECK = -0.45  # the trackbed, just under the track model's slab (-0.42)
WALL_OUT = 2.4  # [CABCAM] the wall about a walkway's width past the track's clearance, [ASSUMED]
# [PHOTO] 2016 1 and 2, measured with the platform's edge and the tracks as the ruler: the panels stand straight from just
# under the platform's height to 2.9 to 3.0 m over it, on a black foot that stands a little proud. The Cab Cam's lens bends them.
BASE_TOP, BASE_OUT = PLAT - 0.2, 0.12
WALL_TOP = PLAT + 3.0
# The street stands at least 7.85 m over our rail here (the lidar ground after, and the box's
# dark roof stays a slab under it (K.check_built).
VOID_TOP = PLAT + 5.6  # [CABCAM] the dark roof over the tracks, [ASSUMED] height
PILASTER_EVERY, PILASTER_W = 5.5, 0.35  # [PHOTO] 2016 1: 1.8 of the ceiling's bays, good to a tenth
CEILING = PLAT + 3.2  # [PHOTO] the beams' foot: 3.0 to 3.2 m in 2016 1, 2 and April 2018
BEAM_EVERY, LOUVRE_DEEP = 3.05, 0.52  # [PHOTO] 2016 1: a deep beam every 2.8 to 3.3 m, taken as 10 ft; how far the soffit lies over their foot
BEAM_THICK, FLANGE_WIDE, FLANGE_HIGH = 0.16, 0.26, 0.11  # [PHOTO] the smooth strip along each beam's foot
PANEL_DEEP = 0.065  # [PHOTO] 2016 2: how far each pressed panel is hollowed at mid height, [ASSUMED] from their shading
COFFER_IN = 0.5  # [PHOTO] from the platform's edge to the outside of the beam that closes the coffer
TRUSS_IN = 0.36  # from the platform's edge to the middle of the trusses' first bar along the track, beside the coffer (trusses)
TRUSS_HIGH = 1.0  # [PHOTO] the open black trusses over each track, [ASSUMED] height
LAMPS_EVERY, PENDANT_EVERY = 4, 4  # [PHOTO] in bays: a row of tubes across the coffer; a lamp on two rods
# [PHOTO] April 2018 and 2016 1, over the platform's south end: the elevator's glass front looks north, its walls run back to the end
# room, and a white pier with the fire hose stands before it. The pier's distance is good to 2 m.
ELEVATOR_FRONT, ELEVATOR_HALF, ELEVATOR_LOBBY = 5.6, 1.25, 2.5
PIER_IN, PIER_DEEP, PIER_HALF = 8.4, 1.0, 0.98
SOUTH_BENCHES = (21.4, 41.4)  # [PHOTO] 2016 1 and [YOUTUBE] t142.5: 12 m from the pier, then 20 m on
NORTH_BENCH = 76.0  # from the north end
LAMP_EVERY = 4.8  # bake lamps along the platform
VOID = (0.060, 0.055, 0.048)  # [PHOTO] January 2026: dim concrete behind the trusses; at 0.015 they were black on black
WHITE = (1.0, 0.96, 0.90)  # fluorescent, as build_station_red_oakland.py
CEILING_W, COFFER_W, FASCIA_W, WALL_W = 85.0, 30.0, 40.0, 42.0  # set by eye against the photos, in the preview


def plat() -> tuple[float, float]:
    return platform_ends(CENTERLINE, NAME)


def gap() -> tuple[float, float]:
    p0, p1 = plat()
    return p0 - BOX_M, p1 + BOX_M


def southbound_l() -> float:
    import station_open as O
    p0, p1 = plat()
    return O.other_track_l(CENTERLINE, OTHER_LINE, (p0 + p1) / 2)


def layout() -> SimpleNamespace:
    sb = southbound_l()
    right, left = EDGE, sb - EDGE
    return SimpleNamespace(sb=sb, right=right, left=left, mid=(right + left) / 2, wall_r=-WALL_OUT, wall_l=sb + WALL_OUT)


def enclosure_s() -> tuple[float, float]:
    """[CABCAM] the white enclosure ahead of the Cab Cam's stop."""
    _, p1 = plat()
    return p1 - 38.0, p1 - 36.0


def elevator_s() -> tuple[float, float]:
    """From the end room's front to the elevator's glass."""
    p0 = plat()[0]
    return p0 - ROOM_FRONT, p0 + ELEVATOR_FRONT


def pier_s() -> tuple[float, float]:
    p0 = plat()[0]
    return p0 + PIER_IN, p0 + PIER_IN + PIER_DEEP


def log(*a: object) -> None:
    print("[north_berkeley]", *a, flush=True)


# ================================================================ Blender

def materials():
    import station_kit as K
    m = K.material
    return SimpleNamespace(
        floor=m("nb_floor", (1, 1, 1), 0.16, tex=TEX / "floor.jpg"),  # [CABCAM] polished red brick
        coping=m("nb_coping", (1, 1, 1), 0.6, tex=TEX / "coping.jpg"),
        yellow=m("nb_tactile", (1, 1, 1), 0.7, tex=TEX / "tactile.jpg"),
        door=m("nb_door_tile", (1, 1, 1), 0.6, tex=TEX / "door_tile.jpg"),
        edge=m("nb_edge", (1, 1, 1), 0.85, tex=TEX / "concrete.jpg"),
        fascia=m("nb_concrete", (1, 1, 1), 0.9, tex=TEX / "concrete.jpg"),
        parapet=m("nb_parapet", (1, 1, 1), 0.9, tex=TEX / "concrete.jpg"),
        panels=m("nb_panels", (1, 1, 1), 0.45, 0.0, tex=TEX / "panels.jpg"),
        pilaster=m("nb_pilaster", (1, 1, 1), 0.7, tex=TEX / "pilaster.jpg"),  # [CABCAM] dull orange-brown, weathered
        base=m("nb_base", (0.028, 0.029, 0.031), 0.7),  # [PHOTO] the dark band along the wall's foot
        void=m("nb_void", VOID, 0.95),  # [CABCAM] the dark space over the tracks
        truss=m("nb_truss", (0.045, 0.045, 0.043), 0.6, 0.1),  # [PHOTO] black steel, just seen before the black behind it
        ceiling=m("nb_ceiling", (1, 1, 1), 0.7, tex=TEX / "ceiling.jpg"),  # in panels with joints
        louvre=m("nb_louvre", (1, 1, 1), 0.45, 0.2, tex=TEX / "louvre.jpg"),  # [YOUTUBE] OdRCbAlknHc still 001: quilted metal
        flange=m("nb_flange", (0.78, 0.75, 0.69), 0.45),  # the coping round the well above
        beam_foot=m("nb_beam_foot", (1, 1, 1), 0.45, tex=TEX / "beam_foot.jpg"),  # [PHOTO] the beams' smooth foot, with its joints
        tiles_red=m("nb_foot_tile", (0.17, 0.062, 0.036), 0.5),  # [PHOTO] April 2018: a row of red tiles along the white walls' foot
        wall_white=m("nb_wall_white", (1, 1, 1), 0.7, tex=TEX / "plaster.jpg"),  # [PHOTO] the well's plaster, stained
        enclosure=m("nb_enclosure", (1, 1, 1), 0.5, tex=TEX / "enclosure.jpg"),  # [YOUTUBE] still 001: enamel panels
        ads=m("nb_adverts", (1, 1, 1), 0.3, tex=TEX / "ads.jpg", emit=0.6),  # [DRAWN] backlit posters, station_posters_drawn.py
        bronze=m("nb_bronze", (0.10, 0.08, 0.06), 0.4, 0.7),  # [PHOTO] the elevator's frames
        bed=m("nb_bed", (0.05, 0.045, 0.04), 0.95),
        glass=m("nb_glass", (0.55, 0.65, 0.70), 0.08, alpha=0.3, double=True),
        mullion=m("nb_mullion", (0.03, 0.03, 0.035), 0.5),
        lamp=m("nb_lamp", (1.0, 0.97, 0.90), 0.5, emit=4.0),  # bright enough to glow in the sim
        sign=m("nb_sign", (0.90, 0.91, 0.92), 0.5, emit=0.8),
        ink=m("nb_ink", (0.02, 0.04, 0.12), 0.95),
        sign_dark=m("nb_sign_dark", (0.02, 0.02, 0.025), 0.5),
        dark_board=m("nb_board", (0.085, 0.091, 0.102), 0.5),  # [PHOTO] 2016 1 and 2, January 2026: under its lamp as bright as the wall
        dark_letters=m("nb_letters", (0.74, 0.70, 0.64), 0.5, emit=0.12),
        ink_light=m("nb_ink_light", (0.90, 0.92, 0.90), 0.5, emit=1.0),
        led=m("nb_led", (1.0, 0.08, 0.03), 0.5, emit=0.35),  # [CABCAM] the boards read as small dark boxes (line audit)
        trim=m("nb_trim", (0.03, 0.03, 0.03), 0.5),
        steel=m("nb_steel", (0.55, 0.56, 0.57), 0.35, 0.8),
        handrail=m("nb_handrail", (0.55, 0.56, 0.57), 0.3, 0.9),
        stair=m("nb_stair", (1, 1, 1), 0.85, tex=TEX / "worn.jpg"),  # [PHOTO] worn concrete risers
        step=m("nb_step", (1, 1, 1), 0.85, tex=TEX / "board.jpg"),  # [PHOTO] the flights' sides and the landing's edge, board-formed
        nosing=m("nb_nosing", (0.72, 0.42, 0.05), 0.7),  # [PHOTO] yellow
        teal=m("nb_teal", (1, 1, 1), 0.35, tex=TEX / "teal.jpg"),  # [PHOTO] the well's mosaic
        wood=m("nb_wood", (0.30, 0.13, 0.05), 0.6),  # [PHOTO] the benches under the landing
        daylight=m("nb_daylight", (0.86, 0.90, 0.94), 0.6, emit=1.2),  # [PHOTO] the hall's windows
        hall_wall=m("nb_hall_wall", (1, 1, 1), 0.8, tex=TEX / "hall_wall.jpg"),  # [PHOTO] fare lobby panorama: pale grey concrete
        dark=m("nb_dark", (0.02, 0.02, 0.02), 0.95),
        clad=m("nb_clad", (1, 1, 1), 0.34, 0.55, tex=TEX / "brushed.jpg"),  # [PHOTO] 2016 2 and 3: the escalators' brushed steel; half metal, as all of it would mirror a dark tunnel
        foot=m("nb_foot", (0.20, 0.085, 0.045), 0.7, emit=0.35),  # [CABCAM] the white boxes' brown foot
        map_case=m("nb_map_case", (1, 1, 1), 0.4, tex=TEX / "map_case.jpg", emit=0.6),  # [CABCAM]
        bench=m("nb_bench", (1, 1, 1), 0.85, tex=TEX / "stone.jpg"),  # [PHOTO] the round stone benches
        tube=m("nb_tube", (1.0, 0.97, 0.90), 0.5, emit=1.4),  # the lamps over the ways out
        fixture=m("nb_fixture", (0.80, 0.80, 0.77), 0.5, emit=0.28),  # [PHOTO] the lamps' white metal; it lights itself a little, as nothing on it is baked
        gate=m("nb_gate", (0.86, 0.86, 0.83), 0.5),  # [CABCAM] the white gates beside the end rooms
        go=m("nb_go", (0.05, 0.75, 0.25), 0.5, emit=1.0),  # [PHOTO] the fare gate's green arrow
        danger=m("nb_danger", (0.72, 0.05, 0.03), 0.5),  # BART's red DANGER plate on them
        exit_red=m("nb_exit_red", (0.9, 0.05, 0.03), 0.5, emit=0.85),  # [CABCAM] the red lamps over the ways out
        room_door=m("nb_room_door", (0.30, 0.31, 0.30), 0.5),
    )


def box_shell(st, M, L) -> None:
    """Bed, the walls (dark base, panels, pilasters), the dark space over each track with its trusses,
    and the headwalls."""
    import station_kit as K
    a, b = gap()
    K.sweep(st, "bed", [(L.wall_l, DECK), (L.wall_r, DECK)], a, b, M.bed, (5.0, 3.0), tile=(3.0, 3.0))
    for side, w, sgn in (("r", L.wall_r, 1), ("l", L.wall_l, -1)):
        look = (w + sgn * 3.0, 2.0)
        proud = w + sgn * BASE_OUT
        K.sweep(st, f"base_{side}", [(proud, DECK), (proud, BASE_TOP)], a, b, M.base, look, tile=(3.0, 1.0))
        K.sweep(st, f"base_top_{side}", [(proud, BASE_TOP), (w, BASE_TOP)], a, b, M.base, (w, 9.0), tile=(3.0, 1.0))
        K.sweep(st, f"panels_{side}", [(w, BASE_TOP), (w, WALL_TOP)], a, b, M.panels, look, tile=(2.4, 2.0), v_origin=0.0)
        K.sweep(st, f"void_wall_{side}", [(w, WALL_TOP), (w, VOID_TOP)], a, b, M.void, look, tile=(3.0, 3.0))
        pil = K.box(st, f"pilaster_{side}", (a + 1.0, a + 1.0 + PILASTER_W), tuple(sorted((w, w + sgn * 0.06))), (BASE_TOP, WALL_TOP), M.pilaster, (0.25, 1.0))
        K.array(pil, int((b - a - 2.0) / PILASTER_EVERY) + 1, PILASTER_EVERY)
    K.sweep(st, "void_roof", [(L.wall_r, VOID_TOP), (L.wall_l, VOID_TOP)], a, b, M.void, (L.mid, 0.0), tile=(3.0, 3.0))
    trusses(st, M, L)
    for end, s, t in (("in", a, 0.3), ("out", b, -0.3)):  # headwalls: everything but the two tunnel boxes
        x = tuple(sorted((s, s + t)))
        holes = [(0.0 + BOX_RIGHT, 0.0 + BOX_LEFT), (L.sb - BOX_LEFT, L.sb - BOX_RIGHT)]
        edges = [L.wall_r, *[v for h in holes for v in h], L.wall_l]
        for k, (l0, l1) in enumerate(zip(edges[::2], edges[1::2])):
            K.box(st, f"headwall_{end}_{k}", x, (l0, l1), (DECK, VOID_TOP), M.fascia, (3.0, 3.0))
        K.box(st, f"headwall_{end}_top", x, (L.wall_r, L.wall_l), (BOX_TOP, VOID_TOP), M.fascia, (3.0, 3.0))


AD_W, AD_U = 2.4, (2.05, 3.65)  # [YOUTUBE] OdRCbAlknHc still 012: a case of two posters, its foot at shoulder height


def ad_uv(n: int) -> tuple[float, float, float, float]:
    """(u0, v0, u1, v1) of case n's two posters in the atlas (proc_north_berkeley.adverts), half a pixel inside its slot."""
    import advert_atlas as A
    return A.uv(n, A.NORTH_BERKELEY)


def wall_adverts(st, M, L) -> None:
    """[YOUTUBE] OdRCbAlknHc stills 011, 012, 031: backlit advert cases in black frames on both walls, in every other bay
    between the pilasters along the platform."""
    import station_kit as K
    (p0, p1), (a, _) = plat(), gap()
    bays = [a + 1.25 + k * PILASTER_EVERY for k in range(int((p1 - a) / PILASTER_EVERY) + 1)]
    starts = [s + (PILASTER_EVERY - 0.25 - AD_W) / 2 for s in bays[::2] if p0 + 2.0 < s and s + PILASTER_EVERY < p1 - 2.0]
    n = 0
    for side, w, sgn in (("r", L.wall_r, 1), ("l", L.wall_l, -1)):
        for s in starts:
            K.box(st, f"ad_frame_{side}_{n:02d}", (s, s + AD_W), tuple(sorted((w, w + sgn * 0.12))), AD_U, M.trim)
            face, h = w + sgn * 0.125, AD_U[1] - AD_U[0] - 0.24
            if sgn > 0:  # the right wall faces the track at +l: the picture runs against s, as Glen Park's
                K.picture(st, f"ad_{side}_{n:02d}", (st.x(s + AD_W - 0.12), face, AD_U[1] - 0.12), (-(AD_W - 0.24), 0, 0), (0, 0, -h), M.ads, uv=ad_uv(n))
            else:
                K.picture(st, f"ad_{side}_{n:02d}", (st.x(s + 0.12), face, AD_U[1] - 0.12), (AD_W - 0.24, 0, 0), (0, 0, -h), M.ads, uv=ad_uv(n))
            n += 1


def bars(st, name: str, segments: list, half: float, mat) -> None:
    """Thin square steel bars through (s, l, u) points, one mesh, without a light picture: near black, and hundreds of them would
    take the room of whole walls in it."""
    import bmesh
    import station_kit as K
    from mathutils import Matrix, Vector
    bm = bmesh.new()
    for p, q in segments:
        a, b = Vector((st.x(p[0]), *p[1:])), Vector((st.x(q[0]), *q[1:]))
        cube = bmesh.ops.create_cube(bm, size=1.0)["verts"]
        turn = (b - a).to_track_quat("Z", "Y").to_matrix().to_4x4()
        bmesh.ops.transform(bm, matrix=Matrix.Translation((a + b) / 2) @ turn @ Matrix.Diagonal((2 * half, 2 * half, (b - a).length, 1.0)), verts=cube)
    K.uv_box(bm)
    K.mesh_object(st, name, bm, [mat], True)


def bays() -> list[float]:
    """The beams' middles along the ceiling."""
    a, b = gap()
    return spaced(a + BEAM_EVERY / 2, b - 0.5, BEAM_EVERY)


def trusses(st, M, L) -> None:
    """[PHOTO] January 2026, 2016 2 and 3: over each track an open frame of black steel, a truss across at every beam and angles along,
    with cables beside the island's ceiling. The black space shows through."""
    import station_kit as K
    a, b = gap()
    u0, u1 = CEILING + 0.12, CEILING + 0.12 + TRUSS_HIGH
    for side, w, edge in (("r", L.wall_r, L.right + COFFER_IN - 0.05), ("l", L.wall_l, L.left - COFFER_IN + 0.05)):
        at = lambda t: edge + (w - edge) * t  # noqa: B023, E731  from the coffer to the wall
        across, along = [], []
        for s in bays():
            across += [((s, at(0), u0), (s, at(1), u0)), ((s, at(0), u1), (s, at(1), u1))]
            across += [((s, at(k / 4), (u0, u1)[k % 2]), (s, at((k + 1) / 4), (u0, u1)[(k + 1) % 2])) for k in range(4)]
        for s, e in zip([a, *bays()], [*bays(), b]):
            along += [((s, at(t), u), (e, at(t), u)) for t, u in ((0.02, u0 + 0.05), (0.5, u0 + 0.05), (0.98, u0 + 0.05), (0.25, u1))]
            along += [((s, at(0.02), u0), (e, at(0.5), u0))]  # a brace in the flat of the lower side
        bars(st, f"truss_{side}", across, 0.035, M.truss)
        bars(st, f"truss_{side}_along", along, 0.03, M.truss)
        for k in range(4):  # [PHOTO] 2016 2: a bundle of cables along the coffer
            l = at(0.05 + 0.022 * k)
            K.long_box(st, f"cable_{side}_{k}", (a, b), (l - 0.018, l + 0.018), (u0 - 0.06, u0 - 0.024), M.truss, crisp=True)


def coffer(L) -> SimpleNamespace:
    """The island's ceiling as north_berkeley_ceiling.coffer takes it."""
    a, b = gap()
    return SimpleNamespace(a=a, b=b, beams=bays(), l0=L.right + COFFER_IN + BEAM_THICK, l1=L.left - COFFER_IN - BEAM_THICK, top=CEILING + LOUVRE_DEEP,
                           under=CEILING, foot=FLANGE_HIGH, thick=BEAM_THICK, wide=FLANGE_WIDE, deep=PANEL_DEEP)


def under_beam(s: float) -> float:
    """The beam nearest s: what hangs from the ceiling is fixed to one [PHOTO]."""
    return min(bays(), key=lambda beam: abs(beam - s))


def ceiling(st, M, L) -> None:
    """[PHOTO] the island's ceiling: a deep coffer, a tan soffit in square tiles between cream beams 10 ft apart, and the same
    beam along both edges. Lamps: a row of four across every fourth bay and a lamp on two rods in every fourth."""
    import station_kit as K
    a, b = gap()
    C = coffer(L)
    Ceiling.coffer(st, M, C)
    for side, out, sgn in (("r", C.l0 - BEAM_THICK, -1), ("l", C.l1 + BEAM_THICK, 1)):
        K.sweep(st, f"edge_{side}_back", [(out, CEILING + FLANGE_HIGH), (out, VOID_TOP)], a, b, M.void, (out + sgn * 3.0, 3.0), tile=(3.0, 3.0))  # black up to the dark roof
    for k, s in enumerate(bays()[:-1]):
        if k % LAMPS_EVERY == 1:
            Ceiling.lens_lamps(st, M, str(k), s, (C.l0 + 0.5, C.l1 - 0.5), C.top)
            Ceiling.plates(st, M, str(k), s + BEAM_EVERY / 2 + 0.2, L.mid, C.top)
        if k % PENDANT_EVERY == 3:
            Ceiling.pendant(st, M, str(k), s + BEAM_EVERY / 2, L.mid, CEILING, C.top)


LED_OUT = 2.06  # [PHOTO] January 2026: from the island's middle to a board's


def train_boards() -> tuple[float, ...]:
    """[CABCAM] yYVpPqd66FA, 388.5 to 390.2 s: the cab passes four pairs of red boards. Their places are counted from the last white
    box, with the pairs' own 4 m as the measure; good to about 5 m. The second hangs just before the well."""
    s0 = enclosure_s()[0]
    return s0 - 107.0, W.MIDDLE - W.WELL_HALF - 0.6, s0 - 38.0, s0 - 10.0


def island(st, M, L) -> None:
    import station_kit as K
    import station_open as O
    p0, p1 = plat()
    O.platform_slab(st, M, "island_r", (p0, p1), L.right, L.mid, DECK, None, stop=p1, floor_tile=(2.0, 2.0))
    O.platform_slab(st, M, "island_l", (p0, p1), L.left, L.mid, DECK, None, stop=p1, reverse=True, floor_tile=(2.0, 2.0))
    # the island's ends run on to the end rooms, with gates beside them (ends())
    for d, plan in W.escalators(CEILING, CEILING + LOUVRE_DEEP).items():  # [PHOTO] a dark board across the island before each
        s = under_beam(plan.foot - d * 1.2)
        Signs.way_beam(st, M, str(d), s, L.mid, CEILING - 0.5, d > 0, CEILING)
    # [CABCAM][YOUTUBE] zhhnBfexr2o t2.5, OdRCbAlknHc t142.5: a white pier near each end with the fire hose toward the platform's middle
    Fit.pier(st, M, "pier_north", enclosure_s(), (L.mid - PIER_HALF, L.mid + PIER_HALF), -1, PLAT, CEILING)
    Fit.pier(st, M, "pier_south", pier_s(), (L.mid - PIER_HALF + 0.2, L.mid + PIER_HALF + 0.2), 1, PLAT, CEILING)
    Signs.elevator_ways(st, M, enclosure_s()[0] + 0.25, (L.mid - PIER_HALF, L.mid + PIER_HALF), CEILING - 0.62, CEILING)
    Fit.elevator(st, M, elevator_s(), L.mid, ELEVATOR_HALF, ELEVATOR_LOBBY, PLAT, CEILING)
    K.bake_lamp(st, "L_elevator", "POINT", (st.x(elevator_s()[1] - ELEVATOR_LOBBY / 2), L.mid, CEILING - 0.35), 45.0, WHITE, shadow_soft_size=0.3)
    for k, s in enumerate(benches()):
        Fit.round_bench(st, M, f"bench_{k}", s, L.mid, PLAT)
    for k, s in enumerate(train_boards()):
        for side, number, out in (("r", 1, -1), ("l", 2, 1)):  # [PHOTO] January 2026: platform 1 is the Richmond track's
            LedCase.board(st, M, f"led_{k}_{side}", under_beam(s), L.mid + out * LED_OUT, CEILING, number)
    Signs.name_bands(st, M, NAME.upper(), (p0 + 5.0, p1 - 5.0), (L.right, L.left), chord=(TRUSS_IN, CEILING + 0.12 + 0.05 - 0.03))
    Signs.lift_boards(st, M, under_beam(elevator_s()[1] + 0.35), (L.mid - ELEVATOR_HALF + 0.3, L.mid + ELEVATOR_HALF - 0.3), CEILING - 0.3, 1, CEILING)


ROOM_HALF, ROOM_FRONT, ROOM_BACK = 2.5, 0.6, 3.0  # [PHOTO] 2016 1: 5 to 5.4 m wide, with a gate on each side; the depth as Ashby's (ashby_ends.py)


def end_exits(L, end: str) -> SimpleNamespace:
    """What platform_end_exits.ways_out needs at one end."""
    (p0, p1), (a, b) = plat(), gap()
    p, out, box_end = (p0, -1, a) if end == "in" else (p1, 1, b)
    return SimpleNamespace(p=p, out=out, right=L.right, left=L.left, mid=L.mid, sb=L.sb, room_half=ROOM_HALF, room_front=ROOM_FRONT,
                           room_back=ROOM_BACK, plat=PLAT, deck=DECK, tile=(2.0, 2.0), box_end=box_end, sign_u=CEILING - 0.05,
                           panel_gate=True, sign=False, passage=True)  # [CABCAM]


def ends(st, M, L) -> None:
    """[CABCAM] 392.5 to 393.2 s: a white room across each end of the island with lamps over its door, and the ways out
    beside it (platform_end_exits.py); past the room a wall between the two tunnels' walkways up to their boxes."""
    import platform_end_exits as X
    import station_doors as Doors
    import station_kit as K
    for end in ("in", "out"):
        E = end_exits(L, end)
        span = lambda x, y: tuple(sorted((E.p + E.out * x, E.p + E.out * y)))  # noqa: B023, E731
        K.box(st, f"room_{end}", span(ROOM_FRONT, ROOM_BACK + 0.02), (L.mid - ROOM_HALF, L.mid + ROOM_HALF), (DECK, CEILING), M.enclosure, (2.0, 2.0), drop="z- z+")  # 2 cm into the core, or its back lies in the plane of the floor's end
        Fit.end_room(st, M, end, E.p + E.out * ROOM_FRONT, -E.out, L.mid, ROOM_HALF, PLAT, CEILING)
        K.box(st, f"core_{end}", span(ROOM_BACK, abs(E.box_end - E.p)), (BOX_LEFT, L.sb - BOX_LEFT), (DECK, BOX_TOP), M.fascia, (3.0, 3.0), drop="z-")
        X.ways_out(st, M, end, E)


def bake_lights(st, L) -> None:
    """Real lamps for the Cycles bake only: an area lamp along the island ceiling, one under each
    fascia's lamp and a point lamp lighting each wall, every LAMP_EVERY."""
    import station_kit as K
    a, b = gap()
    for s in spaced(a + 2.4, b, LAMP_EVERY):
        K.bake_lamp(st, f"L_ceiling_{s:.0f}", "AREA", (st.x(s), L.mid, CEILING + LOUVRE_DEEP - 0.1), CEILING_W, WHITE,
                    shape="RECTANGLE", size=2.0, size_y=L.left - L.right - 2.0)
        for name, l in (("r", L.mid - 1.5), ("l", L.mid + 1.5)):  # [PHOTO] 2016 1: the coffer is the brightest thing, over twice the track walls
            K.bake_lamp(st, f"L_coffer_{s:.0f}_{name}", "POINT", (st.x(s), l, CEILING - 0.35), COFFER_W, WHITE, shadow_soft_size=0.4)
        for name, l in (("r", L.right + 0.4), ("l", L.left - 0.4)):  # the lamps over the name boards
            K.bake_lamp(st, f"L_fascia_{s:.0f}_{name}", "POINT", (st.x(s), l, CEILING), FASCIA_W, WHITE, shadow_soft_size=0.1)
        for name, w, sgn in (("r", L.wall_r, 1), ("l", L.wall_l, -1)):
            K.bake_lamp(st, f"L_wall_{s:.0f}_{name}", "POINT", (st.x(s), w + sgn * 1.3, WALL_TOP + 0.1), WALL_W, WHITE, shadow_soft_size=0.2)


def build():
    import station_kit as K
    K.reset_datablocks(KEY, NAME)
    a, b = gap()
    st = K.Station(KEY, NAME, a, b, centerline=CENTERLINE)
    M = materials()
    L = layout()
    box_shell(st, M, L)
    wall_adverts(st, M, L)
    ceiling(st, M, L)
    W.build(st, M, L.mid, CEILING, CEILING + LOUVRE_DEEP, VOID_TOP)
    island(st, M, L)
    ends(st, M, L)
    bake_lights(st, L)
    log(f"modelled {len(st.coll.objects)} objects; island {L.right:.2f} to {L.left:.2f}")
    return st


def export(chunks: list) -> dict:
    return write_station(chunks, GLB_NAME, NAME, gap(), log, open_air=False, most_mb=40)


def run(argv: list[str]) -> None:
    import bpy
    import station_kit as K
    import station_open as O
    bpy.ops.wm.read_factory_settings(use_empty=True)
    st = build()
    a, b = gap()
    chunks = K.bake_chunks(st, O.chunks_of(a, b), ROOT / "data" / "stations" / KEY / "bake", bake="--no-bake" not in argv,
                           size=1024, samples=64, blur=2, bend=True, merge=True, light_only=True)
    L = layout()
    for l in (0.0, L.sb):
        O.check_clear(st, chunks, l)
    export(chunks)
    K.check_built(O.model_path(ROOT / "assets" / "sf" / "stations" / f"{GLB_NAME}.glb"))


def busy_s() -> list[tuple[float, float]]:
    """The stretches the climbs, the enclosure and the elevator take, with room round them."""
    (n0, n1), (e0, e1) = enclosure_s(), elevator_s()
    return [(W.MIDDLE - W.ESC_FOOT - 4.0, W.MIDDLE + W.ESC_FOOT + 4.0), (n0 - 3.0, n1 + 3.0), (e0 - 3.0, pier_s()[1] + 3.0)]


def benches() -> list[float]:
    p0, p1 = plat()
    return [*(p0 + x for x in SOUTH_BENCHES), p1 - NORTH_BENCH]


def people() -> None:
    """data/stations/north_berkeley/people.json for the people on the island."""
    import station_open as O
    L = layout()
    plans = W.escalators(CEILING, CEILING + LOUVRE_DEEP)
    obstacles = [(p.foot, p.s(p.top), L.mid - W.ESC_W / 2, L.mid + W.ESC_W / 2) for p in plans.values()]
    obstacles += [(W.low_foot(d), W.MIDDLE + d * W.LANDING_HALF, *W.low_l(d, L.mid)) for d in (1, -1)]
    obstacles += [(W.MIDDLE - 1.8, W.MIDDLE + 1.8, L.mid + l - 0.25, L.mid + l + 0.25) for l in (-1.3, 1.3)]  # the benches under the landing
    obstacles += [(*enclosure_s(), L.mid - PIER_HALF, L.mid + PIER_HALF), (*pier_s(), L.mid - PIER_HALF + 0.2, L.mid + PIER_HALF + 0.2),
                  (max(plat()[0], elevator_s()[0]), elevator_s()[1], L.mid - ELEVATOR_HALF, L.mid + ELEVATOR_HALF)]
    obstacles += [(s - 0.6, s + 0.6, L.mid - 0.6, L.mid + 0.6) for s in benches()]
    O.write_people(KEY, NAME, "island", "left", L.right, centre=L.mid, obstacles=obstacles,
                   exits=[(W.low_foot(d), sum(W.low_l(d, L.mid)) / 2, -d, "up", "stair") for d in (1, -1)]
                   + [(p.foot, L.mid, d, "up", "escalator") for d, p in plans.items()])


def check() -> None:
    """Plain Python: the layout fits the platform and clears the tracks."""
    p0, p1 = plat()
    L = layout()
    W.self_check()
    assert abs((p0 + p1) / 2 - W.MIDDLE) < 0.1, (p0, p1)
    assert 6.6 < L.left - L.right < 6.9, (L.right, L.left)  # 33 ft between the tracks
    assert not any(x0 < s < x1 for s in benches() for x0, x1 in busy_s())
    assert W.MIDDLE + W.ESC_FOOT < enclosure_s()[0] and elevator_s()[1] < pier_s()[0] - 1.5 and pier_s()[1] + 10.0 < W.MIDDLE - W.ESC_FOOT and enclosure_s()[1] < p1
    assert L.wall_r < BOX_RIGHT and L.wall_l > L.sb + BOX_LEFT - 0.5
    assert CEILING + 0.12 > 4.0 and WALL_TOP < CEILING + 0.12 + TRUSS_HIGH < VOID_TOP and CEILING + LOUVRE_DEEP < VOID_TOP
    import platform_end_exits as X
    for end in ("in", "out"):
        X.self_check(end_exits(L, end))
    import station_kit as K
    glb = ROOT / "assets" / "sf" / "stations" / f"{GLB_NAME}.glb"
    if glb.exists():  # the built model, every vertex (station_ground.check_built)
        K.check_built(glb)
    print(f"platform {p0:.1f} to {p1:.1f}; island {L.right:.2f} to {L.left:.2f}; southbound at l {L.sb:.2f}; climbs {W.MIDDLE - W.ESC_FOOT:.1f} to {W.MIDDLE + W.ESC_FOOT:.1f}")
    people()
    print("build_station_north_berkeley self-check passed")


if __name__ == "__main__":
    try:
        import bpy  # noqa: F401
    except ImportError:
        check()
    else:
        run(sys.argv)
