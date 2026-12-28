"""San Francisco International Airport station, the three-track hall at the stub end of the SFO line
as seen from the cab, built and baked in Blender.

What it makes: the hall from the bumpers to just past the platforms' north end, on its aerial deck;
the middle track the Red Line uses (laid by build_track.py) between two islands, and the two outer
tracks (laid here, out to where build_track.py takes the other track over); the islands with their
terrazzo bands, round columns and stainless steel stair enclosures with the station's name; the
ceiling with a raised bay over each track and a lamp line along each platform edge; the glazed outer
walls with their row of round columns; and the fare gates past the tracks' ends. The buffers, the guards and what lies
round the gates are build_station_sfo_concourse.py's. Baked with Cycles lamps as
12th Street (build_station_red_oakland.py) and exported as
assets/sf/stations/red_san_francisco_international_airport.glb in chunks
station_sfo_sNNNNN_sNNNNN, registered in
assets/sf/models.d/station_red_san_francisco_international_airport.json (kind station, route red).

How to run it, through the heavy slot like every Blender job:
  python3 blender/procedural_textures.py sfo
  /usr/bin/time -l /Applications/Blender.app/Contents/MacOS/Blender --background \\
      --python blender/build_station_sfo.py [-- --no-bake]
  python3 blender/build_station_sfo.py        # self-check, plain Python

Station frame: s along assets/sf/centerline_red.json, l metres left of the Richmond-bound track, u
metres above its top of rail.

Facts, and where they come from:
  [WIKI]    Wikipedia, "San Francisco International Airport station": an elevated stub terminal with
            three tracks and two island platforms; Millbrae trains use the middle track.
  [OSM]     OpenStreetMap (data/osm/stations/sfo.json, fetched 2026-12-06), measured across the middle
            track: the outer tracks at l 8.7 to 9.0 (way 370364781) and -8.6 to -9.4 (way 370279823),
            ending at bumpers at s -15650; the islands' edges (platform_edge ways 302924216, 370279647,
            1071451843 and 1071451847) from the bumpers to s -15425.
  [CABCAM]  BART's 2025 Cab Cam, Red Line from Millbrae to Richmond (yYVpPqd66FA), 21 to 33 s
            (data/stations/red_survey/sfo): the train on the middle track with an island each side;
            stainless steel stair enclosures with glass panels and dark "San Francisco International
            Airport" boards; a raised pale bay over the track; a lamp line along each platform edge.
  [PHOTO]   Commons, Category:San Francisco International Airport station: "BART trains at SFO
            station, May 2025.jpg", "Platforms 1 and 2 of San Francisco International Airport station
            20260813.jpg" and "SFO BART platform.jpg" (round concrete columns on the islands, terrazzo
            in white and grey bands, grey metal ceiling panels), "Train on north track at SFIA
            station, February 2019.JPG" (a close row of round columns along the glazed outer wall).
  [SRC]     station_open.py: BART's 1.66 m edge and 1.07 m platform; centerline_red.json: the aerial
            deck 6.7 m over the ground here (its elevation_source).
  [ASSUMED] not visible in the frames or photos; chosen to look right.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))
from station_spacing import spaced  # noqa: E402
from station_files import platform_ends  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
LINES = Path(os.environ.get("CENTERLINES", ROOT / "assets" / "sf"))  # another folder builds on lines that are not live yet
CENTERLINE = LINES / "centerline_red.json"
OTHER_LINE = LINES / "centerline_red_other.json"
NAME, KEY, GLB_NAME = "San Francisco International Airport", "sfo", "red_san_francisco_international_airport"
TEX = ROOT / "data" / "stations" / KEY / "tex_proc"

EDGE, PLAT = 1.616, 0.991  # as pipeline fits every other station's edge: level with the train's floor, 1.6 cm off its open doors
OUR_EDGE = 1.624  # along our own track 8 mm further: the clearance sweep takes the left island's last 11 m for a wall and wants 5 cm there
END_FLOOR, END_EDGE = 1.07, 1.633  # the floor past the buffers and by the glass guards: build_station_sfo_concourse.py F; its edge is 5 cm clear of the cars, as a floor over the train's own must be, and 3 in off a shut door
RAMP = (-15640.0, -15634.2)  # where that floor comes down to the islands, inside the guards' stretch, 1 in 73
EDGE_LINE = PLAT - 0.02  # the end's tall edge face has a line at this height: without one the sweep finds the kerb behind it
KERB = 0.16  # [PHOTO October 2021, December 2018] half the width of the pale kerb the guards stand on
TRACK_L, TRACK_R = 8.85, -9.0  # [OSM] the outer tracks
WALL_OUT = 2.4  # beside the concourse: build_station_sfo_concourse.py WALL_R and WALL_L
HALL_R, HALL_L = -12.95, 12.60  # beside the tracks the walls stand further out [OSM: the building is 27 m wide], so that the columns clear the outer trains
DECK = -0.45  # the trackbed, just under the track model's slab (-0.42)
SOFFIT = DECK - 1.2  # [ASSUMED] the deck's depth
GROUND_UP = 2.4  # [SRC] centerline_red.json elevation_source: USGS 3DEP ground at the station, metres
CEILING, BAY = 5.27, 6.67  # as in the live model, which build_station_sfo_concourse.py meets; [CABCAM] the ceiling over the islands and the raised bay over each track, [ASSUMED] heights
HALL_END = -15420.0  # [OSM] the platforms end at -15425; the hall's north wall just past them
OTHER_END = -15342.34  # centerline_red_other.json rails_elsewhere: build_track.py lays the other track from here
# The outer tracks stop just past the platform end: from here corridor tracks 09 and 31 curve in toward
# ours on their own girders, as the real ones do (OSM ways 370364783 and 260550457). Laid on to OTHER_END
# they ran straight beside the corridor tracks and read as a dead end from the cab.
OUTER_TRACKS_TO = -15423.6
BUMPER = -15648.0  # [OSM] the tracks' ends, where centerline_red.json starts
# Past the bumpers (where the station goes into the terminal):
CONCOURSE_END = -15690.0  # [OSM] the station building (way 221663595) ends at s -15693: a cross concourse at platform level
GATE_CABINET, GATE_LANE, GATE_WIDE_LANE, GATE_LEAF_HIGH = (1.65, 0.26, 1.05), 0.60, 0.92, 1.83  # station_down.py's new gates
GATE_BEAM = (2.20, 2.45, 0.22)  # [PHOTO 2024-11-01] the portal beam's underside and top over the floor, and its depth along the walk
GATE_GAP = 0.01  # glass stops this short of the steel or wall beside it: faces in one plane flicker (pipeline/check_flicker.py)
GATE_BANKS = (-7.87, 2.13)  # [ASSUMED] where each bank of seven cabinets starts, the accessible wide lane on the outside
GATES_S = BUMPER - 12.0  # [CABCAM] the stop still (red-south s 57960): fare gates across the concourse; [ASSUMED] where
WALLS_FROM = -15672.6  # the hall's side walls end behind the new terminal end's doors (build_station_sfo_concourse.py DOORS)
BUILT_FROM = WALLS_FROM - 1.0  # where the station model starts (the centerline is carried on straight past its end, K.extend_line)
ENCLOSURES = ((-15466.0, -15456.0), (-15566.0, -15556.0))  # [CABCAM] one beside the stop, [ASSUMED] one further back
ENCLOSURE_W = 2.6  # [CABCAM] about half the island, [ASSUMED]
STANCHION_OUT, STANCHION_EVERY = 0.65, 3.0  # [CABCAM] f0054, [ASSUMED] the spacing
LED_IN, LED_W = 0.3, 2.0  # [ASSUMED] the LED board's case from 0.3 m in from the edge on our track, 2 m across
END_GLASS_M = 14.0  # [CABCAM] f0808: glass along the edges by the bumpers, [ASSUMED] how far
END_GLASS_IN = 0.45  # [CABCAM] f0811: the strip of coping outside that glass
COLUMN_EVERY, COLUMN_R = 27.0, 0.75  # [PHOTO December 2018, SFO_BART_platform.jpg] stout island columns, [ASSUMED] spacing
WALL_COLUMN_EVERY, WALL_COLUMN_R = {"r": 2.0, "l": 9.0}, {"r": 0.62, "l": 0.5}  # [PHOTO February 2019, CABCAM 24 s] a close row of stout round columns along the apron side only; [ASSUMED] spacing
WALL_COLUMN_IN = 0.75  # their middle, in from the glass
MULLION_EVERY = {"r": 1.5, "l": 3.0}  # [PHOTO October 2021] the garage side's panes are twice as wide as high
WALL_BEAM = (5.05, 1.45)  # [PHOTO] the concrete beam over the glass, which the columns carry: its underside, and how far in it reaches; [ASSUMED] sizes
RIB_EVERY, RIB_W = 4.8, 0.14  # [PHOTO, all] grey ribs that divide the ceiling into large panels, one down the middle; [ASSUMED] spacing
DOWNLIGHT_R, DOWNLIGHT_IN = 0.10, 1.35  # [PHOTO] small round lamps, one to a panel; how far from the middle
PANEL_FROM, PANEL_W = -15560.0, 0.95  # [CABCAM 27 to 33 s] a cream slatted panel over our track from beside the stopped train to the north end; [ASSUMED] half width
BEAM_EVERY = 6.0  # [CABCAM 21 s, PHOTO "Middle track at SFO station, December 2018"] concrete beams across the dark space over the tracks, [ASSUMED] spacing
LAMP_EVERY = 6.0  # bake lamps along the platform
WHITE = (1.0, 0.975, 0.94)  # [PHOTO December 2018] cool white tubes; the film grade adds warmth of its own
DAY = (0.92, 0.95, 1.0)  # [ASSUMED] daylight through the glazed walls
TROFFER_W, STRIP_W, WINDOW_W = 120.0, 50.0, 650.0  # as 12th Street's troffer and strip lamps; [ASSUMED] the windows


def ground() -> float:
    """The ground in the station's frame. The rail is 15.35 m up, 13 m over it, where the line knows it
    (from the lidar just north of the roof)."""
    return GROUND_UP - json.loads(CENTERLINE.read_text())["points"][0][3]


def plat() -> tuple[float, float]:
    return platform_ends(CENTERLINE, NAME)


def hall() -> tuple[float, float]:
    """The hall's walls and deck: from behind the terminal end's doors to the north headwall."""
    return WALLS_FROM, HALL_END


def layout() -> SimpleNamespace:
    left = (OUR_EDGE, TRACK_L - EDGE)  # the island between our track and the left one
    right = (TRACK_R + EDGE, -OUR_EDGE)
    return SimpleNamespace(left=left, right=right, wall_l=HALL_L, wall_r=HALL_R,
                           mid_l=sum(left) / 2, mid_r=sum(right) / 2)


def share_height() -> None:
    """The shared station pieces (guards, benches, stairs) stand on this station's platform height. Before anything imports them."""
    import station_open as O
    assert not {"station_fittings", "sfo_climbs"} & set(sys.modules), "they have already taken the old height"
    O.EDGE, O.PLAT = EDGE, PLAT


def has_bench(k: int, s: float) -> bool:
    """A bench stands past every other column at s, unless it would block an enclosure's door."""
    return not k % 2 and not any(s0 - 4.0 < s + 6.0 < s1 + 4.0 for s0, s1 in ENCLOSURES)


def log(*a: object) -> None:
    print("[sfo]", *a, flush=True)


# ================================================================ Blender

def materials():
    import station_kit as K
    m = K.material
    return SimpleNamespace(
        floor=m("sfo_floor", (1, 1, 1), 0.35, tex=TEX / "floor.jpg"),
        coping=m("sfo_coping", (1, 1, 1), 0.6, tex=TEX / "coping.jpg"),
        yellow=m("sfo_tactile", (1, 1, 1), 0.7, tex=TEX / "tactile.jpg"),
        door=m("sfo_door_tile", (1, 1, 1), 0.6, tex=TEX / "door_tile.jpg"),
        edge=m("sfo_edge", (1, 1, 1), 0.85, tex=TEX / "concrete.jpg"),
        fascia=m("sfo_concrete", (1, 1, 1), 0.85, tex=TEX / "concrete.jpg"),
        column=m("sfo_column", (1, 1, 1), 0.7, tex=TEX / "column.jpg"),
        ceiling=m("sfo_ceiling", (1, 1, 1), 0.5, 0.3, tex=TEX / "ceiling.jpg"),
        louvre=m("sfo_louvre", (1, 1, 1), 0.5, tex=TEX / "louvre.jpg"),  # [CABCAM] the slatted panel over our track
        bay=m("sfo_bay", (0.05, 0.05, 0.052), 0.9),  # [CABCAM] the dark space over the tracks
        bed=m("sfo_bed", (0.06, 0.055, 0.05), 0.95),
        rail=m("sfo_rail", (0.30, 0.28, 0.26), 0.4, 0.9),
        cover=m("sfo_cover", (0.55, 0.52, 0.45), 0.8),
        glass=m("sfo_glass", (0.70, 0.78, 0.84), 0.08, alpha=0.35, double=True),
        window=m("sfo_clear", (0.72, 0.80, 0.82), 0.05, alpha=0.14, double=True),  # [PHOTO October 2021] clear glass, with the roads and conifers outside
        rib=m("sfo_rib", (0.30, 0.31, 0.32), 0.5, 0.3),  # [PHOTO] a little lighter than the panels between
        mullion=m("sfo_mullion", (0.35, 0.36, 0.37), 0.4, 0.8),
        # The steel's sheets and joints, the poster and the lift signs come after the bake: pipeline/sfo_enclosures.py
        steel=m("sfo_steel", (0.33, 0.335, 0.335), 0.32, 0.65),  # [PHOTO July 2014, September 2019] brushed stainless, a mid grey; fully metal it mirrored the dark and read charcoal, pale and half metal it took the bake as white
        pane=m("sfo_pane", (0.008, 0.034, 0.042), 0.07),  # [CABCAM] the enclosures' glass reads dark, with the hall reflected in it; lit from within it read as lamps
        call=m("sfo_call_sign", (0.04, 0.16, 0.42), 0.5, emit=0.4),  # [CABCAM] the blue signs by the elevator door
        belt=m("sfo_belt", (0.50, 0.03, 0.04), 0.6),  # [CABCAM] the red belts between the posts
        bench=m("sfo_bench", (0.50, 0.49, 0.46), 0.85),  # [ASSUMED] the cast concrete benches used along the line
        lamp=m("sfo_lamp", (1.0, 0.97, 0.90), 0.5, emit=4.0),  # lamps at 4 for the bloom
        sign=m("sfo_sign", (0.90, 0.91, 0.92), 0.5, emit=0.8),
        ink=m("sfo_ink", (0.02, 0.04, 0.12), 0.95),
        sign_dark=m("sfo_sign_dark", (0.03, 0.03, 0.035), 0.5),
        dark_board=m("sfo_board", (0.030, 0.029, 0.036), 0.5),  # [CABCAM] n 28.7
        dark_letters=m("sfo_letters", (0.78, 0.78, 0.77), 0.5),
        ink_light=m("sfo_ink_light", (0.92, 0.92, 0.90), 0.5, emit=1.0),
        led=m("sfo_led", (1.0, 0.08, 0.03), 0.5, emit=2.0),
        trim=m("sfo_trim", (0.03, 0.03, 0.03), 0.5),
        handrail=m("sfo_handrail", (0.55, 0.56, 0.57), 0.3, 0.9),
        dark=m("sfo_dark", (0.02, 0.02, 0.02), 0.95),
        stair=m("sfo_stair", (0.62, 0.62, 0.60), 0.6),  # [PHOTO] March 2005: pale treads
        exit=m("sfo_exit", (0.95, 0.72, 0.05), 0.5, emit=1.0),  # [PHOTO] yellow letters on the black signs
        go=m("sfo_go", (0.10, 0.95, 0.35), 0.5, emit=1.0),  # the fare gates' lit arrows
        stop=m("sfo_stop", (1.0, 0.10, 0.06), 0.5, emit=1.0),  # and their red no-entry signs
        daylight=m("sfo_daylight", (0.80, 0.86, 0.92), 0.1, emit=1.0),
    )


def shell(st, M, L) -> None:
    """Deck, outer walls with their glazing and columns, the ceiling and its bays, and the end walls."""
    import station_concourse as C
    import station_kit as K
    a, b = hall()
    K.sweep(st, "bed", [(L.wall_l, DECK), (L.wall_r, DECK)], BUMPER, b, M.bed, (0.0, 3.0), tile=(3.0, 3.0))
    C.sheet(st, "pits_end", [(BUMPER, l, u) for l, u in ((L.wall_l, DECK), (L.wall_l, END_FLOOR), (L.wall_r, END_FLOOR), (L.wall_r, DECK))], (0.0, 0.0, 0.5), M.fascia, (3.0, 1.5))
    end_walls(st, M, a)
    a = BUMPER
    for side, w, sgn in (("r", L.wall_r, 1), ("l", L.wall_l, -1)):  # seen from inside only: build_station_sfo_outside.py stands round them
        inside = (w + sgn * 3.0, 2.0)
        K.sweep(st, f"wall_{side}_low", [(w, DECK), (w, PLAT + 0.1)], a, b, M.fascia, inside, tile=(3.0, 1.5))
        K.sweep(st, f"window_{side}", [(w, PLAT + 0.1), (w, WALL_BEAM[0] + 0.05)], a, b, M.window, inside, tile=(3.0, 3.0), crisp=True)
        K.long_box(st, f"wall_{side}_beam", (a, b), tuple(sorted((w, w + sgn * WALL_BEAM[1]))), (WALL_BEAM[0], BAY), M.fascia, (3.0, 3.0), drop="z+ " + ("y-" if sgn > 0 else "y+"))
        for k, s in enumerate(spaced(a + 3.0, b, WALL_COLUMN_EVERY[side])):
            K.cylinder(st, f"wall_{side}_column_{k}", s, w + sgn * WALL_COLUMN_IN, (DECK, WALL_BEAM[0]), WALL_COLUMN_R[side], M.column, 24)
        for k, s in enumerate(spaced(a + 1.5, b, MULLION_EVERY[side])):  # mullions
            K.box(st, f"wall_{side}_mullion_{k}", (s - 0.04, s + 0.04), tuple(sorted((w + sgn * 0.02, w + sgn * 0.08))), (PLAT + 0.1, WALL_BEAM[0]), M.mullion)
        for k, u in enumerate((PLAT + 0.15, PLAT + 1.9)):
            K.long_box(st, f"wall_{side}_transom_{k}", (a, b), tuple(sorted((w + sgn * 0.02, w + sgn * 0.08))), (u - 0.04, u + 0.04), M.mullion)
    # the flat metal ceiling over each island, and over the tracks a dark space with concrete beams across it [CABCAM];
    # the concourse past the bumpers has its own ceiling
    for name, (l0, l1) in (("left", L.left), ("right", L.right)):
        ceiling_ribs(st, M, name, (l0, l1), (a, b))
        K.sweep(st, f"ceiling_{name}", [(l0 - 0.3, CEILING), (l1 + 0.3, CEILING)], a, b, M.ceiling, (sum((l0, l1)) / 2, 0.0), tile=(2.4, 2.4))
    spaces = [(L.right[1] + 0.3, L.left[0] - 0.3), (L.left[1] + 0.3, L.wall_l - WALL_BEAM[1]), (L.wall_r + WALL_BEAM[1], L.right[0] - 0.3)]
    for k, (l0, l1) in enumerate(spaces):
        sides = [(l0, CEILING), (l0, BAY), (l1, BAY), (l1, CEILING)]  # beside an outer wall its beam is the side
        K.sweep(st, f"space_{k}", {0: sides, 1: sides[:3], 2: sides[1:]}[k], a, b, M.bay, ((l0 + l1) / 2, CEILING), tile=(3.0, 2.0))
        K.box(st, f"space_{k}_end", (a - 0.1, a), (l0, l1), (CEILING, BAY), M.bay)
        for j, s in enumerate(spaced(a + 4.0, b, BEAM_EVERY)):
            K.box(st, f"space_{k}_beam_{j}", (s - 0.35, s + 0.35), (l0, l1), (CEILING + 0.45, BAY), M.fascia, (3.0, 3.0), drop="z+ y- y+")
    K.sweep(st, "track_panel", [(-PANEL_W, CEILING + 0.2), (PANEL_W, CEILING + 0.2)], PANEL_FROM, b, M.louvre, (0.0, 0.0), tile=(1.2, 1.2))
    for k, l in enumerate((-PANEL_W, PANEL_W)):
        K.sweep(st, f"track_panel_edge_{k}", [(l, CEILING + 0.2), (l, CEILING + 0.35)], PANEL_FROM, b, M.mullion, (3 * l, CEILING), tile=(1.0, 1.0))
    # the north end over the three tracks: glazed above the ceiling, with daylight beyond [FILM still red-north
    # s -15434: the hall opens onto the viaduct], piers between the tracks (it was a dark slab)
    K.box(st, "head_wall", (b, b + 0.3), (L.wall_r, L.wall_l), (BAY, BAY + 0.6), M.fascia, (3.0, 3.0))
    K.box(st, "head_glass", (b + 0.26, b + 0.295), (L.wall_r, L.wall_l), (CEILING + 0.003, BAY - 0.003), M.window, (3.0, 3.0), crisp=True)
    for k, l in enumerate(spaced(L.wall_r + 1.5, L.wall_l, 1.5)):
        K.box(st, f"head_mullion_{k}", (b + 0.2, b + 0.25), (l - 0.04, l + 0.04), (CEILING, BAY), M.mullion)
    for k, l in enumerate((L.mid_l, L.mid_r)):
        K.box(st, f"head_pier_{k}", (b, b + 0.3), (l - 0.6, l + 0.6), (ground(), CEILING), M.column, (3.0, 3.0))
    end_boards(st, M, L)


def end_walls(st, M, a: float) -> None:
    """The side walls beside the fare gates as they were in the live model, which the terminal end fits between, and the
    short returns out to the hall's walls."""
    import station_concourse as C
    import station_kit as K
    for side, w, out, sgn in (("r", TRACK_R - WALL_OUT, HALL_R, 1), ("l", TRACK_L + WALL_OUT, HALL_L, -1)):
        inside = (w + sgn * 3.0, 2.0)
        K.sweep(st, f"end_{side}_low", [(w, DECK), (w, END_FLOOR + 0.1)], a, BUMPER, M.fascia, inside, tile=(3.0, 1.5))
        K.sweep(st, f"end_{side}_window", [(w, END_FLOOR + 0.1), (w, BAY)], a, BUMPER, M.window, inside, tile=(3.0, 3.0), crisp=True)
        for k, s in enumerate(spaced(a + 1.0, BUMPER - 0.7, WALL_COLUMN_EVERY[side])):
            K.cylinder(st, f"end_{side}_column_{k}", s, w + sgn * 0.6, (DECK, BAY), 0.48, M.column, 18)
        for k, s in enumerate(spaced(a + 1.5, BUMPER, 1.5)):
            K.box(st, f"end_{side}_mullion_{k}", (s - 0.04, s + 0.04), tuple(sorted((w + sgn * 0.02, w + sgn * 0.08))), (END_FLOOR + 0.1, BAY), M.mullion)
        C.sheet(st, f"end_{side}_return", [(BUMPER, l, u) for l, u in ((w, DECK), (w, BAY), (out, BAY), (out, DECK))], (0.0, w, 2.0), M.fascia, (3.0, 3.0))


def ceiling_ribs(st, M, name: str, l: tuple[float, float], s: tuple[float, float]) -> None:
    """[PHOTO, all] the ribs that divide the metal ceiling into large panels, and a small round lamp in each panel."""
    import station_kit as K
    mid = (l[0] + l[1]) / 2
    clear = [s[0], *[x for a, b in sorted(ENCLOSURES) for x in (a, b)], s[1]]  # the enclosures reach up to the ceiling
    for k, (a, b) in enumerate(zip(clear[::2], clear[1::2])):
        K.long_box(st, f"{name}_rib_{k}", (a, b), (mid - RIB_W / 2, mid + RIB_W / 2), (CEILING - 0.09, CEILING + 0.02), M.rib, drop="z+")
    inside = lambda x: any(a - 0.5 < x < b + 0.5 for a, b in ENCLOSURES)  # noqa: E731
    for k, x in enumerate(spaced(s[0] + RIB_EVERY / 2, s[1], RIB_EVERY)):
        if not inside(x):
            K.box(st, f"{name}_cross_{k}", (x - RIB_W / 2, x + RIB_W / 2), (l[0] - 0.28, l[1] + 0.28), (CEILING - 0.07, CEILING + 0.02), M.rib, drop="z+")
        for j, at in enumerate((mid - DOWNLIGHT_IN, mid + DOWNLIGHT_IN)):
            K.cylinder(st, f"{name}_downlight_{k}_{j}", x + RIB_EVERY / 2, at, (CEILING - 0.015, CEILING + 0.02), DOWNLIGHT_R, M.lamp, 12, caps=True, crisp=True)


def end_boards(st, M, L) -> None:
    """[CABCAM] f0811: the station's name hung over each island near the tracks' ends. The buffers, the glass guards and the fence
    there are the terminal end's (build_station_sfo_concourse.py)."""
    import dark_boards
    for name, mid in (("left", L.mid_l), ("right", L.mid_r)):
        dark_boards.board(st, M, "San Francisco", f"{name}_end_name", BUMPER + 4.0, mid, CEILING - 0.75, (1,), hang=CEILING, across=True)


def stub_floor(st, M, name: str, l: tuple[float, float], from_s: float) -> None:
    """The island beside the guards: level with the terminal end, then a slope nobody notices down to the platform's height. The
    guards keep standing on a kerb at the upper height."""
    import station_concourse as C
    import station_kit as K
    mid = (l[0] + l[1]) / 2
    # s, height, distance from the track. A floor over the train's own needs 5 cm to the cars, so the edge is drawn back before it rises.
    ways = ((BUMPER, END_FLOOR, END_EDGE), (RAMP[0], END_FLOOR, END_EDGE), (RAMP[1], PLAT, END_EDGE), (from_s, PLAT, None))  # None: the edge of the rest of the island
    own = lambda at: OUR_EDGE if abs(at) == OUR_EDGE else EDGE  # noqa: E731
    off = lambda at, e: 0.0 if e is None else e - own(at)  # noqa: E731
    for k, ((a, ua, ea), (b, ub, eb)) in enumerate(zip(ways, ways[1:])):
        C.sheet(st, f"{name}_stub_floor_{k}", [(a, l[0] + off(l[0], ea), ua), (a, l[1] - off(l[1], ea), ua), (b, l[1] - off(l[1], eb), ub), (b, l[0] + off(l[0], eb), ub)],
                (a, mid, 9.0), M.floor, (3.0, 3.0))
        for j, (at, way) in enumerate(((l[0], 1), (l[1], -1))):
            la, lb = at + way * off(at, ea), at + way * off(at, eb)
            for part, (a0, a1, b0, b1) in (("low", (DECK, EDGE_LINE, DECK, EDGE_LINE)), ("top", (EDGE_LINE, ua, EDGE_LINE, ub))):
                C.sheet(st, f"{name}_stub_edge_{j}_{k}_{part}", [(a, la, a0), (a, la, a1), (b, lb, b1), (b, lb, b0)], ((a + b) / 2, at - way * 3.0, 0.5), M.edge, (2.0, 2.0))
    for j, at in enumerate((l[0] + END_GLASS_IN, l[1] - END_GLASS_IN)):
        K.box(st, f"{name}_kerb_{j}", (RAMP[0] + 0.3, from_s), (at - KERB, at + KERB), (PLAT - 0.05, END_FLOOR), M.edge, (2.0, 2.0), drop="z-")


def islands(st, M, L) -> None:
    import amber_boards
    import station_kit as K
    import station_open as O
    p0, p1 = plat()
    for name, (l0, l1) in (("left", L.left), ("right", L.right)):
        mid = (l0 + l1) / 2
        inner, outer = (l0, l1) if name == "left" else (l1, l0)  # the edge on our track, the edge on the outer track
        from_s = BUMPER + END_GLASS_M  # [CABCAM] f0811: no yellow strip behind the glass, only floor and a concrete edge
        O.platform_slab(st, M, f"{name}_in", (from_s, p1), inner, mid, DECK, None, stop=p1, floor_tile=(3.0, 3.0))
        O.platform_slab(st, M, f"{name}_out", (from_s, p1), outer, mid, DECK, None, stop=p1, floor_tile=(3.0, 3.0))
        stub_floor(st, M, name, (l0, l1), from_s)
        O.end_gate(st, M, f"{name}_gate", p1 - 0.1, inner, mid)
        O.end_gate(st, M, f"{name}_gate_out", p1 - 0.1, outer, mid)
        for j, l in enumerate((l0 + 0.35, l1 - 0.35)):  # the lamp lines along the edges [CABCAM]
            K.long_box(st, f"{name}_lamp_{j}", (p0, p1), (l - 0.1, l + 0.1), (CEILING - 0.08, CEILING - 0.01), M.lamp, crisp=True)
        for k, (s0, s1) in enumerate(ENCLOSURES):
            enclosure(st, M, f"{name}_enclosure_{k}", (s0, s1), mid)
            for f, s in ((1, s1 + 8.0), (-1, s0 - 8.0)):  # [PHOTO] August 2026: yellow EXIT beside the columns, read on the way to the climbs; [GUESS] how far out
                amber_boards.board(st, M, f"{name}_exit_{k}_{f}", s, mid + (-1.55 if name == "left" else 1.55), CEILING - 0.75, {f: amber_boards.Face("up")},
                                   hang=CEILING, color=amber_boards.YELLOW)
        # [CABCAM] f0808 to f0811, red-south s +57860: one red LED board on each island, near the stub end
        # ("PLATFORM 2", "PLATFORM 4"), hung over the island's edge on our track. Only one: boards between the
        # columns lined up behind it from the cab, two in a row, which the real station does not have
        sgn = 1.0 if name == "left" else -1.0  # from our track's edge in over the island
        O.led_board(st, M, f"{name}_end_led", p0 + 8.0, tuple(sorted((inner + sgn * LED_IN, inner + sgn * (LED_IN + LED_W)))), CEILING - 1.2, CEILING)
        # [CABCAM 2025, youtu.be/75uZBphGvhE 06:44] the left island's board reads "PLATFORM 4" and shows the time: it is the
        # left outer track's, which has no weekday trains (sim/src/platformTracks.js THIRD_TRACKS gives it that board).
        # [PHOTO May 2025] Platform 1, the right island's outer track, has a board of its own: "SAN FRANCISCO / PTS BAYPOINT,
        # 8-CAR, YL LINE"; every weekday Yellow train leaves there (GTFS stop Y10-1). [ASSUMED] hung as the board on our track,
        # at the same distance from the stub end.
        if name == "right":
            O.led_board(st, M, f"{name}_end_led_out", p0 + 8.0, tuple(sorted((outer - sgn * LED_IN, outer - sgn * (LED_IN + LED_W)))), CEILING - 1.2, CEILING)
        busy = [(s0 - 3.0, s1 + 3.0) for s0, s1 in ENCLOSURES]
        for k, s in enumerate(spaced(p0 + 12.0, p1 - 5.0, COLUMN_EVERY)):
            if any(x0 < s < x1 for x0, x1 in busy):
                continue
            K.cylinder(st, f"{name}_column_{k}", s, mid, (PLAT, CEILING), COLUMN_R, M.column, 32)
            if has_bench(k, s):
                O.bench(st, M, f"{name}_bench_{k}", s + 6.0, mid)


def enclosure(st, M, name: str, s: tuple[float, float], mid: float) -> None:
    """[CABCAM 27 to 33 s] a brushed steel box round the stairs and elevator down to the fare mezzanine, up to the
    ceiling: two windows of six dark panes in each long side with the station's name over the first, an open
    doorway with an escalator and a stair in the north end (sfo_climbs.py), and in the other a glazed elevator door,
    with its call plate, a poster and blue signs beside it."""
    import dark_boards
    import sfo_climbs
    import station_kit as K
    a, b = s
    l0, l1 = mid - ENCLOSURE_W / 2, mid + ENCLOSURE_W / 2
    K.box(st, f"{name}_body", (a, b), (l0, l1), (PLAT, CEILING), M.steel, (2.4, 2.4), drop="x+ z- z+")
    sfo_climbs.doorway(st, M, f"{name}_way", b, -1, mid, CEILING)
    for side, l, sgn in (("l0", l0, -1), ("l1", l1, 1)):
        out = lambda d, back=0.002: tuple(sorted((l + sgn * back, l + sgn * d)))  # noqa: E731  # a frame starts inside its pane, or their backs flicker in one plane
        for k, x in enumerate((a + 0.9, b - 3.5)):
            K.box(st, f"{name}_pane_{side}_{k}", (x, x + 2.6), out(0.02), (PLAT + 0.45, PLAT + 2.75), M.pane, crisp=True)
            for j in range(3):
                K.box(st, f"{name}_bar_{side}_{k}_{j}", (x + 1.3 * j - 0.05, x + 1.3 * j + 0.05), out(0.05, 0.01), (PLAT + 0.40, PLAT + 2.80), M.handrail)
            for j in range(4):
                u = PLAT + 0.45 + 2.3 * j / 3
                K.box(st, f"{name}_rail_{side}_{k}_{j}", (x, x + 2.6), out(0.05, 0.01), (u - 0.04, u + 0.04), M.handrail)
        dark_boards.board(st, M, "San Francisco", f"{name}_name_{side}", a + 2.2, l + sgn * (0.06 - dark_boards.HALF), PLAT + 3.38, (sgn,))
        if mid > 0 and side == "l0":
            continue  # [CABCAM f0054] belts close off only the island the train does not serve, and ours serves the left one
        belt_l = l + sgn * STANCHION_OUT  # a step out from each long side
        posts = spaced(a + 0.5, b, STANCHION_EVERY)
        for k, x in enumerate(posts):
            K.cylinder(st, f"{name}_post_{side}_{k}", x, belt_l, (PLAT, PLAT + 0.98), 0.032, M.trim, 10, caps=True)
            K.cylinder(st, f"{name}_post_base_{side}_{k}", x, belt_l, (PLAT, PLAT + 0.03), 0.17, M.trim, 16, caps=True)
        K.box(st, f"{name}_belt_{side}", (posts[0], posts[-1]), (belt_l - 0.004, belt_l + 0.004), (PLAT + 0.89, PLAT + 0.94), M.belt)
    for end, x, sgn in (("a", a, -1),):  # the other end is the open doorway
        out = lambda d, back=0.002: tuple(sorted((x + sgn * back, x + sgn * d)))  # noqa: E731
        K.box(st, f"{name}_door_{end}", out(0.02), (mid - 0.1, mid + 1.0), (PLAT, PLAT + 2.2), M.pane, crisp=True)
        for k, l in enumerate((mid - 0.1, mid + 0.45, mid + 1.0)):
            K.box(st, f"{name}_door_{end}_stile_{k}", out(0.05, 0.01), (l - 0.04, l + 0.04), (PLAT, PLAT + 2.25), M.handrail)
        K.box(st, f"{name}_door_{end}_head", out(0.05, 0.01), (mid - 0.14, mid + 1.04), (PLAT + 2.2, PLAT + 2.3), M.handrail)
        K.box(st, f"{name}_poster_{end}", out(0.02), (mid - 0.62, mid - 0.25), (PLAT + 1.25, PLAT + 1.85), M.sign, crisp=True)
        for k, u in enumerate((PLAT + 1.55, PLAT + 1.25)):
            K.box(st, f"{name}_call_{end}_{k}", out(0.02), (mid - 0.98, mid - 0.74), (u, u + 0.22), M.call, crisp=True)


def fare_gates(st, M, L) -> None:
    """BART's new gates since 26 Oct 2024: two banks of seven steel cabinets with glass leaves between, a steel
    post on each cabinet carrying a beam with a sign over each lane, and glass fare barriers to the walls. The agent's booth between the
    banks is the terminal end's.
    [PHOTO 2024-11-01] data/reference/reddit/img/stations_gaps/679pcfykr6yd1.png (reference only); [REDDIT 2024-10-04] two gate
    banks on each level; [ASSUMED] the banks either side of the middle on the old gate line."""
    import station_kit as K
    long, wide, high = GATE_CABINET
    s0, s1, top = GATES_S - long / 2, GATES_S + long / 2, END_FLOOR + high
    leaves = (GATES_S - 0.008, GATES_S + 0.008)
    ends = []
    for b, l0 in enumerate(GATE_BANKS):
        lanes = [GATE_LANE] * 6
        lanes[-1 if b else 0] = GATE_WIDE_LANE
        starts = [l0 + sum(wide + x for x in lanes[:k]) for k in range(7)]
        for k, x in enumerate(starts):
            n, mid = f"gate_{b}_{k}", x + wide / 2
            K.box(st, n, (s0, s1), (x, x + wide), (END_FLOOR, top), M.steel, drop="z-")
            K.box(st, f"{n}_cap", (s0 + 0.04, s1 - 0.04), (x + 0.02, x + wide - 0.02), (top, top + 0.03), M.ink, drop="z-")
            for e in (s0 - 0.006, s1):
                K.box(st, f"{n}_window_{e:.0f}", (e, e + 0.006), (mid - 0.09, mid + 0.09), (top - 0.32, top - 0.12), M.trim)
                K.box(st, f"{n}_arrow_{e:.0f}", (e - 0.004, e + 0.010), (mid - 0.05, mid + 0.05), (top - 0.27, top - 0.17), M.go, crisp=True)
            K.box(st, f"{n}_post", (GATES_S - 0.07, GATES_S + 0.07), (x + 0.04, x + wide - 0.04), (top + 0.03, END_FLOOR + GATE_BEAM[0]), M.steel, drop="z- z+")
            if k < 6:
                a, c = x + wide, x + wide + lanes[k]
                for j, (p, q) in enumerate(((a + GATE_GAP, (a + c) / 2 - 0.01), ((a + c) / 2 + 0.01, c - GATE_GAP))):
                    K.box(st, f"{n}_leaf_{j}", leaves, (p, q), (END_FLOOR + 0.30, END_FLOOR + GATE_LEAF_HIGH), M.glass, crisp=True)
                for face in (1, -1):
                    sign = M.stop if (k + (face > 0)) % 3 == 0 else M.go
                    at = GATES_S + face * GATE_BEAM[2] / 2
                    K.box(st, f"{n}_sign_{face}", tuple(sorted((at, at + face * 0.006))), ((a + c) / 2 - 0.065, (a + c) / 2 + 0.065),
                          (END_FLOOR + 2.26, END_FLOOR + 2.39), sign, crisp=True)
        ends.append(starts[-1] + wide)
        K.box(st, f"gate_beam_{b}", (GATES_S - GATE_BEAM[2] / 2, GATES_S + GATE_BEAM[2] / 2), (l0, ends[-1]), (END_FLOOR + GATE_BEAM[0], END_FLOOR + GATE_BEAM[1]), M.steel)
    for j, (l0, l1) in enumerate(((TRACK_R - WALL_OUT, GATE_BANKS[0]), (ends[1], TRACK_L + WALL_OUT))):
        # short of what it meets, over the coping and up into its rail
        K.box(st, f"gate_barrier_{j}", leaves, (l0 + GATE_GAP, l1 - GATE_GAP), (END_FLOOR + 0.08, END_FLOOR + GATE_LEAF_HIGH + 0.02), M.glass, crisp=True)
        K.box(st, f"gate_barrier_rail_{j}", (GATES_S - 0.025, GATES_S + 0.025), (l0, l1), (END_FLOOR + GATE_LEAF_HIGH, END_FLOOR + GATE_LEAF_HIGH + 0.04), M.handrail)
        for k, l in enumerate(spaced(l0, l1 + 0.01, (l1 - l0) / max(1, int((l1 - l0) / 1.5) + 1))):
            if min(abs(l - e) for e in (*GATE_BANKS, *ends)) < 0.01:
                continue  # the end cabinet holds the glass there; a post ran into its end panel
            K.box(st, f"gate_barrier_{j}_post_{k}", (GATES_S - 0.03, GATES_S + 0.03), (l - 0.03, l + 0.03), (END_FLOOR, END_FLOOR + GATE_LEAF_HIGH + 0.04), M.handrail, drop="z-")


def outer_tracks(st, M) -> None:
    """The two outer tracks from the bumpers to where build_track.py takes the other track over. The
    third rail away from the island each serves (CPUC GO 95 rule 79.3, as build_station_balboa_park)."""
    import station_kit as K
    import station_open as O
    M.laid = O.track_materials()  # behind glass the open air track's orange glows: [PHOTO October 2021, December 2018] grey brown slab, dark brown rails
    M.laid.concrete = K.material("lt_concrete_hall", (0.120, 0.104, 0.090), 0.95)
    M.laid.rust = K.material("lt_rust_hall", (0.095, 0.068, 0.052), 0.85)
    M.laid.head = K.material("lt_head_hall", (0.33, 0.30, 0.27), 0.55, 0.5)
    O.laid_track(st, M, "track_l", TRACK_L, (BUMPER, OUTER_TRACKS_TO), DECK, 1)
    O.laid_track(st, M, "track_r", TRACK_R, (BUMPER, OUTER_TRACKS_TO), DECK, -1)


def bake_lights(st, L) -> None:
    """Real lamps for the Cycles bake only: an area lamp across each island and a point lamp at each
    edge every LAMP_EVERY, and a strip of daylight along the top of each outer wall's glazing."""
    import station_kit as K
    p0, p1 = plat()
    a, b = BUMPER, HALL_END
    for s in spaced(p0 + 3.0, p1, LAMP_EVERY):
        for name, (l0, l1) in (("l", L.left), ("r", L.right)):
            K.bake_lamp(st, f"L_troffer_{s:.0f}_{name}", "AREA", (st.x(s), (l0 + l1) / 2, CEILING - 0.12), TROFFER_W, WHITE,
                        shape="RECTANGLE", size=0.16, size_y=l1 - l0)
            for j, l in enumerate((l0 + 0.35, l1 - 0.35)):
                K.bake_lamp(st, f"L_strip_{s:.0f}_{name}{j}", "POINT", (st.x(s), l, CEILING - 0.5), STRIP_W, WHITE, shadow_soft_size=0.1)
    # past the buffers: the lamps over the fare gates
    for s in spaced(WALLS_FROM + 3.0, BUMPER, LAMP_EVERY):
        for j, l in enumerate((-6.0, -2.0, 2.0, 6.0)):
            K.bake_lamp(st, f"L_concourse_{s:.0f}_{j}", "POINT", (st.x(s), l, CEILING - 0.15), 2 * STRIP_W, WHITE, shadow_soft_size=0.1)
    for s in spaced(a + 6.0, b, 12.0):
        for name, w in (("l", L.wall_l), ("r", L.wall_r)):
            K.bake_lamp(st, f"L_window_{s:.0f}_{name}", "AREA", (st.x(s), w - (1.6 if name == "l" else -1.6), WALL_BEAM[0] - 0.1), WINDOW_W, DAY,
                        shape="RECTANGLE", size=12.0, size_y=1.6)


def build():
    import sfo_climbs
    import station_concourse as C
    import station_kit as K
    K.reset_datablocks(KEY, NAME)
    st = K.Station(KEY, NAME, BUILT_FROM, OTHER_END, centerline=CENTERLINE)
    M = materials()
    L = layout()
    shell(st, M, L)
    fare_gates(st, M, L)
    islands(st, M, L)
    outer_tracks(st, M)
    C.cut_openings(st, [(*sfo_climbs.opening(b, -1, mid), (CEILING - 0.05, CEILING + 0.05)) for _, b in ENCLOSURES for mid in (L.mid_l, L.mid_r)])
    bake_lights(st, L)
    log(f"modelled {len(st.coll.objects)} objects; islands {L.right} and {L.left}")
    return st


LIVE_IS_EDITED = """build_station_sfo.py writes a trial only: set EXPORT_DIR to a folder. The game's model is this builder's output with
people's paths, signs and small fittings laid on it afterwards, so a bare build must not land on top of it.
After a new bake run platform_body, the signs,
light_floor_words.py --fix and light_platform_edges.py --fix. Leave out finish.py's "fitted" and "narrowed" steps: "narrowed"
pulls the boarding edge in to 1.61 m by the buffers, and trains then fail the clearance test."""


def export(chunks: list) -> dict:
    import station_details as D
    import station_kit as K
    out = os.environ.get("EXPORT_DIR")  # a trial build goes here, not into the game's assets
    glb = Path(out) / f"{GLB_NAME}.glb" if out else ROOT / "assets" / "sf" / "stations" / f"{GLB_NAME}.glb"
    res = K.export_glb(chunks, glb, D.JPEG_QUALITY)
    if out:
        log(f"trial build in {glb}: {json.dumps(res)}")
        return res
    (ROOT / "assets" / "sf" / "models.d" / f"station_{GLB_NAME}.json").write_text(json.dumps(
        {"url": f"sf/stations/{GLB_NAME}.glb", "kind": "station", "route": "red", "name": NAME, "s0": round(BUILT_FROM, 2), "s1": round(OTHER_END, 2)}, indent=1) + "\n")
    assert res["triangles"] < 300_000 and res["mb"] < 40, res
    log(f"wrote {glb}: {json.dumps(res)}")
    return res


def run(argv: list[str]) -> None:
    if not os.environ.get("EXPORT_DIR"):
        raise SystemExit(LIVE_IS_EDITED)  # before the bake, not after it
    import bpy
    share_height()
    import station_kit as K
    import station_open as O
    bpy.ops.wm.read_factory_settings(use_empty=True)
    st = build()
    chunks = K.bake_chunks(st, O.chunks_of(BUILT_FROM, OTHER_END, 30.0), ROOT / "data" / "stations" / KEY / "bake", bake="--no-bake" not in argv,
                           size=2048, samples=64, blur=4, bend=True, merge=True, light_only=True,  # the station lighting standard
                           min_used=0.15)  # the last chunk, past the hall, holds only rails: long thin strips pack loosely
    for l in (0.0, TRACK_L, TRACK_R):
        O.check_clear(st, chunks, l, half_w=EDGE - 0.006, from_s=BUMPER + 1.6)  # the buffers and the concourse past them are not on the track
    export(chunks)


def people() -> None:
    """data/stations/sfo/people.json for the people on the right island, where every train boards. It is
    the left one moved across, not mirrored: on both the escalator is on the left of the stair, seen northbound."""
    share_height()
    import station_open as O
    L = layout()
    p0, p1 = plat()
    mid = L.mid_r
    obstacles = [(s0, s1, mid - ENCLOSURE_W / 2, mid + ENCLOSURE_W / 2) for s0, s1 in ENCLOSURES]
    busy = [(s0 - 3.0, s1 + 3.0) for s0, s1 in ENCLOSURES]
    for k, s in enumerate(spaced(p0 + 12.0, p1 - 5.0, COLUMN_EVERY)):
        if not any(x0 < s < x1 for x0, x1 in busy):
            obstacles.append((s - 0.8, s + 0.8, mid - 0.8, mid + 0.8))
            if has_bench(k, s):
                obstacles.append((s + 5.0, s + 7.0, mid - 0.4, mid + 0.4))
    import sfo_climbs
    exits = [e for _, s1 in ENCLOSURES for e in sfo_climbs.exits(s1, -1, mid)]
    O.write_people(KEY, NAME, "island", "right", OUR_EDGE, centre=abs(mid), obstacles=obstacles, exits=exits)


def check() -> None:
    """Plain Python: the layout fits the platform and clears the tracks."""
    p0, p1 = plat()
    a, b = hall()
    L = layout()
    assert BUILT_FROM < a < GATES_S < BUMPER <= p0 < p1 < b < OTHER_END, (a, p0, p1, b)
    assert BUMPER < RAMP[0] < RAMP[1] < BUMPER + END_GLASS_M
    for track, wall, side in ((TRACK_R, L.wall_r, "r"), (TRACK_L, L.wall_l, "l")):  # the outer trains pass the wall columns
        assert abs(wall) - WALL_COLUMN_IN - WALL_COLUMN_R[side] - abs(track) > 2.0, side
    assert 5.0 < L.left[1] - L.left[0] < 6.0 and 5.0 < L.right[1] - L.right[0] < 6.0, (L.left, L.right)
    assert all(p0 < s0 < s1 < p1 for s0, s1 in ENCLOSURES)
    assert ENCLOSURE_W < L.left[1] - L.left[0] - 2.5 and CEILING - 1.75 > PLAT + 2.2  # head room under the LED boards
    print(f"platform {p0:.1f} to {p1:.1f}; hall {a:.0f} to {b:.0f}; islands {L.right} and {L.left}")
    people()
    print("build_station_sfo self-check passed")


if __name__ == "__main__":
    try:
        import bpy  # noqa: F401
    except ImportError:
        check()
    else:
        run(sys.argv)
