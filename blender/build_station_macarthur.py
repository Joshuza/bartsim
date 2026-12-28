"""MacArthur station, its two island platforms and four tracks as seen from the cab, built in Blender.

What it makes: both islands from 2 m before to 2 m past the platform, the tracks the station lays
itself, the canopies over the middle of the platforms with the weathering-steel wind screens beside
the outer tracks, exported as assets/sf/stations/red_macarthur.glb in chunks named
platforms_macarthur_sNNNNN_sNNNNN and registered in assets/sf/models.d/station_red_macarthur.json
(kind above_ground, route red). Lit by the simulator's sky and sun, as West Oakland
(build_station_west_oakland.py explains the chunk names).

How to run it, through the heavy slot like every Blender job:
  python3 blender/procedural_textures.py macarthur
  /usr/bin/time -l /Applications/Blender.app/Contents/MacOS/Blender --background \\
      --python blender/build_station_macarthur.py
  python3 blender/build_station_macarthur.py        # self-check, plain Python

Station frame: s along assets/sf/centerline_red.json, l metres left of the Richmond-bound track (track
1, the outer track on the east side), u metres above its top of rail.

Facts, and where they come from:
  [WIKI]    Wikipedia, "MacArthur station (BART)": two island platforms and four tracks, the only BART
            station with four platform tracks; tracks 1 and 2 are the outer pair (Orange and Red lines),
            3 and 4 the inner pair (Yellow line); in the median of SR 24 north of the I-580 interchange;
            architects Maher & Martens; opened 1972.
  [OSM]     OpenStreetMap (data/osm/stations/macarthur.json, fetched 2026-12-06), measured across the
            track: platform edges at 1.65 and 18.1 m; the other tracks at 12.3, 16.5 and 28.7 m; the two
            canopy roofs (building=roof) from s 25197.4 to 25291.0, over l 0 to 12.24 and 16.46 to 28.7.
            The ways down are in macarthur_hall.py, what stands on and over the platforms in
            macarthur_platform.py.
  [CABCAM]  BART's 2025 Cab Cam, Red Line from Millbrae to Richmond (yYVpPqd66FA), stopped at 335.5 s
            (data/stations/red_survey/macarthur): the canopy reaches over our track to its left rail;
            beyond it on the right, weathering-steel portal beams across the track every 8 m or so on
            posts by a low concrete wall, with a truss of diagonals and a chain-link fence between the
            posts; tan pylons with signs on the island; black LED boards and a "Richmond 1" board hung
            from the canopy; a ceiling of deep cream brown slats running along the track; a floor polished
            enough to mirror the daylight; cream tiled blocks with white map cases on their ends.
  [PHOTO]   Commons, Category:MacArthur station (BART): "Platforms 2 and 4 of MacArthur station (July
            2026)" and "MacArthur station, September 2017" (brown aggregate floor ruled in squares by red tile,
            three-arm light poles on the open ends, the name on dark boards on the poles), "MacArthur station from flyover ramp
            (3), May 2019" (dark roofs with the steel screens at their outer sides, stairs at the
            platform ends), "MacArthur BART Station platform" (dark brown steel columns with X
            bracing, cream tiled blocks on a red tile foot, the stair's cream wall with a blue cap, long
            lamps across the slats, the slats' depth).
  [SRC]     station_open.py: ADA 705, the 42 in guard, BART's 1.66 m edge and 1.07 m platform.
  [LIDAR]   USGS 3DEP point cloud of 2017 to 2018 (public domain), heights over the rail in the station's
            frame: 14 beams 7.1 m apart over both roofs from l -3.5 to 30.3, their tops 5.8 to 6.2 m up; the
            roofs themselves 4.9 m and flat, hung from the beams: no column stands on either island; three-armed lamp poles 10.7 m apart, heads at 7.8 m.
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
NAME, KEY, GLB_NAME = "MacArthur", "macarthur", "red_macarthur"
TEX = ROOT / "data" / "stations" / KEY / "tex_proc"

EDGE, PLAT = 1.66, 1.07  # [SRC]
TRACKS = (0.0, 12.3, 16.5, 28.86)  # [OSM] tracks 1, 3, 4 and 2 (track 2 as centerline_red_other.json lays it)
ISLANDS = ((0.0, 12.3), (16.5, 28.86))  # [OSM] the tracks each island stands between
FLOOR_HALF = 12.3 / 2 - EDGE - 0.15 - 24 * 0.0254  # the floor from the strip to the island's middle (proc_macarthur.HALF)
CANOPY = (25197.4, 25291.0)  # [OSM]
SEALED = (0.18, 1.7)  # [PHOTO] the floor under the canopy shines like varnish: roughness and index of refraction, set by eye
CEILING, FASCIA = 4.5, 0.5  # [LIDAR] the roofs' tops at 4.8 to 5.2 m over the rail, [ASSUMED] their depth
SLAT_EVERY, SLAT_W, SLAT_DEEP = 0.25, 0.10, 0.20  # [PHOTO] the ceiling's slats, [ASSUMED] sizes
BLOCKS = (25199.4, 25285.6)  # [PHOTO, August 2019] the south one just inside the canopy's edge, [CABCAM 332.3 s] the north one 9.2 m ahead of the camera, by the beams' posts
LED_PAIRS = (25146.0, 25179.0)  # [CABCAM southbound] posts with two red boards on the open platform; [GUESS] how far along
AD_BAYS = (4, 6, 8, 10)  # [CABCAM] red 329 to 331.5 s: posters on the east wall up to the bay before the 2025 stop, none beside it or ahead of it; [GUESS] which of the southern bays
WAYS_DOWN = ((25208.4, -1), (25236.5, -1), (25254.1, 1), (25278.9, 1))  # the board at the head of each way down, and the side its reader comes from
PLATFORM_BOARDS = (25228.0, 25273.0)  # [CABCAM] the black "Richmond 1" boards, 4 m clear of any red board
PORTAL_EVERY, PORTAL_U, PORTAL_W = 7.13, (5.05, 6.0), (-3.6, 31.5)  # [LIDAR] 14 beams right across both islands: spacing, [ASSUMED] depth under the 6.0 m top, ends
SCREEN_L = -3.4  # [LIDAR] the low wall, [CABCAM] the screen's posts on the low wall right of track 1 (mirrored left of track 2)
SHOULDER_U = 0.1  # [CABCAM southbound, red_south f0221] the flat concrete between track 2 and its fence beyond the canopy
SIGN_POSTS = (25121.0, 25168.0, 25293.6, 25303.7, 25315.0)  # [CABCAM southbound] the middles of the white name plates on two posts by track 2's fence; the last three [PHOTO] February 2026, by their size in the frame
WALL_U, FENCE_U, SCREEN_U = 1.0, 3.0, PORTAL_U[1]  # [CABCAM] low wall, fence and screen tops, [ASSUMED] sizes
POLES = (*(25111.3 + 10.67 * k for k in range(8)), 25303.2, 25313.8)  # [LIDAR] the arm poles
BINS = (25122.6, 25154.6, 25191.4, 25234.4, 25283.3, 25303.9)  # [CABCAM] one before the north block's inner face, [PHOTO] 2018 and 2019 one behind a lamp pole, by a round seat; [GUESS] which poles
BIN_OFF = (0.1, 0.1, -0.9, -0.5, -0.4, 0.1)  # [GUESS] metres left of the island's middle; [CABCAM 332.3 s] the fifth before the north block's map
CABINET, CABINET_OFF = 25134.0, 0.4  # [PHOTO] July 2023: just beyond a lamp pole near the south end
DECK = -0.45  # the trackway floor between and beside the tracks, just under the track model's slab (-0.42)


def plat() -> tuple[float, float]:
    return platform_ends(CENTERLINE, NAME)


def gap() -> tuple[float, float]:
    p0, p1 = plat()
    return p0 - 2.0, p1 + 2.0


def laid_tracks() -> list[float]:
    """The tracks this station lays: all but ours and the one the southbound Red line's model lays."""
    p0, p1 = plat()
    import station_open as O
    other = O.other_track_l(CENTERLINE, OTHER_LINE, (p0 + p1) / 2)
    return [l for l in TRACKS[1:] if abs(l - other) > 0.5]


def log(*a: object) -> None:
    print("[macarthur]", *a, flush=True)


# ================================================================ Blender

def materials():
    import station_kit as K
    import station_open as O
    m = K.material
    # [PHOTO] 2018 to 2026 (data/stations/macarthur/refs_1218/pairs.jpg): the trusses and girders are dark brown, nearly black. The Cab Cam's
    # (120, 78, 64) in the sun came out orange at the albedo it was given; this one keeps a little of its red.
    rust = (0.06, 0.042, 0.032)
    concrete = m("ma_concrete", (1, 1, 1), 0.9, tex=TEX / "concrete.jpg")
    return SimpleNamespace(
        floor=m("ma_floor", (1, 1, 1), 0.35, tex=TEX / "floor.jpg"),
        # platform_slab's other floor: the same picture under the varnish, which is olive tan in the photos of March 2005, 2025 and February 2026
        brick=m("ma_floor_glossy", (1.0, 0.88, 0.58), SEALED[0], tex=TEX / "floor.jpg", ior=SEALED[1], tint=True),
        coping=m("ma_coping", (1, 1, 1), 0.7, tex=TEX / "coping.jpg"),
        yellow=m("ma_tactile", (1, 1, 1), 0.7, tex=TEX / "tactile.jpg"),
        edge=m("ma_edge", (1, 1, 1), 0.85, tex=TEX / "edge.jpg"),
        fascia=concrete, parapet=concrete,  # one material, one draw call
        deck=m("ma_deck", (0.10, 0.095, 0.085), 0.95),  # build_track.py's trackway concrete in the open, about
        ceiling=m("ma_ceiling", (1, 1, 1), 0.8, tex=TEX / "ceiling.jpg"),
        fascia_paint=m("ma_fascia", (0.025, 0.022, 0.02), 0.6),  # [CABCAM] near-black brown
        roof=m("ma_roof", (0.06, 0.05, 0.045), 0.7),
        slat=m("ma_slat", (0.37, 0.295, 0.175), 0.7),  # [PHOTO] ochre cream by lamp light (January 2019) and by day (February 2026)
        blue=m("ma_blue", (0.03, 0.085, 0.30), 0.5),  # [CABCAM] the doors, the panels and the stair walls' cap
        cream=m("ma_cream", (0.52, 0.46, 0.33), 0.5),  # [PHOTO] the waiting rooms' frames
        green=m("ma_green", (0.01, 0.30, 0.12), 0.5, emit=0.7),  # [CABCAM] the exit signs
        window=m("ma_window", (0.02, 0.03, 0.04), 0.35),
        roofing=m("ma_roofing", (1, 1, 1), 0.9, tex=TEX / "roofing.jpg"),
        posters=m("ma_posters", (1, 1, 1), 0.4, tex=TEX / "posters.jpg"),
        foot=m("ma_foot", (0.22, 0.07, 0.05), 0.6),  # [PHOTO] the red tile foot
        column=m("ma_column", (0.055, 0.032, 0.026), 0.5),  # [PHOTO] dark brown steel
        beam=m("ma_beam", (0.035, 0.03, 0.028), 0.6),
        rust=m("ma_weathering", rust, 0.75),
        stucco=m("ma_stucco", (1, 1, 1), 0.35, tex=TEX / "stucco.jpg"),  # [PHOTO] small white glazed tiles (proc_macarthur.wall_tiles)
        hall_floor=m("ma_hall_floor", (1, 1, 1), 0.45, tex=TEX / "hall_floor.jpg"),  # [PHOTO] July 2026: red-brown quarry tiles with a dull shine
        # [PHOTO] March 2005 and February 2026: the end blocks' tiles are cream, the stairs' white; the same picture under another colour.
        # Paler than the paint reads in the sun: the platform lamps draw the yellow out of it
        tan=m("ma_tan", (0.90, 0.74, 0.62), 0.35, tex=TEX / "stucco.jpg", tint=True),
        blue_tile=m("ma_blue_tile", (0.05, 0.13, 0.62), 0.3, tex=TEX / "stucco.jpg", tint=True),  # [PHOTO] 2025: the top of the stairs' walls
        navy=m("ma_navy", (0.026, 0.040, 0.13), 0.5),  # [PHOTO] July 2026: the blocks' and the houses' doors
        house=m("ma_house", (0.44, 0.405, 0.335), 0.85),  # [CABCAM] 2KqdAlQvj1A 4:50, A0pzxLuFbIs 5:16: smooth cream, nearly the grey of the concrete
        slats=m("ma_slats", (0.55, 0.54, 0.50), 0.5),  # [PHOTO] 2009, 2019: the seats
        pad=m("ma_pad", (0.17, 0.19, 0.21), 0.85), pad_ink=m("ma_pad_ink", (0.72, 0.72, 0.70), 0.85),  # [PHOTO] July 2023
        pipe=m("ma_pipe", (0.52, 0.51, 0.47), 0.6),  # [PHOTO] July 2023, 2026
        gate=m("ma_gate", (0.20, 0.21, 0.22), 0.6), exit_red=m("ma_exit_red", (0.42, 0.01, 0.02), 0.5),  # [PHOTO] February 2026
        beam_pale=m("ma_beam_pale", (0.62, 0.62, 0.60), 0.5), leaf=m("ma_leaf", (0.40, 0.41, 0.42), 0.35, 0.8),
        fence=O.chain_link(),
        pole=m("ma_pole", (0.40, 0.41, 0.42), 0.4, 0.6),
        glass=m("ma_glass", (0.05, 0.068, 0.075), 0.08, alpha=0.3, double=True),
        mullion=m("ma_mullion", (0.03, 0.03, 0.03), 0.5),
        lamp=m("ma_lamp", (1.0, 0.97, 0.90), 0.5, emit=2.0),
        sign=m("ma_sign", (0.90, 0.91, 0.92), 0.5, emit=0.2),
        ink=m("ma_ink", (0.02, 0.02, 0.03), 0.95),  # [CABCAM] near black; a bluer ink shone blue in the sun
        sign_dark=m("ma_sign_dark", (0.02, 0.02, 0.025), 0.5),
        ink_light=m("ma_ink_light", (0.90, 0.90, 0.88), 0.5, emit=0.3),
        led=m("ma_led", (1.0, 0.08, 0.03), 0.5, emit=2.0),
        trim=m("ma_trim", (0.03, 0.03, 0.03), 0.5),
        steel=m("ma_steel", (0.55, 0.56, 0.57), 0.35, 0.8),
        handrail=m("ma_handrail", (0.50, 0.51, 0.52), 0.35, 0.8),
        stair=m("ma_stair", (0.25, 0.24, 0.22), 0.8),
        dark=m("ma_dark", (0.02, 0.02, 0.02), 0.95),
        bench=m("ma_bench", (0.35, 0.34, 0.32), 0.7),
        rail=m("ma_rail", (0.20, 0.12, 0.08), 0.85),  # build_west_oakland rail
        cover=m("ma_cover", (0.55, 0.52, 0.45), 0.8),  # the third rail's cover board [ASSUMED] colour
    )


def island(st, M, k: int, left: float, right: float, northbound: bool) -> None:
    """One island between tracks at l = right (the lower) and left, both halves."""
    import macarthur_ends as E
    import station_details as D
    import macarthur_platform as F2
    import station_open as O
    p0, p1 = plat()
    mid = (left + right) / 2
    tile = (2 * FLOOR_HALF, FLOOR_HALF)
    O.platform_slab(st, M, f"i{k}_r", (p0, p1), right + EDGE, mid, DECK, None, stop=p1, reverse=not northbound, floor_tile=tile, bands=[CANOPY], band_tile=tile, door_tiles=False)
    O.platform_slab(st, M, f"i{k}_l", (p0, p1), left - EDGE, mid, DECK, None, stop=p1, reverse=not northbound, floor_tile=tile, bands=[CANOPY], band_tile=tile, door_tiles=False)
    doors, _ = D.door_marks(p1, p0, p1)
    doors = doors if northbound else sorted(p0 + p1 - x for x in doors)
    for side, inner, inward in (("r", right + EDGE + O.COPING_W + O.STRIP_W, 1), ("l", left - EDGE - O.COPING_W - O.STRIP_W, -1)):
        E.pads(st, M, f"i{k}_pad_{side}", doors, inner, inward)
    E.exit_board(st, M, f"i{k}_exit_board", p1 - 0.1, mid - 2.0)
    for end, d in ((p0, -1), (p1, 1)):
        E.end_wall(st, M, f"i{k}_end_wall_{d}", end, d, (right + EDGE + 0.2, left - EDGE - 0.2), mid, 1 if k == 0 else -1)
        F2.end_steps(st, M, f"i{k}_end_{d}", mid, end, d, 1 if k == 0 else -1)
    F2.service_house(st, M, f"i{k}_house", mid)
    canopy(st, M, k, left, right)
    open_ends(st, M, k, mid)


def canopy(st, M, k: int, left: float, right: float) -> None:
    """The roof over an island with its slats, lamps and hanging signs, and the steel on top of it."""
    import macarthur_hall as H
    import macarthur_platform as F2
    import macarthur_signs as Signs
    import station_kit as K
    import station_open as O
    (c0, c1), mid = CANOPY, (left + right) / 2
    # the roof reaches the tracks' centres [OSM]; it hangs from the portal beams, with no columns [LIDAR][CABCAM]
    O.canopy(st, M, f"i{k}_canopy", (c0, c1), right, left, CEILING, F2.ROOF_TOP - CEILING, [], mid, 0.30, PORTAL_EVERY)
    F2.roof_steel(st, M, f"i{k}_roof", (c0, c1), right, left, ((25200.3, 25203.2), (25240.5, H.LIFT_S[1])))
    for j, s in enumerate(BLOCKS):
        F2.end_block(st, M, f"i{k}_block_{j}", s, mid, (-1, 1)[j], CEILING, 1 if k == 0 else -1)
    n = round((c1 - c0) / 8.0)
    for j in range(n):  # the slats, in pieces so they follow the curve
        x0, x1 = c0 + (c1 - c0) * j / n, c0 + (c1 - c0) * (j + 1) / n
        slat = K.box(st, f"i{k}_slat_{j}", (x0, x1), (right + 0.15, right + 0.15 + SLAT_W), (CEILING - SLAT_DEEP, CEILING), M.slat, (2.0, 1.0), drop="z+ x- x+")
        K.array(slat, int((left - right - 0.3) / SLAT_EVERY), SLAT_EVERY, axis=1)
    cross = K.box(st, f"i{k}_cross", (c0 + 1.38, c0 + 1.43), (right + 0.15, left - 0.15), (CEILING - SLAT_DEEP - 0.05, CEILING - SLAT_DEEP), M.slat, drop="z+")
    K.array(cross, int((c1 - c0 - 1.5) / PORTAL_EVERY) + 1, PORTAL_EVERY)  # [PHOTO] 2018, 2025, 2026: a thin bar across under the slats at each bay
    for j, l in enumerate((right + EDGE + 0.9, mid - 1.6, mid + 1.6, left - EDGE - 0.9)):  # [CABCAM yellow, 318 s] four lines of lamps
        lamp = K.box(st, f"i{k}_lamp_{j}", (c0 + 2.0, c0 + 4.4), (l - 0.1, l + 0.1), (CEILING - SLAT_DEEP - 0.09, CEILING - SLAT_DEEP), M.lamp, crisp=True, drop="z+")
        K.array(lamp, int((c1 - c0 - 4.4) / (PORTAL_EVERY / 2)) + 1, PORTAL_EVERY / 2)
    # signs [CABCAM]: LED boards and the platform's destination board hung across each half
    for j, s in enumerate((c0 + 14.0, c1 - 14.0)):
        for side, at, across in ((1, s, (mid + 2.3, left - EDGE - 0.6)), (-1, s + 6.0, (right + EDGE + 0.6, mid - 2.3))):
            O.led_board(st, M, f"i{k}_led_{j}{'_r' if side < 0 else ''}", at, across, CEILING - 0.9, CEILING)
            Signs.red_label(st, M, f"i{k}_led_{j}_{side}", k, side, at, across, CEILING - 0.9)
    rods = CEILING - SLAT_DEEP - 0.005  # the boards' rods end just under the slats, not through one of them
    for j, s in enumerate(PLATFORM_BOARDS):
        for side, l in ((-1, (right + EDGE + mid - 1.2) / 2), (1, (mid + 1.2 + left - EDGE) / 2)):
            Signs.platform_board(st, M, f"i{k}_dest_{j}_{side}", k, side, s, l, CEILING, rods)
    for j, (s, reader) in enumerate(WAYS_DOWN):
        Signs.way_down(st, M, f"i{k}_exit_{j}", k, s, mid, CEILING, reader, escalator=j in (0, 3), rods=rods)
    for j, (s, facing) in enumerate(zip(H.LIFT_S, (-1, 1))):
        Signs.elevator(st, M, f"i{k}_elevator_{j}", k, s, mid, PLAT, facing)
        Signs.over_stair(st, M, f"i{k}_name_{j}", s, mid, CEILING, -facing)
    Signs.block_boards(st, M, f"i{k}_lift_name", sum(H.LIFT_S) / 2, mid, H.LIFT_HALF, PLAT, True)
    for j, s in enumerate(BLOCKS):
        Signs.block_boards(st, M, f"i{k}_block_name_{j}", s, mid, F2.BLOCK_HALF[1], PLAT, False)
    for j, s in enumerate(F2.rooms()):
        F2.waiting_room(st, M, f"i{k}_room_{j}", s, mid, 3 * k + 2 * j)
    for j, (s, off) in enumerate(zip(BINS, BIN_OFF)):
        F2.stone_bin(st, M, f"i{k}_bin_{j}", s, mid + off)


def open_ends(st, M, k: int, mid: float) -> None:
    """[PHOTO] the open platform on both sides of the canopy: three-armed poles with the name on them, a cabinet, red boards.
    The round seats are the dressing's (pipeline/dressing_mix.py BENCHES), one shape for all stations."""
    import macarthur_ends as E
    import macarthur_signs as Signs
    for j, s in enumerate(POLES):
        arm_pole(st, M, f"i{k}_pole_{j}", s, mid)
        Signs.pole_boards(st, M, f"i{k}_pole_name_{j}", s, mid, PLAT, 1 if s < CANOPY[0] else -1)
    E.cabinet(st, M, f"i{k}_cabinet", CABINET, mid + CABINET_OFF)
    for j, s in enumerate(LED_PAIRS):
        E.led_pair(st, M, f"i{k}_red_{j}", s, mid)


def portals_s() -> list[float]:
    return [CANOPY[0] + 1.0 + PORTAL_EVERY * k for k in range(14)]


def people() -> None:
    """data/stations/macarthur/people.json for the people on the Red Line's island, tracks 1 and 3."""
    import macarthur_hall as H
    import macarthur_platform as F2
    import station_open as O
    mid = sum(ISLANDS[0]) / 2
    wall, (h, w) = H.STAIR_HALF + H.WALL_THICK, F2.BLOCK_HALF
    obstacles = [(w0, w1, mid - wall, mid + wall) for w0, w1 in H.wells()]
    obstacles += [(*sorted((top, top - d * H.HEAD)), mid - wall, mid + wall) for top, d in H.ESCALATORS]
    obstacles += [(*H.LIFT_S, mid - H.LIFT_HALF, mid + H.LIFT_HALF), (25315.3, 25319.0, mid - 1.4, mid + 1.4)]
    obstacles += [(s - h, s + h, mid - w, mid + w) for s in BLOCKS] + [(a, b, mid - 1.55, mid + 1.55) for a, b in F2.rooms()]
    obstacles += [(s - 0.3, s + 0.3, mid + off - 0.3, mid + off + 0.3) for s, off in zip(BINS, BIN_OFF)] + [(s - 0.2, s + 0.2, mid - 0.55, mid + 0.55) for s in LED_PAIRS]
    obstacles += [(s - 0.3, s + 0.3, mid - 0.3, mid + 0.3) for s in POLES]
    obstacles.append((CABINET - 0.3, CABINET + 0.3, mid + CABINET_OFF - 0.3, mid + CABINET_OFF + 0.3))
    exits = [(top, mid, -d, "down", "escalator") for top, d in H.ESCALATORS] + [(top, mid, -d, "down", "stair") for top, d in H.STAIRS]
    O.write_people(KEY, NAME, "island", "left", ISLANDS[0][0] + EDGE, centre=mid, obstacles=obstacles, exits=exits)


def arm_pole(st, M, name: str, s: float, l: float) -> None:
    """[PHOTO] a grey pole on a square foot with three curved arms round it, each with a lamp head."""
    import math
    from mathutils import Matrix
    import station_kit as K
    top = PLAT + 6.6  # [LIDAR] the heads 7.8 m over the rail
    K.box(st, f"{name}_foot", (s - 0.22, s + 0.22), (l - 0.22, l + 0.22), (PLAT, PLAT + 0.18), M.fascia, drop="z-")
    K.cylinder(st, f"{name}_post", s, l, (PLAT + 0.18, top), 0.10, M.pole, 10, caps=True)
    for k, turn in enumerate((90.0, 210.0, 330.0)):
        ds, dl = math.cos(math.radians(turn)), math.sin(math.radians(turn))
        at = lambda out, u: (st.x(s + ds * out), l + dl * out, u)  # noqa: E731
        K.pipe(st, f"{name}_arm_{k}", [at(0.0, top - 0.5), at(0.5, top - 0.15), at(1.1, top + 0.12), at(1.7, top + 0.2)], 0.045, M.pole)
        # [PHOTO] July 2026: a long flat head like a street lamp's, its glass underneath
        head = K.lathe(st, f"{name}_head_{k}", [(0.10, 0.0), (0.15, 0.03), (0.13, 0.12), (0.0, 0.17)], s + ds * 1.95, l + dl * 1.95, top + 0.12, M.pole, 8)
        lens = K.box(st, f"{name}_lens_{k}", (-0.10, 0.10), (-0.08, 0.08), (-0.03, 0.01), M.lamp, crisp=True, drop="z+")
        lens.data.transform(Matrix.Translation((-st.x(0.0), 0.0, 0.0)))
        lens.location = head.location
        for part in (head, lens):
            part.rotation_euler, part.scale = (0.0, 0.0, math.radians(turn)), (2.0, 1.0, 1.0)


def screen(st, M, name: str, l: float, sgn: int, shoulder: bool) -> None:
    """The low wall, chain-link fence and steel frame beside an outer track (l the posts' line, sgn -1 on
    track 1's right, +1 on track 2's left). shoulder: beyond the canopy the wall gives way to flat concrete
    with the fence standing on it."""
    import station_kit as K
    import station_open as O
    a, b = gap()
    c0, c1 = CANOPY[0] - 1.0, CANOPY[1] + 1.0
    face, fence, side = l - sgn * 0.1, l + sgn * 0.22, (l - sgn * 3.0, 2.0)  # the mesh passes behind the frame's posts
    for j, (s0, s1) in enumerate(((a, c0), (c0, c1), (c1, b))):
        flat = shoulder and j != 1
        top, near = (SHOULDER_U, l - sgn * 1.35) if flat else (WALL_U, face)
        K.sweep(st, f"{name}_wall_{j}", [(near, DECK), (near, top), (l + sgn * 0.3, top), (l + sgn * 0.3, DECK - 1.0)], s0, s1, M.parapet, side, tile=(3.0, 1.5))
        K.sweep(st, f"{name}_fence_{j}", [(fence, top), (fence, FENCE_U - (0.9 if flat else 0.0))], s0, s1, M.fence, side, tile=(O.MESH_TILE, O.MESH_TILE), crisp=True)
        if j == 1:
            continue  # under the canopy the frame's own posts hold the mesh
        for i, s in enumerate(spaced(s0 + 1.5, s1, 3.0)):  # fence posts [ASSUMED] 3 m
            K.cylinder(st, f"{name}_fence_post_{j}_{i}", s, fence, (top, FENCE_U - (0.9 if flat else 0.0)), 0.03, M.steel, 6)
    if shoulder:  # the wall's two ends, where it drops to the shoulder
        for j, s in enumerate((c0, c1)):
            K.box(st, f"{name}_wall_end_{j}", (s - 0.05, s + 0.05), tuple(sorted((face, l + sgn * 0.3))), (SHOULDER_U, WALL_U), M.parapet, (3.0, 1.5), drop="z-")
    frame_line(st, M, name, l, WALL_U)


def post_signs(st, M, l: float) -> None:
    """[CABCAM southbound] the white name sign on two grey posts beside track 2, read from the train."""
    import macarthur_signs as Signs
    for j, s in enumerate(SIGN_POSTS):
        Signs.fence_plate(st, M, f"post_sign_{j}", s, l, SHOULDER_U, 3.15, -1)


def frame_line(st, M, name: str, l: float, foot: float, half: float = 0.18) -> None:
    """[CABCAM][PHOTO] a row of brown steel posts along l standing on u foot, one under each portal beam. [PHOTO] 2009, 2018, 2019 and
    2026: between each two posts a middle hanger and four long diagonals that cross on either side of it, with a chord above
    and one below. half: half a post's width across the track."""
    import station_kit as K
    posts = portals_s()
    for j, s in enumerate(posts):
        K.box(st, f"{name}_post_{j}", (s - 0.18, s + 0.18), (l - half, l + half), (foot, PORTAL_U[0]), M.rust, (1.0, 1.0), drop="z- z+")
        if j + 1 < len(posts):
            m, e, low = s + PORTAL_EVERY / 2, posts[j + 1], max(foot, PLAT)
            top = PORTAL_U[0] - 0.2
            for d, (d0, d1, deep) in enumerate((((s, low), (m, top), 0.16), ((m, top), (e, low), 0.16), ((s, top), (m, low), 0.12), ((m, low), (e, top), 0.12))):
                bar(st, M, f"{name}_brace_{j}_{d}", d0, d1, l, deep=deep)  # the two that cross differ in depth, so their faces never share a plane
            K.box(st, f"{name}_hanger_{j}", (m - 0.06, m + 0.06), (l - 0.06, l + 0.06), (low, PORTAL_U[0]), M.rust, (1.0, 1.0), drop="z-")
    for part, u, deep in (("chord", (PORTAL_U[0] - 0.25, PORTAL_U[0]), 0.10), ("chord_low", (max(foot, PLAT) - 0.02, max(foot, PLAT) + 0.16), 0.09)):
        K.long_box(st, f"{name}_{part}", (posts[0], posts[-1]), (l - deep, l + deep), u, M.rust, (2.0, 1.0))


def bar(st, M, name: str, p0: tuple[float, float], p1: tuple[float, float], l: float, wide: float = 0.2, deep: float = 0.16) -> None:
    """[CABCAM] a flat steel member of the truss from (s, u) p0 to p1 in the plane at l."""
    import math
    import station_kit as K
    run, rise = p1[0] - p0[0], p1[1] - p0[1]
    size = math.hypot(run, rise)
    ds, du = -rise / size * wide / 2, run / size * wide / 2
    outline = [(p0[0] + ds, p0[1] + du), (p1[0] + ds, p1[1] + du), (p1[0] - ds, p1[1] - du), (p0[0] - ds, p0[1] - du)]
    K.cross_prism(st, name, outline, (l - deep / 2, l + deep / 2), M.rust)


def portals(st, M) -> None:
    """[LIDAR][PHOTO] the deep brown beams that cross both islands and all four tracks over the roofs, the row of
    posts and diagonals between tracks 3 and 4, the tower over it and the posters along it and the east wall."""
    import macarthur_platform as F2
    posts, middle = portals_s(), sum(TRACKS[1:3]) / 2
    F2.i_beams(st, M, posts[0], len(posts), PORTAL_EVERY, PORTAL_W, PORTAL_U)
    frame_line(st, M, "mid_frame", middle, DECK, half=0.12)  # clear of the pipe beside it
    F2.tower(st, M)
    bays = [posts[k] for k in AD_BAYS]
    F2.ad_boards(st, M, "ads_middle", bays, middle, (-1, 1), (0.35, 2.15), 0, half=0.10)  # holds the 0.16 m braces of bar() inside it
    F2.ad_boards(st, M, "ads_east", bays, SCREEN_L + 0.12, (1,), (WALL_U + 0.15, WALL_U + 1.95), 4)


def few_paints() -> None:
    """Plain paints that differ only in colour share one draw call (station_baking.merge_plain_materials). Four finishes are enough
    here: metal, satin, matt and ink, so every plain part falls into one of them."""
    import bpy
    import station_kit as K
    for mat in bpy.data.materials:
        if not mat.use_nodes or not mat.name.startswith("stn_"):
            continue
        b = K.principled(mat)
        rough, metal = b.inputs["Roughness"], b.inputs["Metallic"]
        if b.inputs["Base Color"].links or b.inputs["Alpha"].default_value < 1.0 or b.inputs["Emission Strength"].default_value > 0:
            continue
        if metal.default_value >= 0.4:
            rough.default_value, metal.default_value = 0.4, 0.7
        else:
            rough.default_value = 0.5 if rough.default_value <= 0.62 else 0.8 if rough.default_value < 0.93 else 0.95


def build():
    import macarthur_ends as E
    import macarthur_hall as H
    import station_kit as K
    import station_open as O
    K.reset_datablocks(KEY, NAME)
    a, b = gap()
    st = K.Station(KEY, NAME, a, b, centerline=CENTERLINE)
    M = materials()
    K.sweep(st, "deck", [(TRACKS[-1] + 2.2, DECK), (SCREEN_L, DECK)], a, b, M.deck, (6.0, 3.0), tile=(3.0, 3.0))
    for k, l in enumerate(laid_tracks()):
        O.laid_track(st, M, f"track_{k}", l, (a, b), DECK, 1 if l in (12.3, 28.86) else -1)
    for k, (right, left) in enumerate(ISLANDS):
        island(st, M, k, left, right, northbound=k == 0)
    screen(st, M, "screen_east", SCREEN_L, -1, shoulder=False)
    screen(st, M, "screen_west", TRACKS[-1] + 3.4, 1, shoulder=True)
    post_signs(st, M, TRACKS[-1] + 2.5)
    portals(st, M)
    E.pipe(st, M, (a, b))
    E.old_mark(st, M, plat()[0] - 1.0, 9.7)
    H.concourse(st, M, tuple(sum(i) / 2 for i in ISLANDS))
    few_paints()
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
    O.check_clear(st, chunks, 0.0)
    export(chunks)


def check() -> None:
    """Plain Python: the layout fits the platform and clears the tracks."""
    import macarthur_hall as H
    import macarthur_platform as F2
    import station_open as O
    H.self_check()
    p0, p1 = plat()
    assert p0 < CANOPY[0] < CANOPY[1] < p1 and all(CANOPY[0] < w0 < w1 < CANOPY[1] for w0, w1 in H.wells())
    assert all(b - a > 5.0 for a, b in F2.rooms()), F2.rooms()
    assert CEILING > 4.0 and abs(SCREEN_L) - 0.15 > 1.62
    for right, left in ISLANDS:
        assert abs((left - right) / 2 - EDGE - 0.15 - 24 * 0.0254 - FLOOR_HALF) < 0.1  # proc_macarthur.HALF fits both
    print(f"platform {p0:.1f} to {p1:.1f}; southbound Red laid at l {O.other_track_l(CENTERLINE, OTHER_LINE, (p0 + p1) / 2):.2f}; station lays {laid_tracks()}")
    people()
    print("build_station_macarthur self-check passed")


if __name__ == "__main__":
    try:
        import bpy  # noqa: F401
    except ImportError:
        check()
    else:
        run()
