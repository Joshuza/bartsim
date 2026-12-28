"""The passenger saloon of the Fleet of the Future D and E cars, built like the exterior: real
cross-sections, mouldings with rounded edges, moulded seats, and its LED light baked in.

Imported by build_fotf_car.py and build_fotf_e_car.py; nothing here runs on its own. Its parts:
  fotf_saloon_plan.py    where everything stands, after BART's own floor plan
  fotf_saloon_parts.py   the shapes: tubes, mouldings, the seat
  fotf_saloon_seats.py   seats, poles and straps
  fotf_saloon_walls.py   windows, door posts, map screens, posters and signs on the side walls
  fotf_end_doors.py      the two ends
  fotf_saloon_signs.py, fotf_saloon_cards.py   the pictures: surfaces, and printed signs
build_saloon() adds an empty "saloon" (a child of the car's "exterior") holding:
  saloon_body     everything built once: lining, ceiling, floor, posts, rails, screens, signs, ends.
                  Its light is baked in Cycles from the LED panels into a lightmap (UV 2), carried as
                  emission, as the stations do, so it reads in a dark tunnel. Signs and posters are
                  drawn as light instead, like the screens: the lightmap is too coarse for their words.
  seats_*, seat_pole_*, strap_*
                  repeated parts: each is one mesh shared by many children of "saloon", which
                  the glTF export writes as one EXT_mesh_gpu_instancing node (one draw call).
The simulator shows "saloon" only near the camera (sim/src/doors.js). From far off a window
shows the inside of the body shell, which glows (fotf_parts.SELF_LIT).

Where the shapes come from (photos in data/car_images/fotf/, credits in docs/car-sources.csv)
  [PHOTO] commons_90399746 (Sharon Hahn Darlin, CC BY 2.0) and commons_67038466 (Pi.1415926535,
          CC BY-SA 3.0), both looking along an empty car: the shape of the ceiling with its LED
          panels and air diffusers, the rails and straps, the lime end walls, every sign.
  [PHOTO] commons_63270219 (Michael Dunn, CC BY 2.0): the ceiling grille, the three-way pole,
          the Emergency Door Release label on the door post (the red door indicator at the
          top of the door post is in fotf_door_leaves.py). Door-area signs: docs/car-references.md.
  [PHOTO] flickr_14206562873 (Eric Fischer, CC BY 2.0, the 2014 mockup): the seat's shape:
          shell rim, cushion, lumbar pad and headrest. flickr_14186366864 (same mockup): the
          end door, its window and the sign above it. commons_149504860 (Mx. Granger, CC0):
          the bicycle area beside a door, with its green sign and padded lean panel.
  [PHOTO] commons_67894906 (Pi.1415926535, CC BY-SA 3.0): the map screen beside the doors;
          the simulator draws its picture (sim/src/trainSigns.js).
  [PHOTO] commons_83071333 (SFO, 2019) and commons_194890618 (Civic Center, 2026): from outside,
          an amber destination sign in the top of a window past a doorway.
  INVENTED: rail and pole heights, which poster hangs in which car.
"""
from __future__ import annotations

import math
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

from fotf_end_doors import END_POSTERS, build_end
from fotf_layout import FLOOR_Z, SHELL, half_width
from fotf_parts import (PHOTOS, WORK, Car, add_box, apply_modifiers, boolean_cut, credit, flank_cutters, linear, log, principled, read_image,
                        render, resize, write_image)
from fotf_saloon_cards import signs_image
from fotf_saloon_parts import ATLAS, SWATCHES, Painter
from fotf_saloon_plan import CEILING_Z, GLOW, HEATER_X, LED, LED_IN, LED_OUT, LIT, PROFILE, SLOTS, Plan, plan
from fotf_saloon_seats import build_front_poles, build_rails, build_seats, build_straps, check_seats, named_uv
from fotf_saloon_signs import SIGN_LIGHT, atlas_image
from fotf_saloon_walls import build_walls
from station_kit import bake_pass, compose_lightmap, lightmap_uv, read_exr

INTERIOR_PHOTOS = [
    ("fotf/commons_90399746_Empty_Antioch_SFO_Millbrae_line_BART_train.jpg", "layout, seats, ceiling, doorways, floor"),
    ("fotf/commons_67038466_Interior_of_BART_D_car_March_2018.jpg", "seats, poles, windows, end wall"),
    ("fotf/commons_63270219_BART_D_car_interior_October_2016.jpg", "door release label, ceiling grille, three-way pole"),
    ("fotf/flickr_14206562873_New_BART_car_seats.jpg", "seat shape (2014 mockup)"),
    ("fotf/flickr_14186366864_Next_Station_Name_display_in_new_BART_car.jpg", "end door and sign (2014 mockup)"),
    ("fotf/commons_149504860_Bike_on_BART.jpg", "bicycle area"),
]

GLOW_EMISSION = 0.95  # screens, signs and the grille picture. Over 1 the simulator puts a glow round them (sim config.js POST.bloom)
# The ceiling's LED panels and the line of light round its middle panel are the lamps, so they are drawn
# as light sources, over the glow threshold, as the station tubes are (emissive 2, config.js POST.bloom).
# [PHOTO] commons_90399746, commons_67038466, commons_63270219: the panels are the brightest thing in view,
# blown out to white, while the ceiling between them is mid grey (sampled: panels 254, ceiling about 100,
# walls about 150 of 255 on commons_90399746). At 0.95 they read as an off-white painted panel in the
# game (227 of 255 on a screenshot). [PUB] bart.gov/about/projects/cars/new-features:
# "The ceiling is accented with indirect light"; bart.gov news 2016-08-26: the LED lighting is "cooler".
# They also light the bake, whose level even_light() sets, so this changes only how the lamps look.
LED_EMISSION = 1.6
LIGHTMAP_PX, SEAT_LIGHTMAP_PX, BAKE_SAMPLES = 1024, 256, 64
# The baked light's JPEG quality, under the stations' 90: the D car must stay inside fotf_parts.SIZE_BUDGET, and at
# 84 the saloon's light picture is 6.5 KB smaller (245,262 bytes against 251,745). 80 makes room for
# the cab door's real window, which put the car 1 KB over. The cab's bake keeps 90 (fotf_d_cab.py).
LIGHTMAP_QUALITY = 80
# The baked light, times each surface's colour: the brighter surfaces (90th percentile) get LIGHT_TARGET
# and a spot no lamp reaches gets LIGHT_SHADE, the light of the many bounces a short bake leaves out.
# By eye against commons_90399746 and commons_67038466, where the ceiling between the lamps is mid grey.
LIGHT_TARGET, LIGHT_SHADE = 0.49, 0.23
COVERED = 0.02  # a pixel with less than this share of the light on the brighter surfaces lies under something
LIGHT_GREY = 0.85  # how much of the bounced light's colour is taken out: lime seats tinted the whole ceiling green


# ---------------------------------------------------------------- materials

def add_saloon_materials(car: Car) -> None:
    """To be called before the door leaves and the saloon are built. saloon_lit: the atlas as colour (once baked, the lightmap as emission); saloon_glow: the
    atlas as light; saloon_glow_led: the ceiling lamps, brighter; saloon_signs: the printed signs, as dimmer light; saloon_steel: brushed
    stainless; saloon_strap: black webbing."""
    atlas, signs = atlas_image(), signs_image()

    def textured(name: str, image: bpy.types.Image, glow: float) -> bpy.types.Material:
        mat = bpy.data.materials.new(f"fotf_{name}")
        bsdf = principled(mat)
        bsdf.inputs["Roughness"].default_value = 0.55
        tex = mat.node_tree.nodes.new("ShaderNodeTexImage")
        tex.image = image
        if glow:
            bsdf.inputs["Base Color"].default_value = (0.02, 0.02, 0.02, 1)
            mat.node_tree.links.new(tex.outputs["Color"], bsdf.inputs["Emission Color"])
            bsdf.inputs["Emission Strength"].default_value = glow
        else:
            mat.node_tree.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
        mat.use_backface_culling = True
        return mat

    def plain(name: str, rgb, glow, metallic: float, roughness: float, emission: float) -> bpy.types.Material:
        mat = bpy.data.materials.new(f"fotf_{name}")
        bsdf = principled(mat)
        bsdf.inputs["Base Color"].default_value = linear(rgb)
        bsdf.inputs["Metallic"].default_value, bsdf.inputs["Roughness"].default_value = metallic, roughness
        bsdf.inputs["Emission Color"].default_value = linear(glow)
        bsdf.inputs["Emission Strength"].default_value = emission  # so it reads in a dark tunnel
        mat.use_backface_culling = True
        return mat

    car.mats.update(saloon_lit=textured("saloon_lit", atlas, 0.0), saloon_glow=textured("saloon_glow", atlas, GLOW_EMISSION),
                    saloon_signs=textured("saloon_signs", signs, GLOW_EMISSION * SIGN_LIGHT),
                    # its own material so the sim, which swaps saloon_glow's picture per train (trainSigns.js),
                    # leaves it alone, and its name keeps it out of the tunnel fill (carBatch.js SALOON)
                    saloon_glow_led=textured("saloon_glow_led", atlas, LED_EMISSION),
                    # bright brushed steel [PHOTO] commons_90399746, commons_78910750. It used to be dark and lit
                    # from within (emission 0.36) because the simulator had it mirror the station; that made it
                    # flat matte grey. The simulator now has it mirror a picture of the saloon
                    # (saloonGlass.js steelLight), so only a little glow is left, for a dark car.
                    saloon_steel=plain("saloon_steel", (176, 178, 181), (178, 180, 182), 0.92, 0.3, 0.08),
                    saloon_strap=plain("saloon_strap", (24, 25, 27), (0, 0, 0), 0.0, 0.8, 0.0))


# ---------------------------------------------------------------- lining, ceiling and floor

PICTURES = {"grille": (GLOW, "grille"), "kick": (LIT, "vent")}  # spans of the PROFILE that are drawn: material and picture


def build_lining(car: Car, y0: float, y1: float, doors: tuple[float, ...], windows: list) -> bpy.types.Object:
    """PROFILE swept from y0 to y1 on both sides, given a thickness, cut through for the windows
    and doorways by the same solids that cut the body shell, then its outer skin removed: the
    lining as seen from inside, with reveals round every opening."""
    pt = Painter()
    centre = lambda y: Vector((0.0, y, 2.0))  # noqa: E731
    for s in (1, -1):
        for (xa, za, kind), (xb, zb, _) in zip(PROFILE[:-1], PROFILE[1:]):
            if kind in PICTURES:  # a picture that repeats every metre
                for ya in np.arange(y0, y1 - 1e-6, 1.0):
                    yb = min(ya + 1.0, y1)
                    pt.quad([(s * xa, ya, za), (s * xa, yb, za), (s * xb, yb, zb), (s * xb, ya, zb)],  # the slots run along the car
                            centre(ya), PICTURES[kind][0], box=PICTURES[kind][1])
            else:
                pt.quad([(s * xa, y0, za), (s * xb, y0, zb), (s * xb, y1, zb), (s * xa, y1, za)],
                        centre((y0 + y1) / 2), LED if kind == "led" else LIT, kind)
    # one connected sheet (the two sides meet at the ceiling's middle), so the thickened lining is
    # a closed solid and the boolean cut leaves reveals only inside it
    bmesh.ops.remove_doubles(pt.bm, verts=pt.bm.verts, dist=1e-4)
    lining = named_uv(car.add("saloon_lining", pt.bm, SLOTS))
    solid = lining.modifiers.new("thickness", "SOLIDIFY")
    solid.thickness, solid.offset = 0.015, -1.0  # outward: the faces point into the car
    apply_modifiers(lining)
    bm = bmesh.new()
    flank_cutters(bm, doors, windows, 0)
    cutters = car.add("saloon_cutters", bm, ["saloon_lit"])
    boolean_cut(lining, cutters)
    bpy.data.objects.remove(cutters, do_unlink=True)
    bm = bmesh.new()
    bm.from_mesh(lining.data)
    uv = bm.loops.layers.uv.verify()

    def unwanted(f) -> bool:
        """The outer skin, and anything the cut left away from the walls and the ceiling. (Measured
        from the duct at the foot, this took the leaning top of the wall too: the glowing body shell
        showed there as a white band above the windows.)"""
        c = f.calc_center_median()
        stray = abs(c.x) < 1.2 and c.z < 2.9
        return stray or (abs(f.normal.y) < 0.9 and f.normal.dot(c - Vector((0.0, c.y, 2.0))) > 0.05)
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if unwanted(f)], context="FACES")
    r, c = divmod(list(SWATCHES).index("frame"), ATLAS // 32)
    for f in bm.faces:  # the cut faces (reveals) came without colour: frame grey
        if all(lp[uv].uv.length < 1e-6 for lp in f.loops):
            f.material_index = LIT
            for lp in f.loops:
                lp[uv].uv = ((c + 0.5) * 32 / ATLAS, 1 - (r + 0.5) * 32 / ATLAS)
    bm.to_mesh(lining.data)
    bm.free()
    return lining


def build_floor(pt: Painter, y0: float, y1: float) -> None:
    """The floor in tiles of the floor picture, 2 mm above the exterior's plain floor."""
    xs = np.linspace(-HEATER_X, HEATER_X, 5)
    for ya in np.arange(y0, y1 - 1e-6, 1.0):
        yb = min(ya + 1.0, y1)
        for xa, xb in zip(xs[:-1], xs[1:]):
            z = FLOOR_Z + 0.002
            pt.quad([(xa, ya, z), (xb, ya, z), (xb, yb, z), (xa, yb, z)], Vector((0, ya, 3.0)), LIT, box="floor")


def build_light_panels(pt: Painter, y0: float, y1: float) -> None:
    """The joints between the LED panels, 1.3 m apart [PHOTO] commons_90399746: thin dark lines
    across the strip, which PROFILE draws in one piece. The ceiling's middle panel has one every
    second time."""
    (xa, za), (xb, zb) = LED_IN, LED_OUT
    for i, y in enumerate(np.arange(y0 + 0.65, y1, 1.3)):
        if i % 2:
            x, z = 0.455, CEILING_Z - 0.006
            pt.quad([(-x, y - 0.003, z), (x, y - 0.003, z), (x, y + 0.003, z), (-x, y + 0.003, z)], Vector((0.0, y, 2.0)), LIT, "heater")
        for s in (1, -1):
            pt.quad([(s * xa, y - 0.004, za - 0.006), (s * xb, y - 0.004, zb - 0.006), (s * xb, y + 0.004, zb - 0.006),
                     (s * xa, y + 0.004, za - 0.006)], Vector((0.0, y, 2.0)), LIT, "heater")


def build_saloon_floor(car: Car, y0: float, y1: float) -> None:
    """The plain floor under the detailed one, what a far-off car shows through its windows."""
    bm = bmesh.new()
    half = half_width(FLOOR_Z) - SHELL
    add_box(bm, (-half, y0, FLOOR_Z - 0.02), (half, y1, FLOOR_Z - 0.004), 0)
    car.add("saloon_floor", bm, ["saloon_floor"])


# ---------------------------------------------------------------- light

def covered_filled(light: np.ndarray, dark: np.ndarray, rounds: int = 12) -> np.ndarray:
    """The light picture with each `dark` pixel, one that a board or a sign covers, taking the mean of its lit neighbours from
    the edge inward. Left black, it bled out round the board as a shadow."""
    light, lit = light.copy(), ~dark
    for _ in range(rounds):
        total, count = np.zeros_like(light), np.zeros(lit.shape, np.float32)
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                near = np.roll(lit, (dy, dx), (0, 1))
                total += np.roll(light, (dy, dx), (0, 1)) * near[..., None]
                count += near
        new = ~lit & (count > 0)
        light[new] = total[new] / count[new][:, None]
        lit = lit | new
    return light


def even_light(path: Path) -> float:
    """Level a baked light picture in its file (LIGHT_TARGET, LIGHT_SHADE) and take LIGHT_GREY of the
    colour out of it. Returns the light the bake gave the brighter surfaces."""
    rgb = read_exr(path)
    grey = rgb.mean(axis=2)
    bright = float(np.percentile(grey[grey > 1e-4], 90)) if (grey > 1e-4).any() else 1.0
    rgb = covered_filled(rgb, grey < COVERED * bright)
    grey = rgb.mean(axis=2)
    h, w = grey.shape
    rgba = np.ones((h, w, 4), np.float32)
    rgba[..., :3] = rgb + (grey[..., None] - rgb) * LIGHT_GREY
    rgba[..., :3] = LIGHT_SHADE + rgba[..., :3] * ((LIGHT_TARGET - LIGHT_SHADE) / bright)
    img = bpy.data.images.new("even_light", w, h, float_buffer=True, is_data=True)
    img.pixels.foreach_set(rgba[::-1].ravel())
    img.filepath_raw, img.file_format = str(path), "OPEN_EXR"
    img.save()
    bpy.data.images.remove(img)
    return bright


def bake_light(objs: list[bpy.types.Object], name: str, size: int, colour_samples: int = 1) -> None:
    """Bake the LED panels' light on each object's 'lightmap' UVs with Cycles and wire it in as
    emission on its saloon_lit material, as station_kit.lit_materials does for stations. A fine speckle needs more
    than one of `colour_samples`, or one fleck fills a whole pixel of the lightmap."""
    scene = bpy.context.scene
    engine = scene.render.engine
    scene.render.engine = "CYCLES"
    # On the CPU: a Metal GPU bake of this small scene measured a 7.7 GB peak memory footprint
    # against 0.9 GB resident; a bake should stay under 4 GB.
    scene.cycles.device = "CPU"
    try:
        for obj in objs:
            lightmap_uv(obj, margin=0.004, min_used=0.1)
            path = WORK / "tex" / f"{name}_{obj.name}.jpg"
            bake_pass(obj, path.with_name(path.stem + "_light.exr"), size, BAKE_SAMPLES, colour=False)
            bake_pass(obj, path.with_name(path.stem + "_colour.exr"), size, colour_samples, colour=True)
            level = even_light(path.with_name(path.stem + "_light.exr"))
            image = compose_lightmap(path, 1.0, quality=LIGHTMAP_QUALITY)
            for i, mat in enumerate(obj.data.materials):
                if mat.name != "fotf_saloon_lit":
                    continue
                new = mat.copy()
                new.name = f"fotf_saloon_lit_{obj.name}"
                nt = new.node_tree
                node, uv = nt.nodes.new("ShaderNodeTexImage"), nt.nodes.new("ShaderNodeUVMap")
                node.image, uv.uv_map = image, "lightmap"
                nt.links.new(uv.outputs["UV"], node.inputs["Vector"])
                nt.links.new(node.outputs["Color"], principled(new).inputs["Emission Color"])
                principled(new).inputs["Emission Strength"].default_value = 1.0
                obj.data.materials[i] = new
            log(f"baked {obj.name}: {size} px, light level {level:.3f}")
    finally:
        scene.render.engine = engine


# ---------------------------------------------------------------- putting it together

def build_body(car: Car, parent: bpy.types.Object, ends: tuple[float, float], doors: tuple[float, ...], windows: list, cab: bool,
               places: Plan) -> tuple[bpy.types.Object, float, float]:
    """Everything that is built once, as one object; and where the lime walls at the two ends are."""
    pt = Painter()
    y0 = build_end(pt, ends[0], 1, not cab, END_POSTERS[0])
    y1 = build_end(pt, ends[1], -1, True, END_POSTERS[0 if cab else 1])
    build_floor(pt, *ends)
    build_light_panels(pt, y0, y1)
    build_rails(pt, y0, y1, doors[len(doors) // 2])
    build_walls(pt, places, doors, windows, 1 if cab else 0)
    build_front_poles(pt, places)
    body = named_uv(car.add("saloon_body", pt.bm, SLOTS, parent, smooth=35))
    lining = build_lining(car, y0, y1, doors, windows)
    with bpy.context.temp_override(active_object=body, object=body, selected_objects=[body, lining],
                                   selected_editable_objects=[body, lining]):
        bpy.ops.object.join()
    return body, y0, y1


def build_saloon(car: Car, y0: float, y1: float, doors: tuple[float, ...], windows: list,
                 plain_ends: tuple[bool, bool], bake: bool = True) -> bpy.types.Object:
    """The saloon between the end doors at y0 and y1 (Blender frame), its doors centred at `doors`,
    its window frames the (y0, y1) spans in `windows`. plain_ends: whether the (front, rear) ends are
    plain car ends; the other kind is the cab's. Returns the empty "saloon"."""
    saloon = car.empty("saloon", car.exterior)
    places = plan(doors, not plain_ends[0])
    body, front, rear = build_body(car, saloon, (y0, y1), doors, windows, not plain_ends[0], places)
    build_seats(car, saloon, places, (lambda objs: bake_light(objs, car.root.name, SEAT_LIGHTMAP_PX)) if bake else None)
    check_seats(saloon, front, rear)
    build_straps(car, saloon, front, rear, doors[len(doors) // 2])
    if bake:  # after the seats, so they shade the floor and walls
        bake_light([body], car.root.name, LIGHTMAP_PX)
    log(f"saloon: {places.seats()} seats, {len(places.wheelchair)} wheelchair spaces, {len(places.bike)} bicycle spaces")
    return saloon


# ---------------------------------------------------------------- comparison renders

# Camera for each interior photo, by eye: (photo, eye, target, horizontal field of view),
# eye and target in the E car's frame relative to its middle door centre (x left, y rear, z up).
COMPARE = [
    ("fotf/commons_90399746_Empty_Antioch_SFO_Millbrae_line_BART_train.jpg", (0.2, -0.45, 2.45), (0.0, -14.0, 1.95), 76),
    ("fotf/commons_67038466_Interior_of_BART_D_car_March_2018.jpg", (0.0, -1.85, 2.15), (0.0, -14.0, 2.05), 74),
    ("fotf/commons_63270219_BART_D_car_interior_October_2016.jpg", (0.35, 0.3, 2.55), (-0.15, -12.0, 2.15), 84),
    ("fotf/flickr_14206562873_New_BART_car_seats.jpg", (-0.2, -2.35, 2.25), (1.0, -3.7, 1.55), 62),
]


def render_interior_compare(cam: bpy.types.Object, middle_door_y: float, shots_dir: Path) -> None:
    """Render from inside, near the middle door, at about the angle of each interior photo, and
    pair photo and render in interior_compare.jpg."""
    rows = []
    origin = Vector((0.0, middle_door_y, 0.0))
    for i, (photo_file, eye, target, hfov) in enumerate(COMPARE):
        eye, target = origin + Vector(eye), origin + Vector(target)
        cam.data.sensor_fit, cam.data.sensor_width = "HORIZONTAL", 36.0
        cam.data.lens = 18.0 / math.tan(math.radians(hfov) / 2)
        cam.matrix_world = Matrix.Translation(eye) @ (target - eye).to_track_quat("-Z", "Y").to_matrix().to_4x4()
        out = shots_dir / f"interior_{i + 1}.png"
        render(out)
        photo = read_image(PHOTOS / photo_file)
        ph, pw, _ = photo.shape
        crop_h = pw * 9 // 16
        top = max(0, (ph - crop_h) // 2)
        rows.append(np.concatenate([resize(photo[top:top + crop_h], 640, 360), resize(read_image(out), 640, 360)], axis=1))
    write_image(np.concatenate(rows, axis=0), shots_dir / "interior_compare.jpg", quality=88)
    log(f"wrote {shots_dir / 'interior_compare.jpg'} (left: photo, right: render)")


def interior_credits() -> list[dict]:
    return [credit(f, f"shape reference: {u}") for f, u in INTERIOR_PHOTOS]
