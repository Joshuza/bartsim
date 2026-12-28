"""the far world's trees as two crossed picture cards and a flat one, painted from the near trees' own leaves.

The far tree files (assets/sf/far_world/trees_*.glb and assets/sf/ground_red/far_trees_skirt.glb) each hold one small tree
mesh that the graphics card draws once for every tree in the file. It was a solid crown, 26 triangles with its trunk or 8
without; from a kilometre off, a row of them read as green gems on sticks beside the near trees' real leaves (menu film,
59.4 s). Here each tree becomes two upright cards crossed at right angles and a flat one across its crown, 6 triangles, showing
one picture of a crown:
clusters cut from the near street trees' leaf picture (data/above_ground/tex/leaf_street.png, as blender/above_ground_trees.py
uses it) round a dense core, so its outline is uneven, shaded darker toward its foot and in patches, on a trunk of their bark.
The material is a cut-out named far_tree_leaf, so the sim treats it as the near leaves are treated: the same paint gain and
light through the leaves (sim/src/config.js paintGain, models.js softCutouts). The trees' places, sizes and turns are copied
byte for byte.

    python3 pipeline/far_tree_cards.py OUT_FOLDER MODEL.glb ...   writes the changed copies into OUT_FOLDER (it may be the models' own)
    python3 pipeline/far_tree_cards.py picture OUT.png             writes the card's picture alone, to look at
    python3 pipeline/far_tree_cards.py                             checks itself

blender/build_far_trees.py and build_far_world.py run it on every tree file they export (to_cards), as Blender's own
Python has no OpenCV or Pillow. A model must come as Blender exports it, with its vertex colours (COLOR_0).
"""
import io
import json
import struct
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
from glb_file import read_glb  # noqa: E402

LEAVES = ROOT / "data/above_ground/tex/leaf_street.png"
SIZE = 256              # the picture's side in pixels: a far tree is at most some 60 px tall on screen (12 m at 150 m)
FOOT, TOP = -0.12, 1.0  # the card's bottom and top, in units of the tree's height: its trunk sinks into the ground as before
CROWN_FOOT = 0.25       # where the crown starts, as on the solid tree (blender/build_far_trees.py FAR_TREE)
TRUNK_HALF = 0.035      # the trunk's half width, of the card's: the solid tree's TRUNK_R of 0.07 of the crown's radius
SHADE = (0.5, 0.86)     # the crown's foot to its top, times the leaves' colour: in the menu film's Oakland view (14:11)
                        # the first cards came out 0.32 to 0.38 light against the near trees' 0.18 to 0.28, haze included
GREY = 0.25             # how far the leaves' colour goes towards its own grey, for the near trees' duller green
PATCHES = (0.78, 1.12)  # darker and lighter patches in the crown (ASSUMED)
CLUSTERS = 16           # leaf clusters round the crown's edge
SEED = 2267
FLAT_Y, FLAT_HALF = 0.7, 0.75  # the flat card: its height, and its half width of the upright cards'
FLAT_U, FLAT_ROWS = 0.38, (0.92, 0.33)  # the part of the picture it shows: across, and the heights it runs between


def row(y: float) -> float:
    """The picture's row of a height on the card, in units of the tree's height: row 0 is the top."""
    return (TOP - y) / (TOP - FOOT) * SIZE


def picture() -> Image.Image:
    """The crown and trunk, as RGBA: leaf clusters round an ellipse of solid leaves, shaded, over a bark trunk."""
    rng = np.random.default_rng(SEED)
    atlas = Image.open(LEAVES).convert("RGBA")
    w, h = atlas.size
    clusters = [atlas.crop(box) for box in ((0, 0, w // 2, h // 2), (w // 2, 0, w, h // 2), (0, h // 2, w // 2, h))]
    solid = atlas.crop((w // 2, h // 2, w // 2 + w * 3 // 8, h)).resize((SIZE, SIZE))
    bark = atlas.crop((w * 7 // 8 + 8, h // 2, w, h)).resize((max(2, round(2 * TRUNK_HALF * SIZE)), SIZE))
    card = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    trunk_top = round(row(CROWN_FOOT + 0.1))
    card.paste(bark.crop((0, 0, bark.width, SIZE - trunk_top)), (SIZE // 2 - bark.width // 2, trunk_top))
    cy, ry = (row(TOP) + row(CROWN_FOOT)) / 2, (row(CROWN_FOOT) - row(TOP)) / 2
    yy, xx = np.mgrid[0:SIZE, 0:SIZE]
    core = ((xx - SIZE / 2) / (SIZE * 0.26)) ** 2 + ((yy - cy) / (ry * 0.6)) ** 2 <= 1
    leaves = np.asarray(solid).copy()
    leaves[..., 3] = np.where(core, 255, 0)
    crown = Image.fromarray(leaves)
    for k in range(CLUSTERS):  # round the edge, a little in, each turned and sized its own way
        a = 2 * np.pi * (k + rng.uniform(-0.3, 0.3)) / CLUSTERS
        size = int(SIZE * rng.uniform(0.28, 0.40))  # small enough to stay inside the picture: a cluster pushed back off its edge makes a straight side
        piece = clusters[k % 3].rotate(rng.uniform(0, 360), resample=Image.BILINEAR).resize((size, size), Image.BILINEAR)
        x = SIZE / 2 + np.cos(a) * SIZE * 0.27 - size / 2
        y = cy + np.sin(a) * ry * 0.42 - size / 2
        crown.alpha_composite(piece, (int(np.clip(x, 0, SIZE - size)), int(np.clip(y, 0, SIZE - size))))
    c = np.asarray(crown).astype(float)
    up = np.clip((row(CROWN_FOOT) - yy) / (row(CROWN_FOOT) - row(TOP)), 0, 1)
    noise = np.asarray(Image.fromarray((rng.random((8, 8)) * 255).astype(np.uint8)).resize((SIZE, SIZE), Image.BICUBIC)) / 255
    light = (SHADE[0] + (SHADE[1] - SHADE[0]) * up) * (PATCHES[0] + (PATCHES[1] - PATCHES[0]) * noise)
    grey = c[..., :3].mean(-1, keepdims=True)
    c[..., :3] = np.clip((c[..., :3] + (grey - c[..., :3]) * GREY) * light[..., None], 0, 255)
    card.alpha_composite(Image.fromarray(c.astype(np.uint8)))
    return bleed(card)


def blur(a: np.ndarray, radius: int) -> np.ndarray:
    return cv2.blur(a.astype(np.float32), (2 * radius + 1, 2 * radius + 1))


def bleed(card: Image.Image) -> Image.Image:
    """The colour of the leaves spread into the clear pixels round them, so the smaller copies the graphics card makes
    for a far tree do not darken its edge with the clear pixels' black."""
    rgba = np.asarray(card).astype(float)
    alpha = rgba[..., 3] / 255
    known = alpha >= 0.5  # a half clear edge pixel carries the black of the clear pixels it was blended with
    rgb = rgba[..., :3] * known[..., None]
    for radius in (2, 4, 8, 16, 32, 64):
        w = blur(known.astype(float), radius)
        spread = np.stack([blur(rgb[..., k] * known, radius) for k in range(3)], -1) / np.maximum(w, 1e-6)[..., None]
        fill = ~known & (w > 1e-6)
        rgb[fill] = spread[fill]
        known = known | fill
    out = np.where(alpha[..., None] >= 0.5, rgba[..., :3], rgb)
    return Image.fromarray(np.concatenate([np.clip(out, 0, 255), rgba[..., 3:]], -1).astype(np.uint8))


def card_mesh() -> tuple:
    """Two upright cards crossed at right angles and a flat one across the crown: (positions, normals, picture places,
    triangles), glTF y up. Seen from high above, the crossed pair alone is a thin plus sign; the flat card, showing the
    middle of the crown, makes it a crown again, and from the side it stands edge on inside the crown.
    Every corner's normal points up, so each card takes the light the ground round it takes, whichever way it is turned."""
    pos, uv = [], []
    for dx, dz in ((1, 0), (0, 1)):
        for side, y in ((-1, FOOT), (1, FOOT), (1, TOP), (-1, TOP)):
            pos.append((side * dx, y, side * dz))
            uv.append(((side + 1) / 2, row(y) / SIZE))
    for sx, sz in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
        pos.append((sx * FLAT_HALF, FLAT_Y, sz * FLAT_HALF))
        uv.append((0.5 + sx * FLAT_U, row(FLAT_ROWS[0] if sz < 0 else FLAT_ROWS[1]) / SIZE))
    tris = [(0, 1, 2), (0, 2, 3), (4, 5, 6), (4, 6, 7), (8, 10, 9), (8, 11, 10)]
    return np.array(pos, float), np.tile([0.0, 1.0, 0.0], (len(pos), 1)), np.array(uv, float), np.array(tris)


def rewrite(path: Path, out_path: Path, png: bytes) -> str:
    gltf, blob = read_glb(path)
    (mesh,) = gltf["meshes"]
    (prim,) = mesh["primitives"]
    old_tris = gltf["accessors"][prim["indices"]]["count"] // 3
    views = gltf["bufferViews"]
    mine = [prim["attributes"][k] for k in ("POSITION", "NORMAL", "COLOR_0")] + [prim["indices"]]
    assert sorted(gltf["accessors"][k]["bufferView"] for k in mine) == [0, 1, 2, 3], f"{path.name}: the mesh is not in the first four views"
    instances = [blob[v.get("byteOffset", 0):v.get("byteOffset", 0) + v["byteLength"]] for v in views[4:]]
    pos, normal, uv, tris = card_mesh()
    parts = [pos.astype("<f4").tobytes(), normal.astype("<f4").tobytes(), uv.astype("<f4").tobytes(),
             tris.ravel().astype("<u2").tobytes(), *instances, png]
    out, new_views = b"", []
    for k, data in enumerate(parts):
        view = {"buffer": 0, "byteOffset": len(out), "byteLength": len(data)}
        if k < 4:
            view["target"] = 34963 if k == 3 else 34962
        new_views.append(view)
        out += data + b"\0" * (-len(data) % 4)
    gltf["bufferViews"] = new_views
    acc = gltf["accessors"]
    acc[mine[0]] = {"bufferView": 0, "componentType": 5126, "count": len(pos), "type": "VEC3", "min": pos.min(0).tolist(), "max": pos.max(0).tolist()}
    acc[mine[1]] = {"bufferView": 1, "componentType": 5126, "count": len(pos), "type": "VEC3"}
    acc[mine[2]] = {"bufferView": 2, "componentType": 5126, "count": len(pos), "type": "VEC2"}
    acc[mine[3]] = {"bufferView": 3, "componentType": 5123, "count": tris.size, "type": "SCALAR"}
    prim["attributes"] = {"POSITION": mine[0], "NORMAL": mine[1], "TEXCOORD_0": mine[2]}
    for k, width in zip(mine, (12, 12, 8, 2)):  # bytes a corner (a corner number for the triangles): a short view does not load
        assert acc[k]["count"] * width == new_views[acc[k]["bufferView"]]["byteLength"], f"{path.name}: accessor {k} and its view differ"
    gltf["images"] = [{"bufferView": len(parts) - 1, "mimeType": "image/png", "name": "far_tree_card"}]
    gltf["samplers"] = [{"magFilter": 9729, "minFilter": 9987, "wrapS": 33071, "wrapT": 33071}]
    gltf["textures"] = [{"sampler": 0, "source": 0}]
    gltf["materials"] = [{"name": "far_tree_leaf", "alphaMode": "MASK", "alphaCutoff": 0.5, "doubleSided": True,
                          "pbrMetallicRoughness": {"baseColorTexture": {"index": 0}, "metallicFactor": 0, "roughnessFactor": 0.9}}]
    prim["material"] = 0
    gltf["buffers"] = [{"byteLength": len(out)}]
    text = json.dumps(gltf, separators=(",", ":")).encode()
    text += b" " * (-len(text) % 4)
    glb = b"glTF" + struct.pack("<II", 2, 12 + 8 + len(text) + 8 + len(out))
    glb += struct.pack("<I", len(text)) + b"JSON" + text + struct.pack("<I", len(out)) + b"BIN\0" + out
    out_path.write_bytes(glb)
    again, blob_again = read_glb(out_path)
    for k, data in enumerate(instances):
        v = again["bufferViews"][4 + k]
        assert blob_again[v["byteOffset"]:v["byteOffset"] + v["byteLength"]] == data, f"{path.name}: instances changed"
    return f"{path.name}: {old_tris} triangles a tree to {len(tris)}"


def check() -> None:
    """The cards stand from the foot to the top and show the picture upright; the picture has a full crown with an uneven
    edge, darker at its foot, a trunk in the middle, and the leaves' colour in its clear pixels."""
    pos, normal, uv, tris = card_mesh()
    assert len(normal) == len(uv) == len(pos), "a normal and a picture place for every corner"
    assert len(tris) == 6 and np.isclose(pos[:, 1].min(), FOOT) and np.isclose(pos[:, 1].max(), TOP)
    assert np.allclose(uv[pos[:, 1] == TOP, 1], 0) and np.allclose(uv[pos[:, 1] == FOOT, 1], 1), "the picture's top on the card's top"
    card = np.asarray(picture()).astype(float)
    a = card[..., 3] > 128
    crown = a[int(row(TOP)):int(row(CROWN_FOOT))]
    assert crown.mean() > 0.4, "a full crown"
    widths = crown.sum(1)
    assert np.std(np.diff(widths[widths > 0])) > 1, "an uneven edge"
    hi, lo = int(row(0.85)), int(row(0.35))
    assert card[lo][a[lo], 1].mean() < card[hi][a[hi], 1].mean(), "darker at the foot"
    foot = int(row(0.05))
    assert a[foot, SIZE // 2] and not a[foot, 10], "a trunk in the middle"
    assert card[card[..., 3] < 20][:, 1].mean() > 30, "the clear pixels carry the leaves' colour"
    print("far_tree_cards: self-check passed")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        check()
        sys.exit()
    if sys.argv[1] == "picture":
        picture().save(sys.argv[2])
        sys.exit()
    out_dir = Path(sys.argv[1])
    out_dir.mkdir(parents=True, exist_ok=True)
    buffer = io.BytesIO()
    picture().save(buffer, "PNG", optimize=True)
    for model in [Path(p) for p in sys.argv[2:]]:
        print(rewrite(model, out_dir / model.name, buffer.getvalue()))
