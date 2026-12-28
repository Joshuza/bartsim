"""Colma station, the island and the unused side platform in the open cut as seen from the cab, built
in Blender.

What it makes: the trackway floor from 2 m before the platform to the foot of the road at its north
end, the island between our track and the southbound one, the side platform beyond the west track with
the cut's west wall behind it; the concrete roofs, which start at each end as a low flat slab, fold up
into a plate 10 m over the rail and meet a coffered gable over the tracks; the fare mezzanine under
them with its glass guards, fitted out by blender/colma_hall.py (gates, booths, machines, lifts), and the stairs and escalators up to it; the salmon columns, the twin-head lamp
posts and the beam between them that carries the name signs; the stair up to the road at the north
end; the fluted east wall beside our track; and the west track the station lays itself. Exported as
assets/sf/stations/red_colma.glb in chunks named platforms_colma_sNNNNN_sNNNNN and registered in
assets/sf/models.d/station_red_colma.json (kind above_ground, route red): lit by the simulator's sky
and sun, as West Oakland (build_station_west_oakland.py explains the chunk names).

How to run it, through the heavy slot like every Blender job:
  python3 blender/procedural_textures.py colma
  /usr/bin/time -l /Applications/Blender.app/Contents/MacOS/Blender --background \\
      --python blender/build_station_colma.py
  python3 blender/build_station_colma.py        # self-check, plain Python

Station frame: s along assets/sf/centerline_red.json, l metres left of the Richmond-bound track (the
east track), u metres above its top of rail.

Facts, and where they come from:
  [WIKI]    Wikipedia, "Colma station": in an open cut; three tracks, an island platform between the
            two eastern tracks and a side platform on the western one; only the eastern two carry
            passengers.
  [OSM]     OpenStreetMap (data/osm/stations/colma.json, fetched 2026-12-06), measured across the
            track: platform 1 along l 1.9, platform 2 along l 9.2 and platform 3 along l 16.8; the
            west track 15.2 m left of ours; the fare mezzanine (layer 1) from s -4996.5 to -4966.0;
            the canopy over the platforms' covered=yes stretch (COVER).
  [LIDAR]   USGS 3DEP (data/open_air/red_south), heights over our rail: both roofs (island l 1 to 10, side
            platform l 15.5 to 25) 5.3 from s -5098 to -5085, climbing to 10.0 by -5076 and the same again
            from -4990 down to -4981 and on to -4968; the gable over l 5 to 20 from s -5068 to -4998, 11.6
            at its eaves and 13.2 at its ridge, 1.4 higher from -5045 to -5021, where a wing also reaches
            over our track to l -7; lamp posts at s -5139, -5131, -5120, -5110, -5102, -4966.5, -4958.5,
            -4948 and -4937.5, about 9.5 high; the beam between them at 4.2; the stair from the platform
            at s -4936 up to the road, 9.0, at -4920; the east wall's face at l -2.4, its top climbing from
            2 at s -5122 to 9 at -4930 (pipeline/open_air_walls.py).
  [CABCAM]  BART's 2025 Cab Cam, Red Line from Millbrae to Richmond (yYVpPqd66FA), 91 to 94 s
            (data/stations/red_survey/colma): under the canopy a white ceiling with lamp lines and
            salmon round columns on the island; north of it a grey floor, a pale yellow strip, tall
            poles with two square lamp heads on the island's middle, concrete benches, and a wall
            behind the side platform; the fluted east wall right of our track.
  [PHOTO]   Commons, Category:Colma station: "Colma station facing north, March 2018", "Southbound
            train at Colma station, March 2018", "Platforms and fare mezzanine at Colma station, March
            2018" (the stair up to the mezzanine, columns with stepped capitals, pink paver bands),
            "Colma station platforms facing southeast" (tall fluted walls south of the mezzanine).
            "Platform 3 of Colma station 20260813" (the slate name boards on the beam and on the wall: dark_boards.py).
  [SRC]     station_open.py: the 42 in guard, BART's 1.66 m edge and 1.07 m platform.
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
NAME, KEY, GLB_NAME = "Colma", "colma", "red_colma"
TEX = ROOT / "data" / "stations" / KEY / "tex_proc"

EDGE, PLAT = 1.66, 1.07  # [SRC]
WEST = 15.2  # [OSM]
SIDE_BACK = 20.8  # [ASSUMED] the side platform about 4 m deep, [PHOTO] a wide one
DECK = -0.45  # the trackway floor, just under the track model's slab (-0.42)
# [OSM] the platform ways tagged covered=yes, 42 m in from the south end and 40 m in from the north
# end, placed on this platform's ends. [CABCAM] f0188: a 6-car train stops past the canopy.
COVER = (-5098.0, -4968.0)  # [LIDAR] the roofs' ends
SLAB, FOLD = 13.5, 9.0  # [LIDAR] the low flat slab at each end, and the climb to the high plate
MEZZANINE = (-5072.0, -4996.0)  # [LIDAR] its guards' curved ends at the edge of the plates
MEZZ_U = (5.35, 5.7)  # [ASSUMED] the mezzanine's slab, above the beams
GIRDER_U, BEAM_U = 4.72, 4.80  # [PHOTO] "Under the mezzanine": deep concrete girders across at every row of columns and beams
# along between them, all about as deep; [ASSUMED] the undersides, clear of the trains
CEILING, FASCIA = 4.7, 0.6  # [LIDAR] the low slabs' top at 5.3, [ASSUMED] thickness
HIGH = 9.3  # [LIDAR] the high plates' top at 10.0, less their thickness
GABLE, GABLE_L, EAVES, RIDGE = (-5068.0, -4998.0), (5.0, 20.5), 11.0, 13.2  # [LIDAR]
CROSSING = (-5045.0, -5021.0)  # [LIDAR] the higher gable, and the wing over our track
ROOFS = ((1.0, 10.0), (15.5, 25.0))  # [LIDAR] across the island and the side platform
COLUMN_EVERY, COLUMN_R = 9.0, 0.38  # [PHOTO] round columns, [ASSUMED] spacing and size
LED_IN, LED_UNDER = 1.0, 4.40  # a red board's middle from the platform's edge, clear of the columns; [PHOTO] its clamps under the low slabs
COLUMN_ACROSS = 1.9  # [PHOTO][FILM] cHIdRNPGTSs 53 s: two rows on the island all the way, this far from its middle
SIDE_COLUMNS = (18.3, SIDE_BACK - 0.8)  # [PHOTO] "Under the mezzanine": a front and a back row on the side platform too
LAMPLIGHT = 0.45  # how much of its own colour a floor gives under the lamps, by eye against "Under the mezzanine"
CLIMBS = ((MEZZANINE[0], 1), (MEZZANINE[1], -1))  # [PHOTO] a stair and an escalator up to each edge of the mezzanine, and which way they go
ROAD_STAIR, ROAD_U = (-4936.0, (4.4, 7.0)), 9.0  # [LIDAR] the stair up to the road at the north end
# [LIDAR] the road bridge past the north end, as (s, l) corners: over the tracks from the east wall, then
# curving round into the garage beside the station. Its parapets stand at 10 and the fence on them at 11.7.
BRIDGE_IN = ((-4917.0, -4.5), (-4917.0, 18.0), (-4917.8, 20.5), (-4920.0, 22.0), (-4926.0, 23.3), (-4940.0, 24.0), (-4951.0, 24.5))
BRIDGE_OUT = ((-4902.5, -4.5), (-4902.5, 15.0), (-4903.5, 23.0), (-4905.0, 27.0), (-4908.0, 30.5), (-4912.0, 34.0), (-4917.0, 36.5), (-4930.0, 38.0), (-4937.5, 38.5))
BRIDGE_U = (7.7, 9.0)  # [LIDAR] the road, [ASSUMED] its depth
BRIDGE_PIERS = ((-4909.5, 23.0), (-4926.0, 30.5), (-4942.0, 30.0))  # [ASSUMED] clear of all three tracks
POLES, POLE_UP = (-5131.0, -5120.0, -5110.0, -5102.0, -4966.5, -4958.5, -4948.0, -4937.5), 8.4  # [LIDAR]
SIGN_BEAM_U = 4.0  # [LIDAR]
WALL_LOW = PLAT + 2.55  # [PHOTO][CABCAM] the west wall: 2.6 by the name board on it (platform 3, 20260813), 2.4 by the beam before it (n 94.1), 2.8 by a bench (s 339.4)
EAST_WALL_L = -2.33  # [LIDAR] just in front of the open-air wall's face
EAST_TOP = ((-5140.0, 3.0), (-5098.0, 4.4), (-5050.0, 6.6), (-5002.0, 7.7), (-4978.0, 8.7), (-4930.0, 10.0), (-4900.0, 10.0))  # [LIDAR] its top, with the parapet [CABCAM]
BAND, BAND_EVERY = 1.2, 21.3  # [PHOTO] pink paver bands across the island, [ASSUMED] one a car
# [PHOTO] Platform 3 20260813, [FILM] walk-through cHIdRNPGTSs 119 to 125 s: a dark glass shelter with a curved top against the
# west wall, between the columns at each end of the roof; each ends one column bay in, with its door at the far end
SHELTERS = ((-5086.3, -5081.3, 1), (-4984.6, -4979.6, -1))  # s from, s to, and which end the door is at (1: the higher s)
SHELTER_L, SHELTER_U, SHELTER_R, SHELTER_DOOR = 18.5, PLAT + 2.3, 0.45, 1.2  # [ASSUMED] its front, top, the curve and the door, from the photo's proportions


def plat() -> tuple[float, float]:
    return platform_ends(CENTERLINE, NAME)


def gap() -> tuple[float, float]:
    p0, p1 = plat()
    return p0 - 2.0, ROAD_STAIR[0] + 18.0


def southbound_l() -> float:
    """Where centerline_red_other.json lays the southbound track: the island's far side."""
    import station_open as O
    p0, p1 = plat()
    return O.other_track_l(CENTERLINE, OTHER_LINE, (p0 + p1) / 2)


def island() -> tuple[float, float]:
    return EDGE, southbound_l() - EDGE


def bands() -> list[tuple[float, float]]:
    p0, p1 = plat()
    out, s = [], p1 - 8.0
    while s - BAND > p0:
        out.append((s - BAND, s))
        s -= BAND_EVERY
    return out


def log(*a: object) -> None:
    print("[colma]", *a, flush=True)


# ================================================================ Blender

def materials():
    import station_kit as K
    import station_open as O
    m = K.material
    return SimpleNamespace(
        floor=m("co_floor", (1, 1, 1), 0.75, tex=TEX / "floor.jpg"),
        floor_under=m("co_floor_under", (1, 1, 1), 0.6, tex=TEX / "floor.jpg", emit=LAMPLIGHT),
        brick=m("co_pavers", (1, 1, 1), 0.8, tex=TEX / "pavers.jpg"),
        brick_under=m("co_pavers_under", (1, 1, 1), 0.7, tex=TEX / "pavers.jpg", emit=LAMPLIGHT),
        coping=m("co_coping", (1, 1, 1), 0.7, tex=TEX / "coping.jpg"),
        yellow=m("co_tactile", (1, 1, 1), 0.7, tex=TEX / "tactile.jpg"),
        door=m("co_door_tile", (1, 1, 1), 0.6, tex=TEX / "door_tile.jpg"),
        edge=m("co_edge", (1, 1, 1), 0.85, tex=TEX / "edge.jpg"),
        fascia=m("co_concrete", (1, 1, 1), 0.9, tex=TEX / "floor.jpg"),
        parapet=m("co_wall", (1, 1, 1), 0.9, tex=TEX / "wall.jpg"),
        wall=m("co_fluted", (1, 1, 1), 0.9, tex=TEX / "wall.jpg"),
        flute=m("co_flute", (1, 1, 1), 0.85, tex=TEX / "east_wall.jpg"),  # [CABCAM] the blue-grey ribbed wall; ribs as geometry shimmer, being finer than a pixel
        coffer=m("co_coffer", (1, 1, 1), 0.85, tex=TEX / "white.jpg"),
        blue=m("co_blue", (0.05, 0.16, 0.45), 0.5),
        deck=m("co_deck", (0.10, 0.095, 0.085), 0.95),
        ceiling=m("co_ceiling", (1, 1, 1), 0.7, tex=TEX / "white.jpg"),
        fascia_paint=m("co_fascia", (1, 1, 1), 0.7, tex=TEX / "white.jpg"),
        roof=m("co_roof", (0.45, 0.45, 0.44), 0.8),
        beam=m("co_beam", (1, 1, 1), 0.8, tex=TEX / "white.jpg"),
        raw=m("co_raw", (1, 1, 1), 0.9, tex=TEX / "raw.jpg"),
        column=m("co_column", (1, 1, 1), 0.6, tex=TEX / "column.jpg"),
        fence=O.chain_link(),
        pole=m("co_pole", (0.45, 0.46, 0.47), 0.4, 0.6),
        glass=m("co_glass", (0.05, 0.068, 0.075), 0.08, alpha=0.3, double=True),
        mullion=m("co_mullion", (0.20, 0.20, 0.21), 0.5),
        lamp=m("co_lamp", (1.0, 0.97, 0.90), 0.5, emit=2.0),
        sign=m("co_sign", (0.90, 0.91, 0.92), 0.5, emit=0.2),
        ink=m("co_ink", (0.02, 0.04, 0.12), 0.95),
        dark_board=m("co_sign_dark", (0.042, 0.040, 0.054), 0.5),  # [CABCAM][PHOTO] slate, about 58, 56, 68 beside a sunlit beam
        dark_letters=m("co_ink_light", (0.78, 0.78, 0.77), 0.5),
        led=m("co_led", (1.0, 0.08, 0.03), 0.5, emit=2.0),
        trim=m("co_trim", (0.03, 0.03, 0.03), 0.5),
        steel=m("co_steel", (0.55, 0.56, 0.57), 0.35, 0.8),
        handrail=m("co_handrail", (0.50, 0.51, 0.52), 0.35, 0.8),
        stair=m("co_stair", (0.45, 0.44, 0.42), 0.8),
        dark=m("co_dark", (0.02, 0.02, 0.02), 0.95),
        bench=m("co_bench", (0.44, 0.43, 0.41), 0.85),  # [CABCAM] concrete benches
        rail=m("co_rail", (0.20, 0.12, 0.08), 0.85),
        cover=m("co_cover", (0.55, 0.52, 0.45), 0.8),
    )


def round_column(st, M, name: str, s: float, l: float, top: float, capital: bool = True, foot: float = PLAT) -> None:
    """[PHOTO] a round salmon column, plain down to the floor. Under the canopies a pale concrete capital, as high as the
    shaft is wide, steps out in three rings to an eight-sided top (platform 3, August 2026); under the mezzanine the shaft goes up to the girder without one."""
    import station_kit as K
    shaft = top - 0.76 if capital else top
    K.cylinder(st, f"{name}_shaft", s, l, (foot, shaft), COLUMN_R, M.column, 32)
    if not capital:
        return
    for k, (low, high, out, sides) in enumerate(((0.76, 0.42, 0.03, 32), (0.42, 0.18, 0.13, 32), (0.18, 0.0, 0.22, 8))):
        K.cylinder(st, f"{name}_cap_{k}", s, l, (top - low, top - high), COLUMN_R + out, M.beam, sides, caps=True)


def twin_pole(st, M, name: str, s: float, l: float) -> None:
    """[CABCAM] a grey pole with a short cross arm and a square lamp head at each end."""
    import station_kit as K
    top = PLAT + POLE_UP
    K.cylinder(st, f"{name}_post", s, l, (PLAT, top), 0.09, M.pole, 12, caps=True)
    K.box(st, f"{name}_arm", (s - 0.05, s + 0.05), (l - 0.6, l + 0.6), (top - 0.1, top), M.pole)
    for side in (-1, 1):
        h = l + side * 0.6
        K.box(st, f"{name}_head_{side}", (s - 0.3, s + 0.3), (h - 0.3, h + 0.3), (top - 0.05, top + 0.25), M.pole)
        K.box(st, f"{name}_lens_{side}", (s - 0.26, s + 0.26), (h - 0.26, h + 0.26), (top - 0.06, top - 0.05), M.lamp, crisp=True, drop="z+")


def platforms(st, M) -> None:
    import dark_boards
    import station_kit as K
    import station_open as O
    p0, p1 = plat()
    right, left = island()
    mid = (right + left) / 2
    O.platform_slab(st, M, "island_r", (p0, p1), right, mid, DECK, None, stop=p1, floor_tile=(3.0, 3.0), bands=bands(), under=COVER)
    O.platform_slab(st, M, "island_l", (p0, p1), left, mid, DECK, None, stop=p1, reverse=True, floor_tile=(3.0, 3.0), bands=bands(), under=COVER)
    side = WEST + EDGE
    O.platform_slab(st, M, "side", (p0, p1), side, SIDE_BACK, DECK, None, stop=p1, reverse=True, floor_tile=(3.0, 3.0), under=COVER)
    for end, s in (("in", p0 + 0.1), ("out", p1 - 0.1)):
        O.end_gate(st, M, f"island_gate_{end}", s, right, mid)
        O.end_gate(st, M, f"island_gate_{end}_l", s, left, mid)
        O.end_gate(st, M, f"side_gate_{end}", s, side, SIDE_BACK)
    # the west wall behind the side platform, with nothing on it [PHOTO][CABCAM]
    a, b = gap()
    w = SIDE_BACK
    K.sweep(st, "west_wall", [(w, PLAT), (w, WALL_LOW), (w + 0.4, WALL_LOW)], a, b, M.wall, (side, 3.0), tile=(1.0, 2.0))
    # the open ends: lamp posts, and the beam between them with the name signs [CABCAM][LIDAR]
    for side, line in (("island", mid), ("side", SIDE_BACK - 0.6)):
        for j, s in enumerate(POLES):
            twin_pole(st, M, f"{side}_pole_{j}", s, line)
        for k, (x0, x1) in enumerate(((p0 + 2.0, COVER[0] + 1.0), (COVER[1] - 1.0, ROAD_STAIR[0] - 1.5))):
            K.long_box(st, f"{side}_sign_beam_{k}", (x0, x1), (line - 0.18, line + 0.18), (SIGN_BEAM_U - 0.25, SIGN_BEAM_U + 0.2), M.beam, (2.0, 0.5))
            for j, s in enumerate(sign_places(x0, x1)):
                for f in (-1, 1):
                    dark_boards.board(st, M, NAME, f"{side}_sign_{k}_{j}_{f}", s, line + f * (0.18 + dark_boards.HALF), SIGN_BEAM_U + 0.015, (f,))
    for j, s in enumerate((*[s + 4.5 for s in POLES[:3]], *[s + 4.0 for s in POLES[4:7]])):
        back_bench(st, M, f"bench_{j}", s, mid)
    for j, s in enumerate((POLES[1] - 2.0, POLES[5] - 2.0)):
        O.bin_(st, M, f"bin_{j}", s, mid + 1.0)
    for j, s in enumerate((COVER[0] - 1.5, COVER[1] + 1.5)):  # [PHOTO] on the wall just past the roof's end
        dark_boards.board(st, M, NAME, f"side_name_{j}", s, SIDE_BACK - dark_boards.HALF, WALL_LOW - 0.15, (-1,))


def sign_places(x0: float, x1: float) -> list[float]:
    """[PHOTO][CABCAM] one name board to each bay of the beam from x0 to x1, in the middle between its posts."""
    posts = [s for s in POLES if x0 < s < x1]
    return [(a + b) / 2 for a, b in zip([x0, *posts], [*posts, x1]) if b - a > 4.0]


def back_bench(st, M, name: str, s: float, l: float) -> None:
    """[PHOTO] a cast concrete seat facing each way with a shared back, their edges well rounded."""
    import station_kit as K
    K.box(st, f"{name}_foot", (s - 0.75, s + 0.75), (l - 0.35, l + 0.35), (PLAT, PLAT + 0.36), M.bench, drop="z- z+")
    K.bevelled(K.box(st, f"{name}_seat", (s - 0.95, s + 0.95), (l - 0.55, l + 0.55), (PLAT + 0.34, PLAT + 0.48), M.bench), 0.055, 3)
    K.bevelled(K.box(st, f"{name}_back", (s - 0.95, s + 0.95), (l - 0.11, l + 0.11), (PLAT + 0.42, PLAT + 0.93), M.bench), 0.085, 4)


def stair_foot(edge: float, d: int) -> float:
    """The stair's foot, so that its top step meets the mezzanine's edge: two flights and a landing [PHOTO]."""
    import station_concourse as C
    return edge - d * C.flights_run(C.risers(MEZZ_U[1] - PLAT))


def escalator_foot(edge: float, d: int) -> float:
    import station_fittings as F
    return edge - d * (F.ESC_LANDING + (MEZZ_U[1] - PLAT) / F.ESC_SLOPE)


def roofs(st, M) -> None:
    """[LIDAR][PHOTO] the folded concrete roofs: over each platform a low slab, a steep fold and the high
    plate, the other end the same; the coffered gable over the tracks; the wing over our track."""
    import station_kit as K
    c0, c1 = COVER
    up0, up1 = c0 + SLAB, c1 - SLAB
    under = [(c0, CEILING + 0.35), (c0 + 1.5, CEILING), (up0, CEILING), (up0 + FOLD, HIGH), (up1 - FOLD, HIGH), (up1, CEILING), (c1 - 1.5, CEILING), (c1, CEILING + 0.35)]
    over = [(c1, CEILING + FASCIA), (up1, CEILING + FASCIA), (up1 - FOLD, HIGH + 0.7), (up0 + FOLD, HIGH + 0.7), (up0, CEILING + FASCIA), (c0, CEILING + FASCIA)]
    for k, l in enumerate(ROOFS):
        K.cross_prism(st, f"roof_{k}", [*under, *over], l, M.ceiling, (2.0, 2.0))
    g0, g1 = GABLE_L
    ridge = (g0 + g1) / 2
    for k, ((s0, s1), lift) in enumerate(gables()):
        e, t = EAVES + lift, RIDGE + lift
        K.prism(st, f"gable_{k}", [(g0, e), (ridge, t - 0.6), (g1, e), (g1, e + 0.6), (ridge, t), (g0, e + 0.6)], (s0, s1), M.coffer, drop_top=False, tile=(2.0, 2.0))
        for j, s in enumerate(spaced(s0 + 1.0, s1, 2.0)):  # [PHOTO] the coffers' ribs
            K.prism(st, f"gable_{k}_rib_{j}", [(g0, e - 0.3), (ridge, t - 0.9), (g1, e - 0.3), (g1, e), (ridge, t - 0.6), (g0, e)], (s - 0.1, s + 0.1), M.coffer)
    K.box(st, "wing_roof", CROSSING, (-7.0, ROOFS[0][0]), (HIGH, HIGH + 0.7), M.ceiling, (2.0, 2.0))


def mezzanine(st, M) -> None:
    """[PHOTO][LIDAR] the fare mezzanine over both platforms and the tracks: its slab, the steel and glass guards
    along its ends, the way over our track, and at each end a stair and an escalator from the island."""
    import colma_hall as W
    import station_concourse as C
    import station_fittings as F
    import station_kit as K
    m0, m1 = MEZZANINE
    lo, hi = MEZZ_U
    for part, s, l in (("mezzanine", (m0, m1), (ROOFS[0][0], ROOFS[1][1])), ("mezzanine_wing", CROSSING, (-7.0, ROOFS[0][0]))):
        K.box(st, part, s, l, (lo, hi), M.ceiling, (5.0, 5.0), drop="z- z+")
        K.box(st, f"{part}_under", s, l, (lo, lo + 0.02), M.raw, (3.0, 3.0), drop="z+ x- x+ y- y+")
    mezzanine_beams(st, M)
    mezzanine_lamps(st, M)
    right, left = island()
    mid = (right + left) / 2
    count = C.risers(hi - PLAT)
    for e, (edge, d) in enumerate(CLIMBS):
        C.flights(st, M, f"stair_{e}", stair_foot(edge, d), d, (mid - 2.2, mid - 0.3), PLAT, count, step=((hi - PLAT) / count, F.TREAD), cheek=M.beam)
        F.escalator(st, M, f"escalator_{e}", escalator_foot(edge, d), d, (mid + 0.1, mid + 1.4), hi, side=M.beam)
        for k, (l0, l1) in enumerate(((ROOFS[0][0], mid - 2.3), (mid + 1.5, W.SIDE_STAIR[0] - 0.1), (W.SIDE_STAIR[1] + 0.1, ROOFS[1][1]))):
            K.box(st, f"guard_{e}_{k}", (edge - 0.02, edge + 0.02), (l0, l1), (hi, hi + 1.9), M.glass, crisp=True, drop="z-")
            for j, u in enumerate((hi + 0.12, hi + 1.07, hi + 1.95)):
                K.pipe(st, f"guard_{e}_{k}_rail_{j}", [(st.x(edge), l0, u), (st.x(edge), l1, u)], 0.035, M.handrail)
            n = max(2, round((l1 - l0) / 1.5))
            for j in range(n + 1):
                l = l0 + (l1 - l0) * j / n
                K.pipe(st, f"guard_{e}_{k}_post_{j}", [(st.x(edge), l, hi), (st.x(edge), l, hi + 1.95)], 0.03, M.handrail)
    W.build(st, M, MEZZANINE, (ROOFS[0][0], ROOFS[1][1]), CROSSING, mid, hi)
    upstairs(st, M)
    for k, s in enumerate(CROSSING):
        K.box(st, f"wing_glass_{k}", (s - 0.02, s + 0.02), (-7.0, ROOFS[0][0]), (hi, HIGH), M.glass, crisp=True, drop="z- z+")


def upstairs(st, M) -> None:
    """The mezzanine's floor, columns, lamps, map cases and signs, and the coffers over it."""
    import colma_mezzanine as U
    U.build(st, M, TEX, ends=MEZZANINE, sides=(ROOFS[0][0], ROOFS[1][1]), ways=CROSSING, out=-7.0, u=MEZZ_U[1], roof=HIGH,
            rows=[s for s, inside in columns() if inside], lines=column_lines(),
            column=lambda name, s, l, foot, top: round_column(st, M, name, s, l, top, foot=foot),
            gable=GABLE_L, parts=[((s0, s1), EAVES + lift, RIDGE + lift - 0.6) for (s0, s1), lift in gables()])


def gables() -> list[tuple[tuple[float, float], float]]:
    """[LIDAR] the gable's three lengths and how much higher each stands."""
    return [((GABLE[0], CROSSING[0]), 0.0), (CROSSING, 1.4), ((CROSSING[1], GABLE[1]), 0.0)]


def canopy(st, M) -> None:
    """The roofs with the mezzanine under them, their columns, lamps and signs."""
    import amber_boards
    import station_kit as K
    import station_open as O
    right, left = island()
    mid = (right + left) / 2
    c0, c1 = COVER
    roofs(st, M)
    mezzanine(st, M)
    for j, (s, inside) in enumerate(columns()):
        for k, l in enumerate(column_lines()):
            round_column(st, M, f"column_{j}_{k}", s, l, GIRDER_U if inside else CEILING, capital=not inside)
    for j, s in enumerate(spaced(c0 + 3.0, c1 - 3.0, 6.0)):  # [PHOTO] yellowish lamp lines along both edges
        low = not c0 + SLAB < s < c1 - SLAB
        for side, l in (("r", right + 1.0), ("l", left - 1.0), ("s", WEST + EDGE + 1.6)):
            if low:
                K.box(st, f"lamp_{j}_{side}", (s - 2.3, s + 2.3), (l - 0.1, l + 0.1), (CEILING - 0.10, CEILING - 0.02), M.lamp, crisp=True, drop="z+")
    for j, d in enumerate((5.0, 60.0)):  # [CABCAM] f0183 to f0185: one near the cover's far end, one halfway, over the arriving train's edge
        for side, s, l, number in (("r", c1 - d, right + LED_IN, 2), ("l", c0 + d, left - LED_IN, 1)):  # [PHOTO] and BART's timetable: 1 to Millbrae, 2 to San Francisco
            if j == 0:
                O.train_board(st, M, f"led_{j}_{side}", s, l, LED_UNDER, number, CEILING)  # [PHOTO] under the low slab, on two short posts
            else:  # [PHOTO] "Under the mezzanine": close under a girder, from its column out to the platform's edge
                row, beside = min((x for x, inside in columns() if inside), key=lambda x: abs(x - s)), COLUMN_R + 0.86  # noqa: B023
                O.train_board(st, M, f"led_{j}_{side}", row, column_lines()[0] - beside if side == "r" else column_lines()[1] + beside, GIRDER_U, number)
    for j, s in enumerate((MEZZANINE[0] + 0.2, MEZZANINE[1] - 0.2)):  # [PHOTO] March 2018: under the mezzanine's edges, beside the climbs
        for side, l in (("r", (right + mid) / 2), ("l", (mid + left) / 2)):
            hand = {f: "right" if (mid - l) * f > 0 else "left" for f in (1, -1)}  # the climbs stand in the platform's middle, and the arrow points up to them
            amber_boards.board(st, M, f"exit_{j}_{side}", s, l, GIRDER_U - 0.45, {f: amber_boards.Face("up_" + h, apart=True) for f, h in hand.items()}, hang=GIRDER_U - 0.04)


def shelter_outline(f: float, w: float, top: float, r: float, bottom: float) -> list[tuple[float, float]]:
    """The shelter's (l, u) section from the floor up its front, round its curved top and back to the wall."""
    import math
    arc = [(f + r - r * math.cos(t), top - r + r * math.sin(t)) for t in (math.pi / 2 * k / 6 for k in range(7))]
    return [(f, bottom), *arc, (w, top)]


def shelters(st, M) -> None:
    """[PHOTO][FILM] the shelters on the side platform: dark tinted glass on a black frame, with a curved top and a white
    band along the front, against the west wall, the door an opening in the front at one end. Black ribs at the ends, the
    door jamb and the middle; glass ends, set 3 cm inside the end ribs, and a kick plate. The glass starts 12 cm up, clear
    of the floor and of the kick plate's top, so that nothing flickers."""
    import station_kit as K
    f, w, top, r = SHELTER_L, SIDE_BACK, SHELTER_U, SHELTER_R
    low = PLAT + 0.12
    curve = shelter_outline(f, w, top, r, low)
    for j, (a, b, d) in enumerate(SHELTERS):
        door = (b - SHELTER_DOOR, b) if d > 0 else (a, a + SHELTER_DOOR)
        front = (a, door[0]) if d > 0 else (door[1], b)
        K.sweep(st, f"shelter_{j}_top", curve[1:], a, b, M.glass, (f - 1.0, PLAT), crisp=True)
        K.sweep(st, f"shelter_{j}_front", curve[:2], *front, M.glass, (f - 1.0, PLAT), crisp=True)
        K.box(st, f"shelter_{j}_kick", front, (f - 0.03, f + 0.03), (PLAT, low), M.trim, drop="z-")
        K.box(st, f"shelter_{j}_band", (a, b), (f - 0.08, f - 0.04), (PLAT + 1.0, PLAT + 1.1), M.beam)
        for k, s in enumerate((a + 0.04, b - 0.04)):
            K.prism(st, f"shelter_{j}_end_{k}", [*curve, (w, low)], (s - 0.01, s + 0.01), M.glass, drop_top=False)
        inner = shelter_outline(f + 0.04, w, top - 0.04, r - 0.04, PLAT)
        outer = shelter_outline(f - 0.04, w, top + 0.04, r + 0.04, PLAT)
        for k, s in enumerate(sorted({a + 0.04, b - 0.04, *[x for x in door if a < x < b], sum(front) / 2})):
            K.prism(st, f"shelter_{j}_rib_{k}", [*outer, *inner[::-1]], (s - 0.04, s + 0.04), M.trim, drop_top=False)


def columns() -> list[tuple[float, bool]]:
    """Where the rows of columns stand along the track, and whether each is under the mezzanine."""
    c0, c1 = COVER
    inside = [s for s in spaced(MEZZANINE[0] + 5.0, MEZZANINE[1] - 2.0, COLUMN_EVERY)]
    return [(c0 + 2.5, False), (c0 + 11.0, False), *[(s, True) for s in inside], (c1 - 11.0, False), (c1 - 2.5, False)]


def column_lines() -> tuple[float, ...]:
    """How far left of our track the four rows of columns stand."""
    right, left = island()
    mid = (right + left) / 2
    return (mid - COLUMN_ACROSS, mid + COLUMN_ACROSS, *SIDE_COLUMNS)


def mezzanine_beams(st, M) -> None:
    """[PHOTO] "Under the mezzanine": dark board-marked concrete, a girder across at every row of columns, beams along over
    the columns and three more over the tracks between the platforms, and a pale one closing each end. The girders reach
    lower than the beams, so no two undersides share a plane."""
    import station_kit as K
    m0, m1 = MEZZANINE
    lo = MEZZ_U[0]
    l0, l1 = ROOFS[0][0], ROOFS[1][1]
    rows = column_lines()
    track = [rows[1] + (rows[2] - rows[1]) * k / 4 for k in (1, 2, 3)]
    for k, l in enumerate((l0 + 0.23, *rows, *track, l1 - 0.23)):
        K.long_box(st, f"mezzanine_beam_{k}", (m0 + 0.4, m1 - 0.4), (l - 0.22, l + 0.22), (BEAM_U, lo), M.raw, (3.0, 3.0), drop="z+")
    for k, (s, inside) in enumerate(columns()):
        if inside:
            K.box(st, f"mezzanine_girder_{k}", (s - 0.35, s + 0.35), (l0 + 0.02, l1 - 0.02), (GIRDER_U, lo), M.raw, (3.0, 3.0), drop="z+")
    for k, s in enumerate(((m0, m0 + 0.4), (m1 - 0.4, m1))):
        K.box(st, f"mezzanine_end_{k}", s, (l0, l1), (GIRDER_U - 0.04, lo), M.beam, (5.0, 5.0), drop="z+")
    for k, s in enumerate(((CROSSING[0], CROSSING[0] + 0.4), (CROSSING[1] - 0.4, CROSSING[1]))):
        K.box(st, f"mezzanine_wing_end_{k}", s, (-7.0, l0), (GIRDER_U - 0.02, lo), M.beam, (5.0, 5.0), drop="z+ y+")


def mezzanine_lamps(st, M) -> None:
    """[PHOTO] "Under the mezzanine": a line of tubes along the underside of the beam over each front row of columns, one to a bay."""
    import station_kit as K
    rows = [s for s, inside in columns() if inside]
    ends = [MEZZANINE[0] + 0.4, *rows, MEZZANINE[1] - 0.4]
    for r, l in enumerate(column_lines()[:3]):
        for k, (a, b) in enumerate(zip(ends, ends[1:])):
            if b - a < 3.0:
                continue
            K.box(st, f"mezzanine_lamp_{r}_{k}", (a + 0.6, b - 0.6), (l - 0.09, l + 0.09), (BEAM_U - 0.09, BEAM_U), M.lamp, crisp=True, drop="z+")


def east_wall(st, M) -> None:
    """[CABCAM] the fluted blue-grey wall beside our track, its top rising with the ground behind it, in
    front of the plain wall the open-air model draws there."""
    import numpy as np
    import station_kit as K
    a, b = gap()
    top = lambda s: float(np.interp(s, *zip(*EAST_TOP)))  # noqa: E731
    step = 2.0
    for k, s in enumerate(spaced(a, b - 0.01, step)):
        e = min(s + step, b)
        K.sweep(st, f"east_wall_{k}", [(EAST_WALL_L, DECK), (EAST_WALL_L, round(top(s + step / 2), 2))], s, e, M.flute, (0.0, 3.0), tile=(1.0, 2.0))
    for k, (x0, x1) in enumerate(zip(range(0, len(EAST_TOP) - 1), range(1, len(EAST_TOP)))):  # the coping
        (s0, u0), (s1, u1) = EAST_TOP[x0], EAST_TOP[x1]
        s0, s1, u0, u1 = max(s0, a), min(s1, b), top(max(s0, a)), top(min(s1, b))
        K.cross_prism(st, f"east_coping_{k}", [(s0, u0 - 0.15), (s1, u1 - 0.15), (s1, u1 + 0.15), (s0, u0 + 0.15)], (EAST_WALL_L - 0.9, EAST_WALL_L + 0.12), M.fascia)


def road_stair(st, M) -> None:
    """[LIDAR][CABCAM] the concrete stair from the island's north end up to the road over the tracks."""
    import station_fittings as F
    foot, l = ROAD_STAIR
    F.stair(st, M, "road_stair", foot, 1, l, ROAD_U, cheek=M.beam, cheek_up=0.6)


def plan_slab(st, name: str, outline: list[tuple[float, float]], u: tuple[float, float], mat, crisp: bool = False, tile: float = 2.0):
    """A level slab with an (s, l) outline."""
    import bmesh
    import station_kit as K
    bm = bmesh.new()
    face = bm.faces.new([bm.verts.new((st.x(s), l, u[0])) for s, l in outline])
    geom = bmesh.ops.extrude_face_region(bm, geom=[face])["geom"]
    bmesh.ops.translate(bm, verts=[g for g in geom if isinstance(g, bmesh.types.BMVert)], vec=(0, 0, u[1] - u[0]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    K.uv_box(bm, (tile, tile))
    return K.mesh_object(st, name, bm, [mat], crisp)


def road_bridge(st, M) -> None:
    """[LIDAR][CABCAM] red f0189: the road over the tracks north of the platforms, with its parapets and fence."""
    import math
    import station_kit as K
    import station_open as O
    plan_slab(st, "bridge", [*BRIDGE_IN, *reversed(BRIDGE_OUT)], BRIDGE_U, M.fascia)
    for side, line, inward in (("in", BRIDGE_IN, -1), ("out", BRIDGE_OUT, 1)):
        for k, ((s0, l0), (s1, l1)) in enumerate(zip(line, line[1:])):
            n = math.hypot(s1 - s0, l1 - l0)
            ds, dl = -(l1 - l0) / n * inward, (s1 - s0) / n * inward  # square to the edge, towards the road
            strip = lambda w: [(s0, l0), (s1, l1), (s1 + ds * w, l1 + dl * w), (s0 + ds * w, l0 + dl * w)]  # noqa: B023, E731
            plan_slab(st, f"bridge_parapet_{side}_{k}", strip(0.3), (BRIDGE_U[1], BRIDGE_U[1] + 1.0), M.fascia)
            plan_slab(st, f"bridge_fence_{side}_{k}", strip(0.03), (BRIDGE_U[1] + 1.0, BRIDGE_U[1] + 2.7), M.fence, crisp=True, tile=O.MESH_TILE)
    for k, (s, l) in enumerate(BRIDGE_PIERS):
        K.cylinder(st, f"bridge_pier_{k}", s, l, (DECK - 0.5, BRIDGE_U[0]), 0.6, M.fascia)


def build():
    import station_kit as K
    import station_open as O
    K.reset_datablocks(KEY, NAME)
    a, b = gap()
    st = K.Station(KEY, NAME, a, b, centerline=CENTERLINE)
    M = materials()
    K.sweep(st, "deck", [(SIDE_BACK, DECK), (-2.4, DECK)], a, b, M.deck, (6.0, 3.0), tile=(3.0, 3.0))
    bed = (southbound_l() + O.BALLAST_HALF, WEST + O.BALLAST_HALF)  # on from the southbound track's own bed
    O.laid_track(st, M, "west_track", WEST, (a, b), DECK, -1, kind="ballast", bed=bed)
    platforms(st, M)
    canopy(st, M)
    shelters(st, M)
    east_wall(st, M)
    road_stair(st, M)
    road_bridge(st, M)
    log(f"modelled {len(st.coll.objects)} objects; island {island()}")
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
    bounds = [*O.chunks_of(a, b)[:-1], BRIDGE_OUT[0][0] + 1.0]  # the last chunk takes in the bridge past the end
    chunks = K.bake_chunks(st, bounds, ROOT / "data" / "stations" / KEY / "bake", bake=False, bend=True, merge=True)
    for l in (0.0, southbound_l(), WEST):
        O.check_clear(st, chunks, l)
    export(chunks)


def people() -> None:
    """data/stations/colma/people.json for the people on the island, the only platform in use."""
    import colma_hall as W
    import station_open as O
    p0, p1 = plat()
    right, left = island()
    mid = (right + left) / 2
    r = COLUMN_R + 0.1
    obstacles = [(escalator_foot(edge, d), edge, mid - 2.3, mid + 1.5) for edge, d in CLIMBS]
    obstacles += [(s - r, s + r, l - r, l + r) for s, _ in columns() for l in column_lines()[:2]]
    obstacles += W.obstacles(mid)
    obstacles += [(s - 0.3, s + 0.3, mid - 0.3, mid + 0.3) for s in POLES]
    obstacles += [(s - 1.0, s + 1.0, mid - 0.6, mid + 0.6) for s in (*[s + 4.5 for s in POLES[:3]], *[s + 4.0 for s in POLES[4:7]])]
    landing = (MEZZ_U[1] - PLAT) / 2  # two even flights
    exits = [(stair_foot(edge, d), mid - 1.25, d, "up", "stair", None, landing) for edge, d in CLIMBS]
    exits += [(escalator_foot(edge, d), mid + 0.75, d, "up", "escalator") for edge, d in CLIMBS]
    O.write_people(KEY, NAME, "island", "left", right, centre=mid, obstacles=obstacles, exits=exits)


def check() -> None:
    """Plain Python: the layout fits the platform and the tracks."""
    import colma_hall as W
    W.self_check()
    assert all(s + COLUMN_R < W.LIFT_S[0] or s - COLUMN_R > W.LIFT_S[1] for s, _ in columns()) and W.PLAT == PLAT
    p0, p1 = plat()
    right, left = island()
    assert p0 < COVER[0] < MEZZANINE[0] < MEZZANINE[1] < COVER[1] < p1
    feet = [f(edge, d) for edge, d in CLIMBS for f in (stair_foot, escalator_foot)]
    assert all(COVER[0] + 11.6 < f < COVER[1] - 11.6 for f in feet), f"a climb's foot stands in a column: {feet}"
    assert CEILING > 4.0 and GIRDER_U > 4.5 and BEAM_U > GIRDER_U
    assert BRIDGE_U[0] > 5.0 and all(l > WEST + 5.0 for _, l in BRIDGE_PIERS)  # over the trains, beside the tracks
    assert 6.5 < left - right < 8.0 and WEST - southbound_l() > 2 * EDGE, (right, left, southbound_l())
    assert all(p0 < b0 < b1 < p1 for b0, b1 in bands())
    side = [s for s, _ in columns()]
    assert all(COVER[0] < a < b < COVER[1] and WEST + EDGE + 1.2 < SHELTER_L < SIDE_BACK - 2.0 for a, b, _ in SHELTERS)
    assert all(abs(s - x) > COLUMN_R + 0.15 for a, b, _ in SHELTERS for x in (a, b) for s in side), "a shelter's end stands in a column"
    assert SHELTER_U < CEILING - 0.5
    print(f"platform {p0:.1f} to {p1:.1f}; island {right:.2f} to {left:.2f}; southbound at l {southbound_l():.2f}")
    people()
    print("build_station_colma self-check passed")


if __name__ == "__main__":
    try:
        import bpy  # noqa: F401
    except ImportError:
        check()
    else:
        run()
