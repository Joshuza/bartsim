"""Embarcadero station, as seen from the cab of an East Bay-bound train, built in Blender.

What it makes: the platform level from where the tunnel kit's box ends (20 m before the platform)
to where its bore starts again (20 m past it): the box with the red-painted room on the approach,
the trackway with William Mitchell's circle reliefs on the wall, the island platform with its
escalators and round benches, the far trackway's wall across it, the granite end wall, and beyond the
stopping point the start of the Transbay Tube: big cast-iron rings, an orange headwall and the
bore. The lighting is baked in and the result is exported as assets/sf/stations/embarcadero.glb.
The method is the one written up for Montgomery St in docs/station-modelling.md. Embarcadero opened
in 1976, later than the other Market Street stations, and is finished differently: concrete
reliefs instead of panels, marble floor instead of brick, precast ribbed ceilings.

How to run it. Everything, headless (low priority; one Blender at a time):
  python3 blender/embarcadero_textures.py          # textures and photo credits (plain Python)
  nice -n 10 /Applications/Blender.app/Contents/MacOS/Blender --background \\
      --python blender/build_station_embarcadero.py -- all
  python3 blender/build_station_embarcadero.py sheet   # the film-beside-render comparison sheet
Stages: model, export, shots, save (or all); add --no-bake to skip the lighting bake, --gpu to bake on the GPU.
A path ending in .glb writes the model there instead, to look at before it replaces the one in assets/.

Where every number comes from is marked next to it:
  [FILM]   measured in the cab film (Tunnel Vision, frames 45830 to 47350): plane mosaics and
           slow or stopped frames, with blender/station_film.py. Camera as in station_film.py.
  [PHOTO]  openly licensed photos of the station, listed in data/stations/embarcadero/sources.csv.
  [SRC]    published: BART System Facts (70 ft cars, so door tiles 35 ft apart); ADA Standards
           705 (detectable warning 24 in wide); J. D. Rogers, Engineering Geology of the BART
           System, 1964-75 (17 ft bore, 30 in rings).
  [KIT]    the tunnel kit, blender/build_tunnels.py, so the box and the bore meet its pieces.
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
import embarcadero_climbs as CL  # noqa: E402
import embarcadero_reliefs as Reliefs  # noqa: E402
import market_signs as MS  # noqa: E402
import station_concourse as C  # noqa: E402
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

KEY, TITLE, NAME = "embarcadero", "Station: Embarcadero", "Embarcadero"
DATA = ROOT / "data" / "stations" / "embarcadero"
SURF = DATA / "tex_proc"  # proc_market_street.py: walls, floors and strips; TEX keeps the drawn signs and the posters
TEX, REF, SHOTS, BAKE, FRAMES = DATA / "tex", DATA / "ref", DATA / "shots", DATA / "bake", DATA / "frames_all"
GLB = ROOT / "assets" / "sf" / "stations" / "embarcadero.glb"
MANIFEST = ROOT / "assets" / "sf" / "models.d" / "station_embarcadero.json"
TIMING = DATA / "film_timing.json"
FONT = Path("/System/Library/Fonts/Supplemental/Arial Bold.ttf")  # nearest installed face to BART's Helvetica

CAM = F.FilmCamera(cx=944.0, cy=527.0)  # [FILM] vanishing point of the tactile strip edges, frames 46300 to 46520

# ---------------------------------------------------------------- timing and positions along the track (m)
FILM_FIRST, FILM_STOP, FILM_DWELL = 45830, 46662, 47000  # [FILM] first frame pulled, the stop, a sharp dwell frame
S_STOP = 10342.45  # film_alignment.json pins the stop here (the platform end of centerline.json)
# [FILM] black door tiles in a floor mosaic made with the alignment's timing: 19 of them (the first
# one, at the platform entry, is too blurred to find). They are 35 ft apart [SRC]; the alignment
# runs 1.9 % long here, so the timing is stretched to put them on the grid, keeping the stop.
DOOR_MARKS_ALIGN = [10142.58, 10153.72, 10164.70, 10175.60, 10186.42, 10197.30, 10208.27, 10219.15, 10229.97, 10240.90,
                    10251.95, 10263.10, 10274.15, 10285.00, 10295.83, 10306.95, 10317.20, 10327.53, 10338.33]
DOOR_PITCH = 35 * FT
DOOR_0 = 10135.72  # first door tile centre after retiming (the one before the first mark); 20 tiles in all
DOOR_TILE = 1.05  # [FILM] length of a dark tile along the edge
MODULE = DOOR_PITCH / 3  # [FILM] ceiling beams every 3.56 m (autocorrelation of the ceiling mosaics)
TK = K.tunnel_kit()
S_BEGIN, S_END = K.station_gap("Embarcadero", TK["STATION_BOX_M"])  # [KIT] 10108.9 to 10362.45
PLAT_0, PLAT_1 = 10133.5, 10339.9  # [FILM] platform floor ends: floor mosaics, and frame 46520 for the end wall
YELLOW_0, YELLOW_1 = 10133.52, 10339.8  # [FILM] the north end; the south end runs to the platform end so that the train's last door has its tile
RELIEF_0, RELIEF_1 = 10125.8, 10342.0  # [FILM] the white relief wall, wall mosaic; dark box concrete either side
PILASTERS = ((10109.5, 10110.6), (10123.8, 10125.7))  # [FILM] dark piers on the approach's right wall
RED_ROOM = (10110.0, PLAT_0)  # [FILM] red-painted room left of the approach, frames 46060 to 46086
RING_0, RING_1 = 10344.0, 10348.8  # [FILM] big cast-iron rings at the start of the tube, frames 46600 and 47000
TUBE_HEAD = 10352.5  # [FILM] orange headwall around the 17 ft bore: its mouth is 10 m ahead of the stopped cab
CHUNKS = [S_BEGIN, 10140.0, 10170.0, 10200.0, 10230.0, 10260.0, 10290.0, 10320.0, S_END]  # 2048 px lightmap each (the station lighting standard)

# ---------------------------------------------------------------- cross-section (l left, u up, m)
WALL = -1.79  # [FILM] relief wall face: plane_ratio of wall mosaics at 7 and 14 m
FLOOR = -0.43  # [KIT] 1 cm under the track model's slab top
BASE_TOP, RELIEF_TOP = 0.60, 4.10  # [FILM] the reliefs run from a dark base to the ceiling; [PHOTO] circles fill that height
CONDUITS = (3.65, 3.92)  # [FILM] wall mosaic; [PHOTO] two conduits along the top of the wall
TROUGH = (WALL + 0.30, 0.25)  # [PHOTO] cable trough along the foot of the wall: its face and top; [FILM] light band at 0.2
RIB_SOFFIT, SLAB = 4.20, 4.62  # [FILM] precast ribs over the track (plane_ratio 4.2); slab depth a [GUESS]
EDGE, PLAT = 1.69, 1.09  # [FILM] top from the tactile strip edges in five frames, 24 in apart [SRC] (edge 1.645); edge 1.69 m from the track centre at every station: the Fleet of the Future is 126 in (3.20 m) wide at the carbody (bart.gov System Facts) and its open doors reach 1.64 m; 49 CFR 38.53(d)(1) allows at most 3 in between door and platform
TACTILE, GRILLE = 24 * IN, 0.08  # [SRC]; [PHOTO] a black grille band between the strip and the marble
FACE_BOT, RECESS = 0.75, 2.30  # [GUESS] edge face depth and refuge under the platform, as Montgomery
CENTRE = 5.65  # [FILM] halfway between the platform edges: the far tactile strip in frame 46110 (+- 0.4 m)
SLAB_SEAM = 1.30  # where the slab over the track meets the platform's; the channel hides it from below
# [CABCAM 2025] the folded steel channel under the beams near each platform edge; its l, u outline.
# Angles about the vanishing point in the 2025 Cab Cam and Commons photos 2016 to 2020 put its island side at l 1.45 +- 0.07, at the beams' soffit
CHANNEL = ((1.20, 3.95), (1.26, 3.84), (1.38, 3.84), (1.46, 3.95))
# [CABCAM, PHOTO] one round lamp a beam bay beside the channel, just before the next deep beam as the train sees it: l, u of the lit face, radius, metres before the beam
LAMP_L, LAMP_U, LAMP_R, LAMP_BEFORE = 1.94, 4.18, 0.19, 0.60
ISLAND_SOFFIT = 3.95  # [FILM] the deep transverse beams, frames 46320 and 46440; they cross the tracks to the walls [CABCAM, PHOTO]
BEAM_0 = DOOR_0 - MODULE / 2  # [GUESS] the first deep beam; phase: beams between the doors
BEAMS = int((PLAT_1 - BEAM_0) / MODULE) + 1
WALK = TK["WALK_TOP"]  # [KIT] walkway on the approach and into the tube
SIDE = TK["BOX_LEFT"]  # [KIT] the approach box's left wall, 2.75, which the red room's face continues
APPROACH_TOP = TK["BOX_TOP"]  # [KIT]
RING_C, RING_R, RING_IN = (0.70, 1.90), 3.05, 2.75  # [FILM] the big rings' centre, lining and flange tips: their inner edges in frame 47000.
# The film put the centre 1.0 m left of the track, where the flange tips touched the car's lower right side; at 0.7 m they
# clear the Fleet of the Future outline by at least 0.14 m (outline from sim/scripts/clearance.mjs), within what one frame can tell.
RING_PITCH = 0.60  # [FILM] pockets about 0.6 m along the track in frame 47000
CHAMBER = (-5.0, 4.0, 5.2)  # [FILM] the orange headwall reaches l -5 to 4 and 5.2 m up at the bore mouth's distance
RELIEF_TILE = (Reliefs.PERIOD, RELIEF_TOP - BASE_TOP)  # one repeat of the circles (embarcadero_reliefs.py)
GRANITE_TILE = (1.07, 1.50)  # the size on the wall of the granite drawn by proc_market_street.py
FLOOR_TILE = 5 * FT  # [PHOTO] marble squares, about 1.6 times the camera height across in the April 2016 photo; 5 ft a [GUESS] fit
FLOOR_RING = (10261.5, 1.167)  # [PHOTO] a circle set in the open floor as a thin dark joint: s +- 2 m and radius, read from the bench beyond it
FLOOR_REPEAT = 2 * FLOOR_TILE  # the floor picture holds 2 x 2 slabs, each veined its own way (proc_market_street.marble_slabs)
# [FILM] advert frames on the right wall, each of six backlit posters (the last of two), wall mosaic
AD_FRAMES = ((10207.1, 6), (10228.44, 6), (10249.77, 6), (10271.11, 6), (10295.9, 2))
POSTER_W, AD_U = 1.783, (1.72, 3.03)  # [FILM] poster width and height band; frame 0.15 m round
NAME_SIGNS = (10138.2, 10160.7, 10174.1, 10185.1, 10194.2, 10204.2, 10223.0, 10244.4, 10266.5, 10285.5, 10303.0)  # [FILM]
# (no sign at 10322: Cab Cam frames 46443 to 46520, camera s 10314 to 10331, show the wall bare to the platform end)
BENCHES = (10151.0, 10222.0, 10248.0, 10319.0)  # [FILM] round marble benches on the centre line (floor points in 46110, 46230, 46420)
BENCH_R, BENCH_HIGH, BENCH_SLABS, BENCH_JOINT = 1.50, 0.46, 7, 0.008
BENCH_TILE = 3.2  # one marble picture covers a bench, so no vein repeats on it
# the escalators, stairs and the lift are in embarcadero_climbs.py
LED_SIGNS = (10172.0, 10250.0, 10297.0)  # [FILM] red arrival signs in the ceiling mosaic, +- 2 m
DEST_SIGNS = (10178.5, 10270.0)  # [FILM] black destination signs, frames 46180 and 46350
EXIT_SIGNS = (10255.0, 10318.0)  # [FILM] green signs, +- 2 m
# [FILM, PHOTO] and one over the foot of every climb: s, then l from and to
CLIMB_SIGNS = tuple((foot - d * 0.8, CL.lanes(d)[1]) for _, foot, d in CL.BANKS) + (
    (CL.END_FOOT - 0.8, CL.END_L1), (CL.turned(CL.END_FOOT) + 0.8, CL.turned_l(CL.END_L1)))
SIGN_U = 3.62  # the middle of a hanging board
LIFT_SIGN = (10225.8, (4.9, 6.4))  # [FILM] "Elevator" over the gates in front of the lift
NAME_BOXES = (10312.5,)  # [FILM] hanging name lightbox, floor-projected in frame 46420, +- 2 m


def log(*a: object) -> None:
    print("[embarcadero]", *a, flush=True)


# ================================================================ timing

def film_timing() -> F.Film:
    """Per-frame camera arclength for the approach and platform, saved to film_timing.json: the
    alignment's timing, stretched so the door tiles land on the 35 ft grid, with the stop at S_STOP."""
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


# ================================================================ adverts (atlas made by embarcadero_textures.py)

ATLAS, SLOT_W, SLOT_H = 2048, 256, 192  # 8 columns x 10 rows of posters, 240 x 176 px each
POSTER_PX = (240, 176)


MAP_PX = (0, 1000, 736, 1000)  # the system map for the map cases, in the atlas's free lower part: x, y, width, height


def posters() -> list[tuple[float, float]]:
    """(s0, s1) of every poster on the right wall, in order."""
    return [(a + i * POSTER_W, a + (i + 1) * POSTER_W) for a, n in AD_FRAMES for i in range(n)]


def poster_uv(i: int) -> tuple[float, float, float, float]:
    x, y = (i % 8) * SLOT_W, (i // 8) * SLOT_H
    w, h = POSTER_PX
    return ((x + 0.5) / ATLAS, 1 - (y + h - 0.5) / ATLAS, (x + w - 0.5) / ATLAS, 1 - (y + 0.5) / ATLAS)


def map_uv() -> tuple[float, float, float, float]:
    x, y, w, h = MAP_PX
    return ((x + 0.5) / ATLAS, 1 - (y + h - 0.5) / ATLAS, (x + w - 0.5) / ATLAS, 1 - (y + 0.5) / ATLAS)


# ================================================================ materials

# Concrete-like surfaces, sRGB: each gets its own noise texture in this colour (embarcadero_textures.py),
# since a textured material takes its colour from the texture.
CONCRETES = {
    # [PHOTO] the dark precast ribs over the track (relief photo). This value and the three below were set in the game
    # against the photos and the Cab Cam f0437 in scene light.
    "ribs": (0.17, 0.16, 0.12),
    "beam": (0.47, 0.46, 0.43),  # [PHOTO] the light concrete edge beam (relief photo, lit side)
    "island": (0.42, 0.42, 0.405),  # [CABCAM] the ceiling's beams and slab, pale grey in the 2025 frames; darker in the 2016 to 2020 photos
    "box": (0.36, 0.35, 0.32),  # [FILM] the approach box and walkways, darker than the station
    "edge": (0.33, 0.32, 0.30),  # [CABCAM] grey concrete edge face, warm under the lamps (2025 stop, 194.7 s); the trackway reads near black in the photos
    "red": (0.45, 0.09, 0.08),  # [FILM] hue of the red-painted room; value a [GUESS]
    "iron": (0.20, 0.18, 0.16),  # [PHOTO] the tube's cast-iron rings (Transbay photo)
}

def materials() -> SimpleNamespace:
    """With a texture the colour comes from it. Plain colours are the values measured in the Commons
    photos (embarcadero_textures.photo_colours) unless tagged otherwise, given to Blender as they are,
    as Montgomery St does (K.material takes them unconverted; the textures are sRGB images)."""
    m = K.material
    concrete = lambda key: m(f"concrete_{key}", CONCRETES[key], 0.85, tex=TEX / f"concrete_{key}.png")
    return SimpleNamespace(
        relief=m("relief_wall", (0.69, 0.66, 0.64), 0.6, tex=SURF / "relief_wall.jpg"),  # drawn by embarcadero_reliefs.py, measured on the relief photo
        base=m("wall_base", (0.15, 0.15, 0.14), 0.8),  # [PHOTO] dark band under the reliefs
        rib=concrete("ribs"), beam=concrete("beam"), island=concrete("island"), box=concrete("box"),
        dark=m("dark_concrete", (0.07, 0.07, 0.065), 0.95),
        edge=concrete("edge"),
        trackbed=m("concrete_trackbed", (0.11, 0.11, 0.115), 0.9, tex=D.bed_picture(56)),  # [CABCAM] the subway's brown bed
        floor=m("floor_marble", (0.74, 0.71, 0.66), 0.06, tex=SURF / "floor.jpg", ior=1.6),  # [PHOTO] polished white marble squares with long lamp reflections
        yellow=m("tactile_yellow", (0.85, 0.72, 0.15), 0.5, tex=SURF / "tactile.jpg"),  # [PHOTO] (Montgomery's strip)
        black_tile=m("tactile_black", (0.25, 0.25, 0.25), 0.5, tex=SURF / "door_tile.jpg"),  # [PHOTO]
        grille=m("grille", (0.05, 0.05, 0.05), 0.7),  # [PHOTO]
        red_wall=concrete("red"),
        granite=m("end_granite", (0.42, 0.37, 0.37), 0.5, tex=SURF / "granite.jpg"),  # drawn by proc_market_street.py after the Transbay photo
        stair=m("stair_tread", (0.15, 0.145, 0.14), 0.8),  # [PHOTO] dark grey treads
        steel=m("stainless", (0.33, 0.335, 0.335), 0.32, 0.65),  # [PHOTO July 2020 and the elevator fare gate] lift, pen, gates and the escalators' sides: brushed, a mid grey; not metal it took the bake as white, fully metal it mirrored the sky yellow brown
        tile=m("white_panel", (0.86, 0.85, 0.82), 0.5),  # [FILM] white escalator enclosures
        marble=m("bench_marble", (0.74, 0.71, 0.66), 0.3, tex=SURF / "bench.jpg"),  # [PHOTO] white marble with grey veins
        trim=m("black_trim", (0.03, 0.03, 0.03), 0.5),
        grey=m("grey_metal", (0.33, 0.35, 0.38), 0.5),
        # The closed room under the north escalator is brushed steel that mirrors the darker platform (film 46392 to 46412); a plain
        # surface as pale as the lift's took the bake as white. Darker and partly metal, matched by eye to the film [GUESS]
        room_steel=m("room_steel", (0.34, 0.33, 0.31), 0.32, 0.6),  # [FILM emb_side.jpg] brushed steel, a warm mid grey; half this read as a black block
        room_door=m("room_door", (0.05, 0.05, 0.055), 0.5),
        paint=m("white_paint", (0.85, 0.85, 0.85), 0.5),
        steps=m("escalator_steps", (0.32, 0.32, 0.31), 0.5, tex=TEX / "slats.png"),
        glass=m("glass", (0.55, 0.62, 0.62), 0.1, alpha=0.2, double=True),  # [FILM] clear balustrades, slightly green
        iron=concrete("iron"),
        orange=m("orange_headwall", (0.62, 0.30, 0.12), 0.8, tex=SURF / "orange_wall.jpg"),  # [FILM] detail, [PHOTO] colour
        pipe=m("pipe_grey", (0.45, 0.45, 0.43), 0.5),  # [PHOTO] pipes over the tube mouth
        liner=m("bore_liner", (0.26, 0.26, 0.25), 0.8, tex=TEX / "liner.png"),
        flange=m("bore_flange", (0.55, 0.54, 0.50), 0.6),
        red=m("gate_red", (0.75, 0.05, 0.04), 0.5),
        housing=m("fitting_housing", (0.55, 0.56, 0.56), 0.5, 0.3),  # [PHOTO] painted steel fittings
        strut=m("strut_galvanised", (0.48, 0.48, 0.46), 0.6, 0.5),  # [PHOTO] hangers and clamps
        conduit=m("conduit_grey", (0.30, 0.30, 0.29), 0.6, 0.3),  # [FILM 46400] the dark conduit bundle over the track
        green=m("exit_green", (0.01, 0.30, 0.13), 0.5, emit=0.5),
        # the fittings at emissive 4, the bloom's input cap, so they glow (station lighting standard)
        tube=m("tube", (1.0, 0.95, 0.85), 0.5, emit=4.0),
        cool=m("tube_cool", (0.92, 1.0, 0.80), 0.5, emit=4.0),
        led=m("led_red", (1.0, 0.08, 0.03), 0.5, emit=2.0),
        sign_white=m("sign_white", (0.95, 0.95, 0.95), 0.6, emit=0.9),
        lightbox=m("lightbox", (0.90, 0.95, 1.0), 0.5, emit=1.0),
        ink=m("sign_ink", (0.02, 0.02, 0.02), 0.6),
        ads=m("adverts", (1, 1, 1), 0.3, tex=TEX / "ads.jpg", emit=0.5),  # [DRAWN] posters from station_posters_drawn.py; backlit posters
        danger=m("danger_sign", (1, 1, 1), 0.6, tex=TEX / "danger_sign.jpg"),  # [DRAWN] after the Transbay photo
        warning=m("warning_sign", (1, 1, 1), 0.6, tex=TEX / "warning_sign.jpg"),  # [DRAWN] after the Transbay photo
        notice=m("notice_988", (1, 1, 1), 0.6, tex=TEX / "notice_988.png"),  # [DRAWN] lettering as bars; [FILM] the 988 line
    )


# ================================================================ geometry

CAB, HALL = (0.5, 2.0), (CENTRE, 2.5)  # where the trackway and the platform hall are looked at from


def both(st: K.Station, obj: "bpy.types.Object") -> "bpy.types.Object":
    """The same piece on the far trackway, mirrored about the platform centre line."""
    return K.mirrored(st, obj)


def both_picture(st: K.Station, obj: "bpy.types.Object", uv: tuple[float, float, float, float] = (0.0, 0.0, 1.0, 1.0)) -> "bpy.types.Object":
    """Mirror a picture onto the far wall with its image flipped back, so its text does not read backwards."""
    mod = both(st, obj).modifiers[-1]
    # Blender mirrors u as 1 - u + offset, so the offset u0 + u1 - 1 flips the picture about its own middle (half of it showed one crop on every far poster)
    mod.use_mirror_u, mod.mirror_offset_u = True, uv[0] + uv[2] - 1.0
    return obj


def mirror_new(st: K.Station, before: set, skip: tuple[str, ...] = ()) -> None:
    """Mirror every mesh made since `before` onto the far trackway, except names containing a `skip` word."""
    for o in list(st.coll.objects):
        if o.name not in before and o.type == "MESH" and not any(w in o.name for w in skip):
            both(st, o)


def trackway(st: K.Station, M: SimpleNamespace) -> None:
    """Both trackways along the platform: relief wall, base, trough, conduits, slab, the
    steel channel and the space under the platform edge."""
    run = (RELIEF_0, RELIEF_1)
    both(st, K.sweep(st, "wall_base", [(WALL, FLOOR), (WALL, BASE_TOP)], *run, M.base, CAB))
    both(st, K.sweep(st, "wall_relief", [(WALL, BASE_TOP), (WALL, RELIEF_TOP)], *run, M.relief, CAB,
                     tile=RELIEF_TILE, s_origin=RELIEF_0))
    both(st, K.sweep(st, "wall_top", [(WALL, RELIEF_TOP), (WALL, SLAB)], RELIEF_0, RING_0, M.base, CAB))
    both(st, K.sweep(st, "trough", [(TROUGH[0], FLOOR), (TROUGH[0], TROUGH[1]), (WALL, TROUGH[1])], RELIEF_0, RING_0, M.box, CAB, tile=(3.0, 3.0)))
    for piece in D.wall_conduits(st, "wall_conduit", (S_BEGIN, RING_0), WALL, CONDUITS, M.grey, M.strut, pitch=MODULE):
        both(st, piece)
    both(st, D.trackbed(st, "track_floor", (S_BEGIN, RING_0), (WALL, RECESS), FLOOR, M.trackbed, picture=True))
    both(st, K.sweep(st, "track_slab", [(WALL, SLAB), (SLAB_SEAM, SLAB)], RELIEF_0 - 0.5, RING_0, M.rib, CAB, tile=(3.0, 3.0)))
    first = BEAM_0 + BEAMS * MODULE  # past the platform's own beams, ribs every third of a module [FILM]
    rib = K.prism(st, "track_ribs", [(WALL, RIB_SOFFIT), (SLAB_SEAM, RIB_SOFFIT), (SLAB_SEAM, SLAB), (WALL, SLAB)], (first - 0.13, first + 0.13), M.rib, tile=(1.0, 1.0))
    both(st, K.array(rib, int((RING_0 - first) / (MODULE / 3)), MODULE / 3))
    plat = (PLAT_0, PLAT_1)
    both(st, D.coping(st, "edge_face", plat, EDGE, PLAT, FACE_BOT, M.edge, CAB))
    both(st, K.sweep(st, "edge_underside", [(EDGE + 0.03, FACE_BOT), (RECESS, FACE_BOT)], *plat, M.dark, (1.9, 0.0)))
    for piece in D.refuge_conduits(st, "refuge_conduit", plat, RECESS, (0.05, 0.30), M.dark, M.dark):  # in the refuge shadow, as the film shows it
        both(st, piece)
    both(st, K.sweep(st, "refuge_wall", [(RECESS, FACE_BOT), (RECESS, FLOOR)], *plat, M.dark, CAB))
    for tag, a, b in (("in", PLAT_0 - 0.05, PLAT_0 + 0.006), ("out", PLAT_1, PLAT_1 + 0.05)):  # its two ends, open before
        both(st, K.box(st, f"refuge_end_{tag}", (a, b), (EDGE, SIDE), (FLOOR, PLAT), M.box, (3.0, 3.0)))
    both(st, K.box(st, "walkway_end", (PLAT_0 - 0.05, PLAT_0 + 0.006), (EDGE - 0.09, EDGE), (FLOOR, 0.90), M.box, (3.0, 3.0)))  # the tunnel walkway is a hollow shell, open here; 6 mm clear of its end
    both(st, K.sweep(st, "channel", list(CHANNEL), *plat, M.housing, (1.32, 2.5)))
    for tag, s in (("in", PLAT_0), ("out", PLAT_1 - 0.02)):  # it is hollow: close the ends a train sees
        both(st, K.prism(st, f"channel_end_{tag}", list(CHANNEL), (s, s + 0.02), M.housing))
    # [FILM 46400, 46520] a bundle of six conduits along the track under the deep beams, right of the
    # track centre, on a trapeze hanger at every beam; the bundle's width is read from 46400
    for piece in D.trapeze_conduits(st, "track_cables", (BEAM_0 - 2.5 * MODULE, RING_0), (-0.62, 0.42), APPROACH_TOP, 3.80,
                                    (-0.50, -0.34, -0.18, -0.02, 0.14, 0.30), M.conduit, M.strut, pitch=MODULE):
        both(st, piece)


def approach(st: K.Station, M: SimpleNamespace) -> None:
    """The box between the tunnel kit and the platform: right wall with two dark piers and a lamp,
    walkway on the left, the red-painted room beside it, pipes under the roof [FILM 46040-46088].
    The box is mirrored onto the far trackway, which had none: trains on it ran out of the station
    through a hole. The pipes and the end wall across the island stay single."""
    a, b = S_BEGIN, RELIEF_0
    before = {o.name for o in st.coll.objects}
    K.sweep(st, "approach_wall", [(WALL, FLOOR), (WALL, APPROACH_TOP)], a, b, M.box, CAB, tile=(3.0, 3.0))
    K.box(st, "approach_joint", (S_BEGIN, S_BEGIN + 0.3), (TK["BOX_RIGHT"], WALL), (FLOOR, APPROACH_TOP), M.box, (3.0, 3.0))  # meets the kit's box
    for i, (p0, p1) in enumerate(PILASTERS):
        K.bevelled(K.box(st, f"pier_{i}", (p0, p1), (WALL - 0.21, WALL + 0.04), (FLOOR, APPROACH_TOP), M.beam, (3.0, 3.0), drop="y-"), 0.03)  # kept 1.75 m or more from the track centre, clear of the car
    K.sweep(st, "approach_roof", [(WALL, APPROACH_TOP), (SIDE, APPROACH_TOP)], a, PLAT_0, M.box, CAB, tile=(3.0, 3.0))
    K.box(st, "approach_step", (PLAT_0 - 0.5, PLAT_0), (WALL, SIDE), (APPROACH_TOP, SLAB), M.box, drop="z-")
    K.sweep(st, "approach_floor", [(WALL, FLOOR), (EDGE, FLOOR)], a, PLAT_0, M.dark, (0.0, 3.0))
    K.sweep(st, "walk_in", [(SIDE, WALK), (TK["WALK_EDGE"], WALK), (TK["WALK_EDGE"], FLOOR)], a, PLAT_0, M.box, (0.5, 2.5), tile=(3.0, 3.0))
    K.sweep(st, "red_room", [(SIDE, WALK), (SIDE, APPROACH_TOP)], *RED_ROOM, M.red_wall, CAB, tile=(3.0, 3.0))
    K.sweep(st, "side_wall_in", [(SIDE, WALK), (SIDE, APPROACH_TOP)], a, RED_ROOM[0], M.box, CAB, tile=(3.0, 3.0))
    Doors.door(st, M, "red_room_door", (RED_ROOM[0] + 6.55, SIDE, WALK), -1, M.paint, Doors.PLAIN, wide=1.0)  # [FILM] light frame 46076
    # [CABCAM] pale concrete as the southbound train sees it (2025, 422.9 s); red read as a flat red block
    K.box(st, "hall_wall_in", (PLAT_0 - 0.3, PLAT_0), (SIDE, 2 * CENTRE - SIDE), (PLAT, SLAB), M.beam, (3.0, 3.0))
    for i in range(10):  # [FILM] a dense run of pipes and conduits under the approach roof, frames 46060 and 46066
        l, u = -1.2 + 0.36 * i, APPROACH_TOP - 0.22 - 0.10 * (i % 3)
        K.pipe(st, f"approach_pipe_{i}", [(st.x(a), l, u), (st.x(PLAT_0), l, u)], 0.04 + 0.02 * (i % 3), M.pipe)
    frame = K.box(st, "approach_pipe_frames", (a + 1.0, a + 1.08), (-1.5, 2.6), (APPROACH_TOP - 0.55, APPROACH_TOP - 0.48), M.grey)
    K.array(frame, int((PLAT_0 - a - 1.0) / 3.0), 3.0)  # [FILM] the frames that carry them; spacing a [GUESS]
    K.box(st, "step1_in", (PLAT_0 - 0.6, PLAT_0), (EDGE, SIDE), (WALK, WALK + 0.18), M.box, (3.0, 3.0))
    K.box(st, "step2_in", (PLAT_0 - 0.3, PLAT_0), (EDGE, SIDE), (WALK + 0.18, PLAT), M.box, (3.0, 3.0))
    mirror_new(st, before, ("pipe", "hall_wall_in"))


def platform(st: K.Station, M: SimpleNamespace) -> None:
    """Marble floor, tactile strip with its door tiles and grille band, the ribbed island ceiling."""
    inner = EDGE + TACTILE
    both(st, K.sweep(st, "floor", [(CENTRE, PLAT), (inner + GRILLE, PLAT)], PLAT_0, PLAT_1, M.floor, HALL,
                     tile=(FLOOR_REPEAT, FLOOR_REPEAT), s_origin=PLAT_0))
    both(st, K.sweep(st, "grille", [(inner + GRILLE, PLAT), (inner, PLAT)], YELLOW_0, YELLOW_1, M.grille, HALL))
    for tag, a, b in (("in", PLAT_0, YELLOW_0), ("out", YELLOW_1, PLAT_1)):
        both(st, K.sweep(st, f"edge_nosing_{tag}", [(inner + GRILLE, PLAT), (EDGE, PLAT)], a, b, M.floor, HALL, tile=(FLOOR_REPEAT, FLOOR_REPEAT)))
    # Door tiles and decals where a stopped Fleet of the Future train's doors open (station_details.boarding_marks),
    # not on the 35 ft grid the film and the older photos show: that grid was laid out for the legacy two-door cars.
    K.lathe(st, "floor_ring", [(FLOOR_RING[1] - 0.012, 0.0), (FLOOR_RING[1] - 0.012, 0.006), (FLOOR_RING[1], 0.006), (FLOOR_RING[1], 0.0)],
            FLOOR_RING[0], CENTRE, PLAT, M.dark, 48)
    D.both_faces(st, (YELLOW_0, YELLOW_1), D.island_middle(NAME), CENTRE,  # the far face's own stop
                 lambda tag, s: D.boarding_marks(st, f"tactile{tag}", NAME, s, DOOR_TILE, inner, EDGE, PLAT, M.yellow, M.black_tile, HALL, FONT))
    # ceiling: slab, deep transverse beams every module and two ribs between, wall to wall across the tracks [FILM, CABCAM, PHOTO]
    both(st, K.sweep(st, "island_slab", [(SLAB_SEAM, SLAB), (CENTRE, SLAB)], PLAT_0, PLAT_1, M.island, HALL, tile=(3.0, 3.0)))
    first, count = BEAM_0, BEAMS
    beam = K.prism(st, "island_beams", [(WALL, ISLAND_SOFFIT), (CENTRE, ISLAND_SOFFIT), (CENTRE, SLAB), (WALL, SLAB)],
                   (first - 0.2, first + 0.2), M.island, tile=(1.0, 1.0))
    both(st, K.array(beam, count, MODULE))
    rib = K.prism(st, "island_ribs", [(WALL, SLAB - 0.28), (CENTRE, SLAB - 0.28), (CENTRE, SLAB), (WALL, SLAB)],
                  (first + MODULE / 3 - 0.1, first + MODULE / 3 + 0.1), M.island, tile=(1.0, 1.0))
    both(st, K.array(rib, count, MODULE))
    rib_b = K.prism(st, "island_ribs_b", [(WALL, SLAB - 0.28), (CENTRE, SLAB - 0.28), (CENTRE, SLAB), (WALL, SLAB)],
                    (first + 2 * MODULE / 3 - 0.1, first + 2 * MODULE / 3 + 0.1), M.island, tile=(1.0, 1.0))
    both(st, K.array(rib_b, count, MODULE))
    # platform end wall: granite, from edge to edge, with the trackway gates beside it [FILM 46520, PHOTO]
    K.box(st, "end_wall", (PLAT_1 + 0.03, PLAT_1 + 0.4), (SIDE, 2 * CENTRE - SIDE), (PLAT, SLAB), M.dark, drop="x+ x-")
    D.stone_panels(st, "end_wall", "s", PLAT_1 + 0.03, (SIDE, 2 * CENTRE - SIDE), (PLAT, SLAB), GRANITE_TILE, M.granite, M.dark)  # [FILM 46520] slab joints
    K.box(st, "end_floor", (PLAT_1 - 0.01, PLAT_1 + 0.4), (EDGE, 2 * CENTRE - EDGE), (FLOOR, PLAT), M.box, drop="x+")


def bench(st: K.Station, M: SimpleNamespace, i: int, s: float) -> None:
    """A round bench on the centre line: seven slabs of veined white marble with dark joints between them
    [PHOTO April 2016: joints 50 degrees apart], standing over a recess in shadow about a quarter as high
    as the seat's face [FILM 46230]. Its height is a [GUESS] at seat height. The photo has a steel kiosk
    on one bench; the film shows nothing standing on them, so none is modelled."""
    low, high = PLAT + 0.10, PLAT + BENCH_HIGH
    step = 2 * math.pi / BENCH_SLABS
    bm = bmesh.new()
    for k in range(BENCH_SLABS):
        mid = (k + 0.5) * step
        x, l = st.x(s) + BENCH_JOINT * math.cos(mid), CENTRE + BENCH_JOINT * math.sin(mid)  # each slab moved out a little leaves the joints open
        ring = [(x, l)] + [(x + BENCH_R * math.cos(a), l + BENCH_R * math.sin(a)) for a in (k * step + step * j / 8 for j in range(9))]
        face = bm.faces.new([bm.verts.new((*p, low)) for p in ring])
        top = [g for g in bmesh.ops.extrude_face_region(bm, geom=[face])["geom"] if isinstance(g, bmesh.types.BMVert)]
        bmesh.ops.translate(bm, verts=top, vec=(0, 0, high - low))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    K.uv_box(bm, (BENCH_TILE, BENCH_TILE))
    K.bevelled(K.mesh_object(st, f"bench_{i}", bm, [M.marble]), 0.015)
    K.cylinder(st, f"bench_{i}_core", s, CENTRE, (PLAT, high - 0.03), BENCH_R - 0.22, M.trim, 32)  # the recess, and what shows in the joints


def hanging(st: K.Station, M: SimpleNamespace, name: str, s: float, l: tuple[float, float], u: tuple[float, float], body,
            lines: list) -> None:
    """A sign across the platform, read from both ways, with lines of (text, height, material)."""
    newer = name.startswith("led_far")  # not in the last bake, so these boards have no baked light
    K.box(st, f"{name}_body", (s - 0.08, s + 0.08), l, u, body, crisp=newer)
    for rod_l in (l[0] + 0.15, l[1] - 0.15):
        K.cylinder(st, f"{name}_rod_{rod_l:.1f}", s, rod_l, (u[1], ISLAND_SOFFIT), 0.012, M.trim, 6, crisp=newer)
    top = u[1]
    for i, (body_text, h, mat) in enumerate(lines):
        top -= h * 1.55 if len(lines) > 1 else (u[1] - u[0] + h) / 2  # one line sits in the middle of the board
        for side in (-1, 1):
            t = K.text(st, f"{name}_text{i}_{side}", body_text, h, mat, font=FONT, crisp=True)
            t.location, t.rotation_euler = (st.x(s) + side * 0.085, (l[0] + l[1]) / 2, top), (math.pi / 2, 0, side * math.pi / 2)


def far_led_boards(st: K.Station, M: SimpleNamespace) -> None:
    for i, s in enumerate(LED_SIGNS):
        hanging(st, M, f"led_far_{i}", s, CL.turned_l((2.3, 4.1)), (3.25, 3.85), M.trim, [("ANTIOCH", 0.15, M.led), ("10 CAR, 3 DOOR", 0.085, M.led)])


def signs(st: K.Station, M: SimpleNamespace) -> None:
    """The hanging boards over the platform (market_signs.py)."""
    over, feet = (lambda _s, _l: ISLAND_SOFFIT), CL.feet()
    exit_row = (MS.ways()[0]._replace(far=None),)
    for i, (s, l) in enumerate(CLIMB_SIGNS + tuple((s, (2.6, 3.9)) for s in EXIT_SIGNS)):
        d = min(feet, key=lambda foot: abs(foot[0] - s))[1]
        middle = sum(l) / 2
        if any(abs(s - screen) < 0.5 for screen in LED_SIGNS):  # its end ran into the red screen beside it
            middle += math.copysign(0.40, CENTRE - middle)
        MS.way_up(st, M, KEY, f"exit_{i}", exit_row, s, middle, SIGN_U, d, over)
    MS.elevator(st, M, KEY, "elevator", LIFT_SIGN[0], sum(LIFT_SIGN[1]) / 2, SIGN_U, hang=over)
    for i, s in enumerate(DEST_SIGNS):
        MS.train_boards(st, M, KEY, f"trains_{i}", s, {"2": 3.40, "1": 2 * CENTRE - 3.40}, SIGN_U, over)
    for i, s in enumerate(NAME_BOXES):  # [FILM 46420] along the track, over the platform
        MS.name_board(st, M, KEY, f"name_box_{i}", s, 4.86, SIGN_U, over, lift=1 if s < CL.LIFT[0][0] else -1, stairs=MS.nearest(s, [f for f, _ in feet]))



GATE_IN = 0.075  # The gate's track-side tube this far in from the platform edge; at 0.05 it stood 4.5 cm from the cars (limit 5)

def platform_fittings(st: K.Station, M: SimpleNamespace) -> None:
    for i, s in enumerate(BENCHES):
        bench(st, M, i, s)
    CL.build(st, M, FONT, poster_uv, map_uv())
    for i, (tag, foot, d) in enumerate(CL.BANKS):  # [FILM 46100] an advert on the upright wall over the foot of bank A; the others a [GUESS]
        p = CL.plan(foot, d)
        K.picture(st, f"well_ad_{tag}", (st.x(p.s(p.open_at + 0.03)), CENTRE - d * 0.9, p.end_u - 0.15), (0, d * 1.8, 0), (0, 0, -1.32), M.ads, uv=poster_uv(8 + i))
    for i, s in enumerate(LED_SIGNS):  # the game sets the words; [PHOTO] October 2017: over both edges
        hanging(st, M, f"led_{i}", s, (2.3, 4.1), (3.25, 3.85), M.trim, [("ANTIOCH", 0.15, M.led), ("10 CAR, 3 DOOR", 0.085, M.led)])
    far_led_boards(st, M)
    signs(st, M)
    dome = K.lathe(st, "cctv", [(0.0, -0.13), (0.07, -0.10), (0.09, 0.0), (0.06, 0.0)], DOOR_0 + MODULE / 2, 2.4, ISLAND_SOFFIT, M.trim, 10)
    K.array(dome, 10, 2 * DOOR_PITCH)  # [FILM] dome cameras on the beams (46110); spacing a [GUESS]
    # platform end: the gate beside the end wall, signs on the wall [FILM 46520, PHOTO Transbay]
    import platform_end_exits as X  # The barred gate with its track-side corner cut, as in BART's 2025 Cab Cam, at the film's height here
    # At both ends (the Cab Cam's south end shows one by the stair) and on both edges of the island
    for tag, s, sign in (("", PLAT_1, -1), ("_south", PLAT_0, 1)):
        x = st.x(s + sign * 0.05)
        for o in X.bar_gate(st, f"gate{tag}", s + sign * 0.05, EDGE + GATE_IN, EDGE + 0.85, PLAT, PLAT + 1.0, M.paint):
            both(st, o)
        l0, dl = (EDGE + 0.65, -0.40) if sign < 0 else (EDGE + 0.25, 0.40)  # the sheet faces the platform at either end
        both_picture(st, K.picture(st, f"gate_sign{tag}", (x + sign * 0.02, l0, PLAT + 0.80), (0, dl, 0), (0, 0, -0.30), M.danger, crisp=False))
    face = st.x(PLAT_1) - 0.01
    # [FILM 46520] where the signs, the 988 notice and the hose reel are, read with the floor and the end wall's distance
    K.picture(st, "danger_wall", (face, 3.39, 1.95), (0, -0.58, 0), (0, 0, -0.44), M.danger, crisp=False)
    K.picture(st, "warning_wall", (face, 3.08, 3.06), (0, -0.30, 0), (0, 0, -0.44), M.warning, crisp=False)
    K.picture(st, "notice_988", (face, 7.69, 3.34), (0, -0.67, 0), (0, 0, -0.78), M.notice, crisp=False)
    K.picture(st, "danger_far", (face, 8.1, 1.95), (0, -0.58, 0), (0, 0, -0.44), M.danger, crisp=False)
    hose = K.lathe(st, "hose_reel", [(0.30, -0.03), (0.38, -0.03), (0.38, 0.03), (0.30, 0.03), (0.30, -0.03)], PLAT_1, 5.1, 3.95, M.trim, 24)
    hose.rotation_euler = (0.0, math.pi / 2, 0.0)  # [FILM] a coiled black hose on the end wall (46520)


def wall_fittings(st: K.Station, M: SimpleNamespace) -> None:
    """Advert frames and the white "Embarcadero" signs on the relief wall [FILM positions]."""
    face = WALL + 0.07
    for a, n in AD_FRAMES:
        both(st, K.box(st, f"ad_frame_{a:.0f}", (a - 0.15, a + n * POSTER_W + 0.15), (WALL, WALL + 0.06), (AD_U[0] - 0.15, AD_U[1] + 0.15), M.trim))
    for i, (s0, s1) in enumerate(posters()):
        both_picture(st, K.picture(st, f"poster_{i:02d}", (st.x(s1 - 0.04), face, AD_U[1]), (s0 - s1 + 0.08, 0, 0),
                                   (0, 0, AD_U[0] - AD_U[1]), M.ads, uv=poster_uv(i)), poster_uv(i))
    MS.wall_plates(st, M, KEY, NAME_SIGNS, (WALL, 2 * CENTRE - WALL), 2.68)  # [PHOTO] September 2019; the height [FILM]


def tube_end(st: K.Station, M: SimpleNamespace) -> None:
    """Past the platform: walkway and box to the big cast-iron rings, the orange headwall and the
    17 ft bore up to where the tunnel kit takes over [FILM dwell frames 46600 to 47340]. All of it
    but the pipes and the cable ladder is mirrored onto the far trackway, whose bore otherwise
    opened out of nothing past the end wall."""
    before = {o.name for o in st.coll.objects}
    K.sweep(st, "walk_out", [(SIDE, WALK), (TK["WALK_EDGE"], WALK), (TK["WALK_EDGE"], FLOOR)], PLAT_1, RING_0, M.box, (0.5, 2.5), tile=(3.0, 3.0))
    K.sweep(st, "walk_chamber", [(CHAMBER[1], WALK), (TK["WALK_EDGE"], WALK), (TK["WALK_EDGE"], FLOOR)], RING_1, TUBE_HEAD, M.box, (0.5, 2.5), tile=(3.0, 3.0))
    K.sweep(st, "slab_out", [(SLAB_SEAM, SLAB), (SIDE, SLAB)], PLAT_1, RING_0, M.rib, CAB, tile=(3.0, 3.0))
    K.box(st, "step1_out", (PLAT_1, PLAT_1 + 0.6), (EDGE, SIDE), (WALK, WALK + 0.18), M.box, (3.0, 3.0))
    K.box(st, "step2_out", (PLAT_1, PLAT_1 + 0.3), (EDGE, SIDE), (WALK + 0.18, PLAT), M.box, (3.0, 3.0))
    K.sweep(st, "wall_end", [(WALL, FLOOR), (WALL, SLAB)], RELIEF_1, RING_0, M.dark, CAB)
    K.sweep(st, "side_wall_out", [(SIDE, WALK), (SIDE, SLAB)], PLAT_1 + 0.4, RING_0, M.box, CAB, tile=(3.0, 3.0))
    K.headwall(st, TK, "ring_headwall", RING_0, (WALL - 0.6, SIDE + 1.0), (FLOOR, RING_C[1] + RING_R + 0.3), M.box,
               radius=RING_R, centre=RING_C)
    # behind the ring's round hole, the box is smaller than the circle: close what lies outside the box's
    # walls and over its slab, or the cab leaving the tube sees past them (crescents round the rim, hole sweep)
    top = RING_C[1] + RING_R + 0.3
    for k, (l, u) in enumerate((((WALL - 0.6, SIDE + 1.0), (SLAB, top)), ((WALL - 0.6, WALL), (FLOOR, SLAB)), ((SIDE, SIDE + 1.0), (FLOOR, SLAB)))):
        K.box(st, f"ring_backing_{k}", (RING_0 - 0.4, RING_0 - 0.3), l, u, M.box, (3.0, 3.0))
    a0 = math.asin((WALK - RING_C[1]) / RING_R)
    a1 = math.pi - math.asin((FLOOR - RING_C[1]) / RING_R)
    arc = [(RING_C[0] + RING_R * math.cos(a0 + (a1 - a0) * k / 40), RING_C[1] + RING_R * math.sin(a0 + (a1 - a0) * k / 40)) for k in range(41)]
    shell = [(TK["WALK_EDGE"], FLOOR), (TK["WALK_EDGE"], WALK), *arc, (TK["WALK_EDGE"] - 0.001, FLOOR)]
    K.sweep(st, "ring_shell", shell, RING_0, RING_1, M.iron, RING_C, tile=(RING_PITCH, 1.0))
    ring_flanges(st, M)
    room = [(CHAMBER[1], FLOOR), (CHAMBER[1], CHAMBER[2]), (CHAMBER[0], CHAMBER[2]), (CHAMBER[0], FLOOR)]
    K.sweep(st, "chamber", room, RING_1, TUBE_HEAD, M.box, (0.0, 2.0), tile=(3.0, 3.0))  # seen from inside
    K.sweep(st, "chamber_floor", [(CHAMBER[1], FLOOR), (CHAMBER[0], FLOOR)], RING_1, TUBE_HEAD, M.dark, (0.0, 2.0))
    # the chamber's back wall round the rings: a westbound cab leaving the bore saw past the rings into the
    # void (hole sweep)
    K.headwall(st, TK, "chamber_back", RING_1 + 0.05, CHAMBER[:2], (FLOOR, CHAMBER[2]), M.box, thick=0.1, radius=RING_R, centre=RING_C)
    K.headwall(st, TK, "tube_headwall", TUBE_HEAD, CHAMBER[:2], (FLOOR, CHAMBER[2]), M.orange, thick=0.3,
               tile=(CHAMBER[1] - CHAMBER[0], CHAMBER[2] - FLOOR))
    for i, (l, u, r) in enumerate(((0.95, 4.30, 0.12), (1.30, 4.05, 0.09), (0.55, 4.45, 0.06))):  # [FILM] pipes over the tube mouth
        K.pipe(st, f"tube_pipe_{i}", [(st.x(RELIEF_1), l, u), (st.x(TUBE_HEAD + 0.2), l, u), (st.x(S_END), l, min(u, 3.95))], r, M.pipe)
    ladder = K.box(st, "cable_ladder_rail", (RELIEF_1, TUBE_HEAD), (-1.0, -0.95), (3.95, 4.03), M.grey)  # [FILM] over the right of the track
    K.array(ladder, 2, 0.5, axis=1)
    K.array(K.box(st, "cable_ladder_rung", (RELIEF_1, RELIEF_1 + 0.05), (-1.0, -0.45), (3.97, 4.01), M.grey), int((TUBE_HEAD - RELIEF_1) / 0.3), 0.3)
    mirror_new(st, before, ("pipe", "cable_ladder"))


def ring_flanges(st: K.Station, M: SimpleNamespace) -> None:
    """The big rings' ribs: an annular flange every RING_PITCH and radial ribs between them,
    which make the deep pockets of the cast-iron segments [FILM 47000, PHOTO Transbay]."""
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=False, segments=64, radius1=RING_R, radius2=RING_IN, depth=0.0)
    for v in bm.verts:
        v.co = (0.0, RING_C[0] + v.co.x, RING_C[1] + v.co.y)
    buried = [f for f in bm.faces if f.calc_center_median().z < FLOOR or (f.calc_center_median().y > TK["WALK_EDGE"] and f.calc_center_median().z < WALK)]
    bmesh.ops.delete(bm, geom=buried, context="FACES")
    bmesh.ops.translate(bm, verts=bm.verts, vec=(st.x(RING_0) + 0.05, 0, 0))
    K.uv_box(bm, (0.5, 0.5))
    bm.normal_update()
    if next(iter(bm.faces)).normal.x > 0:  # face the cab
        bmesh.ops.reverse_faces(bm, faces=bm.faces)
    K.array(K.mesh_object(st, "ring_flanges", bm, [M.iron]), int((RING_1 - RING_0) / RING_PITCH) + 1, RING_PITCH)
    for k in range(24):  # radial ribs every 15 degrees, above the floor and the walkway
        ang = math.radians(7.5 + 15 * k)
        l, u = RING_C[0] + (RING_R - 0.15) * math.cos(ang), RING_C[1] + (RING_R - 0.15) * math.sin(ang)
        if u < FLOOR + 0.2 or (l > TK["WALK_EDGE"] and u < WALK + 0.1):
            continue
        rib = K.box(st, f"ring_rib_{k:02d}", (RING_0, RING_1), (l - 0.025, l + 0.025), (u - 0.15, u + 0.15), M.iron)
        rib.data.transform(Matrix.Translation((0, l, u)) @ Matrix.Rotation(ang - math.pi / 2, 4, "X") @ Matrix.Translation((0, -l, -u)))


def lamp_rows() -> list[tuple[float, float, int]]:
    """(s, l, count) of the first ceiling lamp of each row, one a beam bay. The far row is the near one turned round, not mirrored:
    each lamp lights the face of the beam that its own trains see next."""
    return [(BEAM_0 + MODULE - LAMP_BEFORE, LAMP_L, BEAMS - 1), (BEAM_0 + LAMP_BEFORE, 2 * CENTRE - LAMP_L, BEAMS)]


def lights(st: K.Station, M: SimpleNamespace) -> None:
    """The round ceiling lamps [CABCAM, PHOTO]; they light themselves in the glb."""
    for side, (s, l, count) in enumerate(lamp_rows()):
        # [PHOTO] a high bay lamp: a wide shade, its driver over it, a stem to the slab; the heights over the face a [GUESS]
        shade = [(LAMP_R, 0.0), (LAMP_R, 0.05), (0.08, 0.15), (0.08, 0.27), (0.015, 0.27), (0.015, SLAB - LAMP_U)]
        K.array(K.lathe(st, f"lamp_shade_{side}", shade, s, l, LAMP_U, M.housing, 16), count, MODULE)
        lens = [(0.0, -0.07), (0.09, -0.055), (0.15, -0.03), (LAMP_R - 0.01, 0.0)]  # [CABCAM] it bulges: seen bright from the cab, far down the platform
        K.array(K.lathe(st, f"lamp_lens_{side}", lens, s, l, LAMP_U, M.tube, 16, crisp=True), count, MODULE)
    # [FILM] wall mosaic. [ASSUMED] 0.10 m off the wall, not measured: at 0.25 m it came 2.9 cm from the car's roof shoulder
    K.box(st, "approach_lamp", (10122.5, 10123.5), (WALL + 0.10, WALL + 0.17), (3.0, 3.1), M.cool, crisp=True)


def bake_lights(st: K.Station) -> None:
    """Real lights at the fixtures for the Cycles bake only; never exported."""
    white = (1.0, 0.97, 0.92)  # [CABCAM] 2025, frame 194.7 s: the wall and floor read neutral grey, not warm
    for side, (s, l, count) in enumerate(lamp_rows()):
        for k in range(count):  # 560 W left wall and floor at 0.6 of the 2025 Cab Cam's brightness in the game
            K.bake_lamp(st, f"L_bay_{k}_{side}", "POINT", (st.x(s + k * MODULE), l, LAMP_U - 0.12), 900.0, white, shadow_soft_size=0.15)
    green = (0.85, 1.0, 0.7)
    K.bake_lamp(st, "L_approach", "POINT", (st.x(10123.0), WALL + 0.5, 3.0), 80.0, green, shadow_soft_size=0.3)
    K.bake_lamp(st, "L_kit_box", "POINT", (st.x(S_BEGIN - 2.0), 2.3, 3.8), 80.0, green, shadow_soft_size=0.3)  # the kit's lights
    K.bake_lamp(st, "L_ring", "POINT", (st.x(RING_0 + 1.0), 0.4, 3.9), 60.0, (1.0, 0.9, 0.75), shadow_soft_size=0.3)
    K.bake_lamp(st, "L_chamber", "POINT", (st.x(TUBE_HEAD - 1.5), 0.0, 4.4), 120.0, (1.0, 0.85, 0.6), shadow_soft_size=0.5)
    # Past TUBE_HEAD the tunnel kit's bore and its lights take over, so no stub or stub lamp here
    for i, (s0, s1) in enumerate(posters()):
        K.bake_lamp(st, f"L_ad_{i}", "POINT", (st.x((s0 + s1) / 2), WALL + 0.5, 2.4), 10.0, (1.0, 0.85, 0.4), shadow_soft_size=0.8)


# ================================================================ stages

def build() -> K.Station:
    K.reset_datablocks(KEY, TITLE)
    st = K.Station(KEY, TITLE, S_BEGIN, S_END)
    st.mirror.location = (0.0, CENTRE, 0.0)
    M = materials()
    trackway(st, M)
    approach(st, M)
    platform(st, M)
    lights(st, M)
    assert (CL.PLAT, CL.SOFFIT, CL.SLAB, CL.CENTRE, CL.PLAT_0, CL.PLAT_1) == (PLAT, ISLAND_SOFFIT, SLAB, CENTRE, PLAT_0, PLAT_1)
    log(f"ceiling opened for the climbs: {C.cut_openings(st, CL.openings())} objects cut")
    wall_fittings(st, M)
    platform_fittings(st, M)
    tube_end(st, M)
    bake_lights(st)
    K.cab_at(st, K.cab_camera(st, CAM), 10300.0)
    log(f"modelled {len(st.coll.objects)} objects")
    return st


BAKE_GAIN, EMIT = 0.44, 1.0  # at 0.8 the station read 1.8 times too bright against Montgomery and the Cab Cam f0437, so 0.55 of it. EMIT 1.0 was tuned by eye against the film; through the sim's film grade the relief wall then read 203 against 155 in the 2025 Cab Cam stopped frame


def texel_share(st: K.Station):
    """Lightmap texels per square metre: the shafts over the ceiling are seen from afar, so a quarter."""
    return lambda c: 0.25 if c.z - float(st.rail_drop(c.x)) > SLAB + 0.1 else 1.0


def export(chunks: list, out: Path = GLB) -> dict:
    res = K.export_glb(chunks, out, D.JPEG_QUALITY)
    assert Reliefs.S_MODEL == S_BEGIN
    Reliefs.put_on(out, out, SURF / "relief_wall.jpg")
    MANIFEST.write_text(json.dumps({"url": "sf/stations/embarcadero.glb", "kind": "station", "name": NAME,
                                    "s0": S_BEGIN, "s1": S_END}, indent=1) + "\n")
    assert res["triangles"] < 300_000 and res["mb"] < 40, res
    log(f"wrote {out}: {json.dumps(res)}")
    return res


# the approach box, the entry, along the platform, slowing, the last door, the stop and the dwell
SHOT_FRAMES = [46066, 46092, 46140, 46230, 46320, 46400, 46470, 46520, 46600, FILM_DWELL]


def shots(st: K.Station) -> None:
    pairs = K.film_shots(st, CAM, film_timing(), SHOT_FRAMES, FILM_STOP, SHOTS)
    (SHOTS / "pairs.json").write_text(json.dumps([[str(a), str(b), c] for a, b, c in pairs]))


def sheet() -> None:
    """Film beside render, one row per moment (Pillow, so system Python)."""
    pairs = [(Path(a), Path(b), c) for a, b, c in json.loads((SHOTS / "pairs.json").read_text())]
    K.side_by_side(pairs, SHOTS / "embarcadero_compare.jpg", width=480)
    log("sheet in", SHOTS / "embarcadero_compare.jpg")


def main() -> None:
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    stages = {a for a in args if not a.startswith("--") and not a.endswith(".glb")} or {"all"}
    out = Path(next((a for a in args if a.endswith(".glb")), GLB))
    want = lambda s: s in stages or "all" in stages
    if "sheet" in stages:
        sheet()
    if "timing" in stages:
        film_timing()
    if bpy is None or not ({"model", "export", "shots", "save", "all"} & stages):
        return
    bpy.ops.wm.read_factory_settings(use_empty=True)
    K.reference_track(("track_s10000", "track_s10250", "tunnel_s10000", "tunnel_s10250"))
    st = build()
    if "--gpu" in sys.argv and "--no-bake" not in sys.argv:  # CPU by default: a GPU bake can peak near 8 GB
        from cycles_gpu import use_gpu
        use_gpu(bpy.context.scene)
    chunks = K.bake_chunks(st, CHUNKS, BAKE, bake="--no-bake" not in sys.argv, weight=texel_share(st),
                           gain=BAKE_GAIN, emit=EMIT, size=2048, samples=64, blur=2, bend=True, light_only=True, min_used=0.2)
    if want("export"):
        export(chunks, out)
    if want("shots"):
        shots(st)
    if want("save"):
        K.save_blend(st, DATA / "embarcadero.blend")


if __name__ == "__main__":
    main()
