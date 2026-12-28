"""Glen Park station, as seen from the cab of an East Bay-bound train, built in Blender.

What it makes: the platform level of Ernest Born's station from where the tunnel kit's bore
ends south of the platform (s 2129) to where its smooth bore starts north of it (s 2383): the
ring-lined bore stub and its portal, the slate-clad trackway with its uplit pilasters, the
island platform, the low ceilings of painted transverse beams at both ends, the tall central
hall with its three concrete arches, stair, escalators, planters and skylights (glen_park_hall.py),
the box past the platform end and the smooth bore stub. Lighting is baked in and the result is
exported as assets/sf/stations/glen_park.glb. The method is in docs/station-modelling.md.

How to run it (low priority; one Blender at a time):
  python3 blender/glen_park_textures.py          # textures and photo credits (plain Python)
  nice -n 10 /Applications/Blender.app/Contents/MacOS/Blender --background \\
      --python blender/build_station_glen_park.py -- all
  python3 blender/build_station_glen_park.py sheet   # film beside render, with Pillow
Stages: model, export, shots, save (or all); --no-bake skips the lighting bake for a preview, --gpu bakes on the GPU.

Where every number comes from is marked next to it:
  [FILM]   measured in the cab film (Tunnel Vision, frames 29850 to 31100) with the plane mosaics
           of blender/station_film.py, or by projecting picked pixels through the film camera.
  [PHOTO]  openly licensed photos of the station, listed in data/stations/glen_park/sources.csv.
  [NRHP]   National Register of Historic Places registration form, Glen Park BART Station
           (C. VerPlanck, 2019): platform level 52 ft wide and 700 ft long, platform 27 ft 4 in,
           trackways 12 ft 4 in; walls clad in rough Montana slate; white Vermont granite columns
           and benches; white marble floor; transverse beams painted in two blues, black, red
           and yellow; suspended utility strips with the lights and station signs; daylight from
           the concourse and through slits in the southeast wall.
  [AR]     Architectural Record, November 1974 (quoted on Wikipedia): the full height of the
           structure, 60 ft, shows at the escalator wells; two skylights, one over the mezzanine
           and one over the end escalator.
  [SRC]    BART System Facts (700 ft platforms, 70 ft cars); ADA 705 (24 in tactile strip).
  [KIT]    the tunnel kit, blender/build_tunnels.py, so the bores here meet its bores.
  [GUESS]  not visible in the film or the photos, or not measurable; chosen to look plausible.
"""
from __future__ import annotations

import json
import math
import os
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import amber_boards  # noqa: E402
import dark_boards  # noqa: E402
import glen_park_hall as H  # noqa: E402
import station_film as F  # noqa: E402
import station_details as D  # noqa: E402
import station_doors as Doors  # noqa: E402
import station_kit as K  # noqa: E402
from station_kit import FT, IN, ROOT  # noqa: E402

try:
    import bpy
except ImportError:  # timing and textures also run in system Python
    bpy = None

KEY, TITLE = "glen_park", "Station: Glen Park"
DATA = ROOT / "data" / "stations" / "glen_park"
TEX, REF, SHOTS, BAKE = DATA / "tex", DATA / "ref", DATA / "shots", DATA / "bake"
PROC = DATA / "tex_proc"  # procedural surfaces, blender/proc_glen_park.py
GLB = ROOT / "assets" / "sf" / "stations" / "glen_park.glb"
MANIFEST = ROOT / "assets" / "sf" / "models.d" / "station_glen_park.json"
TIMING = DATA / "film_timing.json"
KIT_TEX = ROOT / "data" / "tunnel_kit" / "tex"  # the tunnel kit's baked lining colours, so the stubs match its bores
FONT = Path("/System/Library/Fonts/Supplemental/Arial Bold.ttf")  # nearest installed face to BART's Helvetica

CAM = F.FilmCamera()  # [FILM] the tactile strip edges meet at the default vanishing point within 2 px here
TK = K.tunnel_kit()

# ---------------------------------------------------------------- along the track (arclength, m)
# [FILM] Door tiles in the tactile strip, read off a floor mosaic made with film_alignment.json's
# timing: 20 of them, one per door of a ten-car train, so 35 ft apart [SRC]. The timing is
# stretched so they land on that grid; the stop stays at the alignment's 2362.93 (platform end).
DOOR_MARKS_FILM = [2156.86, 2167.75, 2177.88, 2188.63, 2199.52, 2210.50, 2221.40, 2232.21, 2243.21, 2254.23,
                   2265.06, 2275.79, 2286.24, 2296.91, 2307.82, 2318.59, 2328.44, 2337.68, 2347.95, 2358.87]
DOOR_PITCH = 35 * FT
FILM_FIRST, FILM_LAST = 29850, 31149  # frames pulled for the station
FILM_STOP, FILM_DWELL = 30558, 30800  # [FILM] first frame of the stop; a sharp frame of the dwell
S_STOP = 2362.93  # the stop in film_alignment.json and centerline.json
DOOR_0 = 2156.16  # first door tile centre after retiming; tile i at DOOR_0 + i * DOOR_PITCH
DOOR_TILE = 1.00  # [FILM] length of a dark tile along the edge (0.9 to 1.1 m in the mosaic)
S_BEGIN, S_END = K.station_gap("Glen Park", TK["STATION_BOX_M"])  # [KIT] 2129.38 and 2382.93
PORTAL_S = 2148.0  # [FILM] the ring bore runs to the station wall here (wall and floor mosaics)
PLAT_0, PLAT_1 = 2149.0, 2364.2  # [FILM] platform start; end wall with the blue door (frame 30440)
MOUTH_N = 2369.0  # [FILM] smooth bore mouth, from its rim in the dwell frame (radius 2.67 m fits)
GATE_N, LEDGE_END = 2364.5, 2368.5  # [FILM] gate beside the end wall; the ledge at platform height beyond it
HALL, WALL, PLAT, CENTRE, FAR_WALL, BOARD_TILE = H.HALL, H.WALL, H.PLAT, H.CENTRE, H.FAR_WALL, H.BOARD_TILE
BEAM_PITCH, BEAM_PHASE = 7 * FT, 1.10  # [FILM] beam every 2.134 m (autocorrelation), centres at s = 1.10 mod pitch
PIER_PITCH = 1.3245  # [FILM] uplit pilasters on the trackway wall (autocorrelation of the wall mosaic)
COLUMN_LINES = [DOOR_0 + (k + 0.5) * DOOR_PITCH for k in range(19)]  # [FILM] midway between doors
COLUMNS = [s for s in COLUMN_LINES if not HALL[0] - 2 < s < HALL[1]]  # the hall has none;
# the first one past the second escalator stands at 2268 (frames 30145 to 30168)
MAP_COLUMNS = (2289.5, 2321.5)  # [FILM 30211, 30256] the columns with a map case; the others toward Richmond are bare
BENCHES = (2166.8, 2188.2, 2284.2, 2294.8, 2326.9, 2348.2)  # [FILM 30188, 30211, 30256] the third to the fifth; the others [GUESS]
WHITE_PANELS = ((2157.4, 2166.8), (2188.5, 2198.0), (2321.8, 2330.8), (2348.5, 2357.9))  # [FILM] blank wall panels
AD_FRAMES = [2213.2 + 4.18 * k for k in range(8)] + [2269.6, 2273.8, 2297.6, 2301.8]  # [FILM] advert frames, 3.55 m wide
LED_SIGNS = ((2191.3, 3.2, 5.2), (2229.5, 3.05, 4.5), (2229.5, 2 * CENTRE - 4.5, 2 * CENTRE - 3.05), (2300.0, 3.2, 5.2), (2335.0, 3.2, 5.2))
# s, l from and to: [FILM] the first; [PHOTO 2015, 2026] the pair beside the first escalator's base; [GUESS] the others
NAME_SIGNS = (2180.0, 2230.7, 2240.9, 2296.0, 2340.0)  # "GLEN PARK" on the utility strips: the two in the hall [FIT 2018, 2026] +- 0.2 m; the others [GUESS]
NAME_TOP = 3.51  # [FIT 2018, 2026] the signs' upper edge
TIE_PITCH, TIE_0 = 5.7, 2244.6  # [RESECT] the steel ties from the strips to the wall in the hall
CHUNKS = [S_BEGIN, 2150.0, 2180.0, HALL[0], 2224.0, H.OPEN_AT, HALL[1], 2292.0, 2322.0, 2352.0, S_END]

# ---------------------------------------------------------------- cross-section (l left, u up, m)
FLOOR = -0.43  # [KIT] 1 cm under the track model's slab top
EDGE, NOSING = 1.70, 1.75  # [CABCAM] both stops: 5 cm of light nosing between the edge and the tactile strip (the 0.15 m of the film took in the lit face of the slab; film edge 1.52); edge 1.70 m here, 1.69 m at the other stations, because on this S-curve the bent edge came out 1 cm closer near the platform's south end (clearance check): the Fleet of the Future is 126 in (3.20 m) wide at the carbody (bart.gov System Facts) and its open doors reach 1.64 m; 49 CFR 38.53(d)(1) allows at most 3 in between door and platform
TACTILE = 24 * IN  # [SRC]
FACE_BOT, RECESS = PLAT - 0.27, 2.30  # [CABCAM] both stops: the platform is a slab 0.26 to 0.28 m thick with a dark gap under it; how deep the gap goes [GUESS]
PLINTH = (0.55, -1.82)  # [PHOTO] sloped concrete plinth at the foot of the wall: top height, front
BEAM_U, SLAB_U, BEAM_W = 4.85, 5.85, 0.45  # [FILM] beam soffit and the depth of its face (frame 30425); [PHOTO] width
GIRDER = (CENTRE - 0.6, CENTRE + 0.6, 4.55)  # [PHOTO] longitudinal girder on the column line, its soffit
COLUMN = 1.2  # [PHOTO] square granite columns
STRIP = (1.70, 2.80, 3.32, 3.56)  # utility strip: l out [FILM]; l in, bottom and top of its steel face [FIT] from two photos of March 2018 (data/stations/climbs_1215/glen/strip_fit.py)
TRAY = (2.09, 2.29, 3.60, 3.75)  # the dark blue cable tray on top of it: l in, bottom and top [FIT] (tray_fit.py); its width [GUESS]
TROUGH = (0.02, 0.20, 0.09)  # [PHOTO May 2026] the tubes lie in a trough right behind the face: from, to and how deep [GUESS]
END_ROOM = (2361.2, 4.5)  # [FILM] the room between the two end doors stands 3 m forward of their wall: its face and its side toward us
# (floor points in frames 30380 to 30440; its other side lies at 6.85, the mirror image)
SIDE = 2.95  # [FILM] side wall of the box past the platform end (dwell frame)
WALK = TK["WALK_TOP"]  # [KIT] walkway top, which the film shows continuing past the gate
BOX_RIGHT = -2.55  # [FILM] conduit wall on the right past the platform end (dwell frame)
SLATE_TILE = (4 * PIER_PITCH, 2 * PIER_PITCH)  # proc_glen_park: four pilaster bays, two high
MARBLE_TILE = (2.4, 2.4)  # proc_glen_park marble, 2 x 4 slabs


def log(*a: object) -> None:
    print("[glen park]", *a, flush=True)


# ================================================================ timing

def film_timing() -> F.Film:
    """Per-frame camera arclength, retimed on the door tiles, saved to film_timing.json."""
    frames_dir = DATA / "frames_all"
    if TIMING.exists():
        d = json.loads(TIMING.read_text())
        return F.Film(frames_dir, np.array(d["frame"]), np.array(d["arclength_m"]), CAM, ref_dir=REF)
    raw = F.Film.from_alignment(frames_dir, FILM_FIRST, FILM_LAST, cam=CAM, ref_dir=REF)
    k = DOOR_PITCH * 19 / (DOOR_MARKS_FILM[-1] - DOOR_MARKS_FILM[0])
    last = S_STOP - (S_STOP - DOOR_MARKS_FILM[-1]) * k
    film = raw.retimed(DOOR_MARKS_FILM, DOOR_PITCH, last)
    assert abs(film.s_at(FILM_DWELL) - S_STOP) < 0.01 and abs(DOOR_0 - (last - 19 * DOOR_PITCH)) < 0.02
    TIMING.parent.mkdir(parents=True, exist_ok=True)
    TIMING.write_text(json.dumps({"note": "camera arclength per film frame; door tiles on a 35 ft grid, stop at 2362.93",
                                  "frame": [int(f) for f in film.frames], "arclength_m": [round(float(s), 3) for s in film.s]}))
    log(f"wrote {TIMING}")
    return film


# ================================================================ textures (made by glen_park_textures.py)

ATLAS, SLOT_W, SLOT_H = 2048, 680, 340  # advert atlas: 3 columns x 4 rows, one frame (two posters) per slot
AD_W, AD_U = 3.55, (1.60, 3.45)  # [FILM] frame width and height range
PATTERNS = 15  # [NRHP] the beams carry 15 different paint patterns
BEAM_SIDE_V, BEAM_SOFFIT_V = (0.05, 0.58), (0.68, 0.95)  # each pattern's part of its atlas row for the beam's sides and for its underside


MAP_PX = (0, 1366, 500, 676)  # the system map below the posters: x, y, width, height


def map_uv() -> tuple[float, float, float, float]:
    """(u0, v0, u1, v1) of the system map in the atlas."""
    x, y, w, h = MAP_PX
    return ((x + 0.5) / ATLAS, 1 - (y + h - 0.5) / ATLAS, (x + w - 0.5) / ATLAS, 1 - (y + 0.5) / ATLAS)


def ad_uv(n: int) -> tuple[float, float, float, float]:
    """(u0, v0, u1, v1) of advert frame n in the atlas, half a pixel inside its slot."""
    x, y = (n % 3) * SLOT_W, (n // 3) * SLOT_H
    return ((x + 0.5) / ATLAS, 1 - (y + SLOT_H - 0.5) / ATLAS, (x + SLOT_W - 0.5) / ATLAS, 1 - (y + 0.5) / ATLAS)


# ================================================================ materials

def materials() -> SimpleNamespace:
    """Every material. With a texture the colour comes from it (the number is the viewport colour);
    plain colours are sampled from the Commons photos (glen_park_textures.photo_colours). Stone,
    concrete and floor surfaces are procedural (PROC, proc_glen_park.py); they replaced photo and
    film crops whose stretched pixels read as wood grain."""
    m = K.material
    if not (TEX / "colours.json").exists():
        raise FileNotFoundError(f"{TEX / 'colours.json'} is missing: run python3 blender/glen_park_textures.py first")
    c = json.loads((TEX / "colours.json").read_text())
    col = lambda k, d: tuple(c.get(k, d))
    return SimpleNamespace(
        slate=m("slate", (0.22, 0.20, 0.17), 0.85, tex=PROC / "slate.jpg"),  # [CABCAM] Montana slate [NRHP]
        board=m("board_formed", (0.35, 0.34, 0.33), 0.9, tex=PROC / "board.jpg"),  # [PHOTO] boards 0.15 m
        pier=m("pilaster", col("pilaster", (0.40, 0.38, 0.35)), 0.8, tex=PROC / "pilaster.jpg"),  # [CABCAM] smooth pale ribs
        plinth=m("plinth", (0.16, 0.16, 0.15), 0.9),  # [PHOTO] dark concrete at the foot of the wall
        dark=m("dark_concrete", (0.07, 0.07, 0.065), 0.95),
        conc=m("concrete", (0.40, 0.39, 0.37), 0.9, tex=PROC / "concrete.jpg"),
        trackbed=m("trackbed", (0.11, 0.11, 0.115), 0.9, tex=D.bed_picture(115)),  # [CABCAM] the subway's brown bed; level 56 came out at 0.022 in the game, the Cab Cam has 0.052
        marble=m("marble", (0.80, 0.79, 0.76), 0.06, tex=PROC / "marble.jpg", ior=1.6),  # [PHOTO] white marble [NRHP], polished: it carries the lamps
        band=m("granite_band", (0.17, 0.147, 0.124), 0.3),  # [PHOTO 2026] tan-grey bands, a quarter as bright as the marble
        granite=m("granite", (0.70, 0.70, 0.68), 0.45, tex=PROC / "granite.jpg"),  # [PHOTO] Vermont granite [NRHP]
        nosing=m("nosing", col("nosing", (0.62, 0.61, 0.58)), 0.5),  # [FILM] the light strip at the edge
        yellow=m("tactile_yellow", (0.85, 0.72, 0.15), 0.5, tex=PROC / "tactile.jpg"),  # [SRC] ADA 705
        black_tile=m("tactile_black", (0.25, 0.25, 0.25), 0.5, tex=PROC / "door_tile.jpg"),
        beams=m("painted_beams", (0.4, 0.4, 0.4), 0.85, tex=TEX / "beams.png"),  # [DRAWN] colours [PHOTO]
        ribbed=m("ribbed_panels", (0.75, 0.75, 0.74), 0.5, tex=TEX / "ribbed.png"),  # [PHOTO] metal ceiling panels
        steel=m("stainless", (0.62, 0.63, 0.64), 0.35, 0.8, tex=TEX / "stainless.png"),  # [PHOTO] utility strip
        strip_face=m("strip_face", (0.50, 0.51, 0.51), 0.35, 0.25),  # [PHOTO 2018, 2026] its plain steel face
        strip_light=m("strip_light", (1.0, 0.95, 0.85), 0.5, emit=1.6),  # [PHOTO May 2026] the tubes in their trough, dimmer than bare ones
        tray=m("cable_tray", (0.10, 0.10, 0.125), 0.6),  # [PHOTO 2018] dark blue
        trim=m("black_trim", (0.03, 0.03, 0.03), 0.5),
        grey=m("grey_metal", (0.33, 0.35, 0.38), 0.5),
        strut=m("strut_galvanised", (0.50, 0.50, 0.48), 0.6, 0.5),  # [PHOTO] clamps under the platform edge
        frame=m("case_frame", (0.05, 0.05, 0.05), 0.4, 0.5),  # [PHOTO 2018] black frames of the column map cases
        paint=m("white_paint", (0.85, 0.85, 0.85), 0.5),
        # [CABCAM] blank panels read cool mid grey, median sRGB (118, 125, 132), at the 125.5 s stop; 0.86 blew out
        # white up close and 0.55 still rendered (178, 168, 130) from the cab at s 2342
        white_panel=m("white_panel", (0.275, 0.275, 0.265), 0.5),  # a little warmer: [PHOTO May 2026] dull light grey
        clad=m("escalator_cladding", (0.70, 0.65, 0.57), 0.5),  # [PHOTO 2026] off-white sheets round the escalators, a little cream
        door_blue=m("door_blue", (0.06, 0.14, 0.42), 0.5),  # [FILM] the door at the platform end
        liner=m("ring_liner", (0.30, 0.30, 0.29), 0.8, tex=KIT_TEX / "steel_skin_base.jpg"),  # [KIT]
        flange=m("ring_flange", (0.55, 0.54, 0.50), 0.6),
        lining=m("smooth_lining", (0.35, 0.34, 0.32), 0.85, tex=KIT_TEX / "concrete_skin_base.jpg"),  # [KIT]
        dwell_left=m("dwell_left_wall", (0.3, 0.3, 0.3), 0.9, tex=PROC / "end_left.jpg"),  # stained concrete, as 24th St
        dwell_right=m("dwell_right_wall", (0.3, 0.3, 0.3), 0.9, tex=PROC / "end_right.jpg"),
        dwell_head=m("dwell_headwall", (0.3, 0.3, 0.3), 0.9, tex=PROC / "end_head.jpg"),
        tube=m("tube", (1.0, 0.95, 0.85), 0.5, emit=4.0),  # station lighting standard
        cool=m("tube_cool", (0.92, 1.0, 0.80), 0.5, emit=4.0),
        lamp=m("downlight", (1.0, 0.92, 0.78), 0.5, emit=4.0),
        # what the station fittings kit asks for
        stair=m("stair_tread", (0.16, 0.10, 0.075), 0.8),  # [FILM] dark reddish treads, frame 30066
        # the hall and what shows of the concourse (glen_park_hall.py), all drawn after the photos
        cheek=m("stair_cheek", (0.45, 0.43, 0.40), 0.85, tex=PROC / "cheek.jpg"),
        aggregate=m("aggregate", (0.16, 0.135, 0.11), 0.9, tex=PROC / "aggregate.jpg"),
        brick=m("brick_paving", (0.27, 0.08, 0.04), 0.5, tex=PROC / "brick.jpg"),
        mural=m("marble_mural", (0.3, 0.2, 0.2), 0.3, tex=PROC / "mural.jpg"),
        window_blue=m("window_blue", (0.03, 0.12, 0.22), 0.5),
        window=m("window_view", (0.5, 0.6, 0.7), 0.3, tex=PROC / "window.jpg", emit=0.6),
        fibre=m("corrugated_panel", (0.7, 0.8, 0.9), 0.5, tex=PROC / "corrugated.jpg", emit=0.6),
        skylight=m("skylight", (0.85, 0.92, 1.0), 0.5, tex=PROC / "skylight.jpg", emit=0.9),
        esc_end=m("escalator_ends", (0.64, 0.62, 0.58), 0.3, 0.1),  # [PHOTO 2026] the bright low boxes at the foot
        esc_steel=m("escalator_steel", (0.62, 0.60, 0.55), 0.35, 0.15, tex=PROC / "steel_bright.jpg"),  # [PHOTO 2015, 2026] bare brushed steel
        esc_side=m("escalator_side", (0.20, 0.18, 0.155), 0.4, 0.15, tex=PROC / "steel_side.jpg"),  # [PHOTO 2018] dark brown-grey sheets
        fitting=m("hall_fitting", (0.11, 0.092, 0.075), 0.7),  # [PHOTO 2018, 2026] rusty ties and dull loudspeakers
        stone_base=m("escalator_plinth", (0.10, 0.09, 0.08), 0.8),
        strip_under=m("strip_perforated", (0.42, 0.40, 0.35), 0.6),  # [PHOTO 2018] cream perforated sheet, dusty
        handrail=m("handrail", (0.45, 0.46, 0.47), 0.4, 0.6),
        led=m("led_red", (1.0, 0.08, 0.03), 0.5, emit=2.0),
        ads=m("adverts", (1, 1, 1), 0.3, tex=TEX / "ads.jpg", emit=0.9),  # [DRAWN] station_posters_drawn.py; backlit
        dark_board=m("name_board", (0.098, 0.098, 0.102), 0.5, emit=0.35),  # [PHOTO 2018] slate grey, a quarter as bright as the steel behind it; the glow stands for the baked light the sign does not get
        dark_letters=m("name_letters", (0.72, 0.72, 0.70), 0.5, emit=0.08),
        danger=m("danger_sign", (1, 1, 1), 0.5, tex=TEX / "danger_sign.png"),  # [DRAWN] [FILM] wording
        grille=m("vent_grille", (1, 1, 1), 0.6, tex=TEX / "grille.png"),  # [DRAWN] [PHOTO] column vents
    )


# ================================================================ geometry

CAB, HALLVIEW = (0.5, 2.0), (5.0, 2.5)  # where the trackway and the platform are looked at from


WALL_ZONES = (("south", PORTAL_S, HALL[0]), *H.zones(), ("north", HALL[1], PLAT_1))


def wall_top(s: float) -> float:
    """Top of the slate: under the slab in the low sections, up to the concourse in the hall."""
    return H.wall_top(s) if HALL[0] <= s <= HALL[1] else SLAB_U


def trackway(st: K.Station, M: SimpleNamespace) -> None:
    """Both trackways: plinth, slate wall with pilasters, the space under the edge."""
    full = (PORTAL_S, PLAT_1)
    K.mirrored(st, D.trackbed(st, "track_floor", full, (WALL, EDGE), FLOOR, M.trackbed, picture=True))
    K.mirrored(st, K.sweep(st, "plinth", [(WALL, FLOOR), (PLINTH[1], FLOOR), (PLINTH[1], PLINTH[0] - 0.25), (WALL, PLINTH[0])], *full, M.plinth, CAB, tile=(2.0, 1.0)))
    for tag, a, b in WALL_ZONES:
        top = wall_top((a + b) / 2)
        K.mirrored(st, K.sweep(st, f"slate_{tag}", [(WALL, PLINTH[0]), (WALL, top)], a, b, M.slate, CAB, tile=SLATE_TILE, v_origin=0.0))
    for tag, z0, z1 in WALL_ZONES:
        a, b = math.ceil((z0 + 0.12) / PIER_PITCH), math.floor((z1 - 0.12) / PIER_PITCH)
        s0 = a * PIER_PITCH
        top = wall_top(s0 + 1.0)
        pier = K.bevelled(K.box(st, f"pilasters_{tag}", (s0 - 0.10, s0 + 0.10), (WALL, WALL + 0.08), (PLINTH[0], top), M.pier, (0.2, 1.5),
                                drop="y- z- z+"), 0.015)  # [PHOTO] cast concrete, arrises softened
        K.mirrored(st, K.array(pier, b - a + 1, PIER_PITCH))
    plat = (PLAT_0, PLAT_1)
    K.mirrored(st, D.coping(st, "edge_face", plat, EDGE, PLAT, FACE_BOT, M.conc, CAB))
    K.mirrored(st, K.sweep(st, "edge_underside", [(EDGE + 0.03, FACE_BOT), (RECESS, FACE_BOT)], *plat, M.dark, (1.9, 0.0)))
    for piece in D.refuge_conduits(st, "refuge_conduit", plat, RECESS, (0.05, 0.30), M.dark, M.dark):  # in the refuge shadow, as the film shows it
        K.mirrored(st, piece)
    K.mirrored(st, K.sweep(st, "refuge_wall", [(RECESS, FACE_BOT), (RECESS, FLOOR)], *plat, M.dark, CAB))
    # and its south end, which was open too
    K.mirrored(st, K.box(st, "refuge_end", (PORTAL_S, PLAT_0), (EDGE, SIDE), (FLOOR, PLAT), M.conc, (3.0, 3.0)))
    # the refuge's floor: the trackbed stops at the edge, and the cab looked down past it into the void (hole sweep)
    K.mirrored(st, K.sweep(st, "refuge_floor", [(EDGE - 0.02, FLOOR), (RECESS, FLOOR)], *plat, M.dark, (1.9, FLOOR + 1.0)))
    for i, (a, b) in enumerate(WHITE_PANELS):  # [FILM] blank panels on the wall, u 1.66 to 3.45, proud of the pilasters
        # [CABCAM] 2025, 125.9 s: separate pale grey sheets about 1.9 m wide with dark joints, not one white slab
        D.stone_panels(st, f"white_panel_{i}", "l", WALL + 0.09, (a, b), (1.66, 3.45), (1.9, 1.79), M.white_panel, M.trim,
                       joint=0.02, facing=1)
        # [CABCAM] the southbound train has them on its right too, beside its stop (Red ride f0561)
        D.stone_panels(st, f"white_panel_far_{i}", "l", FAR_WALL - 0.09, (a, b), (1.66, 3.45), (1.9, 1.79), M.white_panel, M.trim,
                       joint=0.02, facing=-1)
    for n, a in enumerate(AD_FRAMES):  # [FILM] black frames, two backlit posters each [PHOTO]
        K.box(st, f"ad_frame_{n:02d}", (a, a + AD_W), (WALL, WALL + 0.12), AD_U, M.trim, drop="y-")
        K.picture(st, f"ad_{n:02d}", (st.x(a + AD_W - 0.12), WALL + 0.125, AD_U[1] - 0.12), (-(AD_W - 0.24), 0, 0),
                  (0, 0, -(AD_U[1] - AD_U[0] - 0.24)), M.ads, uv=ad_uv(n))


def painted_beam(st: K.Station, M: SimpleNamespace, name: str, s: float, pattern: int) -> None:
    """One transverse beam from wall to wall, its sides and soffit carrying paint pattern
    `pattern` of the atlas (glen_park_textures.beam_atlas): a row of colour blocks along it."""
    obj = K.box(st, name, (s - BEAM_W / 2, s + BEAM_W / 2), (WALL, FAR_WALL), (BEAM_U, SLAB_U), M.beams, drop="y- y+ z+")
    uvl = obj.data.uv_layers.active.data
    span, depth = FAR_WALL - WALL, SLAB_U - BEAM_U
    for poly in obj.data.polygons:
        for li, vi in zip(poly.loop_indices, poly.vertices):
            co = obj.data.vertices[vi].co
            side = abs(poly.normal.z) < 0.5
            across = (co.z - BEAM_U) / depth if side else (co.x - st.x(s - BEAM_W / 2)) / BEAM_W
            v0, v1 = BEAM_SIDE_V if side else BEAM_SOFFIT_V
            uvl[li].uv = ((co.y - WALL) / span, 1 - (pattern + v0 + (v1 - v0) * across) / PATTERNS)


def low_ceilings(st: K.Station, M: SimpleNamespace) -> None:
    """The two low sections: slab, painted transverse beams, girder, ribbed panels, downlights, and the
    pipe and conduit that hang over the middle of each track."""
    for tag, a, b in (("south", PORTAL_S, HALL[0]), ("north", HALL[1], PLAT_1)):
        K.mirrored(st, K.sweep(st, f"slab_track_{tag}", [(WALL, SLAB_U), (STRIP[1] + 0.4, SLAB_U)], a, b, M.board, CAB, tile=BOARD_TILE))
        K.mirrored(st, K.sweep(st, f"ribbed_{tag}", [(STRIP[1] + 0.4, SLAB_U - 0.02), (GIRDER[0], SLAB_U - 0.02)], a, b, M.ribbed, HALLVIEW, tile=(1.0, 1.0)))
        K.long_box(st, f"girder_{tag}", (a, b), GIRDER[:2], (GIRDER[2], SLAB_U), M.board, BOARD_TILE, drop="z+")  # follows the S-curve
        beam_0 = BEAM_PHASE + math.ceil((a + 0.4 - BEAM_PHASE) / BEAM_PITCH) * BEAM_PITCH  # the hangers are bolted to the beams
        for piece in D.trapeze_conduits(st, f"track_pipes_{tag}", (beam_0 - BEAM_PITCH / 2, b), (-0.32, 0.32), BEAM_U, 4.58, (-0.05,), M.strut, M.paint, radius=0.07, pitch=BEAM_PITCH):
            K.mirrored(st, piece)  # [CABCAM] both 2025 stops: a pipe on pale strut hangers at every beam; [PHOTO May 2026] galvanised grey
        # [PHOTO May 2026] two grey pipes along the top of the trackway wall, on hangers from the beams
        for piece in D.trapeze_conduits(st, f"wall_pipes_{tag}", (beam_0 - BEAM_PITCH / 2, b), (WALL + 0.05, WALL + 0.60), BEAM_U, 4.40, (WALL + 0.22, WALL + 0.45), M.strut, M.strut, radius=0.08, pitch=BEAM_PITCH):
            K.mirrored(st, piece)
        first = math.ceil((a + 0.4 - BEAM_PHASE) / BEAM_PITCH)
        last = math.floor((b - 0.4 - BEAM_PHASE) / BEAM_PITCH)
        for k in range(first, last + 1):
            painted_beam(st, M, f"beam_{tag}_{k}", BEAM_PHASE + k * BEAM_PITCH, (k * 7) % PATTERNS)
            if k % 2 == 0:  # [PHOTO] round downlights in the bays over the platform; every other bay [GUESS]
                s = BEAM_PHASE + (k + 0.5) * BEAM_PITCH
                for l in (CENTRE - 2.4, CENTRE + 2.4):
                    K.cylinder(st, f"downlight_{tag}_{k}_{l:.0f}", s, l, (SLAB_U - 0.12, SLAB_U - 0.02), 0.22, M.lamp, 16, caps=True, crisp=True)
    for s in COLUMNS:  # [NRHP] granite columns with a vent grille near the top of each face [PHOTO]
        # [PHOTO 2018] granite slabs with chamfered arrises on a dark recessed base, some with a map case on the face to the train
        K.box(st, f"column_base_{s:.0f}", (s - COLUMN / 2 + 0.03, s + COLUMN / 2 - 0.03), (CENTRE - COLUMN / 2 + 0.03, CENTRE + COLUMN / 2 - 0.03),
              (PLAT, PLAT + 0.12), M.trim, drop="z+ z-")
        K.bevelled(K.box(st, f"column_{s:.0f}", (s - COLUMN / 2, s + COLUMN / 2), (CENTRE - COLUMN / 2, CENTRE + COLUMN / 2), (PLAT + 0.12, GIRDER[2]),
                         M.granite, (1.2, 1.2), drop="z+ z-"), 0.03)
        if any(abs(s - m) < 1 for m in MAP_COLUMNS):
            D.map_case(st, f"column_case_{s:.0f}", s, CENTRE - COLUMN / 2, (PLAT + 1.0, PLAT + 2.2), 0.91, M.frame, M.ads, uv=map_uv(), proud=H.PROUD)
        K.picture(st, f"column_grille_{s:.0f}", (st.x(s - COLUMN / 2) - 0.005, CENTRE + 0.25, GIRDER[2] - 0.25), (0, -0.5, 0), (0, 0, -0.42), M.grille, crisp=False)
        K.picture(st, f"column_grille_side_{s:.0f}", (st.x(s - 0.25), CENTRE - COLUMN / 2 - 0.005, GIRDER[2] - 0.25), (0.5, 0, 0), (0, 0, -0.42), M.grille, crisp=False)


def floor_pieces() -> list[tuple[float, float, bool]]:
    """(from s, to s, is it a band) along the platform: marble, and at every column line a flush grey band as wide as a column [PHOTO], in the hall too."""
    cuts = [PLAT_0, *(s + side * COLUMN / 2 for s in COLUMN_LINES for side in (-1, 1)), PLAT_1]
    assert cuts == sorted(cuts), "the bands lie on the platform, one after the other"
    return [(a, b, i % 2 == 1) for i, (a, b) in enumerate(zip(cuts, cuts[1:]))]


def platform(st: K.Station, M: SimpleNamespace) -> None:
    """Marble floor with grey granite bands, nosing, tactile strip with its door tiles, benches."""
    inner = NOSING + TACTILE
    across = [(2 * CENTRE - inner, PLAT), (inner, PLAT)]  # from edge to edge: a mirrored half showed the veins doubled along the middle
    for i, (a, b, band) in enumerate(floor_pieces()):
        K.sweep(st, f"floor_band_{i}" if band else f"floor_{i}", across, a, b, M.band if band else M.marble, HALLVIEW, tile=(1.0, 1.0) if band else MARBLE_TILE)
    K.mirrored(st, K.sweep(st, "nosing", [(NOSING, PLAT), (EDGE, PLAT)], PLAT_0, PLAT_1, M.nosing, HALLVIEW))
    # Door tiles and decals where a stopped Fleet of the Future train's doors open (station_details.boarding_marks),
    # not on the 35 ft grid the film and the older photos show: that grid was laid out for the legacy two-door cars.
    D.both_faces(st, (PLAT_0, PLAT_1), D.island_middle("Glen Park"), CENTRE,  # the far face's own stop
                 lambda tag, s: D.boarding_marks(st, f"tactile{tag}", "Glen Park", s, DOOR_TILE, inner, NOSING, PLAT, M.yellow, M.black_tile, HALLVIEW, FONT))
    for i, s in enumerate(BENCHES):  # [NRHP] granite benches between the columns
        D.slab_bench(st, f"bench_{i}", s, CENTRE, PLAT, 2.6, M.granite, depth=0.70, seat=0.48)


def utility_strips(st: K.Station, M: SimpleNamespace) -> None:
    """[NRHP] the suspended utility strips along both platform edges [PHOTO 2018, 2026]: a steel face toward the platform
    with the station signs on it, the tubes in a trough behind it, cream perforated sheet under the rest and a cable tray
    on top, hung from the beams or, in the hall, from rods to the wall."""
    lo, li, bot, top = STRIP
    a, b = PORTAL_S + 0.5, PLAT_1 - 0.2
    near, far, deep = li - TROUGH[0], li - TROUGH[1], bot + TROUGH[2]
    tray_out, tray_in, tray_bot, tray_top = TRAY
    below, above = (2.2, 0.0), ((lo + li) / 2, 9.0)
    for name, profile, mat, seen_from in (  # every sheet looks to one side only, so each has its own
            ("face", [(li, bot), (li, top)], M.strip_face, (CENTRE, bot)), ("lip", [(near, bot), (li, bot)], M.strip_face, below),
            ("sheet", [(lo, bot), (far, bot)], M.strip_under, below), ("back", [(lo, bot), (lo, top)], M.strip_under, CAB),
            ("top", [(lo, top), (li, top)], M.fitting, above),
            ("trough_far", [(far, bot), (far, deep)], M.strip_under, (near, bot)), ("trough_near", [(near, bot), (near, deep)], M.strip_under, (far, bot)),
            ("tray", [(tray_in, tray_bot), (tray_in, tray_top)], M.tray, (CENTRE, tray_bot)),
            ("tray_back", [(tray_out, top), (tray_out, tray_top)], M.tray, CAB), ("tray_top", [(tray_out, tray_top), (tray_in, tray_top)], M.tray, above)):
        K.mirrored(st, K.sweep(st, f"strip_{name}", profile, a, b, mat, seen_from, tile=(2.0, 1.0)))
    K.mirrored(st, K.sweep(st, "strip_tubes", [(far, deep), (near, deep)], a, b, M.strip_light, below, crisp=True))
    for i, s in enumerate(NAME_SIGNS):  # [PHOTO] natural light, March 2018, [CABCAM] 2025: on the platform's side of both strips
        for side, l, facing in (("r", li, 1), ("l", 2 * CENTRE - li, -1)):
            dark_boards.board(st, M, "GLEN PARK", f"name_{side}_{i}", s, l + facing * 0.01, NAME_TOP, (facing,))  # its front 8 cm before the face
    first, last = math.ceil((a - BEAM_PHASE) / BEAM_PITCH), math.floor((b - BEAM_PHASE) / BEAM_PITCH)
    for k in range(first, last + 1, 3):  # rods to the beams [PHOTO]
        s = BEAM_PHASE + k * BEAM_PITCH
        if not HALL[0] < s < HALL[1]:
            K.mirrored(st, K.cylinder(st, f"strip_rod_{k}", s, (lo + li) / 2, (top, BEAM_U), 0.012, M.grey, 6))
    strip_ties(st, M)
    for i, (s, l0, l1) in enumerate(LED_SIGNS):
        train_board(st, M, f"led_{i}", s, (l0, l1))


def strip_ties(st: K.Station, M: SimpleNamespace) -> None:
    """[PHOTO 2018, 2026] in the hall the strips are held to the wall by steel ties, with thin rods that spread up to
    the ceiling; small loudspeakers stand on top of them."""
    lo, li, bot, top = STRIP
    for k in range(math.ceil((HALL[0] + 1 - TIE_0) / TIE_PITCH), math.floor((HALL[1] - 1 - TIE_0) / TIE_PITCH) + 1):
        s = TIE_0 + k * TIE_PITCH
        up = wall_top(s) + (0.02 if s < H.CROSS_WALL[0] else -0.02)
        K.mirrored(st, K.box(st, f"strip_tie_{k}", (s - 0.04, s + 0.04), (WALL + 0.05, TRAY[1] + 0.05), (TRAY[3], TRAY[3] + 0.08), M.fitting))
        for side in (-1, 1):
            K.mirrored(st, K.pipe(st, f"strip_rod_hall_{k}_{side}", [(st.x(s), lo + 0.3, top), (st.x(s + side * 0.9), lo - 0.9, up)], 0.012, M.trim))
        K.mirrored(st, K.box(st, f"speaker_{k}", (s + 1.6, s + 1.95), (TRAY[0] - 0.02, TRAY[1] + 0.03), (TRAY[3], TRAY[3] + 0.32), M.fitting, drop="z-"))


def train_board(st: K.Station, M: SimpleNamespace, name: str, s: float, l: tuple[float, float]) -> None:
    """One of the red train boards that hang across the platform, read from both ways [PHOTO 2018]; the game sets the words."""
    K.box(st, f"{name}_body", (s - 0.10, s + 0.10), l, (3.30, 3.88), M.trim)
    up = H.JOIST_U if HALL[0] < s < HALL[1] else BEAM_U
    for side in (-1, 1):
        for i, (words, high, u) in enumerate((("ANTIOCH", 0.16, 3.62), ("10 CAR TRAIN", 0.09, 3.42))):
            text = K.text(st, f"{name}_text{i}_{side}", words, high, M.led, font=FONT, crisp=True)
            text.location, text.rotation_euler = (st.x(s) + side * 0.105, sum(l) / 2, u), (math.pi / 2, 0, side * math.pi / 2)
        K.cylinder(st, f"{name}_rod_{side}", s, sum(l) / 2 + side * 0.5, (3.88, up), 0.015, M.trim, 6)


def ends(st: K.Station, M: SimpleNamespace) -> None:
    """South portal and ring bore stub; north end wall, box and smooth bore stub [FILM, KIT]."""
    K.mirrored(st, K.headwall(st, TK, "headwall_south", PORTAL_S, (WALL - 0.6, CENTRE), (FLOOR, SLAB_U + 0.3), M.conc, radius=TK["BORE_R"] + 0.01))  # a centimetre back, or the ring and the skin cut through each other in teeth
    K.bore_stub(st, TK, S_BEGIN, PORTAL_S, M.liner, M.flange, M.grey, M.cool, FLOOR, name="ring_bore", light_at=None)
    K.box(st, "south_end_wall", (PORTAL_S - 0.19, PLAT_0), (SIDE, 2 * CENTRE - SIDE), (PLAT, SLAB_U), M.board, BOARD_TILE)
    for side, l in (("near", 3.7), ("far", 2 * CENTRE - 3.7)):  # [CABCAM] the southbound stop (s 40144) shows both, small and yellow, on the bare wall; place +- 0.3 m
        amber_boards.board(st, M, f"exit_sign_south_{side}", PLAT_0 + 0.05, l, 3.62, {1: amber_boards.Face(None, small=("EMERGENCY ONLY",))}, half=0.04, wide=1.52, high=0.23)
    # north: platform end wall with the blue door and exit sign, the gate, the box, the bore
    # on the far side it reaches the tunnel's own face [KIT section]; a slit stood open between them
    K.box(st, "north_end_wall", (PLAT_1, PLAT_1 + 0.4), (SIDE + 0.01, 2 * CENTRE - TK["BOX_LEFT"] + 0.02), (PLAT, SLAB_U), M.board, BOARD_TILE)  # [FILM] rough grey, not slate
    K.box(st, "north_end_lintel", (PLAT_1, PLAT_1 + 0.4), (2 * CENTRE - TK["BOX_LEFT"] - 0.02, 2 * CENTRE - WALL + 0.1), (TK["BOX_TOP"] - 0.02, SLAB_U), M.conc)  # over the far tunnel's mouth
    face, side = END_ROOM
    K.box(st, "end_room", (face, PLAT_1), (side, 2 * CENTRE - side), (PLAT, SLAB_U), M.board, BOARD_TILE, drop="x+ z- z+")
    K.box(st, "end_room_plinth", (face - 0.03, PLAT_1), (side - 0.03, 2 * CENTRE - side + 0.03), (PLAT, PLAT + 0.17), M.granite, (1.2, 1.2), drop="x+ z-")  # [FILM] pale stone
    for far, l in enumerate((3.71, 2 * CENTRE - 3.71)):
        Doors.door(st, M, f"end_door_{far}", (PLAT_1 - 0.02, l, PLAT), -1, M.door_blue, Doors.PLAIN, across=True, wide=0.98, high=2.24, hinge=(-1, 1)[far])  # [FILM] frames 30410 and 30440; the far one is the dark blue beside the room
    K.mirrored(st, K.box(st, "end_door_frame", (PLAT_1 - 0.02, PLAT_1), (3.10, 4.32), (PLAT, PLAT + 2.36), M.conc, drop="x+"))
    for tag, l in (("", 3.7), ("_far", 2 * CENTRE - 3.7)):  # [FILM]; the far one as at the other end [CABCAM]
        amber_boards.board(st, M, f"exit_sign{tag}", PLAT_1 - 0.05, l, 3.70, {-1: amber_boards.Face(None, small=("EMERGENCY ONLY",))}, half=0.04, wide=1.52, high=0.23)
    a, b = PLAT_1, MOUTH_N  # the box past the platform end, textured from the stopped frame
    K.sweep(st, "box_walk", [(SIDE, WALK), (TK["WALK_EDGE"], WALK), (TK["WALK_EDGE"], FLOOR)], LEDGE_END, b, M.conc, (0.5, 2.5), tile=(3.0, 3.0))
    K.box(st, "gate_ledge", (a, LEDGE_END), (EDGE, SIDE), (FLOOR, PLAT), M.conc, (3.0, 3.0))
    K.sweep(st, "box_left_wall", [(SIDE, WALK), (SIDE, SLAB_U)], a, b, M.dwell_left, CAB, tile=(b - a, SLAB_U - WALK), s_origin=a)
    K.sweep(st, "box_right_wall", [(BOX_RIGHT, FLOOR), (BOX_RIGHT, SLAB_U)], a, b, M.dwell_right, CAB, tile=(b - a, SLAB_U - FLOOR), s_origin=a)
    K.sweep(st, "box_floor", [(BOX_RIGHT, FLOOR), (EDGE, FLOOR)], a, b, M.dark, (0.0, 3.0))
    K.sweep(st, "box_ceiling", [(BOX_RIGHT, SLAB_U), (SIDE, SLAB_U)], a, b, M.dark, CAB)
    K.box(st, "box_return", (a, a + 0.3), (BOX_RIGHT, WALL), (FLOOR, SLAB_U), M.conc)
    head = K.headwall(st, TK, "headwall_north", MOUTH_N, (BOX_RIGHT - 0.3, SIDE + 0.3), (FLOOR, SLAB_U + 0.3), M.dwell_head, radius=TK["BORE_R"] + 0.01)
    uv_on_cross_plane(head, st, (BOX_RIGHT, SIDE), (FLOOR, SLAB_U))
    K.smooth_bore_stub(st, TK, MOUTH_N, S_END, FLOOR, M.lining, M.grey)
    x = st.x(GATE_N)  # [FILM] gate on the ledge with its DANGER sign, frames 30440 and 30800
    import platform_end_exits as X  # The barred gate with its track-side corner cut, as in BART's 2025 Cab Cam, at the film's height here
    X.bar_gate(st, "gate_north", GATE_N, 2.0, 2.85, PLAT, PLAT + 0.93, M.paint)
    K.picture(st, "danger_sign", (x - 0.03, 2.58, 1.62), (0, -0.30, 0), (0, 0, -0.26), M.danger)
    K.picture(st, "danger_sign_back", (x - 0.028, 2.28, 1.62), (0, 0.30, 0), (0, 0, -0.26), M.paint)  # plain back 2 mm behind, seen from the tunnel
    for o in X.bar_gate(st, "gate_south", PLAT_0 + 0.15, EDGE + 0.15, SIDE - 0.1, PLAT, PLAT + 0.95, M.paint):
        K.mirrored(st, o)
    # The south gate's DANGER sheet like the north one's, read from the platform; its twin flipped back so it reads right
    xs, mid = st.x(PLAT_0 + 0.15), (EDGE + 0.15 + SIDE - 0.1) / 2
    for name, dx, l0, dl, mat in (("danger_sign_south", 0.03, mid - 0.15, 0.30, M.danger), ("danger_sign_south_back", 0.028, mid + 0.15, -0.30, M.paint)):
        mod = K.mirrored(st, K.picture(st, name, (xs + dx, l0, PLAT + 0.70), (0, dl, 0), (0, 0, -0.26), mat)).modifiers[-1]
        mod.use_mirror_u, mod.mirror_offset_u = True, 0.0


def uv_on_cross_plane(obj: "bpy.types.Object", st: K.Station, l: tuple[float, float], u: tuple[float, float]) -> None:
    """UVs of a wall across the track laid out as a film crop of that plane: l from right to left, u up."""
    uvl = obj.data.uv_layers.active.data
    for poly in obj.data.polygons:
        for li, vi in zip(poly.loop_indices, poly.vertices):
            co = obj.data.vertices[vi].co
            uvl[li].uv = ((l[1] - co.y) / (l[1] - l[0]), (co.z - u[0]) / (u[1] - u[0]))


# [CABCAM] the lamps' colour and power against the film, at the stop (2Kqd at 125.5 s,
# data/cabcam/frames/2Kqd_125.5_stop.png, cab view at s 2342, fov 72), in two passes.
# Colour: every surface wanted more blue. lin(Cab Cam) / lin(sim) over its luminance came to a median
# of (0.85, 1.01, 1.64) across slate, pilaster, floor, tactile, trackbed and granite, then (0.78, 1.02,
# 1.38) after the first step. That is the light, not the materials, so the electric lamps take it,
# damped like a hue step of the albedo calibration (power 0.4, the grade boosts saturation) and at
# unchanged luminance. Daylight from the skylights keeps its own colour.
# Power: the floor, tactile strip and granite column first rendered 6 to 10 times the film's brightness
# (median 0.166 of it), so all the platform lamps took 0.166 ** 0.7. Then the platform sat near the
# film (0.7 to 1.2) and the trackway side, which the tubes light, at a third of it (slate 1.6,
# trackbed 3.4, pilaster 6.6 times too dark), so the tubes took 3.4 ** 0.7 back.
# Then a joint fit: each lamp group baked alone at the stop, and the group powers fitted
# together with the surface gains in scene light against the Cab Cam (2Kqd 125.5 s). It set the tubes
# to 0.765 of their power. It wanted the platform lamps off; they
# keep 0.3 of their power because they are real fittings, which costs 0.2 levels of the mean error.
LAMP_TILT = (0.849, 1.010, 1.385)
PLATFORM_POWER = 0.085  # downlights and the uplights on top of the strips
TUBE_POWER = 0.513  # the strip tubes over the platform edge
# The pilasters have no lamps at the foot: no photo (2005 to 2026) shows one, and in the Cab Cam they are
# evenly lit from above.

MAIN_SKY_W, SHAFT_SKY_W = 4000.0, 600.0  # [GUESS] the daylight, until the hall has been compared with the photos
CAGED_W = 60.0  # [GUESS] each caged lamp under the escalators


def bake_lights(st: K.Station) -> None:
    """Real lamps at the fixtures, for the Cycles bake only.

    BAKE_ONLY=<group> bakes one lamp group (tubes, platform or sky; "none" for none of them)
    with the others at 0 W. The hall, advert and end lamps stay on in every bake, so a group's own
    light is its bake minus the "none" bake, and a calibration can fit the groups' powers together.
    """
    only = os.environ.get("BAKE_ONLY")
    on = lambda group, w: w if only in (None, group) else 0.0
    warm, tube, day = (1.0, 0.86, 0.66), (1.0, 0.95, 0.85), (0.80, 0.88, 1.0)
    lamp = lambda name, kind, loc, power, colour, **k: K.bake_lamp(
        st, name, kind, loc, power, tuple(c * t for c, t in zip(colour, LAMP_TILT)), **k)
    lo, li, bot, _ = STRIP
    s = PORTAL_S + 1.0
    i = 0
    while s < PLAT_1 - 0.5:  # [NRHP] the strips light the platform edge and the trackway wall
        for side, l in enumerate((li - 0.11, 2 * CENTRE - li + 0.11)):
            lamp(f"tube_{i}_{side}", "POINT", (st.x(s), l, bot - 0.12), on("tubes", 160.0 * TUBE_POWER), tube, shadow_soft_size=0.4)
        s, i = s + 2 * BEAM_PITCH, i + 1
    s = BEAM_PHASE + math.ceil((PORTAL_S + 1.0 - BEAM_PHASE) / BEAM_PITCH) * BEAM_PITCH + BEAM_PITCH / 2
    while s < PLAT_1 - 0.5:  # [GUESS] lamps on top of the strips: the film shows the beams over the track brightly lit from below
        if not H.OPEN_AT < s < H.CROSS_WALL[0]:  # the photos show the panels between the joists dimly lit
            for side, l in enumerate(((lo + li) / 2, 2 * CENTRE - (lo + li) / 2)):
                o = lamp(f"strip_up_{s:.0f}_{side}", "SPOT", (st.x(s), l, TRAY[3] + 0.1), on("platform", 150.0 * PLATFORM_POWER), warm,
                         spot_size=math.radians(140), spot_blend=0.5, shadow_soft_size=0.2)
                o.rotation_euler = (0.0, math.pi, 0.0)  # pointing up
        s += 2 * BEAM_PITCH
    for tag, a, b in (("south", PORTAL_S, HALL[0]), ("north", HALL[1], PLAT_1)):  # downlights [PHOTO]
        for k in range(math.ceil((a + 0.4 - BEAM_PHASE) / BEAM_PITCH), math.floor((b - 0.4 - BEAM_PHASE) / BEAM_PITCH) + 1, 2):
            for l in (CENTRE - 2.4, CENTRE + 2.4):
                lamp(f"down_{tag}_{k}_{l:.0f}", "SPOT", (st.x(BEAM_PHASE + (k + 0.5) * BEAM_PITCH), l, SLAB_U - 0.15), on("platform", 400.0 * PLATFORM_POWER), warm,
                     spot_size=math.radians(110), spot_blend=0.5, shadow_soft_size=0.15)
    wide = 2 * (CENTRE - H.PLANTER_IN) - 0.4
    for tag, a, b, power in (("main", HALL[0] + 0.4, H.END_WALL - 0.3, MAIN_SKY_W), ("shaft", H.END_WALL + 0.4, H.CROSS_WALL[0] - 0.1, SHAFT_SKY_W)):
        # [AR] daylight from the two skylights: one over the concourse, one over the second escalator's foot
        K.bake_lamp(st, f"sky_{tag}", "AREA", (st.x((a + b) / 2), CENTRE, H.EAVES + 0.6 if tag == "main" else H.GLASS_EDGE - 0.2), on("sky", power), day,
                    shape="RECTANGLE", size=b - a, size_y=wide)
    for i, (top, back) in enumerate(zip(H.ESCALATOR_TOPS, H.ESCALATOR_BACKS)):  # [PHOTO] the two caged lamps under each escalator
        for k, s in enumerate((back - 1.2, back - 8.3)):
            under = PLAT + (H.escalator_foot(top) - 1.6 - s) * math.tan(math.radians(30)) - H.TRUSS_DEEP
            lamp(f"caged_{i}_{k}", "SPOT", (st.x(s), H.ESC_MID, under - 0.6), CAGED_W, warm, spot_size=math.radians(150), spot_blend=0.6, shadow_soft_size=0.15)
    for n, a in enumerate(AD_FRAMES):
        lamp(f"ad_{n}", "POINT", (st.x(a + AD_W / 2), WALL + 0.5, 2.5), 12.0, (1.0, 0.95, 0.85), shadow_soft_size=0.8)
    lamp("end_box", "POINT", (st.x(PLAT_1 + 2.5), 1.0, 3.6), 90.0, (0.95, 0.9, 0.75), shadow_soft_size=0.4)  # [FILM] the box past the end is dimly lit
    lamp("ring_bore", "POINT", (st.x(S_BEGIN + 8.0), 1.6, 3.4), 80.0, (0.85, 1.0, 0.7), shadow_soft_size=0.3)


# ================================================================ stages

def build() -> K.Station:
    K.reset_datablocks(KEY, TITLE)
    st = K.Station(KEY, TITLE, S_BEGIN, S_END)
    st.mirror.location = (0.0, CENTRE, 0.0)
    M = materials()
    trackway(st, M)
    low_ceilings(st, M)
    H.hall(st, M)
    H.climbs(st, M, map_uv())
    platform(st, M)
    utility_strips(st, M)
    ends(st, M)
    K.cab_camera(st, CAM)
    log(f"modelled {len(st.coll.objects)} objects")
    return st


BAKE_GAIN, EMIT = 1.25, 1.0  # tuned by eye against the film


def finish(st: K.Station) -> list:
    if "--gpu" in sys.argv:  # the Metal GPU (blender/cycles_gpu.py); CPU by default, a GPU bake can peak near 8 GB
        from cycles_gpu import use_gpu
        use_gpu(bpy.context.scene)
    bake_lights(st)
    # the station lighting standard: 2048 px, one texel size everywhere.
    # min_used: the chunks full of pilasters and beams pack their lightmaps less tightly than Montgomery's
    return K.bake_chunks(st, CHUNKS, BAKE, bake="--no-bake" not in sys.argv, gain=BAKE_GAIN, emit=EMIT, min_used=0.2,
                         size=2048, samples=64, blur=2, bend=True, light_only=True)


def export(chunks: list) -> dict:
    out = os.environ.get("EXPORT_DIR")  # a trial build (BAKE_ONLY) goes here, not into the game's assets
    res = K.export_glb(chunks, Path(out) / GLB.name if out else GLB, D.JPEG_QUALITY)
    if out:
        log(f"wrote {Path(out) / GLB.name}: {json.dumps(res)}")
        return res
    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST.write_text(json.dumps({"url": "sf/stations/glen_park.glb", "kind": "station", "name": "Glen Park",
                                    "s0": S_BEGIN, "s1": S_END}, indent=1) + "\n")
    assert res["triangles"] < 300_000 and res["mb"] < 40, res
    log(f"wrote {GLB}: {json.dumps(res)}")
    return res


SHOT_FRAMES = [29945, 29990, 30030, 30066, 30092, 30118, 30160, 30240, 30300, 30440, FILM_DWELL]


def shots(st: K.Station) -> None:
    pairs = K.film_shots(st, CAM, film_timing(), SHOT_FRAMES, FILM_STOP, SHOTS)
    (SHOTS / "pairs.json").write_text(json.dumps([[str(a), str(b), c] for a, b, c in pairs]))


def sheet() -> None:
    """Film beside render, one row per moment (system Python, Pillow)."""
    pairs = [(Path(a), Path(b), c) for a, b, c in json.loads((SHOTS / "pairs.json").read_text())]
    K.side_by_side(pairs, SHOTS / "glen_park_compare.jpg", width=480)
    K.side_by_side(pairs[:6], SHOTS / "glen_park_compare_a.jpg")
    K.side_by_side(pairs[6:], SHOTS / "glen_park_compare_b.jpg")
    log("sheets in", SHOTS)


def main() -> None:
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    stages = {a for a in args if not a.startswith("--")} or {"all"}
    want = lambda s: s in stages or "all" in stages
    if "sheet" in stages:
        sheet()
    if "timing" in stages:
        film_timing()
    if bpy is None or not ({"model", "export", "shots", "save", "all"} & stages):
        return
    bpy.ops.wm.read_factory_settings(use_empty=True)
    K.reference_track(("track_s02000", "track_s02250", "tunnel_s02000", "tunnel_s02250"))
    st = build()
    chunks = finish(st)
    if want("export"):
        export(chunks)
    if want("shots"):
        shots(st)
    if want("save"):
        K.save_blend(st, DATA / "glen_park.blend")


if __name__ == "__main__":
    main()
