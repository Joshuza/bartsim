"""West Oakland station, both side platforms with their canopies, as seen from the cab, built in
Blender. The roofs, the bays behind the platforms, the lifts, stairs and escalators are in
blender/west_oakland_hall.py; the hall and what stands at street level are in blender/west_oakland_street.py.
The aerial structure under it, the other track and the ground around it stay in blender/build_west_oakland.py.

What it makes: the two platforms from 2 m before to 2 m past their ends, exported as
assets/sf/stations/west_oakland.glb in chunks named platforms_west_oakland_sNNNNN_sNNNNN (s0 and s1
in their extras) and registered in assets/sf/models.d/station_west_oakland.json with kind
above_ground and no route, so the Yellow and Red lines both ship it. It is lit by the simulator's
sky and sun, like the rest of the open air; the chunks are not named station_*, which would give
them a reflection probe that captures the station on black and takes away the sky's light.

How to run it, through the heavy slot like every Blender job:
  python3 blender/procedural_textures.py west_oakland            # deck, parapet, column, tactile
  python3 blender/procedural_textures.py west_oakland_station    # ceiling, roof, ribbed wall, brick, floor tile, posters
  /usr/bin/time -l /Applications/Blender.app/Contents/MacOS/Blender --background \\
      --python blender/build_station_west_oakland.py
  python3 blender/build_station_west_oakland.py                  # self-check, plain Python

Station frame: s along assets/sf/centerline_west_oakland.json (the Red Line's centerline has the same
points here), l metres left of the eastbound track's centre, u metres above its top of rail. Our
platform (platform 2, eastbound) is on the right; the westbound track runs OTHER to the left, with
platform 1 beyond it.

Facts, and where they come from:
  [WIKI]    Wikipedia, "West Oakland station": two elevated side platforms; two staircases, one
            escalator and one elevator connect each platform to the lobby at street level near the
            middle of the platforms; opened 1974; architects Kitchen & Hunt.
  [OSM]     OpenStreetMap (data/osm/stations/west_oakland.json, fetched 2026-12-06): the two tracks
            4.1 to 4.3 m apart.
  [CABCAM]  BART's 2025 Cab Cam, Red Line from Millbrae to Richmond (video yYVpPqd66FA): stopped at
            262.5 s and under the canopies at 260.5 s (frames in data/stations/red_survey/west_oakland).
            Measured by the ratio of image slopes from the vanishing point (as build_station_red_oakland):
            the warning strip's inner edge at 0.60 m from its outer one (24 in, which checks the method),
            the parapet's foot 3.3 times as far out as the platform edge, so the platform is 3.9 m wide,
            and the parapet 1.1 m high. Teal posts that bend over at the top, with the name sign on them;
            a stainless cabinet at the platform's back; parapet panels with pilasters.
  [PHOTO]   Commons photos in data/stations/west_oakland/sources.csv: the slatted ceilings; square concrete
            columns near the back, with a red tile floor behind them that runs to the windows; square teal
            lamp posts with flat heads; a teal frame with a train board past the roof's east end; black
            signs naming the directions, green Exit and Elevator signs, red train boards; rows of red
            tile across the floor; stone-sided bins, a low kiosk with a shutter, advertising boards
            between the tracks.
  [LIDAR]   USGS 3DEP point clouds (public domain), heights over the rail in the station's frame: a lamp
            post every 10.8 m over the open parts, heads 6.2 m over the platform; the advertising boards,
            2.0 m over the rail; the wall that swings out from the platform's back to the bay's over
            s 19611.8 to 19616.5 and 19703 to 19706.7. The rest is in west_oakland_hall.py.
  [SRC]     station_open.py: ADA 705, the 42 in guard, BART's 1.66 m edge and 1.07 m platform.
  [ASSUMED] not visible in the frames or photos; chosen to look right.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))
import west_oakland_hall as W  # noqa: E402
from station_spacing import spaced  # noqa: E402
from station_files import platform_ends  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
CENTERLINE = ROOT / "assets" / "sf" / "centerline_west_oakland.json"
NAME, KEY = "West Oakland", "west_oakland"
GLB = ROOT / "assets" / "sf" / "stations" / "west_oakland.glb"
MANIFEST = ROOT / "assets" / "sf" / "models.d" / "station_west_oakland.json"
TEX, TEX2 = ROOT / "data" / "stations" / KEY / "tex_proc", ROOT / "data" / "stations" / KEY / "tex_station"

OTHER = 4.3  # [OSM] the westbound track left of ours (build_west_oakland.OTHER)
EDGE, PLAT = 1.66, 1.07  # [SRC]
WIDTH = 3.9  # [CABCAM] edge to parapet face
PARAPET_H, PANEL = 1.1, 3.0  # [CABCAM] parapet height; panel length as proc_west_oakland.PANEL_M
DECK = -0.42  # the aerial's deck top (build_west_oakland DECK_TOP)
SKIN = WIDTH + 0.25  # the outer face of the platform's wall
TAPER = (19611.8, 19706.7)  # [LIDAR] where the platform's wall begins to swing out to the bay's
COLUMN_EVERY, COLUMN_W, COLUMN_X = 9.0, 0.45, WIDTH - 0.35  # [PHOTO] spacing, width, and place near the platform's back
CAR_M = 21.336  # [SRC] a car's length (station_details.E_LEN); the red tile rows repeat about as often [GUESS]
POLES = (19557.4, 19568.2, 19579.1, 19589.9, 19600.5, 19611.5, 19706.8, 19717.9, 19728.6, 19739.2, 19749.9, 19760.5)  # [LIDAR]
POLE_UP = 6.2  # [LIDAR] the lamp heads' height over the platform
PORTAL_S = 19723.3  # [PHOTO] between the second and third post past the roof
AD_BOARDS = ((19633.2, 19636.9), (19639.9, 19643.6), (19676.0, 19679.7), (19682.9, 19686.6))  # [LIDAR]
# [GUESS] places of the furniture, clear of the stair's guard, the lift's door and the landing to the outer stairs
BENCHES, BENCH_X = (19623.0, 19630.5, 19652.5, 19669.0, 19674.5, 19695.5), 5.0
BINS = (19618.5, 19648.5, 19692.0, 19700.5)  # [PHOTO] one at each end of the roof
KIOSK_S, MAPS = 19626.5, (19632.5, 19671.8, 19697.5)
TRAINS = {-1: ("2", ("Richmond, Antioch,", "Dublin/Pleasanton, Berryessa")), 1: ("1", ("Daly City, Millbrae",))}  # [PHOTO] March 2025
POLE_SIGN, BOARD_UNDER = 2.95, 0.60  # [CABCAM] a name board's middle over the platform; [PHOTO] a hung board's under the slats
TEAL = (0.06, 0.22, 0.23)  # [CABCAM 262.5 s] posts and fascias: sRGB (107, 171, 180) in sun, mid sea green


def side(back_sign: int) -> W.Side:
    """One platform: ours (back_sign -1, on the right) or the westbound one (+1)."""
    track = 0.0 if back_sign < 0 else OTHER
    return W.Side(track, track + back_sign * EDGE, back_sign, "eb" if back_sign < 0 else "wb")


def plat() -> tuple[float, float]:
    return platform_ends(CENTERLINE, NAME)


def gap() -> tuple[float, float]:
    p0, p1 = plat()
    return p0 - 2.0, p1 + 2.0


def columns() -> list[float]:
    """s of the canopy's columns on each platform."""
    return spaced(W.ENDS[0] + COLUMN_EVERY / 2, W.ENDS[1] - 1.0, COLUMN_EVERY)


def log(*a: object) -> None:
    print("[west_oakland_station]", *a, flush=True)


# ================================================================ Blender

def materials():
    import station_kit as K
    m = K.material
    M = SimpleNamespace(
        floor=m("wo_deck", (1, 1, 1), 0.85, tex=TEX / "deck.jpg"),
        parapet=m("wo_parapet", (1, 1, 1), 0.85, tex=TEX / "parapet.jpg"),
        fascia=m("wo_flute", (1, 1, 1), 0.9, tex=TEX2 / "ribbed.jpg"),
        brickwork=m("wo_brickwork", (1, 1, 1), 0.85, tex=TEX2 / "brickwork.jpg"),
        brick=m("wo_floor_tile", (1, 1, 1), 0.6, tex=TEX2 / "floor_tile.jpg"),
        posters=m("wo_posters", (1, 1, 1), 0.4, tex=TEX2 / "posters.jpg"),
        edge=m("wo_edge", (1, 1, 1), 0.85, tex=TEX / "edge.jpg"),
        column=m("wo_column", (1, 1, 1), 0.85, tex=TEX / "column.jpg"),
        yellow=m("wo_tactile", (1, 1, 1), 0.7, tex=TEX / "tactile.jpg"),
        coping=m("wo_coping", (1, 1, 1), 0.7, tex=TEX2 / "coping.jpg"),
        door=m("wo_door_tile", (1, 1, 1), 0.6, tex=TEX2 / "door_tile.jpg"),
        ceiling=m("wo_ceiling", (1, 1, 1), 0.8, tex=TEX2 / "ceiling.jpg"),
        roof=m("wo_roof", (1, 1, 1), 0.5, 0.3, tex=TEX2 / "roof.jpg"),
        fascia_paint=m("wo_teal", TEAL, 0.5),
        beam=m("wo_beam", (0.035, 0.11, 0.105), 0.6),  # [CABCAM 260.5 s] dark green cross beams
        pole=m("wo_pole", TEAL, 0.5),
        glass=m("wo_glass", (0.035, 0.05, 0.055), 0.08, alpha=0.42, double=True),  # [PHOTO] dark from outside, a grey tint from inside
        mullion=m("wo_mullion", (0.022, 0.095, 0.09), 0.5),  # build_west_oakland mullion, linear
        lamp=m("wo_lamp", (1.0, 0.97, 0.90), 0.5, emit=2.0),
        sign=m("wo_sign", (0.92, 0.92, 0.90), 0.5, emit=0.2),
        ink=m("wo_ink", (0.02, 0.02, 0.03), 0.95),  # [CABCAM] near black; a bluer ink shone blue in the sun
        ink_light=m("wo_ink_light", (0.90, 0.90, 0.88), 0.5, emit=0.3),
        blue=m("wo_blue", (0.01, 0.10, 0.36), 0.5, emit=0.2),
        led=m("wo_led", (1.0, 0.08, 0.03), 0.5, emit=2.0),
        trim=m("wo_trim", (0.03, 0.03, 0.03), 0.5),
        steel=m("wo_steel", (0.55, 0.56, 0.57), 0.35, 0.8),
        cabinet=m("wo_cabinet", (0.24, 0.23, 0.21), 0.6),  # [CABCAM] dull brushed metal; a mirror finish read white under the sky
        handrail=m("wo_handrail", (0.50, 0.51, 0.52), 0.35, 0.8),
        stair=m("wo_stair", (0.25, 0.24, 0.22), 0.6),
        dark=m("wo_dark", (0.02, 0.02, 0.02), 0.6),
        bench=m("wo_bench", (0.35, 0.34, 0.32), 0.5),
        granite=m("wo_granite", (0.42, 0.40, 0.38), 0.6),  # [PHOTO] the bins' pale stone sides
        door_blue=m("wo_door_blue", (0.03, 0.10, 0.22), 0.5),  # [PHOTO] the brick building's doors
        tile_red=m("wo_tile_red", (0.22, 0.045, 0.03), 0.6),  # [PHOTO] the rows across the platform
        blue_flat=m("wo_blue_flat", (0.02, 0.09, 0.28), 0.6),
    )
    M.flute = M.fascia  # station_open draws the platform's own outer face in M.fascia
    return M


def one_platform(st, M, H, P: W.Side) -> None:
    """Everything on one platform and behind it. The ways down come after the floor they are cut through."""
    import station_concourse as C
    platform(st, M, P)
    W.canopy(st, M, P)
    W.bay(st, M, P, WIDTH)
    C.cut_openings(st, [W.west_box(P)])
    W.west_stair(st, M, H, P)
    W.east_ways(st, M, H, P)
    W.shed(st, M, P)
    W.tower(st, M, P)
    for k, s in enumerate(columns()):
        W.box(st, P, f"column_up_{k}", (s - COLUMN_W / 2, s + COLUMN_W / 2), (COLUMN_X - COLUMN_W / 2, COLUMN_X + COLUMN_W / 2),
              (PLAT, W.SLATS), M.column, drop="z- z+")
    for k, s in enumerate(spaced(W.ENDS[0] + 2.0, W.ENDS[1] - 2.0, COLUMN_EVERY)):  # [GUESS] lamps between the columns
        for j, x in enumerate((2.2, 5.6)):
            W.box(st, P, f"lamp_{k}_{j}", (s, s + 1.3), (x - 0.08, x + 0.08), (W.SLATS - 0.07, W.SLATS - 0.01), M.lamp, crisp=True, drop="z+")
    signs(st, M, P)
    furniture(st, M, P)


def platform(st, M, P: W.Side) -> None:
    """The slab with its warning strip, the low walls of its open ends, and the red tile marks across it."""
    import station_kit as K
    import station_open as O
    p0, p1 = plat()
    eastbound = P.sgn < 0
    back = P.l(WIDTH)
    O.platform_slab(st, M, f"{P.tag}_platform", (p0, p1), P.edge, back, DECK, W.FOOT, stop=p1, reverse=not eastbound)
    (a, b), near, far = W.ENDS, (p0, TAPER[0]), (TAPER[1], p1)
    for k, (s0, s1) in enumerate((near, far)):
        O.parapet(st, M, f"{P.tag}_parapet_{k}", (s0, s1), back, P.sgn, PARAPET_H, PANEL, 4)
        K.sweep(st, f"{P.tag}_skin_{k}", [(P.l(SKIN), PLAT), (P.l(SKIN), PLAT + PARAPET_H)], s0, s1, M.flute, (P.l(SKIN + 9.0), 1.0), tile=(3.0, 3.0))
    for k, (s0, s1) in enumerate(((TAPER[0], a + 0.3), (TAPER[1], b - 0.3))):  # [LIDAR] the wall swings out to the bay's
        ends = ((s0, SKIN), (s1, W.OUT)) if s0 < s1 else ((s1, W.OUT), (s0, SKIN))
        W.wall(st, P, f"taper_{k}", *ends, (W.FOOT, W.SILL), M.flute, M.column)
        corner = [(s0, WIDTH), (s0, SKIN), (s1, W.IN), (s1, WIDTH)]
        W.face(st, P, f"taper_floor_{k}", [(*c, PLAT) for c in corner], (s0, 4.0, 9.0), M.floor, (3.0, 4.0))
        W.face(st, P, f"taper_under_{k}", [(*c, W.FOOT) for c in corner], (s0, 4.0, -9.0), M.column, (3.0, 3.0))
    for end, s in (("in", p0 + 0.1), ("out", p1 - 0.1)):
        O.end_gate(st, M, f"{P.tag}_gate_{end}", s, P.edge, back)
    for k, s in enumerate(spaced(p0 + CAR_M / 2, p1, CAR_M)):  # [PHOTO] 2017, 2018: a row of red tile from the yellow strip to the parapet
        W.box(st, P, f"mark_{k}", (s - 0.15, s + 0.15), (0.95, WIDTH), (PLAT, PLAT + 0.003), M.tile_red, drop="z-")


def signs(st, M, P: W.Side) -> None:
    """[CABCAM 262.5 s][PHOTO, March 2025] the lit white name boards on the posts and under the roof, the black train boards at the
    roof's ends, the red ones, and the green boards. The symbols point to the elevator and the stairs near the middle."""
    import lit_boards
    import open_signs as H
    import station_open as O
    pole_x, middle = WIDTH + 0.12, sum(W.ENDS) / 2

    def name_board(part: str, s: float, x: float, u: float, **more) -> None:
        lit_boards.board(st, M, f"{P.tag}_{part}", NAME, s, P.l(x), u, to=1 if s < middle else -1, down=True, faces=(-P.sgn,), **more)

    for k, s in enumerate(POLES):
        lamp_post(st, M, P, f"pole_{k}", s, pole_x)
        name_board(f"pole_sign_{k}", s, pole_x - 0.09 - lit_boards.CASE_HALF, PLAT + POLE_SIGN, wires=True)
    for k, s in enumerate((19628.0, 19652.0, 19674.0, 19698.0)):
        name_board(f"glass_sign_{k}", s, W.IN - 0.15, W.SLATS - 0.55, hang=lambda _s, _l: W.SLATS)
    for k, s in enumerate((W.ENDS[0] + 8.0, W.ENDS[1] - 8.0)):
        O.led_board(st, M, f"{P.tag}_led_{k}", s, P.band(0.9, 3.0), W.SLATS - 0.75, W.SLATS)
    portal(st, M, P)
    number, lines = TRAINS[P.sgn]
    for k, s in enumerate((W.ENDS[0] + 1.6, W.ENDS[1] - 1.6)):
        H.trains(st, M, f"{P.tag}_way_{k}", number, lines, s, P.l(2.15), W.SLATS, P.sgn, under=BOARD_UNDER, plane=number == "1")
    for k, (s, board) in enumerate(((19634.5, H.way_out), (19654.0, H.elevator), (19667.5, H.elevator), (19684.5, H.way_out))):
        board(st, M, f"{P.tag}_exit_{k}", s, P.l(4.75), W.SLATS, P.sgn, under=BOARD_UNDER)


def lamp_post(st, M, P: W.Side, name: str, s: float, x: float) -> None:
    """[PHOTO] a square teal post with a short arm to a flat box of a lamp over the platform."""
    top = PLAT + POLE_UP
    W.box(st, P, f"{name}_post", (s - 0.09, s + 0.09), (x - 0.09, x + 0.09), (PLAT, top), M.pole, drop="z-")
    W.box(st, P, f"{name}_arm", (s - 0.04, s + 0.04), (x - 0.5, x - 0.09), (top - 0.16, top - 0.06), M.pole)
    W.box(st, P, f"{name}_head", (s - 0.2, s + 0.2), (x - 1.15, x - 0.45), (top - 0.24, top), M.pole)
    W.box(st, P, f"{name}_lens", (s - 0.15, s + 0.15), (x - 1.1, x - 0.5), (top - 0.25, top - 0.24), M.lamp, crisp=True, drop="z+")


def portal(st, M, P: W.Side) -> None:
    """[PHOTO][CABCAM 261.0 s] the teal frame that carries a train board over the open platform past the roof."""
    import station_open as O
    s, x, top = PORTAL_S, WIDTH + 0.12, PLAT + 3.6
    W.box(st, P, "portal_post", (s - 0.1, s + 0.1), (x - 0.1, x + 0.1), (PLAT, top), M.pole, drop="z-")
    W.box(st, P, "portal_beam", (s - 0.1, s + 0.1), (0.9, x + 0.1), (top, top + 0.2), M.pole)
    O.led_board(st, M, f"{P.tag}_portal_led", s, P.band(1.1, 3.1), top - 0.55, top)


def furniture(st, M, P: W.Side) -> None:
    """What stands on the platform: benches, bins, a shuttered kiosk, the map, and the cabinet by the far wall."""
    import station_kit as K
    import station_open as O
    p0, p1 = plat()
    for k, s in enumerate(BENCHES):
        O.bench(st, M, f"{P.tag}_bench_{k}", s, P.l(BENCH_X))
    for k, s in enumerate(BINS):  # [PHOTO] square, stone sided, with a dark hood
        W.box(st, P, f"bin_{k}", (s - 0.3, s + 0.3), (3.1, 3.7), (PLAT, PLAT + 0.95), M.granite, drop="z-")
        W.box(st, P, f"bin_hood_{k}", (s - 0.25, s + 0.25), (3.15, 3.65), (PLAT + 0.95, PLAT + 1.15), M.trim, drop="z-")
    s, (x0, x1) = KIOSK_S, (5.2, 6.4)  # [PHOTO] low, with a rounded roller shutter
    round_top = [(x0, PLAT), (x0, PLAT + 0.75), (x0 + 0.12, PLAT + 1.08), (x0 + 0.45, PLAT + 1.25), (x1, PLAT + 1.3), (x1, PLAT)]
    K.prism(st, f"{P.tag}_kiosk", [(P.l(x), u) for x, u in round_top], (s - 1.4, s + 1.4), M.cabinet, drop_top=False)
    for k, at in enumerate(MAPS):
        l = P.l(W.IN - 0.2)
        K.box(st, f"{P.tag}_map_frame_{k}", (at - 0.7, at + 0.7), (l - 0.03, l + 0.03), (PLAT + 0.75, PLAT + 2.15), M.trim)
        # its top left corner as the reader on the platform sees it (station_details.map_case would mirror the map)
        K.picture(st, f"{P.tag}_map_{k}", (st.x(at - P.sgn * 0.65), l - P.sgn * 0.035, PLAT + 2.10), (P.sgn * 1.3, 0, 0), (0, 0, -1.3),
                  M.posters, True, (2 / 3, 0.0, 1.0, 1.0))
    O.cabinet(st, M, f"{P.tag}_cabinet", p1 - 45.0 if P.sgn < 0 else p0 + 45.0, P.l(WIDTH), P.sgn)


def adverts(st, M) -> None:
    """[LIDAR][PHOTO] four boards between the tracks, two posters on each side, standing on the deck."""
    import station_kit as K
    mid, (lo, hi) = OTHER / 2, (0.35, 1.98)
    for k, (a, b) in enumerate(AD_BOARDS):
        K.box(st, f"advert_{k}", (a, b), (mid - 0.09, mid + 0.09), (lo, hi), M.trim)
        for j, s in enumerate((a + 0.3, b - 0.3)):
            K.box(st, f"advert_leg_{k}_{j}", (s - 0.05, s + 0.05), (mid - 0.05, mid + 0.05), (DECK, lo), M.trim, drop="z- z+")
        for out in (-1, 1):
            left, run = (a + 0.08, b - a - 0.16) if out < 0 else (b - 0.08, a - b + 0.16)
            K.picture(st, f"advert_face_{k}_{out}", (st.x(left), mid + out * 0.095, hi - 0.08), (run, 0, 0), (0, 0, lo - hi + 0.16), M.posters,
                      True, (0.0, 0.0, 2 / 3, 1.0))


def build():
    import station_down as D
    import station_kit as K
    import west_oakland_street as street
    K.reset_datablocks(KEY, NAME)
    a, b = gap()
    st = K.Station(KEY, NAME, a, b, centerline=CENTERLINE)
    M, H = materials(), D.materials()
    H.lamp, H.glass, H.blue = M.lamp, M.glass, M.blue_flat  # shared, for fewer draw calls
    sides = [side(-1), side(1)]
    for P in sides:
        one_platform(st, M, H, P)
    adverts(st, M)
    street.build(st, M, H, sides, SKIN)
    log(f"modelled {len(st.coll.objects)} objects")
    return st


def export(chunks: list) -> dict:
    import station_details as D
    import station_kit as K
    for c in chunks:  # not station_*: no reflection probe for an open-air station (see the top)
        c.name = c.name.replace("station_", "platforms_", 1)
    import station_open as O
    glb = O.model_path(GLB)
    glb.parent.mkdir(parents=True, exist_ok=True)
    res = K.export_glb(chunks, glb, D.JPEG_QUALITY)
    a, b = gap()
    if glb != GLB:  # a trial build stays out of the game's model list
        log(f"trial build in {glb}: {json.dumps(res)}")
        return res
    MANIFEST.write_text(json.dumps({"url": "sf/stations/west_oakland.glb", "kind": "above_ground", "name": NAME,
                                    "s0": round(a, 2), "s1": round(b, 2)}, indent=1) + "\n")
    assert res["triangles"] < 300_000 and res["mb"] < 20, res
    log(f"wrote {GLB}: {json.dumps(res)}")
    return res


def run() -> None:
    import bpy
    import station_kit as K
    import station_open as O
    bpy.ops.wm.read_factory_settings(use_empty=True)
    st = build()
    a, b = gap()
    chunks = K.bake_chunks(st, O.chunks_of(a, b), ROOT / "data" / "stations" / KEY / "bake", bake=False, bend=True, merge=True)
    O.check_clear(st, chunks, 0.0)
    O.check_clear(st, chunks, OTHER)
    export(chunks)


def people() -> None:
    """data/stations/west_oakland/people.json for the people on both side platforms. s is
    centerline_west_oakland.json's, which centerline_red.json keeps unchanged from s 0."""
    import station_open as O
    p0, p1 = plat()
    obstacles, exits = [], []
    for P in (side(-1), side(1)):
        around = lambda s, x, ds, dx: (s - ds, s + ds, P.l(x) - dx, P.l(x) + dx)  # noqa: E731,B023
        obstacles += [around(s, COLUMN_X, COLUMN_W / 2, COLUMN_W / 2) for s in columns()]
        obstacles += [around(s, WIDTH + 0.12, 0.2, 0.2) for s in POLES]
        obstacles += [around(s, BENCH_X, 1.3, 0.35) for s in BENCHES] + [around(s, 3.4, 0.35, 0.35) for s in BINS]
        obstacles += [around(p1 - 45.0 if P.sgn < 0 else p0 + 45.0, WIDTH - 0.4, 0.6, 0.4), around(KIOSK_S, 5.8, 1.5, 0.7)]
        a, b = W.west_hole()
        obstacles.append((a + 0.6, b + 0.2, *P.band(W.WEST_X[0] - 0.2, W.IN)))
        # the ways go down along the track: dir is the way their top faces
        exits += [(W.WEST_TOP, P.l(sum(W.WEST_X) / 2), -1, -math.degrees(math.atan2(*W.WEST_STEP)), "stair"), (W.EAST_TOP, P.l(sum(W.STAIR_X) / 2), 1, "down", "stair"),
                  (W.EAST_TOP, P.l(sum(W.ESC_X) / 2), 1, "down", "escalator")]
    O.write_people(KEY, NAME, "side", "both", side(-1).edge, far_edge=side(1).edge, back=EDGE + WIDTH, obstacles=obstacles, exits=exits)


def check() -> None:
    """Plain Python: the pieces fit the platform and clear both tracks."""
    p0, p1 = plat()
    W.self_check()
    assert p0 < TAPER[0] < W.ENDS[0] < W.ENDS[1] < TAPER[1] < p1
    for sgn in (-1, 1):
        P = side(sgn)
        assert abs(abs(P.edge - P.track) - EDGE) < 1e-9 and abs(abs(P.l(WIDTH) - P.edge) - WIDTH) < 1e-9
    assert W.EAVE > 4.0 and W.SLATS - 0.28 > 4.0  # the roof's edge and beams clear the train where they reach over the track
    a, b = W.west_hole()
    for s in (*BENCHES, *MAPS, KIOSK_S):  # nothing stands in an opening, at the lift's door or across the landing
        assert not (a - 1.5 < s < b + 1.5 or W.FLARE[1] - 1.0 < s < W.FLARE[2] + 1.0 or W.BOX[0] < s < W.BOX[1]), s
    assert all(abs(s - c) > 0.3 + COLUMN_W / 2 for s in BINS for c in columns()), "a bin stands in a column"
    print(f"platform {p0:.1f} to {p1:.1f}, roof {W.ENDS}, inner stair {W.WEST_TOP:.1f} to {W.west_foot():.1f}, opening to {b:.1f}")
    people()
    print("build_station_west_oakland self-check passed")


if __name__ == "__main__":
    try:
        import bpy  # noqa: F401
    except ImportError:
        check()
    else:
        run()
