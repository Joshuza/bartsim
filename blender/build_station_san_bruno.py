"""San Bruno station, the island under its concrete vault as seen from the cab, built in Blender.

What it makes: the box from 20 m before to 20 m past the platform (STATION_BOX_M, where the tunnels
take over) with its two tiers of ribbed metal walls; the deep concrete arches across it under the
street, one every 35 ft, with three openings to the sky (san_bruno_roof.py) and the 107 m long station hall over the
middle (san_bruno_hall.py); the island with its tiled floor, the steel channels over both
edges that carry the lamps and name signs, the cross channels hung from the arches, the stairs and
escalator, the service room at each end, and the headwalls round the tunnel mouths. Exported as assets/sf/stations/red_san_bruno.glb in chunks named
station_san_bruno_sNNNNN_sNNNNN and registered in assets/sf/models.d/station_red_san_bruno.json
(kind station, route red). Its light is baked: the lamp lines under the edge beams, and daylight
through the court and between the arches as sky-blue area lamps, because the centerline counts the
stretch as tunnel (OpenStreetMap), so the simulator's sun and sky would leave it dark. Its
chunks are named station_san_bruno_sNNNNN_sNNNNN, as the other baked stations.

How to run it, through the heavy slot like every Blender job:
  python3 blender/procedural_textures.py san_bruno
  /usr/bin/time -l /Applications/Blender.app/Contents/MacOS/Blender --background \\
      --python blender/build_station_san_bruno.py
  python3 blender/build_station_san_bruno.py        # self-check, plain Python

Station frame: s along assets/sf/centerline_red.json, l metres left of the Richmond-bound track, u
metres above its top of rail.

Facts, and where they come from:
  [OPAC]    the station's structural engineers (https://opacengineers.com/projects/BARTSanBruno): one platform
            below grade between two tracks, the concourse at grade over it, an open air roof above.
  [WIKI]    Wikipedia, "San Bruno station": below grade under the Tanforan shopping centre's edge; an
            island platform and two tracks.
  [OSM]     OpenStreetMap (data/osm/stations/san_bruno.json, fetched 2026-12-06): the platform in
            three parts, the middle one under the station (layer -1) and an open court south of it (layer 0).
  [LIDAR]   USGS 3DEP points (data/stations/signs_1215/san_bruno_rail_heights.md): where the openings are, the street 8.6 m
            over the rail, the hall and its roofs.
  [CABCAM]  BART's 2025 Cab Cam, Red Line from Millbrae to Richmond (yYVpPqd66FA), 52 to 53.5 s
            (data/stations/red_survey/san_bruno), and Millbrae to Richmond's way back (75uZBphGvhE),
            374 to 376 s. Both stops (data/stations/audit_1213/cc1080/sb_n.jpg and sb_s.jpg): silver
            ribbed panels in two tiers with a flat rail between, about 0.9 m over the camera; deep
            arches that spring at the walls a little over 5 m up, slabs over some bays and sky over
            others; grey channels over the edges with separate lamp lenses, cross channels hung from
            the arches on white posts; a striped service room with a blue double door at the end.
  [PHOTO]   Commons, Category:San Bruno station (BART): "BART-sanbruno-platform.jpg", "San Bruno
            platform 2019.jpg", "Train at San Bruno BART station, September 2017.jpg" (the vault, the
            dark edge beams with lamp lines and "San Bruno" boards, grey portal frames, light and dark
            grey floor tiles), "Platforms of San Bruno BART station 20260813.jpg" and "South end of San
            Bruno station platform, June 2018.JPG" (the stair and escalator up from the court under the
            station hall's arch).
  [SRC]     station_open.py: BART's 1.66 m edge and 1.07 m platform; tunnel_common.py: the tunnel box
            the headwalls open onto.
  [ASSUMED] not visible in the frames or photos; chosen to look right.
"""
from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))

import san_bruno_hall as W  # noqa: E402
import san_bruno_inside as I  # noqa: E402
import san_bruno_outside as E  # noqa: E402
import san_bruno_roof as R  # noqa: E402
import san_bruno_signs as Signs  # noqa: E402
import san_bruno_south as South  # noqa: E402
import wall_names  # noqa: E402
from station_spacing import spaced  # noqa: E402
from station_files import platform_ends, write_station  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
CENTERLINE = ROOT / "assets" / "sf" / "centerline_red.json"
OTHER_LINE = ROOT / "assets" / "sf" / "centerline_red_other.json"
NAME, KEY, GLB_NAME = "San Bruno", "san_bruno", "red_san_bruno"
TEX = ROOT / "data" / "stations" / KEY / "tex_proc"

EDGE, PLAT = 1.66, 1.07  # [SRC]
BOX_M = 20.0  # [SRC] tunnel_common.STATION_BOX_M
BOX_LEFT, BOX_RIGHT, BOX_TOP = 2.75, -2.25, 4.45  # [SRC] tunnel_common
DECK = -0.45  # the trackbed, just under the track model's slab (-0.42)
WALL_OUT = 2.4  # [ASSUMED] as South San Francisco
RAIL_U = 3.0  # [CABCAM] the rail between the two tiers of wall panels: 0.9 m over the 2.0 m camera
SPRING, CROWN, TOP = 4.5, 6.75, W.FLOOR_U  # [PHOTO 2018] the arches' underside at the walls and in the middle, [LIDAR] the street
DADO = 0.55  # [CABCAM] the painted concrete foot under the ribs, up to about half the platform's height
BEAM_U, CROSS_DEEP = PLAT + 3.2, 0.54  # [PHOTO 2018, 2026] the channels' underside, measured with solved cameras (data/stations/signs_1215/sb_2018_shape.py)
LED_IN = 1.75  # [PHOTO 2015] a red board's middle from the platform's edge
CHANNEL_IN = 0.55  # [PHOTO 2018] the long channels stand 6.8 m apart, this far in from the edges
HANGER, HANGER_LOW, ALARM = 0.12, (0.15, 1.05), 0.07  # [PHOTO 2018, 2026] half a post; under the channel at the south end wall the post goes on as a box, with a red alarm on it
LEDS = tuple(W.arch(n) for n in (-1, 3, 7, 11))  # [CABCAM, PHOTO 2015, 2017, 2023] the channels with a pair of LED boards
ROOM_M = 2.5  # [CABCAM] the service room closes the island's end, this far in from it
ROOM_SIDE = 0.9  # the platform left between a service room's side and the edge
CORE_LAMP_W = 25.0  # [GUESS] the small lamps in the ways past the service rooms, dimmer than the platform's
LAMP_EVERY = 4.8  # bake lamps along the platform
WHITE, SKY = (1.0, 0.96, 0.90), (0.85, 0.92, 1.0)  # fluorescent as build_station_red_oakland.py; overcast daylight
TUBE_W, TUBE_M = 70.0, (1.2, 0.3)  # [PHOTO 2023] at night the floor under the tubes is the brightest surface, nine times the walls' light: the channel throws it down
BEAM_LAMP_W, SKY_W = 45.0, 2600.0  # [ASSUMED] as South San Francisco's strip lamps; the sky over one open bay
WALL_SKY_W, WALL_SKY_OUT = 600.0, 0.6  # [CABCAM] daylight that comes down each track wall beside the hall, a bay and side; and how far from the wall
LIGHT = 1.3  # strength of the baked light (station_kit gives 4): [CABCAM] fitted to f0115
TILE_BAND, TILE_EVERY = 1.2, W.BAY / 3  # [PHOTO] the cross bands of small tiles between the big pale slabs, three to a bay


def plat() -> tuple[float, float]:
    return platform_ends(CENTERLINE, NAME)


def gap() -> tuple[float, float]:
    p0, p1 = plat()
    return p0 - BOX_M, p1 + BOX_M


def layout() -> SimpleNamespace:
    import station_open as O
    p0, p1 = plat()
    sb = O.other_track_l(CENTERLINE, OTHER_LINE, (p0 + p1) / 2)
    right, left = EDGE, sb - EDGE
    return SimpleNamespace(sb=sb, right=right, left=left, mid=(right + left) / 2, wall_r=-WALL_OUT, wall_l=sb + WALL_OUT)


def bands() -> list[tuple[float, float]]:
    p0, p1 = plat()
    at = [W.arch(0) + k * TILE_EVERY for k in range(-60, 60)]  # [PHOTO 2018] one under each arch
    return [(s - TILE_BAND / 2, s + TILE_BAND / 2) for s in at if p0 + TILE_BAND < s < p1 - 12.0][::-1]


def bays() -> list[int]:
    """The numbers of the arches (san_bruno_hall.arch) between the two headwalls."""
    a, b = gap()
    return [n for n in range(-20, 30) if a + 2.0 < W.arch(n) < b - 2.0]


def arches() -> list[float]:
    """Where the concrete arches stand: every bay, but not where the floor's openings take their place."""
    return [W.arch(n) for n in bays() if n not in W.WELL_ARCHES]


def slabs() -> list[tuple[float, float]]:
    """The stretches under the plain street, between the openings and the hall."""
    a, b = gap()
    gone = sorted([*R.OPENINGS, W.HALL])
    ends = [a, *(x for pair in gone for x in pair), b]
    return [(x0, x1) for x0, x1 in zip(ends[::2], ends[1::2]) if x1 - x0 > 0.1]


def log(*a: object) -> None:
    print("[san_bruno]", *a, flush=True)


# ================================================================ Blender

def materials():
    import station_kit as K
    m = K.material
    return SimpleNamespace(
        floor=m("sb_floor", (1, 1, 1), 0.5, tex=TEX / "floor.jpg"),
        brick=m("sb_small_tiles", (1, 1, 1), 0.5, tex=TEX / "small_tiles.jpg"),
        dark_tiles=m("sb_dark_tiles", (1, 1, 1), 0.5, tex=TEX / "dark_tiles.jpg"),
        coping=m("sb_coping", (1, 1, 1), 0.7, tex=TEX / "coping.jpg"),
        yellow=m("sb_tactile", (1, 1, 1), 0.7, tex=TEX / "tactile.jpg"),
        door=m("sb_door_tile", (1, 1, 1), 0.6, tex=TEX / "door_tile.jpg"),
        edge=m("sb_edge", (1, 1, 1), 0.85, tex=TEX / "concrete.jpg"),
        fascia=m("sb_concrete", (1, 1, 1), 0.9, tex=TEX / "concrete.jpg"),
        parapet=m("sb_parapet", (1, 1, 1), 0.9, tex=TEX / "concrete.jpg"),
        wall=m("sb_wall", (1, 1, 1), 0.5, 0.1, tex=TEX / "wall.jpg"),
        wall_dark=m("sb_wall_dark", (1, 1, 1), 0.5, 0.1, tex=TEX / "wall_dark.jpg"),
        panel=m("sb_panel", (1, 1, 1), 0.5, 0.1, tex=TEX / "panel.jpg"),
        rib=m("sb_rib", (0.42, 0.42, 0.41), 0.45, 0.1),  # [CABCAM] the fins read a little lighter than the panels
        cap=m("sb_cap", (0.50, 0.51, 0.51), 0.45, 0.1),
        dado=m("sb_dado", (0.055, 0.065, 0.065), 0.8),  # [CABCAM f0108] the dark grey-green painted foot
        vault=m("sb_vault", (1, 1, 1), 0.9, tex=TEX / "vault.jpg"),
        room=m("sb_room", (0.52, 0.52, 0.50), 0.85),
        room_stripe=m("sb_room_stripe", (0.34, 0.34, 0.33), 0.85),
        blue_door=m("sb_blue_door", (0.11, 0.25, 0.42), 0.5),  # [CABCAM]
        post=m("sb_post", (0.62, 0.62, 0.60), 0.5),  # [PHOTO] white hangers
        sky=m("sb_sky", (0.80, 0.88, 0.97), 0.5, emit=1.4),  # the game draws it much brighter than the film at 3
        way_glow=0.4,  # [PHOTO 2026] the green boards: 52/145/92 in the photo, 43/208/91 in ours at 1.0
        red=m("sb_red", (0.17, 0.020, 0.022), 0.5),  # [PHOTO] the hall's steel
        hall_roof=m("sb_hall_roof", (1, 1, 1), 0.7, tex=TEX / "roof_sheet.jpg"),  # [PHOTO] pale sheet steel, its ribs along the hall
        hall_panel=m("sb_hall_panel", (0.56, 0.56, 0.54), 0.5),  # [PHOTO 2018] the white beams, columns and panels of the middle part
        panes=m("sb_panes", (1, 1, 1), 0.5, tex=TEX / "panes.jpg", emit=0.45),  # [PHOTO 2026] frosted panes in their frames, with daylight behind; at 1.4 they burned out the whole hall
        blocks=m("sb_blocks", (1, 1, 1), 0.35, tex=TEX / "blocks.jpg", emit=0.42),  # [PHOTO 2026] glass blocks
        panes_out=m("sb_panes_out", (1, 1, 1), 0.35, tex=TEX / "panes_out.jpg"),  # [PHOTO, the street] from outside the glass only shows the daylight on it
        panes_shade=m("sb_panes_shade", (1, 1, 1), 0.35, tex=TEX / "panes_shade.jpg"),
        blocks_out=m("sb_blocks_out", (1, 1, 1), 0.35, tex=TEX / "blocks_out.jpg"),
        hall_door=m("sb_hall_door", (0.150, 0.184, 0.200), 0.5),  # [PHOTO 2026] 77/99/121
        rib_panel=m("sb_rib_panel", (1, 1, 1), 0.5, 0.1, tex=TEX / "rib_panel.jpg"),  # [PHOTO gates] the ribbed sheet over the portals
        bed=m("sb_bed", (0.13, 0.12, 0.11), 0.95),
        beam=m("sb_beam", (0.050, 0.054, 0.058), 0.5, 0.1),  # [PHOTO 2026] nearly black channels
        blue=m("sb_icon_blue", (0.03, 0.16, 0.50), 0.5, emit=0.3),
        led_exit=m("sb_exit", (0.85, 0.06, 0.04), 0.5, emit=1.5),
        glass=m("sb_glass", (0.55, 0.65, 0.70), 0.08, alpha=0.3, double=True),
        mullion=m("sb_mullion", (0.03, 0.03, 0.035), 0.5),
        lamp=m("sb_lamp", (1.0, 0.97, 0.90), 0.5, emit=4.0),
        sign=m("sb_sign", (0.90, 0.91, 0.92), 0.5, emit=0.7),
        ink=m("sb_ink", (0.02, 0.02, 0.03), 0.95),
        plate=m("sb_plate", (0.80, 0.81, 0.80), 0.5, emit=0.15),
        plate_ink=m("sb_plate_ink", wall_names.ink("san_bruno"), 0.5),
        ink_light=m("sb_ink_light", (0.90, 0.90, 0.88), 0.5, emit=0.3),
        led=m("sb_led", (1.0, 0.08, 0.03), 0.5, emit=2.0),
        trim=m("sb_trim", (0.03, 0.03, 0.03), 0.5),
        steel=m("sb_steel", (0.55, 0.56, 0.57), 0.35, 0.8),
        tube=m("sb_tube", (1.0, 0.97, 0.90), 0.5, emit=1.4),  # the lamps in the ways past the service rooms
        gate=m("sb_gate", (0.86, 0.86, 0.83), 0.5),  # the white gates by the end rooms, as Ashby's and North Berkeley's
        danger=m("sb_danger", (0.72, 0.05, 0.03), 0.5),  # BART's red DANGER plate on them
        exit_red=m("sb_exit_red", (0.9, 0.05, 0.03), 0.5, emit=0.85),  # the red lamps over the ways out
        hall_floor=m("sb_hall_floor", (1, 1, 1), 0.32, tex=TEX / "hall_floor.jpg"),  # [PHOTO 2026] pale polished concrete in slabs
        hall_band=m("sb_hall_band", (1, 1, 1), 0.32, tex=TEX / "hall_band.jpg"),  # [PHOTO 2026] the dark bands in it
        tile_white=m("sb_tile_white", (0.70, 0.70, 0.66), 0.5),
        tile_blue=m("sb_tile_blue", (1, 1, 1), 0.5, tex=TEX / "slate.jpg"),  # [PHOTO 2026] muted slate: 98/113/124 beside a white of 193/195/189
        hall_dado=m("sb_hall_dado", (1, 1, 1), 0.5, tex=TEX / "dado_slate.jpg"),  # [PHOTO 2026] the wall's foot, a little bluer
        slate_dark=m("sb_slate_dark", (0.098, 0.108, 0.118), 0.5),  # [PHOTO 2026, gates] the lamp rail
        curb_steel=m("sb_curb_steel", (0.26, 0.25, 0.23), 0.4, 0.1),  # [PHOTO 2026] 125/121/114: the railings and curbs at street level
        picture_blue=m("sb_picture_blue", (1, 1, 1), 0.5, tex=TEX / "picture_blue.jpg"),
        picture_green=m("sb_picture_green", (1, 1, 1), 0.5, tex=TEX / "picture_green.jpg"),
        picture_grey=m("sb_picture_grey", (1, 1, 1), 0.5, tex=TEX / "picture_grey.jpg"),
        picture_red=m("sb_picture_red", (1, 1, 1), 0.5, tex=TEX / "picture_red.jpg"),
        notice_1942=m("sb_notice_1942", (0.70, 0.70, 0.66), 0.5, tex=TEX / "notice_1942.jpg", tint=True),  # the 1942 notice in the framed sheet, typeset by san_bruno_notice_drawn.py (NARA 536452 only looked at)
        **{f"board_{c}": m(f"sb_board_{c}", (1, 1, 1), 0.4, tex=TEX / f"board_{c}.jpg") for c in ("brown", "grey", "blue", "pale")},  # [GUESS] what they say, san_bruno_posters.py
        dark_pane=m("sb_dark_pane", (0.012, 0.011, 0.012), 0.2),  # [PHOTO, the street] the coloured glass seen from outside
        roof_edge=m("sb_roof_edge", (0.55, 0.56, 0.50), 0.5),  # [PHOTO, the street] set by comparing the picture from the photo's own place; it stands in blue shade
        red_shade=m("sb_red_shade", (0.08, 0.020, 0.021), 0.5),  # [PHOTO, the street] the same steel at the north end wall, never in the sun
        red_band=m("sb_red_band", (0.62, 0.02, 0.05), 0.5, emit=0.8),
        parapet_frame=m("sb_parapet_frame", (0.15, 0.135, 0.12), 0.5),
        parapet_blue=m("sb_parapet_blue", (0.175, 0.200, 0.235), 0.5),  # [PHOTO, the street] 142/156/177 in the sun beside paving of 212/205/189
        parapet_white=m("sb_parapet_white", (0.60, 0.60, 0.56), 0.5),
        band_silver=m("sb_band_silver", (0.16, 0.165, 0.17), 0.4),  # [PHOTO 2018, from World's camera] the middle part's upper bands: silver and mid grey, in shade
        band_grey=m("sb_band_grey", (0.015, 0.030, 0.040), 0.4),  # 27/45/65 navy in the 2018 photo, in shade; 0.05 grey gave 51/60/79
        eaves_dark=m("sb_eaves_dark", (0.012, 0.005, 0.006), 0.5),  # [PHOTO 2018] under the north roof's silver edge it reads black
        canopy=m("sb_canopy", (0.58, 0.59, 0.57), 0.6, double=True),
        pane_blue=m("sb_pane_blue", (0.03, 0.08, 0.55), 0.5, emit=1.0),
        pane_yellow=m("sb_pane_yellow", (1, 1, 1), 0.5, tex=TEX / "pane_gold.jpg", emit=0.8),
        handrail=m("sb_handrail", (0.50, 0.51, 0.52), 0.35, 0.8),
        stair=m("sb_stair", (0.33, 0.30, 0.265), 0.8),  # [PHOTO 2026] brown-grey treads
        dark=m("sb_dark", (0.02, 0.02, 0.02), 0.95),
        bench=m("sb_bench", (0.45, 0.44, 0.42), 0.85),
    )


def shell(st, M, L) -> None:
    """Bed, the two-tier ribbed walls, the arches with the street over them, and the headwalls round the tunnels."""
    import station_fittings as F
    import station_kit as K
    a, b = gap()
    span = (L.wall_r, L.wall_l)
    K.sweep(st, "bed", [(L.wall_l, DECK), (L.wall_r, DECK)], a, b, M.bed, (5.0, 3.0), tile=(3.0, 3.0))
    # [CABCAM f0108] the lower tier is grey throughout behind close ribs; above the rail, narrow flat boards
    # with one sheet in three of darker blue-grey steel
    upper = [M.wall, M.wall_dark, M.wall]
    for side, w, sgn in (("r", L.wall_r, 1), ("l", L.wall_l, -1)):
        K.sweep(st, f"dado_{side}", [(w + sgn * 0.06, DECK), (w + sgn * 0.06, DADO), (w, DADO)], a, b, M.dado, (w + sgn * 3.0, 3.0), tile=(3.0, 1.0))
        face = w + sgn * 0.07  # the ribs are in the picture: as geometry they shimmer from the cab
        K.sweep(st, f"lower_{side}", [(face, DADO), (face, RAIL_U)], a, b, M.panel, (w + sgn * 3.0, 3.0), tile=(1.0, 2.0))
        K.long_box(st, f"lower_{side}_cap", (a, b), tuple(sorted((w, w + sgn * 0.12))), (RAIL_U - 0.10, RAIL_U + 0.10), M.cap, (2.0, 0.2))
        F.ribbed_wall(st, f"upper_{side}", (a, b), w, sgn, (RAIL_U, TOP), upper, M.rib, 4.8, 0.03, 0.04)  # a cover strip where two sheets meet, [ASSUMED]
        for k, s in enumerate(W.arch(n) - 0.6 for n in bays() if n % 2 == 0):  # [PHOTO 2018, 2026, CABCAM] small white name plates under the rail
            Signs.wall_plate(st, M, f"plate_{side}_{k}", s, w, sgn)
    for k, s in enumerate(arches()):
        F.deep_arch(st, f"arch_{k}", s, span, SPRING, CROWN, TOP - (0.05 if any(x0 < s < x1 for x0, x1 in R.OPENINGS) else 0.1), W.ARCH_T, M.fascia)
    for k, (x0, x1) in enumerate(slabs()):
        K.sweep(st, f"slab_{k}", [(L.wall_r, TOP - 0.25), (L.wall_l, TOP - 0.25)], x0, x1, M.vault, (L.mid, 0.0), tile=(3.0, 3.0))
        K.sweep(st, f"slab_top_{k}", [(L.wall_r, TOP), (L.wall_l, TOP)], max(x0, a + 0.3), min(x1, b - 0.3), M.room, (L.mid, TOP + 50.0), crisp=True)  # for the outside camera
    for end, s, t in (("in", a, 0.3), ("out", b, -0.3)):
        x = tuple(sorted((s, s + t)))
        m = 0.01  # the openings stand this far behind the tunnel's lining, which reaches a little into them
        holes = [(BOX_RIGHT - m, BOX_LEFT + m), (L.sb - BOX_LEFT - m, L.sb - BOX_RIGHT + m)]
        cuts = [L.wall_r, *[v for h in holes for v in h], L.wall_l]
        for k, (l0, l1) in enumerate(zip(cuts[::2], cuts[1::2])):
            K.box(st, f"headwall_{end}_{k}", x, (l0, l1), (DECK, TOP), M.fascia, (3.0, 3.0))
        K.box(st, f"headwall_{end}_top", x, (BOX_RIGHT - m, L.sb - BOX_RIGHT + m), (BOX_TOP + m, TOP), M.fascia, (3.0, 3.0))


def hangers() -> list[float]:
    """The arches that hold a cross channel: [PHOTO 2018, 2026] all over the platform, the hall's two end walls too."""
    p0, p1 = plat()
    return [s for s in arches() if p0 + 4.0 < s < p1 - 4.0]


def names() -> list[float]:
    """[PHOTO 2017, 2018, 2023] a lit name board in the middle of every bay, over both edges."""
    p0, p1 = plat()
    return [s for s in (W.arch(n + 0.5) for n in bays()) if p0 + 4.0 < s < p1 - 4.0]


def climbs_span() -> list[tuple[float, float]]:
    """From the first step or comb to where the tiled room under it ends."""
    return [tuple(sorted((foot, end))) for foot, (_, _, end) in zip((W.SOUTH_FOOT, W.SECOND_ESC, W.NORTH_ESC), W.BLOCKS)]


def furniture() -> tuple[list[float], list[float]]:
    """Where the benches and the pylons stand, clear of the climbs and the elevator."""
    taken = [*climbs_span(), W.LIFT]
    clear = lambda s: all(not a - 3.0 < s < b + 3.0 for a, b in taken)  # noqa: E731
    south = W.arch(0)  # [PHOTO 2018] no pylon in the south court
    return [s + 5.0 for s in hangers()[::2] if clear(s + 5.0)], [s + 1.6 for s in hangers()[3::5] if clear(s + 1.6) and s > south]


def island(st, M, L) -> None:
    import station_fittings as F
    import station_kit as K
    import station_open as O
    p0, p1 = plat()
    O.platform_slab(st, M, "island_r", (p0, p1), L.right, L.mid, DECK, None, stop=p1, floor_tile=(3.0, 3.0), bands=bands())
    O.platform_slab(st, M, "island_l", (p0, p1), L.left, L.mid, DECK, None, stop=p1, reverse=True, floor_tile=(3.0, 3.0), bands=bands())
    for k, (_, s) in enumerate(bands()):  # [PHOTO 2018, 2026] a dark panel between every other band, now in the middle, now to one side
        if k % 2 == 0 and s + 2.36 < p1 - ROOM_M:
            mid = L.mid - (1.3 if k % 4 else 0.0)
            K.sweep(st, f"dark_panel_{k}", [(mid - 1.8, PLAT + 0.006), (mid + 1.8, PLAT + 0.006)], s, s + 2.36, M.dark_tiles, (mid, 5.0), tile=(3.0, 3.0))
    for k, s in enumerate(W.HALL):  # [PHOTO 2026] a dark joint across the whole platform under the hall's end wall; the north one [GUESS]
        K.sweep(st, f"joint_{k}", [(L.right + 0.75, PLAT + 0.005), (L.left - 0.75, PLAT + 0.005)], s - 0.06, s + 0.06, M.dark, (L.mid, 5.0), crisp=True)
    for end, s, facing in (("in", p0 + ROOM_M, 1), ("out", p1 - ROOM_M, -1)):  # [CABCAM] each end closed by a service room
        F.end_room(st, M, f"room_{end}", s, (L.right + ROOM_SIDE, L.left - ROOM_SIDE), PLAT + 3.1, facing, M.room, M.blue_door, stripe=M.room_stripe)
        K.box(st, f"room_{end}_roof", tuple(sorted((s + facing * 0.04, s - facing * (ROOM_M + 0.2)))), (L.right + ROOM_SIDE, L.left - ROOM_SIDE), (PLAT + 3.0, PLAT + 3.2), M.fascia, (3.0, 3.0))
        for k, l in enumerate((L.right + ROOM_SIDE, L.left - ROOM_SIDE)):
            K.box(st, f"room_{end}_side_{k}", tuple(sorted((s, s - facing * ROOM_M))), (l - 0.05, l + 0.05), (PLAT, PLAT + 3.1), M.room, (2.0, 2.0), drop="z-")
    edge_l = (L.right + CHANNEL_IN, L.left - CHANNEL_IN)
    for k, l in enumerate(edge_l):
        F.lamp_beam(st, M, f"edge_{k}", (p0 + ROOM_M, p1 - ROOM_M), l, BEAM_U)
        for j, s in enumerate(names()):
            Signs.name_board(st, M, f"name_{k}_{j}", s, l, BEAM_U)
    Signs.hanging(st, M, L, hangers(), BEAM_U)
    Signs.boards(st, M, L.wall_r)
    for j, s in enumerate(hangers()):
        K.box(st, f"cross_{j}", (s - 0.14, s + 0.14), (edge_l[0] + 0.2, edge_l[1] - 0.2), (BEAM_U, BEAM_U + CROSS_DEEP), M.beam, (2.0, 0.5))
        for k, l in enumerate(edge_l):
            top = K.arch_height(l, (L.wall_r, L.wall_l), SPRING, CROWN)
            K.box(st, f"hanger_{j}_{k}", (s - HANGER, s + HANGER), (l - HANGER, l + HANGER), (BEAM_U + CROSS_DEEP, top + 0.05), M.post, drop="z- z+")
            if abs(s - W.HALL[0]) < 0.1:
                (half, long), inward = HANGER_LOW, 1 if k == 0 else -1
                K.box(st, f"hanger_low_{k}", (s - half, s + half), (l - half, l + half), (BEAM_U - long, BEAM_U), M.post, drop="z+")
                K.box(st, f"alarm_{k}", (s - ALARM, s + ALARM), tuple(sorted((l + inward * half, l + inward * (half + 0.08)))), (BEAM_U - long + 0.1, BEAM_U - long + 0.36), M.red)
    for j, s in enumerate(LEDS):  # one over each edge
        for side, l, number in (("r", L.right + LED_IN, 2), ("l", L.left - LED_IN, 1)):  # [PHOTO 2015] close under the channel, beside the long ones; PLATFORM 1 is Millbrae's
            O.train_board(st, M, f"led_{j}_{side}", s, l, BEAM_U, number)
    seats, pylons = furniture()
    for j, s in enumerate(seats):
        O.bench(st, M, f"bench_{j}", s, L.mid)
    for j, s in enumerate(pylons):
        F.pylon(st, M, f"pylon_{j}", s, L.mid)


def wall_daylight() -> list[float]:
    """The middles of the bays beside the hall: the openings have their own sky, and the walls between them get theirs from here."""
    return [s for s in (W.arch(n + 0.5) for n in bays()) if W.HALL[0] < s < W.HALL[1] and not any(a < s < b for a, b in R.OPENINGS)]


def bake_lights(st, L) -> None:
    """Real lamps for the Cycles bake only: a lamp under each edge channel every LAMP_EVERY, and
    daylight down through each open bay as a broad sky-blue area lamp."""
    import station_kit as K
    p0, p1 = plat()
    for s in spaced(p0 + 4.0, p1 - ROOM_M, LAMP_EVERY):
        for k, l in enumerate((L.right + CHANNEL_IN, L.left - CHANNEL_IN)):
            K.bake_lamp(st, f"L_beam_{s:.0f}_{k}", "POINT", (st.x(s), l, BEAM_U - 0.2), BEAM_LAMP_W, WHITE, shadow_soft_size=0.2)
            K.bake_lamp(st, f"L_tube_{s:.0f}_{k}", "AREA", (st.x(s), l, BEAM_U - 0.1), TUBE_W, WHITE, shape="RECTANGLE", size=TUBE_M[0], size_y=TUBE_M[1])
    for k, (x0, x1) in enumerate(R.OPENINGS):
        K.bake_lamp(st, f"L_sky_{k}", "AREA", (st.x((x0 + x1) / 2), (W.DECK_EDGE + L.wall_l) / 2, TOP + 0.9), SKY_W * (x1 - x0) / W.BAY, SKY, shape="RECTANGLE",
                    size=x1 - x0 - 0.6, size_y=L.wall_l - W.DECK_EDGE)
    for k, s in enumerate(wall_daylight()):  # [CABCAM] at s -11980 the wall is brightest under the street and fades downward
        for side, l in (("r", L.wall_r + WALL_SKY_OUT), ("l", L.wall_l - WALL_SKY_OUT)):
            K.bake_lamp(st, f"L_wall_sky_{side}_{k}", "AREA", (st.x(s), l, TOP - 0.4), WALL_SKY_W, SKY, shape="RECTANGLE", size=W.BAY - 0.6, size_y=1.0)


def end_exits(L, end: str) -> SimpleNamespace:
    """What platform_end_exits.ways_out needs at one end: the service room stands on the platform with its back at the end, so the way
    out runs past its side, and the steps start at the platform's end."""
    (p0, p1), (a, b) = plat(), gap()
    p, out, box_end = (p0, -1, a) if end == "in" else (p1, 1, b)
    return SimpleNamespace(p=p, out=out, right=L.right, left=L.left, mid=L.mid, sb=L.sb, room_half=(L.left - L.right) / 2 - ROOM_SIDE,
                           room_front=-ROOM_M, room_back=0.0, plat=PLAT, deck=DECK, tile=(3.0, 3.0), box_end=box_end, sign_u=PLAT + 2.8, cut_gate=True)


def ends(st, M, L) -> None:
    """[CABCAM] yYVpPqd66FA 57.7 to 58.3 s: beside the north service room, by our track,
    the platform's edge runs on into a dark way with small lamps in it. The ways out and the wall between them are platform_end_exits.py's,
    as at South San Francisco; [GUESS] the south end the same."""
    import platform_end_exits as X
    for end in ("in", "out"):
        E = end_exits(L, end)
        X.core(st, M, end, E, TOP - 0.1, CORE_LAMP_W, WHITE)  # inside the street's slab: at TOP the two tops flickered
        X.ways_out(st, M, end, E)
    walkway_railing(st, M)


RAILING_S, RAILING_L, RAILING_H = (-11868.9, -11860.1), 2.66, (0.98, 2.08)  # [FILM] about 9 m of it; past the blue lamp's cabinet, before the wall


def walkway_railing(st, M) -> None:
    """[FILM] Tunnel Vision at s -11872: past the northern gate a long railing of pale upright bars beside our track's walkway.
    The film has a dark side room behind it, ours the wall."""
    import station_kit as K
    import tunnel_common as TC
    (s0, s1), l, (h0, h1) = RAILING_S, RAILING_L, RAILING_H
    for k, h in enumerate((h0, h1)):
        K.long_box(st, f"walk_rail_{k}", (s0, s1), (l - 0.022, l + 0.022), (h - 0.022, h + 0.022), M.gate)
    for k in range(5):
        s = s0 + (s1 - s0) * k / 4
        K.box(st, f"walk_post_{k}", (s - 0.028, s + 0.028), (l - 0.028, l + 0.028), (TC.WALK_TOP, h1 + 0.04), M.gate, drop="z-")
    n = round((s1 - s0) / 0.125)
    for k in range(n + 1):
        s = s0 + (s1 - s0) * k / n
        K.box(st, f"walk_bar_{k}", (s - 0.009, s + 0.009), (l - 0.009, l + 0.009), (h0, h1), M.gate, drop="z- z+")


def build():
    import station_kit as K
    K.reset_datablocks(KEY, NAME)
    a, b = gap()
    st = K.Station(KEY, NAME, a, b, centerline=CENTERLINE)
    M = materials()
    L = layout()
    shell(st, M, L)
    island(st, M, L)
    ends(st, M, L)
    W.build(st, M, L)
    I.build(st, M, L)
    R.build(st, M, L)
    E.build(st, M, L)
    South.build(st, M)
    log(f"{E.in_daylight(st)} objects stand in the street's daylight")
    bake_lights(st, L)
    R.bake_lamps(st, M, L)
    log(f"modelled {len(st.coll.objects)} objects; island {L.right:.2f} to {L.left:.2f}")
    return st


def export(chunks: list) -> dict:
    return write_station(chunks, GLB_NAME, NAME, gap(), log, open_air=False, most_mb=20)


def run() -> None:
    import bpy
    import station_kit as K
    import station_open as O
    bpy.ops.wm.read_factory_settings(use_empty=True)
    st = build()
    a, b = gap()
    chunks = K.bake_chunks(st, O.chunks_of(a, b), ROOT / "data" / "stations" / KEY / "bake", bake="--no-bake" not in sys.argv,
                           size=2048, samples=48, blur=2, bend=True, light_only=True, merge=True, min_used=0.15)  # long thin ribs pack loosely
    for m in {m for o in chunks for m in o.data.materials if m and m.get("baked_light")}:
        m["baked_light"] = LIGHT
    L = layout()
    for l in (0.0, L.sb):
        O.check_clear(st, chunks, l)
    export(chunks)


def people() -> None:
    """data/stations/san_bruno/people.json for the people on the island."""
    import station_open as O
    L = layout()
    p0, p1 = plat()
    seats, pylons = furniture()
    wide = (L.mid + W.SIDES[0] - 0.1, L.mid + W.SIDES[1] + 0.1)
    obstacles = [(a - 0.4, b + 0.4, *wide) for a, b in climbs_span()]
    obstacles += [(*W.LIFT, L.mid + W.LIFT_L - W.LIFT_HALF, L.mid + W.LIFT_L + W.LIFT_HALF)]
    obstacles += [(s - 0.3, s + 0.3, l - 0.3, l + 0.3) for s, l, u in W.lamp_posts(L.mid) if u == PLAT]
    obstacles += [(s - 1.0, s + 1.0, L.mid - 0.4, L.mid + 0.4) for s in seats]
    obstacles += [(s - 0.4, s + 0.4, L.mid - 0.4, L.mid + 0.4) for s in pylons]
    landing = W.stair_path()[1][1]  # people cross the first landing
    # a stair's handrail up its middle starts in front of its first step, so its people climb beside it, on the half to
    # the right going up; with their way on its middle line the game found the stair's foot walled in
    beside_rail = 0.45
    way_l = lambda kind, d, l: sum(l) / 2 - (d * beside_rail if kind == "stair" else 0.0)  # noqa: E731
    O.write_people(KEY, NAME, "island", "left", L.right, centre=L.mid, obstacles=obstacles,
                   exits=[(foot, way_l(kind, d, l), d, "up", kind, *((None, landing, None, sum(l) / 2) if kind == "stair" else ())) for kind, foot, d, l in W.climbs(L.mid)])


def check() -> None:
    """Plain Python: the layout fits the platform and clears the tracks."""
    p0, p1 = plat()
    L = layout()
    assert 7.0 < L.left - L.right < 9.0, (L.right, L.left)
    lit = wall_daylight()
    assert all(any(abs(s - d) < 6.0 for d in lit) for s in range(int(W.HALL[0]) + 1, int(W.HALL[1]), 10)), lit
    W.self_check()
    R.self_check()
    I.self_check()
    E.self_check()
    South.self_check()
    Signs.check()
    assert p0 < R.OPENINGS[0][0] < R.OPENINGS[0][1] == W.HALL[0] < W.HALL[1] == R.OPENINGS[1][0] < p1
    assert SPRING > BOX_TOP and L.right + 0.75 - 0.23 > 1.66  # the arches and the edge channels clear the cars
    assert all(min(abs(s - h) for h in hangers()) < 0.1 for s in (*LEDS, *Signs.PLACES)), "a board without its channel"
    import platform_end_exits as X
    for end in ("in", "out"):
        X.self_check(end_exits(L, end))
    print(f"platform {p0:.1f} to {p1:.1f}; island {L.right:.2f} to {L.left:.2f}; southbound at l {L.sb:.2f}")
    people()
    print("build_station_san_bruno self-check passed")


if __name__ == "__main__":
    try:
        import bpy  # noqa: F401
    except ImportError:
        check()
    else:
        run()
