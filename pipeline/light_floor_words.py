"""Lights the "Middle Door" words on the platforms evenly. A letter is only a pixel or two in the baked light, so in most words
some letters fell on a dark pixel and went black.

    tools/lidar/.venv/bin/python pipeline/light_floor_words.py MODEL.glb...            says how many letters are dark, writes nothing
    tools/lidar/.venv/bin/python pipeline/light_floor_words.py --fix IN.glb OUT.glb    writes the mended model

A word takes the baked light of its mat's blue strips, which are big enough to be baked right. Where the strips have a light map of
their own (Embarcadero) the dark letters take the light of a well lit letter. A blue strip that came out black takes the light of
the nearest lit strip. Only light map UVs change, so the file keeps its size."""
import io, json, struct, sys
import numpy as np
from PIL import Image
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

TYPES = {5126: ("<f4", 4), 5123: ("<u2", 2), 5125: ("<u4", 4), 5121: ("u1", 1)}
WIDTH = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}
DARK = 0.75      # of the word's well lit letters
WORD_M = 0.45    # neighbouring letters of a word are nearer than this
BLACK = 0.25     # a strip under this part of its neighbours' light was missed by the bake
MAT_M = 0.8      # a mat's blue strips are nearer than this to its word
WHITE, BLUE = (0.9, 0.9, 0.88), (0.04, 0.22, 0.62)   # station_details.boarding_marks


def load(path):
    raw = bytearray(open(path, "rb").read())
    n = struct.unpack("<I", raw[12:16])[0]
    return raw, json.loads(raw[20:20 + n]), 28 + n


def view(raw, gltf, start, index):
    a = gltf["accessors"][index]
    v = gltf["bufferViews"][a["bufferView"]]
    kind, size = TYPES[a["componentType"]]
    k = WIDTH[a["type"]]
    offset, stride = start + v.get("byteOffset", 0) + a.get("byteOffset", 0), v.get("byteStride", size * k)
    flat = np.frombuffer(raw, kind, offset=offset, count=((a["count"] - 1) * stride) // size + k)
    return np.lib.stride_tricks.as_strided(flat, (a["count"], k), (stride, size), writeable=True)


def picture(raw, gltf, start, mat):
    t = gltf["textures"][mat["emissiveTexture"]["index"]]
    source = t["source"] if "source" in t else next(iter(t["extensions"].values()))["source"]
    v = gltf["bufferViews"][gltf["images"][source]["bufferView"]]
    at = start + v.get("byteOffset", 0)
    return np.asarray(Image.open(io.BytesIO(bytes(raw[at:at + v["byteLength"]]))).convert("RGB")).astype(float)


def pieces(points, tris):
    """Which loose piece each triangle belongs to, joined where corners meet."""
    _, same = np.unique(np.round(points, 5), axis=0, return_inverse=True)
    e = same.ravel()[tris]
    pairs = np.r_[e[:, :2], e[:, 1:]]
    return connected_components(coo_matrix((np.ones(len(pairs)), pairs.T), (e.max() + 1,) * 2), False)[1][e[:, 0]]


def light_at(im, uv):
    h, w = im.shape[:2]
    x, y = uv[..., 0] * w - 0.5, uv[..., 1] * h - 0.5
    x0, y0 = np.floor(x).astype(int), np.floor(y).astype(int)
    fx, fy = (x - x0)[..., None], (y - y0)[..., None]
    p = lambda i, j: im[np.clip(j, 0, h - 1), np.clip(i, 0, w - 1)]
    return ((p(x0, y0) * (1 - fx) + p(x0 + 1, y0) * fx) * (1 - fy) + (p(x0, y0 + 1) * (1 - fx) + p(x0 + 1, y0 + 1) * fx) * fy).mean(-1)


def light_map(raw, gltf, start, prim):
    """The UVs into the baked light of one primitive, and that picture."""
    mat = gltf["materials"][prim["material"]]
    uv = view(raw, gltf, start, prim["attributes"][f"TEXCOORD_{mat['emissiveTexture'].get('texCoord', 0)}"])
    assert uv.dtype == np.dtype("<f4")
    return uv, picture(raw, gltf, start, mat)


def painted(raw, gltf, start, prim, colour):
    """The triangles of a mat's own paint in one primitive: by corner colour, or by the material's name."""
    tris = view(raw, gltf, start, prim["indices"]).reshape(-1, 3).astype(int)
    if "COLOR_0" not in prim["attributes"]:
        return tris if "decal_blue" in gltf["materials"][prim["material"]]["name"] else tris[:0]
    c = view(raw, gltf, start, prim["attributes"]["COLOR_0"])[:, :3]
    c = c if c.dtype == np.dtype("<f4") else c / np.iinfo(c.dtype).max
    return tris[np.abs(c - colour).max(1)[tris].max(1) < 0.01]


def mend_strips(raw, gltf, start, fix):
    """Blue strips the bake left black, and with fix gives each the light of the nearest lit one."""
    black = 0
    for mesh in gltf["meshes"]:
        for prim in mesh["primitives"]:
            if "emissiveTexture" not in gltf["materials"][prim["material"]]:
                continue
            tris = painted(raw, gltf, start, prim, BLUE)
            if not len(tris):
                continue
            points = view(raw, gltf, start, prim["attributes"]["POSITION"]).astype(float)
            across = np.cross(points[tris[:, 1]] - points[tris[:, 0]], points[tris[:, 2]] - points[tris[:, 0]])
            tris = tris[across[:, 1] > 0.7 * np.linalg.norm(across, axis=1)]
            if not len(tris):
                continue
            uv, im = light_map(raw, gltf, start, prim)
            light, middle = light_at(im, uv[tris]).mean(1), points[tris].mean(1)
            low = light < BLACK * np.median(light)
            black += int(low.sum())
            if fix and low.any() and not low.all():
                lit, spots = np.flatnonzero(~low), uv[tris].mean(1)
                for i in np.flatnonzero(low):
                    uv[tris[i]] = spots[lit[np.argmin(np.linalg.norm(middle[lit] - middle[i], axis=1))]]
    return black


def mend(raw, gltf, start, fix):
    words = dark = 0
    for mesh in gltf["meshes"]:
        for prim in mesh["primitives"]:
            mat, at = gltf["materials"][prim["material"]], prim["attributes"]
            if "emissiveTexture" not in mat:
                continue
            tris = view(raw, gltf, start, prim["indices"]).reshape(-1, 3).astype(int)
            strips = tris[:0]
            if "COLOR_0" in at:
                colour = view(raw, gltf, start, at["COLOR_0"])[:, :3]
                if colour.dtype != np.dtype("<f4"):
                    colour = colour / np.iinfo(colour.dtype).max
                strips, tris = (tris[np.abs(colour - c).max(1)[tris].max(1) < 0.01] for c in (BLUE, WHITE))
            elif "decal_white" not in mat["name"]:
                continue
            if not len(tris):
                continue
            points = view(raw, gltf, start, at["POSITION"]).astype(float)
            uv = view(raw, gltf, start, at[f"TEXCOORD_{mat['emissiveTexture'].get('texCoord', 0)}"])
            assert uv.dtype == np.dtype("<f4")
            group, im = pieces(points, tris), picture(raw, gltf, start, mat)
            letters = [tris[group == k] for k in np.unique(group)]
            size = [np.ptp(points[t].reshape(-1, 3), axis=0) for t in letters]
            letters = [t for t, d in zip(letters, size) if d[1] < 0.03 and max(d[0], d[2]) < 0.3]
            if not letters:
                continue
            middle = np.array([points[t].reshape(-1, 3).mean(0) for t in letters])
            near = coo_matrix(np.linalg.norm(middle[:, None] - middle[None], axis=2) < WORD_M)
            word = connected_components(near, False)[1]
            across = np.cross(points[strips[:, 1]] - points[strips[:, 0]], points[strips[:, 2]] - points[strips[:, 0]])
            strips = strips[across[:, 1] > 0.7 * np.linalg.norm(across, axis=1)]   # their tops
            strip_uv, strip_at = uv[strips].mean(1), points[strips].mean(1)
            strip_light = light_at(im, strip_uv)
            light = np.array([light_at(im, uv[t]).mean() for t in letters])
            for k in np.unique(word):
                mine = np.flatnonzero(word == k)
                beside = np.flatnonzero(np.linalg.norm(strip_at - middle[mine].mean(0), axis=1) < MAT_M)
                beside = beside[strip_light[beside] > 0]
                if len(beside):
                    pick = beside[np.argsort(strip_light[beside])[len(beside) // 2]]
                    right, spot = strip_light[pick], strip_uv[pick].copy()
                else:
                    good = mine[np.argsort(light[mine])[int(0.75 * (len(mine) - 1))]]
                    corners = uv[letters[good]].reshape(-1, 2)
                    right, spot = light[good], corners[np.argmin(np.abs(light_at(im, corners) - light[good]))].copy()
                low = [i for i in mine if light[i] < DARK * right]
                words, dark = words + 1, dark + len(low)
                if fix and low:
                    for i in mine if len(beside) else low:   # from the strips the whole word, so it is even
                        uv[np.unique(letters[i])] = spot
    return words, dark


if __name__ == "__main__":
    fix = sys.argv[1] == "--fix"
    for path in sys.argv[2:3] if fix else sys.argv[1:]:
        raw, gltf, start = load(path)
        black = mend_strips(raw, gltf, start, fix)
        words, dark = mend(raw, gltf, start, fix)
        print(f"{path.split('/')[-1]}: {words} words, {black} black strips, {dark} dark letters")
        if fix:
            assert mend(raw, gltf, start, False)[1] == 0, "still dark letters"
            open(sys.argv[3], "wb").write(raw)
