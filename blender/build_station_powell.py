"""Powell St station, as seen from the cab of an East Bay-bound train, built in Blender.

What it makes: the platform level of the station from 20 m before the platform to 20 m past it
(the trackway, the island platform, its ceiling, lights, signs and adverts, the box sections at
both ends and the bore stubs where the tunnel model takes over), with its lighting baked in,
exported as assets/sf/stations/powell.glb for the simulator. The method is the one written up
for Montgomery St in docs/station-modelling.md; this station is of the same 1970s Market Street
family, so the cross-section and most fittings repeat, but its finishes and layout were checked
one by one against the film and the photos.

How to run it. Everything, headless (low priority; one Blender at a time):
  python3 blender/powell_textures.py              # textures and photo credits (plain Python)
  nice -n 10 /Applications/Blender.app/Contents/MacOS/Blender --background \\
      --python blender/build_station_powell.py -- all
  python3 blender/build_station_powell.py sheet   # the film-beside-render comparison sheet
Stages: model, export, shots, save (or all); add --no-bake to skip the lighting bake, --gpu to bake on the GPU.

Where every number comes from is marked next to it:
  [FILM]   measured in the cab film (Tunnel Vision, frames 41940 to 43214): plane mosaics and
           single slow or stopped frames, with blender/station_film.py. Camera as in station_film.py.
  [PHOTO]  openly licensed photos of the station, listed in data/stations/powell/sources.csv.
  [SRC]    published: BART System Facts (700 ft platforms, 70 ft cars); ADA Standards 705
           (detectable warning 24 in wide); J. D. Rogers, Engineering Geology of the BART
           System, 1964-75 (17 ft bore, 30 in rings); the 1966 station drawing "Powell St.
           Station, mezzanine and platform plans" (SOM / PBTB, scan by Eric Fischer, CC BY 2.0)
           for the count and order of stairs and escalators.
  [MAP]    511 SF Bay (MTC) station map of Powell, revised 31 January 2023: plan and section, a sketch.
  [MONT]   the same as at Montgomery St (build_station_montgomery.py), where the film here is too
           blurred to measure and nothing in it disagrees.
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
import market_signs as MS  # noqa: E402
import market_street_climbs as MC  # noqa: E402
import station_concourse as C  # noqa: E402
import station_film as F  # noqa: E402
import station_details as D  # noqa: E402
import station_doors as Doors  # noqa: E402
import station_kit as K  # noqa: E402
from station_kit import FT, IN, ROOT  # noqa: E402

try:
    import bpy
    from mathutils import Matrix
except ImportError:  # timing and textures also run in system Python
    bpy = None

KEY, TITLE, NAME = "powell", "Station: Powell St", "Powell St"
DATA = ROOT / "data" / "stations" / "powell"
SURF = DATA / "tex_proc"  # proc_market_street.py: walls, floors and strips; TEX keeps the drawn signs and the posters
TEX, REF, SHOTS, BAKE, FRAMES = DATA / "tex", DATA / "ref", DATA / "shots", DATA / "bake", DATA / "frames"
GLB = ROOT / "assets" / "sf" / "stations" / "powell.glb"
MANIFEST = ROOT / "assets" / "sf" / "models.d" / "station_powell.json"
TIMING = DATA / "film_timing.json"
FONT = Path("/System/Library/Fonts/Supplemental/Arial Bold.ttf")  # nearest installed face to BART's Helvetica
SAFETY_FONT = Path(__file__).resolve().parents[1] / "data" / "fonts" / "OpenSans-w700-100.ttf"  # safety and warning signs: Open Sans
HEX_TILE = (4 * 2 * 0.866 * 0.0254, 6 * 0.0254)  # metres covered by hex_tile.png: 4 hexagons 2 in across their corners, 4 rows

# [FILM] vanishing point of the tactile strip edges, median of eight slow frames 42300-42500
# (the car pitches by about 10 px between frames). Montgomery measured 947, 528.
CAM = F.FilmCamera(cx=946.0, cy=524.0)

# ---------------------------------------------------------------- along the track (arclength, m)
FILM_FIRST, FILM_STOP, FILM_DWELL = 41940, 42586, 42900  # [FILM] first extracted frame, the stop, a sharp dwell frame
S_STOP = 9058.36 - 2.0  # nose 2 m short of the platform end of centerline.json, as at Montgomery
# [FILM] black door tiles in the tactile strip, read off a floor mosaic in film_alignment.json's
# timing. The first of the twenty is hidden in the mosaic; these are the other nineteen. They
# are 35 ft apart [SRC], which the alignment's timing already gets within 0.2 %.
DOOR_MARKS_ALIGN = [8861.40, 8872.12, 8882.77, 8893.42, 8904.05, 8914.65, 8925.33, 8935.95, 8946.62, 8957.40,
                    8968.30, 8979.02, 8989.73, 9000.52, 9011.20, 9021.83, 9032.48, 9043.25, 9053.85]
DOOR_PITCH = 35 * FT
DOOR_0 = 8849.17  # first door tile centre after retiming; tile i is at DOOR_0 + i * DOOR_PITCH
DOOR_TILE = 1.15  # [FILM] the tiles measure 1.10 to 1.25 m along the edge in the mosaic
BAY = DOOR_PITCH  # [FILM] columns are 35 ft apart too
MODULE = BAY / 3  # [FILM] three ceiling coffers per bay, pendant lamps every 3.56 m in the ceiling mosaic
COL_0 = 8853.9  # [FILM] first column; triangulated from frames 42240 to 42330, 4.7 m past DOOR_0 (Montgomery 4.45)
TK = K.tunnel_kit()
# [KIT] the tunnel kit leaves the platform +- 20 m (centerline.json). The film's bores end later
# than that at the near end (8831.5) and earlier at the far end (9067.9), so the station carries a
# short bore stub at each end up to the kit.
S_BEGIN, S_END = K.station_gap("Powell", TK["STATION_BOX_M"])
PORTAL_IN, PORTAL_OUT = 8831.5, 9067.9  # [FILM] headwalls: wall mosaic (near), dwell frame 42900 (far)
PLAT_0, PLAT_1 = 8844.5, 9054.6  # [FILM] platform ends: floor mosaic (near), the gate in frame 42470 (far)
YELLOW_0, YELLOW_1 = 8846.5, 9054.5  # [FILM] strip to frame 42425's last door tile
CHUNKS = [S_BEGIN, 8855.0, 8885.0, 8915.0, 8945.0, 8975.0, 9005.0, 9035.0, S_END]  # 2048 px lightmap each

# ---------------------------------------------------------------- cross-section (l left, u up, m)
WALL = -1.87  # [FILM] trackway wall: plane_ratio of wall mosaics at 6 and 12 m (Montgomery -1.85)
FLOOR = -0.43  # [MONT] 1 cm under the track model's slab top
DADO_TOP, WHITE_TOP, TRACK_CEIL = 0.87, 3.47, 4.39  # [FILM] wall mosaic profile and the dwell crop; ceiling [MONT]
EDGE, PLAT = 1.69, 1.07  # [FILM] top from the 24 in tactile strip [SRC] in slow frames (edge 1.66); edge 1.69 m from the track centre at every station: the Fleet of the Future is 126 in (3.20 m) wide at the carbody (bart.gov System Facts) and its open doors reach 1.64 m; 49 CFR 38.53(d)(1) allows at most 3 in between door and platform
TACTILE = 24 * IN
FACE_BOT, RECESS = 0.75, 2.30  # [MONT]
BEAM_OUT, BEAM_IN, SOFFIT = 1.60, 2.25, 4.17  # [MONT] edge beam; the film here shows the same light channel
RISE_L, CEIL_HI = 4.30, 4.85  # [MONT] coffers rise towards the columns
COL_L, COL_R = 4.55, 0.35  # [FILM] column line (triangulated) and radius (0.67 m wide at 9.8 m in frame 42300)
CENTRE = 7.65  # [MONT] halfway between the two column rows
ENC = (4.75, 2 * CENTRE - 4.75)  # [MONT] enclosure faces line up with the columns
SIDE = 2.70  # [MONT] wall beside the track beyond the platform ends; the dwell crop fits it
WALK = 0.73  # [KIT] walkway top in the bore, which the film shows continuing to the platform steps
PANEL_W, PANEL_JOINT = 8 * FT, 9061.4  # [FILM] wall panels 2.44 m wide, joints at 9061.4, 9063.7, 9066.2 in the dwell crop
WALL_TILE = 2 * PANEL_W  # the wall texture holds two panels
FLOOR_TILE = 4 * 2 * math.sqrt(2) * 4 * IN  # four repeats of the 4 x 8 in herringbone [PHOTO]
CONDUITS = (3.57, 3.63, 3.90, 3.96)  # [PHOTO] two pairs of conduits along the orange band, which reaches the ceiling (2017 photo)
AD_0, AD_PITCH = 8893.8, 24 * FT  # [FILM] advert pairs every 7.32 m; left edge of pair n (as Montgomery, 44.6 m past DOOR_0)
AD_SCREENS = (4, 11, 15)  # [FILM] these slots hold video screens, the rest red poster pairs (the same slots as Montgomery)
PLAQUE_0, PLAQUE_PITCH = 8861.9, 72 * FT  # [FILM] "Powell Street Station" plaques: the ninth is read at 9037.5 in frame 42390
LETTER_0, LETTER_PITCH = 8855.6, 2 * BAY  # [FILM] white "Powell" on the orange band, read at 9047.6 in frame 42430; spacing [MONT]
# [FILM] columns 0 to 18: what each is dressed in, from the colours of their tops in the soffit mosaic
# and frames 42110 to 42430 ("w" a dark advert wrap with red bands, "b" blue wrap, "o" orange wrap,
# "s" bare stainless steel). Those not seen clearly are steel [GUESS]. [CABCAM] by 2025 most wraps are gone:
# both stopped frames (177.4 s, 443.0 s) and the Red Line ride show bare steel at both ends.
# The film's reading was "woswwwwwswwobwwwsss".
# [CABCAM] red_south f0464: ahead of the southbound stop a blue wrap, two bare, then blue again.
COLUMN_DRESS = "sbssbssssssssssssss"
BENCHES = (7, 13)  # [FILM] round benches around these columns (frames 42110, 42270); [PHOTO] their form
# [FILM] banks of escalators and a stair between the column rows, from a mosaic of the column line and frames
# 42070, 42150, 42200 and 42330; [MAP] they climb north, south and north, and the middle one has one escalator:
# bart.gov/about/planning/sf-escalators counts five. foot, the way it climbs, the closed end of its walls.
CLIMBS = MC.Layout(PLAT, SOFFIT, CEIL_HI, CENTRE, ENC, (
    MC.Bank("a", 8874.0, 1, 8896.0, 2), MC.Bank("b", 8952.0, -1, 8938.5, 1), MC.Bank("c", 9011.5, 1, 9031.0, 2)))
LED_SIGNS = (8885.4, 8928.1, 8970.7, 9013.4)  # [FILM] arrival signs in the ceiling mosaic, every four bays as at Montgomery
NAME_SIGNS = (8869.5, 8913.0, 8960.0, 9007.0, 9047.0)  # [FILM] lit "Powell" boards along the middle of the platform [PHOTO], the last two read in
# frames 42300 and 42400; +- 2 m, the first and the fourth moved off the green boards at the escalators' feet
TRAIN_SIGNS = (8924.0, 8996.5)  # [PHOTO] November 2015: a pair of black boards just before a round bench, here both benches [GUESS]
TRAIN_L = {"2": 5.75, "1": 2 * CENTRE - 5.75}  # [PHOTO] between a row of columns and the middle
WAYS = {  # [PHOTO] the green rows over each bank, by the way it climbs and the trains beside it; see market_signs.py
    "a": MS.ways("Market, Powell, 5th St", "Market, 4th, Ellis, Stockton St"), "b": MS.ways("Market, Powell, 5th St"),
    "c": MS.ways("Market, 4th, Ellis, Stockton St", lift=True)}
SIGN_U = 3.66  # the middle of a hanging board: 2.35 m free under the lowest, and clear of the ceiling's ribs
END_ROOM = (9055.6, 6.1)  # [FILM] the white tiled end room's face (door size in 42430 and 42470) and how far left it reaches [MONT]
END_WALL = (9056.8, 9067.8)  # the left box wall textured from the dwell frame: lamp, conduits, louvres
LOUVRE_IN = (8833.0, 8841.0)  # [FILM] louvred vent in the left wall of the near box section, frame 41990


def log(*a: object) -> None:
    print("[powell]", *a, flush=True)


# ================================================================ timing

def film_timing() -> F.Film:
    """Per-frame camera arclength for the platform pass, saved to film_timing.json: the alignment's
    timing, stretched so the door tiles land on the 35 ft grid, with the stop at S_STOP."""
    if TIMING.exists():
        d = json.loads(TIMING.read_text())
        return F.Film(FRAMES, np.array(d["frame"]), np.array(d["arclength_m"]), CAM, ref_dir=REF)
    film = F.Film.from_alignment(FRAMES, FILM_FIRST, FILM_STOP, cam=CAM, ref_dir=REF)
    m = DOOR_MARKS_ALIGN
    k = DOOR_PITCH * (len(m) - 1) / (m[-1] - m[0])
    last = S_STOP - (film.s[-1] - m[-1]) * k  # the last door tile keeps its distance to the stop, scaled
    film = film.retimed(m, DOOR_PITCH, last)
    assert abs(film.s[-1] - S_STOP) < 0.01 and abs(last - len(m) * DOOR_PITCH - DOOR_0) < 0.02
    TIMING.parent.mkdir(parents=True, exist_ok=True)
    TIMING.write_text(json.dumps({"note": f"camera arclength per film frame; door tiles on a 35 ft grid, stop at {S_STOP}",
                                  "frame": [int(f) for f in film.frames], "arclength_m": [round(float(s), 3) for s in film.s]}))
    log(f"wrote {TIMING}: {film.s[0]:.2f} to {film.s[-1]:.2f} m")
    return film


# ================================================================ textures (made by powell_textures.py)

ATLAS, SLOT_W, SLOT_H = 2048, 680, 256  # advert atlas: 3 columns x 8 rows
MAP_PX = (688, 1284, 560, 760)  # the system map for the map cases, in the atlas's free lower part: x, y, width, height


def map_uv() -> tuple[float, float, float, float]:
    x, y, w, h = MAP_PX
    return ((x + 0.5) / ATLAS, 1 - (y + h - 0.5) / ATLAS, (x + w - 0.5) / ATLAS, 1 - (y + 0.5) / ATLAS)


def ad_rect(n: int) -> tuple[float, float, float, float, int, int]:
    """Where advert pair n is on the wall, (s0, s1, u0, u1), and its slot size in the atlas.
    [FILM] posters fill a..a+3.5 m, 1.45 to 2.72 m up; screens a+0.15..a+2.25, 1.55 to 2.95."""
    a = AD_0 + n * AD_PITCH
    return (a + 0.15, a + 2.25, 1.55, 2.95, 384, 256) if n in AD_SCREENS else (a, a + 3.5, 1.45, 2.72, 680, 247)


def ad_uv(n: int) -> tuple[float, float, float, float]:
    w, h = ad_rect(n)[4:]
    x, y = (n % 3) * SLOT_W, (n // 3) * SLOT_H
    return ((x + 0.5) / ATLAS, 1 - (y + h - 0.5) / ATLAS, (x + w - 0.5) / ATLAS, 1 - (y + 0.5) / ATLAS)


# ================================================================ materials

def materials() -> SimpleNamespace:
    """With a texture, the colour comes from the texture. Plain colours are the numbers measured in
    the 2023 Commons photo (sRGB, powell_textures.photo_colours) unless tagged otherwise, given to
    Blender as they are, the convention Montgomery St set (build_station_montgomery.materials)."""
    m = K.material
    return SimpleNamespace(
        panel=m("wall_panel", (0.80, 0.80, 0.77), 0.45, tex=SURF / "wall_panel.jpg"),  # [FILM] detail, [PHOTO] colour
        dado=m("dado", (0.085, 0.085, 0.085), 0.8),  # [PHOTO] black band along the bottom of the wall
        band=m("band_orange", (0.30, 0.12, 0.08), 0.6),  # [CABCAM] f0399: a dull burnt orange; the photos' average (0.80, 0.56, 0.46) came out pink in game
        slats=m("slats", (0.32, 0.25, 0.20), 0.6, tex=TEX / "slats.png"),  # [FILM] dark brown ribbed ceiling over the track
        dark=m("dark_concrete", (0.07, 0.07, 0.065), 0.95),
        concrete=m("concrete", (0.47, 0.46, 0.44), 0.9, tex=SURF / "concrete.jpg"),
        trackbed=m("trackbed", (0.11, 0.11, 0.115), 0.9, tex=D.bed_picture(56)),  # [CABCAM] the subway's brown bed; the finished model has it greyer,
        # times (0.905, 1.02, 1.22) in linear light
        edge=m("platform_edge", (0.47, 0.46, 0.44), 0.8, tex=SURF / "concrete.jpg"),
        end_wall=m("end_wall", (0.4, 0.38, 0.35), 0.9, tex=SURF / "end_wall.jpg"),  # [FILM] dwell frame
        white=m("ceiling_white", (0.62, 0.63, 0.61), 0.85),  # [CABCAM] 2025, frame 177.4 s: the coffers read off-white beside the grey wall (the 2023 photo's cream was its warm light)
        floor=m("floor_bricks", (0.37, 0.33, 0.30), 0.06, tex=SURF / "floor.jpg", ior=1.75),  # [PHOTO] 2017 to 2023: sealed brick that mirrors every lamp; ior and roughness set in the game against the photos
        yellow=m("tactile_yellow", (0.85, 0.72, 0.15), 0.5, tex=SURF / "tactile.jpg"),  # [PHOTO]
        black_tile=m("tactile_black", (0.25, 0.25, 0.25), 0.5, tex=SURF / "door_tile.jpg"),  # [PHOTO]
        steel=m("column_steel", (0.72, 0.73, 0.75), 0.35, 0.8),  # [PHOTO] polished to the floor (Montgomery 2017, Powell 2023); metal 0.8 keeps some baked light, as the reflection picture is dim in places; roughness 0.35, as at 0.2 the 256 px station probe shows as blocky bands
        plain_steel=m("plain_steel", (0.72, 0.73, 0.75), 0.35, 0.8),
        wrap=m("column_wrap", (0.08, 0.08, 0.09), 0.5, tex=TEX / "wrap_dark.png"),  # [FILM] advert wraps: dark with red bands
        wrap_blue=m("column_wrap_blue", (0.10, 0.25, 0.60), 0.5, tex=TEX / "wrap_blue.png"),
        wrap_orange=m("column_wrap_orange", (0.80, 0.42, 0.08), 0.5, tex=TEX / "wrap_orange.png"),
        tile=m("white_tile", (0.86, 0.86, 0.84), 0.35, tex=TEX / "white_tile.png"),
        hex=m("hex_tile", (0.86, 0.85, 0.82), 0.35, tex=TEX / "hex_tile.png"),  # [FILM] the end room's hexagonal tile
        stair=m("stair_tread", (0.12, 0.09, 0.075), 0.8),  # [PHOTO 2022] brown treads like the floor brick, not grey
        enclosure=m("enclosure_white", (0.84, 0.83, 0.80), 0.5),  # [PHOTO] white enclosure panels
        bench=m("bench_concrete", (0.753, 0.745, 0.659), 0.7),  # [PHOTO] round concrete benches
        trim=m("black_trim", (0.03, 0.03, 0.03), 0.5),
        grey=m("grey_metal", (0.33, 0.35, 0.38), 0.5),
        strut=m("strut_galvanised", (0.50, 0.50, 0.48), 0.6, 0.5),  # [PHOTO] conduit clamps
        paint=m("white_paint", (0.85, 0.85, 0.85), 0.5),
        notice_en=m("notice_title6_en", (1, 1, 1), 0.6, tex=TEX / "notice_title6_en.jpg"),  # [DRAWN] bart_notices.py: the notices on the bank ends
        notice_es=m("notice_title6_es", (1, 1, 1), 0.6, tex=TEX / "notice_title6_es.jpg"),
        liner=m("bore_liner", (0.26, 0.26, 0.25), 0.8, tex=TEX / "liner.png"),
        flange=m("bore_flange", (0.40, 0.39, 0.37), 0.6),  # [FILM] darker than Montgomery's: the stubs read too bright
        deck=m("corrugated_deck", (0.42, 0.40, 0.36), 0.6, tex=TEX / "deck.png"),  # [FILM] ribbed ceiling over the box sections
        glass=m("glass", (0.02, 0.02, 0.022), 0.25, double=True),  # [PHOTO 2022] the escalator sides read black, not pale glass; the gate flaps share it
        red=m("gate_red", (0.75, 0.05, 0.04), 0.5),
        green=m("exit_green", (0.01, 0.30, 0.13), 0.5, emit=0.5),
        blue=m("marker_blue", (0.03, 0.12, 0.55), 0.5, emit=0.6),
        lamp=m("lamp", (1.0, 0.93, 0.80), 0.5, emit=4.0),  # station lighting standard
        tube=m("tube", (1.0, 0.95, 0.85), 0.5, emit=4.0),  # station lighting standard
        cool=m("tube_cool", (0.92, 1.0, 0.80), 0.5, emit=4.0),  # station lighting standard
        led=m("led_red", (1.0, 0.08, 0.03), 0.5, emit=2.0),
        lightbox=m("lightbox", (0.90, 0.95, 1.0), 0.5, emit=1.0),
        ink=m("sign_ink", (0.02, 0.02, 0.02), 0.6),
        sign_white=m("sign_white", (0.95, 0.95, 0.95), 0.6, emit=0.9),
        ads=m("adverts", (1, 1, 1), 0.3, tex=TEX / "ads.jpg", emit=0.5),  # [DRAWN] posters from station_posters_drawn.py; backlit posters and screens
    )


# ================================================================ geometry

CAB, HALL = (0.5, 2.0), (5.0, 2.5)  # where the trackway and the platform hall are looked at from


def trackway(st: K.Station, M: SimpleNamespace) -> None:
    """Both trackways from headwall to headwall: wall, band, ceiling, floor, the space under the
    platform edge, and the box sections at each end with their steps up to the platform."""
    both = lambda o: K.mirrored(st, o)
    full = (PORTAL_IN, PORTAL_OUT)
    # the dado's top runs back under the panels' joint backing (0.02 behind their faces), so no slit along
    # the wall's foot looks into the void behind it (the slit Civic Center's hole sweep found)
    both(K.sweep(st, "wall_dado", [(WALL, FLOOR), (WALL, DADO_TOP), (WALL - 0.03, DADO_TOP)], *full, M.dado, CAB))
    # [FILM, PHOTO] separate enamel panels with rounded edges and a dark joint between them; the
    # texture holds two panels, so alternate slabs show its two halves and its joints meet the real ones;
    # the 12 mm joint and rounding are [ASSUMED] (the film shows only a hairline)
    for piece in D.panel_wall(st, "wall_panels", WALL, full, (DADO_TOP, WHITE_TOP), PANEL_W, PANEL_JOINT, 2, M.panel, M.dado, CAB,
                              joint=0.012, round_r=0.012, depth=0.02):
        both(piece)
    # the band starts behind the panels' face, so no slit along their top looks into the void (hole sweep)
    both(K.sweep(st, "wall_band", [(WALL - 0.03, WHITE_TOP), (WALL + 0.03, WHITE_TOP), (WALL + 0.03, TRACK_CEIL)], *full, M.band, CAB))
    # [PHOTO] conduits run the length of the band, on strut clamps every two panels
    for piece in D.wall_conduits(st, "band_conduit", (PORTAL_IN, PORTAL_OUT), WALL + 0.03, CONDUITS, M.trim, M.strut, radius=0.028,
                                 pitch=2 * PANEL_W):
        both(piece)
    both(K.sweep(st, "track_ceiling", [(WALL, TRACK_CEIL), (BEAM_OUT, TRACK_CEIL)], PLAT_0, PLAT_1, M.slats, CAB, tile=(0.2, 1.0)))
    for tag, a, b in (("in", PORTAL_IN, PLAT_0), ("out", PLAT_1, PORTAL_OUT)):
        both(K.sweep(st, f"track_deck_{tag}", [(WALL, TRACK_CEIL), (SIDE, TRACK_CEIL)], a, b, M.deck, CAB, tile=(0.2, 1.0)))
    both(D.trackbed(st, "track_floor", full, (WALL, SIDE), FLOOR, M.trackbed, picture=True))
    plat = (PLAT_0, PLAT_1)
    both(D.coping(st, "edge_face", plat, EDGE, PLAT, FACE_BOT, M.edge, CAB))
    both(K.sweep(st, "edge_underside", [(EDGE + 0.03, FACE_BOT), (RECESS, FACE_BOT)], *plat, M.dark, (1.9, 0.0)))
    for piece in D.refuge_conduits(st, "refuge_conduit", plat, RECESS, (0.05, 0.30), M.dark, M.dark):  # in the refuge shadow, as the film shows it
        both(piece)
    both(K.sweep(st, "refuge_wall", [(RECESS, FACE_BOT), (RECESS, FLOOR)], *plat, M.dark, CAB))
    for tag, a, b in (("in", PORTAL_IN, PLAT_0), ("out", PLAT_1, PORTAL_OUT)):
        both(K.sweep(st, f"walk_{tag}", [(SIDE, WALK), (EDGE, WALK), (EDGE, FLOOR)], a, b, M.concrete, (0.5, 2.5), tile=(3.0, 3.0)))
        if tag == "out":  # [FILM] the stained wall with lamp, conduits and louvres, as the stopped train sees it
            both(K.sweep(st, "side_wall_out_film", [(SIDE, WALK), (SIDE, TRACK_CEIL)], END_WALL[0], END_WALL[1], M.end_wall, CAB,
                         tile=(END_WALL[1] - END_WALL[0], TRACK_CEIL - WALK), s_origin=END_WALL[0]))
            for a2, b2 in ((a, END_WALL[0]), (END_WALL[1], b)):
                both(K.sweep(st, f"side_wall_out_{a2:.0f}", [(SIDE, WALK), (SIDE, TRACK_CEIL)], a2, b2, M.concrete, CAB, tile=(3.0, 3.0)))
        else:
            both(K.sweep(st, f"side_wall_{tag}", [(SIDE, WALK), (SIDE, TRACK_CEIL)], a, b, M.concrete, CAB, tile=(3.0, 3.0)))
    for tag, s, sign in (("in", PLAT_0, -1), ("out", PLAT_1, 1)):  # [FILM] steps between walkway and platform
        both(K.box(st, f"step1_{tag}", tuple(sorted((s, s + sign * 0.6))), (EDGE, SIDE), (WALK, WALK + 0.17), M.concrete, (3.0, 3.0)))
        both(K.box(st, f"step2_{tag}", tuple(sorted((s, s + sign * 0.3))), (EDGE, SIDE), (WALK + 0.17, PLAT), M.concrete, (3.0, 3.0)))


def portals(st: K.Station, M: SimpleNamespace) -> None:
    """Headwalls with the bore cut through, and bore stubs out to where the tunnel kit's bore is."""
    for tag, s in (("in", PORTAL_IN), ("out", PORTAL_OUT)):
        K.mirrored(st, K.headwall(st, TK, f"headwall_{tag}", s, (WALL - 0.6, SIDE + 0.6), (FLOOR, TRACK_CEIL + 0.3), M.concrete))
        # the bore opening is wider than the box behind it: a plate on the headwall's station face round the
        # box's own section, so the opening's sides beyond the box walls show wall, not the void (hole sweep)
        x = s + (0.21 if tag == "in" else -0.23)
        for k, (l, u) in enumerate((((WALL - 0.6, WALL), (FLOOR, TRACK_CEIL + 0.3)), ((SIDE, SIDE + 0.6), (FLOOR, TRACK_CEIL + 0.3)),
                                    ((WALL, SIDE), (TRACK_CEIL, TRACK_CEIL + 0.3)))):
            K.mirrored(st, K.box(st, f"headwall_{tag}_back_{k}", (x, x + 0.02), l, u, M.concrete))
    ours = set(st.coll.objects)
    K.bore_stub(st, TK, S_BEGIN, PORTAL_IN, M.liner, M.flange, M.grey, M.cool, FLOOR, "bore_in", light_at=None)  # The tunnel kit's bore starts at the headwall now (data/tunnel_kit/sections_used.json), so no stub past PORTAL_OUT
    for o in set(st.coll.objects) - ours:  # on the far track too: a southbound cab looked out past its tunnel there
        K.mirrored(st, o)


def platform(st: K.Station, M: SimpleNamespace) -> None:
    both = lambda o: K.mirrored(st, o)
    inner = EDGE + TACTILE
    both(K.sweep(st, "floor", [(CENTRE, PLAT), (inner, PLAT)], PLAT_0, PLAT_1, M.floor, HALL, tile=(FLOOR_TILE, FLOOR_TILE)))
    both(K.sweep(st, "edge_nosing", [(inner, PLAT), (EDGE, PLAT)], PLAT_0, YELLOW_0, M.floor, HALL, tile=(FLOOR_TILE, FLOOR_TILE)))
    both(K.sweep(st, "edge_nosing_end", [(inner, PLAT), (EDGE, PLAT)], YELLOW_1, PLAT_1, M.floor, HALL, tile=(FLOOR_TILE, FLOOR_TILE)))
    # Door tiles and decals where a stopped Fleet of the Future train's doors open (station_details.boarding_marks),
    # not on the 35 ft grid the film and the older photos show: that grid was laid out for the legacy two-door cars.
    D.both_faces(st, (YELLOW_0, YELLOW_1), D.island_middle("Powell"), CENTRE,  # the far face's own stop
                 lambda tag, s: D.boarding_marks(st, f"tactile{tag}", "Powell", s, DOOR_TILE, inner, EDGE, PLAT, M.yellow, M.black_tile, HALL, base_tone=0.03))  # the decal's base as dark as the photo's
    # ceiling: edge beam with its light channel, coffers rising to the column line, ribs every module [MONT, FILM]
    # the ceiling runs on past the platform's end to the end room's face, or a slot of black opens over it
    both(K.sweep(st, "edge_beam_face", [(BEAM_OUT, TRACK_CEIL), (BEAM_OUT, SOFFIT)], PLAT_0, END_ROOM[0], M.trim, CAB))
    both(K.sweep(st, "edge_beam_soffit", [(BEAM_OUT, SOFFIT), (BEAM_IN, SOFFIT)], PLAT_0, END_ROOM[0], M.white, HALL))
    both(K.sweep(st, "coffer_ceiling", [(BEAM_IN, SOFFIT), (RISE_L, CEIL_HI), (CENTRE, CEIL_HI)], PLAT_0, END_ROOM[0], M.white, HALL))
    first = COL_0 - 2 * MODULE
    count = int((PLAT_1 - first) / MODULE) + 1
    rib = K.prism(st, "ribs", [(BEAM_IN, SOFFIT), (CENTRE, SOFFIT), (CENTRE, CEIL_HI), (RISE_L, CEIL_HI)], (first - 0.35, first + 0.35), M.white)
    both(K.array(rib, count, MODULE))
    dress = {"w": M.wrap, "b": M.wrap_blue, "o": M.wrap_orange, "s": M.steel}
    for i, d in enumerate(COLUMN_DRESS):
        s = COL_0 + i * BAY
        both(K.cylinder(st, f"column_{i:02d}", s, COL_L, (PLAT, SOFFIT), COL_R, dress[d]))
        if d == "s":
            both(K.cylinder(st, f"column_base_{i:02d}", s, COL_L, (PLAT, PLAT + 0.10), COL_R + 0.03, M.trim, caps=True))
    for i in BENCHES:  # [PHOTO] a low round concrete bench, ringing the column
        s = COL_0 + i * BAY
        # a closed cylinder with a rounded top edge (the column stands through it): a lathed ring can face its
        # top downwards
        # [PHOTO December 2023] the pale seat stands on a dark plinth set back under it; [GUESS] its
        # height and set-back by eye
        both(K.bevelled(K.cylinder(st, f"bench_{i}", s, COL_L, (PLAT + 0.22, PLAT + 0.45), 1.25, M.bench, 48, caps=True), 0.04, 2))
        both(K.cylinder(st, f"bench_plinth_{i}", s, COL_L, (PLAT, PLAT + 0.22), 1.13, M.dado, 48, caps=True))
    # hall ends: the end room with its tiled face, a wall closing the near end
    K.box(st, "hall_wall_in", (PLAT_0 - 0.3, PLAT_0), (SIDE, 2 * CENTRE - SIDE), (WALK, CEIL_HI), M.enclosure, (0.2, 0.2), drop="y- y+")  # no sides: the walls beside the tracks cover them
    both(K.box(st, "end_room", (END_ROOM[0], PORTAL_OUT), (SIDE, END_ROOM[1]), (WALK, CEIL_HI), M.hex, HEX_TILE, drop="y-"))
    K.box(st, "end_recess_floor", (PLAT_1, END_ROOM[0] + 3.4), (END_ROOM[1], 2 * CENTRE - END_ROOM[1]), (PLAT - 0.2, PLAT), M.floor, (FLOOR_TILE, FLOOR_TILE))
    both(K.box(st, "end_platform", (PLAT_1, END_ROOM[0]), (EDGE, END_ROOM[1]), (PLAT - 0.2, PLAT), M.floor, (FLOOR_TILE, FLOOR_TILE)))
    for tag, a, b in (("in", PLAT_0 - 0.3, PLAT_0), ("out", END_ROOM[0], END_ROOM[0] + 0.1)):
        both(K.box(st, f"hall_gable_{tag}", (a, b), (BEAM_OUT, SIDE), (SOFFIT, CEIL_HI), M.white))


def lights(st: K.Station, M: SimpleNamespace) -> None:
    """Pendants in every coffer and tubes along the edge beam [FILM]; they light themselves in the glb."""
    both = lambda o: K.mirrored(st, o)
    first = COL_0 - 1.5 * MODULE
    n = int((PLAT_1 - first) / MODULE)
    shade = K.lathe(st, "pendant_shades", [(0.09, 0.20), (0.17, 0.14), (0.23, 0.04), (0.25, -0.10), (0.0, -0.10)], first, 4.10, 3.80, M.lamp, crisp=True)
    both(K.array(shade, n, MODULE))
    both(K.array(K.lathe(st, "pendant_caps", [(0.0, 0.31), (0.07, 0.31), (0.09, 0.20)], first, 4.10, 3.80, M.trim), n, MODULE))
    both(K.array(K.cylinder(st, "pendant_stems", first, 4.10, (4.10, 4.80), 0.012, M.trim, 6), n, MODULE))
    tube = K.box(st, "edge_tubes", (first - 0.6, first + 0.6), (BEAM_OUT - 0.07, BEAM_OUT - 0.01), (SOFFIT + 0.03, SOFFIT + 0.09), M.tube, crisp=True)
    both(K.array(tube, n, MODULE))
    for tag, s in (("in", PORTAL_IN + 4.0), ("out", END_WALL[0] + 3.5)):  # [FILM] bare fluorescents on the box walls
        if tag == "in":
            both(K.box(st, f"box_tube_{tag}", (s - 0.6, s + 0.6), (SIDE - 0.10, SIDE - 0.04), (3.05, 3.11), M.cool, crisp=True))
        both(K.box(st, f"box_tube_body_{tag}", (s - 0.65, s + 0.65), (SIDE - 0.04, SIDE), (3.0, 3.16), M.grey))
    for tag, a, b in (("in", PORTAL_IN + 1.0, PLAT_0), ("out", PLAT_1, PORTAL_OUT - 1.0)):
        # [FILM] a line of fluorescents under the box ceiling, over the walkway edge (frames 41990, 42600)
        both(K.box(st, f"box_ceiling_tubes_{tag}", (a, b), (BEAM_OUT - 0.07, BEAM_OUT + 0.03), (TRACK_CEIL - 0.08, TRACK_CEIL - 0.02), M.tube, crisp=True))
    s = END_WALL[0] + 3.5  # the lamp drawn in the wall's texture, given a glowing tube in front of it
    K.box(st, "box_tube_out", (s - 1.0, s + 1.0), (SIDE - 0.12, SIDE - 0.04), (2.70, 2.78), M.cool, crisp=True)


def wall_fittings(st: K.Station, M: SimpleNamespace) -> None:
    """Right wall as the film shows it: red poster pairs, three screens, plaques and the white
    "Powell" on the orange band. The film's small signs and graffiti tag are gone from the 2025 Cab Cam's wall."""
    face = WALL + 0.085
    for n in range(16):
        s0, s1, u0, u1 = ad_rect(n)[:4]
        if n in AD_SCREENS:
            K.box(st, f"screen_frame_{n:02d}", (s0 - 0.12, s1 + 0.12), (WALL, WALL + 0.14), (u0 - 0.12, u1 + 0.12), M.trim)
            K.picture(st, f"screen_{n:02d}", (st.x(s1), WALL + 0.145, u1), (s0 - s1, 0, 0), (0, 0, u0 - u1), M.ads, uv=ad_uv(n))
            continue
        K.box(st, f"ad_frame_{n:02d}", (s0 - 0.15, s1 + 0.15), (WALL, WALL + 0.08), (u0 - 0.15, u1 + 0.15), M.trim)
        K.picture(st, f"ad_{n:02d}", (st.x(s1), face, u1), (s0 - s1, 0, 0), (0, 0, u0 - u1), M.ads, uv=ad_uv(n))
    # [CABCAM] 2025, 177.4 s and the southbound stop, 443.0 s: the plates on both walls; [ASSUMED] at the same s
    MS.wall_plates(st, M, KEY, [PLAQUE_0 + i * PLAQUE_PITCH + 0.9 for i in range(9)], (WALL, 2 * CENTRE - WALL), 2.71)
    MS.band_names(st, M, KEY, [MS.between(LETTER_0 + i * LETTER_PITCH, PORTAL_IN + PANEL_W, 2 * PANEL_W) for i in range(10)], WALL + 0.03, 3.69)  # on the band, between the two pairs of pipes [PHOTO, December 2023]
    # [FILM] a small blue light on the headwall right of the bore mouth (dwell frame)
    K.box(st, "marker_sign", (PORTAL_OUT - 0.25, PORTAL_OUT - 0.21), (WALL - 0.08, WALL + 0.10), (1.6, 1.82), M.blue, crisp=True)  # kept 1.75 m or more from the track centre, clear of the car


def hanging(st: K.Station, M: SimpleNamespace, name: str, s: float, l: tuple[float, float], u: tuple[float, float], body,
            lines: list) -> None:
    """A sign across the platform, read from both ways, with lines of (text, height, material)."""
    newer = name.startswith("led_far")  # not in the last bake, so these boards have no baked light
    K.box(st, f"{name}_body", (s - 0.08, s + 0.08), l, u, body, crisp=newer)
    for rod_l in (l[0] + 0.15, l[1] - 0.15):
        K.cylinder(st, f"{name}_rod_{rod_l:.1f}", s, rod_l, (u[1], CEIL_HI), 0.012, M.trim, 6, crisp=newer)
    top = u[1]
    for i, (body_text, h, mat) in enumerate(lines):
        top -= h * 1.55 if len(lines) > 1 else (u[1] - u[0] + h) / 2  # one line sits in the middle of the board
        for side in (-1, 1):
            t = K.text(st, f"{name}_text{i}_{side}", body_text, h, mat, font=FONT, crisp=True)
            t.location, t.rotation_euler = (st.x(s) + side * 0.085, (l[0] + l[1]) / 2, top), (math.pi / 2, 0, side * math.pi / 2)


def far_led_boards(st: K.Station, M: SimpleNamespace) -> None:
    for i, s in enumerate(LED_SIGNS):
        hanging(st, M, f"led_far_{i}", s, (2 * CENTRE - 4.0, 2 * CENTRE - 2.2), (3.45, 4.09), M.trim, [("ANTIOCH", 0.15, M.led), ("10 CAR, 3 DOOR", 0.085, M.led)])


def under_ceiling(s: float, l: float) -> float:
    """The ceiling's underside over a hanging board's stem at (s, l): a rib's soffit where the stem's plate is under a rib,
    else the coffer, which rises from BEAM_IN to RISE_L and is flat to the middle. Every stem ended at CEIL_HI, and one stood
    up through a rib."""
    import way_boards as W
    first = COL_0 - 2 * MODULE  # as platform(): the ribs are 0.70 m wide, one every MODULE
    if abs(s - (first + round((s - first) / MODULE) * MODULE)) < 0.35 + W.ROD_PLATE:
        return SOFFIT
    across = min(l, 2 * CENTRE - l) - W.ROD_PLATE  # the plate's lower edge on the slope
    return SOFFIT + (CEIL_HI - SOFFIT) * min(1.0, max(0.0, (across - BEAM_IN) / (RISE_L - BEAM_IN)))


def signs(st: K.Station, M: SimpleNamespace) -> None:
    """The hanging boards between the column rows (market_signs.py)."""
    hang = under_ceiling
    for b in CLIMBS.banks:
        MS.way_up(st, M, KEY, f"way_{b.tag}", WAYS[b.tag], b.foot - b.d * 0.5, CENTRE, SIGN_U, b.d, hang)
    for i, s in enumerate(TRAIN_SIGNS):
        MS.train_boards(st, M, KEY, f"trains_{i}", s, TRAIN_L, SIGN_U, hang)
    for i, s in enumerate(NAME_SIGNS):  # the elevator is at the north end
        MS.name_board(st, M, KEY, f"name_sign_{i}", s, CENTRE, SIGN_U, hang, lift=1, stairs=MS.nearest(s, [b.foot for b in CLIMBS.banks]))



GATE_IN = 0.075  # The gate's track-side tube this far in from the platform edge; at 0.05 it stood 4.5 cm from the cars (limit 5)

def platform_fittings(st: K.Station, M: SimpleNamespace) -> None:
    hall = MC.build(st, M, CLIMBS, FONT, map_uv(), cases={"c": 9023.6})  # bank c's cases 0.25 m short of halfway, clear of the column at 9024.59
    MC.lift_lobby(st, M, hall, CLIMBS, (END_ROOM[0] + 0.4, END_ROOM[0] + 3.4), (END_ROOM[1], 2 * CENTRE - END_ROOM[1]), FONT)
    for i, s in enumerate(LED_SIGNS):  # the game sets the words; [PHOTO] November 2015: over both edges
        hanging(st, M, f"led_{i}", s, (2.2, 4.0), (3.45, 4.09), M.trim, [("ANTIOCH", 0.15, M.led), ("10 CAR, 3 DOOR", 0.085, M.led)])
    far_led_boards(st, M)
    signs(st, M)
    # platform end: gate across the walkway steps, the end room's door and intercom [FILM 42430, 42470]
    for tag, s, sign in (("in", PLAT_0, 1), ("out", PLAT_1, -1)):
        import platform_end_exits as X  # The barred gate with its track-side corner cut, as in BART's 2025 Cab Cam, at the film's 1.1 m here
        for o in X.bar_gate(st, f"gate_{tag}", s + sign * 0.05, EDGE + GATE_IN, SIDE - 0.05, PLAT, PLAT + 1.1, M.paint):
            K.mirrored(st, o)
        K.mirrored(st, K.box(st, f"gate_sign_{tag}", (s + sign * 0.05 - 0.01, s + sign * 0.05 + 0.01), (EDGE + 0.33, SIDE - 0.33), (PLAT + 0.66, PLAT + 0.92), M.paint))  # wider than its longest line
    for j, (line, h) in enumerate((("DANGER", 0.065), ("ELECTRIC 3RD RAIL", 0.03), ("DO NOT ENTER", 0.03))):  # worded as the Embarcadero gate
        for k, (s, side) in enumerate(((PLAT_1 - 0.065, -1), (PLAT_0 + 0.065, 1))):  # read from the platform, at both ends and both tracks
            for l in ((EDGE + SIDE) / 2, 2 * CENTRE - (EDGE + SIDE) / 2):
                t = K.text(st, f"gate_sign_text{j}_{k}_{l:.0f}", line, h, M.red, font=SAFETY_FONT, crisp=True)
                t.location, t.rotation_euler = (st.x(s), l, PLAT + 0.83 - j * 0.065), (math.pi / 2, 0, side * math.pi / 2)
    Doors.door(st, M, "end_room_door", (END_ROOM[0], 3.95, PLAT), -1, M.paint, Doors.PLAIN, across=True, wide=0.90, high=2.15)
    K.box(st, "end_room_intercom", (END_ROOM[0] - 0.10, END_ROOM[0]), (4.9, 5.4), (PLAT + 0.9, PLAT + 1.6), M.grey)
    K.box(st, "end_room_cctv_box", (END_ROOM[0] - 0.3, END_ROOM[0]), (2.75, 3.15), (3.0, 3.6), M.paint)
    # louvres in the left wall between the gate and the stopped train's view, as Montgomery's [FILM 42510]
    a, b = PLAT_1 + 0.3, END_WALL[0]
    K.mirrored(st, K.box(st, "louvre_out_back", (a, b), (SIDE - 0.02, SIDE), (WALK + 0.2, 4.2), M.dark))
    slat = K.box(st, "louvre_out_slats", (a, b), (SIDE - 0.09, SIDE - 0.02), (WALK + 0.2, WALK + 0.212), M.grey)
    slat.data.transform(Matrix.Translation((0, SIDE, WALK + 0.2)) @ Matrix.Rotation(math.radians(-35), 4, "X") @ Matrix.Translation((0, -SIDE, -WALK - 0.2)))
    K.mirrored(st, K.array(slat, int((4.2 - WALK - 0.2) / 0.1), 0.1, axis=2))
    # louvred vent in the near box section's left wall [FILM 41990]
    a, b = LOUVRE_IN
    K.box(st, "louvre_in_back", (a, b), (SIDE - 0.02, SIDE), (1.2, 3.6), M.dark)
    slat = K.box(st, "louvre_in_slats", (a, b), (SIDE - 0.09, SIDE - 0.02), (1.2, 1.212), M.grey)
    slat.data.transform(Matrix.Translation((0, SIDE, 1.2)) @ Matrix.Rotation(math.radians(-35), 4, "X") @ Matrix.Translation((0, -SIDE, -1.2)))
    K.array(slat, 24, 0.1, axis=2)
    dome = K.lathe(st, "cctv", [(0.0, -0.13), (0.07, -0.10), (0.09, 0.0), (0.06, 0.0)], COL_0 + 2 * BAY - 0.5, 3.4, SOFFIT, M.trim, 10)
    K.array(dome, 9, 2 * BAY)  # [FILM] dome cameras under the ribs; one every two bays is a [GUESS]


def bake_lights(st: K.Station) -> None:
    """Real lights at the fixtures for the Cycles bake only; never exported (as Montgomery)."""
    warm, tube = (1.0, 0.95, 0.88), (1.0, 0.97, 0.92)  # [CABCAM] 2025: the lamps light the ceiling and wall near neutral white
    first = COL_0 - 1.5 * MODULE
    for k in range(int((PLAT_1 - first) / MODULE)):
        x = st.x(first + k * MODULE)
        for side, l in enumerate((4.10, 2 * CENTRE - 4.10)):
            K.bake_lamp(st, f"L_pendant_{k}_{side}", "SPOT", (x, l, 3.62), 300.0, warm, shadow_soft_size=0.2, spot_size=math.radians(150), spot_blend=0.6)
        for side, l in enumerate((BEAM_OUT - 0.12, 2 * CENTRE - BEAM_OUT + 0.12)):
            K.bake_lamp(st, f"L_tube_{k}_{side}", "POINT", (x, l, SOFFIT + 0.02), 340.0, tube, shadow_soft_size=0.3)  # the film's wall is brighter than Montgomery's
        if any(a - 0.5 < first + k * MODULE < b + 0.5 for (a, b), _, _ in MC.openings(CLIMBS)):
            continue  # the shaft over the bank has its own lamps
        K.bake_lamp(st, f"L_centre_{k}", "POINT", (x, CENTRE, 4.5), 40.0, warm, shadow_soft_size=0.3)  # 120 W lit the ceiling far brighter than the 2025 Cab Cam shows
    green = (0.85, 1.0, 0.7)
    for tag, s in (("in", PORTAL_IN + 4.0), ("out", END_WALL[0] + 3.5)):
        for side, l in enumerate((SIDE - 0.25, 2 * CENTRE - SIDE + 0.25)):
            K.bake_lamp(st, f"L_box_{tag}_{side}", "POINT", (st.x(s), l, 3.0), 60.0, green, shadow_soft_size=0.3)
    for tag, a, b in (("in", PORTAL_IN + 1.0, PLAT_0), ("out", PLAT_1, PORTAL_OUT - 1.0)):
        for k, s in enumerate(np.arange(a + 1.0, b, 3.0)):
            for side, l in enumerate((BEAM_OUT - 0.15, 2 * CENTRE - BEAM_OUT + 0.15)):
                K.bake_lamp(st, f"L_box_ceiling_{tag}_{k}_{side}", "POINT", (st.x(s), l, TRACK_CEIL - 0.2), 90.0, tube, shadow_soft_size=0.3)
    a = TK["LIGHT_ANGLE"]
    lu, ll = TK["BORE_UP"] + (TK["BORE_R"] - 0.3) * math.sin(a), TK["BORE_LEFT"] + (TK["BORE_R"] - 0.3) * math.cos(a)
    for side, l in enumerate((ll, 2 * CENTRE - ll)):  # the kit's last light on each track
        K.bake_lamp(st, f"L_bore_in_{side}", "POINT", (st.x(S_BEGIN - 1.0), l, lu), 60.0, green, shadow_soft_size=0.3)
    for n in range(16):
        K.bake_lamp(st, f"L_ad_{n}", "POINT", (st.x(AD_0 + n * AD_PITCH + 1.7), WALL + 0.5, 2.1), 14.0,
                    (1.0, 0.35, 0.3) if n not in AD_SCREENS else (0.5, 0.7, 1.0), shadow_soft_size=0.8)
    ceiling_uplight(st, tube, first)


LAMP_SCALE, UP_SHARE = 0.505, 1.6  # [FIT] see ceiling_uplight


def ceiling_uplight(st: K.Station, tube: tuple[float, float, float], first: float) -> None:
    """[CABCAM 2025] The edge beam's bare tubes light the slatted ceiling over the track as brightly as the walls (0.49 of
    the yellow strip at Powell); points at the beam's soffit gave it a fifth of that. So each tube also gets a strip lamp
    a module long, tilted 45 degrees up toward the track wall, at UP_SHARE times the tube's power, and every lamp is
    scaled by LAMP_SCALE to keep the strip, floor and walls where they were. Fitted on a baked chunk and
    checked in the page: ceiling 0.35 of the strip, walls 0.89 against 0.94 before."""
    import bpy
    for o in bpy.data.collections[st.title + " / bake lights"].objects:
        o.data.energy *= LAMP_SCALE
    for k in range(int((PLAT_1 - first) / MODULE)):
        for side, l in enumerate((BEAM_OUT - 0.12, 2 * CENTRE - BEAM_OUT + 0.12)):
            up = K.bake_lamp(st, f"L_up_{k}_{side}", "AREA", (st.x(first + k * MODULE), l, SOFFIT + 0.02), 340.0 * UP_SHARE * LAMP_SCALE,
                             tube, shape="RECTANGLE", size=MODULE * 0.9, size_y=0.08)
            up.rotation_euler = (math.radians(-135 if side == 0 else 135), 0.0, 0.0)  # side 0's track wall is at -l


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
    MC.check(CLIMBS, (PLAT_0, PLAT_1))
    log(f"ceiling opened for the climbs: {C.cut_openings(st, MC.openings(CLIMBS))} objects cut")
    wall_fittings(st, M)
    platform_fittings(st, M)
    bake_lights(st)
    K.cab_at(st, K.cab_camera(st, CAM), 9000.0)
    log(f"modelled {len(st.coll.objects)} objects")
    return st


BAKE_GAIN, EMIT = 0.9, 1.0  # the 2025 Cab Cam stopped frame shows Powell's wall mid grey, darker than Montgomery's


def texel_share(st: K.Station):
    """Lightmap texels per square metre: the shafts over the ceiling are seen from afar, so a quarter."""
    return lambda c: 0.25 if c.z - float(st.rail_drop(c.x)) > CEIL_HI + 0.1 else 1.0


def export(chunks: list, out: Path = GLB) -> dict:
    res = K.export_glb(chunks, out, D.JPEG_QUALITY)
    MANIFEST.write_text(json.dumps({"url": "sf/stations/powell.glb", "kind": "station", "name": NAME,
                                    "s0": S_BEGIN, "s1": S_END}, indent=1) + "\n")
    assert res["triangles"] < 300_000 and res["mb"] < 40, res
    log(f"wrote {out}: {json.dumps(res)}")
    return res


# entry, through the platform, slowing, the last door, the stop and the dwell
SHOT_FRAMES = [41975, 42010, 42070, 42150, 42230, 42310, 42390, 42450, 42510, FILM_DWELL]


def shots(st: K.Station) -> None:
    pairs = K.film_shots(st, CAM, film_timing(), SHOT_FRAMES, FILM_STOP, SHOTS)
    (SHOTS / "pairs.json").write_text(json.dumps([[str(a), str(b), c] for a, b, c in pairs]))


def sheet() -> None:
    """Film beside render, one row per moment (Pillow, so system Python)."""
    pairs = [(Path(a), Path(b), c) for a, b, c in json.loads((SHOTS / "pairs.json").read_text())]
    K.side_by_side(pairs, SHOTS / "powell_compare.jpg", width=480)
    log("sheet in", SHOTS / "powell_compare.jpg")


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
    K.reference_track(("track_s08750", "track_s09000", "tunnel_s08750", "tunnel_s09000"))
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
        K.save_blend(st, DATA / "powell.blend")


if __name__ == "__main__":
    main()
