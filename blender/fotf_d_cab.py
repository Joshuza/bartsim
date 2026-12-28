"""The D car's operator cab, seen from the operator's seat.

Imported by blender/build_fotf_car.py; nothing here runs on its own. build_cab() adds, under
the car's "cab_interior" empty:
  cab_body          the whole cab as one mesh: lining, walls, ceiling, floor, back wall and
                    door, window frames, console, seat. Colours and small pictures come from
                    the atlas data/train/tex/cab.png (fotf_d_cab_parts.py); its light is baked
                    in Cycles (on the CPU) into a lightmap (UV 2) carried as emission, so the
                    cab reads in a dark tunnel, as the saloon does.
  cab_display_main, cab_display_side
                    the two screens, flat quads with 0..1 UVs (u to the viewer's right, v
                    up); the simulator draws the live picture on them (sim/src/cabDisplays.js)
  sun_visor         the smoked flip-down visor over the operator's windshield (see-through)
  cab_wiper         the operator's wiper, outside the glass. The simulator hides the car's
                    exterior in the cab view, and with it the exterior's own wiper, so the cab
                    carries a copy; sim/src/car.js hides this copy in the outside view.
The glass belongs to the exterior. The console and seat are in fotf_d_cab_console.py.

Where the layout comes from (photos in data/car_images/, credits in docs/car-sources.csv)
  [PHOTO] fotf/flickr_30323745672 (Nick Doty, CC BY 2.0, 16 October 2016): the
          production console through the windshield: two screens side by side in a
          housing angled up at the operator ("VATC" speed screen left, "OPERATING"
          right); a brushed steel plate in an L on a light grey desk with a black keypad
          block, lit round buttons, the red emergency stop, steel-ringed buttons, and on the
          wider right part the master controller in a lit green slot ("MANUAL CONTROL"), a
          rotary switch and more buttons.
  [PHOTO] fotf/commons_63270451 and fotf/flickr_14183787532 (Eric Fischer, CC BY 2.0,
          the full-scale mockup, April 2014): a light grey cab, the desk's dark edge band,
          the speaker grilles in the cabinet front, a flip-down visor over the windshield, a
          yellow card holder on the corner post, a high-backed seat on a pedestal. Where the cars
          in service differ (no card holder, no grab rail, a teal seat) they win.
  [VIDEO] reference only: BART, YouTube OBm9mtqV8xE, 2025, at 46 s: the best view of a cab in
          service. Colours, handset, telephone, sign, corner panel, blind rail, breaker wall.
  [PHOTO] reference only: SF Chronicle, 18 March 2019
          (files ref_only_sfchronicle_2019-03-18_beardsley_*): the desk from close by and, in
          hdnux17095128, the side window and the breaker wall.
  [VIDEO] reference only, not openly licensed (YouTube "Bart Fleet Of The Future Cab Ride",
          BayAreaRails2008, car 3236, May 2024): the operator sits on the right; between the
          console and the centre door a full-height wall faces the operator, carrying a
          coiled-cord handset on a hook, a "no personal electronic devices" sign, a telephone and
          a red handle; the centre door is light grey with a tall narrow window; on the car's left
          a waist-high light grey cabinet under the other windshield.
  [PUB]   BART podcast, 16 January 2019 (bart.gov/node/31871), an operator: "Every piece of
          information we need is right there, right in front of us on two large screens."
          SF Chronicle, 18 March 2019 ("Knowing how to push BART's buttons is key to a train
          operator's job"): the operator opens the cab window to look along the train and
          pushes "the blue button" to close the doors; "several dozen blue circuit-breaker
          switches". KQED, 12 September 2019: the cab end door is locked.
  [PHOTO] wiper: one, on the operator's pane, a twin-bar arm and an upright blade (fotf_d_nose.add_wiper).
  ASSUMPTION (no source found, searched 2026-12-04): all sizes not named above (desk height,
          housing rake, seat), the door controls on the car's left, the ceiling fittings, the back
          wall's locker and fire extinguisher.
  The window openings are the exterior glass outlines from fotf_d_nose.py, cut through a
  lining that follows the same nose surface, so from inside they match the photos.

Blender frame: x = the car's left, y = toward the rear, z = up, origin under the nose face.
"""
from __future__ import annotations

import math
from contextlib import nullcontext
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

import fotf_d_cab_desk as D
from fotf_d_cab_console import add_labels, build_console
from cab_moving import Movers
from fotf_d_cab_parts import (CAB_BACK, CAB_CEILING, CAB_HALF, DESK_TOP, EYE, GLOSS, GLOW, LINING, LINING_BACK, LINING_THICK, LIT,
                              METAL, SLOTS, BREAKERS, add_materials, box, coil, cyl, decal, lathe, lining_y, nose_grid_solid, nose_ring,
                              painter, placed, plan_slab, steel_plate, swatch_uv, weather_walls)
from fotf_d_nose import (CAB_DOOR_WINDOW as DOOR_WINDOW, CAB_WINDOW, DOOR_GLASS, END_DOOR_HALF, END_DOOR_TOP, FRIT, RAKE_Z0, WINDSHIELD, add_wiper,
                         glazing_cutters, nose_depth)
from fotf_layout import FLOOR_Z
from fotf_parts import (PHOTOS, WORK, Car, aim, boolean_cut, inset, log, mirror_x, prism, read_image, rect, render,
                        resize, rounded, write_image)
from fotf_saloon_parts import Painter, rounded_rect, smooth_path
from station_kit import bake_pass, compose_lightmap, lightmap_uv, read_exr

__all__ = ["CAB_BACK", "EYE", "build_cab", "render_cab_shots"]  # build_fotf_car.py reads CAB_BACK and EYE from here

VESTIBULE_X, VESTIBULE_BACK = 0.50, 0.70  # the walls beside the centre door: their face, how far back
LIGHTMAP_PX, BAKE_SAMPLES = 768, 64  # 768: keeps the D car under 4.5 MB; texels go mostly near the eye
LIGHT_TARGET = 0.5  # baked light on the brighter surfaces (90th percentile), times their colour: a dim cab
VISOR_DROP = 0.18  # the visor's depth from its hinge (an assumption): folded up it ends short of the console lamp
VISOR_FOLD_DEG = 96  # folded up: 90 is level, pointing back into the cab
LAMP_AT = (EYE[0], 0.60, CAB_CEILING - 0.01)  # the console lamp, as the simulator's LOOK.cabLightAt


# ---------------------------------------------------------------- shell

def build_lining(car: Car) -> bpy.types.Object:
    """Lining behind the whole cab end and the two side walls, with the window openings cut
    through by the exterior's own window solids, all one light grey."""
    pt = painter()
    nose_grid_solid(pt, -CAB_HALF, CAB_HALF, FLOOR_Z, CAB_CEILING, LINING, LINING_THICK, LIT, "wall")
    # Side walls: their front edge follows the nose at their outer face, where it is deepest.
    front = [(float(nose_depth(CAB_HALF + 0.03, z)) + LINING, float(z)) for z in np.linspace(CAB_CEILING, FLOOR_Z, 13)]
    outline = front + [(CAB_BACK, FLOOR_Z), (CAB_BACK, CAB_CEILING)]
    for lo in (CAB_HALF, -CAB_HALF - 0.03):
        prism(pt.bm, outline, "YZ", lo, lo + 0.03, LIT)
    for v in pt.bm.verts:  # the body leans in towards the roof: so does the wall's outer face, which nobody sees
        if abs(v.co.x) > CAB_HALF + 0.02 and v.co.z > CAB_CEILING - 0.01:
            v.co.x = math.copysign(CAB_HALF + 0.004, v.co.x)
    lining = car.add("cab_lining", pt.bm, SLOTS, car.cab)
    cutters = glazing_cutters(car)
    boolean_cut(lining, cutters)
    bpy.data.objects.remove(cutters, do_unlink=True)
    lining.data.uv_layers[0].data.foreach_set("uv", list(swatch_uv("wall")) * len(lining.data.loops))
    lining.data.polygons.foreach_set("material_index", [LIT] * len(lining.data.polygons))
    return lining


def wall_ring(pt: Painter, side: int, outer: list, inner: list, depth: float, swatch: str, mat: int = GLOSS,
              behind: float = 0.0, bevel: float = 0.0) -> None:
    """The band between two (y, z) outlines on a side wall, from `behind` the wall's inner face to
    `depth` out from there into the room, its edges rounded off by `bevel`."""
    start = pt.mark()
    bm = pt.bm
    x = side * (CAB_HALF + behind)
    a = [bm.verts.new((x, y, z)) for y, z in outer]
    b = [bm.verts.new((x, y, z)) for y, z in inner]
    edges = [bm.edges.new((r[i - 1], r[i])) for r in (a, b) for i in range(len(r))]
    faces = [f for f in bmesh.ops.triangle_fill(bm, use_beauty=True, edges=edges)["geom"] if isinstance(f, bmesh.types.BMFace)]
    geom = bmesh.ops.extrude_face_region(bm, geom=faces)["geom"]
    bmesh.ops.translate(bm, verts=[g for g in geom if isinstance(g, bmesh.types.BMVert)], vec=(-side * depth, 0, 0))
    bmesh.ops.recalc_face_normals(bm, faces=pt.new_faces(start))
    if bevel:
        front = x - side * depth
        rim = {e for f in pt.new_faces(start) for e in f.edges
               if all(abs(v.co.x - front) < 1e-5 for v in e.verts) and e.calc_face_angle(0) > 1.0}
        bmesh.ops.bevel(bm, geom=list(rim), offset=bevel, segments=2, affect="EDGES", profile=0.5, clamp_overlap=True)
    pt.paint(start, swatch, mat)


def build_side_window(pt: Painter, side: int) -> None:
    """A side window from inside. [PHOTO] SF Chronicle 2019, hdnux17095128, and [VIDEO] OBm9mtqV8xE: a raised rounded
    rim moulded in the wall panel, a black rubber frame, the sliding pane's own thinner frame a
    step behind it with a black latch on its front stile, and a finger pocket in the rim each side."""
    y0, y1, z0, z1 = CAB_WINDOW

    def around(d: float, r: float) -> list:
        return rounded(rect(y0 - d, y1 + d, z0 - d, z1 + d), r, 10)
    wall_ring(pt, side, around(0.066, 0.14), around(0.014, 0.10), 0.018, "wall", LIT, bevel=0.010)
    wall_ring(pt, side, around(0.018, 0.10), around(-0.030, 0.06), 0.012, "rubber")
    wall_ring(pt, side, around(-0.020, 0.07), around(-0.048, 0.04), 0.023, "bezel", behind=0.023)
    inner = side * (CAB_HALF - 0.012)
    lo, hi = sorted((inner, inner - side * 0.013))
    box(pt, (lo, y0 + 0.010, 2.20), (hi, y0 + 0.030, 2.335), GLOSS, "black", 0.004)
    box(pt, (lo, y0 + 0.028, 2.215), (hi, y0 + 0.040, 2.265), GLOSS, "black", 0.003)
    face = side * (CAB_HALF - 0.0183)
    for y in (y0 - 0.040, y1 + 0.040):
        corners = [(face, y + a, 2.268 + b) for a, b in rounded_rect(-0.010, 0.010, -0.070, 0.070, 0.009, 5)]
        start = pt.mark()
        pocket = pt.bm.faces.new([pt.bm.verts.new(c) for c in corners])
        pocket.normal_update()
        if pocket.normal.x * side > 0:
            pocket.normal_flip()
        pt.paint(start, "recess", LIT)


def build_window_frames(pt: Painter) -> None:
    """Black frames round every opening: they cover the reveal and stand in for the glass's
    black border, which belongs to the hidden exterior."""
    for side in (1, -1):
        outer = rounded(mirror_x(inset(WINDSHIELD, -0.03), side), 0.09, 10)
        inner = rounded(mirror_x(inset(WINDSHIELD, FRIT), side), 0.05, 10)
        nose_ring(pt, outer, inner, LINING - 0.001, LINING_THICK + 0.007, GLOSS, "rubber")
        build_side_window(pt, side)
    half, z0, z1 = DOOR_GLASS
    nose_ring(pt, rounded(rect(-half - 0.025, half + 0.025, z0 - 0.025, z1 + 0.025), 0.06, 10),
              rounded(rect(-half + FRIT, half - FRIT, z0 + 0.09, z1 - FRIT), 0.03, 10), LINING - 0.001,
              LINING_THICK + 0.007, GLOSS, "rubber")  # [VIDEO] a deeper black band at the bottom


def build_end_door(pt: Painter) -> None:
    """The inside of the centre (emergency) door: its seams on the lining, a push bar low down
    [VIDEO], a kick plate, and the walls each side of it that close off the console and the
    cabinet."""
    for x in (-END_DOOR_HALF, END_DOOR_HALF):
        nose_grid_solid(pt, x - 0.006, x + 0.006, FLOOR_Z, END_DOOR_TOP, LINING_BACK, 0.004, LIT, "steel_dark")
    nose_grid_solid(pt, -END_DOOR_HALF, END_DOOR_HALF, END_DOOR_TOP - 0.012, END_DOOR_TOP, LINING_BACK, 0.004, LIT, "steel_dark")
    nose_grid_solid(pt, -END_DOOR_HALF + 0.02, END_DOOR_HALF - 0.02, FLOOR_Z + 0.01, FLOOR_Z + 0.22, LINING_BACK, 0.003,
                    METAL, "metal")
    y = lining_y(0.0, 1.25)
    pt.tube([(-0.30, y, 1.25), (-0.30, y + 0.05, 1.25), (0.30, y + 0.05, 1.25), (0.30, y, 1.25)], 0.012, METAL, "metal",
            16, bend=0.03, steps=8)

    for side, back in ((-1, VESTIBULE_BACK), (1, 0.66)):
        lat = side * VESTIBULE_X
        front = [(lining_y(lat, z), z) for z in np.linspace(CAB_CEILING, FLOOR_Z, 9)]
        lo, hi = sorted((lat, lat - side * 0.04))
        pt.moulding(front + [(back, FLOOR_Z), (back, CAB_CEILING)], "YZ", lo, hi, LIT, "wall", 0.01, 2)


SIGN_AT = (-VESTIBULE_X - 0.0013, 0.395, 2.155)  # the middle of the no-phones sign
HANDSET_FACE = (-VESTIBULE_X - 0.050, 0.300, 2.498)  # and of the handset's keypad and display


def wall_screw(pt: Painter, x: float, y: float, z: float) -> None:
    """A steel screw head on a side wall or the wall beside the centre door."""
    cyl(pt, (x, y, z), 0.0048, 0.003, "X", METAL, "metal")


def build_handset_wall(pt: Painter) -> None:
    """[VIDEO] BART, YouTube OBm9mtqV8xE, 2025, at 46 s: on the wall left of the console, from the
    top, the radio handset on a plate of its own with its coiled cord hanging in a loop, the
    no-phones sign, the telephone and a steel plate; nearer the operator a joint between two wall
    panels and a red pull handle. Heights are by eye from that frame. The sign stands a hand
    nearer the operator than there, so the cord leaves it readable."""
    face = -VESTIBULE_X - 0.0005
    box(pt, (face - 0.004, 0.235, 2.28), (face, 0.375, 2.66), LIT, "console", 0.002)
    for y in (0.250, 0.360):
        for z in (2.295, 2.645):
            wall_screw(pt, face - 0.005, y, z)
    decal(pt, SIGN_AT, (0, -1, 0), (0, 0, 1), 0.104, 0.223, LIT, "sign")
    build_handset(pt, face)
    build_telephone(pt, face)
    box(pt, (face - 0.0012, 0.463, FLOOR_Z), (face, 0.466, CAB_CEILING), LIT, "steel_dark", 0.0)  # the joint
    for z in np.arange(2.10, CAB_CEILING, 0.27):
        wall_screw(pt, face - 0.001, 0.482, float(z))
    box(pt, (face - 0.005, 0.535, 2.285), (face, 0.563, 2.365), GLOSS, "red", 0.002)  # the red handle on its plate
    pt.tube([(face - 0.004, 0.549, 2.297), (face - 0.020, 0.549, 2.303), (face - 0.020, 0.549, 2.347), (face - 0.004, 0.549, 2.353)],
            0.0045, GLOSS, "red", 14, bend=0.012, steps=8)
    box(pt, (face - 0.004, 0.618, 1.98), (face, 0.680, 2.08), LIT, "console", 0.003)  # [VIDEO] 2017: a finger pull let into the wall
    box(pt, (face - 0.005, 0.628, 2.00), (face - 0.003, 0.670, 2.05), LIT, "recess", 0.0)


def build_handset(pt: Painter, face: float) -> None:
    """The radio handset and its cord, which leaves the plate beside it, hangs in a thick coil,
    turns and comes back up to the handset."""
    body, y, z = face - 0.034, 0.300, 2.50
    box(pt, (face - 0.030, y - 0.016, z + 0.03), (face - 0.002, y + 0.016, z + 0.07), GLOSS, "black", 0.004)  # the clip
    with placed(pt, Matrix.Translation((body, y, z))):
        pt.moulding([(-0.030, -0.095), (0.030, -0.095), (0.034, 0.02), (0.033, 0.085), (0.024, 0.105), (-0.024, 0.105), (-0.033, 0.085),
                     (-0.034, 0.02)], "YZ", -0.015, 0.015, GLOSS, "black", 0.007)
        cyl(pt, (0.0, 0.0, -0.101), 0.009, 0.016, "Z", GLOSS, "black")  # where the cord leaves
    decal(pt, HANDSET_FACE, (0, -1, 0), (0, 0, 1), 0.052, 0.170, GLOSS, "handset")
    left, right, top, foot = 0.348, 0.300, 2.295, 2.065
    cord = coil(pt, smooth_path([(body, left, top), (body, left, foot), (body, right, foot), (body, right, foot + 0.10)], 0.024, False, 8),
                0.0110, 0.0045, 32)
    cyl(pt, (face - 0.003, left, 2.335), 0.009, 0.006, "X", GLOSS, "black")  # the gland on the plate
    pt.tube([(face - 0.004, left, 2.335), (face - 0.022, left, 2.335), tuple(cord[0])], 0.0036, GLOSS, "black", 8, bend=0.012, steps=6)
    pt.tube([tuple(cord[-1]), (body, right, foot + 0.125), (body, y, z - 0.105)], 0.0036, GLOSS, "black", 8, bend=0.012, steps=6)


def build_telephone(pt: Painter, face: float) -> None:
    """[VIDEO] OBm9mtqV8xE (2025, the cradle empty, the operator holding the receiver), kobqYB80ii0 (2017) and
    82G814cy1-s (2024): under the sign, by the screens, a black receiver hangs upright on a black
    cradle, with a steel plate under it and its coiled cord falling past the desk's end."""
    y, z = 0.550, 2.000
    box(pt, (face - 0.005, y - 0.037, z - 0.045), (face, y + 0.037, z + 0.075), GLOSS, "bezel", 0.003)
    for sy in (-1, 1):
        wall_screw(pt, face - 0.006, y + sy * 0.029, z + 0.067)
    box(pt, (face - 0.028, y - 0.021, z + 0.012), (face - 0.004, y + 0.021, z + 0.056), GLOSS, "plastic", 0.007)
    box(pt, (face - 0.025, y - 0.021, z - 0.039), (face - 0.004, y + 0.021, z - 0.023), GLOSS, "plastic", 0.005)
    side_view = [(0.027, 0.095), (0.050, 0.098), (0.065, 0.076), (0.069, 0.0), (0.065, -0.076), (0.050, -0.098), (0.027, -0.095), (0.025, -0.056),
                 (0.045, -0.044), (0.050, 0.0), (0.045, 0.044), (0.025, 0.056)]
    pt.moulding([(face - out, z + up) for out, up in side_view], "XZ", y - 0.019, y + 0.019, GLOSS, "plastic", 0.007)
    steel_plate(pt, (face - 0.003, y - 0.040, 1.768), (face, y + 0.040, 1.945))
    box(pt, (face - 0.005, y - 0.012, 1.835), (face - 0.002, y + 0.014, 1.875), GLOSS, "black", 0.001)
    for sy in (-1, 1):
        for at in (1.780, 1.932):
            wall_screw(pt, face - 0.004, y + sy * 0.031, at)
    x = face - 0.046
    line = smooth_path([(x, y, z - 0.103), (x, y + 0.015, 1.85), (x, 0.632, 1.75), (x, 0.640, 1.56)], 0.06, False, 8)
    cord = coil(pt, line, 0.0085, 0.0042, 20)
    pt.tube([tuple(cord[-1]), (x, 0.635, 1.52), (x, 0.570, 1.47)], 0.0036, GLOSS, "black", 8, bend=0.03, steps=6)


def build_wall_joints(pt: Painter) -> None:
    """[VIDEO] the same frame: the side walls are panels, with a joint before the window and steel
    screws along it."""
    for side in (1, -1):
        x = side * CAB_HALF
        lo, hi = sorted((x, x - side * 0.0012))
        y = CAB_WINDOW[0] - 0.080
        box(pt, (lo, y - 0.0015, 1.2), (hi, y + 0.0015, CAB_CEILING - 0.07), LIT, "steel_dark", 0.0)
        if side > 0:
            for z in (1.98, 2.25, 2.52, 2.79):
                wall_screw(pt, x - side * 0.001, y - 0.025, z)


def glass_edge(z: float) -> float:
    """How far from the middle the windshield's outer edge is at height z."""
    (x0, z0), (x1, z1) = WINDSHIELD[-3], WINDSHIELD[-2]
    return float(np.interp(z, (z0, z1), (x0, x1)))


def corner_line(z: float, lift: float = 0.0) -> list[Vector]:
    """The corner panel's plan at height z: from the windshield's rubber back across a wide facet to
    a crease, out again along a narrow rib, then along the wall to the joint before the side window.
    It leans: low down it must clear the second screen's frame. `lift` is off its face."""
    x, y = -glass_edge(z) - 0.004, lining_y(-glass_edge(z) - 0.004, z)
    up = min(max((z - 2.06) / 0.86, 0.0), 1.0)
    return [Vector((x, y + 0.002 + lift, z)), Vector((x - 0.010, y + 0.024 + lift, z)),
            Vector((-1.411 + 0.030 * up + lift, 0.375 + 0.060 * up + lift, z)),
            Vector((-1.388 + 0.040 * up + lift, 0.545 - 0.010 * up, z)),
            Vector((-CAB_HALF + 0.0005 + lift, CAB_WINDOW[0] - 0.082, z))]


def corner_band(pt: Painter, heights: list[float], lift: float, swatch: str) -> None:
    start = pt.mark()
    rows = [[pt.bm.verts.new(p) for p in corner_line(z, lift)] for z in heights]
    for a, b in zip(rows[:-1], rows[1:]):
        for k in range(len(a) - 1):
            face = pt.bm.faces.new((a[k], a[k + 1], b[k + 1], b[k]))
            face.normal_update()
            if face.normal.dot(Vector(EYE) - face.calc_center_median()) < 0:
                face.normal_flip()
    pt.paint(start, swatch, LIT)


def build_corner(pt: Painter) -> None:
    """The corner between the windshield and the side window. [VIDEO] BART, OBm9mtqV8xE (2025), 46 s,
    and [PHOTO] SF Chronicle 2019, hdnux17095128: a moulded panel with a crease and a rib, a joint
    across it high up with screws above, a small steel clip for papers low down, and beside the
    glass the blind's pale guide rail hanging from a black bracket. (The grab rail and the yellow
    card that stood here came from the 2014 mockup; no photo of a car in service has them.)"""
    corner_band(pt, [1.70, RAKE_Z0, 2.06, 2.52, CAB_CEILING], 0.0, "wall")
    corner_band(pt, [2.5185, 2.5215], 0.0012, "steel_dark")
    line = corner_line(2.555)
    for a, b, t in ((1, 2, 0.30), (2, 3, 0.35), (3, 4, 0.60)):
        p = line[a].lerp(line[b], t)
        wall_screw(pt, p.x, p.y, p.z)
    a, b = corner_line(1.98)[3:]
    with placed(pt, Matrix.Translation(a.lerp(b, 0.16)) @ Matrix.Rotation(math.atan2(b.y - a.y, b.x - a.x) - math.pi / 2, 4, "Z")):
        steel_plate(pt, (-0.002, -0.034, -0.036), (0.003, 0.034, 0.036))  # the paper clip: a plate and two bent tabs
        for sy in (-1, 1):
            box(pt, (0.003, sy * 0.023 - 0.011, -0.030), (0.007, sy * 0.023 + 0.011, 0.012), METAL, "steel_dark", 0.001)
    rail = []
    for z in (2.17, 2.78):
        x = -glass_edge(z) - 0.012
        y = lining_y(x, z) + 0.020
        rail.append([Vector((x + dx, y + dy, z)) for dx, dy in ((-0.020, 0.0), (0.020, 0.0), (0.020, 0.030), (-0.020, 0.030))])
    pt.loft(rail, LIT, "housing")  # a little darker than the wall, or daylight swallows it
    cyl(pt, (rail[0][0].x + 0.020, rail[0][2].y + 0.001, 2.19), 0.005, 0.003, "Y", METAL, "metal")
    x, y = rail[1][0].x + 0.020, rail[1][0].y
    box(pt, (x - 0.030, y - 0.004, 2.600), (x + 0.024, y + 0.046, 2.745), GLOSS, "blind", 0.006)
    cyl(pt, (x - 0.003, y + 0.052, 2.645), 0.013, 0.018, "Y", GLOSS, "black")


BREAKER_WALL = 1.885  # y of its raised face: a hand behind the side window's rim, as on the photo
BREAKER_ROWS = (2.70, 2.51, 2.32, 2.13, 1.94)  # heights of the rows' middles


def build_breaker_wall(car: Car, pt: Painter, movers: Movers) -> None:
    """[PHOTO] SF Chronicle, 18 March 2019, hdnux17095128, and [VIDEO] OBm9mtqV8xE: behind the
    operator's right shoulder a full-height cabinet faces forward: five rows of blue breakers with black levers, each
    over a steel strip of names, and beside the window a column of switches and buttons."""
    y, x0, x1, mid = BREAKER_WALL, -CAB_HALF, -0.50, (-1.195, -0.56)
    box(pt, (x0, y + 0.022, FLOOR_Z), (x1, CAB_BACK + 0.01, CAB_CEILING), LIT, "wall", 0.0)
    top, low = BREAKER_ROWS[0] + 0.05, BREAKER_ROWS[-1] - 0.14
    for lo, hi in (((mid[0], top), (x1, CAB_CEILING)), ((x0, FLOOR_Z), (x1, low - 0.003)), ((x0, low), (mid[0], CAB_CEILING)), ((mid[1], low), (x1, top))):
        box(pt, (lo[0], y, lo[1]), (hi[0], y + 0.025, hi[1]), LIT, "wall", 0.002 if hi[1] < low else 0.0)
    centre, width = sum(mid) / 2, mid[1] - mid[0]
    for z in BREAKER_ROWS:
        decal(pt, (centre, y + 0.0215, z), (1, 0, 0), (0, 0, 1), width, 0.10, LIT, "breaker_row")
        box(pt, (mid[0], y, z - 0.140), (mid[1], y + 0.025, z - 0.050), LIT, "wall", 0.002)
        decal(pt, (centre, y - 0.0008, z - 0.092), (1, 0, 0), (0, 0, 1), width - 0.01, 0.062, METAL, "breaker_label")
        for k in range(BREAKERS):  # each lever: a small wedge standing out of the row
            x, w = mid[0] + width * (k + 0.5) / BREAKERS - 0.0012, 0.0062
            ring = [(x - w, y + 0.0212, z + 0.013), (x + w, y + 0.0212, z + 0.013), (x + w, y + 0.0212, z - 0.013), (x - w, y + 0.0212, z - 0.013)]
            tip = [(x - w, y + 0.003, z + 0.011), (x + w, y + 0.003, z + 0.011), (x + w, y + 0.003, z + 0.001), (x - w, y + 0.003, z + 0.001)]
            a, b = [[pt.bm.verts.new(p) for p in r] for r in (ring, tip)]
            mark = pt.mark()
            for f in [(b[0], b[1], b[2], b[3])] + [(a[i], a[(i + 1) % 4], b[(i + 1) % 4], b[i]) for i in range(4)]:
                pt.bm.faces.new(f)
            faces = pt.new_faces(mark)
            bmesh.ops.recalc_face_normals(pt.bm, faces=faces)
            if next(f for f in faces if all(v in b for v in f.verts)).normal.y > 0:
                bmesh.ops.reverse_faces(pt.bm, faces=faces)
            pt.paint(mark, "black", GLOSS)
    build_wall_buttons(car, pt, y, movers)
    for x in (-1.10, -0.80):  # the lower doors: joints and a lock each
        box(pt, (x - 0.0015, y - 0.001, FLOOR_Z + 0.05), (x + 0.0015, y + 0.001, low - 0.01), LIT, "steel_dark", 0.0)
        cyl(pt, (x + 0.05, y - 0.003, 1.62), 0.010, 0.008, "Y", METAL, "steel_bright")


def build_wall_buttons(car: Car, pt: Painter, y: float, movers: Movers) -> None:
    """The column beside the window. [PHOTO] SF Chronicle, 23 August 2022 (fotf_d_cab_desk.py says what it shows): four keyed bypass
    switches, the red rescue button, two for the auxiliaries, and inside a thin line the emergency mushroom, the door release, the
    horn, OPEN in its deep guard and the blue button that closes the doors ([PUB] SF Chronicle, 18 March 2019: "Push the blue button")."""
    def out(x: float, z: float) -> Matrix:  # a control's own frame: z out of the wall
        return Matrix.Translation((x, y, z)) @ Matrix.Rotation(math.radians(90), 4, "X")

    def line(x0: float, x1: float, z0: float, z1: float) -> None:
        box(pt, (x0, y - 0.0005, z0), (x1, y + 0.001, z1), LIT, "black", 0.0)
    x = D.COLUMN_RIGHT
    for z in D.SWITCHES.values():
        cyl(pt, (x, y - 0.008, z), 0.011, 0.018, "Y", METAL, "steel_bright")
        box(pt, (x - 0.007, y - 0.036, z - 0.018), (x + 0.007, y - 0.014, z + 0.018), GLOSS, "black", 0.004, 2)
        cyl(pt, (x, y - 0.004, z + 0.026), 0.0032, 0.010, "Y", METAL, "steel_bright")  # the stud its key's chain hangs from
        line(x + 0.0205, x + 0.0255, z + 0.0218, z + 0.0222)
    decal(pt, (x - 0.0115, y - 0.0007, D.SWITCHES["emergency_bypass"] - 0.0258), (1, 0, 0), (0, 0, 1), 0.0085, 0.0024, LIT, "marks")
    for name, cap, mat in (("rescue", "red", GLOSS), ("aux_on", "black", GLOSS), ("aux_off", "black", GLOSS), ("release", "orange", GLOSS), ("close", "breaker", GLOSS)):
        bx, z = D.BUTTONS[name]
        cyl(pt, (bx, y - 0.002, z), 0.015, 0.006, "Y", METAL, "steel_bright")
        moves = movers.moving("cab_door_close", out(bx, z), press=0.0025) if name == "close" else nullcontext()
        with moves:
            cyl(pt, (bx, y - 0.0055, z), 0.0108, 0.006 if name == "close" else 0.003, "Y", mat, cap)
    bx, z = D.BUTTONS["mushroom"]
    with placed(pt, out(bx, z)):
        lathe(pt, (0, 0, 0), [(0.0165, 0), (0.0165, 0.022)], GLOSS, "black")
        lathe(pt, (0, 0, 0.0215), [(0.0150, 0), (0.0195, 0.006), (0.0200, 0.020), (0.0175, 0.0245), (0.0090, 0.0265)], GLOSS, "red")
    decal(pt, (bx, y - 0.0007, z - 0.0260), (1, 0, 0), (0, 0, 1), 0.022, 0.006, LIT, "marks")
    bx, z = D.BUTTONS["horn"]
    box(pt, (bx - 0.017, y - 0.005, z - 0.017), (bx + 0.017, y + 0.001, z + 0.017), METAL, "steel_bright", 0.0015)
    box(pt, (bx - 0.012, y - 0.0058, z - 0.012), (bx + 0.012, y - 0.004, z + 0.012), GLOSS, "black", 0.0005)
    with placed(pt, out(*D.BUTTONS["open"])):
        lathe(pt, (0, 0, 0), [(0.0200, 0), (0.0200, 0.0250), (0.0186, 0.0250), (0.0180, 0.0040)], METAL, "steel_bright")
        lathe(pt, (0, 0, 0.0035), [(0.0110, 0), (0.0110, 0.0050), (0.0100, 0.0058)], GLOSS, "black")
    x0, x1, z0, z1, r, w = -1.3375, -1.226, 2.042, 2.308, 0.004, 0.0007  # the line round the lower group, open toward the breakers
    line(x0, x0 + w, z0 + r, z1 - r)
    for z, s in ((z0, 1), (z1, -1)):
        line(x0 + r, x1, min(z, z + s * w), max(z, z + s * w))
        arc = [[(x0 + r - q * math.cos(a), y - 0.0005, z + s * (r - q * math.sin(a))) for q in (r, r - w)] for a in np.linspace(0, math.pi / 2, 7)]
        mark = pt.mark()
        rows = [[pt.bm.verts.new(p) for p in pair] for pair in arc]
        for a, b in zip(rows, rows[1:]):
            pt.bm.faces.new((a[0], a[1], b[1], b[0]) if s < 0 else (a[1], a[0], b[0], b[1]))
        for f in pt.new_faces(mark):
            f.normal_update()
            assert f.normal.y < 0, "the line's corner faces the wall"
        pt.paint(mark, "black", LIT)
    strips = D.strip_words(-1.19, 0.625, tuple(row - 0.061 for row in BREAKER_ROWS))
    add_labels(car, "cab_labels_wall", {k: (w, x, -z, h) for k, (w, x, z, h) in {**D.WALL, **strips}.items()}, out(0, 0) @ Matrix.Translation((0, 0, 0.0024)))


def build_ceiling(pt: Painter) -> None:
    """Ceiling and floor; on the ceiling the console lamp, a light panel, air outlets and a
    speaker; a cove where it meets the side walls."""
    plan_slab(pt, -CAB_HALF, CAB_HALF, CAB_BACK, CAB_CEILING, CAB_CEILING + 0.03, LIT, "ceiling")
    plan_slab(pt, -CAB_HALF, CAB_HALF, CAB_BACK, FLOOR_Z - 0.03, FLOOR_Z, LIT, "floor")
    for side in (1, -1):
        pt.moulding([(side * CAB_HALF, CAB_CEILING), (side * CAB_HALF, CAB_CEILING - 0.07),
                     (side * (CAB_HALF - 0.07), CAB_CEILING)], "XZ", lining_y(side * CAB_HALF, CAB_CEILING), CAB_BACK,
                    LIT, "ceiling", 0.01, 2)
    x, y, z = LAMP_AT
    cyl(pt, (x, y, CAB_CEILING - 0.008), 0.065, 0.016, "Z", LIT, "console")
    cyl(pt, (x, y, CAB_CEILING - 0.017), 0.045, 0.004, "Z", GLOW, "lit_white")
    pt.moulding(rounded_rect(-0.40, 0.40, 1.25, 1.65, 0.05, 8), "XY", CAB_CEILING - 0.02, CAB_CEILING, LIT, "console", 0.006)
    pt.moulding(rounded_rect(-0.37, 0.37, 1.28, 1.62, 0.04, 8), "XY", CAB_CEILING - 0.024, CAB_CEILING - 0.02, LIT,
                "diffuser", 0.002, 1)
    for x in (-0.86, 0.86):
        decal(pt, (x, 1.55, CAB_CEILING - 0.0005), (-1, 0, 0), (0, 1, 0), 0.40, 0.10, LIT, "vent")
    decal(pt, (0.60, 0.95, CAB_CEILING - 0.0005), (-1, 0, 0), (0, 1, 0), 0.14, 0.14, LIT, "speaker")


def build_back_wall(pt: Painter) -> None:
    """The back wall with the door to the saloon: a light grey leaf with a rounded window,
    both as large as on the saloon's side (fotf_end_doors.py cab_door), a pull, hinges and a kick plate;
    a locker each side, a fire extinguisher on the car's left. The window is an opening through the leaf: its
    glass is cab_door_glass (fotf_d_nose.py), and the saloon behind it is drawn in the cab view."""
    b, h, door = CAB_BACK, CAB_HALF, 0.42
    for x0, x1 in ((-h, -door), (door, h)):
        box(pt, (x0, b, FLOOR_Z), (x1, b + 0.04, CAB_CEILING), LIT, "wall", 0.0)
    box(pt, (-door, b, 2.86), (door, b + 0.04, CAB_CEILING), LIT, "wall", 0.0)
    for x0, x1 in ((-door - 0.04, -door), (door, door + 0.04)):
        box(pt, (x0, b - 0.015, FLOOR_Z), (x1, b + 0.005, 2.90), LIT, "console", 0.005)
    box(pt, (-door - 0.04, b - 0.015, 2.86), (door + 0.04, b + 0.005, 2.90), LIT, "console", 0.005)
    rubber, window = rounded_rect(-0.36, 0.36, 1.83, 2.67, 0.15, 10), rounded_rect(*DOOR_WINDOW, 0.105, 10)
    pt.frame(rounded_rect(-0.40, 0.40, FLOOR_Z + 0.005, 2.855, 0.004, 10), rubber, "XZ", b + 0.005, b + 0.04, LIT, "console")
    pt.frame(rounded_rect(-0.46, 0.46, FLOOR_Z, 2.90, 0.004, 10), window, "XZ", b + 0.041, b + 0.045, LIT, "steel_dark")  # or daylight shows round the leaf
    pt.frame(rubber, window, "XZ", b - 0.002, b + 0.04, GLOSS, "rubber")
    box(pt, (-0.38, b, FLOOR_Z + 0.01), (0.38, b + 0.005, FLOOR_Z + 0.24), METAL, "metal", 0.002)
    box(pt, (-0.391, b - 0.04, 1.93), (-0.375, b - 0.026, 2.08), METAL, "metal", 0.005)
    for z in (1.94, 2.054):  # the pull's two feet
        box(pt, (-0.389, b - 0.03, z), (-0.377, b, z + 0.016), METAL, "metal", 0.002)
    for z in (1.25, 1.95, 2.65):
        box(pt, (0.395, b - 0.012, z), (0.415, b, z + 0.10), METAL, "metal", 0.003)
    for x0, x1 in ((0.58, 0.86),):  # a locker
        box(pt, (x0, b - 0.012, 1.10), (x1, b, 2.76), LIT, "wall", 0.004)
        hx = x0 + 0.05 if x0 > 0 else x1 - 0.05
        box(pt, (hx - 0.012, b - 0.022, 1.86), (hx + 0.012, b - 0.012, 2.00), METAL, "metal", 0.004)
    x, y = 1.10, b - 0.09  # fire extinguisher on its bracket
    box(pt, (x - 0.06, b - 0.012, 1.30), (x + 0.06, b, 1.42), METAL, "steel_dark", 0.004)
    cyl(pt, (x, y, 1.42), 0.075, 0.44, "Z", GLOSS, "extinguisher")
    cyl(pt, (x, y, 1.66), 0.04, 0.05, "Z", GLOSS, "extinguisher", r2=0.02)
    cyl(pt, (x, y, 1.70), 0.022, 0.05, "Z", METAL, "black")
    box(pt, (x - 0.008, y - 0.09, 1.68), (x + 0.008, y, 1.705), GLOSS, "black", 0.004)


def build_visor(car: Car, pt: Painter) -> None:
    """Housings over both windshields (on the car's left it also hides the back of the
    destination sign) and the smoked flip-down visor over the operator's pane, folded up
    against the ceiling. It comes from the 2014 mockup and no production visor is on record;
    folded down it hid the top third of the operator's view."""
    nose_grid_solid(pt, -1.235, -0.52, 2.75, 2.90, LINING_BACK, 0.07, LIT, "blind")  # dark slate [VIDEO] 2025
    nose_grid_solid(pt, 0.55, 1.20, 2.64, 2.90, LINING, 0.09, LIT, "housing")
    x0, x1 = -1.22, -0.56
    hinge = {x: lining_y(x, 2.79) + 0.072 for x in (x0, x1)}  # the housing's back follows the facet
    for x, inward in ((x1, -0.06), (x0, 0.06)):
        lo, hi = sorted((x, x + inward))
        box(pt, (lo, hinge[x] - 0.012, 2.776), (hi, hinge[x] + 0.012, 2.80), METAL, "metal", 0.004)
    # Turned up from hanging (0 degrees) past level, so it lies back toward the operator, out of sight.
    drop = Matrix.Rotation(math.radians(VISOR_FOLD_DEG), 3, "X") @ Vector((0, 0, -VISOR_DROP))
    top = [Vector((x, hinge[x], 2.785)) for x in (x0, x1)]
    bm = bmesh.new()
    face = bm.faces.new([bm.verts.new(tuple(v)) for v in (top[0] + drop, top[1] + drop, top[1], top[0])])
    face.normal_update()
    car.add("sun_visor", bm, ["cab_visor"], car.cab)


# ---------------------------------------------------------------- light and checks

def texel_share(c: Vector) -> float:
    """How finely the lightmap covers a face centred at c (1 is the most): less with distance from
    the eye, and by far the most for the sign, whose words are unreadable in the baked cab without it."""
    if (c - Vector(SIGN_AT)).length < 0.004:
        return 1.0
    if (c - Vector(HANDSET_FACE)).length < 0.004:
        return 0.2
    return 0.004 * max(0.06, min(1.0, (1.1 / max(0.3, (c - Vector(EYE)).length)) ** 2))


def light_thin_faces(body: bpy.types.Object) -> int:
    """Give each face narrower than a lightmap pixel the light of the larger face it rounds off. Such a face (a 3 mm bevel is
    0.2 pixel wide) can fall between the baked pixels and come out black, a hard-edged dark strip along the edge. Its corners
    move onto the edge it shares with that face. Three rounds cover a rounding of up to three strips. Returns the faces moved."""
    bm = bmesh.new()
    bm.from_mesh(body.data)
    uv = bm.loops.layers.uv["lightmap"]

    def width(face) -> float:
        corners = [loop[uv].uv * LIGHTMAP_PX for loop in face.loops]
        area = abs(sum(a.cross(b) for a, b in zip(corners, corners[1:] + corners[:1]))) / 2
        return area / max(max((a - b).length for a in corners for b in corners), 1e-9)

    thin = {face for face in bm.faces if width(face) < 1.0}
    count = len(thin)
    for _ in range(3):
        moves = []
        for face in thin:
            near = [(loop, other) for loop in face.loops for other in loop.edge.link_faces
                    if other not in thin and face.normal.dot(other.normal) > 0.5]
            if near:
                moves.append((face, *max(near, key=lambda pair: face.normal.dot(pair[1].normal))))
        for face, shared, other in moves:
            place = {loop.vert: loop[uv].uv.copy() for loop in other.loops if loop.vert in shared.edge.verts}
            for loop in face.loops:
                loop[uv].uv = place[min(place, key=lambda v: (v.co - loop.vert.co).length)]
        thin -= {face for face, _, _ in moves}
    bm.to_mesh(body.data)
    bm.free()
    return count - len(thin)


def bake_cab(car: Car, body: bpy.types.Object) -> None:
    """Bake the cab's light into a lightmap on its UV 2 and wire it in as emission, as the
    saloon does (fotf_saloon.bake_light). The light: the console lamp over the operator (the
    simulator has a real lamp at the same place), the glow of the screens and buttons, and a
    faint grey sky through the windows. The exterior is hidden for the bake, so the windows are
    open. Cycles on the CPU: a Metal GPU bake of the saloon peaked at 7.7 GB."""
    scene = bpy.context.scene
    engine, world = scene.render.engine, scene.world
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    hidden = [o for o in car.objects() if o.parent is not None and o.parent is not car.cab and o is not car.cab
              and not o.hide_render and o.type == "MESH"]
    for o in hidden:
        o.hide_render = True
    sky = bpy.data.worlds.new("cab_bake_sky")
    sky.use_nodes = True
    background = next(n for n in sky.node_tree.nodes if n.type == "BACKGROUND")
    background.inputs[0].default_value, background.inputs[1].default_value = (0.75, 0.78, 0.82, 1), 0.25
    scene.world = sky
    lamp = bpy.data.objects.new("cab_bake_lamp", bpy.data.lights.new("cab_bake_lamp", "AREA"))
    lamp.data.energy, lamp.data.size, lamp.data.color = 12.0, 0.12, (1.0, 0.89, 0.75)
    lamp.location = (LAMP_AT[0], LAMP_AT[1], LAMP_AT[2] - 0.03)
    scene.collection.objects.link(lamp)
    screens = [bpy.data.materials["fotf_screen_main"], bpy.data.materials["fotf_screen_side"]]
    kept = {}
    for mat in screens:  # the screens light the desk in the bake as brightly as in the simulator
        bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        kept[mat.name] = (tuple(bsdf.inputs["Emission Color"].default_value), bsdf.inputs["Emission Strength"].default_value)
        bsdf.inputs["Emission Color"].default_value = (0.05, 0.12, 0.35, 1)
        bsdf.inputs["Emission Strength"].default_value = 4.0
    try:
        lightmap_uv(body, margin=0.0025, weight=texel_share, min_used=0.2)
        log(f"{light_thin_faces(body):,} faces under a lightmap pixel wide take the light of the face beside them")
        path = WORK / "tex" / f"{car.root.name}_cab_body.jpg"
        bake_pass(body, path.with_name(path.stem + "_light.exr"), LIGHTMAP_PX, BAKE_SAMPLES, colour=False)
        bake_pass(body, path.with_name(path.stem + "_colour.exr"), LIGHTMAP_PX, 1, colour=True)
        light = read_exr(path.with_name(path.stem + "_light.exr")).mean(axis=2)
        level = float(np.percentile(light[light > 1e-4], 90)) if (light > 1e-4).any() else 1.0
        image = compose_lightmap(path, LIGHT_TARGET / level, blur=2)
        for i, mat in enumerate(body.data.materials):
            if mat.name == "fotf_cab_glow":
                continue
            new = mat.copy()
            new.name = f"{mat.name}_baked"
            nt = new.node_tree
            node, uv = nt.nodes.new("ShaderNodeTexImage"), nt.nodes.new("ShaderNodeUVMap")
            node.image, uv.uv_map = image, "lightmap"
            nt.links.new(uv.outputs["UV"], node.inputs["Vector"])
            bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
            nt.links.new(node.outputs["Color"], bsdf.inputs["Emission Color"])
            bsdf.inputs["Emission Strength"].default_value = 1.0
            body.data.materials[i] = new
        log(f"baked cab_body: {LIGHTMAP_PX} px, light level {level:.3f}")
    finally:
        for mat in screens:
            bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
            bsdf.inputs["Emission Color"].default_value, bsdf.inputs["Emission Strength"].default_value = kept[mat.name]
        bpy.data.objects.remove(lamp, do_unlink=True)
        scene.world = world
        bpy.data.worlds.remove(sky)
        for o in hidden:
            o.hide_render = False
        scene.render.engine = engine


def rests_on_something(c: Vector, n: Vector) -> bool:
    """The flat back of a button, screw or plate, against the desk, the wall of the handset, the
    breaker wall or a side wall: hundreds of triangles that nothing can look at."""
    return ((n.z < -0.9 and DESK_TOP - 0.001 < c.z < DESK_TOP + 0.03 and c.y < 0.8 and c.x < -0.5)
            or (n.y > 0.9 and c.x < -0.5 and BREAKER_WALL - 0.04 < c.y < CAB_BACK)
            or (n.x > 0.9 and abs(c.x + VESTIBULE_X) < 0.006) or (abs(n.x) > 0.9 and n.x * c.x > 0 and abs(c.x) > CAB_HALF - 0.004))


def drop_hidden_faces(body: bpy.types.Object) -> int:
    """Delete the faces no one can see: those against the shell, the roof, the floor and the
    saloon (lining front, ceiling top, floor underside, side wall outsides, back wall rear) and
    the undersides resting on the floor. They would only take bytes and lightmap texels."""
    bm = bmesh.new()
    bm.from_mesh(body.data)
    gone = []
    for f in bm.faces:
        c, n = f.calc_center_median(), f.normal
        hidden = ((n.y < -0.7 and c.y < lining_y(c.x, c.z) - LINING_THICK + 0.004)
                  or (n.z > 0.7 and c.z > CAB_CEILING + 0.02) or (n.z < -0.7 and c.z < FLOOR_Z + 0.004)
                  or (abs(n.x) > 0.7 and abs(c.x) > CAB_HALF + 0.02 and n.x * c.x > 0) or (n.y > 0.7 and c.y > CAB_BACK + 0.03)
                  or rests_on_something(c, n))
        if hidden:
            gone.append(f)
    bmesh.ops.delete(bm, geom=gone, context="FACES")
    bm.to_mesh(body.data)
    bm.free()
    return len(gone)


def check_cab(car: Car) -> None:
    """The eye is inside the cab, and nothing in the cab but the wiper reaches into the shell
    or the glass. The handle's label still lies at the origin here; Movers.split puts it on the handle."""
    pts = np.array([o.matrix_world @ v.co - car.root.matrix_world.translation
                    for o in car.objects() if o.parent is car.cab and o.type == "MESH" and o.name not in ("cab_wiper", "cab_handle_label")
                    for v in o.data.vertices])
    lo, hi = pts.min(0), pts.max(0)
    assert all(lo[i] < EYE[i] < hi[i] for i in range(3)), "the eye point is outside the cab"
    front = pts[pts[:, 1] < 1.0]
    gap = front[:, 1] - nose_depth(front[:, 0], front[:, 2])
    worst = front[np.argmin(gap)]
    assert gap.min() > LINING - 0.002, f"cab part reaches into the nose at {np.round(worst, 3)} ({gap.min():.3f} m)"


def build_cab(car: Car, bake: bool = True) -> None:
    add_materials(car)
    lining = build_lining(car)
    pt = painter()
    movers = Movers(pt)
    build_window_frames(pt)
    build_end_door(pt)
    build_handset_wall(pt)
    build_corner(pt)
    build_wall_joints(pt)
    build_breaker_wall(car, pt, movers)
    build_ceiling(pt)
    build_back_wall(pt)
    build_visor(car, pt)
    build_console(car, pt, movers)
    body = car.add("cab_body", pt.bm, SLOTS, car.cab, smooth=50)  # bevels (45 degree steps) shade smooth
    body.data.uv_layers[0].name = "UVMap"
    lining.data.uv_layers[0].name = "UVMap"
    with bpy.context.temp_override(active_object=body, object=body, selected_objects=[body, lining],
                                   selected_editable_objects=[body, lining]):
        bpy.ops.object.join()
    log(f"cab_body: dropped {drop_hidden_faces(body)} faces no one sees")
    weather_walls(body.data)
    bm = bmesh.new()
    add_wiper(bm, 0)
    car.add("cab_wiper", bm, ["black_trim"], car.cab)
    check_cab(car)
    log(f"cab_body: {sum(len(p.vertices) - 2 for p in body.data.polygons):,} triangles")
    if bake:
        bake_cab(car, body)
    movers.split(car, body)
    bpy.data.objects["cab_handle_label"].parent = bpy.data.objects["cab_handle"]


# ---------------------------------------------------------------- renders

# Cameras for the comparison sheet, set by eye on each photo: (photo, camera, target, horizontal
# field of view in degrees). The last is a frame of a cab-ride video, not openly licensed: it is
# only looked at here, never used in the model.
CAB_PHOTOS = [
    ("fotf/commons_63270451_Operator_s_cab_of_BART_D_car_mockup_April_2014.jpg", (-0.42, 1.55, 2.50), (-1.10, 0.40, 1.88), 60),
    ("fotf/flickr_30323745672_A_peek_into_the_cab.jpg", (-1.62, 1.25, 2.80), (-0.95, 0.50, 1.78), 58),
    ("fotf_cab_reference_only/ref_only_yt_82G814cy1-s_D3236_cab_view_daylight.jpg", (-1.30, 1.90, 2.45), (0.0, 0.0, 2.0), 76),
]
SHEET_W = 640  # each half of a row of cab_compare.jpg


def render_cab_shots(car: Car, cam: bpy.types.Object, shots_dir: Path) -> None:
    """From the operator's eye, aimed as the simulator aims it (level, straight ahead): the cab
    alone (what the simulator shows), with the exterior, and looking down at the console. Then
    the cab from each photo's angle; cab_compare.jpg puts photo and render side by side."""
    scene = bpy.context.scene
    eye = Vector(EYE)
    objs = car.objects()
    outside = [o for o in objs if o.type == "MESH" and o.parent is not car.cab]
    for o in outside:
        o.hide_render = True
    aim(cam, eye, eye + Vector((0.0, -25.0, 0.0)), 86.0)
    render(shots_dir / "operator_eye_cab_only.png")
    aim(cam, eye, Vector((-0.86, 0.38, 1.76)), 86.0)
    render(shots_dir / "operator_eye_console.png")
    rows = [np.concatenate([resize(read_image(shots_dir / f"operator_eye_{n}.png"), SHEET_W, SHEET_W * 9 // 16)
                            for n in ("cab_only", "console")], axis=1)]
    for photo_file, at, target, hfov in CAB_PHOTOS:
        photo = read_image(PHOTOS / photo_file)
        h = SHEET_W * photo.shape[0] // photo.shape[1]
        scene.render.resolution_x, scene.render.resolution_y = SHEET_W * 2, h * 2
        aim(cam, Vector(at), Vector(target), hfov)
        out = shots_dir / f"cab_{Path(photo_file).stem[:24]}.png"
        render(out)
        rows.insert(len(rows) - 1, np.concatenate([resize(photo, SHEET_W, h), resize(read_image(out), SHEET_W, h)], axis=1))
    scene.render.resolution_x, scene.render.resolution_y = 1280, 720
    write_image(np.concatenate(rows, axis=0), shots_dir / "cab_compare.jpg", quality=88)
    log(f"wrote {shots_dir / 'cab_compare.jpg'} (left: photo, right: render; last row: from the eye)")
    for o in outside:
        o.hide_render = False
    aim(cam, eye, eye + Vector((0.0, -25.0, 0.0)), 86.0)
    render(shots_dir / "operator_eye_with_exterior.png")
