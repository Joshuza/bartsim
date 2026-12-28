"""The outside of San Francisco International Airport station: the long silver building round the
tracks and the AirTrain station on its roof. The hall seen from the cab is
build_station_sfo.py; its walls and ceiling are lit by lamps baked from the inside, so from the
outside camera the hall was a black slab. This shell stands round it as open-air scenery, under the
game's sun and sky, with no baked light.

What it makes: silver panelled walls with one long dark window band each side, on a row of round
columns; the flat deck over the hall with its parapet; the AirTrain station on the deck, glass
screens under a shallow arched roof on steel struts; the dark mouth where the tracks come in from
the north. Exported as assets/sf/open_air/sfo_station_outside.glb, registered in
assets/sf/models.d/open_air_sfo_station.json (kind above_ground, route red).

How to run it, through the heavy slot like every Blender job (under a minute):
  python3 blender/procedural_textures.py sfo
  /Applications/Blender.app/Contents/MacOS/Blender --background \\
      --python-exit-code 1 --python blender/build_station_sfo_outside.py
  python3 blender/build_station_sfo_outside.py        # self-check, plain Python

Station frame as build_station_sfo.py: s along assets/sf/centerline_red.json, l metres left of the
middle track, u metres above its rail.

Facts, and where they come from:
  [OSM]    way 221663595, building=train_station: s -15681.6 to -15405, l -14.8 to -13.3 on the apron
           side and 12.7 to 13.5 on the garage side.
  [LIDAR]  the open-air stretches' tiles (data/open_air/red_south), read across the building every 20 m:
           the ground at u -6.9, the deck's parapet at 13.1 to 13.8, and the arched roof from s -15570
           to -15430, 21.0 at l -10, 23.0 at -5, 23.9 at 0 to 5, 22.8 at 10. These are over the rail as it was
           first drawn, 9.06 m above the sea. It runs at 15.35 m, so the
           code takes RAISED off each of them: the building did not move.
  [PHOTO]  Commons, Category:San Francisco International Airport station: "SFO station side view from
           AirTrain, July 2018.jpg" (the silver wall, its window band a little over a third of its
           height, the round columns about 17 m apart, the roof on struts) and "SFO station from
           AirTrain, July 2018.JPG" (the arch from the end, V struts, the glass screen, the deck).
  [ASSUMED] not measured; chosen to look right.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_station_sfo as HALL  # noqa: E402  the hall this stands round, and its numbers

ROOT = HALL.ROOT
GLB = ROOT / "assets" / "sf" / "open_air" / "sfo_station_outside.glb"
MODELS_D = ROOT / "assets" / "sf" / "models.d" / "open_air_sfo_station.json"

S0, S1 = -15691.0, -15405.0  # [OSM] its south end carried on 9 m, to cover the hall's concourse
APRON, GARAGE = -13.8, 13.2  # [OSM] the two long walls
RAISED = 6.29  # how much higher the rail is now than when the lidar was read against it
GROUND, BELLY, PARAPET = -7.6 - RAISED, -1.9, 13.8 - RAISED  # [LIDAR] the ground less a footing; [ASSUMED] the wall's lower edge; [LIDAR]
DECK_U = 6.7  # over the hall's roof; [ASSUMED] the roof deck behind its parapet
BAND = (1.6, 6.0)  # [PHOTO] the window band, at the height of the hall's own windows
FRAME_OUT, FRAME_U = 0.35, 0.5  # [PHOTO] the silver lips along the wall's edges and round the band, [ASSUMED] size
MULLION_EVERY = 1.6  # [ASSUMED]
COLUMN_EVERY, COLUMN_R = 17.0, 0.6  # [PHOTO], [ASSUMED] radius
MOUTH_U = 6.6  # over the hall's roof (BAY + 0.6): the underside where the tracks run in under the building
ARCH_S = (-15570.0, -15430.0)  # [LIDAR]
ARCH = tuple((l, u - RAISED) for l, u in ((-13.0, 19.6), (-10.0, 21.0), (-7.5, 22.1), (-5.0, 23.0), (-2.5, 23.6), (0.0, 23.9), (2.5, 24.0), (5.0, 23.8), (7.5, 23.4), (10.0, 22.8), (12.5, 21.8)))  # [LIDAR] (l, u)
ARCH_T = 0.45  # [PHOTO] the roof's white edge, [ASSUMED] depth
SCREEN_L, SCREEN_TOP = (-8.5, 9.0), DECK_U + 3.6  # [PHOTO] the glass screens along the AirTrain platform, [ASSUMED] places
STRUT_EVERY = 11.5  # [PHOTO] the roof's V struts, [ASSUMED] spacing


def _range(a: float, b: float, step: float) -> list[float]:
    return [a + step * k for k in range(math.ceil((b - a) / step))]


def arch_u(l: float) -> float:
    """The arched roof's top at l, between the lidar's readings."""
    for (l0, u0), (l1, u1) in zip(ARCH, ARCH[1:]):
        if l0 <= l <= l1:
            return u0 + (u1 - u0) * (l - l0) / (l1 - l0)
    raise ValueError(f"no roof at l {l}")


# ================================================================ Blender

def materials():
    import station_kit as K
    m, tex = K.material, HALL.TEX
    return SimpleNamespace(
        wall=m("sfo_cladding", (1, 1, 1), 0.45, 0.35, tex=tex / "cladding.jpg"),  # [PHOTO] silver metal panels
        frame=m("sfo_frame", (0.50, 0.53, 0.56), 0.4, 0.35),
        glass=m("sfo_band_glass", (0.035, 0.055, 0.07), 0.08, 0.1),  # [PHOTO] it reads near black with a blue sheen
        mullion=m("sfo_band_mullion", (0.20, 0.22, 0.24), 0.5, 0.3),
        window=m("sfo_clear", (0.72, 0.80, 0.82), 0.05, alpha=0.14, double=True),  # the hall's window glass and mullions, build_station_sfo.py
        hall_mullion=m("sfo_mullion", (0.35, 0.36, 0.37), 0.4, 0.8),
        screen=m("sfo_screen", (0.20, 0.27, 0.30), 0.08, 0.1, alpha=0.55, double=True),
        concrete=m("sfo_outside_concrete", (1, 1, 1), 0.9, tex=tex / "concrete.jpg"),
        deck=m("sfo_deck", (0.26, 0.26, 0.25), 0.95),
        dark=m("sfo_underside", (0.06, 0.06, 0.06), 0.95),
        roof=m("sfo_roofing", (1, 1, 1), 0.5, 0.3, tex=tex / "roofing.jpg"),
        rim=m("sfo_roof_rim", (0.66, 0.68, 0.69), 0.5),
        lining=m("sfo_roof_lining", (0.17, 0.18, 0.19), 0.7),  # [PHOTO] dark under the roof
        steel=m("sfo_strut", (0.55, 0.57, 0.59), 0.45, 0.3),
    )


def long_wall(st, M, side: str, w: float) -> None:
    """One long wall: panels, the window band with its mullions, silver lips, panels, and the columns under it."""
    import station_kit as K
    out = math.copysign(1.0, w)
    look = (w + out * 20.0, 3.0)
    for name, u0, u1 in (("low", BELLY, BAND[0]), ("high", BAND[1], PARAPET)):
        K.sweep(st, f"{side}_{name}", [(w, u0), (w, u1)], S0, S1, M.wall, look, tile=(3.2, 1.6))
    K.sweep(st, f"{side}_band", [(w - out * 0.35, BAND[0]), (w - out * 0.35, BAND[1])], S0, S1, M.glass, look, tile=(3.0, 3.0))
    for k, u in enumerate((BELLY, BAND[0] - FRAME_U, BAND[1], PARAPET - FRAME_U)):
        proud = 0.12 if k in (1, 2) else FRAME_OUT
        K.long_box(st, f"{side}_lip_{k}", (S0, S1), tuple(sorted((w - out * 0.4, w + out * proud))), (u, u + FRAME_U), M.frame)
    for k, s in enumerate(_range(S0 + 0.8, S1, MULLION_EVERY)):
        K.box(st, f"{side}_mullion_{k}", (s - 0.04, s + 0.04), tuple(sorted((w - out * 0.36, w - out * 0.18))), BAND, M.mullion, drop="z- z+")
    K.long_box(st, f"{side}_transom", (S0, S1), tuple(sorted((w - out * 0.36, w - out * 0.18))), (BAND[0] + 1.9, BAND[0] + 1.98), M.mullion)
    for k, s in enumerate(_range(S0 + 6.0, S1, COLUMN_EVERY)):
        K.cylinder(st, f"{side}_column_{k}", s, w - out * 1.6, (GROUND, BELLY), COLUMN_R, M.concrete, 20)


def body(st, M) -> None:
    """The building round the hall: both long walls, the ends, the underside, and the deck over it."""
    import station_kit as K
    for side, w in (("apron", APRON), ("garage", GARAGE)):
        long_wall(st, M, side, w)
        K.sweep(st, f"{side}_parapet", [(w - math.copysign(0.4, w), DECK_U), (w - math.copysign(0.4, w), PARAPET)], S0, S1, M.concrete, (0.0, DECK_U + 1.0), tile=(3.0, 3.0))
    K.sweep(st, "underside", [(APRON, BELLY), (GARAGE, BELLY)], S0, S1, M.concrete, (0.0, BELLY - 9.0), tile=(3.0, 3.0))
    K.sweep(st, "deck", [(APRON, DECK_U), (GARAGE, DECK_U)], S0, S1, M.deck, (0.0, DECK_U + 9.0), tile=(3.0, 3.0))
    for k, (l, look) in enumerate(((APRON + 5.0, APRON - 9.0), (GARAGE - 5.0, GARAGE + 9.0))):  # [PHOTO] dark recess behind the columns
        K.sweep(st, f"recess_{k}", [(l, GROUND), (l, BELLY)], S0, S1, M.dark, (look, -4.0), tile=(3.0, 3.0))
    K.box(st, "south_end", (S0, S0 + 0.3), (APRON, GARAGE), (BELLY, PARAPET), M.wall, (3.2, 1.6), drop="x+")
    K.box(st, "south_recess", (S0 + 0.1, S0 + 0.3), (APRON + 5.0, GARAGE - 5.0), (GROUND, BELLY), M.dark)
    # the north end: open below MOUTH_U, where the three tracks run in
    K.box(st, "north_end", (S1 - 0.3, S1), (APRON, GARAGE), (MOUTH_U, PARAPET), M.wall, (3.2, 1.6), drop="x-")
    K.box(st, "north_lip", (S1 - 0.3, S1 + 0.1), (APRON, GARAGE), (MOUTH_U - 0.2, MOUTH_U + 0.4), M.frame)
    hall_end = HALL.HALL_END
    K.sweep(st, "mouth_ceiling", [(APRON, MOUTH_U), (GARAGE, MOUTH_U)], hall_end, S1, M.concrete, (0.0, 0.0), tile=(3.0, 3.0))
    mouth_walls(st, M)
    for k, l in enumerate((APRON + 0.2, GARAGE - 0.2)):
        K.box(st, f"north_jamb_{k}", (S1 - 0.6, S1), (l - 0.25, l + 0.25), (BELLY, MOUTH_U), M.frame)


def mouth_walls(st, M) -> None:
    """The long walls' inner faces from the hall's end to the mouth, seen from the cab: the hall's own clear glass on a concrete foot,
    with its mullions and rails. [FILM 1:42.5] the glass runs on there."""
    import station_kit as K
    a, foot = HALL.HALL_END, HALL.PLAT + 0.1
    for side, w in (("r", APRON), ("l", GARAGE)):
        sgn = -1.0 if w > 0 else 1.0  # toward the tracks
        w += sgn * 0.45
        K.sweep(st, f"mouth_{side}", [(w, BELLY), (w, foot)], a, S1, M.concrete, (0.0, 3.0), tile=(3.0, 3.0))
        K.sweep(st, f"mouth_{side}_window", [(w, foot), (w, MOUTH_U)], a, S1 - 0.6, M.window, (0.0, 3.0), tile=(3.0, 3.0), crisp=True)
        near = tuple(sorted((w + sgn * 0.02, w + sgn * 0.08)))
        for k, s in enumerate(_range(a + HALL.MULLION_EVERY[side], S1 - 0.7, HALL.MULLION_EVERY[side])):
            K.box(st, f"mouth_{side}_mullion_{k}", (s - 0.04, s + 0.04), near, (foot, MOUTH_U), M.hall_mullion)
        for k, u in enumerate((HALL.PLAT + 0.15, HALL.PLAT + 1.9)):
            K.long_box(st, f"mouth_{side}_rail_{k}", (a, S1 - 0.6), near, (u - 0.04, u + 0.04), M.hall_mullion)


def airtrain_roof(st, M) -> None:
    """The AirTrain station on the deck: the arched roof with its white edges, struts and purlins, and the
    glass screens along the platform."""
    import station_kit as K
    a, b = ARCH_S
    top = list(ARCH)
    under = [(l, u - ARCH_T) for l, u in top]
    K.sweep(st, "roof", top, a, b, M.roof, (0.0, 90.0), tile=(1.6, 3.2))
    K.sweep(st, "roof_lining", under, a, b, M.lining, (0.0, -60.0), tile=(3.0, 3.0))
    for k, (l, u) in enumerate((top[0], top[-1])):
        K.sweep(st, f"roof_edge_{k}", [(l, u), (l, u - ARCH_T)], a, b, M.rim, (l * 4, u), tile=(3.0, 1.0))
    for k, s in enumerate((a, b)):
        K.prism(st, f"roof_end_{k}", [*[(l, u + 0.03) for l, u in top], *[(l, u - 0.25) for l, u in reversed(under)]], (s - 0.15, s + 0.15), M.rim, drop_top=False)
    for k, l in enumerate((-11.0, -7.0, -3.0, 1.0, 5.0, 9.0)):  # purlins
        K.pipe(st, f"purlin_{k}", [(st.x(a + 0.3), l, arch_u(l) - ARCH_T - 0.1), (st.x(b - 0.3), l, arch_u(l) - ARCH_T - 0.1)], 0.09, M.steel)
    for k, s in enumerate(_range(a + 6.0, b, STRUT_EVERY)):  # [PHOTO] two posts, each opening into a V across the roof
        for j, (foot, heads) in enumerate(((-4.5, (-11.0, -1.0)), (5.5, (1.0, 11.0)))):
            K.pipe(st, f"post_{k}_{j}", [(st.x(s), foot, DECK_U), (st.x(s), foot, DECK_U + 4.2)], 0.17, M.steel)
            for i, head in enumerate(heads):
                K.pipe(st, f"strut_{k}_{j}_{i}", [(st.x(s), foot, DECK_U + 4.2), (st.x(s), head, arch_u(head) - ARCH_T)], 0.12, M.steel)
    for side, l in zip("rl", SCREEN_L):
        K.long_box(st, f"screen_{side}", (a + 4.0, b - 4.0), (l - 0.02, l + 0.02), (DECK_U + 0.2, SCREEN_TOP), M.screen, crisp=True)
        for j, u in enumerate((DECK_U + 0.2, DECK_U + 1.3, SCREEN_TOP)):
            K.long_box(st, f"screen_{side}_rail_{j}", (a + 4.0, b - 4.0), (l - 0.05, l + 0.05), (u - 0.05, u + 0.05), M.steel)
        for k, s in enumerate(_range(a + 4.0, b - 3.9, 2.4)):
            K.box(st, f"screen_{side}_post_{k}", (s - 0.05, s + 0.05), (l - 0.05, l + 0.05), (DECK_U, SCREEN_TOP), M.steel, drop="z-")
    # [PHOTO][LIDAR] plant and stair heads on the rest of the deck, pale boxes 1 to 2.5 m high
    for k, (s, l, long, wide, high) in enumerate(((-15670.0, -4.0, 9.0, 7.0, 2.6), (-15648.0, 4.0, 14.0, 5.0, 2.0), (-15622.0, -1.0, 8.0, 6.0, 2.8), (-15596.0, 5.0, 12.0, 4.0, 1.6), (-15416.0, 2.0, 7.0, 8.0, 2.4))):
        K.box(st, f"plant_{k}", (s, s + long), (l, l + wide), (DECK_U, DECK_U + high), M.wall, (3.2, 1.6), drop="z-")


def run() -> None:
    import bpy
    import station_details as D
    import station_kit as K
    import station_open as O
    bpy.ops.wm.read_factory_settings(use_empty=True)
    K.reset_datablocks("sfo_outside", HALL.NAME)
    st = K.Station("sfo_outside", HALL.NAME, S0, S1, centerline=HALL.CENTERLINE)
    M = materials()
    body(st, M)
    airtrain_roof(st, M)
    chunks = K.bake_chunks(st, O.chunks_of(S0, S1, 75.0), ROOT / "data" / "stations" / "sfo" / "bake_outside", bake=False, bend=True, merge=True)
    for c in chunks:
        c.name = c.name.replace("station_", "outside_", 1)  # scenery, so the game treats it as open air
    for l in (0.0, HALL.TRACK_L, HALL.TRACK_R):
        O.check_clear(st, chunks, l, from_s=HALL.BUMPER)
    glb = O.model_path(GLB)
    res = K.export_glb(chunks, glb, D.JPEG_QUALITY)
    if glb != GLB:  # a trial build stays out of the game's model list
        print("[sfo_outside] trial build in", glb, json.dumps(res), flush=True)
        return
    MODELS_D.write_text(json.dumps({"url": "sf/open_air/sfo_station_outside.glb", "kind": "above_ground", "route": "red",
                                    "name": "SFO station from outside", "s0": S0, "s1": S1}, indent=1) + "\n")
    assert res["triangles"] < 120_000, res
    print("[sfo_outside]", json.dumps(res), flush=True)


def check() -> None:
    """Plain Python: the shell clears the hall it stands round."""
    L = HALL.layout()
    assert APRON < L.wall_r - 0.3 and GARAGE > L.wall_l + 0.3 and S0 < HALL.CONCOURSE_END - 0.3 and S1 > HALL.HALL_END + 0.3
    assert BELLY < HALL.SOFFIT and MOUTH_U > HALL.BAY and MOUTH_U < DECK_U < PARAPET < SCREEN_TOP < min(u for _, u in ARCH)
    assert abs(arch_u(1.25) - (23.95 - RAISED)) < 1e-6
    print("build_station_sfo_outside self-check passed")


if __name__ == "__main__":
    try:
        import bpy  # noqa: F401
    except ImportError:
        check()
    else:
        run()
