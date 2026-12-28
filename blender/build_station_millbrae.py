"""Millbrae station, BART's half of the Millbrae Intermodal Terminal as seen from the cab, built in
Blender. The first Millbrae model: build_red_stations.py never made one.

What it makes: the platform on the cab's left, which BART shares with Caltrain's northbound track, with
its cream tube canopy, the white fabric vaults that climb over the escalators at both ends of the
terminal, and the pale mint waiting rooms; the open island on the right between BART's two other
tracks, with three-globe lamp posts, destination boards and its own stairs under fabric vaults; the
terminal, a concrete concourse on round columns over all the tracks at the middle of the platforms,
with mint rooms on it and steel vaults for a roof, fitted out by
blender/millbrae_concourse.py (gates, booths, machines, lifts); the road fence on the far side; BART's two other
tracks and Caltrain's two, which nothing else lays. Exported as assets/sf/stations/red_millbrae.glb in chunks
platforms_millbrae_sNNNNN_sNNNNN and registered in assets/sf/models.d/station_red_millbrae.json
(kind above_ground, route red): the platforms are in the open, so the simulator's sky and sun light
them (build_station_west_oakland.py explains the chunk names).

How to run it, through the heavy slot like every Blender job:
  python3 blender/procedural_textures.py millbrae
  /usr/bin/time -l /Applications/Blender.app/Contents/MacOS/Blender --background \\
      --python blender/build_station_millbrae.py
  python3 blender/build_station_millbrae.py        # self-check, plain Python

Station frame: s along assets/sf/centerline_red_millbrae.json (Millbrae to SFO, the Red Line's first
leg), l metres left of the track the cab leaves Millbrae on, u metres above its top of rail.

Facts, and where they come from:
  [WIKI]    Wikipedia, "Millbrae station": BART's terminal at grade beside Caltrain, opened 2003; BART
            and Caltrain share a platform for cross-platform transfers; the terminal building spans
            the tracks.
  [OSM]     OpenStreetMap (data/osm/stations/millbrae.json, fetched 2026-12-06), measured across our
            track: BART's other tracks at l -4.4 (way 651840807) and -16.4 (way 651840806); the
            island between them, s -18582.8 to -18369.5 (way 345812312, mapped l -7.0 to -14.4, a metre
            off BART's 1.66 m edge from each track); Caltrain's tracks at l 15.3 (way 651840809) and 20.5
            to 23.6 (way 651840810). The Millbrae Intermodal Terminal (way 77411120, layer 1): its body
            from s -18522 to -18430 and l -26 to 18.6, and the narrow arms its outline has along the
            platforms, which are the covers over the escalators: s -18575 to -18522 and -18430 to -18376
            at l 4 to 11, and s -18544 to -18522 and -18430 to -18408 over the island.
  [LIDAR]   USGS 3DEP (data/open_air/red_millbrae, pipeline/open_air_lidar.py), heights over our rail: the
            canopies 4.9 at their edges and 5.8 along their middle over l 3.3 to 11.7, the vaults climbing
            from 5.9 at s -18412 to 13.7 at -18428, the terminal's roof in three waves between 16.1 and
            17.5 with a cross piece up to 20.6, the fence at l -19.4, the island's lamps.
  [CABCAM]  BART's 2025 Cab Cam, Red Line from Millbrae to Richmond (yYVpPqd66FA), 1 to 2 s
            (data/stations/red_survey/millbrae): the train leaves from north of the terminal with open sky
            overhead; on the left a cream canopy on steel tubes over pale mint panelled rooms, one of
            them glazed, with a dark "Millbrae" board; the open island on the right with green posts
            carrying three white globes, one of them with arms that hold two LED boards; white fence
            panels past it; the tunnel mouth ahead.
  [PHOTO]   Commons, Category:Millbrae station (looked at for shapes and colours only): "Millbrae station
            BART platform January 2026.jpg" (from the road bridge to the south: the fabric canopy and
            vaults, the terminal's steel vaulted roof, the island's lamps and steel cabinet, the fence
            with round concrete posts), "Milbrae BART platforms, August 2016.jpg" and "BART and Caltrain at
            Millbrae.jpg" (under the concourse: the flat dark concrete slab, round columns about 1.2 m
            thick with joints, the control booth with its band of windows, small globe lamps on the
            columns), "Northbound Caltrain platform at Millbrae station" (the cream tubes and posts).
  [SRC]     station_open.py: BART's 1.66 m edge and 1.07 m platform.
  [ASSUMED] not visible in the frames or photos; chosen to look right.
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
CENTERLINE = ROOT / "assets" / "sf" / "centerline_red_millbrae.json"
NAME, KEY, GLB_NAME = "Millbrae", "millbrae", "red_millbrae"
TEX = ROOT / "data" / "stations" / KEY / "tex_proc"

EDGE, PLAT = 1.66, 1.07  # [SRC]
BART_NEAR = -4.4  # [OSM] the track beside ours
BART_TRACKS = {BART_NEAR: 1, -16.4: -1}  # [OSM] BART's other tracks, and the side of each one's third rail (away from the island)
CALTRAIN = (15.3, 21.8)  # [OSM] Caltrain's tracks (the second skews from 20.5 to 23.6; its middle)
LEFT = (EDGE, 15.3 - 1.7)  # [WIKI][OSM] the shared platform, out to Caltrain's edge [ASSUMED] 1.7 m from its track
ROOMS = (5.0, 8.6)  # [CABCAM] the waiting rooms' walls across the shared platform, [ASSUMED] depth
# [LIDAR] one level floor from BART's edge to Caltrain's (heights 1.34 to 1.55 over our rail from l 3 to 15, within 0.2 m), with
# Caltrain's track bed about 0.45 m under it (0.86 to 1.10): Caltrain's tracks lie higher than BART's, so both use one floor.
CALTRAIN_PLAT = PLAT
CALTRAIN_RAIL = PLAT - 0.22  # [LIDAR] Caltrain's rail top, an 8 in (0.2 m) platform over it
# [PHOTO] walk-through XKE6k4ozgsw (data/reference/frames/station/millbrae, svCU 83 to 91 s, 5NH4 161 to 406 s) and the August 2026
# photos: BART's side and Caltrain's are parted by a black steel picket fence with a band of rings under its top rail, in front of
# the waiting rooms, and under the terminal by the fare gates to Caltrain. [ASSUMED] its height and pitches, from the people beside it.
DIVIDE_L = ROOMS[1] + 0.3
DIVIDE_U = (0.10, 1.22, 1.50)  # over the floor: the pickets' foot and top, and the top rail's top
PICKET_EVERY, RING_EVERY, RING_R, POST_EVERY_M = 0.11, 0.21, 0.095, 2.4
RIGHT = (-16.4 + EDGE, -4.4 - EDGE)  # [OSM] the island between them (mapped -14.4 to -7.0, a metre loose), at BART's edge from each
TERMINAL = (-18522.0, -18430.0)  # [OSM] the concourse over the tracks
TERMINAL_L = (-26.0, 18.6)  # [OSM]
TERMINAL_U = (PLAT + 6.0, PLAT + 7.4)  # [ASSUMED] the concourse slab's underside and top
TERMINAL_ROOMS = ((TERMINAL[0] + 8.0, TERMINAL[0] + 20.0), (TERMINAL[0] + 34.0, TERMINAL[0] + 46.0), (TERMINAL[1] - 34.0, TERMINAL[1] - 26.0))  # on Caltrain's side, l 9.0 to 11.6
CANOPY_S, CANOPY_N = (-18575.0, -18522.0), (-18430.0, -18376.0)  # [OSM] the canopies south and north of it
ISLAND_S, ISLAND_N = (-18544.0, -18522.0), (-18430.0, -18408.0)  # [OSM] the covers over the island's escalators
CANOPY_L, CANOPY_U = (3.3, 11.7), PLAT + 3.8  # [LIDAR]
HOOD_TOP = 13.3  # [LIDAR] the vaults' edges where they meet the terminal
HOOD_RUN = 16.0  # the vaults climb over a 30 degree escalator from the platform to the concourse
COLUMN_EVERY, COLUMN_R = 9.2, 0.6  # [PHOTO] round columns under the terminal, [ASSUMED] spacing
EXITS_AT = (2, 6)  # the pairs of columns with EXIT boards: [PHOTO] one pair, [GUESS] which
LEDS_AT = (0, 8)  # the columns of Platform 3 with a train board: [PHOTO] August 2026, the southernmost, and the one just north of the booth's walkway
LAMP_OUT = 0.32  # [PHOTO] how far a column's lamps stand off it
ELEVATOR_AT = 4  # the pair with the blue Elevator boards: [PHOTO] August 2026, the one beside the lift's shaft, two pairs on from EXIT with the name post between
ROOF_U, ROOF_WAVES = 15.9, ((-27.0, -18.0), (-18.0, -2.0), (-2.0, 18.6))  # [LIDAR] the steel roof's edges and its vaults across the tracks
ROOF_CROSS = (-18484.0, -18468.0)  # [LIDAR] the higher piece across them
FENCE_L = -19.4  # [PHOTO][CABCAM] the road fence past the far track
# [CABCAM] north of the terminal: a glazed room beside the stop, a closed one, then a small kiosk. The
# south end's rooms from the 2026 photo. (s0, s1, glazed), [ASSUMED] lengths
ROOM_LIST = ((-18414.0, -18404.0, True), (-18404.0, -18395.0, False), (-18388.5, -18385.5, False),
             (-18572.0, -18567.0, False), (-18563.0, -18551.0, True), (-18546.0, -18540.0, False))
MAP_CASE_W = 1.9  # [PHOTO] about two panels wide, see room()
POST_EVERY = 15.0  # [CABCAM] the island's lamp posts, [ASSUMED] spacing
GLOBE = [(0.21 * math.sin(math.pi * k / 8), 0.21 - 0.21 * math.cos(math.pi * k / 8)) for k in range(9)]  # [CABCAM] a round lamp, (radius, height)
# [PHOTO] August 2026 (Platforms 1 and 2, south): the lamps on the terminal's columns are half domes with a flat, lit underside
HALF_DOME = [(0.0, 0.0)] + [(0.21 * math.sin(math.pi * k / 8), -0.21 * math.cos(math.pi * k / 8)) for k in range(4, 9)]
DECK = -0.45  # the trackbed, just under the track model's slab (-0.42)


def plat() -> tuple[float, float]:
    return platform_ends(CENTERLINE, NAME)


def gap() -> tuple[float, float]:
    p0, p1 = plat()
    return p0 - 5.0, p1 + 20.0


def log(*a: object) -> None:
    print("[millbrae]", *a, flush=True)


# ================================================================ Blender

def materials():
    import station_kit as K
    m = K.material
    white = (0.78, 0.78, 0.76)  # [CABCAM] the canopy and its columns
    return SimpleNamespace(
        floor=m("mb_floor", (1, 1, 1), 0.8, tex=TEX / "floor.jpg"),
        coping=m("mb_coping", (1, 1, 1), 0.7, tex=TEX / "coping.jpg"),
        yellow=m("mb_tactile", (1, 1, 1), 0.7, tex=TEX / "tactile.jpg"),
        door=m("mb_door_tile", (1, 1, 1), 0.6, tex=TEX / "door_tile.jpg"),
        edge=m("mb_edge", (1, 1, 1), 0.85, tex=TEX / "edge.jpg"),
        fascia=m("mb_concrete", (1, 1, 1), 0.9, tex=TEX / "concrete.jpg"),
        column=m("mb_column", white, 0.6),
        concrete_column=m("mb_concrete_column", (1, 1, 1), 0.85, tex=TEX / "concrete.jpg"),
        soffit=m("mb_soffit", (1, 1, 1), 0.85, tex=TEX / "soffit.jpg"),
        ceiling=m("mb_ceiling", (1, 1, 1), 0.7, tex=TEX / "ceiling.jpg"),
        fascia_paint=m("mb_fascia", white, 0.6),
        roof=m("mb_roof", (0.70, 0.70, 0.68), 0.6),
        beam=m("mb_beam", white, 0.6),
        fabric=m("mb_fabric", (0.80, 0.80, 0.77), 0.7, double=True),  # [PHOTO] white membrane
        cream=m("mb_cream", (0.76, 0.71, 0.58), 0.45),  # [CABCAM][PHOTO] cream painted tubes and posts
        stair=m("mb_stair", (0.42, 0.42, 0.40), 0.8),
        fence=m("mb_fence", (0.72, 0.73, 0.73), 0.6),  # [CABCAM] white panels
        # [PHOTO] Evan0512 2026 and Pi.1415926535 2018 (data/stations/millbrae/refs_1218/pairs.jpg): dull grey green slate, r/g 0.83 to 1.03;
        # green.jpg rendered aqua, r/g 0.62 to 0.67, so the tint takes green and blue down
        green=m("mb_green", (1.0, 0.70, 0.60), 0.6, tex=TEX / "green.jpg"),
        ballast=m("mb_ballast", (1, 1, 1), 0.95, tex=ROOT / "data" / "above_ground" / "tex" / "ballast.jpg"),  # the line's own gravel
        # [PHOTO] Pi.1415926535 2018 (data/reference/stations/millbrae): BART's tracks run on a pale grey concrete slab on
        # plinths, weathered darker than the platforms; it was a near black sheet. Caltrain's lie in their own ballast
        bed=m("mb_bed", (0.62, 0.61, 0.59), 0.95, tex=TEX / "concrete.jpg"),
        glass=m("mb_glass", (0.05, 0.068, 0.075), 0.08, alpha=0.35, double=True),
        mullion=m("mb_mullion", (0.30, 0.48, 0.42), 0.5),  # [CABCAM] green frames
        pole=m("mb_pole", (0.22, 0.46, 0.38), 0.5, 0.1),  # [CABCAM] the island's green posts
        globe=m("mb_globe", (0.95, 0.95, 0.92), 0.3, emit=0.6),
        lamp=m("mb_lamp", (1.0, 0.97, 0.90), 0.5, emit=2.0),
        sign=m("mb_sign", (0.90, 0.91, 0.92), 0.5, emit=0.2),
        ink=m("mb_ink", (0.02, 0.04, 0.12), 0.95),
        dark_board=m("mb_sign_dark", (0.016, 0.016, 0.018), 0.5),  # [CABCAM] blacker than Colma's
        map=m("mb_map", (1, 1, 1), 0.6, tex=TEX / "map.jpg", emit=0.5),  # [PHOTO][DRAWN] the case of notices and the system map, proc_millbrae.py
        window_dark=m("mb_window_dark", (0.05, 0.08, 0.09), 0.1),  # [PHOTO] windows seen from outside
        mullion_dark=m("mb_joint", (0.16, 0.15, 0.14), 0.9),
        dark_letters=m("mb_ink_light", (0.82, 0.82, 0.80), 0.5),
        led=m("mb_led", (1.0, 0.08, 0.03), 0.5, emit=2.0),
        trim=m("mb_trim", (0.05, 0.05, 0.05), 0.5),
        black=m("mb_black_steel", (0.03, 0.03, 0.03), 0.45, 0.6),  # [PHOTO] the picket fence between BART's side and Caltrain's
        steel=m("mb_steel", (0.55, 0.56, 0.57), 0.35, 0.8),
        handrail=m("mb_handrail", (0.50, 0.51, 0.52), 0.35, 0.8),
        dark=m("mb_dark", (0.02, 0.02, 0.02), 0.95),
        bench=m("mb_bench", (0.35, 0.34, 0.32), 0.7),
        rail=m("mb_rail", (0.20, 0.12, 0.08), 0.85),
        cover=m("mb_cover", (0.57, 0.54, 0.44), 0.65),  # as station_open.track_materials, for build_millbrae_tail.py
        tie=m("mb_tie", (0.42, 0.40, 0.37), 0.9),
    )


def tracks(st, M) -> None:
    """BART's two other tracks (as station_open.laid_track) and Caltrain's two, standard gauge on
    concrete ties in ballast, and the bed between them."""
    import station_kit as K
    import station_open as O
    a, b = gap()
    K.sweep(st, "bed", [(LEFT[1] + 12.0, DECK - 0.02), (RIGHT[0] - 4.0, DECK - 0.02)], a, b, M.bed, (0.0, 3.0), tile=(3.0, 3.0))
    for k, (l, side) in enumerate(BART_TRACKS.items()):
        bed = (l - O.BALLAST_HALF, -O.BALLAST_HALF) if l == BART_NEAR else None  # on to the shoulder of our own track's bed
        O.laid_track(st, M, f"bart_{k}", l, (a, b), DECK, side, kind="ballast", bed=bed)
    # Caltrain's two tracks on one bank of ballast, from under the shared platform's edge out to a slope past the far one
    r, top = CALTRAIN_RAIL, CALTRAIN_RAIL - 0.25
    bank = [(LEFT[1] - 0.3, top), (CALTRAIN[1] + 1.3, top), (CALTRAIN[1] + 2.8, DECK)]
    K.sweep(st, "caltrain_ballast", bank, a, b, M.ballast, (CALTRAIN[1], 3.0), tile=(1.0, 1.0))
    bank_ends(st, M, [(LEFT[1] - 0.3, DECK), *bank], (a, b))
    for k, l in enumerate(CALTRAIN):
        tie = K.box(st, f"caltrain_{k}_tie", (a + 0.3, a + 0.55), (l - 1.3, l + 1.3), (top, r - 0.17), M.tie)
        K.array(tie, int((b - a - 1.0) / 0.61), 0.61)  # [ASSUMED] 24 in tie spacing
        for j, x in enumerate((l - 0.75, l + 0.75)):  # 1435 mm gauge, rail centres
            K.sweep(st, f"caltrain_{k}_rail_{j}", [(x - 0.035, r - 0.17), (x - 0.035, r), (x + 0.035, r), (x + 0.035, r - 0.17)], a, b, M.rail, (x, 2.0), tile=(2.0, 0.5))


def bank_ends(st, M, outline: list[tuple[float, float]], s: tuple[float, float]) -> None:
    """Close the ends of Caltrain's ballast bank: the (l, u) outline as a face at each end of s, facing out."""
    import bmesh
    import station_kit as K
    for name, at, out in (("south", s[0], -1.0), ("north", s[1], 1.0)):
        bm = bmesh.new()
        face = bm.faces.new([bm.verts.new((st.x(at), l, u)) for l, u in outline])
        bm.normal_update()
        if face.normal.x * out < 0:
            face.normal_flip()
        K.mesh_object(st, f"caltrain_bank_{name}", bm, [M.ballast])


def shared_platform(st, M) -> None:
    """The platform on our left: BART height out to the rooms, Caltrain's low platform past them."""
    import station_kit as K
    import station_open as O
    p0, p1 = plat()
    O.platform_slab(st, M, "left", (p0, p1), LEFT[0], ROOMS[1], DECK, None, stop=p1, floor_tile=(3.0, 3.0))
    K.sweep(st, "caltrain_floor", [(LEFT[1], CALTRAIN_PLAT), (ROOMS[1], CALTRAIN_PLAT)], p0, p1, M.floor, (LEFT[1], 3.0), tile=(3.0, 3.0))
    K.sweep(st, "caltrain_edge", [(LEFT[1], CALTRAIN_PLAT), (LEFT[1], DECK)], p0, p1, M.edge, (CALTRAIN[0], 1.0), tile=(2.0, 1.0))
    # 9 mm over the floor under it: 3 mm flickered, since the web copy rounds points to a grid of up to 4 mm (pipeline/check_flicker.py)
    K.sweep(st, "caltrain_strip", [(LEFT[1] - 0.62, CALTRAIN_PLAT + 0.009), (LEFT[1] - 0.02, CALTRAIN_PLAT + 0.009)], p0, p1, M.yellow, (LEFT[1], 3.0), tile=(1.07, 0.61))
    if CALTRAIN_PLAT < PLAT - 0.01:
        K.long_box(st, "caltrain_step", (p0, p1), (ROOMS[1] - 0.01, ROOMS[1] + 0.01), (CALTRAIN_PLAT, PLAT), M.fascia, (3.0, 1.0))
    O.end_gate(st, M, "left_gate", p1 - 0.1, LEFT[0], ROOMS[1])
    divide(st, M)
    import station_fittings as F
    mid, posts = (ROOMS[0] + ROOMS[1]) / 2, []
    for end, (c0, c1), d in (("s", CANOPY_S, -1), ("n", CANOPY_N, 1)):
        outer, inner = (c0, c1) if d < 0 else (c1, c0)
        turn = inner + d * HOOD_RUN
        F.vault_canopy(st, f"canopy_{end}", [(outer, CANOPY_U), (turn, CANOPY_U)], CANOPY_L, 0.9, M.fabric, M.cream)
        F.vault_canopy(st, f"hood_{end}", [(turn, CANOPY_U + 0.4), (inner, HOOD_TOP)], CANOPY_L, 1.2, M.fabric, M.cream)
        row = spaced(min(outer, turn) + 2.0, max(outer, turn), 7.5)
        posts += row
        for k, s in enumerate(row):  # [CABCAM] posts with a strut to each edge
            for j, (l, edge) in enumerate(((4.5, CANOPY_L[0]), (10.4, CANOPY_L[1]))):
                K.cylinder(st, f"canopy_{end}_post_{k}_{j}", s, l, (PLAT, CANOPY_U + 0.5), 0.13, M.cream, 14)
                K.pipe(st, f"canopy_{end}_strut_{k}_{j}", [(st.x(s), l, CANOPY_U - 0.45), (st.x(s), edge, CANOPY_U)], 0.06, M.cream)
            K.pipe(st, f"canopy_{end}_tie_{k}", [(st.x(s), CANOPY_L[0], CANOPY_U), (st.x(s), CANOPY_L[1], CANOPY_U)], 0.07, M.cream)
        for j, l in enumerate((3.9, 4.2)):  # [CABCAM] two lamp lines along the canopy's front
            K.long_box(st, f"canopy_{end}_lamp_{j}", tuple(sorted((outer - d, turn))), (l - 0.05, l + 0.05), (CANOPY_U - 0.10, CANOPY_U - 0.03), M.lamp, crisp=True)
        climb(st, M, f"left_{end}", inner, d, mid)
    for k, (a, b, glazed) in enumerate(ROOM_LIST):
        room(st, M, f"room_{k}", (a, b), glazed)
    # [CABCAM] one board under the canopy's front tube about 12 m ahead of the stop, and its like at the south end
    for k, s in enumerate((CANOPY_N[1] - 24.0, CANOPY_S[0] + 12.0)):
        s = min(posts, key=lambda x: abs(x - s))  # noqa: B023  an arm from a post carries it, as from the terminal's columns: nothing was over its rods
        K.box(st, f"left_led_{k}_arm", (s - 0.04, s + 0.04), (2.4, 4.5), (PLAT + 3.0, PLAT + 3.1), M.steel)
        O.train_board(st, M, f"left_led_{k}", s, 3.3, PLAT + 3.0, 3)


def divide_spans() -> list[tuple[float, float]]:
    """Where the fence between BART's side and Caltrain's runs: the platform's length, less the fare gates to Caltrain and
    the terminal's rooms, whose own walls part the two sides there."""
    import millbrae_concourse as H
    p0, p1 = plat()
    cuts = sorted([H.TRANSFER, *TERMINAL_ROOMS])
    spans, at = [], p0 + 0.3
    for c0, c1 in cuts:
        if c0 > at:
            spans.append((at, c0))
        at = max(at, c1)
    return spans + [(at, p1 - 0.3)]


def divide(st, M) -> None:
    """[PHOTO] the black picket fence with its band of rings between BART's side of the shared platform and Caltrain's,
    and short pieces from the fare gates' end columns out to it. Every part is one material, so the rails through
    the posts are no pair for the flicker check."""
    import bmesh
    import millbrae_concourse as H
    import station_kit as K
    foot, high, top = (PLAT + u for u in DIVIDE_U)
    ring_u = (high + 0.04 + top - 0.04) / 2
    for k, (s0, s1) in enumerate(divide_spans()):
        for j, (u0, u1) in enumerate(((foot - 0.04, foot), (high, high + 0.04), (top - 0.04, top))):
            K.long_box(st, f"divide_{k}_rail_{j}", (s0, s1), (DIVIDE_L - 0.02, DIVIDE_L + 0.02), (u0, u1), M.black)
        picket = K.box(st, f"divide_{k}_picket", (s0 + 0.05, s0 + 0.066), (DIVIDE_L - 0.008, DIVIDE_L + 0.008), (foot, high), M.black, drop="x- x+ z- z+")  # its 16 mm sides left out: half the triangles
        K.array(picket, int((s1 - s0 - 0.1) / PICKET_EVERY) + 1, PICKET_EVERY)
        post = K.box(st, f"divide_{k}_post", (s0, s0 + 0.06), (DIVIDE_L - 0.03, DIVIDE_L + 0.03), (PLAT, top + 0.05), M.black, drop="z-")
        K.array(post, max(2, round((s1 - s0) / POST_EVERY_M) + 1), (s1 - s0 - 0.06) / max(1, round((s1 - s0) / POST_EVERY_M)))
        bm = bmesh.new()  # one ring, flat in the fence's plane, faced both ways
        x0, n = st.x(s0 + 0.15), 8  # eight sides: at 19 cm across it still reads round from the platform
        for face in (1, -1):  # bmesh takes no second face on the same corners, so each side has corners of its own
            outer = [bm.verts.new((x0 + RING_R * math.cos(2 * math.pi * i / n), DIVIDE_L, ring_u + RING_R * math.sin(2 * math.pi * i / n))) for i in range(n)]
            inner = [bm.verts.new((x0 + (RING_R - 0.014) * math.cos(2 * math.pi * i / n), DIVIDE_L, ring_u + (RING_R - 0.014) * math.sin(2 * math.pi * i / n))) for i in range(n)]
            for i in range(n):
                quad = (outer[i], outer[(i + 1) % n], inner[(i + 1) % n], inner[i])
                bm.faces.new(quad[::face])
        ring = K.mesh_object(st, f"divide_{k}_ring", bm, [M.black])
        K.array(ring, int((s1 - s0 - 0.3) / RING_EVERY) + 1, RING_EVERY)
    import station_down as D
    for k, s in enumerate(H.TRANSFER):  # from the end cabinets of the gates to Caltrain (across the track, at l TRANSFER_L) out to the fence
        side = H.TRANSFER_L + D.CABINET[0] / 2
        for j, (u0, u1) in enumerate(((foot - 0.04, foot), (high, high + 0.04), (top - 0.04, top))):
            K.box(st, f"divide_gate_{k}_rail_{j}", (s - 0.02, s + 0.02), (side, DIVIDE_L), (u0, u1), M.black)
        picket = K.box(st, f"divide_gate_{k}_picket", (s - 0.008, s + 0.008), (side + 0.05, side + 0.066), (foot, high), M.black, drop="y- y+ z- z+")
        K.array(picket, int((DIVIDE_L - side - 0.1) / PICKET_EVERY) + 1, PICKET_EVERY, axis=1)


def climb(st, M, name: str, inner: float, d: int, mid: float) -> None:
    """A stair and an escalator side by side from the platform up to the concourse's edge at s inner."""
    import station_fittings as F
    top = TERMINAL_U[1]
    F.stair(st, M, f"{name}_stair", inner + d * 11.6, -d, (mid + 0.2, mid + 1.9), top, base=True, cheek=M.green, cheek_up=0.9)
    F.escalator(st, M, f"{name}_escalator", inner + d * 12.7, -d, (mid - 1.3, mid), top, base=True, side=M.green, glass=False)


def room(st, M, name: str, s: tuple[float, float], glazed: bool) -> None:
    """[CABCAM] a waiting room under the canopy: mint panels over a pale tile foot, or windows in mint
    frames on both long sides, with the dark name board high on the track side."""
    import dark_boards
    import station_details as D
    import station_kit as K
    a, b = s
    l0, l1 = ROOMS
    top = PLAT + 3.0
    K.box(st, f"{name}_roof", (a, b), (l0, l1), (top - 0.35, top), M.green, (2.4, 2.0))
    if not glazed:
        K.box(st, f"{name}_body", (a, b), (l0, l1), (PLAT, top - 0.35), M.green, (2.4, 2.0), drop="z- z+")
        # [PHOTO] Evan0512 2026, Platform 3 north: a dark framed case of notices and the system map on the wall;
        # 1.9 m by 1.2 m keeps the drawn sheet's shape (where a blank blue-grey square was)
        D.map_case(st, f"{name}_map", (a + b) / 2, l0, (PLAT + 0.9, PLAT + 2.1), MAP_CASE_W, M.trim, M.map, proud=0.006)
    else:
        K.box(st, f"{name}_foot", (a, b), (l0, l1), (PLAT, PLAT + 0.25), M.column, (0.5, 0.25), drop="z-")
        K.box(st, f"{name}_glass", (a + 0.1, b - 0.1), (l0 + 0.05, l1 - 0.05), (PLAT + 0.25, top - 0.35), M.glass, crisp=True, drop="z- z+")
        n = max(2, round((b - a) / 1.8))
        for k in range(n + 1):
            x = a + (b - a) * k / n
            for j, l in enumerate((l0, l1)):
                K.box(st, f"{name}_frame_{k}_{j}", (x - 0.07, x + 0.07), (l - 0.07, l + 0.07), (PLAT, top - 0.35), M.mullion, drop="z- z+")
        for j, u in enumerate((PLAT + 0.95, PLAT + 1.75)):
            K.box(st, f"{name}_bar_{j}", (a, b), (l0 - 0.04, l0 + 0.04), (u - 0.035, u + 0.035), M.mullion)
    if glazed and b - a > 8.0:  # [CABCAM] 2025, 1.3 s: over the last two panes before the solid wall, and again on the next windows ahead
        dark_boards.board(st, M, NAME, f"{name}_name", b - 1.9, l0 - dark_boards.HALF, top - 0.02, (-1,))


def lamp_tree(st, M, name: str, s: float, l: float, boards: bool = False) -> None:
    """[CABCAM][PHOTO] a green post with three white globes at its head; with boards, two long arms
    along the track that each carry an LED board."""
    import station_kit as K
    import station_open as O
    top = PLAT + 4.0  # [ASSUMED]
    K.cylinder(st, f"{name}_post", s, l, (PLAT, top), 0.085, M.pole, 14)
    for k, (ds, dl) in enumerate(((0.0, -0.5), (-0.43, 0.25), (0.43, 0.25))):
        K.pipe(st, f"{name}_arm_{k}", [(st.x(s), l, top - 0.25), (st.x(s + ds), l + dl, top)], 0.035, M.pole)
        K.lathe(st, f"{name}_globe_{k}", GLOBE, s + ds, l + dl, top, M.globe)
    if boards:
        K.pipe(st, f"{name}_bar", [(st.x(s), l - 3.0, top - 0.35), (st.x(s), l + 3.0, top - 0.35)], 0.06, M.pole)
        for k, side in enumerate((-1, 1)):
            K.pipe(st, f"{name}_stay_{k}", [(st.x(s), l, top - 0.9), (st.x(s), l + side * 1.05, top - 0.35)], 0.04, M.pole)  # short of the boards' ends
            O.train_board(st, M, f"{name}_led_{k}", s, l + side * 2.0, top - 0.41, 1 if side > 0 else 2)  # [PHOTO] August 2026: 1 is the track nearer ours


def island(st, M) -> None:
    """The open island on our right with its lamp posts, the covered climbs to the concourse, the steel
    cabinet. No name boards out here: the Cab Cam shows none (n 1.3); they stand under the terminal."""
    import station_fittings as F
    import station_kit as K
    import station_open as O
    p0, p1 = plat()
    mid = sum(RIGHT) / 2
    O.platform_slab(st, M, "island_near", (p0, p1), RIGHT[1], mid, DECK, None, stop=p1, floor_tile=(3.0, 3.0))
    O.platform_slab(st, M, "island_far", (p0, p1), RIGHT[0], mid, DECK, None, stop=p1, floor_tile=(3.0, 3.0))
    for end, s in (("in", p0 + 0.1), ("out", p1 - 0.1)):
        O.end_gate(st, M, f"island_gate_{end}", s, RIGHT[1], mid)
        O.end_gate(st, M, f"island_gate_{end}_far", s, RIGHT[0], mid)
    for end, (c0, c1), d in (("s", ISLAND_S, -1), ("n", ISLAND_N, 1)):
        outer, inner = (c0, c1) if d < 0 else (c1, c0)
        turn = inner + d * HOOD_RUN
        F.vault_canopy(st, f"island_hood_{end}", [(outer, CANOPY_U), (turn, CANOPY_U + 0.2), (inner, HOOD_TOP)], (mid - 3.2, mid + 3.2), 1.3, M.fabric, M.cream)
        climb(st, M, f"island_{end}", inner, d, mid - 0.3)
        for j, l in enumerate((mid - 2.9, mid + 2.9)):
            K.cylinder(st, f"island_hood_{end}_post_{j}", outer - d * 1.0, l, (PLAT, CANOPY_U + 0.4), 0.11, M.cream, 14)
    spots = [*spaced(p0 + 8.0, ISLAND_S[0] - 4.0, POST_EVERY), *spaced(ISLAND_N[1] + 5.0, p1 - 2.0, 11.0)]
    for k, s in enumerate(spots):
        lamp_tree(st, M, f"post_{k}", s, mid, boards=k in (1, len(spots) - 3))
    for k, s in enumerate((spots[0] + 6.0, spots[-1] - 5.0)):  # [PHOTO] the stainless cabinet that stands on the island
        K.box(st, f"cabinet_{k}", (s - 0.5, s + 0.5), (mid - 0.25, mid + 0.25), (PLAT, PLAT + 1.5), M.steel, drop="z-")
        O.bin_(st, M, f"island_bin_{k}", s - 3.0, mid)
        O.bench(st, M, f"island_bench_{k}", s + 3.0, mid)


def road_fence(st, M) -> None:
    """[PHOTO] the low wall past the far track with round concrete posts and white fence panels on it."""
    import station_kit as K
    a, b = gap()
    K.long_box(st, "road_wall", (a, b), (FENCE_L - 0.3, FENCE_L), (DECK, PLAT + 0.2), M.fascia, (3.0, 1.0), drop="z-")
    for k, s in enumerate(spaced(a + 1.0, b - 1.0, 6.0)):
        K.cylinder(st, f"road_post_{k}", s, FENCE_L - 0.15, (DECK, PLAT + 1.9), 0.28, M.concrete_column, 16, caps=True)
        for j, u in enumerate((PLAT + 0.45, PLAT + 1.05, PLAT + 1.65)):
            K.box(st, f"road_panel_{k}_{j}", (s + 0.3, min(s + 5.7, b)), (FENCE_L - 0.19, FENCE_L - 0.11), (u - 0.2, u + 0.22), M.fence)


def column_lamps(st, M, name: str, s: float, l: float, way: int, over: float) -> None:
    """[PHOTO] August 2026, Platforms 1 and 2 south, Platform 3 north: four half domes round a column at one height on short
    brackets, each in a grey rim. The one on the side `way` (+1 or -1 across) hangs `over` the platform."""
    import station_kit as K
    reach = COLUMN_R + LAMP_OUT
    for k, (ds, dl) in enumerate(((0, way), (0, -way), (1, 0), (-1, 0))):
        x, y, u = s + ds * reach, l + dl * reach, PLAT + (over if k == 0 else 2.9)
        K.lathe(st, f"{name}_{k}", HALF_DOME, x, y, u, M.globe, steps=12)
        K.cylinder(st, f"{name}_{k}_rim", x, y, (u - 0.05, u + 0.015), 0.225, M.steel, 12)
        K.pipe(st, f"{name}_{k}_arm", [(st.x(s + ds * (COLUMN_R - 0.05)), l + dl * (COLUMN_R - 0.05), u - 0.02), (st.x(s + ds * (reach - 0.2)), l + dl * (reach - 0.2), u - 0.02)], 0.03, M.steel)


def column_board(st, M, name: str, s: float, l: float) -> None:
    """[PHOTO] August 2026, Platform 3 north and south: a train board under an arm from the column toward the track, held by a
    wire from higher up the column."""
    import station_kit as K
    import station_open as O
    face, tip = l - COLUMN_R, l - COLUMN_R - 2.05
    K.box(st, f"{name}_arm", (s - 0.04, s + 0.04), (tip, face + 0.05), (PLAT + 3.0, PLAT + 3.1), M.steel)
    for k, ds in enumerate((-0.05, 0.05)):
        K.pipe(st, f"{name}_wire_{k}", [(st.x(s + ds), face + 0.03, PLAT + 3.9), (st.x(s + ds), tip + 0.05, PLAT + 3.1)], 0.008, M.trim)
    O.train_board(st, M, name, s, tip + 0.95, PLAT + 3.0, 3)


def elevator_boards(st, M, s: float, island_mid: float) -> None:
    """[PHOTO] August 2026: a blue Elevator board on an arm at the outer side of each column of the pair beside the lift at s,
    both arrows toward the lift. A function of its own so that a sign graft can take these parts alone."""
    import blue_boards
    import station_kit as K
    arm_r = 0.035  # the rods end under the arm, not inside it (pipeline/check_sign_clash.py)
    for side in (1, -1):
        column = island_mid + side * (1.9 + COLUMN_R)
        l = column + side * (0.08 + blue_boards.WIDE / 2)
        K.pipe(st, f"elevator_arm_{side}", [(st.x(s), column - side * 0.05, PLAT + 3.0), (st.x(s), l + side * 0.65, PLAT + 3.0)], arm_r, M.concrete_column)
        blue_boards.board(st, M, f"elevator_board_{side}", s, l, PLAT + 2.72, -side, lambda _s, _l: PLAT + 3.0 - arm_r, paint=blue_boards.FADED)


def terminal(st, M) -> None:
    """[OSM][PHOTO] the terminal over the middle of the platforms: its concourse slab on round concrete
    columns, the control booth under it, mint rooms and a railing on top, and the steel vaults of
    its roof on slender masts."""
    import amber_boards
    import dark_boards
    import millbrae_concourse as H
    import station_details as D
    import station_fittings as F
    import station_kit as K
    a, b = TERMINAL
    l0, l1 = TERMINAL_L
    lo, hi = TERMINAL_U
    island_mid = sum(RIGHT) / 2
    K.box(st, "terminal_slab", (a, b), (l0, l1), (lo, hi), M.fascia, (3.0, 3.0), drop="z-")
    K.box(st, "terminal_soffit", (a, b), (l0, l1), (lo, hi), M.soffit, (2.44, 1.22), drop="z+ x- x+ y- y+")
    for k, s in enumerate(spaced(a + 4.6 + COLUMN_EVERY / 2, b, COLUMN_EVERY)):  # [PHOTO] round lights set in it
        for j, l in enumerate((island_mid, 4.4, 9.4)):
            K.cylinder(st, f"terminal_light_{k}_{j}", s, l, (lo - 0.01, lo + 0.02), 0.11, M.lamp, 12, caps=True)
    for k, s in enumerate(spaced(a + 4.6, b, COLUMN_EVERY)):
        for j, l in enumerate((island_mid - 1.9, island_mid + 1.9, 7.5, (CALTRAIN[0] + CALTRAIN[1]) / 2 - 0.2, -22.5)):
            if l == 7.5 or k % 2 == 0 or j > 1:
                K.cylinder(st, f"terminal_column_{k}_{j}", s, l, (DECK, lo), COLUMN_R, M.concrete_column, 24)
                for i, u in enumerate((PLAT + 1.9, PLAT + 3.9)):  # [PHOTO] the joints where the forms met
                    K.cylinder(st, f"terminal_joint_{k}_{j}_{i}", s, l, (u - 0.02, u + 0.02), COLUMN_R + 0.012, M.mullion_dark, 24)
        for j, (l, way) in enumerate(((island_mid - 1.9, -1), (island_mid + 1.9, 1), (7.5, -1))):  # way: to the track's side
            if j == 2 or k % 2 == 0:
                board = k in ((*EXITS_AT, ELEVATOR_AT) if j < 2 else LEDS_AT)
                column_lamps(st, M, f"terminal_lamp_{k}_{j}", s, l, way, 3.25 if board else 2.9)  # [PHOTO] over the arm that holds a board
    for k in LEDS_AT:
        column_board(st, M, f"terminal_led_{k}", a + 4.6 + COLUMN_EVERY * k, 7.5)
    for k, s in enumerate(a + 4.6 + COLUMN_EVERY * n for n in (1, 5, 9)):  # [PHOTO] the name on a green post of its own (one seen, the others [GUESS])
        K.cylinder(st, f"name_post_{k}", s, island_mid, (PLAT, PLAT + 2.45), 0.085, M.pole, 14)
        dark_boards.board(st, M, NAME, f"name_board_{k}", s, island_mid, PLAT + 2.75, (-1, 1))
    for k, s in enumerate(a + 4.6 + COLUMN_EVERY * n for n in EXITS_AT):  # [PHOTO] August 2026: EXIT on an arm at the outer side of each of two columns, its arrow at the end away from them
        for side in (1, -1):
            column, l = island_mid + side * (1.9 + COLUMN_R), island_mid + side * (1.9 + COLUMN_R + 0.08 + amber_boards.WIDE / 2)
            K.pipe(st, f"exit_arm_{k}_{side}", [(st.x(s), column - side * 0.05, PLAT + 3.0), (st.x(s), l + side * 0.4, PLAT + 3.0)], 0.035, M.concrete_column)
            amber_boards.board(st, M, f"exit_{k}_{side}", s, l, PLAT + 2.72, {f: amber_boards.Face("up", end=side * f) for f in (1, -1)}, hang=PLAT + 3.0)
    elevator_boards(st, M, a + 4.6 + COLUMN_EVERY * ELEVATOR_AT, island_mid)
    # [CABCAM] southbound: the control booth hangs under the slab over our track and the next, a mint box
    # with canted corners and a band of windows, and a cream walkway reaches it from each platform
    booth, bl, bu = (b - 24.0, b - 17.0), (BART_NEAR - 1.0, 1.2), PLAT + 4.2
    K.cross_prism(st, "booth_body", [(booth[0] + 0.8, bu), (booth[1] - 0.8, bu), (booth[1], bu + 0.5), (booth[1], lo), (booth[0], lo), (booth[0], bu + 0.5)], bl, M.green, (2.4, 2.0))
    K.box(st, "booth_glass", (booth[0] - 0.03, booth[1] + 0.03), (bl[0] - 0.03, bl[1] + 0.03), (bu + 0.75, lo - 0.25), M.window_dark, drop="z- z+")
    for k in range(5):
        l = bl[0] + (bl[1] - bl[0]) * k / 4
        K.box(st, f"booth_mullion_{k}", (booth[0] - 0.05, booth[1] + 0.05), (l - 0.05, l + 0.05), (bu + 0.7, lo - 0.2), M.mullion, drop="z- z+")
    walk = (booth[0] + 2.4, booth[0] + 4.0)
    for k, (l0w, l1w) in enumerate(((bl[1], ROOMS[0]), (RIGHT[0] + 2.5, bl[0]))):
        K.box(st, f"booth_walk_{k}", walk, (l0w, l1w), (bu + 0.1, bu + 0.3), M.cream)
        for e, s in enumerate(walk):
            for i, u in enumerate((bu + 0.65, bu + 1.0, bu + 1.35)):
                K.pipe(st, f"booth_rail_{k}_{e}_{i}", [(st.x(s), l0w, u), (st.x(s), l1w, u)], 0.025, M.cream)
    for k, (s0, s1) in enumerate(TERMINAL_ROOMS):  # [CABCAM] mint rooms behind the columns
        K.box(st, f"terminal_room_{k}", (s0, s1), (9.0, 11.6), (PLAT, PLAT + 3.4), M.green, (2.4, 2.0), drop="z-")
        for j, x in enumerate((-1.15, 1.15)):  # [PHOTO] August 2026: two cases of notices and maps side by side, no window
            D.map_case(st, f"terminal_room_{k}_map_{j}", (s0 + s1) / 2 + x, 9.0, (PLAT + 0.9, PLAT + 2.1), MAP_CASE_W, M.mullion, M.map, proud=0.006)
    # on the concourse: the open fare hall and the guard round it
    H.build(st, M, TERMINAL, TERMINAL_L, hi, ROOMS[1], CALTRAIN_PLAT)
    for k, lv in enumerate(ROOF_WAVES):
        F.vault_canopy(st, f"roof_{k}", [(a, ROOF_U), (b, ROOF_U)], lv, 1.5, M.fabric, M.cream, rib_every=6.5, billow=0.0)
        for j, s in enumerate(spaced(a + 5.0, b, 18.0)):  # [PHOTO] each mast opens into four struts
            m = (lv[0] + lv[1]) / 2
            K.cylinder(st, f"roof_mast_{k}_{j}", s, m, (hi, ROOF_U - 2.6), 0.2, M.cream, 12)
            for i, (ds, l) in enumerate(((-4.0, lv[0]), (4.0, lv[0]), (-4.0, lv[1]), (4.0, lv[1]))):
                K.pipe(st, f"roof_strut_{k}_{j}_{i}", [(st.x(s), m, ROOF_U - 2.6), (st.x(s + ds), l, ROOF_U)], 0.07, M.cream)
    K.box(st, "roof_cross", ROOF_CROSS, (l0, l1), (ROOF_U + 1.6, ROOF_U + 4.7), M.roof, (3.0, 3.0))


def build():
    import station_kit as K
    K.reset_datablocks(KEY, NAME)
    a, b = gap()
    st = K.Station(KEY, NAME, a, b, centerline=CENTERLINE)
    M = materials()
    tracks(st, M)
    shared_platform(st, M)
    island(st, M)
    road_fence(st, M)
    terminal(st, M)
    log(f"modelled {len(st.coll.objects)} objects")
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
    for l in (0.0, *BART_TRACKS):
        O.check_clear(st, chunks, l)
    export(chunks)


def people() -> None:
    """data/stations/millbrae/people.json for the people on the BART side of the shared platform, out to
    the waiting rooms. Millbrae is only on the Millbrae leg, so s here is that leg's
    (centerline_red_millbrae.json, the same arclength the chained Red north run uses)."""
    import millbrae_concourse as H
    import station_open as O
    obstacles = [(min(a, b) - 0.2, max(a, b) + 0.2, ROOMS[0] - 0.2, ROOMS[1]) for a, b, _ in ROOM_LIST]
    obstacles += [(s - 0.3, s + 0.3, 4.1, 4.7) for c in (CANOPY_S, CANOPY_N) for s in spaced(c[0] + 2.0, c[1], 7.5)]
    mid = (ROOMS[0] + ROOMS[1]) / 2
    obstacles += [(TERMINAL[1], TERMINAL[1] + 12.0, mid - 1.5, mid + 2.1), (TERMINAL[0] - 12.0, TERMINAL[0], mid - 1.5, mid + 2.1)]
    obstacles += H.obstacles()
    # each escalator with the stair beside it, as climb() draws them: without the stairs everyone left by one escalator
    exits = [(TERMINAL[1] + 12.7, mid - 0.65, -1, "up", "escalator"), (TERMINAL[0] - 12.7, mid - 0.65, 1, "up", "escalator"),
             (TERMINAL[1] + 11.6, mid + 1.05, -1, "up", "stair"), (TERMINAL[0] - 11.6, mid + 1.05, 1, "up", "stair")]
    O.write_people(KEY, NAME, "side", "left", LEFT[0], obstacles=obstacles, exits=exits)


def check() -> None:
    """Plain Python: the layout fits the platform and clears the tracks."""
    import millbrae_concourse as H
    boards = TERMINAL[0] + 4.6 + COLUMN_EVERY * ELEVATOR_AT
    assert ELEVATOR_AT % 2 == 0 and TERMINAL[0] < boards < TERMINAL[1], "no columns there to carry the Elevator boards"
    assert min(abs(boards - s) for s in H.LIFT_S) < COLUMN_EVERY / 2, "the Elevator boards hang far from the lift"
    assert all(TERMINAL[0] < TERMINAL[0] + 4.6 + COLUMN_EVERY * k < TERMINAL[1] for k in LEDS_AT) and 7.5 - COLUMN_R - 2.05 > EDGE + 1.0
    H.self_check()
    assert H.CLIMBS == (round(sum(RIGHT) / 2 - 0.3, 3), round(sum(ROOMS) / 2, 3)) and H.PLAT == PLAT
    p0, p1 = plat()
    assert p0 < CANOPY_S[0] < TERMINAL[0] < TERMINAL[1] < CANOPY_N[1] < p1, (p0, p1)
    assert all(p0 < a < b < p1 and not TERMINAL[0] < a < TERMINAL[1] for a, b, _ in ROOM_LIST)
    assert LEFT[0] < ROOMS[0] < ROOMS[1] < LEFT[1] and 8.0 < RIGHT[1] - RIGHT[0] < 9.0
    assert CANOPY_L[0] > EDGE and FENCE_L < min(BART_TRACKS) - 1.62  # nothing hangs in a train's path
    assert TERMINAL_U[0] > 4.5 + 1.0
    print(f"platform {p0:.1f} to {p1:.1f}; shared platform {LEFT}; island {RIGHT}")
    people()
    print("build_station_millbrae self-check passed")


if __name__ == "__main__":
    try:
        import bpy  # noqa: F401
    except ImportError:
        check()
    else:
        run()
