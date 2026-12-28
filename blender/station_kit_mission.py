"""The Mission Street subway stations (16th St Mission and 24th St Mission), as seen from the cab of
an East Bay-bound train: the pieces both stations share, built in Blender.

Both stations were built to one design (1972), different from the Market Street stations: a
narrow island platform of red quarry tile under a flat ceiling of deep cross beams and
fluorescent fittings, and on the far side of each track a wall of concrete piers with lit, tiled
bays between them, a red tile sill along their foot and a concrete cove curving from the pier
tops over the track. Montgomery St (blender/build_station_montgomery.py) is the reference for the
method; docs/station-modelling.md has the recipe.

Imported by blender/build_station_16th_mission.py and build_station_24th_mission.py, which hold
each station's measured layout as a Layout and call build(), then the shared steps of
blender/station_kit.py (bake_chunks, film_shots, save_blend). blender/mission_textures.py makes
the textures. Needs Blender (bpy) for the geometry; film_timing() also runs in plain Python.

Station frame: s along the track (assets/sf/centerline.json), l metres left of the track centre,
u metres above top of rail. The platform is on the left; the other trackway is its mirror image.

Where the shared numbers come from:
  [FILM]   measured in the cab film with blender/station_film.py: plane fits (plane_ratio) and
           mosaics of the platform pass at both stations, and 4K stills (frames 34340, 34420,
           37280); camera (fx 1022 px, 1.13 m left, 2.0 m up).
  [PHOTO]  openly licensed photos, listed per station in data/stations/<key>/sources.csv.
  [SRC]    BART System Facts (70 ft cars, 10 cars, so door tiles 35 ft apart); ADA 705 (24 in strip).
  [KIT]    the tunnel kit's constants (blender/tunnel_common.py via station_kit.tunnel_kit).
  [SHELL]  a cross-section fitted to the cab film (floor 1 cm under the slab top).
  [GUESS]  not visible or not measurable; chosen to look plausible.
"""
from __future__ import annotations

import json
import math
import os
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace

import numpy as np

import station_concourse as C
import station_details as D
import station_film as F
import station_kit as K
import dark_boards
import wall_names
from station_kit import FT, IN, ROOT

try:
    import bpy
except ImportError:  # timing runs in system Python
    bpy = None

FONT = Path("/System/Library/Fonts/Supplemental/Arial Bold.ttf")  # nearest installed face to BART's Helvetica
SAFETY_FONT = Path(__file__).resolve().parents[1] / "data" / "fonts" / "OpenSans-w700-100.ttf"  # safety and warning signs: Open Sans
TK = K.tunnel_kit()

# ---------------------------------------------------------------- cross-section, both stations
FLOOR = -0.43  # [SHELL]
WALL = -2.00  # [FILM] pier faces and the wall under the sill (plane fit, 24th and 16th agree to 3 cm)
SILL_U, SILL_FRONT, SILL_LIP = 1.10, -1.88, 0.95  # [FILM] red tile sill proud of the piers (4K frame 34340)
BAY_BACK = -2.45  # [FILM] bay back wall, from the parallax of the lit pier sides (about 0.45 m deep)
BAY_TOP = 3.30  # [FILM] top of the lit bays
PIER_W = 2.0  # [FILM] pier faces 2.0 to 2.06 m wide (wall mosaic, 4K frame 34340)
BAY_PITCH = 17.5 * FT  # [FILM] piers every 5.33 m (fit over 40 bays at each station): half a door pitch
COVE_FOOT, COVE_L, CEIL_TRACK = 3.45, -0.20, 4.75  # [FILM] the cove: vertical at the pier tops, flat over the track
RIB_U, RIB_T = 4.37, 0.35  # [FILM] underside of the cross ribs over the track (plane fit 4.365); [GUESS] thickness
BEAM_TOP_L, BEAM_FOOT_L, BEAM_SOFFIT, BEAM_IN = 1.40, 1.62, 3.95, 3.10  # [FILM] edge beam (ceiling mosaic band 1.9 to 3.1); slope [PHOTO]
CEIL_PLAT = 4.40  # [FILM] platform ceiling between the cross beams (plane fit 4.36 to 4.38 on the tubes)
CROSS_W = 0.50  # [PHOTO] cross beam width
PLAT, EDGE, COPING, TACTILE_OUT, TACTILE_IN, GREY_IN = 1.07, 1.69, 1.81, 1.81, 2.42, 2.51  # [FILM] floor mosaic across the edge
# (edge at 1.58, the bands 0.11 m further in); all moved out with the edge, which is at 1.69 m from the track centre at every station: the Fleet of the Future is 126 in (3.20 m) wide at the carbody (bart.gov System Facts) and its open doors reach 1.64 m; 49 CFR 38.53(d)(1) allows at most 3 in between door and platform
FACE_BOT, RECESS = 0.75, 2.30  # [GUESS] platform edge face and the refuge under it (as Montgomery)
GLOW_SHARE = 0.35  # [GUESS] of a fitting's power, to its sides and up
SPILL = (0.9, 3.45)  # [GUESS] where the lamp that stands for the hall's spill over the track hangs (bake_lights)
CENTRE = 4.95  # [FILM] far tactile strip at l 7.6 to 8.2 (4K frames 34340, 37280): the platform is 6.7 m wide
# Checked against sources independent of the film: two Commons photos of 16th St's stairs
# ("North stairs on 16th Street Mission station platform, December 2020" and "South stairs ...", by
# Pi.1415926535, CC BY-SA 4.0), each rectified on the two 24 in tactile strips, give 7.10 and 6.46 m;
# the 2025 Cab Cam stop frames (2Kqd 155.0 s and 143.5 s), measured row by row on the same strips after
# taking out the 0.65 deg camera roll, give 6.90 m at 16th St and 7.56 m at 24th St. All within 0.5 m
# of the film's 6.5 m, so CENTRE stays. The same photos put the stairs on the island's middle (within
# 0.1 m), 1.9 to 2.1 m wide: enclosures are laid out with across() below.


def across(width: float) -> tuple[float, float]:
    """l range of something standing on the middle of the island."""
    return CENTRE - width / 2, CENTRE + width / 2


# [FILM] ceiling mosaic: three rows of fluorescent fittings, one per bay. The near one is at l 3.5; the film put
# the others at 5.5 and 7.5, which leaves the last inside the far edge beam (the ceiling runs from BEAM_IN to
# 2 CENTRE - BEAM_IN), so they go on the island's middle and as far out on the other side
FIXTURE_ROWS, FIXTURE_LEN = (CENTRE - 1.5, CENTRE, CENTRE + 1.5), 2.4
DOOR_PITCH, DOOR_TILE = 35 * FT, 1.07  # [SRC] one door tile per door of a 10-car train; [FILM] tile length
FLOOR_TILE = (0.13, 0.285)  # [PHOTO] quarry tiles along x across the track, rectified from the 2026 platform photo
TILE_REPEAT = (8 * FLOOR_TILE[0], 4 * FLOOR_TILE[1])  # quarry_tile.jpg holds 8 x 4 tiles
# [CABCAM] bay tiles 0.15 x 0.30 m, upright, stack bond: seven courses fill the 2.2 m of the bay beside the north
# stop at 16th St (2Kqd 155.3 s), each course twice as high as a tile is wide. Drawn 8 x 4 to a repeat
BAY_TILE = (1.2, 1.2)
# [CABCAM] f0330 and f0354 (2025): the two kinds of bay light are close to each other, and the platform's is near white.
# With (1.0, 0.95, 0.88) in the hall the vault and the floor came out a fifth too yellow in scene light
WARM, COOL, HALL_LIGHT = (0.97, 0.97, 0.94), (0.82, 0.93, 1.0), (0.93, 0.97, 1.0)
CAB, HALL = (0.5, 2.0), (CENTRE, 2.5)  # where the trackway and the platform are looked at from
# [CABCAM] the station's name on short dark boards hung from both edge beams, lettered toward the island.
# In the stop frame at 24th St (2Kqd 143.5 s, camera u 2.7, focal length 743 px at 1080 lines) the near one's blank
# back spans x 640 to 740, y 275 to 360: that is l 1.5, u 3.57 to 3.97, about 1.8 m long. "MISSION" on the far one
# lies on the same spot of the far beam, and the next one is two bays on. They were modelled on the vault before,
# which the Cab Cam shows bare in both directions. Size and letters: dark_boards.py, measured on a photo
NAME_BOARD_L, NAME_BOARD_TOP, NAME_BOARD_BAYS = 1.50, 3.85, 2  # [PHOTO] 24th_mission 16
WALL_PLATE_TOP = 2.58  # [CABCAM] the white name plates in the bays


@dataclass(frozen=True)
class Layout:
    """One station's measured layout. Arclengths in metres (retimed film, see film_timing)."""
    key: str  # file names: data/stations/<key>/, assets/sf/stations/<key>.glb
    title: str  # Blender collection and label
    name: str  # the name the simulator shows
    centerline_name: str  # start of its name in centerline.json
    words: str  # lettering on the edge beam
    cam: F.FilmCamera
    film_first: int  # first film frame of the pass (in the bore before the platform)
    film_stop: int  # first frame stopped at the platform
    film_dwell: int  # a sharp frame of the dwell
    door_marks: tuple  # [FILM] door tiles in the alignment's timing (floor mosaic)
    s_stop: float  # where the alignment puts the stopped camera (the platform end, centerline.json)
    portal_in: float  # [FILM] near headwall, where the bore ends
    plat: tuple  # [FILM] platform ends (yellow strip ends)
    bays: tuple  # (s of the first bay opening, bay lights as a string: w warm, c cool, - dark)
    climbs: object  # a mission_climbs.Layout: what stands on the island and hangs over it
    shot_frames: tuple
    chunks: tuple
    s_begin: float = 0.0
    s_end: float = 0.0
    extras: dict = field(default_factory=dict)

    @property
    def data(self) -> Path:
        return ROOT / "data" / "stations" / self.key

    @property
    def door_0(self) -> float:
        """Centre of the first door tile after retiming."""
        return self.s_stop - (self.s_stop - self.door_marks[-1]) * self.stretch - (len(self.door_marks) - 1) * DOOR_PITCH

    @property
    def stretch(self) -> float:
        m = self.door_marks
        return DOOR_PITCH * (len(m) - 1) / (m[-1] - m[0])


def gap(L: Layout) -> tuple[float, float]:
    """The arclength the tunnel kit leaves for the station: platform ends +- 20 m [KIT]."""
    return K.station_gap(L.centerline_name, TK["STATION_BOX_M"])


def log(*a: object) -> None:
    print("[mission]", *a, flush=True)


# ================================================================ timing

def film_timing(L: Layout) -> F.Film:
    """Camera arclength per film frame for the platform pass, cached in film_timing.json: the
    alignment's timing (assets/sf/film_alignment.json), stretched so the 20 door tiles land on the
    35 ft grid, the stopped camera kept where the alignment pins it. Frames are the 960 px proxy
    (data/footage_map/proxy_sf_960_24fps.mp4, extracted by extract_frames)."""
    frames, timing = L.data / "frames_960", L.data / "film_timing.json"
    if timing.exists():
        d = json.loads(timing.read_text())
        return F.Film(frames, np.array(d["frame"]), np.array(d["arclength_m"]), L.cam, ref_dir=frames)
    extract_frames(L)
    film = F.Film.from_alignment(frames, L.film_first, L.film_stop, cam=L.cam, ref_dir=frames)
    m = L.door_marks
    film = film.retimed(list(m), DOOR_PITCH, L.s_stop - (film.s[-1] - m[-1]) * L.stretch)
    assert abs(film.s[-1] - L.s_stop) < 0.01
    timing.parent.mkdir(parents=True, exist_ok=True)
    timing.write_text(json.dumps({"note": f"camera arclength per film frame; door tiles on a 35 ft grid, stop at {L.s_stop}",
                                  "frame": [int(f) for f in film.frames], "arclength_m": [round(float(s), 3) for s in film.s]}))
    return film


PROXY, PROXY_FIRST_FRAME = ROOT / "data" / "footage_map" / "proxy_sf_960_24fps.mp4", 25920  # docs/footage-map.md


def extract_frames(L: Layout, last: int | None = None) -> None:
    """Every frame of the pass at 960 px from the film's proxy (cheap, no 4K decode)."""
    import subprocess
    out = L.data / "frames_960"
    last = last or L.film_stop + 1200
    if (out / f"{last - 1:06d}.jpg").exists():
        return
    out.mkdir(parents=True, exist_ok=True)
    subprocess.run(["nice", "-n", "10", "ffmpeg", "-loglevel", "error", "-threads", "3", "-ss", f"{(L.film_first - PROXY_FIRST_FRAME) / 24:.4f}",
                    "-i", str(PROXY), "-frames:v", str(last - L.film_first), "-q:v", "3", "-start_number", str(L.film_first),
                    "-y", str(out / "%06d.jpg")], check=True)


def bay_openings(L: Layout) -> list[tuple[float, float, str]]:
    """(s0, s1, light) of every lit bay along the trackway wall."""
    first, lights = L.bays
    opening = BAY_PITCH - PIER_W
    return [(first + i * BAY_PITCH, first + i * BAY_PITCH + opening, k) for i, k in enumerate(lights)]


# ================================================================ materials

def materials(L: Layout) -> SimpleNamespace:
    """Every material. With a texture the colour comes from it; the number is only the viewport
    colour. Plain colours are sampled from the photos."""
    tex = L.data / "tex"
    # Stations with extras["procedural"] take their surfaces from procedural_textures.py (no photo
    # pixels) instead of the photo crops; the posters, signs, band and mosaic stay as they are.
    surf = L.data / "tex_proc" if L.extras.get("procedural") else tex
    m = K.material
    return SimpleNamespace(
        pier=m("pier_concrete", (0.55, 0.53, 0.49), 0.85, tex=surf / "pier_concrete.jpg"),  # [PHOTO] board-formed concrete
        cove=m("cove_concrete", (0.50, 0.48, 0.45), 0.9, tex=surf / "cove_concrete.jpg"),  # [PHOTO]
        # [CABCAM] the flat ceiling over the track and its ribs read cream next to the grey vault at 24th
        # and 16th St (2Kqd 143.5 s, 155.0 s), so they have their own material; a station with no image
        # of its own keeps the vault's
        soffit=m("soffit_concrete", (0.52, 0.50, 0.47), 0.9,
                 tex=surf / ("soffit_concrete.jpg" if (surf / "soffit_concrete.jpg").exists() else "cove_concrete.jpg")),
        track_panel=m("track_panel", (0.40, 0.40, 0.38), 0.8),  # [CABCAM] 164.2 s: pale panels over the track, between grey ribs
        low_wall=m("low_wall", (0.20, 0.19, 0.18), 0.9, tex=surf / "low_wall.jpg"),  # [PHOTO] stained wall under the sill
        sill=m("sill_tile", (0.42, 0.17, 0.10), 0.3, tex=surf / "sill_tile.jpg"),  # [PHOTO] red tile sill
        bay=m("bay_tile", (0.85, 0.84, 0.80), 0.3, tex=surf / "bay_tile.jpg"),  # [PHOTO] white bay tiles
        lift_frame=m("lift_frame", (0.16, 0.085, 0.045), 0.5),  # [PHOTO 2975_13] 24th St: the brown frame round the elevator doors
        lift_door=m("lift_door", (0.22, 0.22, 0.23), 0.4, 0.6),  # [PHOTO 2975_13] 24th St: dark brushed steel doors
        dark=m("dark_concrete", (0.07, 0.07, 0.065), 0.95),
        concrete=m("concrete", (0.47, 0.46, 0.44), 0.9, tex=surf / "concrete.jpg"),
        bench=m("bench_concrete", (0.21, 0.21, 0.20), 0.9, tex=surf / "bench_concrete.jpg"),  # [PHOTO Feb 2019, 2026] mid grey slabs, worn darker than the walls
        # [CABCAM] mid grey slab in station light
        trackbed=m("trackbed", (0.11, 0.11, 0.115), 0.9, tex=D.bed_picture(54)),  # [CABCAM] the subway's brown bed
        beam=m("ceiling_beam", (0.45, 0.40, 0.34), 0.85, tex=surf / "beam_concrete.jpg"),  # [PHOTO] beams and soffits, raw concrete
        raw=m("raw_concrete", (0.42, 0.38, 0.32), 0.85, tex=surf / "raw_concrete.jpg"),  # [PHOTO] the stairs' board-marked sides
        edge_beam=m("edge_beam", (0.09, 0.08, 0.07), 0.9, tex=surf / "edge_beam_concrete.jpg"),  # [CABCAM] the beam over the platform edge, nearly black
        ceiling=m("ceiling_tile", (0.72, 0.68, 0.60), 0.85, tex=surf / "ceiling_tile.jpg"),  # [PHOTO] square ceiling tiles
        floor=m("quarry_tile", (0.48, 0.20, 0.12), 0.2, tex=surf / "quarry_tile.jpg", ior=1.6),  # [PHOTO 2026] polished red quarry tile: the lamps lie in it as broad soft streaks
        coping=m("coping", (0.45, 0.20, 0.13), 0.35, tex=surf / "coping.jpg"),  # [PHOTO] red tile coping at the edge
        grey=m("grey_band", (0.20, 0.20, 0.19), 0.6),  # [PHOTO] concrete band inside the strip
        yellow=m("tactile_yellow", (0.85, 0.65, 0.05), 0.5, tex=surf / "tactile.jpg"),  # [PHOTO]
        door=m("door_tile", (0.2, 0.2, 0.2), 0.5, tex=surf / "door_tile.jpg"),  # [PHOTO] ribbed dark door tile
        edge=m("platform_edge", (0.42, 0.40, 0.37), 0.8, tex=surf / "concrete.jpg"),
        dark_board=m("dark_board", (0.014, 0.014, 0.016), 0.5),  # [PHOTO] 24th_mission 16
        dark_letters=m("dark_letters", (0.62, 0.62, 0.60), 0.5),
        trim=m("black_trim", (0.03, 0.03, 0.03), 0.5),
        grey_metal=m("grey_metal", (0.33, 0.35, 0.38), 0.5),
        conduit=m("conduit_dark", (0.07, 0.065, 0.055), 0.6),  # [CABCAM] painted or sooted nearly black
        steel=m("steel", (0.55, 0.56, 0.58), 0.35),
        stainless=m("stainless", (0.36, 0.38, 0.40), 0.3, 0.4),  # [FILM] the escalator's sides and the elevator: darker than the fittings
        strut=m("strut_galvanised", (0.50, 0.50, 0.48), 0.6, 0.5),  # [PHOTO] hangers and clamps
        paint=m("white_paint", (0.82, 0.82, 0.80), 0.6),
        tube=m("tube", (1.0, 0.96, 0.88), 0.5, emit=L.extras.get("tube_emit", 2.0)),
        cool_lamp=m("tube_cool", (0.85, 0.97, 1.0), 0.5, emit=L.extras.get("tube_emit", 2.0)),
        posters=m("posters", (1, 1, 1), 0.3, tex=tex / "posters.jpg", emit=0.6),  # [FILM-ROWS] posters in the bays
        sign=m("name_sign", (0.80, 0.82, 0.82), 0.5, emit=1.0),  # [PHOTO] the lit face of the station boards
        ink=m("sign_ink", (0.012, 0.013, 0.020), 0.5),
        led=m("led_red", (1.0, 0.08, 0.03), 0.5, emit=2.0),
        red=m("gate_red", (0.75, 0.05, 0.04), 0.5),
        green=m("exit_green", (0.02, 0.45, 0.22), 0.5, emit=0.9),
        liner=m("bore_liner", (0.26, 0.26, 0.25), 0.8, tex=tex / "liner.png"),
        flange=m("bore_flange", (0.55, 0.54, 0.50), 0.6),
        lift_steel=m("lift_steel", (0.30, 0.30, 0.30), 0.3, 0.4, tex=L.data / "tex_proc" / "lift_steel.jpg") if (L.data / "tex_proc" / "lift_steel.jpg").exists() else None,  # [PHOTO] 16th St: mission_lift_door.py
        wall_art=m("wall_art", (0.80, 0.77, 0.66), 0.35, tex=L.data / "tex_proc" / "wall_art.jpg"),  # [FILM] all the island's walls in one picture (mission_wall_art.py)
        nosing=m("stair_nosing", (0.42, 0.26, 0.15), 0.7),  # [PHOTO] paler, worn edges on the red tile steps
        cap=m("parapet_cap", (0.34, 0.305, 0.26), 0.35, 0.3),  # [PHOTO] the broad brushed metal cap of the stairs' parapets
        slats=m("concourse_slats", (0.30, 0.19, 0.12), 0.8),  # [PHOTO] brown slats, seen up the stairs
        glass=m("guard_glass", (0.55, 0.65, 0.62), 0.1, alpha=0.25),
        sign_white=m("sign_white", (0.9, 0.9, 0.88), 0.5, emit=1.0),
        map=m("system_map", (1, 1, 1), 0.4, tex=L.data / "tex_proc" / "system_map.jpg", emit=0.35),  # [DRAWN] station_map_drawn.py
        way_glow=2.0,  # [PHOTO] 16th_mission 8, 13 and 14: the way boards are light boxes, far brighter than the hall
        plate=m("name_plate", (0.80, 0.81, 0.80), 0.4),  # [CABCAM] the white name plates on the walls
        plate_ink=m("name_plate_ink", wall_names.ink(L.key), 0.5),
        room=m("end_room", (0.85, 0.86, 0.85), 0.6, tex=tex / "end_room.jpg"),  # [FILM] white panelled room at the end
        end_left=m("end_wall_left", (0.35, 0.34, 0.32), 0.9, tex=surf / "end_left.jpg"),  # [FILM] past the platform, stopped frame
        end_right=m("end_wall_right", (0.35, 0.34, 0.32), 0.9, tex=surf / "end_right.jpg") if (surf / "end_right.jpg").exists() else None,
        blue_lamp=m("blue_lamp", (0.05, 0.2, 1.0), 0.5, emit=1.5),
    )


# ================================================================ geometry

def vault_profile() -> list[tuple[float, float]]:
    """The cove's (l, u) line, from the pier tops to the flat ceiling over the track."""
    return [(COVE_L + (WALL - COVE_L) * math.cos(t), COVE_FOOT + (CEIL_TRACK - COVE_FOOT) * math.sin(t)) for t in np.linspace(0.0, math.pi / 2, 12)]


def trackway(st: K.Station, M: SimpleNamespace, L: Layout) -> None:
    """Both trackways along the platform: the pier wall with its lit bays, the sill, the cove,
    the ribbed ceiling over the track, the floor, and the space under the platform edge."""
    both = lambda o: K.mirrored(st, o)
    a, b = L.portal_in, L.plat[1] + 0.3
    both(K.sweep(st, "low_wall", [(WALL, FLOOR), (WALL, SILL_LIP)], a, b, M.low_wall, CAB, tile=(4.0, 1.5)))
    both(K.sweep(st, "sill", [(WALL, SILL_LIP), (SILL_FRONT, SILL_LIP), (SILL_FRONT, SILL_U), (BAY_BACK, SILL_U)], a, b, M.sill, CAB, tile=(0.30, 0.30)))
    both(K.sweep(st, "bay_back", [(BAY_BACK, SILL_U), (BAY_BACK, BAY_TOP)], a, b, M.bay, CAB, tile=BAY_TILE))
    both(K.sweep(st, "bay_soffit", [(BAY_BACK, BAY_TOP), (WALL, BAY_TOP)], a, b, M.pier, CAB, tile=(2.0, 2.0)))
    openings = bay_openings(L)
    piers = [(a, openings[0][0])] + [(o0[1], o1[0]) for o0, o1 in zip(openings, openings[1:])] + [(openings[-1][1], b)]
    for i, (p0, p1) in enumerate(piers):  # [FILM] piers between the bays, edges softened as the photos show
        both(K.bevelled(K.box(st, f"pier_{i:02d}", (p0, p1), (BAY_BACK, WALL), (SILL_U, BAY_TOP + 0.02), M.pier, (2.0, 2.0), drop="y- z- z+"), 0.04, 2))
    both(K.sweep(st, "pier_tops", [(WALL, BAY_TOP), (WALL, COVE_FOOT)], a, b, M.pier, CAB, tile=(2.0, 2.0)))
    both(K.sweep(st, "cove", vault_profile(), a, b, M.cove, CAB, tile=(3.0, 3.0)))
    both(K.sweep(st, "track_soffit", [(COVE_L, CEIL_TRACK), (BEAM_TOP_L, CEIL_TRACK)], a, b, M.track_panel, CAB, tile=(3.0, 3.0)))
    first = openings[0][0] - PIER_W / 2  # [FILM] the cross ribs line up with the piers and the platform beams
    rib = K.prism(st, "track_ribs", [(COVE_L, RIB_U), (BEAM_TOP_L, RIB_U), (BEAM_TOP_L, CEIL_TRACK), (COVE_L, CEIL_TRACK)],
                  (first - RIB_T / 2, first + RIB_T / 2), M.soffit, tile=(1.0, 1.0))
    both(K.array(rib, int((b - first) / BAY_PITCH) + 1, BAY_PITCH))
    # [CABCAM] four thick, nearly black conduits under the ribs over the track, on a hanger at every rib (24th St, 2Kqd
    # 143.5 s: at the nearest rib they sit at l 0.41, 0.17, -0.20 and -0.61 and u 4.16, about 0.10 m thick)
    if L.extras.get("ceiling_pipes"):
        for piece in track_pipes(st, M, (a, b), first):
            both(piece)
    else:
        for piece in D.trapeze_conduits(st, "track_conduit", (a, b), (-0.70, 0.50), CEIL_TRACK, 4.16, (-0.61, -0.20, 0.17, 0.41),
                                        M.conduit, M.strut, radius=0.05, pitch=BAY_PITCH):
            both(piece)
    # No lamps over the track: the 2025 Cab Cam (2Kqd 143.5 s at 24th St, 155.0 s at 16th St) shows only
    # galvanised trapeze angles and conduit there, so the lit fittings once modelled here are gone
    both(D.trackbed(st, "track_floor", (a, b), (WALL, RECESS), FLOOR, M.trackbed, picture=True))
    plat = L.plat
    both(D.coping(st, "edge_face", plat, EDGE, PLAT, FACE_BOT, M.edge, CAB))
    both(K.sweep(st, "edge_underside", [(EDGE + 0.03, FACE_BOT), (RECESS, FACE_BOT)], *plat, M.dark, (1.9, 0.0)))
    for piece in D.refuge_conduits(st, "refuge_conduit", plat, RECESS, (0.05, 0.30), M.dark, M.dark):  # in the refuge shadow, as the film shows it
        both(piece)
    both(K.sweep(st, "refuge_wall", [(RECESS, FACE_BOT), (RECESS, FLOOR)], *plat, M.dark, CAB))


def track_pipes(st: K.Station, M: SimpleNamespace, s: tuple, first_rib: float) -> list:
    """[CABCAM] 16th St, both 2025 stopped frames, scaled on the 1.2 m hangers: over the track two thick black pipes, a thinner
    one and three thin ones by the vault, on a hanger under every rib, whose faces carry a galvanised plate."""
    out = D.trapeze_conduits(st, "track_conduit", (first_rib - BAY_PITCH / 2, s[1]), (-0.70, 0.50), CEIL_TRACK, 4.16, (), M.conduit, M.strut, pitch=BAY_PITCH)
    out += [K.pipe(st, f"track_conduit_{i}", [(st.x(s[0]), l, 4.16 + r), (st.x(s[1]), l, 4.16 + r)], r, M.conduit)
            for i, (l, r) in enumerate(((0.13, 0.065), (-0.12, 0.065), (-0.32, 0.038), (-0.54, 0.02), (-0.60, 0.02), (-0.66, 0.02)))]
    plate = K.box(st, "rib_plate", (first_rib - RIB_T / 2 - 0.01, first_rib + RIB_T / 2 + 0.01), (-0.42, 0.40), (RIB_U + 0.03, RIB_U + 0.15), M.strut)
    return out + [K.array(plate, int((s[1] - first_rib) / BAY_PITCH) + 1, BAY_PITCH)]


def hall_pipes(st: K.Station, M: SimpleNamespace, L: Layout) -> None:
    """[PHOTO January 2026, 16th St] steel conduits along the inside of both edge beams, on brackets of strut channel, and the
    dark air grilles between the lamps. [GUESS] the conduits pass through the cross beams, which are as deep as the edge beams here."""
    p0, p1 = L.plat
    first, count = cross_beams(L)
    arm = K.box(st, "hall_bracket", (first + 1.0, first + 1.041), (BEAM_IN, BEAM_IN + 0.33), (4.09, 4.131), M.strut, drop="y-")
    K.mirrored(st, K.array(arm, count - 1, BAY_PITCH))
    for i, (l, u, r) in enumerate(((0.13, 4.066, 0.024), (0.24, 4.066, 0.024), (0.03, 4.17, 0.0135), (0.03, 4.215, 0.0135), (0.03, 4.26, 0.0135))):
        K.mirrored(st, K.pipe(st, f"hall_conduit_{i}", [(st.x(p0), BEAM_IN + l, u), (st.x(p1), BEAM_IN + l, u)], r, M.strut))
    for k in range(0, count - 1):
        s = first + (k + 0.5) * BAY_PITCH
        if middle_lamp(L, s):  # none inside the walls
            K.box(st, f"air_grille_{k}", (s - 0.30, s + 0.30), (CENTRE - 0.92, CENTRE - 0.60), (CEIL_PLAT - 0.012, CEIL_PLAT), M.dark, drop="z+")


def platform(st: K.Station, M: SimpleNamespace, L: Layout) -> None:
    """Floor, edge strip, the edge beam with the station's name, and the beamed ceiling."""
    both = lambda o: K.mirrored(st, o)
    p0, p1 = L.plat
    both(K.sweep(st, "floor", [(CENTRE, PLAT), (GREY_IN, PLAT)], p0, p1, M.floor, HALL, tile=TILE_REPEAT))
    both(K.sweep(st, "grey_band", [(GREY_IN, PLAT), (TACTILE_IN, PLAT)], p0, p1, M.grey, HALL))
    both(K.sweep(st, "coping", [(COPING, PLAT), (EDGE, PLAT)], p0, p1, M.coping, HALL, tile=(0.30, 0.15)))
    # Door tiles and decals where a stopped Fleet of the Future train's doors open (station_details.boarding_marks),
    # not on the 35 ft grid the film and the older photos show: that grid was laid out for the legacy two-door cars.
    D.both_faces(st, (p0, p1), D.island_middle(L.centerline_name), CENTRE,  # the far face's own stop
                 lambda tag, s: D.boarding_marks(st, f"tactile{tag}", L.centerline_name, s, DOOR_TILE, TACTILE_IN, TACTILE_OUT, PLAT, M.yellow, M.door, HALL))
    # the edge beam: a sloped face to the track, then its soffit, with the name boards under it
    both(K.sweep(st, "edge_beam_face", [(BEAM_FOOT_L, BEAM_SOFFIT), (BEAM_TOP_L, CEIL_TRACK)], p0, p1, M.edge_beam, CAB, tile=(3.0, 3.0)))
    name_boards(st, M, L)
    both(K.sweep(st, "edge_beam_soffit", [(BEAM_FOOT_L, BEAM_SOFFIT), (BEAM_IN, BEAM_SOFFIT)], p0, p1, M.edge_beam, HALL, tile=(3.0, 3.0)))
    both(K.sweep(st, "edge_beam_inside", [(BEAM_IN, BEAM_SOFFIT), (BEAM_IN, CEIL_PLAT)], p0, p1, M.beam, HALL, tile=(2.0, 2.0)))
    both(K.sweep(st, "ceiling", [(BEAM_IN, CEIL_PLAT), (CENTRE, CEIL_PLAT)], p0, p1, M.ceiling, HALL, tile=(1.2, 1.2)))
    first, count = cross_beams(L)
    beam = K.prism(st, "cross_beams", [(BEAM_IN, BEAM_SOFFIT), (2 * CENTRE - BEAM_IN, BEAM_SOFFIT), (2 * CENTRE - BEAM_IN, CEIL_PLAT), (BEAM_IN, CEIL_PLAT)],
                   (first - CROSS_W / 2, first + CROSS_W / 2), M.beam, tile=(2.0, 2.0))
    K.array(beam, count, BAY_PITCH)
    fitting = dict(length=FIXTURE_LEN, pitch=BAY_PITCH, width=0.38, depth=0.10)
    last = first + (count - 1) * BAY_PITCH + (BAY_PITCH - FIXTURE_LEN) / 2 + 0.01  # one fitting in each of the count - 1 bays
    for row in FIXTURE_ROWS:  # [FILM] a fluorescent fitting in every bay of the ceiling, three rows
        if row != CENTRE:
            D.fluorescent(st, f"fixture_{row:.1f}", (first, last), row, CEIL_PLAT, M.paint, M.tube, **fitting)
    for k in range(count - 1):  # the middle row stops at the walls and the openings
        a = first + k * BAY_PITCH
        if middle_lamp(L, a + BAY_PITCH / 2):
            D.fluorescent(st, f"fixture_mid_{k}", (a, a + BAY_PITCH - 0.01), CENTRE, CEIL_PLAT, M.paint, M.tube, **fitting)
    if L.extras.get("ceiling_pipes"):
        hall_pipes(st, M, L)
    for tag, s, a, b in (("in", p0, p0 - 0.3, p0), ("out", p1, p1, p1 + 0.3)):  # close the platform hall over the track ends
        both(K.box(st, f"hall_gable_{tag}", (a, b), (BEAM_TOP_L, BEAM_IN), (BEAM_SOFFIT, CEIL_TRACK), M.beam))
        both(K.box(st, f"hall_gable_top_{tag}", (a, b), (BEAM_IN, CENTRE), (CEIL_PLAT, CEIL_TRACK), M.beam))


def cross_beams(L: Layout) -> tuple[float, int]:
    """The middle of the first beam across the platform's ceiling, and how many there are, a bay apart."""
    p0, p1 = L.plat
    first = bay_openings(L)[0][0] - PIER_W / 2
    first -= math.ceil((first - p0) / BAY_PITCH) * BAY_PITCH
    first += BAY_PITCH * (first < p0 + 0.3)
    return first, int((p1 - 0.3 - first) / BAY_PITCH) + 1


def in_cross_beam(L: Layout, s: float) -> bool:
    off = (s - cross_beams(L)[0]) % BAY_PITCH
    return min(off, BAY_PITCH - off) < CROSS_W / 2 + 0.06


def middle_lamp(L: Layout, s: float) -> bool:
    """Whether the middle row has a fitting centred at s."""
    import mission_climbs  # here, since that module takes its measures from this one
    return mission_climbs.lamp_free(L.climbs, s - FIXTURE_LEN / 2, s + FIXTURE_LEN / 2)


def name_boards(st: K.Station, M: SimpleNamespace, L: Layout) -> None:
    """The station's name on a dark board under each edge beam in every second bay, read from the island:
    its left end is at the higher s on this side and at the lower s across the island."""
    w = dark_boards.BOARDS[L.words].wide * IN
    # [CABCAM] f0330 and f0354: one over the bay beside the north stop, the 33rd, and the next two bays on
    for i, (s0, s1, _) in enumerate(bay_openings(L)[0::NAME_BOARD_BAYS]):
        c = (s0 + s1) / 2
        if not L.plat[0] + w < c < L.plat[1] - w:
            continue
        under = float(np.interp(NAME_BOARD_L, (BEAM_TOP_L, BEAM_FOOT_L), (CEIL_TRACK, BEAM_SOFFIT)))
        for tag, l, inward in (("near", NAME_BOARD_L, 1), ("far", 2 * CENTRE - NAME_BOARD_L, -1)):
            dark_boards.board(st, M, L.words, f"name_board_{i}_{tag}", c, l, NAME_BOARD_TOP, (inward,), hang=under)


def bays(st: K.Station, M: SimpleNamespace, L: Layout) -> None:
    """[FILM] a poster in every bay with a sign or advert, its colours from the film (posters.jpg),
    up to extras "posters_before"; [CABCAM] the 2025 stopped frames show the bays before the north
    stop bare. The white name plates in the far wall's bays at extras "wall_signs"."""
    for s in L.extras.get("wall_signs", ()):  # [CABCAM] beside the southbound stop
        wall_names.plate(st, L.key, f"wall_plate_{s:.0f}", s, 2 * CENTRE - BAY_BACK, WALL_PLATE_TOP, -1, M)
    for i, (s0, s1, kind) in enumerate(bay_openings(L)):
        if kind == "-" or s1 > L.extras.get("posters_before", math.inf):
            continue
        c = (s0 + s1) / 2
        K.box(st, f"poster_frame_{i:02d}", (c - 0.80, c + 0.80), (BAY_BACK, BAY_BACK + 0.03), (1.55, 2.75), M.trim)
        K.picture(st, f"poster_{i:02d}", (st.x(c + 0.74), BAY_BACK + 0.035, 2.69), (-1.48, 0, 0), (0, 0, -1.08), M.posters, uv=poster_uv(i))


POSTER_GRID = 8  # posters.jpg is an 8 x 8 grid of slots, slot i for bay i


def poster_uv(i: int) -> tuple[float, float, float, float]:
    x, y = i % POSTER_GRID, i // POSTER_GRID
    return (x + 0.02) / POSTER_GRID, 1 - (y + 0.98) / POSTER_GRID, (x + 0.98) / POSTER_GRID, 1 - (y + 0.02) / POSTER_GRID


def approach(st: K.Station, M: SimpleNamespace, L: Layout) -> None:
    """From where the tunnel kit's bore ends to the platform: the headwall with the bore cut
    through it [FILM portal position], and the walkway and steps up to the platform."""
    # the tunnel kit's own bore runs up to the headwall (tunnel_common.RINGS_TO_HEADWALL): a stub
    # built here had a plainer lining and baked darker than the kit's rings either side
    assert TK["RINGS_TO_HEADWALL"].get(L.centerline_name) == L.portal_in, "the kit's bore must end at this headwall"
    # the headwall, built for our half and mirrored, so the other track's bore is open too: one wall
    # across both closed the southbound trains' way
    K.mirrored(st, K.headwall(st, TK, "headwall_in", L.portal_in, (WALL - 0.6, CENTRE), (FLOOR, CEIL_TRACK + 0.4), M.concrete))
    walk_top, walk_edge = TK["WALK_TOP"], TK["WALK_EDGE"]
    a, b = L.portal_in + 0.2, L.plat[0]
    if b - a > 0.1:
        # for both tracks: without the far one a southbound cab looked down into nothing there
        K.mirrored(st, K.box(st, "walk_in", (a, b), (walk_edge, CENTRE), (FLOOR, walk_top), M.concrete, (3.0, 3.0), drop="z-"))
        K.mirrored(st, K.box(st, "step_in", (b - min(0.6, b - a), b), (walk_edge, CENTRE), (walk_top, walk_top + 0.17), M.concrete, (3.0, 3.0)))
        K.box(st, "end_wall_in", (a, b), (CENTRE - 0.01, CENTRE), (walk_top, CEIL_TRACK), M.concrete, (3.0, 3.0))
        # the roof goes on over the end of the platform: it was open to the sky from here
        K.mirrored(st, K.sweep(st, "roof_in", [(BEAM_TOP_L, CEIL_TRACK), (CENTRE, CEIL_TRACK)], L.portal_in, b, M.soffit, HALL, tile=(3.0, 3.0)))
    gate(st, M, L.plat[0], +1)


def end_wall(st: K.Station, M: SimpleNamespace, L: Layout, a: float, box_end: float) -> None:
    """The north end of the station: from the platform's end to a, a wall with the box tunnel's opening in it
    [KIT section], built for our half and mirrored, so that the southbound trains have theirs; and the box's
    floor as far as box_end."""
    p1 = L.plat[1]
    left, right, top = TK["BOX_LEFT"], TK["BOX_RIGHT"], TK["BOX_TOP"]
    for name, s, l, u in (("top", (p1 + 0.3, a), (WALL - 0.6, CENTRE), (top, CEIL_TRACK + 0.4)), ("right", (p1 + 0.3, a), (WALL - 0.6, right), (FLOOR, top)),
                          ("left", (p1, a), (left, CENTRE), (FLOOR, top))):
        K.mirrored(st, K.box(st, f"end_wall_{name}", s, l, u, M.concrete, (3.0, 3.0)))
    # the box is wider than the trackway and higher than its vault's foot, so a lip closes the step between them, seen
    # by trains that come in from the north
    vault = [(WALL, FLOOR), *vault_profile(), (right, CEIL_TRACK), (right, FLOOR)]
    K.mirrored(st, K.prism(st, "end_wall_lip", vault, (p1 + 0.3, a - 0.01), M.concrete, drop_top=False, tile=(3.0, 3.0)))
    K.mirrored(st, K.box(st, "sill_end", (p1 + 0.3, a - 0.01), (WALL - 0.02, SILL_FRONT), (SILL_LIP, SILL_U), M.sill))
    bed = [*D.trackbed_profile(WALL, RECESS, FLOOR), (RECESS, FLOOR - 0.05), (WALL, FLOOR - 0.05)]
    K.mirrored(st, D.lay_bed_picture(st, K.prism(st, "bed_end", bed, (p1 + 0.3, a), M.trackbed, drop_top=False)))
    # the walkway's end under the steps: it closes the recess below the platform's edge
    K.box(st, "walk_out", (p1, a), (TK["WALK_EDGE"], left), (FLOOR, TK["WALK_TOP"]), M.concrete, (3.0, 3.0), drop="z-")
    K.sweep(st, "box_floor", [(right, FLOOR), (TK["WALK_EDGE"], FLOOR)], a, box_end, M.dark, (0.0, 3.0))


def gate(st: K.Station, M: SimpleNamespace, s: float, sign: int) -> None:
    """The white gate across the platform end near the edge, with its red DANGER plate [FILM: it
    spans l 1.94 to 2.93 and stands 0.97 m high in 4K frame 34420]."""
    import platform_end_exits as X  # The barred gate with its track-side corner cut, as in BART's 2025 Cab Cam
    x = st.x(s + sign * 0.05)
    l0, l1 = 1.94, 2.93
    # Every part mirrored, so the southbound platform has its gate too (it had none)
    for o in X.bar_gate(st, f"gate_{s:.0f}", s + sign * 0.05, l0, l1, PLAT, PLAT + 0.97, M.paint):  # the film's height here
        K.mirrored(st, o)
    K.mirrored(st, K.box(st, f"gate_plate_{s:.0f}", (s + sign * 0.05 - 0.01, s + sign * 0.05 + 0.01), (l0 + 0.25, l0 + 0.70), (PLAT + 0.45, PLAT + 0.75), M.paint))
    for j, (line, h) in enumerate((("DANGER", 0.06), ("ELECTRIC 3RD RAIL", 0.025), ("DO NOT ENTER", 0.025))):
        t = K.text(st, f"gate_text_{s:.0f}_{j}", line, h, M.red, font=SAFETY_FONT, crisp=True)
        t.location = (x + sign * 0.015, l0 + 0.475, PLAT + 0.66 - j * 0.065)  # on the face read from the platform
        t.rotation_euler = (math.pi / 2, 0, math.pi / 2 if sign > 0 else -math.pi / 2)
        K.mirrored(st, t)


# ================================================================ lights for the bake

def bake_lights(st: K.Station, L: Layout) -> None:
    """Real lamps at the fixtures for the Cycles bake (never exported)."""
    # lamp powers tuned on the dark photo crops; a station with procedural surfaces may set its own
    # (extras "bay_lamp_w", "fixture_lamp_w") once its calibration finds the light, not the materials, off
    # BAKE_ONLY=<group> bakes one lamp group (fixtures, bays or edge; "none" for none of them) with the
    # others at 0 W. Lamps outside the groups stay on in every bake, so a group's own light on a surface
    # is its bake minus the "none" bake, and a calibration can fit the groups together
    only = os.environ.get("BAKE_ONLY")
    on = lambda group, w: w if only in (None, group) else 0.0
    bay_w = on("bays", L.extras.get("bay_lamp_w", 260.0))
    fix_w = on("fixtures", L.extras.get("fixture_lamp_w", 260.0))
    edge_w = on("edge", L.extras.get("edge_lamp_w", 25.0))
    p0, p1 = L.plat
    for i, (s0, s1, kind) in enumerate(bay_openings(L)):
        if kind == "-":
            continue
        for side, (l, back) in enumerate(((WALL - 0.08, BAY_BACK), (2 * CENTRE - WALL + 0.08, 2 * CENTRE - BAY_BACK))):
            # a hidden tube along the top front of each bay washes its back wall
            K.bake_lamp(st, f"L_bay_{i}_{side}", "AREA", (st.x((s0 + s1) / 2), l, BAY_TOP - 0.08), bay_w,
                        WARM if kind == "w" else COOL, shape="RECTANGLE", size=s1 - s0 - 0.3, size_y=0.12)
    first = bay_openings(L)[0][0] - PIER_W / 2
    s = first + BAY_PITCH / 2
    while s < p1:
        if s > p0:
            for row in (r for r in FIXTURE_ROWS if r != CENTRE or middle_lamp(L, s)):
                K.bake_lamp(st, f"L_fix_{s:.0f}_{row:.1f}", "AREA", (st.x(s), row, CEIL_PLAT - 0.12), fix_w, HALL_LIGHT,
                            shape="RECTANGLE", size=FIXTURE_LEN, size_y=0.3)
                # [CABCAM] f0330: the ceiling round a fitting is bright, since its lens glows to the sides as well
                K.bake_lamp(st, f"L_fix_{s:.0f}_{row:.1f}_glow", "POINT", (st.x(s), row, CEIL_PLAT - 0.45), fix_w * GLOW_SHARE, HALL_LIGHT, shadow_soft_size=0.3)
            # The platform hall's light spills past the edge beam onto the track ceiling, the cove and the bed.
            # This lamp beside the beam, over the track, stands for that spill (no fitting there; the bake's few bounces
            # carry too little of it). At 24th St the joint fit gives the track side's light to it: with the
            # trapeze lamps the fit was 4.0 levels, with this lamp alone 4.7
            # One over each track: with the near one alone the southbound vault and piers baked to murk.
            # At 0.2 m under the soffit it makes that ten times too bright [CABCAM f0330, f0354].
            for side, l in enumerate((SPILL[0], 2 * CENTRE - SPILL[0])):
                K.bake_lamp(st, f"L_edge_{s:.0f}_{side}", "POINT", (st.x(s), l, SPILL[1]), edge_w, HALL_LIGHT, shadow_soft_size=0.4)
        s += BAY_PITCH


# ================================================================ stages

def build(L: Layout, station_specific) -> K.Station:
    """Model the station; station_specific(st, M) adds what only that station has (its far end)."""
    K.reset_datablocks(L.key, L.title)
    s_begin, s_end = gap(L)
    st = K.Station(L.key, L.title, s_begin, s_end)
    st.mirror.location = (0.0, CENTRE, 0.0)
    import mission_climbs as MC  # here, since that module takes its measures from this one
    M = materials(L)
    trackway(st, M, L)
    platform(st, M, L)
    bays(st, M, L)
    log("cut", C.cut_openings(st, MC.openings(L.climbs)), "objects for the stairs and the escalator")
    MC.build(st, M, L)
    approach(st, M, L)
    station_specific(st, M)
    bake_lights(st, L)
    cam = K.cab_camera(st, L.cam)
    K.cab_at(st, cam, L.plat[0] + 60.0)
    log(f"{L.key}: modelled {len(st.coll.objects)} objects")
    return st


def export(L: Layout, chunks: list, out: str | None = None) -> dict:
    """out: a .glb path for a trial build, to look at before it goes into the game's assets."""
    if not out and os.environ.get("EXPORT_DIR"):  # the same for a BAKE_ONLY run
        out = str(Path(os.environ["EXPORT_DIR"]) / f"{L.key}.glb")
    glb = Path(out) if out else ROOT / "assets" / "sf" / "stations" / f"{L.key}.glb"
    res = K.export_glb(chunks, glb, D.JPEG_QUALITY)
    if out:
        log(f"wrote {glb}: {json.dumps(res)}")
        return res
    s_begin, s_end = gap(L)
    manifest = ROOT / "assets" / "sf" / "models.d" / f"station_{L.key}.json"
    manifest.write_text(json.dumps({"url": f"sf/stations/{L.key}.glb", "kind": "station", "name": L.name,
                                    "s0": round(s_begin, 2), "s1": round(s_end, 2)}, indent=1) + "\n")
    assert res["triangles"] < 300_000 and res["mb"] < 40, res
    log(f"wrote {glb}: {json.dumps(res)}")
    return res


def texel_share(st: K.Station, even: bool):
    """Lightmap texels per square metre: the concourse over the ceiling is seen from afar, so a quarter; on a small
    lightmap (not even) the half of the station beyond the island gets less too."""
    return lambda c: (0.25 if c.z - float(st.rail_drop(c.x)) > CEIL_TRACK + 0.1 else 1.0) * (1.0 if even or c.y < CENTRE else 0.3)


def run(L: Layout, station_specific, reference: tuple[str, ...], argv: list[str]) -> None:
    """The command line of a station script: stages model, export, shots, save, sheet (or all), and
    a path ending in .glb to write the model there instead."""
    args = argv[argv.index("--") + 1:] if "--" in argv else argv[1:]
    out = next((a for a in args if a.endswith(".glb")), None)
    stages = {a for a in args if not a.startswith("--") and a != out} or {"all"}
    want = lambda s: s in stages or "all" in stages
    shots_dir = L.data / "shots"
    if "sheet" in stages:
        pairs = [(Path(a), Path(b), c) for a, b, c in json.loads((shots_dir / "pairs.json").read_text())]
        K.side_by_side(pairs, shots_dir / f"{L.key}_compare.jpg", width=480)
        log("sheet", shots_dir / f"{L.key}_compare.jpg")
    if bpy is None or not ({"model", "export", "shots", "save", "all"} & stages):
        return
    bpy.ops.wm.read_factory_settings(use_empty=True)
    K.reference_track(reference)
    st = build(L, station_specific)
    if "--gpu" in argv:  # the Metal GPU (blender/cycles_gpu.py); CPU by default, a GPU bake can peak near 8 GB
        from cycles_gpu import use_gpu
        use_gpu(bpy.context.scene)
    # Lightmap size per chunk: 512 px by default. A station can ask for more, and then spreads it evenly over both halves, since the outside view sees both.
    size = L.extras.get("lightmap_size", 512)
    chunks = K.bake_chunks(st, list(L.chunks), L.data / "bake", bake="--no-bake" not in argv,
                           weight=texel_share(st, even=size >= 2048), gain=L.extras.get("bake_gain", 1.0),
                           size=size, samples=L.extras.get("lightmap_samples", 32), blur=L.extras.get("lightmap_blur", 4), bend=True, light_only=True, min_used=0.2,
                           merge=True,  # fewer draw calls (K.merge_plain_materials)
                           rotate=False)  # turned islands came out 16 times squashed
    if want("export"):
        export(L, chunks, out)
    if want("shots"):
        pairs = K.film_shots(st, L.cam, film_timing(L), list(L.shot_frames), L.film_stop, shots_dir)
        (shots_dir / "pairs.json").write_text(json.dumps([[str(a), str(b), c] for a, b, c in pairs]))
        log("renders in", shots_dir, "; make the sheet with: python3 blender/build_station_<key>.py sheet")
    if want("save"):
        K.save_blend(st, L.data / f"{L.key}.blend")


if __name__ == "__main__":  # self-check, plain Python: python3 blender/station_kit_mission.py
    import importlib
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    for key in ("16th_mission", "24th_mission"):
        L = importlib.import_module(f"build_station_{key}").LAYOUT
        s_begin, s_end = gap(L)
        openings = bay_openings(L)
        assert TK["RINGS_TO_HEADWALL"][L.centerline_name] == L.portal_in, key  # the kit's bore ends at the headwall
        assert s_begin < L.portal_in < L.plat[0] < openings[0][0] and openings[-1][1] < L.plat[1] + 0.5 < s_end, key
        assert abs(L.door_0 + (len(L.door_marks) - 1) * DOOR_PITCH - (L.s_stop - (L.s_stop - L.door_marks[-1]) * L.stretch)) < 1e-6
        assert L.plat[0] < L.door_0 - DOOR_TILE and L.door_0 + 19 * DOOR_PITCH + DOOR_TILE / 2 < L.plat[1], key
        assert all(a < b for a, b in zip(L.chunks, L.chunks[1:])) and abs(L.chunks[0] - s_begin) < 0.01 and abs(L.chunks[-1] - s_end) < 0.01, key
        assert len(openings) <= POSTER_GRID ** 2
        print(f"{key}: gap {s_begin:.2f} to {s_end:.2f}, {len(openings)} bays, first door tile {L.door_0:.2f}, stretch {L.stretch:.4f}")
    assert all(BEAM_IN < row < 2 * CENTRE - BEAM_IN for row in FIXTURE_ROWS)  # under the platform ceiling, not in a beam
    # the name boards hang below the beam's soffit on its track side, clear of the cars (1.6 m either way, 3.2 m high)
    assert 3.3 < NAME_BOARD_TOP - 10 * IN < BEAM_SOFFIT and NAME_BOARD_L + dark_boards.HALF < BEAM_FOOT_L
    print("station_kit_mission self-check passed")
