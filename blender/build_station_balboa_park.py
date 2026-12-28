"""Balboa Park station, as seen from the cab of an East Bay-bound train, built in Blender.

What it makes: the station from 20 m before the platform to 20 m past it: both trackways, the island platform, the
deck over its southern part with the concourse on top of it, the open cut over its northern part, stairs, escalators,
lift, signs and fixtures, and the box sections where the tunnel model takes over. Its lighting is baked in (the
station's lamps, the sky and the sun), and it is exported as assets/sf/stations/balboa_park.glb.
The method is in docs/station-modelling.md; this file follows build_station_montgomery.py.

Its parts: balboa_dims.py (every measurement, with its source), balboa_climbs.py (the ways up), balboa_concourse.py
and balboa_hall.py (what they lead to), balboa_fittings.py (signs, seats, lamps, the emergency stair), balboa_signs.py (the sign image).

How to run it, headless (one Blender at a time):
  python3 blender/balboa_park_textures.py                   # adverts and photo credits (plain Python)
  python3 blender/procedural_textures.py balboa_park        # concrete, stone, pavers
  python3 blender/balboa_signs.py                           # the sign image
  /Applications/Blender.app/Contents/MacOS/Blender --background --python blender/build_station_balboa_park.py -- export
  python3 blender/build_station_balboa_park.py sheet   # the film-beside-render comparison sheet
Stages: model, export, shots, save (or all). --no-bake skips the lighting bake; --relight re-exposes the last bake
with a new BAKE_GAIN instead of baking again (minutes instead of 20). --out some/where.glb writes the model there
and keeps its lightmaps beside it, so nothing in assets/ or in the last bake changes.

The platform is drawn at 1.07 m over the rail and 1.69 m from the track. After a bake it is moved to BART's 0.991 m and
1.616 m (data/stations/platform_fit/fit.py); without that step the doors stand too far from the edge.

Reads assets/sf/centerline.json, data/lidar/corridor_grids.npz (pipeline/lidar_grids.py) for the ground behind the
walls, data/above_ground/sky/mud_road_puresky_2k.hdr for the daylight, and the textures in data/stations/balboa_park/.
Where the numbers come from ([FILM], [LIDAR], [PHOTO], [PLAN] and so on) is explained in balboa_dims.py.
"""
from __future__ import annotations

import json
import math
import os
import re
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import balboa_climbs as W  # noqa: E402
import balboa_concourse as N  # noqa: E402
import balboa_fittings as T  # noqa: E402
import balboa_hall as H  # noqa: E402
import balboa_signs as G  # noqa: E402
import station_concourse as C  # noqa: E402
import station_film as F  # noqa: E402
import station_details as D  # noqa: E402
import station_kit as K  # noqa: E402
import wall_names  # noqa: E402
from balboa_dims import (  # noqa: E402
    BEAM_BOT, BEAM_PITCH_DECK, BEAM_TOP, BEAMS_OPEN, BOX_L, BOX_LAMP, BOX_R, SOUTH_LAMP, BOX_TOP, CAN_BOT, CAN_IN, CAN_OUT, CAN_TOP, CAP_OUT,
    CAST_TILE, CEIL, CEIL_BEAM, CENTRE, CHUNKS, CONCRETE_TILE, DECK_END, DECK_START, DECK_TOP, DECK_UNDER, DOOR_TILE, EDGE, FACE_BOT, FLOOR,
    BAND_EVERY, BAND_WIDE, GAUGE, HALL_END, LOW_FROM, OTHER, OUT_TILE, PAVER_TILE, PIER_OUT, PLAT, PLAT_0, PLAT_1, PLINTH_TOE, PLINTH_TOP, POLES, PORTAL_N, PORTAL_S, RECESS,
    S_BEGIN, S_END, SLOPE_TOP, SOFFIT, STONE, STONE_TILE, TACTILE, THIRD, TOP_BACK, UPPER, WALK, WALK_EDGE, WALL, WALL_TOP)
from station_baking import Steps, save_layout, take_layout  # noqa: E402
from station_kit import IN, ROOT  # noqa: E402
from station_modelling import street_copy  # noqa: E402

try:
    import bmesh
    import bpy
    from mathutils import Matrix
except ImportError:  # the comparison sheet runs in system Python
    bpy = None

KEY, TITLE = "balboa_park", "Station: Balboa Park"
DATA = ROOT / "data" / "stations" / "balboa_park"
TEX, REF, SHOTS, BAKE = DATA / "tex", DATA / "ref", DATA / "shots", DATA / "bake"
PROC = DATA / "tex_proc"  # procedural surfaces, blender/proc_balboa_park.py
GLB = ROOT / "assets" / "sf" / "stations" / "balboa_park.glb"
MANIFEST = ROOT / "assets" / "sf" / "models.d" / "station_balboa_park.json"
LIDAR = ROOT / "data" / "lidar" / "corridor_grids.npz"
OUT = Path(sys.argv[sys.argv.index("--out") + 1]).resolve() if "--out" in sys.argv else None  # a trial model's own place
if OUT:
    BAKE = OUT.parent / f"{KEY}_bake"
SKY = ROOT / "data" / "above_ground" / "sky" / "mud_road_puresky_2k.hdr"  # Poly Haven, CC0; the sim's sky too
CAM = F.FilmCamera()  # [FILM] the stretch's default principal point; not re-measured here

CAB, HALL = (0.5, 2.0), (CENTRE, 2.5)  # where surfaces are looked at from


def log(*a: object) -> None:
    print("[balboa park]", *a, flush=True)


# ================================================================ lidar ground behind the walls

def ground_behind(st: K.Station, s_values: np.ndarray, l: float) -> np.ndarray:
    """Bare-earth height above our rail at (s, l), from the lidar grid, smoothed over 6 m along
    the track (fences and parked cars are not in the ground class, but its holes are filled)."""
    g = np.load(LIDAR)
    ground, x0, y0, cell = g["ground"], float(g["x0"]), float(g["y0"]), float(g["cell"])
    out = []
    for s in s_values:
        p, q = st.at(s), st.at(s + 1.0)
        t = (q - p)[:2] / np.linalg.norm((q - p)[:2])
        e, n = p[:2] + l * np.array([-t[1], t[0]])
        fx, fy = (e - x0) / cell, (n - y0) / cell
        i, j = int(fy), int(fx)
        a, b = fy - i, fx - j
        h = (ground[i, j] * (1 - a) * (1 - b) + ground[i, j + 1] * (1 - a) * b
             + ground[i + 1, j] * a * (1 - b) + ground[i + 1, j + 1] * a * b)
        out.append(float(h) - p[2])
    k = np.ones(4) / 4  # s_values are 2 m apart
    return np.convolve(np.pad(np.array(out), 2, mode="edge"), k, mode="same")[2:-2]


# ================================================================ modelling helpers

def boxes(st: K.Station, name: str, items: list[tuple], mat, tile: tuple[float, float] = (1.0, 1.0), crisp: bool = False,
          bottoms: bool = False) -> "bpy.types.Object":
    """Many axis-aligned boxes (s0, s1, l0, l1, u0, u1) in one mesh; their bottoms only when they
    are seen from below (beams), since a box standing on the floor never shows its underside."""
    bm = bmesh.new()
    for s0, s1, l0, l1, u0, u1 in items:
        made = bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation((st.x((s0 + s1) / 2), (l0 + l1) / 2, (u0 + u1) / 2))
                                     @ Matrix.Diagonal((s1 - s0, l1 - l0, u1 - u0, 1.0)))
        faces = {f for v in made["verts"] for f in v.link_faces}
        for f in faces:
            f.normal_update()
        if not bottoms:
            bmesh.ops.delete(bm, geom=[f for f in faces if f.normal.z < -0.9], context="FACES")
    K.uv_box(bm, tile)
    return K.mesh_object(st, name, bm, [mat], crisp)


def sweep_varying(st: K.Station, name: str, s_values: np.ndarray, profiles: list[list[tuple[float, float]]], mat,
                  toward: tuple[float, float], tile: tuple[float, float] = (1.0, 1.0)) -> "bpy.types.Object":
    """Like station_kit.sweep, but the (l, u) cross-section changes along the track: profiles[i]
    is the section at s_values[i], all with the same number of points."""
    bm = bmesh.new()
    uvl = bm.loops.layers.uv.new("UVMap")
    rings = [[bm.verts.new((st.x(s), l, u)) for l, u in prof] for s, prof in zip(s_values, profiles)]
    for (s0, r0, p0), (s1, r1, p1) in zip(zip(s_values, rings, profiles), list(zip(s_values, rings, profiles))[1:]):
        d0 = np.r_[0.0, np.cumsum([math.dist(a, b) for a, b in zip(p0, p0[1:])])]
        d1 = np.r_[0.0, np.cumsum([math.dist(a, b) for a, b in zip(p1, p1[1:])])]
        for k in range(len(p0) - 1):
            f = bm.faces.new((r0[k], r0[k + 1], r1[k + 1], r1[k]))
            for lp, uv in zip(f.loops, ((s0, d0[k]), (s0, d0[k + 1]), (s1, d1[k + 1]), (s1, d1[k]))):
                lp[uvl].uv = (uv[0] / tile[0], uv[1] / tile[1])
    K.face_toward(bm, toward)
    return K.mesh_object(st, name, bm, [mat])


# ================================================================ materials

def materials() -> SimpleNamespace:
    m = K.material
    return SimpleNamespace(
        concrete=m("concrete", (0.48, 0.46, 0.41), 0.9, tex=PROC / "concrete.jpg"),  # [PHOTO] board-formed concrete, drawn
        cast=m("cast_concrete", (0.48, 0.46, 0.41), 0.9, tex=PROC / "cast.jpg"),  # [CABCAM] smooth beams, ceiling, upper walls and box
        box_cast=m("cast_concrete_box", (0.48, 0.46, 0.41), 0.9, tex=PROC / "cast.jpg", double=True),  # the boxes at both ends: a pinhole in a joint shows the next wall's back and no daylight
        dark=m("dark_concrete", (0.20, 0.15, 0.11), 0.95),  # [FILM] rust-brown refuge
        trackbed=m("trackbed", (0.11, 0.11, 0.115), 0.9, tex=D.bed_picture(110)),  # [CABCAM] the subway's brown bed
        strip=m("trackbed_strip", (0.11, 0.11, 0.115), 0.9),  # [CABCAM] the slab between the rails reads (75, 74, 81) in daylight, half the walls (east_balboa_park_112.0s.jpg); 0.45 rendered (210, 210, 200) under the sky; the film's rust brown was its grade
        edge=m("platform_edge", (0.47, 0.46, 0.44), 0.8, tex=PROC / "concrete.jpg"),
        pavers=m("pavers", (0.55, 0.30, 0.20), 0.6, tex=PROC / "pavers.jpg"),  # [PHOTO] red brick pavers
        hall_pavers=m("hall_pavers", (0.55, 0.30, 0.20), 0.6, tex=PROC / "hall_pavers.jpg"),  # [PHOTO September 2017] the same, with pale bands across
        stone=m("stone_floor", (0.62, 0.61, 0.58), 0.08, tex=PROC / "stone.jpg", ior=1.6),  # [PHOTO October 2026] polished marble under the deck
        yellow=m("tactile_yellow", (0.85, 0.72, 0.15), 0.5, tex=PROC / "tactile.jpg"),  # [SHARED]
        black_tile=m("tactile_black", (0.25, 0.25, 0.25), 0.5, tex=PROC / "door_tile.jpg"),
        # [PHOTO 2019, 2023, 2026] pale beige grey fascia and underside, set in scene light against the photos; the
        # Cab Cam's red f0270 shows the same grey in the shade and red brown only on a thin sunlit band at the top
        canopy=m("canopy", (0.90, 0.86, 0.92), 0.6),
        housing=m("fitting_housing", (0.55, 0.56, 0.56), 0.5, 0.3),  # [PHOTO] the fittings under the canopies
        strut=m("strut_galvanised", (0.50, 0.50, 0.48), 0.6, 0.5),
        steel=m("rail_steel", (0.45, 0.42, 0.40), 0.4, metal=0.8, double=True),
        rust=m("steel_rust", (0.20, 0.13, 0.09), 0.75, metal=0.4),
        fiberglass=m("fiberglass", (0.72, 0.68, 0.52), 0.65, double=True),  # as build_track.py
        grey=m("grey_metal", (0.40, 0.42, 0.44), 0.5, metal=0.5),
        galv=m("galvanised", (0.70, 0.71, 0.72), 0.35, metal=0.3),  # [FILM] steel stair and lamp poles; [PHOTO platform 2] bright steel at the escalator to Geneva Avenue
        paint=m("white_paint", (0.85, 0.85, 0.83), 0.5),
        beige=m("booth_beige", (0.55, 0.56, 0.56), 0.8),  # [CABCAM] 2025, 112.0 s: the cabinet near the north end is painted grey (the 2023 film read beige)
        trim=m("black_trim", (0.03, 0.03, 0.03), 0.5),
        panel=m("panel_wall", (0.48, 0.46, 0.41), 0.8, tex=PROC / "panel.jpg"),  # [PHOTO 2017, 2018] the mezzanine's low pale wall
        kiosk=m("kiosk_stone", (0.74, 0.69, 0.60), 0.8),  # [FILM] frame 26965
        skylight=m("skylight_glass", (0.86, 0.90, 0.90), 0.3, alpha=0.35, double=True),  # [PHOTO 2017] milky panes that let most of the daylight in
        window=m("window_glass", (0.80, 0.86, 0.88), 0.15, alpha=0.18, double=True),  # [PHOTO 2026] the mezzanine's clear street windows
        glass=m("glass", (0.80, 0.86, 0.86), 0.3, alpha=0.6, double=True),  # [PHOTO 2019, 2023] pale frosted glass on the escalators and the canopy, not sea green
        # the fittings at emissive 4, the bloom's input cap, so they glow (station lighting standard)
        tube=m("tube", (1.0, 0.95, 0.85), 0.5, emit=4.0),
        lamp=m("lamp", (1.0, 0.93, 0.80), 0.5, emit=4.0),
        wall_posters=m("wall_posters", (1, 1, 1), 0.35, tex=TEX / "wall_posters.jpg", emit=0.35),  # [DRAWN] [PHOTO] paper behind plastic, not lit from behind
        ads=m("adverts", (1, 1, 1), 0.3, tex=TEX / "ads.jpg", emit=0.9),  # [DRAWN] backlit posters from station_posters_drawn.py
        # every lettered sign is one image (balboa_signs.py); self-lit, since a baked lightmap is too coarse for lettering
        boards=m("boards", (1, 1, 1), 0.6, tex=G.OUT, emit=0.7), board_uv=G.uv,
        sign=m("sign_white", (0.92, 0.92, 0.90), 0.5, emit=0.9),  # today's lit boards
        ink=m("sign_ink", (0.02, 0.02, 0.03), 0.95),
        plate=m("plate_white", (0.80, 0.81, 0.80), 0.5, emit=0.15),
        plate_ink=m("plate_ink", wall_names.ink("balboa_park"), 0.95),
        dark_board=m("name_board", (0.020, 0.020, 0.022), 0.5),  # [PHOTO] platforms 1 and October 2026
        dark_letters=m("name_letters", (0.78, 0.78, 0.76), 0.5, emit=0.08),
        led=m("led_sign", (1, 1, 1), 0.5, tex=TEX / "led.png", emit=1.5),
        mat=m("floor_mat", (0.10, 0.10, 0.105), 0.9),  # [PHOTO August 2018] the dark mat let into the marble
        terracotta=m("stair_terracotta", (0.30, 0.16, 0.11), 0.7),  # [FILM] frame 26864: the second stair's brown treads
        go=m("gate_light", (0.03, 0.55, 0.20), 0.5, emit=1.4),  # as station_down.py's fare gates
        blue=m("booth_blue", (0.012, 0.075, 0.26), 0.45),
    )


# ================================================================ geometry

def pilasters(st: K.Station, M: SimpleNamespace) -> None:
    """Rough concrete pilasters side by side on the trackway walls, of uneven width, depth and foot, with
    narrow dark grooves between them [CABCAM red f0270, red_south f0588]. Under the deck each is in two
    lengths that meet about 3 m up; in the open cut most run from the foot to the overhang and they stand
    further apart [PHOTO wall detail, 2018]."""
    rng = np.random.default_rng(3)
    low, high = [], []
    s = PORTAL_S + 0.5
    while s < PORTAL_N - 0.6:
        w = rng.uniform(0.24, 0.42)
        out, foot, split = WALL + PIER_OUT + rng.uniform(-0.07, 0.05), PLINTH_TOP + rng.uniform(0.1, 0.5), rng.uniform(2.7, 3.5)
        open_cut = not LOW_FROM < s < DECK_END
        if open_cut and rng.random() < 0.75:
            low.append((s, s + w, WALL, out, foot, SOFFIT - 0.02))
        else:
            low.append((s, s + w, WALL, out, foot, split))
            high.append((s + 0.02, s + w - 0.02, WALL, out - rng.uniform(0.02, 0.10), split + rng.uniform(0.04, 0.22), SOFFIT - 0.02))
        s += w + (rng.uniform(0.12, 0.30) if open_cut else rng.uniform(0.05, 0.13))
    K.mirrored(st, K.bevelled(boxes(st, "pilasters_low", low, M.concrete, CONCRETE_TILE), 0.02))  # [PHOTO] cast arrises, slightly worn
    K.mirrored(st, K.bevelled(boxes(st, "pilasters_high", high, M.concrete, CONCRETE_TILE), 0.02))


def trackways(st: K.Station, M: SimpleNamespace) -> None:
    """Both trackways (the far one mirrored about the platform centre): floor, sloped foot, wall,
    the upper wall's overhang, and the space under the platform edge."""
    both = lambda o: K.mirrored(st, o)  # noqa: E731
    full = (PORTAL_S, PORTAL_N)
    both(D.trackbed(st, "track_floor", full, (PLINTH_TOE, RECESS), FLOOR, M.trackbed, picture=True))
    bed = D.trackbed_profile(PLINTH_TOE, RECESS, FLOOR)
    for side, points in (("wall", bed[1:3]), ("platform", bed[7:9])):
        # D.trackbed turns every face to the middle of the track, so from the platform one saw through the strips' outer sides
        both(K.sweep(st, f"track_strip_{side}", points, *full, M.strip, (4 * points[0][0], 0.0), tile=(2.0, 2.0)))
    both(K.sweep(st, "wall_foot", [(PLINTH_TOE, FLOOR), (WALL, PLINTH_TOP)], *full, M.cast, CAB, tile=CAST_TILE))
    both(K.sweep(st, "wall", [(WALL, PLINTH_TOP), (WALL, SOFFIT)], *full, M.concrete, CAB, tile=CONCRETE_TILE))
    both(K.sweep(st, "overhang", [(WALL, SOFFIT), (UPPER, SOFFIT)], *full, M.cast, CAB, tile=CAST_TILE))
    both(K.sweep(st, "upper_wall_deck", [(UPPER, SOFFIT), (UPPER, CEIL)], LOW_FROM, DECK_END, M.cast, CAB, tile=CAST_TILE))
    both(K.sweep(st, "upper_wall_plaza", [(UPPER, SOFFIT), (UPPER, DECK_UNDER), (CENTRE, DECK_UNDER)], DECK_START, LOW_FROM, M.cast, HALL, tile=CAST_TILE))
    pilasters(st, M)
    plat = (PLAT_0, PLAT_1)
    both(D.coping(st, "edge_face", plat, EDGE, PLAT, FACE_BOT, M.edge, CAB, tile=CONCRETE_TILE))
    both(K.sweep(st, "edge_underside", [(EDGE + 0.03, FACE_BOT), (RECESS, FACE_BOT)], *plat, M.dark, (1.9, 0.0)))
    for piece in D.refuge_conduits(st, "refuge_conduit", plat, RECESS, (0.05, 0.30), M.dark, M.dark):  # in the refuge shadow, as the film shows it
        both(piece)
    both(K.sweep(st, "refuge_wall", [(RECESS, FACE_BOT), (RECESS, FLOOR)], *plat, M.dark, CAB))
    # [PHOTO wall detail] a steel conduit on short brackets along each trackway wall, 4 m up, a bracket every 1.6 m
    for piece in D.wall_conduits(st, "wall_cable", (PORTAL_S + 1, PORTAL_N - 1), WALL + PIER_OUT, (4.1,), M.galv, M.strut,
                                 radius=0.024, pitch=1.6):
        both(piece)


def open_walls(st: K.Station, M: SimpleNamespace, a: float, b: float, tag: str) -> None:
    """The upper walls of an open part of the cut (a to b) up to the lidar's wall top, and a strip of
    ground beyond them at the lidar's height, built per side (the two sides are not the same height)."""
    s_values = np.r_[np.arange(a, b, 2.0), b + 0.3]
    for side, sign in (("right", 1.0), ("left", -1.0)):
        flip = (lambda l: l) if sign > 0 else (lambda l: 2 * CENTRE - l)  # noqa: E731
        ground = ground_behind(st, s_values, flip(CAP_OUT))
        top = np.maximum(WALL_TOP, ground + 0.3)
        inner = [[(flip(UPPER), SOFFIT), (flip(SLOPE_TOP), t), (flip(TOP_BACK), t)] for t in top]
        sweep_varying(st, f"upper_wall_{tag}_{side}", s_values, inner, M.cast, (CENTRE, 30.0), CAST_TILE)
        # The wall's back above the ground, and the ground strip, face out and up: turned to the middle of the cut with the rest,
        # the back faced in and was not drawn, so from the hill one saw into the station through it.
        outer = [[(flip(TOP_BACK), t), (flip(TOP_BACK), g + 0.05), (flip(CAP_OUT), g + 0.05)] for t, g in zip(top, ground)]
        sweep_varying(st, f"upper_wall_{tag}_{side}_back", s_values, outer, M.cast, (flip(CAP_OUT - 30.0), 60.0), OUT_TILE)
        log(f"{side} wall top {top.min():.2f} to {top.max():.2f} m, ground beyond {ground.min():.2f} to {ground.max():.2f} m above the rail")


def deck_sides(st: K.Station, M: SimpleNamespace) -> None:
    """The deck's outer sides, from the track floor up to the plaza, in line with the open cut's wall backs. Beside the
    hall the ground is some 5 m under the plaza, and with nothing there one looked in under the plaza into the station; a
    side stopped at the lidar's ground left gaps where the terrain model lies lower. Below the ground it is never seen: it
    stands behind the trackway wall. Trees stand on that ground 2 to 4 m out from here (glen_park_s0.glb, above_ground.glb)."""
    for side, sign in (("right", 1.0), ("left", -1.0)):
        l = TOP_BACK if sign > 0 else 2 * CENTRE - TOP_BACK
        out = l - 30.0 * sign
        side_wall = lambda tag, a, b, low, high: K.sweep(st, f"deck_side_{side}{tag}", [(l, low), (l, high)], a, b, M.cast, (out, DECK_TOP), tile=OUT_TILE)  # noqa: E731,B023
        if sign < 0:
            side_wall("", DECK_START, HALL_END, FLOOR, DECK_TOP)
            continue
        stand = H.piers()  # [PHOTO 2017, 2026] the mezzanine's windows look out here
        side_wall("", DECK_START, stand[0][0], FLOOR, DECK_TOP)
        side_wall("_low", stand[0][0], HALL_END, FLOOR, H.SILL)
        side_wall("_high", stand[0][0], HALL_END, H.HEAD, DECK_TOP)
        for k, (a, b) in enumerate(stand):
            side_wall(f"_pier_{k}", a, b, H.SILL, H.HEAD)


def box_stubs(st: K.Station, M: SimpleNamespace) -> None:
    """The kit's box section from each portal to where the tunnel models begin (S_BEGIN, S_END), for both
    tracks: the tunnel kit builds our track's box from there, tunnel_other.py the other track's. The
    stubs meet the tunnels, or daylight comes in through the gaps. Neither stub ends in a cap, since a cap would
    stand across the southbound track. Headwalls close the station's section around each box mouth."""
    both = lambda o: K.mirrored(st, o)  # noqa: E731
    for tag, a, b in (("south", S_BEGIN, PORTAL_S), ("north", PORTAL_N, S_END)):
        section = [(BOX_R, FLOOR), (BOX_R, BOX_TOP), (BOX_L, BOX_TOP), (BOX_L, WALK), (WALK_EDGE, WALK), (WALK_EDGE, FLOOR), (BOX_R, FLOOR)]
        K.sweep(st, f"box_{tag}", section, a, b, M.box_cast, (0.5, 2.0), tile=CAST_TILE)
        # The other track's stub is built on the far side only. K.mirrored adds a copy and keeps the
        # original, which left a black wall across our own track 15 m past each portal.
        far_section = [(OTHER - l, u) for l, u in section]
        K.sweep(st, f"other_box_{tag}", far_section, a, b, M.box_cast, (OTHER - 0.5, 2.0), tile=CAST_TILE)
    for tag, s, top in (("south", PORTAL_S, 12.0), ("north", PORTAL_N, WALL_TOP)):  # both portals face open cut; [LIDAR] Geneva Avenue is 11.9 over the rail
        head = K.box(st, f"headwall_{tag}", (s - 0.25, s + 0.25), (TOP_BACK + 0.01, CENTRE), (FLOOR, top), M.box_cast, CAST_TILE)  # its side stands 1 cm inside the wall's back
        cutter = K.box(st, f"cutter_{tag}", (s - 1.0, s + 1.0), (BOX_R, BOX_L), (FLOOR - 0.5, BOX_TOP), M.concrete)
        cutter["helper"] = 1
        cut = head.modifiers.new("box opening", "BOOLEAN")
        cut.operation, cut.object = "DIFFERENCE", cutter
        both(head)
        # A second skin just inside. The cut leaves points of one face on the edges of the next, and single pixels of the
        # daylight behind showed along the opening's corners. One box backs the broad faces, one the opening's sides;
        # both stay over 4 mm from what they back, since the web copy rounds points to that.
        for part, half, inner in (("face", 0.23, 0.006), ("side", 0.244, 0.02)):
            skin, over = (s - half, s + half), top - 0.02
            both(K.box(st, f"headwall_{part}_{tag}_right", skin, (TOP_BACK + 0.03, BOX_R - inner), (FLOOR, over), M.box_cast, CAST_TILE))
            both(K.box(st, f"headwall_{part}_{tag}_middle", skin, (BOX_L + inner, CENTRE), (FLOOR, over), M.box_cast, CAST_TILE))
            both(K.box(st, f"headwall_{part}_{tag}_over", skin, (BOX_R - inner, BOX_L + inner), (BOX_TOP + inner, over), M.box_cast, CAST_TILE))
    for tag, a, b in (("south", S_BEGIN, PORTAL_S), ("north", PORTAL_N, S_END)):  # and the box's own side walls, 2 cm outside them
        both(K.sweep(st, f"box_back_right_{tag}", [(BOX_R - 0.02, FLOOR), (BOX_R - 0.02, BOX_TOP)], a, b, M.box_cast, (0.5, 2.0), tile=CAST_TILE))
        both(K.sweep(st, f"box_back_left_{tag}", [(BOX_L + 0.02, BOX_TOP), (BOX_L + 0.02, FLOOR)], a, b, M.box_cast, (0.5, 2.0), tile=CAST_TILE))


# build_track.py PLINTH_TOP, and the subway's fastener pitch (TUNNEL_FASTENER_PITCH, 35 to 37 in in the film)
STRIP_TOP, FASTENER_PITCH = -(6.8125 * IN + 0.04), 36 * IN


def other_track(st: K.Station, M: SimpleNamespace) -> None:
    """The other track's rails, their fasteners and third rail (track.glb has only ours), from box
    stub to box stub. Third rail on the side away from the platform [SRC GO 95]. Its
    rails have fasteners too, or they seem to float beside ours."""
    a, b = PORTAL_S - 15.0, PORTAL_N + 15.0
    for side in (1, -1):
        x = OTHER + side * (GAUGE / 2 + 0.034)
        K.sweep(st, f"other_rail_{side}", [(x - 0.034, -0.04), (x - 0.034, 0.0), (x + 0.034, 0.0), (x + 0.034, -0.04)], a, b, M.steel, (x, 1.0))
        K.sweep(st, f"other_rail_web_{side}", [(x - 0.07, -0.173), (x - 0.008, -0.15), (x - 0.008, -0.04), (x + 0.008, -0.04), (x + 0.008, -0.15), (x + 0.07, -0.173)],
                a, b, M.rust, (x, 1.0))
        # the sizes, and the concrete strip they stand on, are build_track.py's own for our track in the subway
        K.array(K.box(st, f"other_fastener_{side}", (a + 0.3, a + 0.48), (x - 0.18, x + 0.18), (STRIP_TOP, -0.173), M.rust, drop="z-"),
                int((b - a - 0.6) / FASTENER_PITCH) + 1, FASTENER_PITCH)  # the last one 1 m short of b, where track_other's begin
        for tag, p, q in (("south", a, PORTAL_S), ("north", PORTAL_N, b)):  # the station's own floor has strips already (D.trackbed)
            K.long_box(st, f"other_strip_{tag}_{side}", (p, q), (x - 0.35, x + 0.35), (FLOOR, STRIP_TOP), M.strip, drop="z-")
    xc = OTHER + THIRD
    K.sweep(st, "other_third_rail", [(xc - 0.045, 0.04), (xc - 0.045, 0.15), (xc + 0.045, 0.15), (xc + 0.045, 0.04)], a, b, M.rust, (xc, 1.0))
    K.sweep(st, "other_third_cover", [(xc - 0.11, 0.24), (xc + 0.19, 0.24), (xc + 0.19, 0.06)], a, b, M.fiberglass, (xc, 1.5))


# [PHOTO August 2018] a dark mat in the marble before the pier at s 426.5. Scaled from the pier (1.6 m wide) and the
# camera height (about 1.5 m): 5.9 to 7.2 m before it and 1.8 m wide, +- 0.5 m.
MAT_S = (419.3, 420.6)


def platform(st: K.Station, M: SimpleNamespace) -> None:
    both = lambda o: K.mirrored(st, o)  # noqa: E731
    inner = EDGE + TACTILE
    both(K.sweep(st, "floor_stone", [(CENTRE, PLAT), (inner, PLAT)], *STONE, M.stone, HALL, tile=STONE_TILE))
    K.box(st, "floor_mat", MAT_S, (CENTRE - 0.9, CENTRE + 0.9), (PLAT, PLAT + 0.006), M.mat, drop="z-")
    for tag, a, b in (("south", PLAT_0, STONE[0]), ("north", STONE[1], PLAT_1)):
        both(K.sweep(st, f"floor_pavers_{tag}", [(CENTRE, PLAT), (inner, PLAT)], a, b, M.pavers, HALL, tile=PAVER_TILE))
    # Door tiles and decals where a stopped Fleet of the Future train's doors open (station_details.boarding_marks),
    # not on the 35 ft grid the film and the older photos show: that grid was laid out for the legacy two-door cars.
    D.both_faces(st, (PLAT_0, PLAT_1), D.island_middle("Balboa Park"), CENTRE,  # the far face's own stop
                 lambda tag, s: D.boarding_marks(st, f"tactile{tag}", "Balboa Park", s, DOOR_TILE, inner, EDGE, PLAT, M.yellow, M.black_tile, HALL))
    # [FILM] at the north end the platform runs on to the headwall, with two steps down to the box walkway
    K.box(st, "platform_end", (PLAT_1, PORTAL_N - 0.25), (BOX_L, 2 * CENTRE - BOX_L), (FLOOR, PLAT), M.pavers, PAVER_TILE, drop="x+")  # no end face: it would lie in the headwall's, which is drawn from both sides
    both(K.box(st, "step_north", (PLAT_1, PLAT_1 + 0.35), (EDGE, BOX_L), (WALK, PLAT), M.cast, CAST_TILE))
    both(K.box(st, "step_south", (PORTAL_S + 0.25, PLAT_0), (EDGE, BOX_L), (WALK, PLAT), M.cast, CAST_TILE))
    # Under both steps a block of concrete stands on the trackbed, from the walkway's end to the platform's body. Without it the
    # floor had a slot at each corner of the platform and daylight came in under the steps. It keeps 3.5 cm behind the walkway's edge.
    for tag, a, b in (("south", PORTAL_S - 0.35, PLAT_0 + 0.06), ("north", PLAT_1 - 0.06, PORTAL_N + 0.35)):
        both(K.box(st, f"step_foot_{tag}", (a, b), (WALK_EDGE + 0.035, BOX_L + 0.01), (FLOOR, WALK - 0.01), M.box_cast, CAST_TILE, drop="z-"))
    for tag, a, b in (("south", PORTAL_S - 0.03, PORTAL_S), ("north", PORTAL_N, PORTAL_N + 0.03)):  # a cap on the walkway's open end
        both(K.box(st, f"walk_cap_{tag}", (a, b), (WALK_EDGE, WALK_EDGE + 0.10), (FLOOR, WALK - 0.002), M.box_cast, CAST_TILE, drop="z-"))
    for tag, a, b in (("south", S_BEGIN, PORTAL_S), ("north", PORTAL_N, S_END)):  # and a sheet under the walkways, behind their joint with the box's wall
        both(K.sweep(st, f"walk_back_{tag}", [(BOX_L + 0.07, WALK - 0.025), (WALK_EDGE + 0.06, WALK - 0.025)], a, b, M.box_cast, (2.0, 3.0), tile=CAST_TILE))
    K.box(st, "platform_start", (PORTAL_S + 0.25, PLAT_0), (BOX_L, 2 * CENTRE - BOX_L), (FLOOR, PLAT), M.pavers, PAVER_TILE, drop="x-")
    # canopies along both platform edges, the full length, with their light tubes [LIDAR][FILM][PHOTO]
    # (sweeps, not boxes: a 215 m long face would land in one chunk and wreck its lightmap)
    can = (PLAT_0, PORTAL_N - 0.25)
    # [PHOTO 2018] the fascia facing the track rounds into the underside, which steps up behind it
    r = 0.14  # [ASSUMED] radius of the rounding, read by eye off the photos
    nose = [(CAN_IN + r - r * math.sin(a), CAN_BOT + r - r * math.cos(a)) for a in np.linspace(math.pi / 2, 0.0, 6)]
    under = [(CAN_IN, CAN_TOP), *nose, (CAN_OUT - 0.25, CAN_BOT), (CAN_OUT - 0.25, CAN_BOT + 0.06), (CAN_OUT - 0.04, CAN_BOT + 0.06),
             (CAN_OUT, CAN_BOT + 0.10)]
    both(K.sweep(st, "canopy_under", under, *can, M.canopy, CAB, tile=(2.0, 2.0)))
    both(K.sweep(st, "canopy_over", [(CAN_OUT, CAN_BOT + 0.10), (CAN_OUT, CAN_TOP), (CAN_IN, CAN_TOP)], *can, M.canopy, (CENTRE, 10.0), tile=(2.0, 2.0)))
    # [CABCAM] red f0270 and red_south f0583: no lamps lit under the canopies of the open half by day
    for piece in D.fluorescent(st, "canopy_tubes", (PLAT_0 + 0.5, DECK_END), CAN_IN + 0.41, CAN_BOT, M.housing, M.tube,
                               length=1.22, pitch=1.25, width=0.15, depth=0.06):
        both(piece)


def deck(st: K.Station, M: SimpleNamespace) -> None:
    """The deck over the southern part, from below: ceiling with cross beams, and the canopies' hangers.
    What is on top of it, and its two ends, are balboa_concourse.py."""
    both = lambda o: K.mirrored(st, o)  # noqa: E731
    both(K.sweep(st, "ceiling", [(UPPER, CEIL), (CENTRE, CEIL)], LOW_FROM, DECK_END, M.cast, HALL, tile=CAST_TILE))
    beams = [(s, s + 0.5, UPPER, 2 * CENTRE - UPPER, CEIL_BEAM, CEIL) for s in np.arange(LOW_FROM, DECK_END - 0.5, BEAM_PITCH_DECK)]
    boxes(st, "ceiling_beams", beams, M.cast, CAST_TILE, bottoms=True)
    hangers = [(s, s + 0.06, (CAN_IN + CAN_OUT) / 2 - 0.03, (CAN_IN + CAN_OUT) / 2 + 0.03, CAN_TOP, CEIL_BEAM) for s in np.arange(LOW_FROM + 0.2, DECK_END, 2 * BEAM_PITCH_DECK)]
    both(boxes(st, "canopy_hangers", hangers, M.grey, bottoms=True))


def open_half(st: K.Station, M: SimpleNamespace) -> None:
    """The open half: cross beams from the upper walls to over the canopies."""
    beams = [(s, s + 0.6, UPPER, CAN_OUT - 0.1, BEAM_BOT, BEAM_TOP) for s in BEAMS_OPEN]
    K.mirrored(st, boxes(st, "open_beams", beams, M.cast, CAST_TILE, bottoms=True))
    hangers = [(s + 0.27, s + 0.33, (CAN_IN + CAN_OUT) / 2 - 0.03, (CAN_IN + CAN_OUT) / 2 + 0.03, CAN_TOP, BEAM_BOT) for s in BEAMS_OPEN]
    K.mirrored(st, boxes(st, "open_hangers", hangers, M.grey, bottoms=True))


# [PHOTO August 2018, October 2026] under the deck the tubes over the platform edges give nearly all the light: the floor
# under them is mid grey, the walls and the ceiling between the beams are dark. 70 and 150 W washed it all cream.
TUBE_WATTS, CEILING_WATTS = 45.0, 25.0


def bake_extras(st: K.Station) -> "bpy.types.Collection":
    """Lamps for the Cycles bake and black caps that stand in for the tunnels beyond both ends
    (so no daylight leaks in through them). Never exported."""
    def lamp(name: str, loc: tuple[float, float, float], power: float, colour: tuple[float, float, float], size: float) -> None:
        K.bake_lamp(st, f"L_{name}", "POINT", loc, power, colour, shadow_soft_size=size)

    tube = (1.0, 0.92, 0.78)  # [FILM] warm fluorescent light on the canopy undersides
    for k, s in enumerate(np.arange(PLAT_0 + 1.5, DECK_END, 3.0)):
        for side, l in enumerate((CAN_IN + 0.41, 2 * CENTRE - CAN_IN - 0.41)):
            lamp(f"tube_{k}_{side}", (st.x(s), l, CAN_BOT - 0.15), TUBE_WATTS, tube, 0.3)
    wells = [s for s, _, _ in W.openings().values()]
    for k, s in enumerate(np.arange(LOW_FROM + 2.0, DECK_END - 2.0, 6.0)):  # [GUESS] ceiling lamps under the deck
        for side, l in enumerate((0.0, CENTRE, 2 * CENTRE)):
            if l != CENTRE or not any(a - 1.0 < s < b + 1.0 for a, b in wells):  # none hangs in an opening; the concourse lights those
                lamp(f"ceiling_{k}_{side}", (st.x(s), l, CEIL_BEAM - 0.3), CEILING_WATTS, tube, 0.4)
    lamp("box_north", (st.x(BOX_LAMP), BOX_L - 0.25, 3.1), 60.0, (0.85, 1.0, 0.7), 0.3)
    lamp("box_south", (st.x(SOUTH_LAMP), (BOX_L + BOX_R) / 2, BOX_TOP - 0.25), 60.0, (0.85, 1.0, 0.7), 0.3)
    for s in POLES:
        lamp(f"pole_{s:.0f}", (st.x(s), CENTRE, PLAT + 5.7), 60.0, tube, 0.2)
    coll = bpy.data.collections[TITLE + " / bake lights"]
    for tag, s in (("south", S_BEGIN), ("north", S_END)):
        cap = bpy.data.objects.new(f"{KEY}_bake_cap_{tag}", bpy.data.meshes.new(f"{KEY}_bake_cap_{tag}"))
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation((st.x(s), CENTRE, 2.0)) @ Matrix.Diagonal((0.1, 2 * CENTRE + 8, 6.0, 1.0)))
        bm.to_mesh(cap.data)
        bm.free()
        cap.data.materials.append(K.material("bake_black", (0.0, 0.0, 0.0), 1.0))
        cap.parent = st.root
        coll.objects.link(cap)
    return coll


def sky_world(strength: float = 1.0, camera_only: bool = False) -> "bpy.types.World":
    """The overcast sky the simulator shows, as the world: lighting for the bake, or (camera_only)
    only the background behind the renders, so the baked light is not added twice."""
    world = bpy.data.worlds.get(f"{KEY}_sky") or bpy.data.worlds.new(f"{KEY}_sky")
    world.use_nodes = True
    nt = world.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    env, bg, out = nt.nodes.new("ShaderNodeTexEnvironment"), nt.nodes.new("ShaderNodeBackground"), nt.nodes.new("ShaderNodeOutputWorld")
    env.image = bpy.data.images.load(str(SKY), check_existing=True)
    bg.inputs["Strength"].default_value = strength
    nt.links.new(env.outputs["Color"], bg.inputs["Color"])
    if camera_only:
        path, mix, dark = nt.nodes.new("ShaderNodeLightPath"), nt.nodes.new("ShaderNodeMixShader"), nt.nodes.new("ShaderNodeBackground")
        dark.inputs["Strength"].default_value = 0.08  # about the sim's faint ambient, so the (unbaked) track model shows
        nt.links.new(path.outputs["Is Camera Ray"], mix.inputs[0])
        nt.links.new(dark.outputs["Background"], mix.inputs[1])
        nt.links.new(bg.outputs["Background"], mix.inputs[2])
        nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])
    else:
        nt.links.new(bg.outputs["Background"], out.inputs["Surface"])
    return world


# ================================================================ stages

# The faces only the street sees: the plaza on the deck, the deck's outer sides and the backs of the open cut's walls.
OUTSIDE = re.compile(r"plaza_top(_north)?|deck_side_(left|right)(_\w+)?|upper_wall_\w+_back")
OUTSIDE_PARTS = 17  # two of the plaza, two deck sides and nine pieces round the windows, the wall backs of both sides of both open halves


def in_daylight(st: K.Station) -> int:
    """Light the OUTSIDE parts as the open air round them: not baked, and in materials named ..._street, which
    sim/src/models.js lights as the street (as san_bruno_outside.in_daylight). Baked, the plaza came out darker
    than the ground beside it, which the simulator lights itself."""
    own, count = {}, 0
    for obj in st.coll.objects:
        if not OUTSIDE.fullmatch(obj.name.removeprefix(f"{st.key}_")):
            continue
        obj["crisp"] = 1
        for slot in obj.material_slots:
            own.setdefault(slot.material.name, street_copy(slot.material))
            slot.material = own[slot.material.name]
        count += 1
    assert count == OUTSIDE_PARTS, f"{count} outside parts, expected {OUTSIDE_PARTS}"
    return count


def build() -> K.Station:
    K.reset_datablocks(KEY, TITLE)
    st = K.Station(KEY, TITLE, S_BEGIN, S_END)
    st.mirror.location = (0.0, CENTRE, 0.0)
    M = materials()
    trackways(st, M)
    open_walls(st, M, DECK_END, PORTAL_N, "north")
    open_walls(st, M, PORTAL_S, DECK_START, "south")
    deck_sides(st, M)
    box_stubs(st, M)
    other_track(st, M)
    platform(st, M)
    deck(st, M)
    N.build(st, M)
    log(f"opened the deck over {len(W.openings())} climbs, through {C.cut_openings(st, list(W.openings().values()))} parts of it")
    W.build(st, M)
    open_half(st, M)
    T.build(st, M)
    log(f"{in_daylight(st)} objects stand in the street's daylight")
    cam = K.cab_camera(st, CAM)
    K.cab_at(st, cam, 480.0)
    log(f"modelled {len(st.coll.objects)} objects")
    return st


def prepare(st: K.Station) -> list[tuple]:
    for o in [o for o in st.coll.objects if o.get("helper")]:
        o.hide_render = True
    K.realize(st)
    K.follow_plan(st)  # onto the real curve in plan, then the vertical profile
    K.follow_track(st)
    bake_extras(st)
    pairs = K.split_chunks(st, CHUNKS)
    for _, crisp in pairs:
        if crisp is not None:
            crisp.visible_diffuse = crisp.visible_glossy = False
    return pairs


def chunk_pair(i: int) -> tuple:
    return bpy.data.objects[f"{KEY}_{i}_lit"], bpy.data.objects.get(f"{KEY}_{i}_crisp")


def chunk_tag(i: int) -> str:
    return f"s{int(CHUNKS[i]):05d}_s{int(CHUNKS[i + 1]):05d}"


CONCOURSE_SHARE = 0.15  # [GUESS] of the platform's texels a square metre: the concourse is seen only through its openings


def texel_share(st: K.Station, c) -> float:
    """How finely the lightmap covers a face whose middle is at c: less over the deck than under it."""
    over_deck = DECK_START < c.x + st.s0 < DECK_END and c.z - float(st.rail_drop(c.x)) > CEIL + 0.2
    return CONCOURSE_SHARE if over_deck else 1.0


def pack_chunk(st: K.Station, i: int) -> None:
    """Lays chunk i's faces out in its lightmap. With BAKE_STEP the layout of the first run is kept for the next ones."""
    lit, kept = chunk_pair(i)[0], BAKE / f"light_{chunk_tag(i)}.layout.npz"
    K.drop_unused_slots(lit)
    if os.environ.get("BAKE_STEP") and take_layout(lit.data, kept):
        return
    # at 2048 px every face gets the same texel size; the deck's long thin beams pack loosely. Gaps of 3 px, however many pickets there are
    K.lightmap_uv(lit, margin=0.0015, weight=lambda c: texel_share(st, c), min_used=0.15, gaps="FRACTION")
    log(f"{chunk_tag(i)}: lightmap uses {K.uv_coverage(lit.data):.0%} of the square, {len(lit.data.polygons)} faces")
    if os.environ.get("BAKE_STEP"):
        kept.parent.mkdir(parents=True, exist_ok=True)
        save_layout(lit.data, kept)


def bake_chunk(i: int, relight: bool = False) -> None:
    """Bake chunk i's lightmap, or with relight only re-expose the bake kept from the last run
    (the lightmap UVs come out the same for the same geometry). BAKE_QUICK=1 as in station_baking.bake_chunks."""
    lit, path = chunk_pair(i)[0], BAKE / f"light_{chunk_tag(i)}.jpg"
    samples, blur = (BAKE_SAMPLES // 2, BAKE_BLUR + 1) if os.environ.get("BAKE_QUICK") else (BAKE_SAMPLES, BAKE_BLUR)
    if relight:
        K.compose_lightmap(path, BAKE_GAIN / EMIT, blur=blur, light_only=True)
    else:
        K.bake_lighting(lit, path, BAKE_SIZE, samples, gain=BAKE_GAIN / EMIT, light_only=True, blur=blur)
    log("relit" if relight else "baked", chunk_tag(i))


def assemble(i: int, baked: bool = True) -> "bpy.types.Object":
    lit, crisp = chunk_pair(i)
    tag = chunk_tag(i)
    if baked:
        K.lit_materials(lit, K.image(BAKE / f"light_{tag}.jpg"), tag, EMIT, light_only=True)
    if crisp is not None and len(crisp.data.polygons):
        K.drop_unused_slots(crisp)
        crisp.data.uv_layers.new(name="lightmap")
        crisp.visible_diffuse = crisp.visible_glossy = True
        lit = K.join([lit, crisp], lit.name)
    lit.name = f"station_{KEY}_{tag}"
    if baked:
        log(tag, K.merge_plain_materials(lit), "plain materials folded")  # fewer draw calls
    lit["s0"], lit["s1"] = float(CHUNKS[i]), float(CHUNKS[i + 1])
    return lit


BAKE_GAIN = 1.1  # multiplies the bake; tuned by eye against the film (relight with --relight); 1.4 read gold and washed out in the sim
EMIT = 1.0
# [CABCAM] the sky's strength in the bake. At the stop (2Kqd at 112.0 s,
# data/cabcam/frames/stops/east_balboa_park_112.0s.jpg, cab view at s 493.2, fov 72) every daylit
# surface rendered at about 0.39 of the film's brightness, but halving the bake's sky moved them by only
# 5 %: the sim's own sun and sky light this open half, and that light is shared with every open-air
# model, so it stays. The bake keeps the sim's sky at full strength and the albedo gains carry the step.
SKY_BAKE = 1.0
# [CABCAM] red f0270: the sun reaches into the open half and lights the ribbed wall on the right of the
# northbound track, with the beams' shadows across it. The bake takes the sun from where the simulator has it
# (sim/src/config.js DAYLIGHT.sunDirection: east, up, south), here as east, north, up. Its strength is for a
# level floor to get a little more from the sun than from the sky (the sky alone gives 1.8 W/m2).
SUN_FROM, SUN_WATTS, SUN_COLOUR = (-0.8, -0.4, 0.5), 4.5, (1.0, 0.93, 0.83)


def bake_sun(st: K.Station) -> None:
    """The sun, for the bake only; the lamp's +z axis points at it, in the station's own frame."""
    from mathutils import Euler, Vector
    lamp = K.bake_lamp(st, "sun", "SUN", (0.0, 0.0, 40.0), SUN_WATTS, SUN_COLOUR, angle=0.01)
    toward = Vector(SUN_FROM)
    toward.rotate(Euler((0.0, 0.0, -st.root.rotation_euler.z)))
    lamp.rotation_euler = toward.to_track_quat("Z", "Y").to_euler()


HALL_BOUNCE = (0.36, 0.33, 0.30)  # the mezzanine's brick with half its red: with all of it the concrete over it baked pink
PAVER_BOUNCE = (0.85, 0.87, 0.90)  # [GUESS] (0.5 left the undersides at a third of the light that the July 2023 photo shows)

# the station lighting standard: 2048 px a chunk, more samples, less blur.
BAKE_SIZE, BAKE_SAMPLES, BAKE_BLUR = 2048, 64, 2


@contextmanager
def grey_bounce() -> Iterator[None]:
    """For the bake only: the red pavers throw back grey light. The canopies over them are pale beige grey underneath in
    the photos of 2019 and 2023, but the red bounce, doubled by the sim's warm ground light, baked them brown.
    The lightmaps hold light alone, so the pavers get their own picture back before the export."""
    changed = []
    for name, bounce in (("pavers", PAVER_BOUNCE), ("hall_pavers", HALL_BOUNCE)):
        floor = bpy.data.materials[K.PREFIX + name]
        colour, tree = K.principled(floor).inputs["Base Color"], floor.node_tree
        changed.append((tree, colour.links[0].from_socket, colour))
        tree.links.remove(colour.links[0])
        colour.default_value = (*bounce, 1.0)
    try:
        yield
    finally:
        for tree, picture, colour in changed:
            tree.links.new(picture, colour)


def finish(st: K.Station) -> list:
    bake = "--no-bake" not in sys.argv
    n = len(prepare(st))
    bpy.context.scene.world = sky_world(SKY_BAKE)
    bake_sun(st)
    with grey_bounce():
        for i in range(n if bake else 0):
            pack_chunk(st, i)
        tags = [chunk_tag(i) for i in range(n)]
        steps = Steps(BAKE, [chunk_pair(i) for i in range(n)], tags) if bake else None  # BAKE_STEP=name: one lightmap a run
        for i in range(n if bake else 0):
            if not steps.skips(tags[i]):
                bake_chunk(i, relight="--relight" in sys.argv)
                steps.baked(tags[i])
    out = [assemble(i, bake) for i in range(n)]
    if bake:
        coll = bpy.data.collections[TITLE + " / bake lights"]
        coll.hide_render = coll.hide_viewport = True
        for o in coll.objects:
            o.hide_render = True
    return out


def export(chunks: list) -> dict:
    res = K.export_glb(chunks, OUT or GLB, D.JPEG_QUALITY)
    log(f"wrote {OUT or GLB}: {json.dumps(res)}")
    assert res["triangles"] < 300_000 and res["mb"] < 40, res
    if OUT:  # the trial model is not listed for the simulator
        return res
    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST.write_text(json.dumps({"url": "sf/stations/balboa_park.glb", "kind": "station", "name": "Balboa Park",
                                    "s0": S_BEGIN, "s1": S_END}, indent=1) + "\n")
    return res


SHOT_FRAMES = [26727, 26759, 26816, 26864, 26915, 26965, 27012, 27040, 27110, 27500]


def film_s(frame: int) -> float:
    a = json.loads((ROOT / "assets" / "sf" / "film_alignment.json").read_text())
    return float(a["arclength_m"][frame - a["first_frame"]])


def shots(st: K.Station | None = None, frames: list[int] | None = None) -> None:
    """Render the film's camera at ten moments of the approach and the stop, beside the film."""
    st = st or K.Station(KEY, TITLE, S_BEGIN, S_END, attach=True)
    cam = bpy.data.objects[f"{KEY}_cab_camera"]
    K.show_colour_under_light(list(st.coll.all_objects))
    pairs = []
    with K.scene_kept(only=(TITLE, "Reference: track")) as scene:
        scene.world = sky_world(1.0, camera_only=True)
        try:
            scene.render.engine = "BLENDER_EEVEE"
        except TypeError:
            scene.render.engine = "BLENDER_EEVEE_NEXT"
        scene.view_settings.view_transform, scene.view_settings.look = "Standard", "None"
        for frame in frames or SHOT_FRAMES:
            s = film_s(frame)
            K.cab_at(st, cam, s)
            out = SHOTS / f"render_{frame:06d}.jpg"
            K.render_still(cam, out)
            src = F.extract_frame(frame, REF / f"{frame:06d}_1920.jpg", 1920)
            pairs.append((src, out, f"film {frame}   s = {s:.1f} m"))
    (SHOTS / "pairs.json").write_text(json.dumps([[str(a), str(b), c] for a, b, c in pairs]))


def sheet() -> None:
    pairs = [(Path(a), Path(b), c) for a, b, c in json.loads((SHOTS / "pairs.json").read_text())]
    K.side_by_side(pairs, SHOTS / "compare.jpg", width=560)
    log("sheet", SHOTS / "compare.jpg")


def reference_track() -> None:
    """The track and the tunnel kit's boxes either side of the station, for renders only."""
    coll = bpy.data.collections.new("Reference: track")
    bpy.context.scene.collection.children.link(coll)
    near = ("track_s00250", "track_s00500", "tunnel_s00250", "tunnel_s00500")
    for glb in (ROOT / "assets" / "sf" / "track.glb", ROOT / "assets" / "sf" / "tunnel.glb"):
        if not glb.exists():
            continue
        before = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=str(glb))
        for o in set(bpy.data.objects) - before:
            if o.name.startswith(near):
                for c in o.users_collection:
                    c.objects.unlink(o)
                coll.objects.link(o)
            else:
                bpy.data.objects.remove(o, do_unlink=True)


def main() -> None:
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    stages = {a for a in args if not a.startswith("--") and not a.endswith(".glb")} or {"all"}
    want = lambda s: s in stages or "all" in stages  # noqa: E731
    if "sheet" in stages:
        sheet()
    if bpy is None or not ({"model", "export", "shots", "save", "all"} & stages):
        return
    bpy.ops.wm.read_factory_settings(use_empty=True)
    reference_track()
    st = build()
    chunks = finish(st)
    if want("export"):
        export(chunks)
    if want("shots"):
        shots(st)
    if want("save"):
        coll = bpy.data.collections[TITLE]
        bpy.data.libraries.write(str(DATA / "balboa_park.blend"), {coll, *coll.children_recursive, *coll.all_objects},
                                 path_remap="ABSOLUTE", fake_user=True)


if __name__ == "__main__":
    main()
