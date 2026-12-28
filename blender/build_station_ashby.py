"""Ashby station, the island in its tall underground box as seen from the cab, built and baked in
Blender.

What it makes: the box from 20 m before to 20 m past the platform (STATION_BOX_M, where the tunnels
take over); its walls of pale panels lit from a cove at their top, a dark ledge over them, and set back
over the ledge the concrete walls up to the low ribbed vault, with a lamp line between each pair of ribs,
all a slab under the street; the decks over the platform's middle with the two climbs, the windows and
the fare hall (ashby_mezzanine.py); the low ceiling, the room and the passages at each end
(ashby_ends.py); the island with its tan tiles, star-armed lamp posts carrying the name boards, block
benches and LED boards. Baked with Cycles lamps as 12th Street (build_station_red_oakland.py) and
exported as assets/sf/stations/red_ashby.glb in chunks station_ashby_sNNNNN_sNNNNN, registered in
assets/sf/models.d/station_red_ashby.json (kind station, route red).

How to run it, through the heavy slot like every Blender job:
  python3 blender/procedural_textures.py ashby
  /usr/bin/time -l /Applications/Blender.app/Contents/MacOS/Blender --background \\
      --python blender/build_station_ashby.py [-- --no-bake]
  python3 blender/build_station_ashby.py        # self-check, plain Python

Station frame: s along assets/sf/centerline_red.json, l metres left of the Richmond-bound track, u
metres above its top of rail.

Facts, and where they come from:
  [WIKI]    Wikipedia, "Ashby station": underground in a cut-and-cover box under Adeline Street; one
            island platform between two tracks, the fare mezzanine over one end.
  [CABCAM]  BART's 2025 Cab Cam, Red Line from Millbrae to Richmond (yYVpPqd66FA), 360.5 to 363.5 s
            (data/stations/red_survey/ashby): tall pale grey panels on the wall right of our
            track with a lamp cove along their top and "Ashby" boards, dark concrete over them, a
            ceiling of deep ribs with a lamp line between each pair, the island on the left with
            lamp posts whose arms fan out, blue and white name boards on them, block benches.
  [PHOTO]   Commons, data/reference/stations/ashby/SOURCES.md: "Ashby station platform, March 2018", "... May 2015"
            (the tiles, the posts, the benches, the panels with a dark gap under them; the lamps sit up
            between the ribs over the middle of the island), "Ashby station from mezzanine, December
            2010" (the wide ledge over the panels, the walls set back behind it).
  [SRC]     station_open.py: BART's 1.66 m edge and 1.07 m platform; tunnel_common.py: the tunnel box
            (BOX_LEFT, BOX_RIGHT, BOX_TOP) the headwalls open onto.
  [ASSUMED] not visible in the frames or photos; chosen to look right. The other track stays where
            centerline_red_other.json lays it, which makes the island 8.5 m wide. The photos give about 6.8 m.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))

import ashby_ends as E  # noqa: E402
import ashby_mezzanine as W  # noqa: E402
from station_spacing import spaced  # noqa: E402
from station_files import platform_ends, write_station  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
CENTERLINE = ROOT / "assets" / "sf" / "centerline_red.json"
OTHER_LINE = ROOT / "assets" / "sf" / "centerline_red_other.json"
NAME, KEY, GLB_NAME = "Ashby", "ashby", "red_ashby"
TEX = ROOT / "data" / "stations" / KEY / "tex_proc"

EDGE, PLAT = 1.66, 1.07  # [SRC]
BOX_M = 20.0  # [SRC] tunnel_common.STATION_BOX_M
BOX_LEFT, BOX_RIGHT, BOX_TOP = 2.75, -2.25, 4.45  # [SRC] tunnel_common: the tunnel box round a track
DECK = -0.45  # the trackbed, just under the track model's slab (-0.42)
WALL_OUT = 2.15  # [CABCAM] the panels stand about 2.05 m from the track's middle, their cove's board 1.8 m
PANEL_TOP = PLAT + 2.4  # [CABCAM, PHOTO] the panels and their cove
COVE_OUT = 0.35  # the cove's board and the ledge over it stand this far off the wall behind the panels
LEDGE = PLAT + 3.15  # [PHOTO] December 2010: the top of the dark ledge over the panels
LOUVRE_U = (PANEL_TOP + 0.27 + LEDGE) / 2  # the middle of the ledge's face
UPPER_BACK = 0.55  # [PHOTO] the same: the walls over the ledge stand about a metre behind its face
PANEL_OFF = 0.10  # [ASSUMED] the panels stand this far off the concrete wall
# The street stands at least 9.3 m over our rail here (the lidar ground), and the vault's
# crown stays a slab under it (K.check_built).
CEILING = PLAT + 7.2  # [PHOTO] the crown, as high as the slab allows
RIB_EVERY, RIB_DEEP, RIB_W = 1.05, 0.45, 0.22  # [PHOTO March 2018] 1.06 m (1.04 to 1.08, ribs.py in data/stations/climbs_1215/ashby), four bays to a lamp; [ASSUMED] sizes
LAMP_PITCH, LAMP_HALF = 4.2, 4.0  # [CABCAM] the vault's lamps, read off f0728 with the camera's focal length: 4.2 m apart, 8 m long
SPRING = PLAT + 6.35  # [PHOTO] a low arch, its ribs just over the windows
PANEL_FOOT = PLAT - 0.35  # [PHOTO] the panels stop a little under the platform, over a dark ledge
END_LED = 5.0  # [PHOTO] the end boards hang a few metres in from the platform's end
POST_EVERY, END_POST, POST_TOP = 10.9, 13.0, PLAT + 4.3  # [CABCAM] the stop at 364 s; its door pads, half a car (10.67 m) apart, give the scale
BENCHES = (-5.0, -2.15, 2.15, 5.0)  # [CABCAM] the same frame: four benches round a post, metres from it
BENCH, BENCH_FOOT, SEAT = 0.92, 0.61, 0.45  # [CABCAM, PHOTO March 2018] a square stone slab on a smaller hollow foot
LAMP_EVERY, COVE_EVERY = LAMP_PITCH, 2.1  # bake lamps along the box; [CABCAM] the pools of light on the panels are about 2 m apart
WHITE = (1.0, 0.96, 0.90)  # fluorescent, as build_station_red_oakland.py
COVE_WHITE = (0.88, 1.0, 0.84)  # [CABCAM] the wall lamps are greener than the others
LIGHT = 2.2  # strength of the baked light (station_kit gives 4): [CABCAM] fitted to the film's floor, panels and ceiling beside its track bed
FLOOR_TILE = (24 * 0.1524,) * 2  # proc_ashby.FLOOR_M
PANEL_TILE = 2.4  # proc_ashby: two panels of 1.2 m to a picture
PLATE_EVERY = 13.2  # [CABCAM] the white name plates on the panels, measured at 361.5 and 362.5 s
CEILING_W, COVE_W, POST_W, UP_W = 105.0, 85.0, 120.0, 8.0  # fitted to the Cab Cam's floor, (174, 159, 126), and panels, (117, 124, 113)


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
    (a, b), (p0, p1) = gap(), plat()
    return SimpleNamespace(sb=sb, right=right, left=left, mid=(right + left) / 2, wall_r=-WALL_OUT, wall_l=sb + WALL_OUT,
                           up_r=-WALL_OUT - UPPER_BACK, up_l=sb + WALL_OUT + UPPER_BACK, a=a, b=b, p0=p0, p1=p1, plat=PLAT, deck=DECK,
                           ledge=LEDGE, crown=CEILING, box=(BOX_LEFT, BOX_RIGHT, BOX_TOP), tile=FLOOR_TILE)


def vault(L, drop: float = 0.0, n: int = 24) -> list[tuple[float, float]]:
    """The vault's section from wall to wall, SPRING at the walls to CEILING at the middle, lowered by drop."""
    w0, w1 = L.up_r, L.up_l
    return [(w0 + (w1 - w0) * k / n, SPRING + (CEILING - SPRING) * math.sin(math.pi * k / n) - drop) for k in range(n + 1)]


def post_rows() -> tuple[list[float], list[float]]:
    """The lamp posts from each end of the platform toward the mezzanine."""
    p0, p1 = plat()
    low, high = W.lamp_free()
    return ([p0 + d for d in spaced(END_POST, low - POST_EVERY / 2 - 1.0 - p0, POST_EVERY)],  # the board past a post too
            [p1 - d for d in spaced(END_POST, p1 - high, POST_EVERY)])


def posts() -> list[float]:
    return sorted(sum(post_rows(), []))


def log(*a: object) -> None:
    print("[ashby]", *a, flush=True)


# ================================================================ Blender

def materials():
    import station_kit as K
    m = K.material
    return SimpleNamespace(
        floor=m("as_floor", (0.856, 0.786, 0.910), 0.24, tex=TEX / "floor.jpg"),  # [PHOTO] March 2018 platform: warmer, darker quarry tile
        coping=m("as_coping", (1, 1, 1), 0.6, tex=TEX / "coping.jpg"),
        yellow=m("as_tactile", (1, 1, 1), 0.7, tex=TEX / "tactile.jpg"),
        door=m("as_door_tile", (1, 1, 1), 0.6, tex=TEX / "door_tile.jpg"),
        edge=m("as_edge", (1, 1, 1), 0.85, tex=TEX / "concrete.jpg"),
        fascia=m("as_concrete", (1, 1, 1), 0.9, tex=TEX / "concrete.jpg"),
        parapet=m("as_parapet", (1, 1, 1), 0.9, tex=TEX / "concrete.jpg"),
        panels=m("as_panels", (1, 1, 1), 0.4, 0.3, tex=TEX / "panels.jpg"),
        ceiling=m("as_ceiling", (1, 1, 1), 0.85, tex=TEX / "ceiling.jpg"),
        bed=m("as_bed", (0.11, 0.10, 0.09), 0.95),
        slats=m("as_slats", (1, 1, 1), 0.7, tex=TEX / "slats.jpg"),
        reveal=m("as_reveal", (1, 1, 1), 0.85, tex=TEX / "reveal.jpg"),
        corrugated=m("as_corrugated", (1, 1, 1), 0.9, tex=TEX / "corrugated.jpg"),
        ledge=m("as_ledge", (0.075, 0.066, 0.055), 0.9),  # [PHOTO] December 2010: dark and dusty
        window=m("as_window", (0.42, 0.66, 1.0), 0.1, emit=0.95),  # [PHOTO] daylight, bluer than the lamps
        bar=m("as_bar", (0.16, 0.18, 0.21), 0.5, 0.3),
        dark_glass=m("as_dark_glass", (0.02, 0.035, 0.05), 0.06),
        tiles=m("as_wall_tiles", (0.505, 0.417, 0.409), 0.5, tex=TEX / "floor.jpg"),  # [PHOTO] the floor's quarry tile at the old wall colour
        exit=m("as_exit", (0.02, 0.30, 0.14), 0.5, emit=0.6),  # [PHOTO] green Exit boards
        ink_light=m("as_ink_light", (0.90, 0.92, 0.90), 0.5, emit=1.0),
        sign_dark=m("as_sign_dark", (0.02, 0.02, 0.025), 0.5),
        glass=m("as_glass", (0.55, 0.65, 0.70), 0.08, alpha=0.3, double=True),
        mullion=m("as_mullion", (0.03, 0.03, 0.035), 0.5),
        lamp=m("as_lamp", (1.0, 0.97, 0.90), 0.5, emit=4.0),  # lamps at 4 for the bloom
        tube=m("as_tube", (1.0, 0.97, 0.90), 0.5, emit=1.4),  # the ceiling's long lamps: at 4 their glow ran together far off and hid the ribs
        sign=m("as_sign", (0.84, 0.91, 1.0), 0.5, emit=0.8),  # [CABCAM] the post boards shine, a little bluer than the lamps; under 1, or the game adds a halo
        plate=m("as_plate", (0.86, 0.87, 0.87), 0.5, emit=0.45),  # [CABCAM] the wall plates are painted, not lit
        blue=m("as_blue", (0.05, 0.16, 0.45), 0.5, emit=0.3),
        cove=m("as_cove", (0.52, 0.52, 0.49), 0.6),  # [CABCAM] the white board over the panels
        kerb=m("as_kerb", (1, 1, 1), 0.9, tex=TEX / "kerb.jpg"),
        room_door=m("as_room_door", (0.30, 0.31, 0.30), 0.5),
        call_red=m("as_call_red", (0.45, 0.02, 0.015), 0.5),
        exit_red=m("as_exit_red", (0.9, 0.05, 0.03), 0.5, emit=0.85),  # [CABCAM] the red light over the end room's door
        gate=m("as_gate", (0.86, 0.86, 0.83), 0.5),  # [CABCAM] the white gates beside the end rooms
        danger=m("as_danger", (0.72, 0.05, 0.03), 0.5),  # BART's red DANGER plate on them
        ink=m("as_ink", (0.02, 0.04, 0.12), 0.5),
        led=m("as_led", (1.0, 0.08, 0.03), 0.5, emit=0.35),  # [CABCAM] the boards read as small dark boxes (line audit)
        frame=m("as_frame", (0.10, 0.065, 0.05), 0.5),  # [PHOTO] the brown steel of the sign frames
        trim=m("as_trim", (0.03, 0.03, 0.03), 0.5),
        steel=m("as_steel", (0.52, 0.53, 0.54), 0.35, 0.4),
        parapet_steel=m("as_parapet_steel", (0.31, 0.26, 0.20), 0.38, 0.3),  # [PHOTO] October 2012: brushed, dull and brown; fully metal it mirrored the dark box
        handrail=m("as_handrail", (0.17, 0.135, 0.10), 0.55, 0.2),  # [PHOTO] dark rails
        stair=m("as_stair", (0.45, 0.45, 0.46), 0.5, 0.6),
        dark=m("as_dark", (0.02, 0.02, 0.02), 0.95),
        bench=m("as_bench", (0.30, 0.295, 0.28), 0.85),
        pole=m("as_pole", (0.72, 0.73, 0.74), 0.35, 0.2),  # fully metal it mirrored the dark box and vanished (line audit)
    )


def _side_wall(st, M, side: str, w: float, up: float, sgn: int, s: tuple[float, float], v: tuple[float, float]) -> None:
    """One wall over the stretch s: kerb, panels, cove and ledge, and over v the wall behind the ledge up to the vault."""
    import station_kit as K
    look = (w + sgn * 3.0, 2.0)
    # [PHOTO] March 2018: flat panels over a concrete kerb; they only look bowed through the Cab Cam's wide lens
    K.sweep(st, f"panels_{side}", [(w + sgn * PANEL_OFF, PANEL_FOOT), (w + sgn * PANEL_OFF, PANEL_TOP)], *s, M.panels, look, tile=(PANEL_TILE, PANEL_TOP - PANEL_FOOT + 0.02))
    K.sweep(st, f"kerb_{side}", [(w + sgn * 0.12, DECK), (w + sgn * 0.12, PANEL_FOOT), (w, PANEL_FOOT)], *s, M.kerb, look, tile=(3.0, 1.5))
    # [CABCAM] a white board hides the lamps that wash down the panels; [PHOTO] December 2010: a wide dark ledge over it
    face = w + sgn * COVE_OUT
    K.sweep(st, f"cove_{side}", [(face - sgn * 0.02, PANEL_TOP - 0.03), (face, PANEL_TOP - 0.03), (face, PANEL_TOP + 0.27)], *s, M.cove, (w + sgn * 3.0, PANEL_TOP + 1.0), tile=(3.0, 1.0))
    K.sweep(st, f"cove_{side}_back", [(w, PANEL_TOP - 0.05), (w, LEDGE)], *s, M.cove, look, tile=(3.0, 1.0))
    K.sweep(st, f"ledge_{side}", [(face, PANEL_TOP + 0.27), (face, LEDGE), (up, LEDGE)], *s, M.ledge, (w + sgn * 3.0, LEDGE + 3.0), tile=(3.0, 1.0))
    K.long_box(st, f"cove_{side}_lamp", s, tuple(sorted((w + sgn * 0.08, w + sgn * 0.30))), (PANEL_TOP + 0.20, PANEL_TOP + 0.24), M.lamp, crisp=True)
    bracket = K.box(st, f"cove_{side}_bracket", (s[0] + 0.58, s[0] + 0.62), tuple(sorted((w + sgn * PANEL_OFF, w + sgn * 0.22))), (PANEL_TOP - 0.03, PANEL_TOP + 0.04), M.trim)
    K.array(bracket, int((s[1] - s[0]) / (PANEL_TILE / 2)), PANEL_TILE / 2)  # [PHOTO] one to a panel
    for k in range(3):  # [CABCAM] louvres in the ledge's face
        u = LOUVRE_U + 0.11 * (k - 1)
        K.long_box(st, f"louvre_{side}_{k}", s, tuple(sorted((face, face + sgn * 0.02))), (u - 0.025, u + 0.025), M.dark, (3.0, 0.1))
    # [PHOTO] "Walkways to platform": the wall beside our track is finely ribbed
    skin, tile = (M.corrugated, (2.0, 2.0)) if side == "r" else (M.fascia, (3.0, 1.5))
    pieces = [(s[0], v[0], LEDGE, E.SLAB), (v[1], s[1], LEDGE, E.SLAB), *W.wall_pieces(side, *v, LEDGE, SPRING)]
    for k, (s0, s1, u0, u1) in enumerate(pieces):
        K.sweep(st, f"wall_{side}_{k}", [(up, u0), (up, u1)], s0, s1, skin, look, tile=tile, v_origin=LEDGE - u0)


def vault_span(L) -> tuple[float, float]:
    """[CABCAM] the vault stops at a headwall a little before each end of the platform."""
    return L.p0 + E.VAULT_IN, L.p1 - E.VAULT_IN


def box_shell(st, M, L) -> None:
    """Bed, the walls with their panels, cove and ledge, and the ribbed vault between the two headwalls."""
    import station_kit as K
    a, b = vault_span(L)
    K.sweep(st, "bed", [(L.wall_l, DECK), (L.wall_r, DECK)], L.a, L.b, M.bed, (5.0, 3.0), tile=(3.0, 3.0))
    lit = (L.p0 - E.PANELS_OUT, L.p1 + E.PANELS_OUT)
    _side_wall(st, M, "r", L.wall_r, L.up_r, 1, lit, (a, b))
    _side_wall(st, M, "l", L.wall_l, L.up_l, -1, lit, (a, b))
    # [CABCAM] f0724 to f0728: a low vault springing from the walls, ribs arching across it with a lamp
    # line along each, all under the street (CEILING)
    K.sweep(st, "vault", vault(L), a, b, M.ceiling, (L.mid, 0.0), tile=(2.0, 2.0))
    section = [*vault(L, RIB_DEEP, 16), *reversed(vault(L, -0.05, 16))]
    K.array(K.prism(st, "rib", section, (a + 0.6, a + 0.6 + RIB_W), M.ceiling), int((b - a - 1.0) / RIB_EVERY), RIB_EVERY)
    # [CABCAM] the lamps lie between the ribs, over the island, and hang a little under them: at 361.5 s 0.19 to 0.25 m of
    # each still shows 17 and 31 m away, where a lamp higher up would hide behind the next rib
    low, high = ([(l, u) for l, u in vault(L, drop, 48) if abs(l - L.mid) < LAMP_HALF] for drop in (RIB_DEEP + 0.05, RIB_DEEP - 0.13))
    lamp = K.prism(st, "rib_lamp", [*low, *reversed(high)], (a + 1.33, a + 1.48), M.tube)
    lamp["crisp"] = True
    K.array(lamp, int((b - a - 2.0) / LAMP_PITCH) + 1, LAMP_PITCH)


def island(st, M, L) -> None:
    import ashby_signs as AS
    import station_kit as K
    import station_open as O
    p0, p1 = plat()
    O.platform_slab(st, M, "island_r", (p0, p1), L.right, L.mid, DECK, None, stop=p1, floor_tile=FLOOR_TILE)
    O.platform_slab(st, M, "island_l", (p0, p1), L.left, L.mid, DECK, None, stop=p1, reverse=True, floor_tile=FLOOR_TILE)
    # the island's ends run on to the end rooms, with gates beside them (ashby_ends.py)
    for k, s in enumerate(posts()):  # [CABCAM] f0728: a thin steel post, a flat X of four lamps on top, a white lit sign across it
        K.cylinder(st, f"post_{k}", s, L.mid, (PLAT, POST_TOP), 0.06, M.pole, 12, caps=True)
        K.cylinder(st, f"post_{k}_foot", s, L.mid, (PLAT, PLAT + 0.10), 0.16, M.pole, 12, caps=True)
        for j in range(4):
            t = math.pi / 4 + math.pi * j / 2
            arm = K.pipe(st, f"post_{k}_arm_{j}", [(st.x(s), L.mid, POST_TOP), (st.x(s + 1.2 * math.cos(t)), L.mid + 1.2 * math.sin(t), POST_TOP + 0.12)], 0.06, M.lamp)
            arm["crisp"] = True  # a part with baked light loses its own glow: the arms stood there as white sticks
        AS.post_boards(st, M, f"post_{k}_name", s, L.mid, PLAT, 1 if s < W.MIDDLE else -1)
        K.box(st, f"post_{k}_call", (s - 0.09, s + 0.09), (L.mid - 0.12, L.mid + 0.12), (PLAT + 2.2, PLAT + 2.4), M.call_red)  # [CABCAM] a red call box under the boards
    # The LED boards hang in pairs, one over each half of the island, each for the track beside it; none hangs over the
    # middle. The pairs at the escalators are on the mezzanine's frames (ashby_mezzanine.py _sign_frame).
    # [PHOTO] "Ashby station platform from escalator, March 2018": a pair near the north end, lit over the Richmond
    # side. [ASSUMED] the south end the same, which no photo shows.
    for end, s in (("south", p0 + END_LED), ("north", p1 - END_LED)):
        for k, off in enumerate((-1, 1)):
            O.led_board(st, M, f"led_{end}_{k}", s, tuple(sorted((L.mid + off * 1.2, L.mid + off * 2.9))), PLAT + 2.6, CEILING)
    for k, s in enumerate(benches()):
        _bench(st, M, f"bench_{k}", s, L.mid)
    for k, s in enumerate(spaced(p0 + 6.0, p1 - 5.0, PLATE_EVERY)):
        for side, w, sgn in (("r", L.wall_r, 1), ("l", L.wall_l, -1)):
            # [CABCAM] white plates at the height of the driver's eyes, just proud of the panels
            AS.wall_plate(st, M, f"wall_name_{side}_{k}", s, w + sgn * PANEL_OFF, sgn, PLAT)
            # [CABCAM] and small dark ones among the louvres
            AS.ledge_board(st, M, f"beam_name_{side}_{k}", s - 1.5, w + sgn * (COVE_OUT + 0.02), sgn, LOUVRE_U)


def bake_lights(st, L) -> None:
    """Real lamps for the Cycles bake only: an area lamp under each lamp line in the ceiling, a point
    lamp in each wall's cove, and one at each post's fan."""
    import station_kit as K
    a, b = vault_span(L)
    for s in spaced(a + 1.4, b, LAMP_EVERY):
        K.bake_lamp(st, f"L_ceiling_{s:.0f}", "AREA", (st.x(s), L.mid, CEILING - 0.1), CEILING_W, WHITE,
                    shape="RECTANGLE", size=0.3, size_y=(L.wall_l - L.wall_r) / 2)  # under the vault's crown
        # the lamp line hangs under the ribs, so it lights the ceiling too; the area lamp above only shines down
        K.bake_lamp(st, f"L_up_{s:.0f}", "POINT", (st.x(s), L.mid, CEILING - RIB_DEEP - 0.3), UP_W, WHITE, shadow_soft_size=0.5)
    for s in spaced(L.p0 - E.PANELS_OUT + 1.0, L.p1 + E.PANELS_OUT, COVE_EVERY):
        for name, w, sgn in (("r", L.wall_r, 1), ("l", L.wall_l, -1)):
            K.bake_lamp(st, f"L_cove_{s:.1f}_{name}", "POINT", (st.x(s), w + sgn * 0.24, PANEL_TOP + 0.12), COVE_W, COVE_WHITE, shadow_soft_size=0.06)
    for s in posts():
        K.bake_lamp(st, f"L_post_{s:.0f}", "POINT", (st.x(s), L.mid, POST_TOP + 0.2), POST_W, WHITE, shadow_soft_size=0.4)


def build():
    import station_kit as K
    K.reset_datablocks(KEY, NAME)
    a, b = gap()
    st = K.Station(KEY, NAME, a, b, centerline=CENTERLINE)
    M = materials()
    L = layout()
    box_shell(st, M, L)
    E.build(st, M, L)
    W.build(st, M, L)
    island(st, M, L)
    bake_lights(st, L)
    log(f"modelled {len(st.coll.objects)} objects; island {L.right:.2f} to {L.left:.2f}")
    return st


def export(chunks: list) -> dict:
    return write_station(chunks, GLB_NAME, NAME, gap(), log, open_air=False, most_mb=40)


def chunk_bounds() -> list[float]:
    """The pieces that have a light picture each, shorter round the mezzanine, where there is most to light."""
    (a, b), (p0, _) = gap(), plat()
    return [a, *(p0 + x for x in (20.0, 60.0, 81.5, 104.0, 133.0, 160.0, 204.0)), b]


def run(argv: list[str]) -> None:
    import bpy
    import station_kit as K
    import station_open as O
    bpy.ops.wm.read_factory_settings(use_empty=True)
    st = build()
    chunks = K.bake_chunks(st, chunk_bounds(), ROOT / "data" / "stations" / KEY / "bake", bake="--no-bake" not in argv,
                           size=2048, samples=48, blur=2, bend=True, merge=True, light_only=True, min_used=0.2)
    for m in {m for o in chunks for m in o.data.materials if m and m.get("baked_light")}:
        m["baked_light"] = LIGHT
    L = layout()
    for l in (0.0, L.sb):
        O.check_clear(st, chunks, l)
    export(chunks)
    K.check_built(O.model_path(ROOT / "assets" / "sf" / "stations" / f"{GLB_NAME}.glb"))


def benches() -> list[float]:
    """[CABCAM] 361.0 to 364.0 s: a group round the second post from the end, the next one three posts on. [GUESS] The south end alike."""
    return sorted([s + d for row in post_rows() for s in row[1::3] for d in BENCHES] + W.benches())


def _bench(st, M, name: str, s: float, l: float) -> None:
    """A slab on two feet that stand on a low plinth; the gap between the feet runs along the platform."""
    import station_kit as K
    half, foot, thick = BENCH / 2, BENCH_FOOT / 2, 0.14
    K.bevelled(K.box(st, name, (s - half, s + half), (l - half, l + half), (PLAT + SEAT - 0.10, PLAT + SEAT), M.bench), 0.01)
    K.box(st, f"{name}_plinth", (s - foot, s + foot), (l - foot, l + foot), (PLAT, PLAT + 0.10), M.bench, drop="z-")
    for side in (-1, 1):
        K.box(st, f"{name}_foot_{side}", (s - foot, s + foot), tuple(sorted((l + side * foot, l + side * (foot - thick)))),
              (PLAT + 0.10, PLAT + SEAT - 0.10), M.bench, drop="z- z+")


def people() -> None:
    """data/stations/ashby/people.json for the people on the island."""
    import station_open as O
    L = layout()
    obstacles = W.obstacles(L) + [(s - 0.3, s + 0.3, L.mid - 0.3, L.mid + 0.3) for s in posts()]
    obstacles += [(s - BENCH / 2, s + BENCH / 2, L.mid - BENCH / 2, L.mid + BENCH / 2) for s in benches()]
    O.write_people(KEY, NAME, "island", "left", L.right, centre=L.mid, obstacles=obstacles,
                   exits=[(W.FEET[c], L.mid + off, W.RISES[c], "up", "escalator") for c in W.FEET for off in W.ESCALATORS[c]]
                   + [(W.TOPS[c] - W.RISES[c] * W.RISERS * 11 * 0.0254, L.mid, W.RISES[c], "up", "stair") for c in W.FEET if len(W.ESCALATORS[c]) > 1])


def check() -> None:
    """Plain Python: the layout fits the platform and clears the tracks."""
    p0, p1 = plat()
    L = layout()
    assert 7.5 < L.left - L.right < 9.0, (L.right, L.left)
    W.self_check()
    E.self_check(L)
    assert WALL_OUT - COVE_OUT > 1.62 + 0.1, "the cove's board stays clear of the trains"
    assert abs((p0 + p1) / 2 - W.MIDDLE) < 0.1 and CEILING - RIB_DEEP > 4.3 and PLAT + 3.1 + 0.5 < CEILING - RIB_DEEP
    for track in (0.0, L.sb):  # the ribs clear the car over each track (3.2 m wide, 4.0 m high)
        assert all(u > 4.0 for l, u in vault(L, RIB_DEEP) if abs(l - track) < 1.62 + 0.8), track
    assert vault(L, RIB_DEEP)[0][1] > W.HEAD, "the ribs end over the windows"
    assert len(posts()) > 8 and all(p0 < s < p1 for s in posts())
    assert len(benches()) == 16 and not any(a < s < b for s in benches() for a, b, _, _ in W.obstacles(L))
    assert min(abs(s - x) for s in benches() for x in posts()) > BENCH / 2 + 0.5
    import station_kit as K
    glb = ROOT / "assets" / "sf" / "stations" / f"{GLB_NAME}.glb"
    if glb.exists():  # the built model, every vertex (station_ground.check_built)
        K.check_built(glb)
    print(f"platform {p0:.1f} to {p1:.1f}; island {L.right:.2f} to {L.left:.2f}; southbound at l {L.sb:.2f}; posts {len(posts())}")
    people()
    print("build_station_ashby self-check passed")


if __name__ == "__main__":
    try:
        import bpy  # noqa: F401
    except ImportError:
        check()
    else:
        run(sys.argv)
