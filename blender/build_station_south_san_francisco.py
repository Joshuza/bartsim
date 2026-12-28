"""South San Francisco station, the island in its underground box as seen from the cab, built and baked
in Blender.

What it makes: the tall room over the island with its folded grey metal walls, the dark red band and the tile pictures
(south_san_francisco_walls.py); the grooved metal ceiling over both ends and under the lobby; the hall in the middle with
the fare lobby, the two climbs up to it and the lift tower (south_san_francisco_hall.py); the island with the lamp channels
over both edges, the trusses that tie them together and to the walls, and the boards on the trusses; the dark
red end rooms; and past them the low concrete box to the two tunnel mouths, 20 m beyond the platform (STATION_BOX_M).
Baked with Cycles lamps as 12th Street (build_station_red_oakland.py) and exported as
assets/sf/stations/red_south_san_francisco.glb in chunks station_south_san_francisco_sNNNNN_sNNNNN,
registered in assets/sf/models.d/station_red_south_san_francisco.json (kind station, route red).

How to run it, through the heavy slot like every Blender job:
  python3 blender/procedural_textures.py south_san_francisco
  /usr/bin/time -l /Applications/Blender.app/Contents/MacOS/Blender --background \\
      --python blender/build_station_south_san_francisco.py [-- --no-bake]
  python3 blender/build_station_south_san_francisco.py        # self-check, plain Python

Station frame: s along assets/sf/centerline_red.json, l metres left of the Richmond-bound track, u
metres above its top of rail.

Facts, and where they come from:
  [WIKI]    Wikipedia, "South San Francisco station (BART)": underground; two tracks and an island.
  [OSM]     OpenStreetMap (data/osm/stations/south_san_francisco.json, fetched 2026-12-06), measured
            across the track: platform 2 along l 1.5 and platform 1 along l 9.6 (the island's edges).
            Its two escalators lie under the lobby, where the photos show none, so they are not used.
  [CABCAM]  BART's 2025 Cab Cam, Red Line from Millbrae to Richmond (yYVpPqd66FA), 73.5 to 76.5 s
            (data/stations/red_survey/south_san_francisco): grey ribbed metal panels on the wall right
            of our track to about door height and maroon panels over them; a ceiling sloping up from
            the walls; a lamp line along each platform edge; dark trusses across the island
            with red LED boards and a dark EXIT board; an arch of daylight ahead; round concrete benches.
            The 1080p frames of both stops (data/stations/audit_1213/ssf_ref.jpg; the way back is
            75uZBphGvhE): upright ribs on the lower panels, some stretches turned to level ribs at the
            south end; over the maroon band, panels with upright and level ribs by turns; a grey concrete
            beam with a curved lower edge under the daylight; the trusses as
            ladders bent into a flat arch, with a shorter one out to each wall; a tile picture on the
            wall ahead of the north stop; a maroon room with white doors closing the island.
  [SRC]     station_open.py: BART's 1.66 m edge and 1.07 m platform; tunnel_common.py: the tunnel box
            (BOX_LEFT, BOX_RIGHT, BOX_TOP) the headwalls open onto.
  [ASSUMED] not visible in the frames; chosen to look right.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))
from station_spacing import spaced  # noqa: E402
from station_files import platform_ends, write_station  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
CENTERLINE = ROOT / "assets" / "sf" / "centerline_red.json"
OTHER_LINE = ROOT / "assets" / "sf" / "centerline_red_other.json"
PICTURES = ("boards", "house", "hills", "wharf", "grove", "night")  # proc_south_san_francisco.py draws them
NAME, KEY, GLB_NAME = "South San Francisco", "south_san_francisco", "red_south_san_francisco"
TEX = ROOT / "data" / "stations" / KEY / "tex_proc"

EDGE, PLAT = 1.66, 1.07  # [SRC]
BOX_M = 20.0  # [SRC] tunnel_common.STATION_BOX_M
BOX_LEFT, BOX_RIGHT, BOX_TOP = 2.75, -2.25, 4.45  # [SRC] tunnel_common: the tunnel box round a track
SB_TUNNEL_IN, SB_TUNNEL_OUT = 2.80, 2.75  # measured in assets/sf/tunnels/tunnel_peninsula_s-12000_s-8250.glb: inner wall's l, outer wall past the track
DECK = -0.45  # the trackbed, just under the track model's slab (-0.42)
WALL_OUT = 2.4  # [CABCAM] the wall about a walkway's width past the track's clearance, [ASSUMED]
HEADWALL_TOP = 4.9  # a little over the low box's ceiling, south_san_francisco_walls.BAND_TOP
ROOM_IN = 2.5  # the end rooms' faces, this far inside the platform's ends; the tall room ends there
ROOM_SIDE = 0.9  # the platform left between an end room's side and the edge
CORE_LAMP_W = 30.0  # [GUESS] the lamp line along the walkways past the end rooms, dimmer than the platform's
DOOR_BOARD_WIDE = 72 * 0.0254  # [PHOTO] "South emergency exit", December 2020: the board over an end room's door is about as wide as its two leaves (1.84 m)
BEAM_U = PLAT + 3.0  # [CABCAM] the lamp channels' underside
LED_IN = 1.55  # [PHOTO] a red board's middle from the platform's edge: its end is just past the lamp channel
CHORD_R = 0.045  # the trusses' round chords; a board's rods end under the lower one, not inside it
TRUSS_U = BEAM_U + 0.1  # the lower chords of the trusses between the channels
LED_TRUSSES = (-14, -10, -6, -1)  # [CABCAM] three of them in the 2025 film, -10 timed against the trusses on the wall; [PHOTO] -14: "... from south escalator", counted on the photo
SOUTH_FLAT_TRUSS = -13  # [FILM] the truss the southern pair of flat Elevator boards starts from: its middle 12 m north of the southern LED board, the Cab Cam's 15 m good to 3
BY_ELEVATOR = -9  # the bay before the lift's door has the blue Elevator boards and no name: [PHOTO] "Platform elevator ... December 2020"
BENCHES = (-8159.0, -8137.4, -8069.5, -8054.0, -8000.4)  # [PHOTO] the southern two, "... from south escalator"; [CABCAM] the middle two, good to
# about 2 m, and the northern one, 16 m ahead at 75.2 s
PYLONS = (-8163.2, -7987.0)  # [PHOTO] the same picture; [CABCAM] 75.2 s: 29 m ahead
LAMP_EVERY = 4.8  # bake lamps along the platform
WHITE = (1.0, 0.96, 0.90)  # fluorescent, as build_station_red_oakland.py
STRIP_W, SKY_W = 60.0, 9000.0  # as San Bruno's lamps; [ASSUMED] the daylight, through a slope of glass 18 m wide


def plat() -> tuple[float, float]:
    return platform_ends(CENTERLINE, NAME)


LIGHT = 6.5  # strength of the baked light (station_kit gives 4): [CABCAM] fitted by eye to the two stopped frames, 2025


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


def room() -> tuple[float, float]:
    """The tall room, from one end room's face to the other's."""
    p0, p1 = plat()
    return p0 + ROOM_IN, p1 - ROOM_IN


def trusses() -> dict[int, float]:
    import south_san_francisco_walls as W
    return W.trusses(*room())


def ceilings() -> tuple[list[tuple[float, float]], list[tuple[float, float]]]:
    """The stretches under a low ceiling, and the open hall on each side of the lobby."""
    import south_san_francisco_hall as H
    a, b = room()
    cuts = [a, H.BEAMS[0], *H.LOBBY, H.BEAMS[1], b]
    every = list(zip(cuts, cuts[1:]))
    return every[::2], every[1::2]


def log(*a: object) -> None:
    print("[south_san_francisco]", *a, flush=True)


# ================================================================ Blender

def materials():
    import station_kit as K
    m = K.material
    return SimpleNamespace(
        floor=m("ss_floor", (1, 1, 1), 0.6, tex=TEX / "floor.jpg"),
        coping=m("ss_coping", (1, 1, 1), 0.7, tex=TEX / "coping.jpg"),
        yellow=m("ss_tactile", (1, 1, 1), 0.7, tex=TEX / "tactile.jpg"),
        door=m("ss_door_tile", (1, 1, 1), 0.6, tex=TEX / "door_tile.jpg"),
        edge=m("ss_edge", (1, 1, 1), 0.85, tex=TEX / "concrete.jpg"),
        fascia=m("ss_concrete", (1, 1, 1), 0.9, tex=TEX / "concrete.jpg"),
        parapet=m("ss_parapet", (1, 1, 1), 0.9, tex=TEX / "concrete.jpg"),
        wall=m("ss_wall", (1, 1, 1), 0.5, 0.1, tex=TEX / "wall.jpg"),
        rib=m("ss_rib", (0.33, 0.31, 0.302), 0.45, 0.1),  # [CABCAM] the flat strips between the panels, a little paler than the sheets
        wall_level=m("ss_wall_level", (1, 1, 1), 0.5, 0.1, tex=TEX / "wall_level.jpg"),
        gap=m("ss_gap", (0.05, 0.045, 0.04), 0.95),  # [CABCAM] the shade under the platform's slab
        beam=m("ss_beam", (0.07, 0.085, 0.095), 0.5, 0.2),  # [CABCAM] the blue grey channels
        red=m("ss_red", (0.17, 0.024, 0.019), 0.16),  # [PHOTO] the glossy dark red tiles of the lift tower and the column
        pictures={k: m(f"ss_picture_{k}", (1, 1, 1), 0.35, tex=TEX / f"picture_{k}.jpg") for k in PICTURES},
        room=m("ss_room", (0.15, 0.055, 0.045), 0.7),  # [CABCAM] the dark red end rooms
        white_door=m("ss_white_door", (0.62, 0.62, 0.60), 0.5),
        led_exit=m("ss_exit", (0.95, 0.60, 0.12), 0.5, emit=1.0),
        enclosure=m("ss_enclosure", (0.25, 0.243, 0.23), 0.7),  # [CABCAM] the pale walls round the stairs
        tile_blue=m("ss_tile_blue", (0.20, 0.35, 0.55), 0.4),
        maroon=m("ss_maroon", (1, 1, 1), 0.5, 0.2, tex=TEX / "maroon.jpg"),
        # [PHOTO] it mirrors the lamps; Dec 2020 and June 2018 photos: near black dark grey, 0.12 to 0.3 of the floor's brightness where
        # ours was 0.5 to 0.6 and tan
        ceiling=m("ss_ceiling", (0.36, 0.37, 0.40), 0.3, 0.5, tex=TEX / "ceiling.jpg"),
        tan=m("ss_tan", (0.30, 0.245, 0.175), 0.85),  # [CABCAM] 72.4 and 75.2 s: the low boxes beyond the platform, the north end wall
        bed=m("ss_bed", (0.139, 0.118, 0.097), 0.95),
        truss=m("ss_truss", (0.03, 0.03, 0.035), 0.5, 0.5),  # [CABCAM] dark steel
        glazing=m("ss_glazing", (1, 1, 1), 0.5, emit=2.2, tex=TEX / "glazing.jpg"),  # [PHOTO] milky panes in a dark grid, lit by the day
        glass=m("ss_glass", (0.55, 0.65, 0.70), 0.08, alpha=0.3, double=True),
        mullion=m("ss_mullion", (0.03, 0.03, 0.035), 0.5),
        mirror=m("ss_mirror", (0.62, 0.62, 0.60), 0.22, 0.6),  # [PHOTO] the shiny strip
        lobby_floor=m("ss_lobby_floor", (1, 1, 1), 0.45, tex=TEX / "lobby_floor.jpg"),  # [PHOTO] June 2018: grey slabs between bands of slate
        panel=m("ss_panel", (1, 1, 1), 0.35, tex=TEX / "panel.jpg"),  # [PHOTO] white panels in the lobby
        pier=m("ss_pier", (0.40, 0.385, 0.33), 0.85),  # [PHOTO] cream concrete
        lamp=m("ss_lamp", (1.0, 0.97, 0.90), 0.5, emit=1.8),  # the other stations have 4; here the glow hid the signs beside the channel
        drum=m("ss_drum", (0.33, 0.33, 0.33), 0.6),
        blue=m("ss_icon_blue", (0.03, 0.16, 0.50), 0.5, emit=0.3),
        sign=m("ss_sign", (0.90, 0.91, 0.92), 0.5, emit=0.8),
        map=m("ss_map", (1, 1, 1), 0.4, tex=TEX / "map.jpg", emit=0.8),  # Lit as the case it hangs in
        ink=m("ss_ink", (0.02, 0.04, 0.12), 0.95),
        dark_board=m("ss_sign_dark", (0.030, 0.028, 0.027), 0.5),  # [PHOTO] browner than the channel it sits on
        dark_letters=m("ss_letters", (0.78, 0.76, 0.70), 0.5),
        ink_light=m("ss_ink_light", (0.95, 0.65, 0.15), 0.5, emit=1.0),  # [CABCAM] the amber of the sign over the end room's door
        led=m("ss_led", (1.0, 0.08, 0.03), 0.5, emit=2.0),
        trim=m("ss_trim", (0.03, 0.03, 0.03), 0.5),
        steel=m("ss_steel", (0.55, 0.56, 0.57), 0.35, 0.8),
        handrail=m("ss_handrail", (0.50, 0.51, 0.52), 0.35, 0.8),
        stair=m("ss_stair", (0.30, 0.275, 0.24), 0.8),
        dark=m("ss_dark", (0.02, 0.02, 0.02), 0.95),
        bench=m("ss_bench", (0.22, 0.195, 0.165), 0.85),
        tube=m("ss_tube", (1.0, 0.97, 0.90), 0.5, emit=1.4),  # [CABCAM] the lamp line along the walkways past the end rooms
        gate=m("ss_gate", (0.86, 0.86, 0.83), 0.5),  # the white gates by the end rooms, as Ashby's and North Berkeley's
        danger=m("ss_danger", (0.72, 0.05, 0.03), 0.5),  # BART's red DANGER plate on them
        exit_red=m("ss_exit_red", (0.9, 0.05, 0.03), 0.5, emit=0.85),  # the red lamps over the ways out
    )


def box_shell(st, M, L) -> None:
    """Bed, the walls with their band, the low ceilings, the walls over the end rooms, and the headwalls round the tunnels."""
    import south_san_francisco_hall as H
    import south_san_francisco_walls as W
    import station_kit as K
    a, b = gap()
    walls = (("r", L.wall_r, 1), ("l", L.wall_l, -1))
    K.sweep(st, "bed", [(L.wall_l, DECK), (L.wall_r, DECK)], a, b, M.bed, (5.0, 3.0), tile=(3.0, 3.0))
    for side, w, sgn in walls:
        K.sweep(st, f"foot_{side}", [(w + sgn * 0.08, DECK), (w + sgn * 0.08, W.FOOT), (w, W.FOOT)], *room(), M.fascia, (w + sgn * 3.0, 2.0), tile=(3.0, 1.0))
    low, halls = ceilings()
    W.track_walls(st, M, room(), halls, H.BEAMS, H.LEDGE_U - 0.1, DECK, walls)
    W.pictures(st, M, walls)
    for k, s in enumerate(low):
        H.low_ceiling(st, M, L, f"low_{k}", s)
    W.end_walls(st, M, room(), (a, b), (L.wall_r, L.wall_l), DECK, H.arch(L.mid, L.wall_l - L.mid, H.LOW_SPRING, H.LOW_CROWN))
    for end, s, t in (("in", a, 0.3), ("out", b, -0.3)):  # headwalls: everything but the two tunnel boxes
        x = tuple(sorted((s, s + t)))
        holes = [(0.0 + BOX_RIGHT, 0.0 + BOX_LEFT), (L.sb - BOX_LEFT, L.sb - BOX_RIGHT)]
        far = L.sb + SB_TUNNEL_OUT + 0.1  # the tunnel's outer wall stands behind the station's, so the headwall reaches past it
        cuts = [L.wall_r, *[v for h in holes for v in h], far]
        for k, (l0, l1) in enumerate(zip(cuts[::2], cuts[1::2])):
            K.box(st, f"headwall_{end}_{k}", x, (l0, l1), (DECK, HEADWALL_TOP), M.fascia, (3.0, 3.0))
        K.box(st, f"headwall_{end}_top", x, (L.wall_r, far), (BOX_TOP, HEADWALL_TOP), M.fascia, (3.0, 3.0))
        # the southbound tunnel stops up to 0.5 m short of the headwall, which showed the outdoors: a lining
        # 1 cm outside the tunnel's own skin covers the joint
        l0, l1, top = SB_TUNNEL_IN - 0.01, L.sb + SB_TUNNEL_OUT + 0.01, BOX_TOP + 0.01
        K.sweep(st, f"joint_{end}", [(l0, DECK), (l0, top), (l1, top), (l1, DECK), (l0, DECK)], *sorted((s, s - math.copysign(1.0, t))), M.fascia, ((l0 + l1) / 2, 2.0), tile=(3.0, 3.0))


def ladder_arch(st, M, name: str, s: float, l: tuple[float, float], u: float, rise: float, deep: float = 0.30) -> None:
    """[CABCAM] a truss from l[0] to l[1]: two flat arcs `deep` apart with uprights between them. rise 0: straight."""
    import station_kit as K
    l0, l1 = l
    n = max(3, round(abs(l1 - l0) / 0.6))
    arc = [(l0 + (l1 - l0) * j / n, u + rise * math.sin(math.pi * j / n)) for j in range(n + 1)]
    for j, d in enumerate((0.0, deep)):
        K.pipe(st, f"{name}_chord_{j}", [(st.x(s), ll, uu + d) for ll, uu in arc], CHORD_R, M.truss)
    for j, (ll, uu) in enumerate(arc):
        K.box(st, f"{name}_web_{j}", (s - 0.03, s + 0.03), (ll - 0.03, ll + 0.03), (uu, uu + deep), M.truss, drop="z- z+")


def elevator_boards(st, M, L) -> None:
    """[PHOTO] "Platform elevator ... December 2020": a blue board at both sides of the tower, just before its door, each under a
    short ladder of its own over the lamp channel. Places from the photo's solved camera (signs_1215/ssf_blue_place.py), moved
    0.30 m toward the tower and 0.15 m lower: in the photo the lamps are outside the ladder's end and above the board's top,
    and at the solved place the board and its outer rod went through the channel's lens.
    [PHOTO] "Platform ... facing south, June 2018" (the northern climb's two stairs ahead): the same board flat on the platform's side
    of each lamp channel, just north of the northern LED truss, its arrow toward the lift. It starts 0.35 m from the truss,
    clear of that truss's LED board.
    [FILM] 4K, 7:46 to 7:48: a light blue board on the far channel's face, seen at a slant, short of
    the southern climb's boards, so the same pair at the other end, just north of SOUTH_FLAT_TRUSS with its arrow north to the lift.
    [GUESS] its words: the film cannot read them, so they are the northern pair's."""
    import blue_boards
    import south_san_francisco_hall as H
    import south_san_francisco_walls as W
    s, under = H.ELEVATOR_S - W.TOWER_FRONT - 0.36, PLAT + 3.49
    for side in (-1, 1):
        ladder_arch(st, M, f"elevator_ladder_{side}", s, (L.mid + side * 1.54, L.mid + side * 3.42), under, 0.0, deep=0.46)
        blue_boards.board(st, M, f"elevator_board_{side}", s, L.mid + side * 2.72, PLAT + 2.78, -side, lambda _s, _l: under - CHORD_R)
    north = trusses()[LED_TRUSSES[-1]] + 0.35 + blue_boards.WIDE / 2
    south = trusses()[SOUTH_FLAT_TRUSS] + 0.35 + blue_boards.WIDE / 2
    for facing, face in ((1, L.right + 0.65), (-1, L.left - 0.65)):  # the channels' sides over the platform, as for the name boards
        blue_boards.flat(st, M, f"elevator_flat_{facing}", north, face, facing, BEAM_U + 0.18, -1)  # the channel's 0.36 m face, middle
        blue_boards.flat(st, M, f"elevator_flat_south_{facing}", south, face, facing, BEAM_U + 0.18, 1)


def end_exits(L, end: str) -> SimpleNamespace:
    """What platform_end_exits.ways_out needs at one end. The end room stands on the platform, its back at the platform's end,
    so the way out runs past its side, along the platform's edge, and the steps start at the end."""
    import south_san_francisco_walls as W
    (p0, p1), (a, b) = plat(), gap()
    p, out, box_end = (p0, -1, a) if end == "in" else (p1, 1, b)
    return SimpleNamespace(p=p, out=out, right=L.right, left=L.left, mid=L.mid, sb=L.sb, room_half=(L.left - L.right) / 2 - ROOM_SIDE,
                           room_front=-ROOM_IN, room_back=0.0, plat=PLAT, deck=DECK, tile=(2.0, 2.0), box_end=box_end, sign_u=W.BAND_TOP - 0.2)


def ends(st, M, L) -> None:
    """[CABCAM] yYVpPqd66FA 77.0 to 78.8 s: beside the north end room, by our track, a lit way
    past it; then the walkway runs on left of the track into the tunnel along a wall between the two tracks, a line of lamps along that
    wall and blue lights further in. The ways out are platform_end_exits.py's; [GUESS] the south end the same."""
    import platform_end_exits as X
    import south_san_francisco_walls as W
    for end in ("in", "out"):
        E = end_exits(L, end)
        X.core(st, M, end, E, W.BAND_TOP, CORE_LAMP_W, WHITE)
        X.ways_out(st, M, end, E)


def furniture() -> list[tuple[str, float]]:
    """(what, s) for the round benches and the pylons."""
    return [*(("bench", s) for s in BENCHES), *(("pylon", s) for s in PYLONS)]


def island(st, M, L) -> None:
    import south_san_francisco_hall as H
    import south_san_francisco_walls as W
    import station_fittings as F
    import station_kit as K
    import station_open as O
    p0, p1 = plat()
    tile = (W.BAY, L.mid - L.right - O.COPING_W - O.STRIP_W)  # floor.jpg: one bay of the island's half, yellow strip to middle
    O.platform_slab(st, M, "island_r", (p0, p1), L.right, L.mid, PLAT - O.SLAB, None, stop=p1, floor_tile=tile)
    O.platform_slab(st, M, "island_l", (p0, p1), L.left, L.mid, PLAT - O.SLAB, None, stop=p1, reverse=True, floor_tile=tile)
    for k, edge in enumerate((L.right, L.left)):
        O.slab_overhang(st, f"island_{k}", (p0, p1), edge, L.mid, DECK, M.gap, M.fascia)
    for end, s, facing in (("in", room()[0], 1), ("out", room()[1], -1)):  # [CABCAM] the dark red end room, up to the wall over it
        l = (L.right + ROOM_SIDE, L.left - ROOM_SIDE)
        F.end_room(st, M, f"room_{end}", s, l, W.BAND_TOP + 0.02, facing, M.room, M.white_door, door_l=L.right + 2.2)
        K.box(st, f"room_{end}_back", tuple(sorted((s - facing * 2.35, s - facing * 2.45))), l, (PLAT, W.BAND_TOP), M.tan, (2.0, 2.0), drop="z- z+")
        for k, ll in enumerate(l):
            K.box(st, f"room_{end}_side_{k}", tuple(sorted((s, s - facing * 2.4))), (ll - 0.05, ll + 0.05), (PLAT, W.BAND_TOP), M.room, drop="z-")
    edge_l = (L.right + 0.45, L.left - 0.45)
    for k, l in enumerate(edge_l):
        F.lamp_beam(st, M, f"edge_{k}", room(), l, BEAM_U, width=0.40, deep=0.36)
    elevator_boards(st, M, L)
    for k, s in enumerate(sign_trusses()):  # [CABCAM] 75.2 s: a truss of its own at the climb's foot, from channel to channel
        ladder_arch(st, M, f"truss_signs_{k}", s, edge_l, TRUSS_U, 0.0)
    for k, s in trusses().items():
        if H.clear_of_climbs(s, 0.5):
            ladder_arch(st, M, f"truss_{k}", s, edge_l, TRUSS_U, 0.0)  # [PHOTO] straight between the channels, arched only to the walls
        ladder_arch(st, M, f"bracket_{k}_r", s, (L.wall_r, edge_l[0]), BEAM_U + 0.15, 0.30)
        ladder_arch(st, M, f"bracket_{k}_l", s, (edge_l[1], L.wall_l), BEAM_U + 0.15, 0.30)
        if k in LED_TRUSSES:
            for side, l, number in (("r", L.right + LED_IN, 2), ("l", L.left - LED_IN, 1)):  # [PHOTO] 13 August 2026 and 2009: PLATFORM 1 is the airport's side
                O.train_board(st, M, f"led_{k}_{side}", s, l, TRUSS_U - CHORD_R, number)  # clamped to the truss itself
    for k, (kind, s) in enumerate(furniture()):
        if kind == "bench":  # [CABCAM] a drum on a smaller foot
            K.cylinder(st, f"bench_{k}", s, L.mid, (PLAT + 0.12, PLAT + 0.45), 0.75, M.bench, 24, caps=True)
            K.cylinder(st, f"bench_foot_{k}", s, L.mid, (PLAT, PLAT + 0.12), 0.55, M.trim, 24)
        else:
            F.pylon(st, M, f"pylon_{k}", s, L.mid)


def sign_trusses() -> list[float]:
    """Where the boards before each climb hang: a little before its first step ([CABCAM] 75.2 s, north: 1.5 to 2 m; [PHOTO] June 2018, south: 1.1 m)."""
    import south_san_francisco_hall as H
    return [c.foot - c.d * (1.1 if c.escalator else 1.8) for c in H.climbs()]


def signs(st, M, L) -> None:
    """[PHOTO] the name on the platform's side of both lamp channels, in the middle between two trusses; on the truss before each
    climb the trains' boards and an EXIT beside them at each edge; and EXIT over the doors at the ends."""
    import amber_boards as A
    import dark_boards
    import south_san_francisco_hall as H
    p0, p1 = plat()
    inner = (L.right + 0.65, L.left - 0.65)  # the channels' sides over the platform
    number = trusses()
    for k in (k for k in number if k % 2 and k + 1 in number and k != BY_ELEVATOR):  # [CABCAM] 75.2 s: one 17 m ahead, between trusses -1 and 0
        for f, l in zip((1, -1), inner):
            dark_boards.board(st, M, NAME, f"name_{k}_{f}", (number[k] + number[k + 1]) / 2, l + f * (0.02 - dark_boards.HALF), BEAM_U + 0.33, (f,))
    for k, (d, s) in enumerate(zip((c.d for c in H.climbs()), sign_trusses())):
        read = {d, 1}  # for someone who walks toward the climb, and [CABCAM] 2025, 75.8 s: the northern truss is lettered toward the cab of a northbound train too
        for side, words in ((-1, "San Francisco/East Bay"), (1, "Millbrae")):  # the side of l its track is on
            turn = {w: "left" if side * w > 0 else "right" for w in read}
            A.board(st, M, f"trains_{k}_{side}", s, L.mid + side * (0.12 + A.LONG / 2), BEAM_U - 0.30,
                    {-w: A.Face(turn[w], words, plane=words == "Millbrae") for w in read}, hang=TRUSS_U - CHORD_R)
            A.board(st, M, f"exit_{k}_{side}", s, L.mid + side * (0.24 + A.LONG + A.WIDE / 2), BEAM_U - 0.30,
                    {-w: A.Face("up_right" if turn[w] == "left" else "up_left") for w in read}, hang=TRUSS_U - CHORD_R,
                    rods=0.15)  # the outer rod clears the lamp channel and its lens
    for end, s, f in (("in", p0 + 2.5, 1), ("out", p1 - 2.5, -1)):
        # [PHOTO] "South emergency exit", December 2020: a down arrow, and the board about as wide as the two door leaves
        A.board(st, M, f"door_{end}", s + f * 0.07, L.right + 2.2, PLAT + 2.49, {f: A.Face("down", small=("Emergency", "Only"))}, half=0.05,
                wide=DOOR_BOARD_WIDE)


def bake_lights(st, L) -> None:
    """Real lamps for the Cycles bake only: one under each edge channel every LAMP_EVERY, and the hall's."""
    import south_san_francisco_hall as H
    import station_kit as K
    p0, p1 = plat()
    for s in spaced(p0 + 5.0, p1 - 2.5, LAMP_EVERY):
        for k, l in enumerate((L.right + 0.45, L.left - 0.45)):
            K.bake_lamp(st, f"L_strip_{s:.0f}_{k}", "POINT", (st.x(s), l, BEAM_U - 0.4), STRIP_W, WHITE, shadow_soft_size=0.2)
    H.bake_lights(st, L, SKY_W)


def build():
    import south_san_francisco_hall as H
    import station_kit as K
    K.reset_datablocks(KEY, NAME)
    a, b = gap()
    st = K.Station(KEY, NAME, a, b, centerline=CENTERLINE)
    M = materials()
    L = layout()
    box_shell(st, M, L)
    H.build(st, M, L)
    island(st, M, L)
    ends(st, M, L)
    signs(st, M, L)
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
    if "--gpu" in argv:
        from cycles_gpu import use_gpu
        use_gpu(bpy.context.scene)
    a, b = gap()
    chunks = K.bake_chunks(st, O.chunks_of(a, b), ROOT / "data" / "stations" / KEY / "bake", bake="--no-bake" not in argv,
                           size=2048, samples=48, blur=2, bend=True, merge=True, light_only=True, min_used=0.2)
    for m in {m for o in chunks for m in o.data.materials if m and m.get("baked_light")}:
        m["baked_light"] = LIGHT
    L = layout()
    for l in (0.0, L.sb):
        O.check_clear(st, chunks, l)
    export(chunks)


def people() -> None:
    """data/stations/south_san_francisco/people.json for the people on the island."""
    import south_san_francisco_hall as H
    import south_san_francisco_walls as W
    import station_concourse as C
    import station_fittings as F
    import station_open as O
    L = layout()
    sides = (L.mid + H.ESC_L[0] - 0.1, L.mid + H.STAIR_L[1] + 0.1)
    obstacles = [(*sorted((f, f + d * H.WALLED)), *sides) for f, d, *_ in H.climbs()]
    obstacles += [(s - r, s + r, L.mid - r, L.mid + r) for s, r in ((H.ELEVATOR_S, W.TOWER_R), *((c, W.COLUMN_HALF) for c in W.COLUMNS))]
    obstacles += [(s - r, s + r, L.mid - r, L.mid + r) for r, s in ((0.8 if kind == "bench" else 0.3, s) for kind, s in furniture())]
    landing = C.flight_plan(H.RISERS)[0] * F.RISER
    exits = []
    for foot, d, stairs, moving in H.climbs():
        exits += [(foot, L.mid + sum(l) / 2, d, "up", "stair", None, landing) for l in stairs]
        if moving:
            exits.append((foot + d * (H.STAIR_RUN - H.ESC_RUN), L.mid + sum(H.ESC_L) / 2, d, "up", "escalator"))
    O.write_people(KEY, NAME, "island", "left", L.right, centre=L.mid, obstacles=obstacles, exits=exits)


def check() -> None:
    """Plain Python: the layout fits the platform and clears the tracks."""
    p0, p1 = plat()
    L = layout()
    assert 7.0 < L.left - L.right < 8.5, (L.right, L.left)
    import south_san_francisco_hall as H
    H.self_check()
    assert all(p0 < f < p1 for f, *_ in H.climbs())
    assert L.wall_r < BOX_RIGHT and L.wall_l > L.sb + BOX_LEFT - 0.5 and BEAM_U - 0.45 > PLAT + 2.1
    import south_san_francisco_walls as W
    W.self_check()
    assert BOX_TOP < W.BAND_TOP < HEADWALL_TOP
    import platform_end_exits as X
    for end in ("in", "out"):
        X.self_check(end_exits(L, end))
    assert all(H.clear_of_climbs(s, 1.0) for _, s in furniture()) and set(LED_TRUSSES) < set(trusses())
    assert all(abs(c - H.ELEVATOR_S) > W.TOWER_R + 2.0 and H.clear_of_climbs(c, 0.5) for c in W.COLUMNS)
    print(f"platform {p0:.1f} to {p1:.1f}; island {L.right:.2f} to {L.left:.2f}; southbound at l {L.sb:.2f}")
    people()
    print("build_station_south_san_francisco self-check passed")


if __name__ == "__main__":
    try:
        import bpy  # noqa: F401
    except ImportError:
        check()
    else:
        run(sys.argv)
