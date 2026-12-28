"""Daly City station, the island and the side platform on the aerial deck as seen from the cab, built
in Blender.

What it makes: the deck from 2 m before to 2 m past the platform with its parapets, rail and fence, the
island between our track and the middle one, the side platform beyond the west track, and the track the
station lays itself. Three modules of its own hold the rest, so that each file stays short:
  daly_city_hall.py      the ways down (stairs, escalators, elevators), the street-level concourse under
                         the deck, the lean-tos, the kerb beside the station and the footbridge
  daly_city_roof.py      the two flat roofs, the members between them and the steel past their ends
  daly_city_fittings.py  waiting screens, booths, map cases, adverts and benches
  daly_city_signs.py      name boards and the green boards
Exported as
assets/sf/stations/red_daly_city.glb in chunks named platforms_daly_city_sNNNNN_sNNNNN and registered
in assets/sf/models.d/station_red_daly_city.json (kind above_ground, route red): lit by the
simulator's sky and sun, as West Oakland (build_station_west_oakland.py explains the chunk names).

How to run it, through the heavy slot like every Blender job:
  python3 blender/procedural_textures.py daly_city
  /usr/bin/time -l /Applications/Blender.app/Contents/MacOS/Blender --background \\
      --python blender/build_station_daly_city.py
  python3 blender/build_station_daly_city.py        # self-check, plain Python

Station frame: s along assets/sf/centerline_red.json, l metres left of the Richmond-bound track (the
east track), u metres above its top of rail.

Facts, and where they come from:
  [WIKI]    Wikipedia, "Daly City station": elevated; three tracks, an island platform between the
            middle and east tracks and a side platform on the west track, used only to empty
            terminating trains; since 10 August 2026 terminating trains use the west track and
            southbound through trains the middle one; architect Gerald McCue & Associates.
  [OSM]     OpenStreetMap (data/osm/stations/daly_city.json, fetched 2026-12-06), measured across the
            track: the middle track 10.5 to 10.9 m left of ours and the west track 15.3 m; platform 1
            along l 2.2 and platform 3 along l 17.4; the station building (layer 1, the roof over the
            platforms) from s -2525.6 to -2418.5, over l 0.8 to 20.3.
  [CABCAM]  BART's 2025 Cab Cam, Red Line from Millbrae to Richmond (yYVpPqd66FA), 110.5 to 113.5 s
            (data/stations/red_survey/daly_city): the roof's pale fascia over our track's left rail;
            north of it, concrete posts on the island's middle carry grey steel beams along the
            platform with red LED boards in grey cases hung from them; a low concrete parapet with
            a chain-link fence over it right of our track; a grey concrete floor with brick bands
            across the island beside the door marks.
  [PHOTO]   Commons, Category:Daly City station: "Platforms 1 and 2 of Daly City station - north
            20260809" (the posts, beams and a blue elevator sign), "- south 20260809" and "Under the
            canopy at Daly City station, March 2018" (a pale ribbed ceiling crossed by dark beams,
            board-formed concrete columns and stair walls, a glazed waiting room), "Platforms at Daly
            City station, July 2023" and "Daly City station from footbridge, March 2018" (a grey steel
            rail along the island's middle in the open, brick bands from the strip to the middle).
  [PLAN]    511's Transit Stops plan of Daly City station, rev. 24 August 2026 (street and platform level):
            where each stair, escalator and elevator stands. daly_city_hall.py says how it was fitted.
  [SRC]     station_open.py: the 42 in guard, BART's 1.66 m edge and 1.07 m platform.
  [LIDAR]   USGS 3DEP point cloud of 2017 to 2018 (public domain) in the station's frame: the two roofs, the
            members between them, the beams past their ends and the two steel beams across the tracks.
  [ASSUMED] not visible in the frames or photos; chosen to look right.
"""
from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))
from station_spacing import spaced  # noqa: E402
from station_files import platform_ends, write_station  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
CENTERLINE = ROOT / "assets" / "sf" / "centerline_red.json"
OTHER_LINE = ROOT / "assets" / "sf" / "centerline_red_other.json"
NAME, KEY, GLB_NAME = "Daly City", "daly_city", "red_daly_city"
TEX = ROOT / "data" / "stations" / KEY / "tex_proc"

EDGE, PLAT = 1.66, 1.07  # [SRC]
MIDDLE, WEST = 10.6, 15.3  # [OSM] the middle and west tracks
ISLAND = (EDGE, MIDDLE - EDGE)  # [OSM] platform 1 along l 2.2, between our track and the middle one
SIDE = (WEST + EDGE, 20.0)  # [OSM] platform 3 along l 17.4; [ASSUMED] 3 m deep
THIRD_RAIL = {MIDDLE: 1, WEST: -1}  # the side away from each track's platform
ROOF_S = (-2525.6, -2418.5)  # [OSM]
ROOF_ISLAND, ROOF_SIDE = (0.2, 9.4), (14.8, 20.3)  # [LIDAR] one roof over each platform, open to the sky over the tracks between
GANTRY_S = (-2544.5, -2413.0)  # [LIDAR] steel beams right across all three tracks just past each end of the roofs
DECK, SOFFIT = -0.42, -2.3  # the trackway slab's top as the track model; [ASSUMED] the deck's underside
DECK_R, DECK_L = -2.35, SIDE[1] + 0.25  # the deck's edges: [ASSUMED] as West Oakland on our side
PARAPET_U, FENCE_U = 0.95, 3.2  # [CABCAM] low parapet with a chain-link fence over it, [ASSUMED] heights
COLUMN_L = 6.2  # [LIDAR] the long beam stands 0.62 of the island's width from our edge; [PHOTO] July 2023 agrees
SIDE_COLUMN_L = 19.5  # [LIDAR] half a metre in front of the side platform's back wall
GANTRY_GAP = 0.005  # The exit boards' plates this far under the gantry; the grade tilts its underside 1 mm across a plate, so flush read as a crossing
LED_IN = 1.5  # [CABCAM] a red board's middle from the island's edge
SIDE_LED_IN = 1.25  # From the side platform's; at the island's distance they reached the lamps
ARM = (3.98, 4.34)  # [PHOTO] 13 August 2026: the arm past each end of the roofs crosses the long beam near its top
BAND, BAND_EVERY = 3.0, 21.3  # [CABCAM] brick bands beside the door marks, [ASSUMED] one a car


def plat() -> tuple[float, float]:
    return platform_ends(CENTERLINE, NAME)


def gap() -> tuple[float, float]:
    p0, p1 = plat()
    return p0 - 2.0, p1 + 2.0


def laid_tracks() -> list[float]:
    """The tracks this station lays: those the southbound Red line's model does not."""
    import station_open as O
    p0, p1 = plat()
    other = O.other_track_l(CENTERLINE, OTHER_LINE, (p0 + p1) / 2, laid=True)  # the model track_red_other lays here
    return [l for l in (MIDDLE, WEST) if abs(l - other) > 0.5]


def bands() -> list[tuple[float, float]]:
    p0, p1 = plat()
    out, s = [], p1 - 10.0
    while s - BAND > p0:
        out.append((s - BAND, s))
        s -= BAND_EVERY
    return out


def log(*a: object) -> None:
    print("[daly_city]", *a, flush=True)


# ================================================================ Blender

def materials():
    import station_kit as K
    import station_open as O
    m = K.material
    grey_steel = (0.30, 0.31, 0.31)  # [CABCAM] the light grey frames
    return SimpleNamespace(
        floor=m("dc_floor", (1, 1, 1), 0.75, tex=TEX / "floor.jpg"),
        brick=m("dc_brick", (1, 1, 1), 0.8, tex=TEX / "brick.jpg"),
        coping=m("dc_coping", (1, 1, 1), 0.7, tex=TEX / "coping.jpg"),
        yellow=m("dc_tactile", (1, 1, 1), 0.7, tex=TEX / "tactile.jpg"),
        door=m("dc_door_tile", (1, 1, 1), 0.6, tex=TEX / "door_tile.jpg"),
        edge=m("dc_edge", (1, 1, 1), 0.85, tex=TEX / "edge.jpg"),
        fascia=m("dc_deck", (1, 1, 1), 0.9, tex=TEX / "parapet.jpg"),
        parapet=m("dc_parapet", (1, 1, 1), 0.9, tex=TEX / "parapet.jpg"),
        column=m("dc_column", (1, 1, 1), 0.9, tex=TEX / "concrete.jpg"),
        slab=m("dc_slab", (0.123, 0.100, 0.064), 0.95),  # build_west_oakland's trackway slab
        ceiling=m("dc_ceiling", (1, 1, 1), 0.6, tex=TEX / "ceiling.jpg"),
        roof=m("dc_roof", (1, 1, 1), 0.9, tex=TEX / "roof.jpg"),
        boards=m("dc_boards", (1, 1, 1), 0.6, tex=TEX / "boards.jpg"),
        seam=m("dc_seam", (0.20, 0.20, 0.195), 0.9),
        open_steel=m("dc_open_steel", (0.40, 0.41, 0.42), 0.6),  # [PHOTO] the beams over the tracks, pale in the daylight
        rubber=m("dc_rubber", (0.02, 0.02, 0.022), 0.5),
        screen=m("dc_screen", (0.17, 0.16, 0.18), 0.6),  # [PHOTO] the windscreens' dull purple grey
        bench_wood=m("dc_bench_wood", (0.15, 0.14, 0.14), 0.7),
        blue=m("dc_blue", (0.012, 0.075, 0.26), 0.45),
        beam=m("dc_beam", (0.062, 0.054, 0.044), 0.6),  # [PHOTO] the dark grey beams under the ceiling; a colder paint turned navy in the sky's light
        pale=m("dc_pale", (0.42, 0.43, 0.42), 0.6),  # [PHOTO] the booths' window frames and lamp casing
        room=m("dc_room", (0.36, 0.35, 0.32), 0.8),  # [GUESS] inside the booths
        red_plate=m("dc_red_plate", (0.50, 0.018, 0.02), 0.5),
        frame=m("dc_frame", (0.22, 0.225, 0.235), 0.55),
        fence=O.chain_link(),
        glass=m("dc_glass", (0.05, 0.068, 0.075), 0.08, alpha=0.3, double=True),
        mullion=m("dc_mullion", (0.20, 0.20, 0.21), 0.5),
        lamp=m("dc_lamp", (1.0, 0.97, 0.90), 0.5, emit=2.0),
        sign=m("dc_sign", (0.90, 0.91, 0.92), 0.5, emit=0.2),
        ink=m("dc_ink", (0.02, 0.02, 0.03), 0.95),  # [CABCAM] near black; a bluer ink shone blue in the sun
        ink_light=m("dc_ink_light", (0.90, 0.90, 0.88), 0.5, emit=0.3),
        led=m("dc_led", (1.0, 0.08, 0.03), 0.5, emit=2.0),
        trim=m("dc_trim", grey_steel, 0.5, 0.6),
        steel=m("dc_steel", (0.55, 0.56, 0.57), 0.35, 0.8),
        cabinet=m("dc_cabinet", (0.24, 0.23, 0.21), 0.6),  # [CABCAM] dull brushed metal; a mirror finish read white under the sky
        handrail=m("dc_handrail", (0.50, 0.51, 0.52), 0.35, 0.8),
        stair=m("dc_stair", (0.25, 0.24, 0.22), 0.8),
        dark=m("dc_dark", (0.02, 0.02, 0.02), 0.95),
    )


def deck(st, M) -> None:
    """The aerial deck under all three tracks, with a parapet on our side: a steel rail on it beside the roofs and
    south of them, a chain-link fence north of them."""
    import station_kit as K
    import station_open as O
    a, b = gap()
    K.sweep(st, "deck", [(DECK_L, DECK - 0.03), (DECK_R, DECK - 0.03)], a, b, M.slab, (6.0, 3.0), tile=(1.2, 2.0))
    K.sweep(st, "deck_girder", [(DECK_R, DECK), (DECK_R + 0.6, SOFFIT), (DECK_L - 0.6, SOFFIT), (DECK_L, DECK)], a, b, M.fascia, (8.0, -8.0), tile=(3.0, 1.0))
    t = 0.2
    K.sweep(st, "parapet_east", [(DECK_R + t, DECK), (DECK_R + t, PARAPET_U), (DECK_R, PARAPET_U), (DECK_R, DECK)], a, b, M.parapet, (0.0, 2.0), tile=(3.0, 1.0))
    fence = ROOF_S[1] - 14.0  # [CABCAM] 111.5 s: no fence beside the roofs; 112.5 s: it starts near their north end
    K.sweep(st, "fence_east", [(DECK_R + 0.1, PARAPET_U), (DECK_R + 0.1, FENCE_U)], fence, b, M.fence, (0.0, 2.0), tile=(O.MESH_TILE, O.MESH_TILE), crisp=True)
    for j, s in enumerate(spaced(fence, b, 3.0)):  # fence posts [ASSUMED] 3 m
        K.cylinder(st, f"fence_east_post_{j}", s, DECK_R + 0.1, (PARAPET_U, FENCE_U), 0.03, M.steel, 8)
    _rail(st, M, "rail_east", (a, fence), DECK_R + 0.1, PARAPET_U, (0.30, 0.62))  # [CABCAM] 110.5 s: pipes along the parapet


def _rail(st, M, name: str, s: tuple[float, float], l: float, foot: float, heights: tuple[float, ...]) -> None:
    """Steel pipes along a parapet, on a post every 3 m."""
    import station_kit as K
    for k, h in enumerate(heights):
        K.pipe(st, f"{name}_{k}", [(st.x(s[0]), l, foot + h), (st.x(s[1]), l, foot + h)], 0.025, M.handrail)
    post = K.box(st, f"{name}_post", (s[0] + 0.1, s[0] + 0.15), (l - 0.025, l + 0.025), (foot, foot + heights[-1]), M.handrail, drop="z- z+")
    K.array(post, int((s[1] - s[0] - 0.3) / 3.0) + 1, 3.0)


def platforms(st, M) -> None:
    """Both platforms' floors and edges, and the gates across their ends."""
    import station_open as O
    p0, p1 = plat()
    right, left = ISLAND
    mid = (right + left) / 2
    O.platform_slab(st, M, "island_r", (p0, p1), right, mid, DECK, None, stop=p1, floor_tile=(3.0, 3.0), bands=bands())
    O.platform_slab(st, M, "island_l", (p0, p1), left, mid, DECK, None, stop=p1, reverse=True, floor_tile=(3.0, 3.0), bands=bands())
    O.platform_slab(st, M, "side", (p0, p1), *SIDE, DECK, None, stop=p1, reverse=True, floor_tile=(3.0, 3.0), bands=bands())
    for end, s in (("in", p0 + 0.1), ("out", p1 - 0.1)):
        O.end_gate(st, M, f"island_gate_{end}", s, right, mid)
        O.end_gate(st, M, f"island_gate_{end}_l", s, left, mid)
        O.end_gate(st, M, f"side_gate_{end}", s, *SIDE)


def roofs(st, M) -> None:
    """The two roofs, the beams joining them, and the long beam and columns over each platform, end to end."""
    import daly_city_hall as H
    import daly_city_roof as R
    import station_kit as K
    p0, p1 = plat()
    r0, r1 = ROOF_S
    R.roof(st, M, "roof", ROOF_S, ROOF_ISLAND)
    R.roof(st, M, "side_roof", ROOF_S, ROOF_SIDE)
    R.open_steel(st, M, ROOF_S, (ROOF_ISLAND[1], ROOF_SIDE[0]), GANTRY_S, (DECK_R + 0.1, SIDE[1]))
    gaps = open_lamp_gaps()
    for name, l in (("island", COLUMN_L), ("side", SIDE_COLUMN_L)):
        R.long_beam(st, M, f"{name}_beam_south", (p0 + 4.0, r0), l, False, gaps)
        R.long_beam(st, M, f"{name}_beam_roof", ROOF_S, l, True)
        R.long_beam(st, M, f"{name}_beam_north", (r1, p1 - 4.0), l, False, gaps)
        for j, s in enumerate(columns()):
            if name == "island" and H.SHAFT[0][0] - 0.3 < s < H.SHAFT[0][1] + 0.3:
                continue  # the elevator's shaft carries the beam there
            K.box(st, f"{name}_column_{j}", (s - 0.25, s + 0.25), (l - 0.25, l + 0.25), (PLAT, R.LONG_BEAM[0]), M.column, (3.0, 3.0), drop="z- z+")


def open_lamp_gaps() -> tuple:
    """Where the lamp line under the long beam breaks in the open: at each dark name board (84 in long,
    name_boards puts one 4.5 m past a column), at the arm of the LED boards past each roof end (island()) and under each
    gantry, where the side platform's Exit board hangs down past the lamps' height (side_platform())."""
    posts, (r0, r1) = columns(), ROOF_S
    boards = [(x + 4.5 - 1.25, x + 4.5 + 1.25) for x in posts]
    arms = [(s + 0.4, s + 1.6) for s in ([x for x in posts if x < r0][-1], [x for x in posts if x > r1][1])]
    gantries = [(s - 1.0, s + 1.0) for s in GANTRY_S]
    return tuple(boards + arms + gantries)


def columns() -> list[float]:
    """Both rows of columns stand over the piers and halfway between them."""
    import daly_city_hall as H
    p0, p1 = plat()
    step = H.PIER_EVERY / 2
    first = H.PIER_AT - step * int((H.PIER_AT - p0 - 5.0) / step)
    return spaced(first, p1 - 4.0, step)


def island(st, M) -> None:
    """What stands on the island: screens, booths, boards, signs and benches."""
    import daly_city_fittings as F
    import daly_city_hall as H
    import daly_city_roof as R
    import daly_city_signs as Signs
    import station_kit as K
    import station_open as O
    right, left = ISLAND
    for k, s in enumerate(F.SCREENS):
        F.screen(st, M, f"screen_{k}", s, F.SCREEN_L)
    for k, s in enumerate(F.BOOTHS):
        F.booth(st, M, f"booth_{k}", s)
    posts = columns()
    for part, s in (("south", [x for x in posts if x < ROOF_S[0]][-1]), ("north", [x for x in posts if x > ROOF_S[1]][1])):  # [CABCAM] f0222 and f0225: one pair at each open end
        K.box(st, f"{part}_arm", (s + 0.9, s + 1.1), (right + 0.5, left - 0.5), ARM, M.frame)
        island_leds(st, M, f"{part}_led", s + 1.0, ARM[0])
        Signs.roof_end(st, M, f"{part}_exit", s + 1.0, 5.05, ARM[0], 1, -1 if part == "south" else 1)
        for side in (-1, 1):  # [PHOTO] August 2026: a blue plate on the column by the arm, toward each track
            Signs.elevator_plate(st, M, f"{part}_elevator_{side}", s, COLUMN_L + side * 0.25, side, sum(H.SHAFT[0]) / 2)
    for k, s in enumerate((-2466.0, -2504.0)):  # [CABCAM] f0223; [PHOTO] one more toward the south
        island_leds(st, M, f"roof_led_{k}", roof_beam(s), R.BEAM[0])
    name_boards(st, M, "island", COLUMN_L, (-1, 1), [w for w in H.WAYS.values() if w.l != H.BAY_L], H.SHAFT[0])
    for k, s in enumerate(open_spots()):
        F.cross_benches(st, M, f"island_bench_{k}", s, COLUMN_L - 1.35)
        F.hose_cabinet(st, M, f"island_cabinet_{k}", s + 8.4, COLUMN_L)  # [CABCAM] f0228
        O.bin_(st, M, f"island_bin_{k}", s + 6.6, COLUMN_L + 0.2)
    F.booth_map(st, M, "island_map", F.BOOTHS[0][1], F.BOOTH_L[0] + 0.52)
    F.map_case(st, M, "island_map_north", -2443.0 + 4.0, 7.3, 1)
    for k, s in enumerate((-2494.0, -2491.6, -2452.0, -2449.6)):  # [PHOTO] pairs; [GUESS] where
        F.advert(st, M, f"advert_{k}", s, (MIDDLE + WEST) / 2, k)


def island_leds(st, M, name: str, s: float, under: float) -> None:
    """[PHOTO] a red board over each edge of the island. 9 August 2026: PLATFORM 2 over the Richmond track, so 1 is the middle one's, as
    in BART's timetable (stops M90-1 to M90-3)."""
    import station_open as O
    right, left = ISLAND
    O.train_board(st, M, f"{name}_r", s, right + LED_IN, under, 2)
    O.train_board(st, M, f"{name}_l", s, left - LED_IN, under, 1)


def roof_beam(s: float) -> float:
    """The roofs' cross beam nearest to s: the boards there are clamped under one [PHOTO]."""
    import daly_city_roof as R
    first = ROOF_S[0] + 0.33
    every = (ROOF_S[1] - ROOF_S[0] - 0.65) / round((ROOF_S[1] - ROOF_S[0]) / R.EVERY)
    return first + every * round((s - first) / every)


def name_boards(st, M, name: str, l: float, sides: tuple[int, ...], ways: list, lift: tuple[float, float]) -> None:
    """Along the long beam at l: dark boards in the open, one a bay, and white ones under the roof, between its cross beams."""
    import daly_city_roof as R
    import daly_city_signs as Signs
    posts, (r0, r1) = columns(), ROOF_S
    for k, s in enumerate(x + 4.5 for x in posts):
        if s < r0 - 2.0 or r1 + 2.0 < s < plat()[1] - 6.0:
            Signs.dark(st, M, f"{name}_name_{k}", s, l, sides)
    for k, s in enumerate(x + 3.0 for x in posts[1::2]):
        if r0 + 2.0 < s < r1 - 2.0:
            s = Signs.between(s, r0 + 0.33, R.EVERY)
            if not lift[0] - 1.5 < s < lift[1] + 1.5:  # the elevator's shaft carries the beam there
                Signs.lit(st, M, f"{name}_lit_{k}", s, l, sides, sum(lift) / 2, [w.top for w in ways])


def open_spots() -> list[float]:
    """Where a row of benches starts in the open, clear of the columns."""
    posts = columns()
    out = [s + 1.6 for s in posts if s + 11.0 < ROOF_S[0] or s > ROOF_S[1]]
    return [s for s in out[::2] if s + 9.5 < plat()[1]]


def side_platform(st, M) -> None:
    """[WIKI] the west platform, where terminating trains empty: its low back wall with a rail on it, left open
    at the glass lean-tos and the elevator, and its signs."""
    import daly_city_fittings as F
    import daly_city_hall as H
    import daly_city_roof as R
    import daly_city_signs as Signs
    import station_kit as K
    import station_open as O
    a, b = gap()
    low = PLAT + 0.8  # [PHOTO] the wall, with a rail over it up to the code's height
    cuts = [a, *[x for part in sorted([*H.BAYS, H.TOWER[0]]) for x in part], b]
    for k in range(0, len(cuts), 2):
        s = (cuts[k], cuts[k + 1])
        K.sweep(st, f"parapet_west_{k}", [(SIDE[1], PLAT), (SIDE[1], low), (DECK_L, low), (DECK_L, DECK)], *s, M.parapet, (SIDE[0], 3.0), tile=(3.0, 1.0))
        _rail(st, M, f"rail_west_{k}", s, SIDE[1] + 0.12, low, (0.27,))
    for k, s in enumerate((-2550.0, -2395.0)):
        O.cabinet(st, M, f"side_cabinet_{k}", s, SIDE[1], 1)
    name_boards(st, M, "side", SIDE_COLUMN_L, (-1,), [w for w in H.WAYS.values() if w.l == H.BAY_L], H.TOWER[0])
    F.map_case(st, M, "side_map", -2503.0, H.BAY_WALL - 0.12, -1)
    for k, s in enumerate((-2466.0, -2504.0)):  # Nearer the edge than the island's, clear of the lamps along the long beam
        O.train_board(st, M, f"side_led_{k}_r", roof_beam(s), SIDE[0] + SIDE_LED_IN, R.BEAM[0], 3)
    for k, (s, reader) in enumerate(zip(GANTRY_S, (-1, 1))):  # Clear of the column by the first gantry
        Signs.roof_end(st, M, f"side_exit_{k}", s, SIDE[0] + 1.4, R.GANTRY[0] - GANTRY_GAP, 1, reader)


def build():
    import daly_city_hall as H
    import station_kit as K
    import station_open as O
    K.reset_datablocks(KEY, NAME)
    a, b = gap()
    st = K.Station(KEY, NAME, a, b, centerline=CENTERLINE)
    M = materials()
    deck(st, M)
    platforms(st, M)
    hall_materials = H.cut(st, M)  # before anything else stands where the openings go
    for k, l in enumerate(laid_tracks()):
        O.laid_track(st, M, f"track_{k}", l, (a, b), DECK, THIRD_RAIL[l])
    roofs(st, M)
    island(st, M)
    side_platform(st, M)
    H.elevators(st, M)
    H.hall(st, M, hall_materials)
    H.boards(st, M)
    H.street_side(st, M)
    H.footbridge(st, M)
    log(f"modelled {len(st.coll.objects)} objects; laid tracks at {laid_tracks()}")
    return st


def export(chunks: list) -> dict:
    return write_station(chunks, GLB_NAME, NAME, gap(), log, open_air=True, most_mb=20)


def run() -> None:
    import bpy
    import station_kit as K
    import station_open as O
    bpy.ops.wm.read_factory_settings(use_empty=True)
    st = build()
    a, b = gap()
    chunks = K.bake_chunks(st, O.chunks_of(a, b), ROOT / "data" / "stations" / KEY / "bake", bake=False, bend=True, merge=True)
    for l in (0.0, MIDDLE, WEST):
        O.check_clear(st, chunks, l)
    export(chunks)


def people() -> None:
    """data/stations/daly_city/people.json for the people on the island, platform 1."""
    import daly_city_fittings as F
    import daly_city_hall as H
    import station_open as O
    right, left = ISLAND
    wells = [w for w in H.WAYS.values() if w.l != H.BAY_L]
    obstacles = [(*H.hole(w), w.l[0] - 0.2, w.l[1] + 0.2) for w in wells] + [(*H.SHAFT[0], *H.SHAFT[1])]
    obstacles += [(*s, F.SCREEN_L - 1.1, F.SCREEN_L + 1.1) for s in F.SCREENS] + [(*s, *F.BOOTH_L) for s in F.BOOTHS]
    obstacles += [(s - 0.3, s + 0.3, COLUMN_L - 0.3, COLUMN_L + 0.3) for s in columns()]
    obstacles += [(s - 0.4, s + 8.8, COLUMN_L - 2.1, COLUMN_L + 0.5) for s in open_spots()]  # benches, bin, cabinet
    obstacles += [(s - 0.6, s + 0.6, l - 0.1, l + 0.1) for s, l in ((-2504.6, 5.2), (-2439.0, 7.3))]  # map cases
    exits = [(w.top, sum(w.l) / 2, -w.d, "down", w.kind) for w in wells]
    for w in wells:  # riders gather 2.5 m before the top step (sim/src/peopleFlow.js APPROACH_M): nothing may stand there
        l, (s0, s1) = sum(w.l) / 2, sorted((w.top - 3.2 * w.d, w.top - 0.4 * w.d))
        blocks = [o for o in obstacles if o[0] < s1 and o[1] > s0 and o[2] < l + 0.4 and o[3] > l - 0.4]
        assert not blocks, f"{w} is blocked by {blocks}"
    O.write_people(KEY, NAME, "island", "left", right, centre=(right + left) / 2, obstacles=obstacles, exits=exits)


def check() -> None:
    """Plain Python: the layout fits the platform and clears the tracks."""
    import daly_city_fittings as F
    import daly_city_hall as H
    import daly_city_roof as R
    import daly_city_signs as Signs
    import station_open as O
    H.self_check()
    F.self_check()
    Signs.check()
    p0, p1 = plat()
    assert p0 < ROOF_S[0] < ROOF_S[1] < p1
    assert all(ROOF_S[0] < H.hole(w)[0] < H.hole(w)[1] < ROOF_S[1] for w in H.WAYS.values())
    assert ISLAND[1] - ISLAND[0] > 7.0 and ROOF_ISLAND[1] < ROOF_SIDE[0] and R.BEAM[0] > 4.0
    assert (H.SOFFIT, H.BACK, H.SIDE_BACK) == (SOFFIT, DECK_L, SIDE[1]), "daly_city_hall repeats these"
    assert all(p0 < b0 < b1 < p1 for b0, b1 in bands())
    other = O.other_track_l(CENTERLINE, OTHER_LINE, (p0 + p1) / 2, laid=True)
    print(f"platform {p0:.1f} to {p1:.1f}; southbound Red laid at l {other:.2f}; station lays {laid_tracks()}; {len(bands())} brick bands; columns {[round(s, 1) for s in columns()]}")
    people()
    print("build_station_daly_city self-check passed")


if __name__ == "__main__":
    try:
        import bpy  # noqa: F401
    except ImportError:
        check()
    else:
        run()
