"""Road vehicles whose bodies are ready models of other people's, brought into the form of the ones modelled
here: one mesh to a grade, what each face is made of in its vertex colours (road_vehicle_kit.FINISHES), the nose along +X.
The wheels are our own (road_vehicle_parts.wheel), which the sim knows how to turn, set where the model's were.

SOURCES says which file, and which car in it, becomes which shape. The files are in data/road_vehicles, each under its
Sketchfab number, all CC BY 4.0 (credits.json): the two packs by comrade1280 and two models by Daniel Zhabotinsky.
They come from Objaverse 1.0 (https://huggingface.co/datasets/allenai/objaverse), which keeps the CC models of Sketchfab as glb files.

Nothing inside a car shows through our windows, so every face that no eye above the road can see is left out: the seats,
the engine and the floor. What is left is merged where it is flat and thinned to the grade's budget. The gaps round the
doors are only painted on the models, so they are cut into the body here.
"""
import json
import math
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

import road_vehicle_kit as kit
from road_vehicle_kit import Soup
from road_vehicle_parts import plate, wheel

FOLDER = Path(__file__).resolve().parent.parent / "data" / "road_vehicles"
THINNER = Path(__file__).resolve().parent / "thin_mesh.mjs"
CLOSE = 6000  # triangles with the wheels, and
MID = {"sedan_compact": 736, "sedan_mid": 750, "sedan_electric": 750, "hatch": 740, "hatch_electric": 734, "crossover_electric": 748, "crossover": 768,
       "suv_large": 698, "pickup": 700, "minivan": 736, "van": 598}  # no more than the shapes modelled here had
INNER_SIDES = 32  # triangles for the inner sides of the four wheels, beside the budget
MERGED_DEG = {"close": 1.0, "mid": 6.0}
WELDED_M = {"close": .0015, "mid": .012}
LOOKS = 90            # how many ways each face is looked at from,
LOWEST_DEG = -4.0     # none from farther under the horizon than this
PAINTED_SHARE = .15   # a face with this much paint in its texture is painted: a stripe across it is not worth its jagged edge
LOW = .14             # share of the height under which bare metal is taken for plastic
SKIRT = .36
PALE, GREY = .30, .06  # linear light of a texture's paint or metal, and of its grey parts
LAMPS_UNDER, LAMPS_FROM = .62, .33  # where lamps are: under this share of the height, this share of the length from the middle
INSIDE = np.random.default_rng(1).dirichlet((1, 1, 1), 24)  # places in a triangle to look at its texture
PLATE_WIDE_M, PLATE_TALL_M, PLATE_BENT_M = .33, .165, .05
COVER_M = .006        # a face this close under another cannot be told from it
SEAM_M = .012         # a door gap's width
LIT = (("beam",), ("tail", "tail_lit"))  # the lamps the sim lights after dark (sim/src/vehicleMaterial.js)
SPARE = 4  # triangles, for two lamps
LAMP_LEFT, LAMP_WIDE_M = .35, .22
LAMP_OUT_M, LAMP_BENT_M = .015, .20  # a lamp put back stands this far off the body, and no corner of it lies farther back than this
MARKER_SHARE, MARKER_M2 = .12, .012  # the amber corner of a front lamp: this much of the lamp, and no more than this area
TYRE_WIDTH_M = .22
TURNS_M = .012        # the sim turns each point this near a wheel with it (WHEEL_SLACK_M in sim/src/trafficPlacement.js, and some)
ARCH_POINTS = {"close": 28, "mid": 7}  # places round each wheel arch where its edge stays as it is
STRAYS_M = {"close": .03, "mid": .10}  # a thinned panel's middle may be this far from the model's own surface
HUB_OUT_M = np.array((.03, .12, .03))  # a wheel's other pieces may stand out of its tyre this far
PASSENGER, SERVICE = "20f9af9b8a404d5cb022ac6fe87f21f5", "8ff2a13f30914932a70c7950cfa58465"
PACK = {"Glass": "glass", "glass": "glass", "Optics": "lamps", "optics": "lamps", "decal": "drop", "Body": "sheet"}


@dataclass(frozen=True)
class Source:
    """`length` metres over the bumpers. `car`: how the names of its objects start, in a file with several. `made` is what
    each material is: a finish of road_vehicle_kit, "drop", or how to read its texture (read_finish()). `paint`: the linear
    colours the body's texture has where it is painted. `doors`: the gaps between the doors, metres from the middle. `bare`: take off
    what stands on the roof. `gate`: the tailgate is black on the model and is to be painted. `skirt`: so is the foot of
    its bumpers, which is black in places."""
    uid: str
    length: float
    made: dict
    car: str = ""
    paint: tuple = ()
    doors: tuple = ()
    rim: str = "rim"
    bare: bool = False
    gate: bool = False
    skirt: bool = False


SOURCES = {
    "sedan_compact": Source(PASSENGER, 4.69, PACK, "Sedan Body", ((.36, .28, .02),), (-.28, .85)),
    "sedan_mid": Source(SERVICE, 4.92, {**PACK, "taxi": "sheet"}, "taxi", ((.85, .30, .01),), (-.13, .92), bare=True),
    "sedan_electric": Source("7fd6e15785fa4aa9bfd6e31eb7c97ba6", 4.69, {
        "solar_body": "paint", "solar_bottom": "dark", "solar_headlights": "lamps", "07_-_Default": "plastic", "plastic": "plastic", "solar_glass": "glass",
        "solar_void": "plastic", "solar_glass_rim": "gloss"}, doors=(-.25, .95), rim="dark_rim"),
    "hatch": Source(PASSENGER, 4.29, PACK, "Hatchback Body", ((1, 1, 0),), (-.28, .87)),
    "hatch_electric": Source(PASSENGER, 4.15, PACK, "Compact Body", ((0, .6, 1), (0, 1, 1)), (-.42, .72), rim="dark_rim"),
    "crossover_electric": Source(PASSENGER, 4.8, PACK, "Wagon Body", ((.10, .27, .30),), (-.20, .98), rim="dark_rim", skirt=True),
    "crossover": Source("2866efdfa943484391ef8313768e074d", 4.6, {
        "dust_body": "paint", "dust_bottom": "dark", "dust_headlights": "lamps", "dust_void": "plastic", "dust_glass_rim": "gloss",
        "dust_glass": "glass"}, doors=(-.15, .93), rim="dark_rim"),
    "suv_large": Source(PASSENGER, 5.35, PACK, "SUV Body", ((.012, .012, .012),), (-.23, 1.05)),
    "pickup": Source(PASSENGER, 5.89, PACK, "Pickup Body", ((0, .15, .03),), (.05, 1.22), gate=True),
    "minivan": Source(PASSENGER, 5.17, PACK, "minivan body", ((.13, 0, 0),), (.20, 1.25)),
    "van": Source(SERVICE, 5.98, {**PACK, "postvan": "sheet"}, "postvan", ((.005, .03, .18), (1, .8, .01)), (.38, -1.13), rim="steel"),
}


def pixels(material: bpy.types.Material) -> np.ndarray | None:
    """The material's colour picture as linear (rows, columns, 3), its foot first; None without one."""
    image = next((n.image for n in material.node_tree.nodes if n.type == "TEX_IMAGE" and n.image and
                  any(link.to_socket.name in ("Base Color", "Color", "A", "B") for out in n.outputs for link in out.links) and
                  n.image.colorspace_settings.name == "sRGB"), None) if material.node_tree else None
    if image is None:
        return None
    flat = np.empty(len(image.pixels), np.float32)
    image.pixels.foreach_get(flat)
    rgb = flat.reshape(image.size[1], image.size[0], -1)[:, :, :3]
    return np.where(rgb <= .04045, rgb / 12.92, ((rgb + .055) / 1.055) ** 2.4)


def painted(rgb: np.ndarray, paint: tuple) -> bool:
    """Whether a colour is one of the body's own, however deep its shade."""
    size = float(np.linalg.norm(rgb))
    for own in map(np.array, paint):
        full = float(np.linalg.norm(own))
        grey = own.max() < 1.2 * own.min()
        if size > full * (.12 if grey else .03) and size < full * (3 if grey else 9) and float(rgb @ own) > (.99 if grey else .93) * size * full:
            return True
    return False


def read_finish(kind: str, seen: np.ndarray, x: float, low: bool, paint: tuple) -> str:
    """What a face is made of, from the colours its texture has in it. `x` is how far ahead of the car's middle it is, `low`
    whether it is down by the road."""
    if kind == "sheet":
        bare = np.array([rgb for rgb in seen if not painted(rgb, paint)])
        if len(bare) < len(seen) * (1 - PAINTED_SHARE):
            return "paint"
        seen = bare
    r, g, b = map(float, np.mean(seen, axis=0) if kind == "lamps" else np.median(seen, axis=0))
    light = .21 * r + .72 * g + .07 * b
    if kind == "lamps":
        red, amber = r > .05 and r > 3 * g, r > .08 and r > 1.4 * g and g > 1.8 * b
        if x > 0:
            return "amber" if red or amber else "beam" if light > .10 else "lamp"
        return "tail_lit" if red and r > .25 else "tail" if red or amber or light < .25 else "reverse"
    if kind == "dark" or low:
        return "plastic"
    return "silver" if light > PALE else "steel" if light > GREY else "plastic"


def kind_of(material: bpy.types.Material | None, made: dict) -> str:
    name = material.name.split(".")[0] if material else ""
    return made.get(name) or next((kind for key, kind in made.items() if key in name), "plastic")


def imported(source: Source) -> bpy.types.Object:
    """The car as one mesh, lying along X. In a file with several cars the wheels near it still come with it."""
    known = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(FOLDER / f"{source.uid}.glb"))
    new = [o for o in bpy.data.objects if o not in known]
    meshes = [o for o in new if o.type == "MESH"]
    body = [o for o in meshes if o.name.startswith(source.car)]
    ahead = body[0].matrix_world.to_3x3() @ Vector((1, 0, 0))
    level = Matrix.Rotation(-math.atan2(ahead.y, ahead.x), 4, "Z")
    for o in meshes:  # each where it stands, with no parent
        at = level @ o.matrix_world
        o.data = o.data.copy()
        o.data.transform(at)
        o.parent, o.matrix_world = None, Matrix()
    points = np.concatenate([np.array([v.co for v in o.data.vertices]) for o in body])
    low, high = points.min(0), points.max(0)

    def beside(o: bpy.types.Object) -> bool:
        middle = np.mean([v.co for v in o.data.vertices], axis=0)
        return o.name.startswith("Wheel") and bool(np.all((middle > low)[:2] & (middle < high)[:2]))
    wanted = body + [o for o in meshes if o not in body and beside(o)]
    for o in new:
        if o not in wanted:
            bpy.data.objects.remove(o)
    ob = one(wanted)
    if high[1] - low[1] > high[0] - low[0]:
        ob.data.transform(Matrix.Rotation(-math.pi / 2, 4, "Z"))
    return ob


def finished(ob: bpy.types.Object, source: Source) -> None:
    """Turn the nose to +X, which the red lamps tell, and give each face its finish's slot (kit.SLOTS)."""
    me = ob.data
    kinds = [kind_of(m, source.made) for m in me.materials]
    pictures = [pixels(m) if k in ("lamps", "dark", "sheet") else None for m, k in zip(me.materials, kinds)]
    uv = me.uv_layers.active
    colours = {}
    for poly in me.polygons:
        picture = pictures[poly.material_index]
        if picture is None:
            continue
        spots = INSIDE @ np.array([uv.data[i].uv for i in poly.loop_indices]) % 1
        rows, columns = picture.shape[:2]
        colours[poly.index] = picture[(spots[:, 1] * rows).astype(int) % rows, (spots[:, 0] * columns).astype(int) % columns]
    means = {i: c.mean(0) for i, c in colours.items()}
    red = [poly.center.x * poly.area for poly in me.polygons if kinds[poly.material_index] == "lamps" and means[poly.index][0] > max(.05, 8 * means[poly.index][1])]
    if sum(red) > 0:
        me.transform(Matrix.Rotation(math.pi, 4, "Z"))
        me.update()
    slots, high = [], max(v.co.z for v in me.vertices)
    for poly in me.polygons:
        kind, (x, _, z) = kinds[poly.material_index], poly.center
        if kind == "glass" and z < high * LAMPS_UNDER and abs(x) > source.length * LAMPS_FROM:
            kind = "drop"  # the clear cover over a lamp
        if source.gate and kind == "sheet" and poly.normal.x < -.8 and x < -.44 * source.length and .4 * high < z < .64 * high:
            kind = "paint"
        if source.skirt and kind == "sheet" and poly.normal.z > -.6 and z < SKIRT * high:
            kind = "paint"
        slots.append(kind if kind in kit.FINISHES or kind == "drop" else read_finish(kind, colours[poly.index], x, z < high * LOW, source.paint) if poly.index in colours else "plastic")
    me.materials.clear()
    for slot in kit.SLOTS:
        me.materials.append(bpy.data.materials.get(slot) or bpy.data.materials.new(slot))
    me.polygons.foreach_set("material_index", [0 if s == "drop" else kit.SLOTS.index(s) for s in slots])
    dropped = {i for i, s in enumerate(slots) if s == "drop"}
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.index in dropped], context="FACES")
    bm.to_mesh(me)
    bm.free()


def islands(bm: bmesh.types.BMesh) -> list[tuple]:
    """The pieces that hang together: (faces, lowest corner, highest corner)."""
    left, out = set(bm.faces), []
    while left:
        piece, edge = set(), [left.pop()]
        while edge:
            f = edge.pop()
            piece.add(f)
            for near in (g for v in f.verts for g in v.link_faces if g in left):
                left.discard(near)
                edge.append(near)
        points = np.array([v.co for f in piece for v in f.verts])
        out.append((piece, points.min(0), points.max(0)))
    return out


def without_wheels(ob: bpy.types.Object, bare: bool) -> list[tuple]:
    """Take the wheels off. Returns [axle x, radius, outer face y] of the front and the rear pair."""
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=.0005)
    pieces = islands(bm)
    floor, roof = min(low[2] for _, low, _ in pieces), max(high[2] for _, _, high in pieces)
    tyres = [(low, high) for _, low, high in pieces if low[2] < floor + .04 and .45 < high[2] - low[2] < 1.1 and abs((high - low)[0] / (high - low)[2] - 1) < .1]
    gone = [piece for piece, low, high in pieces if any(np.all(low > a - HUB_OUT_M) and np.all(high < b + HUB_OUT_M) for a, b in tyres) or
            bare and low[2] > floor + (roof - floor) * .88 and (high - low)[0] < .6]
    bmesh.ops.delete(bm, geom=[f for piece in gone for f in piece], context="FACES")
    bm.to_mesh(ob.data)
    bm.free()
    out = []
    for ahead in (True, False):
        pair = [(a, b) for a, b in tyres if ((a + b)[0] > 0) == ahead]
        out.append(tuple(float(np.median(v)) for v in ([(a + b)[0] / 2 for a, b in pair], [(b - a)[2] / 2 for a, b in pair], [max(abs(a[1]), abs(b[1])) for a, b in pair])))
    return out


def ways() -> list[Vector]:
    """Directions spread evenly over the sky and down to LOWEST_DEG under the horizon."""
    out, low = [], math.sin(math.radians(LOWEST_DEG))
    for k in range(LOOKS):
        z = low + (1 - low) * (k + .5) / LOOKS
        turn = k * math.pi * (3 - math.sqrt(5))
        out.append(Vector((math.cos(turn) * math.sqrt(1 - z * z), math.sin(turn) * math.sqrt(1 - z * z), z)))
    return out


def covered(bm: bmesh.types.BMesh) -> list:
    """Faces that lie right under others that face the same way: the two would flicker. Of two in one place the later stays."""
    bm.normal_update()
    bm.faces.index_update()
    bm.faces.ensure_lookup_table()
    tree, out = BVHTree.FromBMesh(bm), set()
    for f in bm.faces:
        middle = f.calc_center_median()

        def under(p: Vector) -> bool:
            for _, normal, other, away in tree.find_nearest_range(p, COVER_M):
                if other == f.index or bm.faces[other] in out or normal.dot(f.normal) < .98:
                    continue
                height = (bm.faces[other].calc_center_median() - p).dot(f.normal)
                beside = math.sqrt(max(0, away * away - height * height))
                if beside < .0005 and (height > .0001 or abs(height) <= .0001 and other > f.index):
                    return True
            return False
        if all(under(p) for p in (middle, *(v.co * .8 + middle * .2 for v in f.verts))):
            out.add(f)
    return list(out)


def outside_only(ob: bpy.types.Object) -> None:
    """Leave out what cannot be seen, and turn the rest to face the side it is seen from."""
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.triangulate(bm, faces=bm.faces)
    bm.normal_update()
    tree, looks = BVHTree.FromBMesh(bm), ways()
    gone, turned = [], []
    for f in bm.faces:
        middle = f.calc_center_median()
        spots = [middle, *(v.co * .8 + middle * .2 for v in f.verts)]

        def seen(side: float) -> int:
            n = f.normal * side
            return sum(tree.ray_cast(p + n * .0015, d)[0] is None for d in looks if d.dot(n) > .05 for p in spots)
        front, back = seen(1), seen(-1)
        if front + back < 3:
            gone.append(f)
        elif back > front:
            turned.append(f)
    bmesh.ops.reverse_faces(bm, faces=turned)
    bmesh.ops.delete(bm, geom=gone, context="FACES")
    bmesh.ops.delete(bm, geom=covered(bm), context="FACES")
    bm.to_mesh(ob.data)
    bm.free()


def under_sills(ob: bpy.types.Object) -> None:
    """Take off what hangs under the sills and the bumpers: exhaust pipes and scraps of floor, of which thinning leaves shards."""
    points = np.array([v.co for v in ob.data.vertices])
    (front, r, _), (rear, q, _) = ob["set"][:3], ob["set"][3:]
    nose, tail, half = points[:, 0].max(), points[:, 0].min(), np.abs(points[points[:, 2] < .8, 1]).max()
    bm = bmesh.new()
    bm.from_mesh(ob.data)

    def sill(x: float) -> float:
        cut = [a.co.lerp(b.co, (x - a.co.x) / (b.co.x - a.co.x)) for a, b in (e.verts for e in bm.edges) if (a.co.x - x) * (b.co.x - x) < 0]
        return min((p.z for p in cut if abs(p.y) > .8 * half), default=0.0)
    middle = float(np.median([sill(x) for x in np.linspace(rear + 1.4 * q, front - 1.4 * r, 9)]))
    for start, end, level in ((rear, front, middle), (front, nose + 1, points[points[:, 0] > nose - .25, 2].min()), (tail - 1, rear, points[points[:, 0] < tail + .25, 2].min())):
        low = [f for f in bm.faces if start <= f.calc_center_median().x < end and min(v.co.z for v in f.verts) < level - .002 and max(abs(v.co.y) for v in f.verts) < .8 * half]
        bmesh.ops.bisect_plane(bm, geom=low + list({e for f in low for e in f.edges}) + list({v for f in low for v in f.verts}), plane_co=(0, 0, level), plane_no=(0, 0, 1))
        bmesh.ops.delete(bm, geom=[f for f in bm.faces if start <= f.calc_center_median().x < end and f.calc_center_median().z < level - .001 and max(abs(v.co.y) for v in f.verts) < .8 * half], context="FACES")
    bmesh.ops.triangulate(bm, faces=bm.faces)
    bm.to_mesh(ob.data)
    bm.free()


def arches(bm: bmesh.types.BMesh, places: list, count: int) -> set:
    """The points on the edge of each wheel arch and at the ends of the sills, `count` of them spread round it: for each direction from the axle the nearest
    point of the side."""
    out = set()
    bm.normal_update()
    sides = {v for f in bm.faces if abs(f.normal.y) > .5 for v in f.verts}
    for x, radius, outer in (places[:3], places[3:]):
        for side in (1, -1):
            nearest = {}
            for v in sides:
                along, up = v.co.x - x, v.co.z - radius
                far = math.hypot(along, up)
                if v.co.y * side < outer - .08 or not radius + TURNS_M < far < 1.45 * radius or up < -.6 * radius:
                    continue
                way = round((math.atan2(up, along) + math.pi / 2) % (2 * math.pi) / (2 * math.pi) * count * 1.5)
                if way not in nearest or far < nearest[way][0]:
                    nearest[way] = far, v
            out |= {v for _, v in nearest.values()}
            # and the ends of the sill, or a coarse one runs aslant from arch to arch
            ahead = 1 if x < 0 else -1  # the way from this axle to the other
            sill = [v for v in sides if v.co.y * side > outer - .25 and .9 * radius < (v.co.x - x) * ahead < 2.5 * radius]
            if sill:
                lowest = min(v.co.z for v in sill)
                out.add(min(sill, key=lambda v: 3 * (v.co.z - lowest) + (v.co.x - x) * ahead))
    return out


def clear_of_wheels(ob: bpy.types.Object, places: list) -> None:
    """Move the points that the sim would turn with a wheel out of its space, the shorter way: from the axle, or in."""
    for v in ob.data.vertices:
        for x, radius, outer in (places[:3], places[3:]):
            along, up = v.co.x - x, v.co.z - radius
            far, inner = math.hypot(along, up), outer - TYRE_WIDTH_M - TURNS_M
            if far > radius + TURNS_M or abs(v.co.y) < inner:
                continue
            out = (radius + TURNS_M + .001) / max(far, .001)
            if up > -.5 * radius and radius + TURNS_M - far < abs(v.co.y) - inner:
                v.co.x, v.co.z = x + along * out, radius + up * out
            else:
                v.co.y = math.copysign(inner - .001, v.co.y)
    ob.data.update()


def strays(source: bpy.types.Object, thin: bpy.types.Object, limit: float) -> list:
    """Triangles of the thinned body whose middle, or the middle of an edge, lies farther than `limit` from the model's surface."""
    tree = BVHTree.FromPolygons([v.co for v in source.data.vertices], [p.vertices for p in source.data.polygons])
    out = []
    for p in thin.data.polygons:
        ends = [thin.data.vertices[i].co for i in p.vertices]
        off = max(tree.find_nearest(q)[3] for q in (p.center, *((a + b) / 2 for a, b in zip(ends, ends[1:] + ends[:1]))))
        if off > limit:
            out.append((round(off, 3), p.index, tuple(round(v, 2) for v in p.center)))
    return sorted(out, reverse=True)


def thinned(ob: bpy.types.Object, budget: int, grade: str, places: list) -> None:
    """Merge what is flat, then take triangles out until the mesh is within its budget (thin_mesh.mjs). The wheel arches' edges stay."""
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=WELDED_M[grade])
    bmesh.ops.dissolve_limit(bm, angle_limit=math.radians(MERGED_DEG[grade]), verts=bm.verts, edges=bm.edges, delimit={"MATERIAL"})
    bmesh.ops.triangulate(bm, faces=bm.faces)
    points, faces = {}, []  # a point once for each finish that meets there
    for f in bm.faces:
        faces += [points.setdefault((v.index, f.material_index), len(points)) for v in f.verts]
    bm.verts.ensure_lookup_table()
    corners = [tuple(bm.verts[v].co) for v, _ in points]
    held = {v.index for v in arches(bm, places, ARCH_POINTS[grade])}
    slots = [slot for _, slot in points]
    if len(bm.faces) > budget:
        with tempfile.TemporaryDirectory() as folder:
            source, target = Path(folder) / "in.json", Path(folder) / "out.json"
            colours = [c for slot in slots for c in (kit.FINISHES[kit.SLOTS[slot]][0])]
            source.write_text(json.dumps({"positions": [c for p in corners for c in p], "colours": colours, "indices": faces, "triangles": budget,
                                          "locked": [i for i, (v, _) in enumerate(points) if v in held]}))
            subprocess.run(["node", str(THINNER), str(source), str(target)], check=True)
            faces = json.loads(target.read_text())
    bm.free()
    materials = list(ob.data.materials)
    ob.data = bpy.data.meshes.new(ob.name)
    ob.data.from_pydata(corners, [], [faces[i:i + 3] for i in range(0, len(faces), 3)])
    for m in materials:
        ob.data.materials.append(m)
    ob.data.polygons.foreach_set("material_index", [slots[i] for i in faces[::3]])
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=.0001)
    bm.to_mesh(ob.data)
    bm.free()


def one(objects: list[bpy.types.Object]) -> bpy.types.Object:
    bpy.ops.object.select_all(action="DESELECT")
    for o in objects:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]
    bpy.ops.object.join()
    return objects[0]


def seams(ob: bpy.types.Object, doors: tuple) -> None:
    """Cut the upright gaps round the doors into the painted sides."""
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    paint, seal = kit.SLOTS.index("paint"), kit.SLOTS.index("seal")
    side = lambda f: f.material_index == paint and abs(f.normal.y) > .55  # noqa: E731
    for x in doors:
        for edge in (x - SEAM_M / 2, x + SEAM_M / 2):
            faces = [f for f in bm.faces if side(f) and min(v.co.x for v in f.verts) < edge < max(v.co.x for v in f.verts)]
            bmesh.ops.bisect_plane(bm, geom=faces + list({e for f in faces for e in f.edges}) + list({v for f in faces for v in f.verts}), plane_co=(edge, 0, 0), plane_no=(1, 0, 0))
        for f in bm.faces:
            if side(f) and all(abs(v.co.x - x) < SEAM_M for v in f.verts):
                f.material_index = seal
    bm.to_mesh(ob.data)
    bm.free()


def plates(ob: bpy.types.Object, soup: Soup) -> None:
    """A number plate on the flattest place in the middle of each bumper."""
    tree = BVHTree.FromPolygons([v.co for v in ob.data.vertices], [p.vertices for p in ob.data.polygons])
    tall = max(v.co.z for v in ob.data.vertices)
    for sign in (1, -1):
        def depth(y: float, z: float) -> float:
            hit = tree.ray_cast(Vector((9 * sign, y, z)), Vector((-sign, 0, 0)))[0]
            return hit.x * sign if hit else 0.0
        best = None
        for z in np.arange(.28, min(1.05, tall * .62), .02):
            depths = [depth(y, z + up) for y in (-.5 * PLATE_WIDE_M, 0, .5 * PLATE_WIDE_M) for up in (0, .5 * PLATE_TALL_M, PLATE_TALL_M)]
            bent = max(depths) - min(depths)
            if bent < PLATE_BENT_M and (best is None or bent < best[0]):
                best = bent, max(depths), z
        if best:
            plate(soup, sign * (best[1] + .004), best[2] + .013, sign)


def corner_markers(ob: bpy.types.Object) -> None:
    """Keep the amber of each front lamp to its outer corner and make the rest clear. The models' turn signals fill up to half
    of the lamp, which made the whole headlamp look orange in the sun."""
    amber, clear = kit.SLOTS.index("amber"), kit.SLOTS.index("lamp")
    lens = {amber, clear, kit.SLOTS.index("beam")}
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    for side in (1, -1):
        way = Vector((-1, side, 0)).normalized()  # out and back round the corner
        lamp = [f for f in bm.faces if f.material_index in lens and f.calc_center_median().x > 0 and f.calc_center_median().y * side > 0]
        signal = [f for f in lamp if f.material_index == amber]
        wanted = min(MARKER_M2, MARKER_SHARE * sum(f.calc_area() for f in lamp))
        if sum(f.calc_area() for f in signal) <= wanted:
            continue
        spots = sorted(((way.dot(sum((v.co * w for v, w in zip(f.verts, share)), Vector())), f.calc_area() / len(INSIDE)) for f in signal for share in INSIDE.tolist()), reverse=True)
        kept, cut = 0.0, spots[0][0]
        for cut, area in spots:
            kept += area
            if kept >= wanted:
                break
        parts = bmesh.ops.bisect_plane(bm, geom=signal + list({e for f in signal for e in f.edges}) + list({v for f in signal for v in f.verts}), plane_co=way * cut, plane_no=way)
        for f in parts["geom"]:
            if isinstance(f, bmesh.types.BMFace) and way.dot(f.calc_center_median()) < cut:
                f.material_index = clear
    bmesh.ops.triangulate(bm, faces=bm.faces)
    bm.to_mesh(ob.data)
    bm.free()


def lamp_sizes(ob: bpy.types.Object) -> dict:
    """For each kind of lit lamp, end and side of the car: its area, its lowest and highest corner, and the height of its middle."""
    out = {}
    for lit in LIT:
        for ahead, left in ((a, b) for a in (1, -1) for b in (1, -1)):
            faces = [p for p in ob.data.polygons if kit.SLOTS[p.material_index] in lit and p.center.x * ahead > 0 and p.center.y * left > 0]
            if faces:
                corners = np.array([ob.data.vertices[v].co for p in faces for v in p.vertices])
                area = sum(p.area for p in faces)
                out[lit[0], ahead, left] = area, corners.min(0), corners.max(0), sum(p.area * p.center.z for p in faces) / area
    return out


def lamps_again(before: bpy.types.Object, after: bpy.types.Object, soup: Soup) -> None:
    """A flat lamp for each one that thinning has taken most of, so that every car keeps two white and two red lights at night.
    It lies on the thinned body, as far out as the body still faces the way the car goes: a lamp that ran round the corner would stick out past it."""
    left = lamp_sizes(after)
    body = BVHTree.FromPolygons([v.co for v in after.data.vertices], [p.vertices for p in after.data.polygons])
    for (finish, ahead, side), (area, low, high, middle) in lamp_sizes(before).items():
        if (finish, ahead, side) in left and left[finish, ahead, side][0] > area * LAMP_LEFT:
            continue
        end = high[0] if ahead > 0 else low[0]
        near, far = sorted((abs(low[1]), abs(high[1])))

        def on_body(y: float, z: float, ahead: int = ahead, side: int = side) -> Vector | None:
            hit = body.ray_cast(Vector((ahead * 9, side * y, z)), Vector((-ahead, 0, 0)))[0]
            return hit and hit + Vector((ahead * LAMP_OUT_M, 0, 0))
        for outer in np.arange(far, near, -.01):
            inner = max(near, outer - LAMP_WIDE_M)
            half = min(high[2] - low[2], area / max(outer - inner, .08)) / 2  # as large as the lamp was, where it was mostly
            corners = [on_body(y, z) for y, z in ((inner, middle - half), (outer, middle - half), (outer, middle + half), (inner, middle + half))]
            if all(c and abs(c.x - end) < LAMP_BENT_M for c in corners):
                soup.face(corners[::ahead * side], finish)
                break
        else:
            raise ValueError(f"no place on {after.name} for its {finish} lamp")


def whole(name: str) -> bpy.types.Object:
    """The model at its true size and place without its wheels, with its finishes and only what can be seen of it."""
    source = SOURCES[name]
    ob = imported(source)
    points = np.array([v.co for v in ob.data.vertices])
    low, high = points.min(0), points.max(0)
    size = source.length / (high - low)[0]
    ob.data.transform(Matrix.Scale(size, 4) @ Matrix.Translation(Vector((-(low[0] + high[0]) / 2, -(low[1] + high[1]) / 2, -low[2]))))
    ob.data.update()
    finished(ob, source)
    wheels = without_wheels(ob, source.bare)
    ob["set"] = [v for pair in wheels for v in pair]
    before = len(ob.data.polygons)
    outside_only(ob)
    under_sills(ob)
    corner_markers(ob)
    box = [round(v, 2) for v in ob.dimensions]
    print(f"[road_vehicle_ready] {name}: {before} faces, {len(ob.data.polygons)} of them seen; {box} m; wheels {[tuple(round(v, 3) for v in w) for w in wheels]}")
    return ob


def ready(name: str, grade: str) -> list[bpy.types.Object]:
    """The parts of a vehicle as objects, ready to join (build_road_vehicles.py)."""
    source = SOURCES[name]
    ob = bpy.data.objects.get(f"ready_{name}")
    if ob is None:
        ob = whole(name)
        ob.name = f"ready_{name}"
    body = ob.copy()
    body.data = ob.data.copy()
    bpy.context.scene.collection.objects.link(body)
    soup, places = Soup(), list(ob["set"])
    for x, radius, outer in (places[:3], places[3:]):
        wheel(soup, x, outer, radius, TYRE_WIDTH_M, grade, source.rim)
    if grade == "close":
        plates(ob, soup)
    wheels = soup.to_object("wheels")
    turning = sum(len(p.vertices) - 2 for p in wheels.data.polygons)
    cuts = 220 if grade == "close" and source.doors else 0
    budget = MID[name] + INNER_SIDES if grade == "mid" else CLOSE
    thinned(body, budget - turning - cuts - (SPARE if grade == "mid" else 0), grade, places)
    if cuts:
        seams(body, source.doors)
    clear_of_wheels(body, places)
    far = strays(ob, body, STRAYS_M[grade])
    print(f"[road_vehicle_ready] {name} {grade}: {len(far)} panels stray from the model: {far[:4]}")
    parts, lost = [body, wheels], Soup()
    lamps_again(ob, body, lost)
    return parts + ([lost.to_object("lamps")] if lost.faces else [])
