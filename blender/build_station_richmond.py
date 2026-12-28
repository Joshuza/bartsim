"""Richmond station, the Red Line's northern terminal as seen from the cab, built in Blender.

What it makes: the island on the cab's left, in pale beige-grey concrete; the canopy over its middle
with orange steel beams under a cream slatted ceiling, square concrete columns, the stair enclosure
down to the passage under the tracks, a glass shelter with benches, white name boards hung along each
edge; the open ends either side with tall lamp posts carrying flat lamp heads and the name boards
(richmond_signs.py). Exported as assets/sf/stations/red_richmond.glb in chunks
platforms_richmond_sNNNNN_sNNNNN and registered in assets/sf/models.d/station_red_richmond.json (kind
above_ground, route red): the island is in the open, so the simulator's sky and sun light it
(build_station_west_oakland.py explains the chunk names).

How to run it, through the heavy slot like every Blender job:
  python3 blender/procedural_textures.py richmond
  /usr/bin/time -l /Applications/Blender.app/Contents/MacOS/Blender --background \\
      --python blender/build_station_richmond.py
  python3 blender/build_station_richmond.py        # self-check, plain Python

Station frame: s along assets/sf/centerline_red.json, l metres left of the Richmond-bound track, u
metres above its top of rail.

Facts, and where they come from:
  [WIKI]    Wikipedia, "Richmond station (California)": BART's northern terminal at grade beside the
            Amtrak platform, one island between two tracks, reached from a passage under the tracks.
  [OSM]     red_line_stations.py: the island from l 1.6 to 13.6, the other track at 15.2
            (other_track_l reads 15.26 from centerline_red_other.json).
  [CABCAM]  BART's 2025 Cab Cam, Red Line from Millbrae to Richmond (yYVpPqd66FA), 448 to 453 s
            (data/stations/red_survey/richmond/cc_sheet.jpg): the island on the left; the canopy over
            its south end, flat with a dark grey edge and orange-red beams under it, white enclosures
            beneath; past it the open island, pale beige-grey, with tall posts carrying flat square lamp
            heads in two staggered rows, a sign post with a name board, a grey cabinet.
  [PHOTO]   Commons (data/stations/red_survey/richmond/photos_sheet.jpg): "Amtrak and BART trains at
            Richmond.jpg" (the posts, their lamp heads, the dark RICHMOND board on two posts, the
            pavers), "Platform of Richmond BART station 202511 01.jpg" and "Under the canopy at
            Richmond station, April 2018.JPG" (orange beams across and along the canopy on two rows
            of square concrete columns, cream slatted ceiling with tube lamps along it, the white
            hung name boards, the glass shelter with adverts and a bench), "Richmond station canopy
            from parking garage (1), April 2018.JPG" (the canopy's flat roof from above).
  [SRC]     station_open.py: BART's 1.66 m edge and 1.07 m platform.
  [LIDAR]   USGS 3DEP point cloud of 2017 to 2018 (public domain), heights over the rail in the station's
            frame: the canopy's ends, the lamp posts' places, the south room and the elevator tower.
  [ASSUMED] not visible in the frames or photos; chosen to look right.
"""
from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))

import richmond_canopy as Roof  # noqa: E402
import richmond_pylon  # noqa: E402
import richmond_shelter  # noqa: E402
from station_spacing import spaced  # noqa: E402
from station_files import platform_ends, write_station  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
CENTERLINE = ROOT / "assets" / "sf" / "centerline_red.json"
NAME, KEY, GLB_NAME = "Richmond", "richmond", "red_richmond"
TEX = ROOT / "data" / "stations" / KEY / "tex_proc"

EDGE, PLAT = 1.66, 1.07  # [SRC]
ISLAND = (EDGE, 13.6)  # [OSM]
MID = sum(ISLAND) / 2
DECK = -0.45  # the trackbed, just under the track model's slab (-0.42)
CANOPY = (41830.7, 41923.2)  # [LIDAR] s of its ends
CANOPY_L = (ISLAND[0] - 0.6, ISLAND[1] + 0.6)  # [CABCAM] its edges just over each track
CEILING, FASCIA = PLAT + 3.4, 0.6  # [ASSUMED] heights; 4.47 m over the rail, clear of the train
COLUMN_L, COLUMN_W = (MID - 3.0, MID + 3.0), 0.45  # [PHOTO] two rows (their places along s: richmond_canopy.column_s)
STAIR_W = 4.6  # over the stair and the escalator beside it (richmond_hall.WAYS) and their outer walls
STAIR_S = (41885.0, 41893.0)  # richmond_hall.opening(), which needs Blender; build() checks the two agree
POSTS = ((41781.0, 41792.0, 41802.5, 41813.0, 41824.0), (41930.5, 41941.0, 41951.5, 41962.5, 41973.0))  # [LIDAR] lamp posts, in pairs
PLATE_L = 18.0  # [CABCAM] the white plates on posts, 2.7 m beyond track 2
POST_L, POST_H = (4.4, 11.4), 6.6  # [LIDAR] their two lines, and the heads 7.8 m over the rail
SOUTH_ROOM = (41797.0, 41807.0, 5.7, 10.0)  # [LIDAR] its flat roof is 3.7 m up on the south end: s, s, l, l
LIFT = (41919.0, 41929.5, 6.0, 9.6)  # [LIDAR] a tower 5.7 m up through the canopy's north edge, [WIKI] the elevator


def plat() -> tuple[float, float]:
    return platform_ends(CENTERLINE, NAME)


def gap() -> tuple[float, float]:
    p0, p1 = plat()
    return p0 - 5.0, p1 + 5.0


def canopy_s() -> tuple[float, float]:
    return CANOPY


def stair_s() -> tuple[float, float]:
    """The hole for the stair and escalator: from their top steps to its far end."""
    return STAIR_S


def log(*a: object) -> None:
    print("[richmond]", *a, flush=True)


# ================================================================ Blender

def materials():
    import station_kit as K
    m = K.material
    orange = (0.80, 0.20, 0.03)  # [PHOTO] the canopy's beams
    cream = (1.0, 0.82, 0.78)  # [PHOTO] Nov 2025: the fields between the beams, over the white pictures
    return SimpleNamespace(
        floor=m("ri_floor", (1, 1, 1), 0.8, tex=TEX / "floor.jpg"),
        brick=m("ri_tiles", (1, 1, 1), 0.35, tex=TEX / "tiles.jpg"),  # [PHOTO] glossy terracotta
        strip_panel=m("ri_strip_panel", (1, 1, 1), 0.6, tex=TEX / "strip_panel.jpg"),
        slabs=m("ri_slabs", (1, 1, 1), 0.40, tex=TEX / "slabs.jpg"),  # [CABCAM] dark red, it shines at 449.4 s
        pavers=m("ri_pavers", (1, 1, 1), 0.75, tex=TEX / "pavers.jpg"),  # [CABCAM] red south t003.5: salmon pavers from the south room to the roof
        strip=m("ri_strip", (0.15, 0.12, 0.10), 0.7),
        coping=m("ri_coping", (1, 1, 1), 0.7, tex=TEX / "coping.jpg"),
        yellow=m("ri_tactile", (1, 1, 1), 0.7, tex=TEX / "tactile.jpg"),
        door=m("ri_door_tile", (1, 1, 1), 0.6, tex=TEX / "door_tile.jpg"),
        edge=m("ri_edge", (1, 1, 1), 0.85, tex=TEX / "edge.jpg"),
        fascia=m("ri_concrete", (1, 1, 1), 0.85, tex=TEX / "concrete.jpg"),
        parapet=m("ri_wall", (0.60, 0.59, 0.55), 0.8),
        room=m("ri_room", (1, 1, 1), 0.8, tex=TEX / "room.jpg"),  # [CABCAM] the pale rooms at the roof's ends
        window=m("ri_window", (0.03, 0.04, 0.045), 0.12),
        map=m("ri_map", (1, 1, 1), 0.35, tex=TEX / "map.jpg", emit=0.3),  # [DRAWN] the system map
        ceiling_rib=m("ri_ceiling_rib", cream, 0.6, tex=TEX / "ceiling_rib.jpg"),
        purlin=m("ri_purlin", (0.58, 0.56, 0.51), 0.6),
        exit_green=m("ri_exit_green", (0.0, 0.16, 0.085), 0.5, emit=0.2),
        ceiling=m("ri_ceiling", cream, 0.7, tex=TEX / "ceiling.jpg"),
        edge_band=m("ri_canopy_edge", (0.035, 0.034, 0.033), 0.6),  # [PHOTO] the roof's edge, nearly black
        roof=m("ri_roof", (0.40, 0.40, 0.40), 0.8),
        beam=m("ri_beam", orange, 0.5),
        glass=m("ri_glass", (0.05, 0.068, 0.075), 0.08, alpha=0.35, double=True),
        strip_glass=m("ri_strip_glass", (0.60, 0.65, 0.68), 0.05, alpha=0.15, double=True),  # [PHOTO] Nov 2025: daylight through clear glass
        mullion=m("ri_mullion", (0.45, 0.46, 0.47), 0.4, 0.7),
        advert=m("ri_advert", (1, 1, 1), 0.4, tex=TEX / "advert.jpg", emit=0.35),  # [PHOTO] lit adverts in the shelters
        lamp_post=m("ri_lamp_post", (0.075, 0.065, 0.055), 0.5),  # [CABCAM] dark brown
        pole=m("ri_pole", (0.24, 0.25, 0.26), 0.5, 0.4),  # [PHOTO] dark grey posts
        lamp=m("ri_lamp", (1.0, 0.97, 0.90), 0.5, emit=2.0),
        sign=m("ri_sign", (0.92, 0.92, 0.90), 0.5, emit=0.2),
        ink=m("ri_ink", (0.02, 0.02, 0.03), 0.95),
        sign_dark=m("ri_sign_dark", (0.03, 0.03, 0.035), 0.5),
        ink_light=m("ri_ink_light", (0.90, 0.90, 0.88), 0.5, emit=0.3),
        led=m("ri_led", (1.0, 0.08, 0.03), 0.5, emit=2.0),
        trim=m("ri_trim", (0.05, 0.05, 0.05), 0.5),
        cabinet=m("ri_cabinet", (0.24, 0.23, 0.21), 0.6),  # [CABCAM] dull metal; a shiny one mirrored the sky and read pale blue
        steel=m("ri_steel", (0.55, 0.56, 0.57), 0.35, 0.8),
        handrail=m("ri_handrail", (0.50, 0.51, 0.52), 0.35, 0.8),
        stair=m("ri_stair", (0.45, 0.45, 0.46), 0.6),
        dark=m("ri_dark", (0.02, 0.02, 0.02), 0.95),
        bench=m("ri_bench", (0.55, 0.36, 0.20), 0.6),  # [PHOTO] wooden slats
    )


def island(st, M) -> None:
    import station_kit as K
    import station_open as O
    p0, p1 = plat()
    a, b = canopy_s()
    roofed = [(SOUTH_ROOM[0], a), (a, Roof.tiles_end(a)), (Roof.tiles_end(a), b)]  # pavers from the south room, tiles, slabs
    O.platform_slab(st, M, "island_r", (p0, p1), ISLAND[0], MID, DECK, None, stop=p1, floor_tile=(4.0, 4.0), bands=roofed)
    O.platform_slab(st, M, "island_l", (p0, p1), ISLAND[1], MID, DECK, None, stop=p1, reverse=True, floor_tile=(4.0, 4.0), bands=roofed)
    import bpy
    for side in "rl":  # [CABCAM] pavers from the south room to the roof; [PHOTO] tiles at the roof's south end, then dark red slabs
        bpy.data.objects[f"{KEY}_island_{side}_floor_1"].data.materials[0] = M.pavers
        bpy.data.objects[f"{KEY}_island_{side}_floor_3"].data.materials[0] = M.slabs
    for k, s in enumerate(s for row in POSTS for s in row):  # [PHOTO] a strip of small bricks across the floor at the lamp posts
        K.box(st, f"strip_{k}", (s - 0.14, s + 0.14), (ISLAND[0] + 0.85, ISLAND[1] - 0.85), (PLAT, PLAT + 0.004), M.strip, drop="z- x- x+ y- y+")
    for end, s in (("in", p0 + 0.1), ("out", p1 - 0.1)):
        O.end_gate(st, M, f"gate_{end}", s, ISLAND[0], MID)
        O.end_gate(st, M, f"gate_{end}_l", s, ISLAND[1], MID)


def canopy(st, M) -> None:
    """The flat roof in two halves with the slot of sky between them (blender/richmond_canopy.py), on two rows of columns."""
    import richmond_hall as H
    import station_kit as K
    import station_rooftop as R
    a, b = canopy_s()
    l0, l1 = CANOPY_L
    top = CEILING + FASCIA
    halves = (("r", (l0, MID - H.STRIP)), ("l", (MID + H.STRIP, l1)))  # [LIDAR][PHOTO] a glazed strip between
    Roof.ceiling(st, M, (a, b), halves, CEILING)
    Roof.beams(st, M, (a, b), halves, COLUMN_L, CEILING)
    Roof.lamps(st, M, (a, b), halves, COLUMN_L, CEILING)
    for side, half in halves:
        R.covering(st, f"canopy_roof_{side}", (a, b), half, top, vents=1)
        for end, s in (("in", a), ("out", b)):
            K.box(st, f"canopy_edge_{end}_{side}", (s - 0.03, s + 0.03), half, (CEILING - Roof.EDGE_BELOW, top), M.edge_band, (2.0, 1.0))
    H.glazed_strip(st, M, (a, b), MID, CEILING, top)
    for side, l in (("r", l0), ("l", l1)):
        K.long_box(st, f"canopy_edge_{side}", (a, b), (l - 0.03, l + 0.03), (CEILING - Roof.EDGE_BELOW, top), M.edge_band, (2.0, 1.0))
    for k, l in enumerate(COLUMN_L):
        for j, s in enumerate(column_s()):
            if not _in_stair(s, l):
                K.box(st, f"column_{k}_{j}", (s - COLUMN_W / 2, s + COLUMN_W / 2), (l - COLUMN_W / 2, l + COLUMN_W / 2),
                      (PLAT, CEILING - Roof.BEAM_DEEP + 0.02), M.fascia, (COLUMN_W, 3.0), drop="z- z+")


def column_s() -> list[float]:
    return Roof.column_s(*canopy_s())


def _in_stair(s: float, l: float) -> bool:
    s0, s1 = stair_s()
    return s0 - 1.0 < s < s1 + 1.0 and abs(l - MID) < STAIR_W / 2 + 0.4


def under_canopy(st, M) -> None:
    """The shelters, and what hangs from the roof: name boards, the ways down and the LED boards."""
    import richmond_hall as H
    import richmond_signs as Signs
    import station_open as O
    a, b = canopy_s()
    foot = CEILING - Roof.BEAM_DEEP
    for k, span in enumerate(Roof.SHELTERS):
        Roof.shelter(st, M, f"shelter_{k}", span, MID, PLAT)
    s0, s1 = stair_s()
    channel, under = H.STRIP + Roof.CHANNEL_W / 2, CEILING - Roof.CHANNEL_DEEP
    for k, s in enumerate(c + Roof.COLUMN_EVERY / 2 for c in column_s()[::2]):  # [PHOTO] white boards along the glazed strip, none before the green one
        if not s0 - 8.0 < s < s1 + 2.0 and s + 1.0 < b:
            Signs.strip_boards(st, M, f"name_{k}", s, MID, channel, under, 1 if s < s0 else -1)
    for k, s in enumerate(spaced(a + 20.0, b - 4.0, 36.0)):
        O.edge_boards(st, M, f"led_{k}", s, *ISLAND, foot - 0.42, foot)  # [PHOTO] one over each edge
    for end, s in (("in", a + 1.2), ("out", b - 1.2)):
        for number, side, l in (("1", -1, ISLAND[0] + 1.7), ("2", 1, ISLAND[1] - 1.7)):
            Signs.end_board(st, M, f"trains_{end}_{number}", number, side, s, l, CEILING, foot)
    Signs.way_down(st, M, "exit", s0 - 2.0, MID, under, -1)


def open_half(st, M) -> None:
    """[CABCAM][PHOTO] the open ends either side of the canopy: tall posts with flat lamp heads in pairs and two name boards on each, plates beyond track 2, benches, and a
    grey cabinet north of the canopy."""
    import richmond_signs as Signs
    import station_kit as K
    a, b = canopy_s()
    p0, p1 = plat()
    for end, (s0, s1), posts in (("s", (p0 + 3.0, a - 3.0), POSTS[0]), ("n", (b + 8.0, p1 - 3.0), POSTS[1])):
        open_end(st, M, end, s0, s1, posts)
    for k, s in enumerate(spaced(p0 + 35.0, p1, 32.0)):  # [CABCAM] the first is 4 m ahead of a southbound train at its stop
        Signs.fence_plate(st, M, f"plate_{k}", s, PLATE_L, DECK, 2.95, -1)
    K.box(st, "cabinet", (b + 30.0, b + 31.2), (MID - 0.5, MID + 0.5), (PLAT, PLAT + 1.9), M.cabinet, (1.0, 1.0), drop="z-")  # [CABCAM]
    for name, (s0, s1, l0, l1), top in (("south_room", SOUTH_ROOM, PLAT + 2.6), ("lift", LIFT, 5.6)):  # [CABCAM] 448.4 and 450 s
        Roof.room(st, M, name, (s0, s1), (l0, l1), top, PLAT, kiosk=name == "south_room")


def open_end(st, M, end: str, s0: float, s1: float, posts: tuple[float, ...]) -> None:
    """One open end, from s0 to s1."""
    import richmond_signs as Signs
    import station_kit as K
    import station_open as O
    top = PLAT + POST_H
    for k, s in enumerate(posts):
        for j, l in enumerate(POST_L):
            tag = f"post_{end}{k}_{j}"
            K.cylinder(st, tag, s, l, (PLAT, top), 0.09, M.lamp_post, 12, caps=True)
            K.box(st, f"{tag}_head", (s - 0.35, s + 0.35), (l - 0.6, l + 0.6), (top, top + 0.18), M.lamp_post, (1.0, 1.0))
            K.box(st, f"{tag}_lens", (s - 0.25, s + 0.25), (l - 0.5, l + 0.5), (top - 0.01, top), M.lamp, crisp=True, drop="z+")
            Signs.post_boards(st, M, f"{tag}_board", s, l, PLAT, (-1, 1)[j], 1 if s < STAIR_S[0] else -1)  # [CABCAM] on every post
    for k, s in enumerate(spaced(s0 + 16.0, s1 - 7.0, 30.0)):
        O.bench(st, M, f"bench_{end}{k}", s, MID + 1.0)


def build():
    import richmond_hall as H
    import station_kit as K
    import station_rooftop as R
    K.reset_datablocks(KEY, NAME)
    a, b = gap()
    st = K.Station(KEY, NAME, a, b, centerline=CENTERLINE)
    M = materials()
    H.check(stair_s())
    island(st, M)
    H.way_down(st, M, TEX)  # right after the floor, so the holes cut nothing else
    H.boards(st, M)
    canopy(st, M)
    under_canopy(st, M)
    open_half(st, M)
    richmond_pylon.build(st)
    richmond_shelter.build(st)
    R.bolder(st)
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
    for l in (0.0, O.other_track_l(CENTERLINE, ROOT / "assets" / "sf" / "centerline_red_other.json", sum(plat()) / 2)):
        O.check_clear(st, chunks, l)
    export(chunks)


def people() -> None:
    """data/stations/richmond/people.json for the people on the island."""
    import richmond_hall as H
    import station_down as D
    import station_open as O
    a, b = canopy_s()
    p0, p1 = plat()
    s0, s1 = stair_s()
    lo, hi = MID - STAIR_W / 2 - 0.2, MID + STAIR_W / 2 + 0.2
    obstacles = [(s0 - 0.2, s1 + 0.2, lo, hi), *((x0, x1, MID - 0.65, MID + 0.65) for x0, x1 in Roof.SHELTERS)]  # the stair, the shelters
    half = COLUMN_W / 2
    obstacles += [(s - half, s + half, l - half, l + half) for l in COLUMN_L for s in column_s() if not _in_stair(s, l)]
    obstacles += [(s - 0.2, s + 0.2, l - 0.2, l + 0.2) for row in POSTS for s in row for l in POST_L]
    obstacles += [SOUTH_ROOM, LIFT]
    obstacles.append((b + 30.0, b + 31.2, MID - 0.5, MID + 0.5))  # the cabinet
    O.write_people(KEY, NAME, "island", "left", ISLAND[0], centre=MID, obstacles=obstacles, exits=[
        (s0, 6.45, -1, "down", "stair", None, D.to_landing(H.WAYS["stair"], H.HALL_U[0])), (s0, 8.8, -1, "down", "escalator")])  # richmond_hall.WAYS


def check() -> None:
    """Plain Python: the layout fits the platform and clears the tracks."""
    p0, p1 = plat()
    c0, c1 = canopy_s()
    s0, s1 = stair_s()
    assert p0 < c0 < s0 < s1 < c1 < p1, (c0, s0, s1, c1)
    assert all(c0 < x0 < x1 < LIFT[0] and (x1 < s0 - 8.0 or x0 > s1 + 4.0) for x0, x1 in Roof.SHELTERS)
    assert CEILING - max(Roof.BEAM_DEEP, Roof.EDGE_BELOW) > 4.0, "the roof's beams hang into the train"
    Roof.demo()
    richmond_pylon.check()
    richmond_shelter.check()
    assert ISLAND[0] < COLUMN_L[0] - COLUMN_W and COLUMN_L[1] + COLUMN_W < ISLAND[1]
    print(f"platform {p0:.1f} to {p1:.1f}; canopy {c0:.1f} to {c1:.1f}; stair {s0:.1f} to {s1:.1f}")
    people()
    print("build_station_richmond self-check passed")


if __name__ == "__main__":
    try:
        import bpy  # noqa: F401
    except ImportError:
        check()
    else:
        run()
