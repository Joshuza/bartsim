"""Build the Transbay Tube and its approaches (Embarcadero to the Oakland portal) and export glTF.

Run headless (one Blender at a time, about 1.5 GB of memory), then
`cd sim && npm run optimize`:
  nice -n 10 /Applications/Blender.app/Contents/MacOS/Blender \
      --background --python blender/build_transbay_tube.py -- [--rebake] [--no-render] [--shots 12000,15000]
  then the other bore:  ... --python blender/build_transbay_tube.py -- --track other --no-render

Reads  assets/sf/centerline_west_oakland.json (pipeline/build_centerline.py --route west-oakland),
       assets/sf/sections.json (the stretch pipeline/align_film_extend.py appended: which kind of
       tunnel is where, the film's lights), assets/sf/track_west_oakland.glb for the renders.
Writes assets/sf/tunnels/transbay_tube_s<s0>_s<s1>.glb, one file per PIECE_M of line (chunks
       tunnel_s10642_s10750, ... with s0 and s1 extras, as the tunnel files), their entries in
       assets/sf/models.d/, the tube kit's baked textures in data/tube/tex/, and cab renders with
       the sim's lighting in data/tube/shots/.

It is the tunnel kit (blender/build_tunnels.py and its tunnel_*.py modules) with one more kit, the
tube: the kit's sweeping, parts, lights, decals, baking, headwalls and renders are imported and
used as they are. The kit knows its kits by name, so register_tube_kit() below adds the tube's
cross-section, services, headwall opening and decal surfaces to its tables, and swaps in the tube's
own light fittings while tube pieces are baked and built. Three kits are used here:
  steel  the ring-lined bore from Embarcadero to the San Francisco ventilation structure (as the SF stretch)
  tube   the immersed tube's train bore; the two ventilation structures are the same section lit
         brighter, as the film shows them, with a ring frame where each begins
  box    the cut-and-cover approach from the Oakland ventilation structure to the portal
The steel and box kits come from the SF kit's cache (data/tunnel_kit/tex/) unchanged, so their
images are byte for byte the ones in the SF tunnel files and the optimizer stores them once. Only the
tube kit is baked here, into data/tube/tex/.

The tube's cross-section. A binocular (spectacle) section: two circular train bores side by side in
one steel shell, with a central gallery between them, an exhaust duct above a service corridor.
From the train you see one circular bore; the gallery is behind its left wall (trains run on the
right, so the other bore lies left), with doors into it.
  [BART]   BART, "Transbay Tube" history pages and fact sheets; [WIKI] Wikipedia "Transbay Tube".
  [FILM]   read off the clean excerpt footage/transbay_tube_zoom_background.mp4.
  ASSUMED  no published figure.
"""
import contextlib
import json
import math
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix

sys.path.insert(0, str(Path(__file__).resolve().parent))  # Blender does not put the script's folder on the path
import tunnel_common as tc  # noqa: E402
import tunnel_decals as td  # noqa: E402
import tunnel_geometry as tg  # noqa: E402
import tunnel_layout as tl  # noqa: E402
import tunnel_materials as tm  # noqa: E402
import tunnel_parts as tp  # noqa: E402
import tunnel_shots as ts  # noqa: E402
import build_tunnels as bt  # noqa: E402
import tunnel_clearance  # noqa: E402

ROOT = tc.ROOT
CENTERLINE = ROOT / "assets" / "sf" / "centerline_west_oakland.json"
OLD_FILES = [ROOT / "assets" / "sf" / "transbay_tube.glb", ROOT / "assets" / "sf" / "transbay_tube.web.glb",
             ROOT / "assets" / "sf" / "models.d" / "transbay_tube.json"]  # an older build's one file for the whole line
PIECE_M = 1500.0  # the sim loads the tube ahead of the train in pieces this long
TRACK_GLB = ROOT / "assets" / "sf" / "track_west_oakland.glb"
WORK = ROOT / "data" / "tube"
FILM_TINT = WORK / "film_tint.json"  # written by pipeline/tube_compare.py, in a folder git leaves out
FILM_TINT_KEPT = {'10761': (0.564, 0.527, 0.588), '10828': (0.735, 0.707, 0.818), '15865': (1.69, 1.384, 1.234), '16215': (0.495, 0.472, 0.53), '16647': (0.339, 0.326, 0.363), '16717': (0.643, 0.622, 0.719)}  # its values of December 2026, by section start, for where the file is missing
OTHER_LINE = ROOT / "assets" / "sf" / "centerline_yellow_toward_balboa_park.json"  # pipeline/build_reverse_lines.py
S_FROM = 10642.0  # where assets/sf/centerline.json (and so tunnel.glb) ends; the same point on both centerlines
FT, IN = tc.FT, tc.IN

# ------------------------------------------------------------ the tube's train bore
# [NTSB] National Transportation Safety Board, Railroad Accident Report RAR-79-05 (the 1979 tube
# fire), Figure 3 "Typical Section of Transbay Tube" (page 8) and Appendix B "Transbay Tube Door and
# Damper Locations" (page 29), https://www.ntsb.gov/investigations/AccidentReports/Reports/RAR7905.pdf
# (public domain; copies in data/stations/west_oakland/photos_tube/). Looking east, our track is M2,
# the right-hand bore; the gallery and the other bore are to its left.
TUBE_R = (8 * 12 + 6) * IN       # [NTSB] bore radius 8 ft 6 in
TUBE_LEFT = 8 * IN               # [NTSB] the track lies 8 in off the bore centre, away from the gallery
TUBE_UP = 1.59                   # [NTSB] bore centre above top of rail, scaled off Figure 3 (radius as the scale)
TRACK_CENTRES = (26 * 12 + 4) * IN                      # [NTSB] 26 ft 4 in between the two tracks
GALLERY_HALF = 4 * FT                                   # [NTSB] the gallery is 8 ft wide
TUBE_WALK_EDGE = TRACK_CENTRES / 2 - GALLERY_HALF - 2.5 * FT   # [NTSB] walkway 2 ft 6 in wide against the gallery wall
TUBE_WALK_TOP = (2 * 12 + 4) * IN                       # [NTSB] walkway top 2 ft 4 in above the rail
TUBE_FLOOR = tc.FLOOR            # as the track model's slab, so the two meet
# [NTSB] Appendix B lists a gallery door with a ventilation damper every 0.19 to 0.21 mi, doors
# numbered every third; so a door about every 330 ft, one per tube section (57 sections, [WIKI]).
# [WIKI] https://en.wikipedia.org/wiki/Transbay_Tube (citing the NTSB report): 56 doors in each
# bore, about 330 ft apart, into the lower gallery, locked from the gallery side and opened inward
# from the trackway with emergency hardware. Size ASSUMED: a standard 3 ft by 6 ft 8 in steel door
# with its sill on the walkway, and a push bar at about 1 m.
DOOR_EVERY = 330 * FT
DOOR_WIDE, DOOR_TALL, DOOR_BAR_UP = 3 * FT, (6 * 12 + 8) * IN, 1.0
# [PHOTO] 4300streetcar, "BART train with open door in Transbay Tube August 2022 2" (CC BY 4.0,
# https://commons.wikimedia.org/wiki/File:BART_train_with_open_door_in_Transbay_Tube_August_2022_2.jpg,
# data/stations/west_oakland/photos_tube/): the yellow sign on the gallery wall points to the doors.
# A black double arrow with EXIT in it, the door number at each end and the distance to it ("DOOR 25
# 185'" one way, "DOOR 24 125'" the other), about 2.4 times as long as it is tall. Its size is ASSUMED
# from those proportions; its height is the film's. It stands 125 ft from one door of a 310 ft pair,
# and the sim puts one sign there in every interval (ASSUMED).
SIGN_ALONG, SIGN_TALL, SIGN_UP = 0.90, 0.38, 1.9
SIGN_FROM_DOOR = DOOR_EVERY * 125 / 310
LIGHT_DEG = 42                  # [FILM] fittings high on the left, as in the SF bores
VENT_LIGHT_EVERY = 4.0          # [FILM] the ventilation structures and the yellow stretch are lit far more densely than the tube

# Film colour per section type, a factor on the baked light and base colour (as tunnel_common.FILM_TINT).
# Set from the excerpt: the tube reads warm grey-brown, the San Francisco ventilation structure
# and the Oakland one bright white.
TUBE_TINT = (0.52, 0.47, 0.42)
# The stretch the film shows yellow (s 15865 to 16215, sections.json "yellow-lit") is the tube's
# lining under denser lights, not a yellow wall. [FILM] reads it a saturated amber, (183, 124, 19) at
# frame 52412, but the 2025 Cab Cam (data/cabcam/red, f0486 to f0496, Embarcadero to West Oakland)
# shows one brighter stretch of the same warm grey: its left wall's median reads (147, 144, 111),
# b/g 0.77, where the tube either side reads b/g 0.81 to 0.85 at half the brightness. So it keeps
# the tube's tint and its dense lights, with BRIGHT_WARMTH more warmth easing in and out over
# BRIGHT_EASE_M; a hard edge read as a patch of yellow.
BRIGHT_WARMTH = 0.06
BRIGHT_EASE_M = 120.0
PORTAL_SWING_M = 0.08  # how far a car swings out on the gentle curve before the Oakland portal, and a little over (one_box_at_the_portal)
WIDE_FROM_S = 17566.3  # [ASSUMED] the one wide box starts here at the latest, where it began when the tracks met at 4.3 m
# [CABCAM] the same frames' wall b/g wanders 0.81 to 0.85 and the brightness by about a tenth from
# frame to frame (exposure is part of that). The lining's tint wanders with it: warmth and grime as
# slow waves along the tube, set per WANDER_M piece and quantized so pieces share materials.
# Amplitudes and wavelengths ASSUMED, small and slow enough that neighbouring pieces differ by about
# one step (1 %), which does not show as an edge.
WANDER_M = 50.0
WARMTH_WAVES = [(0.020, 730.0), (0.012, 1910.0)]  # (amplitude, wavelength in metres)
GRIME_WAVES = [(0.030, 900.0), (0.020, 2300.0)]
WANDER_STEP = 0.01
VENT_TINTS = [(0.95, 0.95, 0.92), (0.90, 0.88, 0.80)]


def tube_point(theta: float, r: float = TUBE_R) -> tuple[float, float]:
    """A point of the tube's bore; theta runs from the left springline (0) over the crown (pi/2)."""
    return TUBE_LEFT + r * math.cos(theta), TUBE_UP + r * math.sin(theta)


def tube_skin() -> np.ndarray:
    """The tube's lining as one polyline, in the order tunnel_geometry.skin_profile uses: up the
    walkway face, along its top, around the bore over the crown, back along the floor."""
    a0 = math.asin((TUBE_WALK_TOP - TUBE_UP) / TUBE_R)
    a1 = math.pi - math.asin((TUBE_FLOOR - TUBE_UP) / TUBE_R)
    arc = [tube_point(a0 + (a1 - a0) * i / 40) for i in range(41)]
    return np.array([(TUBE_WALK_EDGE, TUBE_FLOOR), (TUBE_WALK_EDGE, TUBE_WALK_TOP), *arc, (TUBE_WALK_EDGE, TUBE_FLOOR)])


def tube_services() -> list[list[tuple[float, float]]]:
    """[FILM] What runs along the tube, read from the excerpt: a wide cable tray on the crown, two
    large pipes high on the right, a conduit and a handrail at shoulder height on the left. Sizes ASSUMED."""
    poly = tg.polygon
    x, y = tube_point(math.radians(90), TUBE_R - 0.12)
    crown = [(x - 0.30, y - 0.06), (x + 0.30, y - 0.06), (x + 0.30, y + 0.04), (x - 0.30, y + 0.04)]
    pipes = [poly(*tube_point(math.radians(a), TUBE_R - 0.16), 0.11, 8) for a in (128, 140)]
    conduit = poly(*tube_point(math.radians(20), TUBE_R - 0.06), 0.035)
    rail = poly(*tube_point(math.radians(-2), TUBE_R - 0.12), 0.022)
    return [crown, *pipes, conduit, rail]


def tube_opening() -> list[tuple[float, float]]:
    a0 = math.asin((TUBE_WALK_TOP - TUBE_UP) / TUBE_R)
    a1 = math.pi - math.asin((TUBE_FLOOR - TUBE_UP) / TUBE_R)
    return [tube_point(a0 + (a1 - a0) * i / 24) for i in range(25)] + [(TUBE_WALK_EDGE, TUBE_FLOOR), (TUBE_WALK_EDGE, TUBE_WALK_TOP)]


def tube_decal_surface() -> list[tuple[np.ndarray, str]]:
    r = TUBE_R - td.INSET

    def arc(d0: float, d1: float) -> np.ndarray:
        return np.array([tube_point(math.radians(d), r) for d in np.linspace(d0, d1, max(2, int(abs(d1 - d0) / 6)))])
    low = math.degrees(math.asin((TUBE_WALK_TOP + 0.15 - TUBE_UP) / r))
    return [(arc(low, 62), "wall"), (arc(62, 118), "crown"), (arc(118, 200), "wall"), (arc(200, 228), "low")]


def register_tube_kit() -> None:
    """Teach the tunnel kit's tables about the tube (see the header)."""
    by_kind = {"skin_profile": (tg, lambda: tube_skin()), "service_profiles": (tg, lambda: tube_services()),
               "opening": (tl, lambda: tube_opening()), "surface": (td, lambda: tube_decal_surface())}
    for name, (module, tube_version) in by_kind.items():
        kit_version = getattr(module, name)
        setattr(module, name, lambda kind, *at, _kit=kit_version, _tube=tube_version: _tube() if kind == "tube" else _kit(kind, *at))
    tl.KIT_OF_TYPE.update({"transbay_tube": "tube", "ventilation_structure": "tube", "aerial": None})
    tl.SIZE["tube"] = 0
    tc.KIT_TINT["tube"] = TUBE_TINT
    td.PER_100M["tube"] = 12  # [FILM] the tube's lining is cleaner than the SF bores
    ts.SHOTS_DIR, ts.TRACK_GLB = WORK / "shots", TRACK_GLB


# ------------------------------------------------------------ the tube's own parts

def on_tube(theta: float, inset: float) -> Matrix:
    """Places a part modelled at the origin (its +up pointing at the lining) on the tube's bore at
    angle theta, `inset` metres inside it (as tunnel_parts.on_bore for the SF bores)."""
    left, up = tube_point(theta, TUBE_R - inset)
    return Matrix.Translation((0, left, up)) @ Matrix.Rotation(theta - math.pi / 2, 4, "X")


def wall_angle(up: float) -> float:
    """The angle on the tube's bore at a height above the rail (the left wall)."""
    return math.asin((up - TUBE_UP) / TUBE_R)


def curved_part(kit: tg.Kit, name: str, rows: list[tuple[float, list[tuple]]], materials: list) -> bpy.types.Mesh:
    """tunnel_parts.box_part for a part that follows the curved wall: rows of (theta, boxes), each
    row's boxes set on the bore at its own angle."""
    import bmesh
    bm = bmesh.new()
    for theta, boxes in rows:
        place = on_tube(theta, 0.0)
        for a0, a1, l0, l1, u0, u1, mi in boxes:
            centre = Matrix.Translation(((a0 + a1) / 2, (l0 + l1) / 2, (u0 + u1) / 2))
            made = bmesh.ops.create_cube(bm, size=1.0, matrix=place @ centre @ Matrix.Diagonal((a1 - a0, abs(l1 - l0), u1 - u0, 1.0)))
            for f in {f for v in made["verts"] for f in v.link_faces}:
                f.material_index = mi
    return tp.finish_part(kit, bm, name, materials)


def gallery_door(kit: tg.Kit) -> bpy.types.Mesh:
    """A gallery door on the curved wall above the walkway: the grey leaf, a dark frame round its
    sides and head, and a push bar. Built in strips up the wall so it lies on the lining."""
    m = kit.materials
    t0, t1 = wall_angle(TUBE_WALK_TOP), wall_angle(TUBE_WALK_TOP + DOOR_TALL)
    steps = 10
    half = TUBE_R * (t1 - t0) / steps / 2 + 0.002  # each strip's half height round the wall, overlapping a little
    w, jamb = DOOR_WIDE / 2, 0.06
    rows = []
    for k in range(steps):
        boxes = [(-w, w, -half, half, -0.02, 0.0, 0),                 # leaf, 2 cm proud of the lining
                 (-w - jamb, -w, -half, half, -0.05, 0.0, 1), (w, w + jamb, -half, half, -0.05, 0.0, 1)]
        rows.append((t0 + (k + 0.5) * (t1 - t0) / steps, boxes))
    rows.append((t1 + jamb / 2 / TUBE_R, [(-w - jamb, w + jamb, -jamb / 2, jamb / 2, -0.05, 0.0, 1)]))  # head
    rows.append((wall_angle(TUBE_WALK_TOP + DOOR_BAR_UP), [(-w + 0.08, w - 0.08, -0.03, 0.03, -0.09, -0.02, 2)]))
    return curved_part(kit, "tube_gallery_door", rows, [m["services"], m["steel_dark"], m["bracket"]])


def sign_picture() -> np.ndarray:
    """[DRAWN] after the photo: a black double arrow on yellow with EXIT in it, in plain block
    letters (Blender's Python has no font library). The door numbers and distances differ on
    every sign and are left off."""
    h, w = 300, 720
    y, x = np.mgrid[0:h, 0:w] / h  # in sign heights, x from 0 to 2.4
    yellow, black = np.array((0.95, 0.87, 0.42)), np.array((0.04, 0.04, 0.04))  # sRGB of linear (0.89, 0.73, 0.15)
    tip, head, mid = 0.14, 0.38, 0.5
    reach = np.minimum(x - tip, 2.4 - tip - x)  # distance in from the nearer arrow tip
    arrow = (reach >= 0) & np.where(reach < head, np.abs(y - mid) < 0.40 * reach / head, np.abs(y - mid) < 0.21)
    # EXIT, 0.4 tall, centred: each letter as strokes (x0, x1, y0, y1) in its own 0.24 x 0.4 box
    def letter(x0: float, strokes: list[tuple]) -> np.ndarray:
        m = np.zeros((h, w), bool)
        for a0, a1, b0, b1 in strokes:
            m |= (x >= x0 + a0) & (x <= x0 + a1) & (y >= 0.3 + b0) & (y <= 0.3 + b1)
        return m
    s = 0.06  # stroke width
    e = letter(0.70, [(0, s, 0, 0.4), (0, 0.22, 0, s), (0, 0.18, 0.2 - s / 2, 0.2 + s / 2), (0, 0.22, 0.4 - s, 0.4)])
    xx = (x >= 0.98) & (x <= 1.24) & (y >= 0.3) & (y <= 0.7) & ((np.abs((x - 0.98) - (y - 0.3) * 0.65) < s * 0.6) | (np.abs((x - 0.98) - (0.7 - y) * 0.65) < s * 0.6))
    i = letter(1.32, [(0, s, 0, 0.4)])
    tt = letter(1.46, [(0, 0.24, 0, s), (0.12 - s / 2, 0.12 + s / 2, 0, 0.4)])
    text = e | xx | i | tt
    return np.where((arrow & ~text)[..., None], black, yellow).astype(np.float32)


def exit_sign(kit: tg.Kit) -> bpy.types.Mesh:
    """The direction sign: a thin yellow plate on the wall with the picture on its face."""
    # [FILM] it reads a saturated yellow, (196, 167, 59) beside the wall's (115, 99, 85) at film frame
    # 50262 (data/tube/shots/film_s13346_f50262.jpg). It is not baked, so its emission is its light,
    # which the sim scales by MODELS.emissiveScale.tunnel like the lining's. The flat panel before it
    # (emission 2.5) rendered (245, 228, 127), near white.
    picture = tm.image_material("tube_exit_sign", sign_picture(), 0.31)
    a, u = SIGN_ALONG / 2, SIGN_TALL / 2
    mesh = tp.box_part(kit, "tube_exit_sign", [(-a, a, -u, u, -0.02, 0.0, 0)], [picture], on_tube(wall_angle(SIGN_UP), 0.0))
    co = tg.mesh_co(mesh)
    uv = np.array([((co[mesh.loops[li].vertex_index][0] + a) / SIGN_ALONG,
                    (co[mesh.loops[li].vertex_index][2] - SIGN_UP + u) / SIGN_TALL) for li in range(len(mesh.loops))])
    mesh.uv_layers.new(name="UVMap").data.foreach_set("uv", np.clip(uv, 0.01, 0.99).ravel())
    return mesh


def tube_parts(kit: tg.Kit) -> dict[str, bpy.types.Mesh]:
    """Light fittings and crown hangers placed on the tube's bore, under the
    names the kit's build looks up (bore_light, bore_bracket), plus the gallery doors
    and the exit signs between them."""
    m = kit.materials
    fitting = [(-0.63, 0.63, -0.09, 0.09, -0.08, 0.0, 0), (-0.60, 0.60, -0.06, 0.06, -0.10, -0.08, 1)]
    hangers = [(-0.12, 0.12, s * 0.26 - 0.03, s * 0.26 + 0.03, -0.20, -0.14, 0) for s in (-1, 1)]
    return {"bore_light": tp.box_part(kit, "tube_light", fitting, [m["housing"], m["lamp"]], on_tube(math.radians(LIGHT_DEG), 0.02)),
            "bore_bracket": tp.box_part(kit, "tube_bracket", hangers, [m["bracket"]], on_tube(math.pi / 2, 0.0)),
            "door": gallery_door(kit),
            "exit_sign": exit_sign(kit)}


@contextlib.contextmanager
def parts_for(kit: tg.Kit, kind: str, tube: dict[str, bpy.types.Mesh]):
    """While building or baking the tube, the kit's bore parts are the tube's."""
    kept = {k: kit.parts.get(k) for k in tube}
    if kind == "tube":
        kit.parts.update(tube)
    try:
        yield
    finally:
        if kind == "tube":
            kit.parts.update(kept)


# ------------------------------------------------------------ sections and building

def stretch_sections(track: tc.Track) -> list[dict]:
    """The kit sections from S_FROM on (tunnel_layout.load_sections with the range set to this
    stretch), each with its film colour, and the ventilation structures marked for dense lights."""
    if "--range" not in tc.ARGS:
        tc.ARGS += ["--range", f"{S_FROM},{track.s[-1]}"]  # tunnel_common.arg reads this list
    rows = tl.load_sections(track)
    # The film's colour per stretch, measured on the last build's renders by pipeline/tube_compare.py.
    measured = json.loads(FILM_TINT.read_text()) if FILM_TINT.exists() else FILM_TINT_KEPT
    listed = json.loads(tc.SECTIONS.read_text())["sections"]
    vents = [r for r in listed if r.get("type") == "ventilation_structure"]
    for row in rows:
        mid = (row["s0"] + row["s1"]) / 2
        here = next((r for r in listed if r["s0"] <= mid < r["s1"]), {})
        row["vent"] = next((i for i, v in enumerate(vents) if v is here), None)
        if row["vent"] is not None:
            row["tint"] = VENT_TINTS[min(row["vent"], len(VENT_TINTS) - 1)]
        elif row["kit"] != "steel":  # load_sections tinted it already; film_colour below applies FILM_HUE once
            row["tint"] = tc.FILM_TINT.get(round(row["s0"]), tc.KIT_TINT[row["kit"]])
        row["bright"] = "yellow-lit" in here.get("notes", "").lower()
        # [FILM][CABCAM] the ventilation structures and the bright stretch are lit far brighter than the tube
        row["dense"] = row["vent"] is not None or row["bright"]
        # The film sets the colour cast only, as for the SF tunnels (tunnel_common.film_colour); the
        # ventilation structures are brighter through their denser lights.
        if row["kit"] != "steel":
            row["tint"] = tc.film_colour(measured.get(str(round(row["s0"])), row["tint"]), row["kit"])
    for row in rows:  # the Cab Cam's level and hue in the tube (tunnel_common.TYPE_FIT)
        if row["kit"] == "tube":
            row["tint"] = tc.type_fit(row["tint"], "tube")
    plain = next(r["tint"] for r in rows if r["kit"] == "tube" and r["vent"] is None and not r["bright"])
    for row in rows:  # the bright stretch's own measurement is the film's amber: the tube's tint instead
        if row["bright"]:
            row["tint"] = plain
    return rows


def warmth_at(s: float, bright: list[tuple[float, float]]) -> tuple[float, float]:
    """(warmth, grime) of the tube's lining at s (our arclength): the slow waves, plus the bright
    stretches' (s0, s1) warmth eased in and out at their ends."""
    warm = sum(a * math.sin(2 * math.pi * s / w) for a, w in WARMTH_WAVES)
    grime = sum(a * math.sin(2 * math.pi * s / w + 1.0) for a, w in GRIME_WAVES)
    for s0, s1 in bright:
        ease = min(s - s0 + BRIGHT_EASE_M, s1 - s + BRIGHT_EASE_M) / (2 * BRIGHT_EASE_M)
        warm += BRIGHT_WARMTH * (3 * min(max(ease, 0.0), 1.0) ** 2 - 2 * min(max(ease, 0.0), 1.0) ** 3)
    q = lambda x: round(x / WANDER_STEP) * WANDER_STEP  # noqa: E731
    return q(warm), q(grime)


def wandered(tint: tuple, warm: float, grime: float) -> tuple:
    """tint warmer (more red, less blue) by warm and darker by grime, at nearly the same luma for warm."""
    r, g, b = tint
    return (r * (1 + 0.5 * warm) * (1 - grime), g * (1 + 0.1 * warm) * (1 - grime), b * (1 - warm) * (1 - grime))


def wander_pieces(row: dict, a: float, b: float, bright: list[tuple[float, float]], to_main) -> list[tuple[float, float, dict]]:
    """[a, b] of a tube row cut on the WANDER_M grid, each piece with its wandered tint (by our
    track's arclength, to_main, so both bores wander together). Other rows are one piece."""
    if row["kit"] != "tube" or row["vent"] is not None:
        return [(a, b, row)]
    cuts = [a, *np.arange(math.floor(a / WANDER_M + 1) * WANDER_M, b - 1.0, WANDER_M), b]
    return [(x, y, dict(row, tint=wandered(row["tint"], *warmth_at(float(to_main((x + y) / 2)), bright))))
            for x, y in zip(cuts, cuts[1:]) if y - x > 0.5]


def door_positions(track: tc.Track, a: float, b: float) -> list[float]:
    """[NTSB] The gallery doors: door 56 at milepost 3.44, the rest every DOOR_EVERY toward San Francisco
    (the table lists every third door, 0.19 to 0.21 mi apart). Mileposts are placed from the Oakland
    portal, where OpenStreetMap's tunnel ends, as pipeline/transbay_profile.py does."""
    s_portal = next(g["s1"] for g in track.data["segments"] if g["kind"] == "tunnel" and g["s1"] > S_FROM)
    door_56 = s_portal - (3.44 - 2.67) * 1609.344
    k0, k1 = math.ceil((door_56 - b) / DOOR_EVERY), math.floor((door_56 - a) / DOOR_EVERY)
    return sorted(door_56 - k * DOOR_EVERY for k in range(max(k0, 0), k1 + 1))


def vent_lights(row: dict) -> list[float]:
    first, count = tg.grid_positions(row["s0"] + 1.0, row["s1"] - 1.0, VENT_LIGHT_EVERY, 0.5)
    return [first + i * VENT_LIGHT_EVERY for i in range(count)]


def build(kit: tg.Kit, track: tc.Track, rows: list[dict], tube: dict, doors_at, s_main=None) -> list[bpy.types.Object]:
    """tunnel_layout.build_all for this stretch: the same pieces, headwalls and 250 m chunks,
    with the tube's parts swapped in for tube pieces, gallery doors (doors_at(a, b): where they
    are on this track), and a ring frame where each ventilation structure begins. For the other
    bore (s_main given: its arclength -> ours) the film's landmarks are left out and each
    chunk's s0 and s1 extras are on our track, as tunnel_layout.build_all does."""
    main = s_main is None
    listed = tl.landmarks("wall_light") if main else None
    for row in rows:
        row["lights"] = vent_lights(row) if row["dense"] else tl.section_lights(row, listed)
        row["segs"] = tl.light_segments(row["lights"], row["s0"], row["s1"])  # planned once, shared by the wander pieces
        row["twin"] = main
    for prev, nxt in zip(rows, rows[1:]):  # laps the next piece, as in tunnel_layout.build_all
        prev["runs_on"] = prev["kit"] == nxt["kit"] and abs(prev["s1"] - nxt["s0"]) < 0.5
    to_main = (lambda x: x) if main else s_main
    bright = [tuple(sorted(float(to_main(v)) for v in (r["s0"], r["s1"]))) for r in rows if r.get("bright")]  # by our arclength
    chunks = []
    start, end = (S_FROM, track.s[-1]) if main else (rows[0]["s0"], rows[-1]["s1"])
    edges = np.arange(math.floor(start / tc.CHUNK_M) * tc.CHUNK_M, end + tc.CHUNK_M, tc.CHUNK_M)
    for c0, c1 in zip(edges, edges[1:]):
        c0 = max(c0, start)
        parts = []
        for row in rows:
            a, b = max(row["s0"], c0), min(row["s1"], c1)
            if b - a <= tl.MIN_PIECE_M:
                continue
            with parts_for(kit, row["kit"], tube):
                for x, y, piece in wander_pieces(row, a, b, bright, to_main):
                    parts += tl.build_piece(kit, track, piece, x, y, math.floor(c0 / tc.TILE))
            if main and row["kit"] in ("box", "wide"):  # its outside by the Oakland portal
                parts += tl.cover(kit, track, row, a, b, to_main, True)
            if row["kit"] == "tube" and row["vent"] is None:
                doors = doors_at(a + 1.0, b - 1.0)
                signs = [d + SIGN_FROM_DOOR for d in doors_at(a + 1.0 - SIGN_FROM_DOOR, b - 1.0 - SIGN_FROM_DOOR)]
                for key, at in (("door", doors), ("exit_sign", signs)):
                    if at:
                        parts.append(tg.placed(kit, track, f"{key}s_{a:.0f}", tube[key], at, a, b))
            if row["vent"] is not None and c0 <= row["s0"] < c1:
                parts.append(tg.placed(kit, track, f"frame_{a:.0f}", kit.parts["bulkhead_tube"], [row["s0"] + 0.5], a, b))
        for prev, nxt in zip(rows, rows[1:]):
            sizes = sorted([prev["kit"], nxt["kit"]], key=tl.SIZE.get)
            if abs(prev["s1"] - nxt["s0"]) < 0.5 and c0 <= nxt["s0"] < c1 and tl.SIZE[sizes[0]] != tl.SIZE[sizes[1]]:
                parts.append(tl.portal(kit, track, nxt["s0"], *sizes, tm.tinted(kit, kit.materials["portal"], nxt["tint"]),
                                       None if main else float(to_main(nxt["s0"]))))
        if not main and c0 <= rows[0]["s0"] < c1:  # its bore opens into the box our own build draws beside ours: the wall
            # round that mouth was missing, and the outside camera saw out of the tunnel there
            face = tm.tinted(kit, kit.materials["portal"], rows[0]["tint"])
            parts.append(tl.portal(kit, track, rows[0]["s0"], rows[0]["kit"], "headwall", face, float(to_main(rows[0]["s0"]))))
            parts.append(between_faces(kit, track, rows[0]["s0"], float(to_main(rows[0]["s0"])), face))
        if parts:
            lo, hi = (float(c0), float(min(c1, track.s[-1]))) if main else \
                (float(np.min(s_main(np.linspace(c0, c1, 50)))), float(np.max(s_main(np.linspace(c0, c1, 50)))))
            obj = tl.join(parts, f"tunnel_s{round(lo):05d}_s{round(hi):05d}")
            obj["s0"], obj["s1"] = lo, hi
            chunks.append(obj)
            for me in [m for m in bpy.data.meshes if m.users == 0 and not m.use_fake_user]:
                bpy.data.meshes.remove(me)
    return chunks


def between_faces(kit: tg.Kit, track: tc.Track, s: float, s_main: float, material: bpy.types.Material) -> bpy.types.Object:
    """The end wall between the two faces where the other bore opens into the room our build draws. Our
    face ends at the box's outline (BOX_LEFT + COVER_WALL_M left of ours) and the other bore's at the same distance on
    its side, so a strip of the room's end wall stood open between them and the outside camera saw black through it
    (main s 16718, l 3.35 to 4.9). This plate spans it, in the other track's frame, where ours lies `away` to its left."""
    away = float(tl.other_track_left(s_main))
    reach = tl.BOX_LEFT + tl.COVER_WALL_M
    assert not tl.CUT_ON_RIGHT and away - 2 * reach > 0.1, f"no gap between the two faces at s {s:.1f} ({away:.2f} m apart)"
    l0, l1 = reach - 0.05, away - reach + 0.05  # laps both faces
    bottom, top = tl.FLOOR - 0.8, tl.BOX_TOP + 0.5  # as the box's own outline (tunnel_layout.outline)
    return tl.plate(kit, track, s, [[(l0, bottom), (l0, top), (l1, top), (l1, bottom)]], material)


# Outside the Oakland portal the ground model leaves the portal opening clear, and on our right a
# strip about 10 m long stood open between our bed and the ground (a raycast down at s
# 17757 to 17767 found nothing 3 to 4.5 m to the right). An apron at the ground's height fills it:
# (metres left of our track: from, to; metres under our rail; metres past the portal).
APRON = (-8.0, -1.9, 0.8, 14.0)


def apron(kit: tg.Kit, track: tc.Track, s0: float) -> bpy.types.Object:
    """A flat concrete strip on our right, from the portal out along the track (APRON)."""
    l0, l1, down, length = APRON
    s = np.arange(s0, s0 + length + 0.01, 1.0)
    verts, faces, uvs = [], [], []
    for i, x in enumerate(s):
        _, left, _ = track.frame(float(x))
        p = track.pos(float(x)) - np.array([0.0, 0.0, down])
        verts += [tuple(p + l0 * left), tuple(p + l1 * left)]
        uvs += [(0.0, x / 4.0), ((l1 - l0) / 4.0, x / 4.0)]
        if i:
            faces.append((2 * i - 2, 2 * i, 2 * i + 1, 2 * i - 1))
    mesh = bpy.data.meshes.new("apron")
    mesh.from_pydata(verts, [], faces)
    uv = mesh.uv_layers.new(name="UVMap")
    for poly in mesh.polygons:
        for li in poly.loop_indices:
            uv.data[li].uv = uvs[mesh.loops[li].vertex_index]
    mesh.materials.append(kit.materials["portal"])
    mesh.update()
    return tg.link(bpy.data.objects.new("apron", mesh))


def ring_frame(kit: tg.Kit) -> bpy.types.Mesh:
    """[FILM] The ring frame at the mouth of each ventilation structure (the excerpt shows a broad
    dark ring with brackets around it at the Oakland one): a flat annulus 0.4 m wide."""
    import bmesh
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=False, segments=48, radius1=TUBE_R + 0.05, radius2=TUBE_R - 0.35, depth=0.0)
    for v in bm.verts:  # the annulus (x, y) becomes (left, up) about the bore centre
        v.co = (0.0, TUBE_LEFT + v.co.x, TUBE_UP + v.co.y)
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.calc_center_median().z < TUBE_FLOOR], context="FACES")
    return tp.finish_part(kit, bm, "tube_ring_frame", [kit.materials["steel_dark"]])


# ------------------------------------------------------------ checks and export

def self_check(track: tc.Track, chunks: list[bpy.types.Object]) -> int:
    tris = sum(sum(len(p.vertices) - 2 for p in c.data.polygons) for c in chunks)
    worst = 0.0
    for c in chunks[:: max(1, len(chunks) // 10)]:
        co = tg.mesh_co(c.data) + np.array(c.location)
        s = np.clip(c["s0"] + np.arange(0, c["s1"] - c["s0"], 2.0), track.s[0], track.s[-1])
        near = np.linalg.norm(co[::31, None, :] - (track.pos(s) + np.array([0, 0, TUBE_UP]))[None], axis=2).min(1)
        worst = max(worst, float(near.max()))
    limit = max(9.0, float(np.max(tc.other_track_left(track.s))) + tc.BOX_LEFT + 1.0)  # the other track's box beside ours
    assert worst < limit, f"something is {worst:.1f} m from the track axis (limit {limit:.1f} m)"
    assert chunks[0]["s0"] == S_FROM, "the stretch must start where tunnel.glb ends"
    tc.log(f"{len(chunks)} chunks, {tris:,} triangles, farthest vertex {worst:.2f} m from the bore axis")
    return tris


def export(track: tc.Track, chunks: list[bpy.types.Object], prefix: str = "transbay_tube") -> None:
    """The SF tunnels' export (build_tunnels.export_for_sim): files of about PIECE_M with s0 and s1."""
    for old in OLD_FILES:
        old.unlink(missing_ok=True)
    pieces = list(np.arange(S_FROM + PIECE_M, max(c["s1"] for c in chunks), PIECE_M))
    bt.export_for_sim(track, chunks, prefix=prefix, stops=pieces)


def one_box_at_the_portal(rows: list[dict], end: float) -> list[dict]:
    """The Oakland box cut in two where the other track comes too near ours for a wall between them
    (TWIN_FROM_M and the car's swing): from there to the portal one wide box holds both tracks, as the
    I-80 underpass at Richmond does (build_red_tunnels.WIDE_UNDERPASSES). The tracks ease from 8.0 m
    apart at the ventilation structure to West Oakland's 4.3 m (pipeline/build_reverse_lines.py), and the
    shared wall, its decals and conduits stood in the other track's trains from s 17600 on.
    ASSUMED: no drawing of the box's end was found, and 4.3 m leaves 1 m between two cars, so no wall fits.
    Since the lidar put the other track 5.4 m out at the portal a wall would fit again, but with
    nothing to show one, the wide box keeps its old start, WIDE_FROM_S."""
    out = []
    for r in rows:
        s = np.arange(r["s0"], r["s1"], 1.0)
        near = s[tc.other_track_left(s) < tunnel_clearance.TWIN_FROM_M + PORTAL_SWING_M]
        if r["kit"] != "box" or abs(r["s1"] - end) > 1.0:
            out.append(r)
            continue
        cut = min(float(near[0]) if len(near) else WIDE_FROM_S, WIDE_FROM_S)
        out += [{**r, "s1": cut}, {**r, "s0": cut, "kit": "wide"}]
    return out


def other_bore(main: tc.Track, rows: list[dict]) -> tuple[tc.Track, list[dict], callable, callable]:
    """The other track's bore (the one the Yellow line toward Balboa Park drives, 26 ft 4 in to the
    left in the tube [NTSB]): its track on its own arclength, our sections carried onto it, its
    arclength -> ours, and its gallery doors. Behind the ventilation structure the box is left
    out: our box builds the other track's beside it (TWIN_BOX in main), then holds both."""
    line = tc.Track.load(OTHER_LINE)
    pts = np.array(line.data["points"])
    to_own = lambda x: np.interp(-np.asarray(x, float), -pts[:, 4], pts[:, 0])  # noqa: E731  s_main falls along own s
    out = []
    for r in rows:
        if r["kit"] not in ("box", "wide"):
            o0, o1 = sorted(float(v) for v in to_own([r["s0"], r["s1"]]))
            out.append({**r, "s0": o0, "s1": o1, "landmarks": False, "source": f"other track beside {r['source']}"})
    out.sort(key=lambda r: r["s0"])
    every = door_positions(main, S_FROM, main.s[-1])  # the same doors, on the gallery's other side
    doors_at = lambda a, b: sorted(float(d) for d in to_own(every) if a <= d <= b)  # noqa: E731
    return line, out, (lambda q: np.interp(q, pts[:, 0], pts[:, 4])), doors_at


def shots(track: tc.Track, rows: list[dict]) -> list[tuple[str, float]]:
    """Cab views: the approach bore, each ventilation structure, the tube near both ends and in
    the middle, the Oakland box and any --shots."""
    out = []
    for row in rows:
        mid = (row["s0"] + row["s1"]) / 2
        label = "vent" if row["vent"] is not None else row["kit"]
        out += [(f"{label}_start", row["s0"] + 15)] if row["s1"] - row["s0"] > 60 else []
        out.append((label, mid))
    extra = tc.arg("--shots")
    return out + ([(f"at{v}", float(v)) for v in extra.split(",")] if extra else [])


def without_segs(rows: list[dict]) -> list[dict]:
    """The rows as written to sections_used*.json: the light segment plan is arrays, left out."""
    return [{k: v for k, v in r.items() if k != "segs"} for r in rows]


def main() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    register_tube_kit()
    track = tc.Track.load(CENTERLINE)
    rows = stretch_sections(track)
    tc.set_other_track(track, OTHER_LINE)
    rows = one_box_at_the_portal(rows, max(r["s1"] for r in rows))
    tl.TWIN_BOX = [(r["s0"], r["s1"]) for r in rows if r["kit"] == "box"]
    for row in rows:
        tc.log(f"{row['kit']:5s} {row['s0']:8.1f} {row['s1']:8.1f} {'vent' if row['vent'] is not None else ''} {row['source']}")
    kit = tg.Kit()
    tm.base_materials(kit)
    kit.materials["fins"] = tm.flat_material("placeholder_fins", (0.4, 0.4, 0.4), 0.6)
    tp.make_parts(kit)
    tube = tube_parts(kit)
    kit.parts["bulkhead_tube"] = ring_frame(kit)
    kinds = sorted({r["kit"] for r in rows} | {"box"})
    tex, kit_dir = {}, tm.TEX_DIR
    for kind in kinds:
        tm.TEX_DIR = WORK / "tex" if kind == "tube" else kit_dir  # the tube's own bake; the SF kit's cache for the rest
        with parts_for(kit, kind, tube):
            tex.update(tm.kit_textures(kit, [kind]))
        kit.skins[kind] = tm.skin_materials(kit, kind, tex)
    tm.TEX_DIR = kit_dir
    box = tex["box"]["skin"]
    kit.materials["portal"] = tm.sim_material("tunnel_portal", box["baseao"][0], box["normal"], box["orm"], box["emitflat"][0], double_sided=True)
    kit.materials["headwall"] = tm.headwall_material()
    kit.materials["decals"] = td.decal_material()
    if "steel" in kinds:
        fins = tex["steel"]["fins"]
        kit.parts["fin"].materials[0] = tm.sim_material("tunnel_steel_fins", fins["baseao"][0], fins["normal"], fins["orm"], fins["emitao"][0], double_sided=True)
    if tc.arg("--track") == "other":
        line, other_rows, s_main, doors_at = other_bore(track, rows)
        chunks = build(kit, line, other_rows, tube, doors_at, s_main)
        tg.discard(*kit.profiles.values())
        bt.clear_check(chunks, line, track, tunnel_clearance.bored_spans(rows))
        export(line, chunks, "transbay_tube_other")
        (WORK / "sections_used_other.json").write_text(json.dumps(without_segs(other_rows), indent=1, default=float))
        tc.log("done")
        return
    chunks = build(kit, track, rows, tube, lambda a, b: door_positions(track, a, b))
    s_portal = max(r["s1"] for r in rows)
    k = next(i for i, c in enumerate(chunks) if c["s0"] <= s_portal <= c["s1"])
    s0, s1, name = chunks[k]["s0"], chunks[k]["s1"], chunks[k].name
    chunks[k] = tl.join([chunks[k], apron(kit, track, s_portal)], name)
    chunks[k]["s0"], chunks[k]["s1"] = s0, s1
    tg.discard(*kit.profiles.values())
    self_check(track, chunks)
    bt.clear_check(chunks, track, tc.Track.load(OTHER_LINE), [])  # both tracks' train envelopes (no bore spans: the other bore has its own build)
    export(track, chunks)
    (WORK / "sections_used.json").write_text(json.dumps(without_segs(rows), indent=1, default=float))
    if "--no-render" not in tc.ARGS:
        ts.render_shots(track, shots(track, rows))
    tc.log("done")


if __name__ == "__main__":
    main()
