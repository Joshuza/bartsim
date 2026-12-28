"""BART's blue milepost plates: three rows of white lettering on a small sign standing square to the wall, facing the
train. In the open they stand on a short post past the third rail. pipeline/place_mileposts.py works out where each one hangs and what it says.

    blender --background --python blender/build_mileposts.py

Writes assets/sf/mileposts/mileposts_<part>.glb, each listed in assets/sf/models.d/. The plates of both tracks share
one piece per 250 m, with its s0 and s1, so the sim draws only the near ones. All the lettering is one small picture
drawn here; no photograph is used.

Seen in the films (data/reference/mileposts): blue plate with rounded corners, white highway lettering that nearly
fills the width, two bent white brackets on the wall side. The paint throws a train's lights straight back, so from
the cab the far ones are the brightest things in a dark tunnel. The sim's lamps do not do that; a glow stands in for it.
"""
import json
import math
import struct
import sys
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))  # Blender does not put the script's folder on the path
from plate_lettering import CELL_H, CELL_W, draw_glyph, strokes  # noqa: E402

SF = Path(__file__).resolve().parent.parent / "assets" / "sf"
PIECE_M = 250.0
# name, s from, s to, and whether only the Red Line runs there
PARTS = [("millbrae", -18500, -16500, True), ("peninsula", -14250, -5250, True), ("colma_box", -3800, -3600, True), ("san_francisco", -250, 10500, False),
         ("tube", 10500, 18000, False), ("oakland", 21250, 23500, True), ("berkeley", 27250, 32500, True)]
# The plates in the open, lit by the day as the track is. The Yellow Line shares the track from Daly City to
# West Oakland.
OPEN_PARTS = [("open_millbrae", -18600, -15600, True), ("open_peninsula", -15600, -250, True),
              ("open_daly_city_to_west_oakland", -250, 21438, False), ("open_east_bay", 21438, 43000, True)]

# The three rows: the middle of each above the middle of the plate, the height of its cells and the width of one.
# [FILM] measured on 7.62 M2, 8.06 M2 and 9.68 M2: figures 0.26 of the plate's height, the track's name 0.2.
ROWS = ((0.222, 0.180, 0.127), (-0.028, 0.180, 0.127), (-0.241, 0.142, 0.102))
CORNER_M, THICK_M = 0.018, 0.012
STRAP_UP, STRAP_TALL, STRAP_THICK, STRAP_LAP = (0.15, -0.15), 0.035, 0.014, 0.035
POST_M, POST_DOWN_M = 0.06, 0.45  # [FILM] a thin square post behind the plate, into the trackbed under the rail (ASSUMED depth)

# The picture: 64 x 92 pixel cells, eight in a row, two rows, and plain patches below them.
SHEET_W, SHEET_H = 512, 256
GLYPHS = "0123456789MWCR"
BLUE, WHITE, STEEL, DARK = (6, 92, 196), (240, 244, 246), (186, 188, 186), (26, 27, 29)  # sRGB
PATCHES = {"blue": (32, 228), "steel": (224, 228), "dark": (416, 228)}  # a pixel in the middle of each
GLOW = 1.3  # times the picture; the sim takes 0.8 of it in tunnels (MODELS.emissiveScale)

# ---------------------------------------------------------------------------- lettering


def lettering() -> np.ndarray:
    """The whole picture, sRGB 0 to 1, top row first."""
    sheet = np.ones((SHEET_H, SHEET_W, 1)) * np.array(BLUE)
    for k, lines in enumerate(strokes()[g] for g in GLYPHS):
        top, left = k // 8 * CELL_H, k % 8 * CELL_W
        ink = draw_glyph(lines)[..., None]
        sheet[top:top + CELL_H, left:left + CELL_W] += ink * (np.array(WHITE) - BLUE)
    sheet[2 * CELL_H:, SHEET_W // 4:] = STEEL
    sheet[2 * CELL_H:, 5 * SHEET_W // 8:] = DARK
    return sheet / 255


def material() -> bpy.types.Material:
    image = bpy.data.images.new("milepost_lettering", SHEET_W, SHEET_H, alpha=False)
    pixels = np.ones((SHEET_H, SHEET_W, 4), np.float32)
    pixels[..., :3] = lettering()[::-1]
    image.pixels.foreach_set(pixels.ravel())
    image.pack()
    mat = bpy.data.materials.new("milepost_plate")
    mat.use_nodes = True
    shader = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    picture = mat.node_tree.nodes.new("ShaderNodeTexImage")
    picture.image = image
    mat.node_tree.links.new(picture.outputs["Color"], shader.inputs["Base Color"])
    mat.node_tree.links.new(picture.outputs["Color"], shader.inputs["Emission Color"])
    shader.inputs["Emission Strength"].default_value = GLOW
    shader.inputs["Roughness"].default_value = 0.5
    mat.use_backface_culling = True
    return mat


# ---------------------------------------------------------------------------- shapes


class Piece:
    """Faces of one stretch of line, each corner with its place in the picture."""

    def __init__(self, origin: np.ndarray) -> None:
        self.bm, self.origin = bmesh.new(), origin
        self.uv = self.bm.loops.layers.uv.new("UVMap")

    def face(self, corners: list[np.ndarray], uvs: list[tuple[float, float]] | str) -> None:
        if isinstance(uvs, str):
            uvs = [(PATCHES[uvs][0] / SHEET_W, 1 - PATCHES[uvs][1] / SHEET_H)] * len(corners)
        made = self.bm.faces.new([self.bm.verts.new(Vector(c - self.origin)) for c in corners])
        for loop, uv in zip(made.loops, uvs):
            loop[self.uv].uv = uv


def outline(wide: float, tall: float) -> list[tuple[float, float]]:
    """The plate's edge with its rounded corners, anticlockwise from the right-hand side."""
    x, y = wide / 2 - CORNER_M, tall / 2 - CORNER_M
    return [p for cx, cy, a in ((x, y, 0), (-x, y, 90), (-x, -y, 180), (x, -y, 270))
            for p in [(cx + CORNER_M * math.cos(math.radians(a + d)), cy + CORNER_M * math.sin(math.radians(a + d))) for d in (0, 30, 60, 90)]]


def lettered_face(piece: Piece, at, rows: list[str], wide: float, tall: float) -> None:
    """One face: at(x, y) is the place x right and y up of the plate's middle, seen from in front. Cells and the plain
    blue between them share every corner, so no seam can open up."""
    rim = outline(wide, tall)
    edge = [p for p in rim if p[1] > ROWS[0][0] + ROWS[0][1] / 2 + 1e-6]  # the plate's top edge, right to left
    for text, (middle, high, cell) in zip(rows, ROWS):
        top, low = middle + high / 2, middle - high / 2
        cuts = [(k - len(text) / 2) * cell for k in range(len(text) + 1)]
        cuts = [-wide / 2] * (cuts[0] > -wide / 2 + 1e-6) + cuts + [wide / 2] * (cuts[-1] < wide / 2 - 1e-6)
        blue_strip(piece, at, [(x, top) for x in cuts], edge[::-1])
        first = (len(cuts) - 1 - len(text)) // 2
        for k, (x0, x1) in enumerate(zip(cuts, cuts[1:])):
            corners = [at(x0, low), at(x1, low), at(x1, top), at(x0, top)]
            piece.face(corners, glyph_uv(text[k - first]) if 0 <= k - first < len(text) else "blue")
        edge = [(x, low) for x in cuts[::-1]]
    blue_strip(piece, at, [p for p in rim if p[1] < low - 1e-6], edge[::-1])


def blue_strip(piece: Piece, at, below: list[tuple[float, float]], above: list[tuple[float, float]]) -> None:
    """Plain blue between two lines of points, both left to right, in triangles that each have a corner on both lines."""
    i = j = 0
    while i < len(below) - 1 or j < len(above) - 1:
        step_below = j == len(above) - 1 or (i < len(below) - 1 and below[i + 1][0] <= above[j + 1][0])
        ahead = below[i + 1] if step_below else above[j + 1]
        piece.face([at(*below[i]), at(*ahead), at(*above[j])], "blue")
        i, j = i + step_below, j + (not step_below)


def glyph_uv(character: str) -> list[tuple[float, float]]:
    """A character's cell in the picture, anticlockwise from the lower left."""
    row, column = divmod(GLYPHS.index(character), 8)
    u0, u1 = column * CELL_W / SHEET_W, (column + 1) * CELL_W / SHEET_W
    v1, v0 = 1 - row * CELL_H / SHEET_H, 1 - (row + 1) * CELL_H / SHEET_H
    return [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]


def add_plate(piece: Piece, p: dict, wide: float, tall: float) -> None:
    ahead, up = np.array([*p["ahead"], 0.0]), np.array([0, 0, 1.0])
    right = np.array([ahead[1], -ahead[0], 0])
    side = -p["side"]  # 1 for a plate on the right
    middle = np.array(p["at"]) + right * side * (p["edge"] - wide / 2) + up * p["up"]

    def front(x: float, y: float) -> np.ndarray:
        return middle + right * x + up * y

    def back(x: float, y: float) -> np.ndarray:
        return middle - right * x + up * y + ahead * THICK_M

    lettered_face(piece, front, p["rows"], wide, tall)
    if p["both_faces"]:
        lettered_face(piece, back, p["rows"], wide, tall)
    else:
        piece.face([back(*q) for q in outline(wide, tall)], "dark")
    rim = outline(wide, tall)
    for a, b in zip(rim, rim[1:] + rim[:1]):
        piece.face([front(*b), front(*a), front(*a) + ahead * THICK_M, front(*b) + ahead * THICK_M], "steel")
    if p.get("post"):
        post(piece, middle + ahead * (THICK_M + POST_M / 2), -tall / 2 + 0.02, -p["up"] - POST_DOWN_M, right, ahead)
        return
    inner = wide / 2 - STRAP_LAP
    for y, wall in zip(STRAP_UP, p.get("brackets", [p["wall"]] * 2)):
        outer = wall - p["edge"] + wide / 2 + 0.03  # from the plate's face to inside the wall
        strap(piece, lambda x, h, d: middle + right * side * x + up * (y + h) + ahead * (d - STRAP_THICK), inner, outer, side)


def post(piece: Piece, middle: np.ndarray, top: float, bottom: float, right: np.ndarray, ahead: np.ndarray) -> None:
    """The post a plate stands on in the open: a square steel bar from behind the plate down into the trackbed."""
    h, up = POST_M / 2, np.array([0, 0, 1.0])
    ring = [right * x + ahead * y for x, y in ((-h, -h), (h, -h), (h, h), (-h, h))]
    for a, b in zip(ring, ring[1:] + ring[:1]):
        piece.face([middle + a + up * bottom, middle + b + up * bottom, middle + b + up * top, middle + a + up * top], "steel")
    piece.face([middle + c + up * top for c in ring], "steel")


def strap(piece: Piece, at, x0: float, x1: float, side: int) -> None:
    """One bracket: a flat bar lapping over the plate's face, as in the film, and into the wall."""
    h, t = STRAP_TALL / 2, STRAP_THICK
    faces = [[(x0, -h, 0), (x1, -h, 0), (x1, h, 0), (x0, h, 0)], [(x1, -h, t), (x0, -h, t), (x0, h, t), (x1, h, t)],
             [(x0, h, 0), (x1, h, 0), (x1, h, t), (x0, h, t)], [(x0, -h, t), (x1, -h, t), (x1, -h, 0), (x0, -h, 0)],
             [(x0, -h, t), (x0, -h, 0), (x0, h, 0), (x0, h, t)]]
    for f in faces:
        piece.face([at(*c) for c in (f if side > 0 else f[::-1])], "steel")


# ---------------------------------------------------------------------------- files


def build_piece(name: str, plates: list[dict], s0: float, size: tuple[float, float], mat: bpy.types.Material) -> bpy.types.Object:
    piece = Piece(np.round(np.array(plates[0]["at"])))
    for p in plates:
        add_plate(piece, p, *size)
    bmesh.ops.remove_doubles(piece.bm, verts=piece.bm.verts, dist=1e-5)
    mesh = bpy.data.meshes.new(name)
    piece.bm.to_mesh(mesh)
    piece.bm.free()
    mesh.materials.append(mat)
    obj = bpy.data.objects.new(name, mesh)
    obj.matrix_world = Matrix.Translation(Vector(piece.origin))
    obj["s0"], obj["s1"] = s0, s0 + PIECE_M
    bpy.context.scene.collection.objects.link(obj)
    return obj


def export(objs: list[bpy.types.Object], path: Path) -> None:
    for o in bpy.context.scene.objects:
        o.select_set(o in objs)
    bpy.context.view_layer.objects.active = objs[0]
    path.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.export_scene.gltf(filepath=str(path), export_format="GLB", use_selection=True, export_yup=True, export_extras=True,
                              export_image_format="AUTO", export_animations=False, export_cameras=False, export_lights=False)
    raw = path.read_bytes()
    gltf = json.loads(raw[20:20 + struct.unpack_from("<I", raw, 12)[0]])
    assert all({"s0", "s1"} <= n.get("extras", {}).keys() for n in gltf["nodes"]), "a piece lost its s0 and s1"
    assert len(gltf["materials"]) == len(gltf["images"]) == 1
    strength = gltf["materials"][0]["extensions"]["KHR_materials_emissive_strength"]["emissiveStrength"]
    assert abs(strength - GLOW) < 1e-4
    tris = sum(gltf["accessors"][p["indices"]]["count"] // 3 for m in gltf["meshes"] for p in m["primitives"])
    print(f"wrote {path.name}: {len(raw) / 1e3:.0f} kB, {len(gltf['nodes'])} pieces, {tris:,} triangles")


def main() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    given = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    root = Path(given[0]) if given else SF  # another folder, for a trial
    plan = json.loads((root / "mileposts.json").read_text())
    mat, size, placed = material(), (plan["wide"], plan["tall"]), 0
    parts = [(*part, "tunnel", False) for part in PARTS] + [(*part, "track", True) for part in OPEN_PARTS]
    for part, lo, hi, red_only, kind, in_the_open in parts:
        pieces: dict[float, list[dict]] = {}
        for p in plan["plates"]:
            if lo <= p["s"] < hi and p.get("open", False) == in_the_open and (p["track"] == "millbrae") == (part.endswith("millbrae")):
                pieces.setdefault(p["s"] // PIECE_M * PIECE_M, []).append(p)
        placed += sum(map(len, pieces.values()))
        objs = [build_piece(f"mileposts_s{s0:.0f}", plates, s0, size, mat) for s0, plates in sorted(pieces.items())]
        export(objs, root / "mileposts" / f"mileposts_{part}.glb")
        entry = {"url": f"sf/mileposts/mileposts_{part}.glb", "kind": kind, "s0": min(pieces), "s1": max(pieces) + PIECE_M,
                 **({"route": "red"} if red_only else {})}
        (root / "models.d").mkdir(exist_ok=True)
        (root / "models.d" / f"mileposts_{part}.json").write_text(json.dumps(entry) + "\n")
    assert placed == len(plan["plates"]), "a plate lies outside every part"


if __name__ == "__main__":
    main()
