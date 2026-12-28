"""Montgomery St station, as seen from the cab of an East Bay-bound train, built in Blender.

What it makes: the platform level of the station from 20 m before the platform to 20 m past it
(the trackway, the island platform, its ceiling, lights, signs and adverts, and the bore stubs
where the tunnel model takes over), with its lighting baked in, exported as
assets/sf/stations/montgomery.glb for the simulator. The method is in docs/station-modelling.md.

How to run it. Everything, headless (low priority; one Blender at a time):
  python3 blender/montgomery_textures.py          # textures and photo credits (plain Python)
  nice -n 10 /Applications/Blender.app/Contents/MacOS/Blender --background \\
      --python blender/build_station_montgomery.py -- all
  python3 blender/build_station_montgomery.py sheet   # the film-beside-render comparison sheet
Stages, if only some are wanted: model, export, shots, save (or all); add --no-bake to skip the
lighting bake. A path ending in .glb writes the model there instead of in assets/.
What stands between the column rows (stairs, escalators, the lift, benches, hanging signs) is in
montgomery_climbs.py.

Where every number comes from is marked next to it:
  [FILM]   measured in the cab film (Tunnel Vision, frames 44150 to 45361) with the plane mosaics
           of blender/station_film.py; camera (fx 1022 px, 1.13 m left, 2.0 m up).
  [PHOTO]  openly licensed photos of the station, listed in data/stations/montgomery/sources.csv.
  [SRC]    published: BART System Facts (bart.gov/about/history/facts): 700 ft platforms, 70 ft
           cars; ADA Standards 705: detectable warning 24 in wide along the platform edge;
           J. D. Rogers, Engineering Geology of the BART System, 1964-75: 17 ft bore, 30 in rings.
  [KIT]    the tunnel kit, blender/build_tunnels.py, so the bore here meets its bore.
  [SHELL]  a cross-section fitted to the cab film (walkway height).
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
import column_wrap_drawn as Wrap  # noqa: E402
import market_street_climbs as MC  # noqa: E402
import montgomery_climbs as N  # noqa: E402
import station_concourse as C  # noqa: E402
import market_signs as MS  # noqa: E402
import station_film as F  # noqa: E402
import station_details as D  # noqa: E402
import station_doors as Doors  # noqa: E402
import station_kit as K  # noqa: E402
from station_kit import FT, IN, ROOT  # noqa: E402

try:
    import bmesh
    import bpy
    from mathutils import Matrix
except ImportError:  # timing and textures also run in system Python
    bpy = None

KEY, TITLE = "montgomery", "Station: Montgomery St"
DATA = ROOT / "data" / "stations" / "montgomery"
SURF = DATA / "tex_proc"  # proc_market_street.py: walls, floors and strips; TEX keeps the drawn signs and the posters
TEX, REF, SHOTS, BAKE = DATA / "tex", DATA / "ref", DATA / "shots", DATA / "bake"
TRIAL = ROOT / "data" / "trial" / "montgomery"
GLB = ROOT / "assets" / "sf" / "stations" / "montgomery.glb"
MANIFEST = ROOT / "assets" / "sf" / "models.d" / "station_montgomery.json"
TIMING = DATA / "film_timing.json"
FONT = Path("/System/Library/Fonts/Supplemental/Arial Bold.ttf")  # nearest installed face to BART's Helvetica
SAFETY_FONT = Path(__file__).resolve().parents[1] / "data" / "fonts" / "OpenSans-w700-100.ttf"  # safety and warning signs: Open Sans

CAM = F.FilmCamera(cx=947.0, cy=528.0)  # [FILM] vanishing point of the tactile strip edges, frame 44650

# ---------------------------------------------------------------- along the track (arclength, m)
# [FILM] Black door tiles in the tactile strip, read off a floor mosaic made with the trial's
# timing (203.84 m from platform entry to the stop). There are 20: two doors for each of ten
# 70 ft cars, so they are 35 ft apart [SRC] and the platform is 3.8 % longer than the trial
# assumed. Timing is stretched so each tile lands on the 35 ft grid; the stop stays at 9766.23.
DOOR_MARKS_TRIAL = [9567.72, 9577.73, 9587.50, 9597.00, 9607.95, 9618.42, 9628.88, 9639.10, 9649.45, 9659.80,
                    9670.25, 9680.62, 9690.88, 9701.30, 9711.67, 9721.60, 9731.67, 9742.12, 9752.38, 9762.93]
DOOR_PITCH = 35 * FT
FILM_STOP, FILM_DWELL = 44822, 45100  # [FILM] first frame of the stop; a sharp frame of the dwell
S_STOP = 9766.23  # the simulator's stop anchor: full stop at film frame 44822 at s 9766.23 (platform entry 44150 at s 9562.39)
DOOR_0 = 9560.11  # first door tile centre after retiming; tile i is at DOOR_0 + i * DOOR_PITCH
DOOR_TILE = 1.10  # [FILM] length of a black tile along the edge
WAIT_DOOR = D.D_REAR + D.E_DOORS[2]  # [CABCAM] the waiting zones are at the third door of the second car, 36.7 m from the stop
BAY = DOOR_PITCH  # [FILM] columns are 10.67 m apart too
MODULE = BAY / 3  # [FILM] three ceiling coffers per bay
RED_SCREENS = (9596.3, 9639.0, 9681.6, 9724.3)  # where the red screens hang, measured in the model
COL_0 = 9564.56  # [FILM] first column; 19 per row
TK = K.tunnel_kit()  # blender/build_tunnels.py's constants: the bore stub has to meet its bore
# [KIT] the tunnel kit leaves the platform +- 20 m (centerline.json) to the station. The film puts
# the near portal at 9538 +- 3 m; it is moved to where the kit's bore ends so the two do not overlap.
S_BEGIN, S_END = TK["RINGS_TO_HEADWALL"]["Montgomery"], K.station_gap("Montgomery", TK["STATION_BOX_M"])[1]  # the box, not the platform, sets the joint
PORTAL_IN = S_BEGIN
PLAT_0, PLAT_1 = 9555.2, 9766.5  # [FILM] platform ends (gates)
YELLOW_0, YELLOW_1 = 9557.3, 9765.6  # [FILM]
PORTAL_OUT = 9778.0  # [FILM] right wall ends 9778; bore beyond, up to KIT_BORE
KIT_BORE = 9779.3  # where the tunnel kit's bore starts (data/tunnel_kit/sections_used.json)
CHUNKS = [S_BEGIN, 9570.0, 9600.0, 9630.0, 9660.0, 9690.0, 9720.0, 9750.0, S_END]  # 2048 px lightmap each

# ---------------------------------------------------------------- cross-section (l left, u up, m)
WALL = -1.85  # [FILM] trackway wall face, from the slide between wall mosaics at two distances
FLOOR = -0.43  # [SHELL] 1 cm under the track model's slab top
DADO_TOP, WHITE_TOP, BAND_TOP, TRACK_CEIL = 0.95, 3.55, 4.05, 4.39  # [FILM]
EDGE, PLAT = 1.69, 1.07  # [FILM] platform top (tactile strip fit, 24 in wide [SRC]), which put the edge at 1.66; edge 1.69 m from the track centre at every station: the Fleet of the Future is 126 in (3.20 m) wide at the carbody (bart.gov System Facts) and its open doors reach 1.64 m; 49 CFR 38.53(d)(1) allows at most 3 in between door and platform
TACTILE = 24 * IN
FACE_BOT, RECESS = 0.75, 2.30  # [FILM] edge face depth; [GUESS] refuge depth under the platform
BEAM_OUT, BEAM_IN, SOFFIT = 1.60, 2.25, 4.17  # [FILM] edge beam and rib soffit
RISE_L, CEIL_HI = 4.30, 4.85  # [FILM] coffers rise towards the columns; height from rib side faces and the splat
# [PHOTO November 2017] the pendant domes sit close under the sloping coffer on short stems: the
# shade's rim at PENDANT_U, its cap 0.31 m above, the slope about 0.2 m over that at l 4.10
PENDANT_U = 4.24
COL_L, COL_R = 4.55, 0.40  # [FILM]
CENTRE = 7.65  # [FILM] halfway between the two column rows (4.55 and 10.75)
ENC = (4.75, 2 * CENTRE - 4.75)  # [FILM] enclosure faces line up with the columns
SIDE = 2.70  # [FILM] wall beside the track beyond the platform ends
WALK = 0.73  # [SHELL] walkway top in the bore, which the film shows continuing to the platform steps
BORE_R, BORE_L, BORE_U = TK["BORE_R"], TK["BORE_LEFT"], TK["BORE_UP"]  # [SRC] 17 ft; [KIT] centre, as the tunnel kit
PANEL_W, PANEL_JOINT = 8 * FT, 9750.7  # [FILM] wall panels 2.44 m wide, a joint at 9750.7
WALL_TILE = 2 * PANEL_W  # the wall texture holds two panels
FLOOR_TILE = 4 * 2 * math.sqrt(2) * 4 * IN  # four repeats of the 4 x 8 in herringbone (station_film.herringbone)
AD_0, AD_PITCH = 9604.96, 24 * FT  # [FILM] advert pairs every 7.32 m; left edge of pair n
AD_SCREENS = (4, 11, 15)  # [FILM] these advert slots hold video screens, the rest poster pairs
PLAQUE_0, PLAQUE_PITCH = 9573.1, 72 * FT  # [FILM] "Montgomery Street Station" plaques, 9 of them
LETTER_0, LETTER_PITCH = 9565.36, 2 * BAY  # [FILM] "Montgomery" along the upper wall, 10 of them
CLIMBS = N.layout(PLAT, SOFFIT, CEIL_HI, CENTRE, ENC)
END_ROOM = (9766.6, 6.1)  # [FILM] face of the end room and how far left it reaches
END_WALL = (9768.0, 9775.0)  # stretch of the left box-section wall textured from the dwell frame


def log(*a: object) -> None:
    print("[montgomery]", *a, flush=True)


# ================================================================ timing

def film_timing() -> F.Film:
    """Per-frame camera arclength for the approach, saved to film_timing.json."""
    if TIMING.exists():
        d = json.loads(TIMING.read_text())
        return F.Film(TRIAL / "frames_all", np.array(d["frame"]), np.array(d["arclength_m"]), CAM, ref_dir=REF)
    # ray_travel.json is written by pipeline/recon/station_ray_timing.py (its output stays in the trial folder)
    trial = F.Film.from_travel(TRIAL / "frames_all", TRIAL / "runs" / "_station_tools" / "ray_travel.json", 9562.39, 203.84, cam=CAM)
    k = DOOR_PITCH * 19 / (DOOR_MARKS_TRIAL[-1] - DOOR_MARKS_TRIAL[0])
    film = trial.retimed(DOOR_MARKS_TRIAL, DOOR_PITCH, S_STOP - (trial.s[-1] - DOOR_MARKS_TRIAL[-1]) * k)
    assert abs(film.s[-1] - S_STOP) < 0.01 and abs(DOOR_0 - (S_STOP - (trial.s[-1] - DOOR_MARKS_TRIAL[-1]) * k - 19 * DOOR_PITCH)) < 0.02
    TIMING.parent.mkdir(parents=True, exist_ok=True)
    TIMING.write_text(json.dumps({"note": "camera arclength per film frame; door tiles on a 35 ft grid, stop at 9766.23",
                                  "frame": [int(f) for f in film.frames], "arclength_m": [round(float(s), 3) for s in film.s]}))
    log(f"wrote {TIMING}: platform pass {film.s[0]:.2f} to {film.s[-1]:.2f} m")
    return film


# ================================================================ textures (made by montgomery_textures.py)

ATLAS, SLOT_W, SLOT_H = 2048, 680, 256  # advert atlas: 3 columns x 8 rows
MAP_PX = (688, 1284, 560, 760)  # the system map for the map cases, in the atlas's free lower part: x, y, width, height


def map_uv() -> tuple[float, float, float, float]:
    x, y, w, h = MAP_PX
    return ((x + 0.5) / ATLAS, 1 - (y + h - 0.5) / ATLAS, (x + w - 0.5) / ATLAS, 1 - (y + 0.5) / ATLAS)


def ad_rect(n: int) -> tuple[float, float, float, float, float, float]:
    """Where advert pair n is on the wall, (s0, s1, u0, u1), and its slot size in the atlas.
    [FILM] posters fill a..a+3.15 m, 1.45 to 2.72 m up; screens a+0.2..a+2.35, 1.85 to 2.95."""
    a = AD_0 + n * AD_PITCH
    return (a + 0.2, a + 2.35, 1.85, 2.95, 496, 254) if n in AD_SCREENS else (a, a + 3.15, 1.45, 2.72, 630, 254)


def ad_uv(n: int) -> tuple[float, float, float, float]:
    """(u0, v0, u1, v1) of advert n in the atlas, half a pixel inside its crop."""
    w, h = ad_rect(n)[4:]
    x, y = (n % 3) * SLOT_W, (n // 3) * SLOT_H
    return ((x + 0.5) / ATLAS, 1 - (y + h - 0.5) / ATLAS, (x + w - 0.5) / ATLAS, 1 - (y + 0.5) / ATLAS)


# ================================================================ materials

def round_sides(obj: "bpy.types.Object") -> None:
    """Smooth shading on an upright cylinder's sides, so polished steel shows no flat bands. Finished models: pipeline/round_columns.py."""
    for face in obj.data.polygons:
        face.use_smooth = abs(face.normal.z) < 0.5


def materials() -> SimpleNamespace:
    """Every material of the station. With a texture, the colour comes from the texture (and the
    number given is only the viewport colour). Colours without a texture are sampled from the
    Commons photos (montgomery_textures.photo_colours) or, for what they do not show, chosen to
    look like the film's surfaces without its grade."""
    m = K.material
    return SimpleNamespace(
        panel=m("wall_panel", (0.68, 0.68, 0.67), 0.45, tex=SURF / "wall_panel.jpg"),  # [FILM] detail, [PHOTO] colour
        dado=m("dado", (0.075, 0.075, 0.072), 0.8),  # [PHOTO] charcoal band along the bottom of the wall
        band=m("band", (0.072, 0.058, 0.060), 0.6),  # [CABCAM] f0418, f0419: a dark, dull maroon band behind the conduits; [PHOTO 2017] grey with a little mauve. (0.125, 0.078, 0.076) read terracotta from the cab
        slats=m("slats", (0.70, 0.81, 1.0), 0.6, tex=TEX / "slats.png", tint=True),  # (0.38, 0.43, 0.76) baked to dark mauve (61, 55, 72) on screen; this reads (101, 94, 80), the Cab Cam (105, 103, 88).  # [PHOTO] ribbed ceiling over the track. [CABCAM 2025] neutral grey at 0.8 times the floor's brightness; slats.png (159, 154, 141) under the warm lamps read tan untinted
        dark=m("dark_concrete", (0.07, 0.07, 0.065), 0.95),
        concrete=m("concrete", (0.47, 0.46, 0.44), 0.9, tex=SURF / "concrete.jpg"),
        trackbed=m("trackbed", (0.11, 0.11, 0.115), 0.9, tex=D.bed_picture(56)),  # [CABCAM] the subway's brown bed; the finished model has it greyer,
        # times (0.925, 1.018, 1.156) in linear light
        edge=m("platform_edge", (0.47, 0.46, 0.44), 0.8, tex=SURF / "concrete.jpg"),
        end_wall=m("end_wall", (0.4, 0.38, 0.35), 0.9, tex=SURF / "end_wall.jpg"),  # [FILM] stopped frame
        white=m("ceiling_white", (0.62, 0.62, 0.60), 0.85),  # [PHOTO] cream coffered ceiling
        floor=m("floor_bricks", (0.37, 0.33, 0.30), 0.06, tex=SURF / "floor.jpg", ior=1.75),  # [PHOTO] 2017 to 2023: sealed brick that mirrors every lamp; ior and roughness set in the game against the photos
        yellow=m("tactile_yellow", (0.85, 0.72, 0.15), 0.5, tex=SURF / "tactile.jpg"),  # [PHOTO]
        black_tile=m("tactile_black", (0.25, 0.25, 0.25), 0.5, tex=SURF / "door_tile.jpg"),  # [PHOTO]
        steel=m("column_steel", (0.324, 0.3285, 0.3375), 0.35, 0.8),  # [PHOTO] polished to the floor (Montgomery 2017, 2018, Powell 2023); 0.45 of plain steel, as the strong baked light here made it read as plaster; metal 0.8 keeps some baked light, as the reflection picture is dim in places; roughness 0.35, as at 0.2 the 256 px station probe shows as blocky bands
        plain_steel=m("plain_steel", (0.72, 0.73, 0.75), 0.35, 0.8),
        lilac=m("column_wrap_purple", (0.045, 0.037, 0.085), 0.4, tex=Wrap.OUT),  # [CABCAM] red_south f0446 to f0451, t225.5: a deep indigo, (62, 56, 92) on screen beside a floor of (149, 128, 104); 0.16, 0.13, 0.235 read pale lilac in game
        enclosure=m("bank_panel", (0.86, 0.86, 0.84), 0.4, tex=TEX / "bank_panel.png"),  # [CABCAM] red_south f0446: white with a small diamond pattern
        end_panel=m("end_panel", (0.86, 0.86, 0.84), 0.4),  # [CABCAM] north t12, south t11: the walls across both platform ends are plain white panels
        enclosure_inner=m("bank_inner", (0.84, 0.84, 0.81), 0.45),  # [FILM] 44208: the same walls are plain inside
        bench=m("bench_white", (0.28, 0.28, 0.275), 0.6),  # [PHOTO 2017] grey terrazzo set in scene light; 0.74 read white under the lamps
        bench_top=m("bench_top", (0.28, 0.28, 0.275), 0.6, tex=TEX / "bench_top.png", tint=True),  # [PHOTO 2017] its rings (bench_top_drawn.py): the picture's white is the seat's own colour
        gate_yellow=m("gate_yellow", (0.85, 0.65, 0.05), 0.5),
        label_mark=m("label_mark", (0.10, 0.07, 0.02), 0.5),  # the notice plates on the banks (montgomery_climbs.closed_end)
        label_white=m("label_white", (0.80, 0.80, 0.78), 0.5),
        stair=m("stair_tread", (0.24, 0.23, 0.22), 0.8),  # [PHOTO] dark grey treads
        trim=m("black_trim", (0.03, 0.03, 0.03), 0.5),  # [PHOTO] advert frames and sign bodies
        grey=m("grey_metal", (0.33, 0.35, 0.38), 0.5),
        duct=m("duct_dark", (0.07, 0.07, 0.075), 0.5),  # [FILM] 44600: the duct boxes read darker than the soffit; shade a [GUESS]
        strut=m("strut_galvanised", (0.50, 0.50, 0.48), 0.6, 0.5),  # [PHOTO] conduit clamps
        paint=m("white_paint", (0.85, 0.85, 0.85), 0.5),
        liner=m("bore_liner", (0.26, 0.26, 0.25), 0.8, tex=TEX / "liner.png"),
        flange=m("bore_flange", (0.55, 0.54, 0.50), 0.6),  # [FILM] the flange faces read much lighter than the lining
        deck=m("corrugated_deck", (0.42, 0.43, 0.38), 0.6, tex=TEX / "deck.png"),  # [FILM] ribbed ceiling past the platform
        glass=m("glass", (0.25, 0.55, 0.55), 0.1, alpha=0.35, double=True),
        red=m("gate_red", (0.75, 0.05, 0.04), 0.5),
        green=m("exit_green", (0.01, 0.30, 0.13), 0.5, emit=0.5),
        wait_zone=m("decal_waiting_zone", (1, 1, 1), 0.3, tex=TEX / "waiting_zone.png", tex_alpha=True),  # [CABCAM] the drawn sticker (waiting_zone_drawn.py), a thin glossy film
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
    """Both trackways: wall, ceiling, floor, the space under the platform edge, and the box sections at each end."""
    both = lambda o: K.mirrored(st, o)
    full = (PORTAL_IN, PORTAL_OUT)
    # the dado's top runs back under the panels' joint backing (0.02 behind their faces), so no slit along
    # the wall's foot looks into the void behind it (hole sweep)
    both(K.sweep(st, "wall_dado", [(WALL, FLOOR), (WALL, DADO_TOP), (WALL - 0.03, DADO_TOP)], *full, M.dado, CAB))
    both(K.sweep(st, "wall_dado_cap", [(WALL, DADO_TOP - 0.05), (WALL + 0.04, DADO_TOP - 0.05), (WALL + 0.04, DADO_TOP), (WALL, DADO_TOP)], *full, M.dado, (0.5, 3.0)))
    # [FILM, PHOTO] separate enamel panels with rounded edges and a dark joint between them; the
    # texture holds two panels, so alternate slabs show its two halves and its joints meet the real ones;
    # the 12 mm joint and rounding are [ASSUMED] (the film shows only a hairline)
    for piece in D.panel_wall(st, "wall_panels", WALL, full, (DADO_TOP, WHITE_TOP), PANEL_W, PANEL_JOINT, 2, M.panel, M.dado, CAB,
                              joint=0.012, round_r=0.012, depth=0.02):
        both(piece)
    # the band starts behind the panels' face, so no slit along their top looks into the void (hole sweep)
    both(K.sweep(st, "wall_band", [(WALL - 0.03, WHITE_TOP), (WALL + 0.05, WHITE_TOP), (WALL + 0.05, BAND_TOP), (WALL, BAND_TOP), (WALL, TRACK_CEIL)], *full, M.band, CAB))
    both(K.sweep(st, "track_ceiling", [(WALL, TRACK_CEIL), (BEAM_OUT, TRACK_CEIL)], PLAT_0, PLAT_1, M.slats, CAB, tile=(0.2, 1.0)))
    for tag, a, b in (("in", PORTAL_IN, PLAT_0), ("out", PLAT_1, PORTAL_OUT)):  # [FILM] lighter ribbed deck over the box sections
        both(K.sweep(st, f"track_deck_{tag}", [(WALL, TRACK_CEIL), (BEAM_OUT, TRACK_CEIL)], a, b, M.deck, CAB, tile=(0.2, 1.0)))
    # [FILM] steel frame under the deck at the far portal, carrying the cables into the bore (form simplified)
    for s in (PORTAL_OUT - 2.6, PORTAL_OUT - 0.9):
        K.box(st, f"portal_frame_{s:.0f}", (s - 0.08, s + 0.08), (WALL, SIDE), (TRACK_CEIL - 0.30, TRACK_CEIL - 0.12), M.grey)
        for l in (-0.9, 0.4, 1.7):
            K.box(st, f"portal_hanger_{s:.0f}_{l:+.1f}", (s - 0.03, s + 0.03), (l - 0.03, l + 0.03), (TRACK_CEIL - 0.75, TRACK_CEIL - 0.30), M.grey)
    K.box(st, "portal_cable_tray", (PORTAL_OUT - 3.0, PORTAL_OUT + 0.3), (-0.2, 0.7), (TRACK_CEIL - 0.80, TRACK_CEIL - 0.75), M.grey)
    both(D.trackbed(st, "track_floor", full, (WALL, SIDE), FLOOR, M.trackbed, picture=True))
    # [PHOTO] two conduits run the length of the upper wall, on strut clamps every two panels
    for piece in D.wall_conduits(st, "wall_conduit", (PLAT_0, PLAT_1), WALL, (3.72, 3.98), M.grey, M.strut, radius=0.025, pitch=2 * PANEL_W):
        both(piece)
    # under the platform edge
    plat = (PLAT_0, PLAT_1)
    both(D.coping(st, "edge_face", plat, EDGE, PLAT, FACE_BOT, M.edge, CAB))
    both(K.sweep(st, "edge_underside", [(EDGE + 0.03, FACE_BOT), (RECESS, FACE_BOT)], *plat, M.dark, (1.9, 0.0)))
    for piece in D.refuge_conduits(st, "refuge_conduit", plat, RECESS, (0.05, 0.30), M.dark, M.dark):  # in the refuge shadow, as the film shows it
        both(piece)
    both(K.sweep(st, "refuge_wall", [(RECESS, FACE_BOT), (RECESS, FLOOR)], *plat, M.dark, CAB))
    # box sections between the bore and the platform, at both ends
    for tag, a, b in (("in", PORTAL_IN, PLAT_0), ("out", PLAT_1, PORTAL_OUT)):
        both(K.sweep(st, f"walk_{tag}", [(SIDE, WALK), (EDGE, WALK), (EDGE, FLOOR)], a, b, M.concrete, (0.5, 2.5), tile=(3.0, 3.0)))
        # the whole length: it once began past the stained wall, and left a hole above that wall
        both(K.sweep(st, f"side_ceiling_{tag}", [(BEAM_OUT, TRACK_CEIL), (SIDE, TRACK_CEIL)], a, b, M.concrete, CAB, tile=(3.0, 3.0)))
        if tag == "out":  # [FILM] the stained wall with lamp, conduits and vent, as the stopped train sees it
            both(K.sweep(st, "side_wall_out_film", [(SIDE, WALK), (SIDE, TRACK_CEIL)], a, END_WALL[1], M.end_wall, CAB,
                         tile=(END_WALL[1] - END_WALL[0], TRACK_CEIL - WALK), s_origin=END_WALL[0]))
            a = END_WALL[1]
        both(K.sweep(st, f"side_wall_{tag}", [(SIDE, WALK), (SIDE, TRACK_CEIL)], a, b, M.concrete, CAB, tile=(3.0, 3.0)))
    platform_ends(st, M)


def platform_ends(st: K.Station, M: SimpleNamespace) -> None:
    """At each end of the platform: two steps down to the walkway, and the closed end of the space under the edge."""
    both = lambda o: K.mirrored(st, o)
    for tag, s, sign in (("in", PLAT_0, -1), ("out", PLAT_1, 1)):  # [FILM] two steps between walkway and platform
        both(K.box(st, f"step1_{tag}", tuple(sorted((s, s + sign * 0.6))), (EDGE, SIDE), (WALK, WALK + 0.17), M.concrete, (3.0, 3.0)))
        both(K.box(st, f"step2_{tag}", tuple(sorted((s, s + sign * 0.3))), (EDGE, SIDE), (WALK + 0.17, PLAT), M.concrete, (3.0, 3.0)))
        # closes the space under the platform edge, which was open at its ends and showed the void past the walkway
        both(K.box(st, f"refuge_end_{tag}", tuple(sorted((s, s + sign * 0.05))), (EDGE + 0.01, SIDE), (FLOOR, WALK), M.dark))


def bore_section(r: float, steps: int = 36) -> list:
    """The kit's bore as an (l, u) polyline: walkway face and top, round the lining over the crown,
    and back along the floor (blender/build_tunnels.py skin_profile, without the rib teeth)."""
    a0 = math.asin((TK["WALK_TOP"] - BORE_U) / r)
    a1 = math.pi - math.asin((FLOOR - BORE_U) / r)
    arc = [(BORE_L + r * math.cos(a0 + (a1 - a0) * i / steps), BORE_U + r * math.sin(a0 + (a1 - a0) * i / steps)) for i in range(steps + 1)]
    return [(TK["WALK_EDGE"], FLOOR), (TK["WALK_EDGE"], TK["WALK_TOP"]), *arc, (TK["WALK_EDGE"] - 0.001, FLOOR)]


def bore_stub(st: K.Station, M: SimpleNamespace, s0: float, s1: float) -> None:
    """Steel-lined bore from the portal to where the tunnel kit takes over: the lining, a flange
    at every ring joint, the walkway handrail and one fluorescent, all to the kit's section.
    [SRC] 17 ft bore, 30 in rings (Rogers); centre, walkway and light angle from the kit [FILM]."""
    centre = (BORE_L, BORE_U)
    skin = K.sweep(st, "bore_lining", bore_section(BORE_R + TK["FLANGE"]), s0, s1, M.liner, centre, tile=(TK["RING"], 0.8))
    bm = bmesh.new()  # one ring joint: a flat annulus from the lining in to the flange tips, facing the cab
    bmesh.ops.create_cone(bm, cap_ends=False, segments=48, radius1=BORE_R + TK["FLANGE"] + 0.02, radius2=BORE_R, depth=0.0)
    for v in bm.verts:
        v.co = (0.0, BORE_L + v.co.x, BORE_U + v.co.y)
    buried = [f for f in bm.faces if f.calc_center_median().z < FLOOR or (f.calc_center_median().y > TK["WALK_EDGE"] and f.calc_center_median().z < TK["WALK_TOP"])]
    bmesh.ops.delete(bm, geom=buried, context="FACES")
    bmesh.ops.translate(bm, verts=bm.verts, vec=(st.x(s0) + TK["RING"] / 2, 0, 0))
    K.uv_box(bm, (0.5, 0.5))
    bm.normal_update()
    if next(iter(bm.faces)).normal.x > 0:
        bmesh.ops.reverse_faces(bm, faces=bm.faces)
    fins = K.array(K.mesh_object(st, "bore_flanges", bm, [M.flange]), int((s1 - s0) / TK["RING"]), TK["RING"])
    rail_u = TK["WALK_TOP"] + 1.0
    rail_l = BORE_L + math.sqrt(BORE_R ** 2 - (rail_u - BORE_U) ** 2) - 0.10
    K.pipe(st, "bore_handrail", [(st.x(s0), rail_l, rail_u), (st.x(s1), rail_l, rail_u)], 0.022, M.grey)
    a = TK["LIGHT_ANGLE"]
    ll, lu = BORE_L + (BORE_R - 0.12) * math.cos(a), BORE_U + (BORE_R - 0.12) * math.sin(a)
    if s1 - s0 < 6.2:  # a stub too short for its own fluorescent (the kit's lights take over)
        return skin, fins
    lamp = K.box(st, "bore_light", (s0 + 5.0, s0 + 6.2), (ll - 0.05, ll + 0.05), (lu - 0.05, lu + 0.05), M.cool, crisp=True)
    lamp.data.transform(Matrix.Translation((0, ll, lu)) @ Matrix.Rotation(a - math.pi / 2, 4, "X") @ Matrix.Translation((0, -ll, -lu)))
    return skin, fins


def portals(st: K.Station, M: SimpleNamespace) -> None:
    """Headwalls with the bore cut through by a Boolean; past the far one a stub of bore up to the
    tunnel kit. The near portal is where the kit's bore ends, so it needs no stub."""
    for tag, wall_s in (("in", PORTAL_IN), ("out", PORTAL_OUT)):
        head = K.box(st, f"headwall_{tag}", (wall_s - 0.2, wall_s + 0.2), (WALL - 0.6, SIDE + 0.6), (FLOOR, TRACK_CEIL + 0.3), M.concrete, (3.0, 3.0))
        cutter = K.cylinder(st, f"cutter_{tag}", wall_s, BORE_L, (-1.0, 1.0), BORE_R + TK["FLANGE"], M.concrete, 48, caps=True)
        cutter.data.transform(Matrix.Translation((st.x(wall_s), BORE_L, BORE_U)) @ Matrix.Rotation(math.pi / 2, 4, "Y") @ Matrix.Translation((-st.x(wall_s), -BORE_L, 0.0)))
        cutter["helper"] = 1
        cutter.display_type = "WIRE"
        cut = head.modifiers.new("bore opening", "BOOLEAN")
        cut.operation, cut.object = "DIFFERENCE", cutter
        K.mirrored(st, head)  # the other trackway's portal, mirrored after the cut
        # the bore opening is wider than the box behind it: a plate on the headwall's station face round the
        # box's own section, so the opening's sides beyond the box walls show wall, not the void (hole sweep)
        x = wall_s + (0.21 if tag == "in" else -0.23)
        for k, (l, u) in enumerate((((WALL - 0.6, WALL), (FLOOR, TRACK_CEIL + 0.3)), ((SIDE, SIDE + 0.6), (FLOOR, TRACK_CEIL + 0.3)),
                                    ((WALL, SIDE), (TRACK_CEIL, TRACK_CEIL + 0.3)))):
            K.mirrored(st, K.box(st, f"headwall_{tag}_back_{k}", (x, x + 0.02), l, u, M.concrete))
    ours = set(st.coll.objects)
    bore_stub(st, M, PORTAL_OUT, KIT_BORE)
    for o in set(st.coll.objects) - ours:  # on the far track too, or a southbound cab looks out past its tunnel
        K.mirrored(st, o)


def platform(st: K.Station, M: SimpleNamespace) -> None:
    both = lambda o: K.mirrored(st, o)
    inner = EDGE + TACTILE
    both(K.sweep(st, "floor", [(CENTRE, PLAT), (inner, PLAT)], PLAT_0, PLAT_1, M.floor, HALL, tile=(FLOOR_TILE, FLOOR_TILE)))
    for tag, a, b in (("in", PLAT_0, YELLOW_0), ("out", YELLOW_1, PLAT_1)):  # [FILM] dark tiles at both ends of the strip
        both(K.sweep(st, f"tactile_end_{tag}", [(inner, PLAT), (EDGE, PLAT)], a, b, M.black_tile, HALL, tile=(DOOR_TILE, TACTILE), s_origin=a))
    # Door tiles and decals where a stopped Fleet of the Future train's doors open (station_details.boarding_marks),
    # not on the 35 ft grid the film and the older photos show: that grid was laid out for the legacy two-door cars.
    # The film's green boarding marks sat beside legacy door tiles; BART's 2025 waiting zones sit at a Fleet of the Future door
    # tile 36.7 m from the stopping end, on both tracks (2025 Cab Cam stills, matched by perspective).
    D.both_faces(st, (YELLOW_0, YELLOW_1), D.island_middle("Montgomery"), CENTRE, lambda tag, s: (  # the far face's own stop
        D.boarding_marks(st, f"tactile{tag}", "Montgomery", s, DOOR_TILE, inner, EDGE, PLAT, M.yellow, M.black_tile, HALL, base_tone=0.03)
        + D.waiting_zones(st, f"waiting{tag}", D.stop_point("Montgomery") - WAIT_DOOR, inner, PLAT, M.wait_zone)))
    # ceiling: edge beam with its light channel, coffers rising to the column line, ribs on every module
    # the ceiling runs on past the platform's end to the end room's face, or a slot of black opens over it
    both(K.sweep(st, "edge_beam_face", [(BEAM_OUT, TRACK_CEIL), (BEAM_OUT, SOFFIT)], PLAT_0, END_ROOM[0], M.trim, CAB))
    both(K.sweep(st, "edge_beam_soffit", [(BEAM_OUT, SOFFIT), (BEAM_IN, SOFFIT)], PLAT_0, END_ROOM[0], M.white, HALL))
    both(K.sweep(st, "coffer_ceiling", [(BEAM_IN, SOFFIT), (RISE_L, CEIL_HI), (CENTRE, CEIL_HI)], PLAT_0, END_ROOM[0], M.white, HALL))
    first, count = COL_0 - 2 * MODULE, 59
    rib = K.prism(st, "ribs", [(BEAM_IN, SOFFIT), (CENTRE, SOFFIT), (CENTRE, CEIL_HI), (RISE_L, CEIL_HI)], (first - 0.35, first + 0.35), M.white)
    both(K.array(rib, count, MODULE))
    col = K.cylinder(st, "columns", COL_0, COL_L, (PLAT, SOFFIT), COL_R, M.steel)
    round_sides(col)
    both(K.array(col, 19, BAY))
    for k in range(5):  # [CABCAM] red_south f0448, the 2025 southbound stop: purple advert wraps on the southern columns of both rows
        for row, l in (("in", COL_L), ("out", 2 * CENTRE - COL_L)):  # built twice, not mirrored: the letters must read the right way
            wrap = K.cylinder(st, f"column_wrap_{row}_{k}", COL_0 + k * BAY, l, (PLAT + 0.10, SOFFIT), COL_R + 0.01, M.lilac)
            round_sides(wrap)
            for corner in wrap.data.uv_layers["UVMap"].data:
                corner.uv = Wrap.uv(*corner.uv, k)
    # [PHOTO 2017, 2019] the polished steel runs to the floor: the base collar is steel, not a dark ring
    base = K.cylinder(st, "column_bases", COL_0, COL_L, (PLAT, PLAT + 0.10), COL_R + 0.03, M.steel, caps=True)
    round_sides(base)
    both(K.array(base, 19, BAY))
    # hall end walls
    K.box(st, "hall_wall_in", (PLAT_0 - 0.3, PLAT_0), (SIDE, 2 * CENTRE - SIDE), (WALK, CEIL_HI), M.end_panel, (0.2, 0.2))
    both(K.box(st, "end_room", (END_ROOM[0], PORTAL_OUT), (SIDE, END_ROOM[1]), (WALK, CEIL_HI), M.end_panel, (0.2, 0.2), drop="y-"))  # its track side is side_wall_out
    for tag, u in (("base", (PLAT, PLAT + 0.12)), ("band", (3.95, SOFFIT))):  # [FILM 44650] the same dark lines as on the banks' walls
        both(K.box(st, f"end_room_{tag}", (END_ROOM[0] - 0.015, END_ROOM[0]), (SIDE, END_ROOM[1]), u, M.trim, drop="x+"))
    K.box(st, "end_recess_floor", (PLAT_1, END_ROOM[0] + 3.4), (END_ROOM[1], 2 * CENTRE - END_ROOM[1]), (PLAT - 0.2, PLAT), M.floor, (FLOOR_TILE, FLOOR_TILE))
    for tag, a, b in (("in", PLAT_0 - 0.3, PLAT_0), ("out", END_ROOM[0], END_ROOM[0] + 0.1)):  # close the hall above the trackway ends
        both(K.box(st, f"hall_gable_{tag}", (a, b), (BEAM_OUT, SIDE), (SOFFIT, CEIL_HI), M.white))


def lights(st: K.Station, M: SimpleNamespace) -> None:
    """Pendants in every coffer and tubes along the edge beam; all light themselves in the glb."""
    both = lambda o: K.mirrored(st, o)
    first = COL_0 - 1.5 * MODULE
    shade = K.lathe(st, "pendant_shades", [(0.09, 0.20), (0.17, 0.14), (0.23, 0.04), (0.25, -0.10), (0.0, -0.10)], first, 4.10, PENDANT_U, M.lamp, crisp=True)
    both(K.array(shade, 58, MODULE))
    cap = K.lathe(st, "pendant_caps", [(0.0, 0.31), (0.07, 0.31), (0.09, 0.20)], first, 4.10, PENDANT_U, M.trim)
    both(K.array(cap, 58, MODULE))
    both(K.array(K.cylinder(st, "pendant_stems", first, 4.10, (PENDANT_U + 0.30, 4.80), 0.012, M.trim, 6), 58, MODULE))
    tube = K.box(st, "edge_tubes", (first - 0.6, first + 0.6), (BEAM_OUT - 0.07, BEAM_OUT - 0.01), (SOFFIT + 0.03, SOFFIT + 0.09), M.tube, crisp=True)
    both(K.array(tube, 58, MODULE))
    # [CABCAM 2025 red f0418, red_south f0447] they stand in lit runs of about 4 to 8 m with dark gaps: two of every three are joined
    joined = K.box(st, "edge_tube_runs", (first + 0.6, first + MODULE - 0.6), (BEAM_OUT - 0.07, BEAM_OUT - 0.01), (SOFFIT + 0.03, SOFFIT + 0.09), M.tube, crisp=True, drop="x- x+")
    both(K.array(joined, 19, 3 * MODULE))
    for k in range(28):  # [GUESS] spacing; none where one would hang in front of a red screen
        s = COL_0 + MODULE * (1 + 2 * k)
        if min(abs(s - board) for board in RED_SCREENS) > 1.0:
            both(K.cylinder(st, f"speaker_{k}", s, 3.2, (SOFFIT - 0.22, SOFFIT), 0.11, M.trim, 12, caps=True))
    for tag, s in (("in", PORTAL_IN + 9.0), ("out", PLAT_1 + 3.7)):  # [FILM] bare fluorescents on the box-section walls
        both(K.box(st, f"box_tube_{tag}", (s - 0.6, s + 0.6), (SIDE - 0.10, SIDE - 0.04), (3.05, 3.11), M.cool, crisp=True))
        both(K.box(st, f"box_tube_body_{tag}", (s - 0.65, s + 0.65), (SIDE - 0.04, SIDE), (3.0, 3.16), M.grey))


def wall_fittings(st: K.Station, M: SimpleNamespace) -> None:
    """Right wall as the film shows it: advert pairs, three screens, plaques, raised name. The film's red signs
    are gone from the 2025 Cab Cam's wall (f0419)."""
    face = WALL + 0.085
    for n in range(16):
        a = AD_0 + n * AD_PITCH
        if n in AD_SCREENS:
            # [CABCAM] the screens hang on the bare wall in a dark frame (f0416 to f0419); the white box once
            # modelled round them filled the cab's right-hand view at the stop
            K.box(st, f"screen_frame_{n:02d}", (a + 0.15, a + 2.4), (WALL + 0.06, WALL + 0.09), (1.1, 3.4), M.trim)
            K.picture(st, f"screen_{n:02d}", (st.x(a + 2.35), WALL + 0.095, 2.95), (-2.15, 0, 0), (0, 0, -1.10), M.ads, uv=ad_uv(n))
            continue
        K.box(st, f"ad_frame_{n:02d}", (a - 0.2, a + 3.35), (WALL, WALL + 0.08), (1.28, 2.88), M.trim)
        K.picture(st, f"ad_{n:02d}", (st.x(a + 3.15), face, 2.72), (-3.15, 0, 0), (0, 0, -1.27), M.ads, uv=ad_uv(n))
    # [CABCAM] 2025, 186.7 s and the southbound stop, 432.8 s: the plates on both walls; [ASSUMED] at the same s
    MS.wall_plates(st, M, KEY, [PLAQUE_0 + i * PLAQUE_PITCH + 1.0 for i in range(9)], (WALL, 2 * CENTRE - WALL), 2.40)
    # [FILM] wording and spacing, read at 0:30:59.6; [PHOTO] October 2017: between the two pipes
    MS.band_names(st, M, KEY, [MS.between(LETTER_0 + i * LETTER_PITCH, PLAT_0 + PANEL_W, 2 * PANEL_W) for i in range(10)], WALL + 0.05, 3.775)  # the band stands 5 cm proud of the wall
    # [FILM] blue tunnel marker on the headwall right of the bore mouth; its wording is too small to read
    K.box(st, "marker_sign", (PORTAL_OUT - 0.25, PORTAL_OUT - 0.21), (WALL - 0.30, WALL + 0.10), (1.5, 2.0), M.blue, crisp=True)  # kept 1.75 m or more from the track centre, clear of the car


def under_ceiling(s: float, l: float) -> float:
    """The ceiling's underside over a hanging board's stem at (s, l), as at Powell: a rib's soffit where the stem's plate is
    under a rib (platform(): 0.70 m wide, one every MODULE), else the coffer, which rises from BEAM_IN to RISE_L and is flat
    to the middle. The stems at the banks' closed ends stood up through a rib."""
    import way_boards as W
    first = COL_0 - 2 * MODULE
    if abs(s - (first + round((s - first) / MODULE) * MODULE)) < 0.35 + W.ROD_PLATE:
        return SOFFIT
    across = min(l, 2 * CENTRE - l) - W.ROD_PLATE  # the plate's lower edge on the slope
    return SOFFIT + (CEIL_HI - SOFFIT) * min(1.0, max(0.0, (across - BEAM_IN) / (RISE_L - BEAM_IN)))


def platform_fittings(st: K.Station, M: SimpleNamespace) -> None:
    # platform end: gate, end room door and phone, louvres on the wall beyond [FILM]
    for tag, s, sign in (("in", PLAT_0, 1), ("out", PLAT_1, -1)):
        x = st.x(s + sign * 0.05)
        K.mirrored(st, K.pipe(st, f"gate_{tag}", [(x, EDGE + 0.05, PLAT), (x, EDGE + 0.05, PLAT + 1.1), (x, SIDE - 0.05, PLAT + 1.1), (x, SIDE - 0.05, PLAT),
                                                  (x, SIDE - 0.05, PLAT + 0.55), (x, EDGE + 0.05, PLAT + 0.55)], 0.025, M.paint))
        # the plate is grey metal and only its face toward the platform is the lit white sign; seen from the track past the end, it is no blank light
        K.mirrored(st, K.box(st, f"gate_plate_{tag}", (s + sign * 0.05 - 0.01, s + sign * 0.05 + 0.01), (EDGE + 0.2, SIDE - 0.2), (PLAT + 0.6, PLAT + 1.05), M.grey))
        face = s + sign * 0.06
        K.mirrored(st, K.box(st, f"gate_sign_{tag}", (min(face, face + sign * 0.002), max(face, face + sign * 0.002)), (EDGE + 0.2, SIDE - 0.2), (PLAT + 0.6, PLAT + 1.05), M.sign_white, crisp=True))
    for j, (line, h) in enumerate((("DANGER", 0.10), ("ELECTRIC 3RD RAIL", 0.05), ("DO NOT ENTER", 0.05))):  # worded as the Embarcadero gate (docs/footage-map.md)
        for k, (s, side) in enumerate(((PLAT_1 - 0.065, -1), (PLAT_0 + 0.065, 1))):  # read from the platform, at both ends and both tracks
            for l in ((EDGE + SIDE) / 2, 2 * CENTRE - (EDGE + SIDE) / 2):
                t = K.text(st, f"gate_sign_text{j}_{k}_{l:.0f}", line, h, M.red, font=SAFETY_FONT, crisp=True)
                t.location, t.rotation_euler = (st.x(s), l, PLAT + 0.90 - j * 0.11), (math.pi / 2, 0, side * math.pi / 2)
    Doors.door(st, M, "end_room_door", (END_ROOM[0], 4.1, PLAT), -1, M.paint, Doors.PLAIN, across=True, wide=0.95)
    K.box(st, "end_room_phone", (END_ROOM[0] - 0.12, END_ROOM[0]), (5.0, 5.45), (PLAT + 1.2, PLAT + 1.85), M.grey)
    for tag, a, b, u in (("gate", PLAT_1 + 0.3, PLAT_1 + 1.8, (WALK + 0.2, 4.2)), ("in", PORTAL_IN + 3.0, PORTAL_IN + 8.0, (1.4, 3.3))):
        K.mirrored(st, K.box(st, f"louvre_{tag}_back", (a, b), (SIDE - 0.02, SIDE), u, M.dark))
        slat = K.box(st, f"louvre_{tag}_slats", (a, b), (SIDE - 0.09, SIDE - 0.02), (u[0], u[0] + 0.012), M.grey)
        slat.data.transform(Matrix.Translation((0, SIDE, u[0])) @ Matrix.Rotation(math.radians(-35), 4, "X") @ Matrix.Translation((0, -SIDE, -u[0])))
        K.mirrored(st, K.array(slat, int((u[1] - u[0]) / 0.1), 0.1, axis=2))
    # the vent, conduits and lamp on the wall beyond the gate are drawn in its texture
    K.mirrored(st, K.box(st, "duct", (PLAT_1 - 7.1, PLAT_1 - 5.5), (2.0, 2.95), (3.35, SOFFIT), M.duct))  # [FILM] dark duct boxes under both edge soffits (44600)
    dome = K.lathe(st, "cctv", [(0.0, -0.13), (0.07, -0.10), (0.09, 0.0), (0.06, 0.0)], COL_0 + 2 * BAY - 0.5, 3.4, SOFFIT, M.trim, 10)
    K.array(dome, 9, 2 * BAY)  # [FILM] dome cameras under the ribs; one every two bays is a [GUESS]


def bake_lights(st: K.Station) -> None:
    """Real lights at the fixtures for the Cycles bake only; never exported."""
    lamp = lambda name, kind, loc, power, colour, **kw: K.bake_lamp(st, name, kind, loc, power, colour, **kw)  # noqa: E731
    warm = (1.0, 0.95, 0.88)  # [CABCAM] 2025: the pendants light the cream ceiling near white, not orange
    for k in range(58):
        x = st.x(COL_0 + (k - 1.5) * MODULE)
        for side, l in enumerate((4.10, 2 * CENTRE - 4.10)):
            # the pendant shades send their light down, so a spot (pointing down) rather than a point
            lamp(f"L_pendant_{k}_{side}", "SPOT", (x, l, PENDANT_U - 0.18), 300.0, warm, shadow_soft_size=0.2, spot_size=math.radians(150), spot_blend=0.6)
        for side, l in enumerate((BEAM_OUT - 0.12, 2 * CENTRE - BEAM_OUT + 0.12)):
            # [PHOTO] the fluorescent line along the edge beam lights the trackway wall brightly
            lamp(f"L_tube_{k}_{side}", "POINT", (x, l, SOFFIT + 0.02), 260.0, (1.0, 0.95, 0.85), shadow_soft_size=0.3)
        if any(a - 0.5 < COL_0 + (k - 1.5) * MODULE < b + 0.5 for (a, b), _, _ in MC.openings(CLIMBS)):
            continue  # the shaft over the bank has its own lamps
        lamp(f"L_centre_{k}", "POINT", (x, CENTRE, 4.5), 40.0, warm, shadow_soft_size=0.3)  # [GUESS] the middle of the hall is lit too; 120 W lit the ceiling 4x brighter than the 2025 Cab Cam shows
    for tag, s in (("in", PORTAL_IN + 9.0), ("out", PLAT_1 + 3.7)):
        for side, l in enumerate((SIDE - 0.25, 2 * CENTRE - SIDE + 0.25)):
            lamp(f"L_box_{tag}_{side}", "POINT", (st.x(s), l, 3.0), 60.0, (0.85, 1.0, 0.7), shadow_soft_size=0.3)
    for n in range(16):  # the backlit adverts and screens spill a little light
        lamp(f"L_ad_{n}", "POINT", (st.x(AD_0 + n * AD_PITCH + 1.6), WALL + 0.5, 2.1), 14.0, (1.0, 0.85, 0.3) if n not in AD_SCREENS else (0.5, 0.7, 1.0), shadow_soft_size=0.8)


# ================================================================ stages

def build() -> K.Station:
    """Model the station and place its bake lamps."""
    K.reset_datablocks(KEY, TITLE)
    st = K.Station(KEY, TITLE, S_BEGIN, S_END)
    st.mirror.location = (0.0, CENTRE, 0.0)
    M = materials()
    trackway(st, M)
    portals(st, M)
    platform(st, M)
    lights(st, M)
    log(f"ceiling opened for the climbs: {C.cut_openings(st, MC.openings(CLIMBS))} objects cut")
    wall_fittings(st, M)
    platform_fittings(st, M)
    N.build(st, M, CLIMBS, FONT, map_uv(), (END_ROOM[1], 2 * CENTRE - END_ROOM[1]), ceiling=under_ceiling)
    bake_lights(st)
    cam = K.cab_camera(st, CAM)
    K.cab_at(st, cam, 9700.0)
    log(f"modelled {len(st.coll.objects)} objects")
    return st


BAKE_GAIN = 1.0  # multiplies the bake before it is written. 1.25 was tuned by eye against the film; in the sim, through the film grade, the wall then read 216 against 165 needed to match the 2025 Cab Cam stopped frame
EMIT = 1.0  # emission strength the lightmap is played back at (above 1 the glb carries KHR_materials_emissive_strength)
BAKE_SIZE, BAKE_SAMPLES, BAKE_BLUR = 2048, 64, 2  # the station lighting standard. light_only: the tiles come from their own textures


def texel_share(st: K.Station):
    """Lightmap texels per square metre: the shafts over the ceiling are seen from afar, so a quarter."""
    return lambda c: 0.25 if c.z - float(st.rail_drop(c.x)) > CEIL_HI + 0.1 else 1.0


def export(chunks: list, out: Path = GLB) -> dict:
    res = K.export_glb(chunks, out, D.JPEG_QUALITY)
    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST.write_text(json.dumps({"url": "sf/stations/montgomery.glb", "kind": "station", "name": "Montgomery St",
                                    "s0": S_BEGIN, "s1": S_END}, indent=1) + "\n")
    assert res["triangles"] < 300_000 and res["mb"] < 40, res
    log(f"wrote {out}: {json.dumps(res)}")
    return res


SHOT_FRAMES = [44154, 44230, 44310, 44390, 44470, 44550, 44620, 44700, 44760]


def shots(st: K.Station) -> None:
    """The film's camera at nine moments of the approach and the dwell, beside the film."""
    pairs = K.film_shots(st, CAM, film_timing(), SHOT_FRAMES + [FILM_DWELL], FILM_STOP, SHOTS)
    (SHOTS / "pairs.json").write_text(json.dumps([[str(a), str(b), c] for a, b, c in pairs]))


def sheet() -> None:
    """Film beside render, one row per moment. Needs Pillow, so it usually runs in system Python."""
    pairs = [(Path(a), Path(b), c) for a, b, c in json.loads((SHOTS / "pairs.json").read_text())]
    K.side_by_side(pairs[:5], SHOTS / "montgomery_compare_a.jpg")
    K.side_by_side(pairs[5:], SHOTS / "montgomery_compare_b.jpg")
    K.side_by_side(pairs, SHOTS / "montgomery_compare.jpg", width=480)
    log("sheets in", SHOTS)


def main() -> None:
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    stages = {a for a in args if not a.startswith("--") and not a.endswith(".glb")} or {"all"}
    out = Path(next((a for a in args if a.endswith(".glb")), GLB))  # a path writes the model there instead, to look at before it goes in
    want = lambda s: s in stages or "all" in stages
    if "sheet" in stages:  # system Python with Pillow
        sheet()
    if bpy is None or not ({"model", "export", "shots", "save", "all"} & stages):
        return
    bpy.ops.wm.read_factory_settings(use_empty=True)
    K.reference_track(("track_s09500", "track_s09750", "tunnel_s09500", "tunnel_s09750"))
    st = build()
    chunks = K.bake_chunks(st, CHUNKS, BAKE, bake="--no-bake" not in sys.argv, weight=texel_share(st),
                           gain=BAKE_GAIN, emit=EMIT, size=BAKE_SIZE, samples=BAKE_SAMPLES, blur=BAKE_BLUR,
                           bend=True, light_only=True, merge=True, min_used=0.2)
    if want("export"):
        export(chunks, out)
    if want("shots"):
        shots(st)
    if want("save"):
        K.save_blend(st, DATA / "montgomery.blend")


if __name__ == "__main__":
    main()
