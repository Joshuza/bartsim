"""Civic Center / UN Plaza station, as seen from the cab of an East Bay-bound train, built in Blender.

What it makes: the platform level from 20 m before the platform to 20 m past it (trackway, island
platform, ceiling, lights, signs, adverts, the box sections at both ends and the bore stubs up to
the tunnel model), with its lighting baked in, exported as assets/sf/stations/civic_center.glb.
The method is Montgomery St's (docs/station-modelling.md). Civic Center is of the same Market
Street family but differs a lot: one row of black square columns down the middle instead of two
of round ones, a ceiling of deep concrete beams across the whole box every 8 ft 9 in instead of
coffers, slatted ceilings round the stairs, a marble floor, a blue band, wall panels with rounded
joints every 4 m, three round medallions on the far wall (two bronze heads and the UN emblem),
and a grey brick end room.

How to run it. Everything, headless (low priority; one Blender at a time):
  python3 blender/civic_center_textures.py        # textures and photo credits (plain Python)
  nice -n 10 /Applications/Blender.app/Contents/MacOS/Blender --background \\
      --python blender/build_station_civic_center.py -- all
  python3 blender/build_station_civic_center.py sheet   # the film-beside-render comparison sheet
Stages: model, export, shots, save (or all); add --no-bake to skip the lighting bake, --gpu to bake on the GPU.

Where every number comes from is marked next to it:
  [FILM]   measured in the cab film (Tunnel Vision, frames 39840 to 41038): plane mosaics and
           single slow or stopped frames, with blender/station_film.py. Camera as in station_film.py.
  [PHOTO]  openly licensed photos, listed in data/stations/civic_center/sources.csv.
  [SRC]    published: BART System Facts (700 ft platforms, 70 ft cars); ADA Standards 705
           (detectable warning 24 in wide); J. D. Rogers, Engineering Geology of the BART System
           (17 ft bore, 30 in rings); the 1966 drawing "Civic Center Station, platform plans and
           longitudinal section" (Reid and Tarics / PBTB, scan by Eric Fischer, CC BY 2.0).
  [MONT]   as at Montgomery St, where the film here is too blurred to measure.
  [1966]   that drawing's 5k scan, read again for the climbs and the columns.
  [KIT]    the tunnel kit, blender/build_tunnels.py, so the bore here meets its bore.
  [GUESS]  not visible in the film or the photos, or not measurable; chosen to look plausible.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import civic_center_climbs as CC  # noqa: E402
import market_signs as MS  # noqa: E402
import station_concourse as C  # noqa: E402
import station_details as D  # noqa: E402
import station_film as F  # noqa: E402
import station_kit as K  # noqa: E402
import way_boards as WB  # noqa: E402
from station_kit import FT, IN, ROOT  # noqa: E402

try:
    import bpy
except ImportError:  # timing and textures also run in system Python
    bpy = None

KEY, TITLE, NAME = "civic_center", "Station: Civic Center", "Civic Center / UN Plaza"
DATA = ROOT / "data" / "stations" / "civic_center"
SURF = DATA / "tex_proc"  # proc_market_street.py: walls, floors and strips; TEX keeps the drawn signs and the posters
TEX, REF, SHOTS, BAKE, FRAMES = DATA / "tex", DATA / "ref", DATA / "shots", DATA / "bake", DATA / "frames"
GLB = ROOT / "assets" / "sf" / "stations" / "civic_center.glb"
MANIFEST = ROOT / "assets" / "sf" / "models.d" / "station_civic_center.json"
TIMING = DATA / "film_timing.json"
FONT = Path("/System/Library/Fonts/Supplemental/Arial Bold.ttf")
SAFETY_FONT = Path(__file__).resolve().parents[1] / "data" / "fonts" / "OpenSans-w700-100.ttf"  # safety and warning signs: Open Sans
FONT_PLAIN = Path("/System/Library/Fonts/Supplemental/Arial.ttf")

CAM = F.FilmCamera(cx=946.0, cy=524.0)  # [FILM] vanishing point of the tactile strip edges, median of seven slow frames

# ---------------------------------------------------------------- along the track (arclength, m)
FILM_FIRST, FILM_STOP, FILM_DWELL = 39840, 40478, 40800
S_STOP = 8240.35 - 2.0  # nose 2 m short of the platform end of centerline.json, as at Montgomery
# [FILM] door tiles 1 to 19 in film_alignment.json's timing (tile 0 is hidden); 35 ft apart [SRC].
# Here the alignment's timing was 2.5 % short.
DOOR_MARKS_ALIGN = [8049.12, 8059.60, 8069.82, 8080.12, 8090.60, 8100.70, 8110.75, 8121.25, 8131.70, 8142.27,
                    8152.90, 8163.43, 8173.95, 8184.27, 8194.50, 8205.17, 8215.60, 8225.90, 8236.42]
DOOR_PITCH = 35 * FT
DOOR_0 = 8031.63
DOOR_TILE = 1.05  # [FILM] 0.9 to 1.15 m in the mosaic
BAY = DOOR_PITCH  # [FILM] columns 10.6 to 10.9 m apart where two are seen together
BEAM_PITCH = BAY / 4  # [FILM] the ceiling beams repeat every 2.65 m (autocorrelation of a ceiling mosaic): four per bay
COL_0 = 8037.5  # [FILM] first column of the grid, triangulated in frames 39960 to 40290 (column feet and sides)
COLUMNS = 19  # [FILM, 1966] the row is whole: beside the climbs, columns stand between their two lanes
TK = K.tunnel_kit()
S_BEGIN, S_END = TK["RINGS_TO_HEADWALL"]["Civic Center"], K.station_gap("Civic Center", TK["STATION_BOX_M"])[1]  # [KIT] the box, not the platform, sets the joint
PORTAL_IN, PORTAL_OUT = 8020.0, 8244.5  # [FILM] headwalls: wall mosaic (near), dwell frame 40800 (far)
PLAT_0, PLAT_1 = 8029.5, 8237.0  # [FILM] floor mosaic (near); the gate, about 3.7 m ahead in frame 40380 (far)
YELLOW_0, YELLOW_1 = 8030.9, 8235.5  # [FILM]
WHITE_0, WHITE_1 = 8028.0, 8235.5  # [FILM] the panelled wall; the box sections either side are bare dark concrete
CHUNKS = [S_BEGIN, 8045.0, 8075.0, 8105.0, 8135.0, 8165.0, 8195.0, 8225.0, S_END]

# ---------------------------------------------------------------- cross-section (l left, u up, m)
WALL = -1.86  # [FILM] plane_ratio of wall mosaics at 6 and 12 m
FLOOR = -0.43  # [MONT]
EDGE, PLAT = 1.69, 1.07  # [FILM] top from the tactile strip edges in slow frames (edge 1.66); edge 1.69 m from the track centre at every station: the Fleet of the Future is 126 in (3.20 m) wide at the carbody (bart.gov System Facts) and its open doors reach 1.64 m; 49 CFR 38.53(d)(1) allows at most 3 in between door and platform
TACTILE = 24 * IN
FACE_BOT, RECESS = 0.75, 2.30  # [MONT]
CENTRE = 7.0  # [FILM] the column row: 6.7 to 7.2 from the column feet and sides; also the platform's middle
COL_W = CC.COL_W  # [FILM] square black columns, 0.86 to 0.92 m over six frames
SIDE = 2.70  # [MONT] box walls beyond the platform; the dwell crop fits it
WALK = 0.73  # [KIT]
CEIL = 4.76  # [FILM] the slab between the beams: plane_ratio of a ceiling mosaic over the track
BEAM_BOT, BEAM_W = 4.22, 0.45  # [FILM] beam soffit (ceiling mosaics are sharpest at 4.2 to 4.4); width [PHOTO 2026]
DADO_TOP, PANEL_TOP, GROOVE, BAND_0, BAND_1 = 0.88, 2.72, 0.05, 3.75, 4.28  # [FILM] wall mosaic profile at 40 px/m
PANEL_W, PANEL_JOINT = 4.0, 8043.1  # [FILM] rounded joints every 4.0 m: wall mosaic (8043.5 +- 0.3) and frame 40300 (8231.1)
FLOOR_TILE = 3.6  # the marble picture's repeat, 8 rows of 4 slabs (proc_civic_center.marble_rows)
# [FILM] advert frames: the panel each fills, from the wall mosaic at 40 px/m; two posters each
ADS = (8091.75, 8095.75, 8103.6, 8107.7, 8118.0, 8122.0, 8158.0, 8162.0, 8173.9, 8177.9, 8185.6, 8189.75)
AD_W, AD_U = 3.5, (1.05, 2.45)
PLAQUES = (8045.75, 8061.5, 8081.5, 8101.25, 8131.6, 8151.6, 8183.4, 8203.6, 8223.5)  # [FILM] "Civic Center Station" plates [PHOTO 2026]
BROWN_SIGN = 8074.5  # [FILM] small, high on the wall
# [PHOTO 2022, detail00] round medallions on three panels side by side, a bronze head, the UN emblem, a bronze head, each
# about two thirds of the panel's height across. These three panels are one sheet from the dado to the top of the blue band, which they
# cover (platform video UKNuRf10YCY at 29.5 s and 225 s). They are on the far wall, past the southbound track: the
# northbound film shows none on its side. Which panels is a [GUESS] from the 2022 photo, taken near the platform's
# south end (low s): two panels in, clear of the plate at 8045.75
MEDALLIONS = ((8049.1, "head"), (8053.1, "un"), (8057.1, "head"))
MEDALLION_R, MEDALLION_U = 1.17, 2.58
TALL_GAP = 0.14  # [PHOTO detail00] between two tall panels
SHEET_M = 1.22  # [PHOTO June 2026] the steel sheets on the climbs' sides, seam to seam: a 4 ft sheet
PATCH_L = 3.95  # [PHOTO 2021 video, June 2026] the dark terrazzo reaches about 0.65 m past a climb's side
FLOOR_JOINTS = BAY / 2  # [PHOTO 2021 video] a dark joint across the whole marble floor about every 5 m
BAND_NAMES = (8041.75, 8057.75, 8077.75, 8097.75, 8123.75, 8159.25, 8187.25, 8207.75, 8227.5)  # [FILM] "Civic Center" on the band
ARROW_SIGNS = (8165.4, 8190.4, 8211.6)  # [FILM] small white signs with a red arrow ("5 CARS" [PHOTO 2017])
# [FILM, CABCAM] the ceiling is slatted from column to column where a climb goes up, on over the track to the wall
SLATS = tuple((CC.column(i), CC.column(i + 1)) for i in (4, 7, 12, 15))
SLAT_L = CC.WELL_L[0] - 0.22  # as far as the beam that frames the opening
SLAT_LIGHTS = (-1.1, 0.5, 2.05)  # [FILM] flush lights 1.1 m long, three across each slatted bay
SLAT_LOUVRE = 3.17  # [CABCAM 189.8 s, PHOTO June 2026] a black louvre of a light's size at the platform end of each row
SLAT_ROW = 0.30  # [PHOTO June 2026] the row of lights, louvres and blank plates across the middle of each bay between two beams
SLOT_PITCH = 0.13  # [CABCAM 189.8 s] about nine slots to the length of a lamp
SLAT_FACE = BEAM_BOT + 0.03  # [PHOTO June 2026] the panels sit between the beams, whose undersides show as pale bands
OVER_TRACK = WALL + 0.05  # [CABCAM] red f0381: the bays from the middle of the platform north run on over the track to the wall
LED_SIGNS = (8055.5, 8096.5, 8139.5, 8185.5)  # [FILM] red arrival signs in the ceiling mosaic, +- 2 m
DIRECTION_SIGNS = (8093.0, 8124.5, 8161.5, 8192.0)  # [FILM] black signs with white wording, +- 2 m
NAME_SIGNS = (8047.0, 8080.0, 8113.0, 8146.0, 8179.0, 8212.0)  # [FILM] "Civic Center" lightboxes along the edge, +- 2 m
DRUMS = (2, 6, 9, 10, 13)  # [FILM, CABCAM] round black stone benches, each halfway from this column to the next
DRUM_R, DRUM_HIGH = 0.68, 0.45  # [FILM, CABCAM]
END_ROOM = (CC.BRICK_S, CC.LIFT_L[0])  # [FILM] grey brick end room: its face (floor line in 40290) and how far left it reaches
END_WALL = (8238.6, 8244.3)  # left box wall from the dwell frame: plywood panel, louvre, conduits


def log(*a: object) -> None:
    print("[civic center]", *a, flush=True)


# ================================================================ timing

def film_timing() -> F.Film:
    """Per-frame camera arclength: the alignment's timing stretched so the door tiles land on the
    35 ft grid, with the stop at S_STOP (as build_station_powell.film_timing)."""
    if TIMING.exists():
        d = json.loads(TIMING.read_text())
        return F.Film(FRAMES, np.array(d["frame"]), np.array(d["arclength_m"]), CAM, ref_dir=REF)
    film = F.Film.from_alignment(FRAMES, FILM_FIRST, FILM_STOP, cam=CAM, ref_dir=REF)
    m = DOOR_MARKS_ALIGN
    k = DOOR_PITCH * (len(m) - 1) / (m[-1] - m[0])
    last = S_STOP - (film.s[-1] - m[-1]) * k
    film = film.retimed(m, DOOR_PITCH, last)
    assert abs(film.s[-1] - S_STOP) < 0.01 and abs(last - len(m) * DOOR_PITCH - DOOR_0) < 0.02
    TIMING.parent.mkdir(parents=True, exist_ok=True)
    TIMING.write_text(json.dumps({"note": f"camera arclength per film frame; door tiles on a 35 ft grid, stop at {S_STOP}",
                                  "frame": [int(f) for f in film.frames], "arclength_m": [round(float(s), 3) for s in film.s]}))
    log(f"wrote {TIMING}: {film.s[0]:.2f} to {film.s[-1]:.2f} m")
    return film


ATLAS, SLOT_W, SLOT_H = 2048, 680, 340  # advert atlas: 3 columns x 6 rows


MAP_PX = (0, 1368, 640, 660)  # the system map for the map cases, in the atlas's free lower part: x, y, width, height
EMBLEM_PX = (648, 1368, 330, 340)  # [PHOTO 2026] the blue and white sheet beside it


def ad_uv(n: int) -> tuple[float, float, float, float]:
    return atlas_uv((n % 3) * SLOT_W, (n // 3) * SLOT_H, SLOT_W - 8, SLOT_H - 70)


def atlas_uv(x: int, y: int, w: int, h: int) -> tuple[float, float, float, float]:
    return ((x + 0.5) / ATLAS, 1 - (y + h - 0.5) / ATLAS, (x + w - 0.5) / ATLAS, 1 - (y + 0.5) / ATLAS)


# ================================================================ materials

def materials() -> SimpleNamespace:
    """Plain colours are the numbers measured in the January 2026 photo (sRGB), given to Blender as
    they are, the convention Montgomery St set (build_station_montgomery.materials)."""
    m = K.material
    return SimpleNamespace(
        panel=m("wall_panel", (0.75, 0.76, 0.77), 0.4, tex=SURF / "wall_panel.jpg"),  # [FILM] joints and stains, [PHOTO] colour, a neutral white with no cream
        upper=m("wall_upper", (0.63, 0.64, 0.63), 0.5),  # [CABCAM] f0381: the same near-white as the panels (proc_market_street.COLOURS)
        band=m("band_blue", (0.012, 0.014, 0.024), 0.5),  # [CABCAM], [PHOTO 2017 to 2026] a dull slate navy, near black: (8, 10, 16) on screen in the photos of 2018 and 2022; the grade doubles the saturation, (0.024, 0.033, 0.072) came out too clean a blue
        band_plate=m("band_plate", (0.018, 0.021, 0.032), 0.5),  # the thin plate under the name, the same navy [PHOTO 2026]: it has no baked light, so it is lighter here to match the band on screen
        dado=m("dado", (0.11, 0.11, 0.11), 0.8),  # [FILM] dark lower wall
        beam=m("beam_concrete", (0.30, 0.30, 0.30), 0.8),  # [PHOTO 2018, 2022] painted beams, grey beside the floor; [CABCAM] f0381: the ceiling at 0.72 of the wall
        slab=m("ceiling_slab", (0.30, 0.30, 0.30), 0.9),  # [FILM] the slab between beams over the platform, painted as the beams
        track_ceil=m("track_ceiling", (0.27, 0.27, 0.27), 0.9),  # [CABCAM 189.8 s, 239.9 s] painted as over the platform, a little dirtier
        slats=m("slats", (0.62, 0.60, 0.56), 0.6, tex=TEX / "slats.png"),  # [PHOTO 2017] slatted acoustic ceiling
        floor=m("floor_marble", (0.75, 0.75, 0.75), 0.06, tex=SURF / "floor.jpg", ior=1.6),  # [PHOTO] grey-veined marble, polished: lamps mirror in it
        # [PHOTO] polished black columns and benches, (8 to 19) on screen; ior 1.7 so they mirror the lamps as in the
        # photos, where 1.5 read matte
        granite=m("black_granite", (0.025, 0.025, 0.028), 0.05, ior=1.7),
        terrazzo=m("terrazzo_dark", (0.03, 0.03, 0.028), 0.18, tex=SURF / "terrazzo.jpg", ior=1.6),  # [PHOTO June 2026] polished, near black, with pale chips
        joint=m("floor_joint", (0.02, 0.02, 0.02), 0.7),
        louvre=m("ceiling_louvre", (0.015, 0.015, 0.015), 0.6),  # [PHOTO June 2026]
        blank=m("ceiling_blank", (0.55, 0.54, 0.50), 0.6),  # [PHOTO June 2026] the plain pieces between the lights
        bars=m("fence_black", (0.035, 0.035, 0.037), 0.45),  # [PHOTO 2021 video] the bars under a stair
        tall_panel=m("wall_tall_panel", (0.40, 0.41, 0.40), 0.45),
        brick=m("grey_brick", (0.45, 0.46, 0.48), 0.8, tex=TEX / "brick.png"),  # [PHOTO] the end room
        stair=m("stair_tread", (0.42, 0.27, 0.24), 0.8),  # [FILM, CABCAM] dusty red-brown steps
        steel=m("escalator_steel", (0.55, 0.56, 0.58), 0.35),  # [CABCAM] f0381
        stainless=m("stainless", (0.60, 0.61, 0.62), 0.3, tex=TEX / "steel.png"),
        clad=m("stainless_cladding", (0.34, 0.33, 0.31), 0.3, tex=SURF / "steel_sheets.jpg"),  # [FILM] the climbs' steel sides, about 0.7 of the wall's brightness
        yellow=m("tactile_yellow", (0.85, 0.72, 0.15), 0.5, tex=SURF / "tactile.jpg"),
        black_tile=m("tactile_black", (0.25, 0.25, 0.25), 0.5, tex=SURF / "door_tile.jpg"),
        dark=m("dark_concrete", (0.07, 0.07, 0.065), 0.95),
        concrete=m("concrete", (0.47, 0.46, 0.44), 0.9, tex=SURF / "concrete.jpg"),
        edge=m("platform_edge", (0.47, 0.46, 0.44), 0.8, tex=SURF / "concrete.jpg"),
        trackbed=m("trackbed", (0.11, 0.11, 0.115), 0.9, tex=D.bed_picture(56)),  # [CABCAM] the subway's brown bed; the finished model has it greyer,
        # times (0.905, 1.02, 1.22) in linear light
        box_wall=m("box_wall", (0.30, 0.30, 0.31), 0.9, tex=SURF / "concrete.jpg"),  # [FILM] bare dark box walls
        end_wall=m("end_wall", (0.4, 0.38, 0.35), 0.9, tex=SURF / "end_wall.jpg"),  # [FILM] dwell frame
        end_right=m("end_right", (0.3, 0.3, 0.3), 0.9, tex=SURF / "end_right.jpg"),  # [FILM] dwell frame
        trim=m("black_trim", (0.03, 0.03, 0.03), 0.5),
        grey=m("grey_metal", (0.33, 0.35, 0.38), 0.5),
        paint=m("white_paint", (0.85, 0.85, 0.85), 0.5),
        bronze=m("bronze", (0.20, 0.145, 0.085), 0.4),
        # [PHOTO detail00] the medallions against the white panel beside them, the photo's warm light divided out
        medallion=m("medallion_picture", (0.16, 0.125, 0.055), 0.5, tex=SURF / "medallions.jpg"),  # drawn by civic_center_medallions.py
        medallion_rim=m("medallion_rim", (0.12, 0.10, 0.06), 0.5),
        liner=m("bore_liner", (0.47, 0.46, 0.44), 0.9, tex=SURF / "concrete.jpg"),
        flange=m("bore_flange", (0.40, 0.39, 0.37), 0.6),  # [FILM] darker than Montgomery's: the stubs read too bright
        glass=m("glass", (0.25, 0.55, 0.55), 0.1, alpha=0.35, double=True),
        red=m("gate_red", (0.75, 0.05, 0.04), 0.5),
        green=m("exit_green", (0.01, 0.30, 0.13), 0.5, emit=0.5),  # a brighter one shows as a pale cyan bar in the game
        blue=m("marker_blue", (0.03, 0.12, 0.55), 0.5, emit=0.6),
        tube=m("tube", (1.0, 0.97, 0.92), 0.5, emit=4.0),  # station lighting standard
        housing=m("fitting_housing", (0.62, 0.63, 0.63), 0.5, 0.3),  # [PHOTO 2026] painted steel fittings
        strut=m("strut_galvanised", (0.50, 0.50, 0.48), 0.6, 0.5),  # [PHOTO 2026] hangers over the track
        cool=m("tube_cool", (0.92, 1.0, 0.80), 0.5, emit=4.0),  # station lighting standard
        led=m("led_red", (1.0, 0.08, 0.03), 0.5, emit=2.0),
        lightbox=m("lightbox", (0.92, 0.95, 1.0), 0.5, emit=1.0),
        ink=m("sign_ink", (0.02, 0.02, 0.02), 0.6),
        sign_white=m("sign_white", (0.95, 0.95, 0.95), 0.6, emit=0.9),
        ads=m("adverts", (1, 1, 1), 0.3, tex=TEX / "ads.jpg", emit=0.5),  # [DRAWN] posters from station_posters_drawn.py
        map_uv=atlas_uv(*MAP_PX), emblem_uv=atlas_uv(*EMBLEM_PX),
        arrow_sign=m("arrow_sign", (1, 1, 1), 0.6, tex=TEX / "arrow_sign.png"),  # [DRAWN]
    )


# ================================================================ geometry

CAB, HALL = (0.5, 2.0), (5.0, 2.5)


def trackway(st: K.Station, M: SimpleNamespace) -> None:
    """Both trackways: the panelled wall with its upper zone and blue band, the dark ceiling over
    the track, the space under the platform edge, and the box sections at each end."""
    both = lambda o: K.mirrored(st, o)
    full, white = (PORTAL_IN, PORTAL_OUT), (WHITE_0, WHITE_1)
    # the dado's top runs back under the panels' joint backing (0.04 behind their faces): without it a
    # slit along the wall's foot looked down into the void behind the dado (hole sweep)
    both(K.sweep(st, "wall_dado", [(WALL, FLOOR), (WALL, DADO_TOP), (WALL - 0.05, DADO_TOP)], *white, M.dado, CAB))
    # [FILM, PHOTO 2017] the panels are separate slabs with rounded edges and a dark joint between them;
    # each shows the panel texture once, joint to joint, so the drawn joints meet the real ones; joint width
    # and rounding are panel_wall's defaults [ASSUMED]
    for piece in D.panel_wall(st, "wall_panels", WALL, white, (DADO_TOP, PANEL_TOP), PANEL_W, PANEL_JOINT, 1, M.panel, M.dado, CAB):
        both(piece)
    both(K.sweep(st, "wall_groove", [(WALL, PANEL_TOP), (WALL - 0.03, PANEL_TOP), (WALL - 0.03, PANEL_TOP + GROOVE), (WALL, PANEL_TOP + GROOVE)],
                 *white, M.dado, CAB))
    both(K.sweep(st, "wall_upper", [(WALL, PANEL_TOP + GROOVE), (WALL, BAND_0)], *white, M.upper, CAB))
    both(K.sweep(st, "wall_band", [(WALL, BAND_0), (WALL, BAND_1)], *white, M.band, CAB))
    both(K.sweep(st, "wall_top", [(WALL, BAND_1), (WALL, CEIL)], *white, M.track_ceil, CAB))
    for tag, a, b in (("in", PORTAL_IN, WHITE_0), ("out", WHITE_1, PORTAL_OUT)):  # bare box walls beyond the panels
        mat = M.box_wall if tag == "in" else M.end_right
        uv = dict(tile=(3.0, 3.0)) if tag == "in" else dict(tile=(b - a, CEIL - FLOOR), s_origin=a)
        both(K.sweep(st, f"box_wall_right_{tag}", [(WALL, FLOOR), (WALL, CEIL)], a, b, mat, CAB, **uv))
    both(K.sweep(st, "track_ceiling", [(WALL, CEIL), (SIDE, CEIL)], *full, M.track_ceil, CAB))
    both(D.trackbed(st, "track_floor", full, (WALL, SIDE), FLOOR, M.trackbed, picture=True))
    # [PHOTO 2026, FILM 40300] two big conduits along over each track on trapeze hangers, one at every beam; [CABCAM 189.8 s] they pass just under the beams and the slatted panels
    for piece in D.trapeze_conduits(st, "track_conduit", (PORTAL_IN, PORTAL_OUT), (-0.05, 0.65), CEIL, BEAM_BOT - 0.14, (0.15, 0.45),
                                    M.trim, M.strut, radius=0.06, pitch=BEAM_PITCH):
        both(piece)
    plat = (PLAT_0, PLAT_1)
    both(D.coping(st, "edge_face", plat, EDGE, PLAT, FACE_BOT, M.edge, CAB))
    both(K.sweep(st, "edge_underside", [(EDGE + 0.03, FACE_BOT), (RECESS, FACE_BOT)], *plat, M.dark, (1.9, 0.0)))
    for piece in D.refuge_conduits(st, "refuge_conduit", plat, RECESS, (0.05, 0.30), M.dark, M.dark):  # in the refuge shadow, as the film shows it
        both(piece)
    both(K.sweep(st, "refuge_wall", [(RECESS, FACE_BOT), (RECESS, FLOOR)], *plat, M.dark, CAB))
    for tag, a, b in (("in", PORTAL_IN, PLAT_0), ("out", PLAT_1, PORTAL_OUT)):
        both(K.sweep(st, f"walk_{tag}", [(SIDE, WALK), (EDGE, WALK), (EDGE, FLOOR)], a, b, M.concrete, (0.5, 2.5), tile=(3.0, 3.0)))
        if tag == "out":  # [FILM] plywood panel, louvre and conduits, as the stopped train sees them
            both(K.sweep(st, "side_wall_out_film", [(SIDE, WALK), (SIDE, CEIL)], END_WALL[0], END_WALL[1], M.end_wall, CAB,
                         tile=(END_WALL[1] - END_WALL[0], CEIL - WALK), s_origin=END_WALL[0]))
            for a2, b2, mat in ((a, END_WALL[0], M.paint), (END_WALL[1], b, M.box_wall)):  # [FILM] white up to the plywood
                both(K.sweep(st, f"side_wall_out_{a2:.0f}", [(SIDE, WALK), (SIDE, CEIL)], a2, b2, mat, CAB, tile=(3.0, 3.0)))
        else:
            both(K.sweep(st, f"side_wall_{tag}", [(SIDE, WALK), (SIDE, CEIL)], a, b, M.box_wall, CAB, tile=(3.0, 3.0)))
    for tag, s, sign in (("in", PLAT_0, -1), ("out", PLAT_1, 1)):  # [FILM] steps between walkway and platform (40450)
        both(K.box(st, f"step1_{tag}", tuple(sorted((s, s + sign * 0.6))), (EDGE, SIDE), (WALK, WALK + 0.17), M.concrete, (3.0, 3.0)))
        both(K.box(st, f"step2_{tag}", tuple(sorted((s, s + sign * 0.3))), (EDGE, SIDE), (WALK + 0.17, PLAT), M.concrete, (3.0, 3.0)))


def portals(st: K.Station, M: SimpleNamespace) -> None:
    for tag, s in (("in", PORTAL_IN), ("out", PORTAL_OUT)):
        K.mirrored(st, K.headwall(st, TK, f"headwall_{tag}", s, (WALL - 0.6, SIDE + 0.6), (FLOOR, CEIL + 0.3), M.box_wall))
        # the bore opening is wider than the box behind it: a plate on the headwall's station face round the
        # box's own section, so the opening's sides beyond the box walls show wall, not the void (hole sweep)
        x = s + (0.21 if tag == "in" else -0.23)
        for k, (l, u) in enumerate((((WALL - 0.6, WALL), (FLOOR, CEIL + 0.3)), ((SIDE, SIDE + 0.6), (FLOOR, CEIL + 0.3)),
                                    ((WALL, SIDE), (CEIL, CEIL + 0.3)))):
            K.mirrored(st, K.box(st, f"headwall_{tag}_back_{k}", (x, x + 0.02), l, u, M.box_wall))
    ours = set(st.coll.objects)
    K.bore_stub(st, TK, S_BEGIN, PORTAL_IN, M.liner, M.flange, M.grey, M.cool, FLOOR, "bore_in", light_at=None)  # The tunnel kit's bore starts at the headwall now (data/tunnel_kit/sections_used.json), so no stub past PORTAL_OUT
    for o in set(st.coll.objects) - ours:  # on the far track too: a southbound cab looked out past its tunnel there
        K.mirrored(st, o)


def platform(st: K.Station, M: SimpleNamespace) -> None:
    both = lambda o: K.mirrored(st, o)
    inner = EDGE + TACTILE
    marble(st, M, inner)
    for tag, a, b in (("in", PLAT_0, YELLOW_0), ("out", YELLOW_1, PLAT_1)):
        both(K.sweep(st, f"edge_end_{tag}", [(inner, PLAT), (EDGE, PLAT)], a, b, M.floor, HALL, tile=(FLOOR_TILE, FLOOR_TILE)))
    # Door tiles and decals where a stopped Fleet of the Future train's doors open (station_details.boarding_marks),
    # not on the 35 ft grid the film and the older photos show: that grid was laid out for the legacy two-door cars.
    D.both_faces(st, (YELLOW_0, YELLOW_1), D.island_middle(NAME), CENTRE,  # the far face's own stop
                 lambda tag, s: D.boarding_marks(st, f"tactile{tag}", NAME, s, DOOR_TILE, inner, EDGE, PLAT, M.yellow, M.black_tile, HALL, FONT_PLAIN, base_tone=0.03))
    # ceiling: the slab, beams across the whole box every BEAM_PITCH, slatted panels in the stair bays
    both(K.sweep(st, "ceiling_slab", [(SIDE, CEIL), (CENTRE, CEIL)], PLAT_0, PLAT_1, M.slab, HALL))
    first = COL_0 - 4 * BEAM_PITCH
    while first - BEAM_PITCH > PORTAL_IN + 1.0:
        first -= BEAM_PITCH
    count = int((PORTAL_OUT - 1.0 - first) / BEAM_PITCH) + 1
    beam = K.box(st, "beams", (first - BEAM_W / 2, first + BEAM_W / 2), (WALL, CENTRE), (BEAM_BOT, CEIL), M.beam, (1.0, 1.0), drop="z+")
    both(K.array(beam, count, BEAM_PITCH))
    for i, (a, b) in enumerate(SLATS):
        slatted_bay(st, M, i, a, b)
    # [FILM, PHOTO 2026] a girder along the column row, under the beams' ends
    K.long_box(st, "girder", (PLAT_0, PLAT_1), (CENTRE - 0.52, CENTRE + 0.52), (BEAM_BOT - 0.01, CEIL), M.beam, (2.0, 1.0), drop="z+")
    beam_conduits(st, M)
    # ends: a wall closing the near end, the grey brick end room at the far end [FILM, PHOTO 2026]
    K.box(st, "hall_wall_in", (PLAT_0 - 0.3, PLAT_0), (SIDE, 2 * CENTRE - SIDE), (WALK, CEIL), M.box_wall, (3.0, 3.0))
    both(K.box(st, "end_room", (END_ROOM[0], PORTAL_OUT), (SIDE, END_ROOM[1]), (WALK, CEIL), M.brick, CC.BRICK_TILE, drop="y-"))
    # [FILM 40370, 40380] the end room's side towards the track is painted white, as far as the box section
    both(K.sweep(st, "end_room_side", [(SIDE, PLAT), (SIDE, CEIL)], END_ROOM[0], PLAT_1, M.paint, CAB))
    both(K.box(st, "hall_gable_in", (PLAT_0 - 0.3, PLAT_0), (WALL, SIDE), (BEAM_BOT + 0.01, CEIL), M.box_wall))


GIRDER_PIPES, GIRDER_PIPE_R, GIRDER_PIPE_DOWN = tuple(0.58 + 0.075 * k for k in range(3)), 0.024, 0.03  # from the platform's middle; under the beams


def girder_runs() -> list[tuple[float, float]]:
    """Where the bundle of three pipes along the girder starts and stops."""
    ends = [PLAT_0 + 0.3, *(x for a, b in SLATS for x in (a - 0.4, b + 0.4)), END_ROOM[0] - 0.05]
    return list(zip(ends[::2], ends[1::2]))


def under_girder_pipes(s: float, l: float, reach: float) -> bool:
    """Whether something of that half width at this place would come up into the bundle."""
    beside = any(abs(abs(l - CENTRE) - out) < reach + GIRDER_PIPE_R for out in GIRDER_PIPES)
    return beside and any(a - reach < s < b + reach for a, b in girder_runs())


def beam_conduits(st: K.Station, M: SimpleNamespace) -> None:
    """[PHOTO January 2026, 2022] two pipes under the beams' ends, over the wall's blue band, and a bundle of three along
    the girder over the columns. The bundle stops where a stair's opening and its slatted bays take the girder's place."""
    for k, (off, down, radius) in enumerate(((0.05, 0.05, 0.030), (0.12, 0.04, 0.022))):
        K.mirrored(st, K.pipe(st, f"wall_pipe_{k}", [(st.x(s), WALL + off, BEAM_BOT - down) for s in (PLAT_0, PLAT_1)], radius, M.strut))
    for i, ends in enumerate(girder_runs()):
        for k, out in enumerate(GIRDER_PIPES):
            K.mirrored(st, K.pipe(st, f"girder_pipe_{i}_{k}", [(st.x(s), CENTRE - out, BEAM_BOT - GIRDER_PIPE_DOWN) for s in ends], GIRDER_PIPE_R, M.strut))


def floor_cuts() -> list[tuple[float, float, bool]]:
    """The platform along the track as (from, to, whether dark terrazzo lies in its middle), cut at every joint across it."""
    patches = CC.patches()
    joints = [j for j in (COL_0 + k * FLOOR_JOINTS for k in range(-2, 2 * COLUMNS + 2)) if all(abs(j - s) > 0.4 for p in patches for s in p)]
    at = sorted({PLAT_0, PLAT_1, *(j for j in joints if PLAT_0 < j < PLAT_1), *(s for p in patches for s in p)})
    return [(a, b, any(p <= (a + b) / 2 <= q for p, q in patches)) for a, b in zip(at, at[1:]) if b - a > 1e-6]


def marble(st: K.Station, M: SimpleNamespace, inner: float) -> None:
    """[PHOTO] the marble floor, dark terrazzo round the foot of every way up, and a joint across the floor each FLOOR_JOINTS."""
    both, tile, gap = (lambda o: K.mirrored(st, o)), dict(tile=(FLOOR_TILE, FLOOR_TILE)), 0.006
    for k, (a, b, dark) in enumerate(floor_cuts()):
        edge = PATCH_L if dark else CENTRE
        both(K.sweep(st, f"floor_{k:03d}", [(edge, PLAT), (inner, PLAT)], a + gap, b - gap, M.floor, HALL, v_origin=edge - CENTRE, **tile))
        if dark:
            both(K.sweep(st, f"floor_dark_{k:03d}", [(CENTRE, PLAT), (PATCH_L + 2 * gap, PLAT)], a + gap, b - gap, M.terrazzo, HALL, tile=(1.0, 1.0)))
            both(K.sweep(st, f"floor_dark_edge_{k:03d}", [(PATCH_L + 2 * gap, PLAT), (PATCH_L, PLAT)], a + gap, b - gap, M.joint, HALL))
        both(K.sweep(st, f"floor_joint_{k:03d}", [(CENTRE, PLAT), (inner, PLAT)], a if k == 0 else a - gap, a + gap, M.joint, HALL))
    both(K.sweep(st, "floor_joint_end", [(CENTRE, PLAT), (inner, PLAT)], PLAT_1 - gap, PLAT_1, M.joint, HALL))


def slat_rows(a: float, b: float) -> list[tuple[float, float]]:
    """The clear bays between the beams' sides from one column to another."""
    n = round((b - a) / BEAM_PITCH)
    return [(a + k * BEAM_PITCH + BEAM_W / 2, a + (k + 1) * BEAM_PITCH - BEAM_W / 2) for k in range(n)]


def slatted_bay(st: K.Station, M: SimpleNamespace, i: int, a: float, b: float) -> None:
    """[CABCAM, PHOTO June 2026] slatted panels between the beams, split by a row of lights, blank plates and a black louvre."""
    both, top = (lambda o: K.mirrored(st, o)), SLAT_FACE + 0.02
    for k, (p, q) in enumerate(slat_rows(a, b)):
        mid = (p + q) / 2
        for j, side in enumerate(((p, mid - SLAT_ROW / 2), (mid + SLAT_ROW / 2, q))):
            long = side[1] - side[0]
            panel = K.box(st, f"slatted_ceiling_{i}_{k}_{j}", side, (OVER_TRACK, SLAT_L), (SLAT_FACE, top), M.slats, (long, SLOT_PITCH), drop="z+ x-" if j == 0 else "z+ x+")  # no side against the beam
            for corner in panel.data.uv_layers["UVMap"].data:
                corner.uv.x -= st.x(side[0]) / long  # the slots start and stop inside each panel
            both(panel)
        row = (mid - SLAT_ROW / 2, mid + SLAT_ROW / 2)
        edges = [OVER_TRACK, *(x for l0 in SLAT_LIGHTS for x in (l0, l0 + 1.1)), SLAT_LOUVRE, SLAT_LOUVRE + 1.0, SLAT_L]
        for j, across in enumerate(zip(edges[::2], edges[1::2])):  # the plates; the lights are lights()'s, set back a little
            both(K.box(st, f"slat_blank_{i}_{k}_{j}", row, across, (SLAT_FACE, top), M.blank, drop="z+ x- x+"))
        both(K.box(st, f"slat_louvre_{i}_{k}", row, (SLAT_LOUVRE, SLAT_LOUVRE + 1.0), (SLAT_FACE + 0.015, top), M.louvre, drop="z+"))


def stone_size(drum, radius: float, high: float) -> None:
    """Lays the terrazzo picture, 1 m across, on a drum at its real size instead of once around."""
    uv, mesh = drum.data.uv_layers["UVMap"].data, drum.data
    for face in mesh.polygons:
        for k in face.loop_indices:
            at = mesh.vertices[mesh.loops[k].vertex_index].co
            uv[k].uv = (at.x, at.y) if abs(face.normal.z) > 0.9 else (uv[k].uv.x * 2 * math.pi * radius, uv[k].uv.y * high)


def columns(st: K.Station, M: SimpleNamespace) -> None:
    """The row of columns and the round benches between them. Made after the ceiling's openings are cut, which
    takes out any small part that touches them, so a column's top too."""
    half = COL_W / 2
    for i in range(COLUMNS):
        s = COL_0 + i * BAY
        # [PHOTO 2017] polished black granite slabs round each column, their joints a third and two thirds up
        for k in range(3):
            u = (PLAT + k * (BEAM_BOT - PLAT) / 3, PLAT + (k + 1) * (BEAM_BOT - PLAT) / 3 - 0.004)
            K.bevelled(K.box(st, f"column_{i:02d}_{k}", (s - half, s + half), (CENTRE - half, CENTRE + half), u, M.granite, drop="z- z+"), 0.008)
    for i in DRUMS:
        s = COL_0 + (i + 0.5) * BAY
        drum = K.cylinder(st, f"bench_{i:02d}", s, CENTRE, (PLAT - 0.02, PLAT + DRUM_HIGH), DRUM_R, M.terrazzo, 28, caps=True)
        stone_size(drum, DRUM_R, DRUM_HIGH + 0.02)
        K.bevelled(drum, 0.02)


def lights(st: K.Station, M: SimpleNamespace) -> None:
    """[FILM] flush fluorescents in the slatted bays and a tube along each beam's side elsewhere;
    the box sections have a line of tubes on their ceiling. All light themselves in the glb."""
    both = lambda o: K.mirrored(st, o)
    for i, (a, b) in enumerate(SLATS):
        for k, (p, q) in enumerate(slat_rows(a, b)):
            s = (p + q - SLAT_ROW) / 2
            for j, l0 in enumerate(SLAT_LIGHTS):
                both(K.box(st, f"slat_light_{i}_{k}_{j}", (s, s + SLAT_ROW), (l0, l0 + 1.1), (SLAT_FACE + 0.01, SLAT_FACE + 0.02), M.tube, crisp=True))
    first = COL_0 - 4 * BEAM_PITCH + BEAM_PITCH / 2
    count = int((PLAT_1 - first) / BEAM_PITCH)
    # [PHOTO 2017, 2026] fluorescent fittings across each bay between the beams, end to end
    for k, l0 in enumerate((2.4, 3.67, 4.94)):
        bay = K.prism(st, f"bay_tubes_housing_{k}", [(l0 + 0.02, CEIL - 0.08), (l0 + 1.2, CEIL - 0.08), (l0 + 1.22, CEIL), (l0, CEIL)],
                      (first - 0.08, first + 0.08), M.housing)
        lens = K.box(st, f"bay_tubes_{k}", (first - 0.05, first + 0.05), (l0 + 0.03, l0 + 1.19), (CEIL - 0.085, CEIL - 0.08), M.tube, crisp=True, drop="z+")
        both(K.array(bay, count, BEAM_PITCH))
        both(K.array(lens, count, BEAM_PITCH))
    for tag, a, b in (("in", PORTAL_IN + 1.0, PLAT_0), ("out", PLAT_1, PORTAL_OUT - 1.0)):
        both(K.box(st, f"box_ceiling_tubes_{tag}", (a, b), (1.45, 1.55), (CEIL - 0.08, CEIL - 0.02), M.cool, crisp=True))


def wall_fittings(st: K.Station, M: SimpleNamespace) -> None:
    """Right wall as the film shows it: rounded joints (in the panel texture), twelve advert frames
    of two posters each, raised "Civic Center Station" lettering, "Civic Center" on the band."""
    for n, a in enumerate(ADS):
        K.box(st, f"ad_frame_{n:02d}", (a - 0.1, a + AD_W + 0.1), (WALL, WALL + 0.05), (AD_U[0] - 0.1, AD_U[1] + 0.1), M.trim)
        K.picture(st, f"ad_{n:02d}", (st.x(a + AD_W), WALL + 0.055, AD_U[1]), (-AD_W, 0, 0), (0, 0, AD_U[0] - AD_U[1]), M.ads, uv=ad_uv(n))
    MS.wall_plates(st, M, KEY, PLAQUES, (WALL, 2 * CENTRE - WALL), PANEL_TOP - 0.02)  # [PHOTO 2026] right under the ledge over the panels; [CABCAM] 452.5 s: on the far wall too
    K.box(st, "brown_sign", (BROWN_SIGN - 0.35, BROWN_SIGN + 0.35), (WALL, WALL + 0.02), (3.05, 3.30), M.bronze)
    MS.band_names(st, M, KEY, BAND_NAMES, WALL, BAND_0 + 0.10, M.band_plate, cap=5 * IN)  # [PHOTO 2026] a quarter of the band's height
    for i, c in enumerate(ARROW_SIGNS):
        K.picture(st, f"arrow_sign_{i}", (st.x(c + 0.3), WALL + 0.012, 3.35), (-0.6, 0, 0), (0, 0, -0.32), M.arrow_sign, crisp=False)
    # [FILM] a small blue light on the headwall right of the bore mouth (dwell frame)
    K.box(st, "marker_sign", (PORTAL_OUT - 0.25, PORTAL_OUT - 0.21), (WALL - 0.09, WALL + 0.09), (1.6, 1.82), M.blue, crisp=True)  # kept 1.75 m or more from the track centre, clear of the car


def medallions(st: K.Station, M: SimpleNamespace) -> None:
    """The far wall's three tall panels, each with a round picture standing a few centimetres off it: a third each of
    medallions.jpg, in the order of MEDALLIONS (civic_center_medallions.sheet)."""
    from mathutils import Matrix
    far = 2 * CENTRE - WALL
    face = far - 0.06
    for n, (s, _) in enumerate(MEDALLIONS):
        wide = PANEL_W / 2 - TALL_GAP / 2
        K.bevelled(K.box(st, f"tall_panel_{n}", (s - wide, s + wide), (face, far + 0.03), (DADO_TOP, BAND_1), M.tall_panel, (3.0, 3.0)), 0.02)
        l = face - 0.02
        rim = K.cylinder(st, f"medallion_rim_{n}", s, l, (MEDALLION_U - 0.02, MEDALLION_U + 0.02), MEDALLION_R, M.medallion_rim, 48)
        centre = (st.x(s), l, MEDALLION_U)  # stand the upright disc on its edge, facing across the track
        rim.data.transform(Matrix.Translation(centre) @ Matrix.Rotation(math.pi / 2, 4, "X") @ Matrix.Translation([-v for v in centre]))
        disc(st, f"medallion_{n}", s, face - 0.04, MEDALLION_U, MEDALLION_R, (n / 3, 0.0, (n + 1) / 3, 1.0), M.medallion)


def disc(st: K.Station, name: str, s: float, l: float, u: float, r: float, uv: tuple, mat) -> None:
    """A round picture on the far wall, facing the platform, from where +s is to the right."""
    import bmesh
    from station_modelling import mesh_object
    bm = bmesh.new()
    layer = bm.loops.layers.uv.new("UVMap")
    turn = [2 * math.pi * k / 48 for k in range(48)]
    face = bm.faces.new([bm.verts.new((st.x(s + r * math.cos(a)), l, u + r * math.sin(a))) for a in turn])
    face.normal_update()
    if face.normal.y > 0:
        face.normal_flip()
    u0, v0, u1, v1 = uv
    for lp in face.loops:
        x, z = (lp.vert.co.x - st.x(s)) / r, (lp.vert.co.z - u) / r
        lp[layer].uv = (u0 + (u1 - u0) * (0.5 + 0.49 * x), v0 + (v1 - v0) * (0.5 + 0.49 * z))
    mesh_object(st, name, bm, [mat])


def hanging(st: K.Station, M: SimpleNamespace, name: str, s: float, l: tuple[float, float], u: tuple[float, float], body,
            lines: list) -> None:
    """A sign across the platform, read from both ways, with lines of (text, height, material)."""
    K.box(st, f"{name}_body", (s - 0.08, s + 0.08), l, u, body, crisp=body.name.endswith(("green", "lightbox")))
    for rod_l in (l[0] + 0.15, l[1] - 0.15):
        K.cylinder(st, f"{name}_rod_{rod_l:.1f}", s, rod_l, (u[1], BEAM_BOT), 0.012, M.trim, 6)
    top = u[1]
    for i, (body_text, h, mat) in enumerate(lines):
        top -= h * 1.55 if len(lines) > 1 else (u[1] - u[0] + h) / 2  # one line sits in the middle of the board
        for side in (-1, 1):
            t = K.text(st, f"{name}_text{i}_{side}", body_text, h, mat, font=FONT, crisp=True)
            t.location, t.rotation_euler = (st.x(s) + side * 0.085, (l[0] + l[1]) / 2, top), (math.pi / 2, 0, side * math.pi / 2)


# the arrival boards over both edges: the game sets their words
SIDES = (("2", "ANTIOCH", lambda l: l), ("1", "DALY CITY", lambda l: (2 * CENTRE - l[1], 2 * CENTRE - l[0])))
SIGN_U = 3.70  # the middle of a hanging board, under the beams


def signs(st: K.Station, M: SimpleNamespace) -> None:
    """Every hanging sign, lettered on both faces."""
    feet = [f for f, _ in CC.feet()]

    def over(s: float, l: float) -> float:  # between two beams of a slatted bay the stems end at the slats' face
        side = min(l, 2 * CENTRE - l)
        if under_girder_pipes(s, l, WB.ROD_PLATE):
            return BEAM_BOT - GIRDER_PIPE_DOWN - GIRDER_PIPE_R
        return SLAT_FACE if OVER_TRACK <= side <= SLAT_L and any(p < s < q for a, b in SLATS for p, q in slat_rows(a, b)) else BEAM_BOT
    for i, (s, l) in enumerate(CC.EXIT_SIGNS):
        d = min(CC.feet(), key=lambda foot: abs(foot[0] - s))[1]
        MS.way_up(st, M, KEY, f"exit_{i}", (MS.ways()[0]._replace(far=None),), s, l, SIGN_U, d, over)
    for track, train, at in SIDES:
        for i, s in enumerate(LED_SIGNS):
            hanging(st, M, f"led_{track}_{i}", s, at((2.1, 3.7)), (3.40, 4.00), M.trim, [(train, 0.15, M.led), ("10 CAR, 3 DOOR", 0.085, M.led)])
    for i, s in enumerate(DIRECTION_SIGNS):
        MS.train_boards(st, M, KEY, f"trains_{i}", s, {"2": 3.18, "1": 2 * CENTRE - 3.18}, SIGN_U, over)
    for i, s in enumerate(NAME_SIGNS):  # [FILM] along the platform; the elevator is at the north end
        MS.name_board(st, M, KEY, f"name_sign_{i}", s, 2.61, SIGN_U, over, lift=1, stairs=MS.nearest(s, feet))



GATE_IN = 0.075  # The gate's track-side tube this far in from the platform edge; at 0.05 it stood 4.5 cm from the cars (limit 5)

def platform_fittings(st: K.Station, M: SimpleNamespace) -> None:
    columns(st, M)
    CC.build(st, M, FONT)
    signs(st, M)
    # platform ends: gates across the walkway steps [FILM 40290, PHOTO 2026]
    for tag, s, sign in (("in", PLAT_0, 1), ("out", PLAT_1, -1)):
        import platform_end_exits as X  # The barred gate with its track-side corner cut, as in BART's 2025 Cab Cam, at the film's 1.1 m here
        for o in X.bar_gate(st, f"gate_{tag}", s + sign * 0.05, EDGE + GATE_IN, SIDE - 0.05, PLAT, PLAT + 1.1, M.paint):
            K.mirrored(st, o)
        K.mirrored(st, K.box(st, f"gate_sign_{tag}", (s + sign * 0.05 - 0.01, s + sign * 0.05 + 0.01), (EDGE + 0.33, SIDE - 0.33), (PLAT + 0.66, PLAT + 0.92), M.paint))  # wider than its longest line
    for j, (line, h) in enumerate((("DANGER", 0.065), ("ELECTRIC 3RD RAIL", 0.03), ("DO NOT ENTER", 0.03))):
        for k, (s, side) in enumerate(((PLAT_1 - 0.065, -1), (PLAT_0 + 0.065, 1))):  # read from the platform, at both ends and both tracks
            for l in ((EDGE + SIDE) / 2, 2 * CENTRE - (EDGE + SIDE) / 2):
                t = K.text(st, f"gate_sign_text{j}_{k}_{l:.0f}", line, h, M.red, font=SAFETY_FONT, crisp=True)
                t.location, t.rotation_euler = (st.x(s), l, PLAT + 0.83 - j * 0.065), (math.pi / 2, 0, side * math.pi / 2)


TRACK_UPLIGHT_W = 40.0  # [FIT] see L_bay_*_up


def bake_lights(st: K.Station) -> None:
    """Real lights at the fixtures for the Cycles bake only; never exported."""
    tube, green = (1.0, 0.96, 0.90), (0.85, 1.0, 0.7)
    first = COL_0 - 4 * BEAM_PITCH + BEAM_PITCH / 2
    for k in range(int((PLAT_1 - first) / BEAM_PITCH)):
        x = st.x(first + k * BEAM_PITCH)
        for side, l in enumerate((3.2, 2 * CENTRE - 3.2)):
            K.bake_lamp(st, f"L_bay_{k}_{side}", "POINT", (x, l, CEIL - 0.25), 160.0, tube, shadow_soft_size=0.4)
        K.bake_lamp(st, f"L_bay_{k}_track", "POINT", (x, 0.4, BEAM_BOT - 0.1), 60.0, tube, shadow_soft_size=0.4)
        # [CABCAM 2025] the slab over the track read 0.09 of the wall against 0.18 in the route video
        # The point lamp sends half its light down, so an up-facing
        # strip adds the rest; 40 W puts it near 0.21 of the wall
        up = K.bake_lamp(st, f"L_bay_{k}_up", "AREA", (x, 0.4, BEAM_BOT - 0.1), TRACK_UPLIGHT_W, tube,
                         shape="RECTANGLE", size=BEAM_PITCH * 0.9, size_y=1.0)
        up.rotation_euler = (math.pi, 0.0, 0.0)  # an area light shines down its -z: turned over, up at the slab
        # [FILM] the beams' undersides read as bright as the walls: the white floor throws the light
        # back up, which one bounce of the bake undercounts, so a soft fill below the beams stands in
        for side, l in enumerate((3.4, 2 * CENTRE - 3.4)):
            K.bake_lamp(st, f"L_fill_{k}_{side}", "POINT", (x, l, 3.3), 70.0, tube, shadow_soft_size=1.0)
    for i, (a, b) in enumerate(SLATS):
        for k, s in enumerate(np.arange(a + 1.0, b - 0.5, BEAM_PITCH)):
            for side, l in enumerate((-0.5, 2.6, 2 * CENTRE - 2.6, 2 * CENTRE + 0.5)):
                K.bake_lamp(st, f"L_slat_{i}_{k}_{side}", "SPOT", (st.x(s), l, BEAM_BOT - 0.08), 150.0, tube,
                            shadow_soft_size=0.3, spot_size=math.radians(140), spot_blend=0.6)
    for tag, a, b in (("in", PORTAL_IN + 1.0, PLAT_0), ("out", PLAT_1, PORTAL_OUT - 1.0)):
        for k, s in enumerate(np.arange(a + 1.0, b, 3.0)):
            for side, l in enumerate((1.4, 2 * CENTRE - 1.4)):
                K.bake_lamp(st, f"L_box_{tag}_{k}_{side}", "POINT", (st.x(s), l, CEIL - 0.25), 50.0, green, shadow_soft_size=0.3)
    a = TK["LIGHT_ANGLE"]
    lu, ll = TK["BORE_UP"] + (TK["BORE_R"] - 0.3) * math.sin(a), TK["BORE_LEFT"] + (TK["BORE_R"] - 0.3) * math.cos(a)
    for side, l in enumerate((ll, 2 * CENTRE - ll)):  # the kit's last light on each track
        K.bake_lamp(st, f"L_bore_in_{side}", "POINT", (st.x(S_BEGIN - 1.0), l, lu), 60.0, green, shadow_soft_size=0.3)
    for n, a2 in enumerate(ADS):
        K.bake_lamp(st, f"L_ad_{n}", "POINT", (st.x(a2 + AD_W / 2), WALL + 0.5, 1.75), 12.0, (1.0, 0.8, 0.6), shadow_soft_size=0.8)


# ================================================================ stages

def build() -> K.Station:
    K.reset_datablocks(KEY, TITLE)
    st = K.Station(KEY, TITLE, S_BEGIN, S_END)
    st.mirror.location = (0.0, CENTRE, 0.0)
    M = materials()
    trackway(st, M)
    portals(st, M)
    platform(st, M)
    lights(st, M)
    assert (CC.PLAT, CC.SOFFIT, CC.SLAB, CC.CENTRE, CC.PLAT_0, CC.PLAT_1, CC.COL_0, CC.BAY) == (PLAT, BEAM_BOT, CEIL, CENTRE, PLAT_0, PLAT_1, COL_0, BAY)
    log(f"openings cut into {C.cut_openings(st, CC.openings())} objects")
    wall_fittings(st, M)
    medallions(st, M)
    platform_fittings(st, M)
    bake_lights(st)
    K.cab_at(st, K.cab_camera(st, CAM), 8150.0)
    log(f"modelled {len(st.coll.objects)} objects")
    return st


BAKE_GAIN, EMIT = 0.8, 1.0  # 1.25 (as Montgomery) left the walls white in the sim; 1.5 clipped them; 0.8 sets the hall against the photos of 2018 and 2022


def texel_share(st: K.Station):
    """Lightmap texels per square metre: the shafts over the ceiling are seen from afar, so a quarter."""
    return lambda c: 0.25 if c.z - float(st.rail_drop(c.x)) > CEIL + 0.1 else 1.0


def export(chunks: list, out: Path = GLB) -> dict:
    res = K.export_glb(chunks, out, D.JPEG_QUALITY)
    MANIFEST.write_text(json.dumps({"url": "sf/stations/civic_center.glb", "kind": "station", "name": NAME,
                                    "s0": S_BEGIN, "s1": S_END}, indent=1) + "\n")
    assert res["triangles"] < 300_000 and res["mb"] < 40, res
    log(f"wrote {out}: {json.dumps(res)}")
    return res


SHOT_FRAMES = [39880, 39930, 39990, 40060, 40130, 40200, 40250, 40300, 40380, FILM_DWELL]


def shots(st: K.Station) -> None:
    pairs = K.film_shots(st, CAM, film_timing(), SHOT_FRAMES, FILM_STOP, SHOTS)
    (SHOTS / "pairs.json").write_text(json.dumps([[str(a), str(b), c] for a, b, c in pairs]))


def sheet() -> None:
    pairs = [(Path(a), Path(b), c) for a, b, c in json.loads((SHOTS / "pairs.json").read_text())]
    K.side_by_side(pairs, SHOTS / "civic_center_compare.jpg", width=480)
    log("sheet in", SHOTS / "civic_center_compare.jpg")


def main() -> None:
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    stages = {a for a in args if not a.startswith("--") and not a.endswith(".glb")} or {"all"}
    out = Path(next((a for a in args if a.endswith(".glb")), GLB))  # a path writes the model there instead, to look at before it goes in
    want = lambda s: s in stages or "all" in stages
    if "sheet" in stages:
        sheet()
    if bpy is None or not ({"model", "export", "shots", "save", "all"} & stages):
        return
    bpy.ops.wm.read_factory_settings(use_empty=True)
    K.reference_track(("track_s07750", "track_s08000", "track_s08250", "tunnel_s07750", "tunnel_s08000", "tunnel_s08250"))
    st = build()
    if "--gpu" in sys.argv and "--no-bake" not in sys.argv:  # CPU by default: a GPU bake can peak near 8 GB
        from cycles_gpu import use_gpu
        use_gpu(bpy.context.scene)
    chunks = K.bake_chunks(st, CHUNKS, BAKE, bake="--no-bake" not in sys.argv, weight=texel_share(st),
                           gain=BAKE_GAIN, emit=EMIT, size=2048, samples=64, blur=2, bend=True, light_only=True, min_used=0.2,
                           merge=True)  # station lighting standard; merge: fewer draw calls
    if want("export"):
        export(chunks, out)
    if want("shots"):
        shots(st)
    if want("save"):
        K.save_blend(st, DATA / "civic_center.blend")


if __name__ == "__main__":
    main()
