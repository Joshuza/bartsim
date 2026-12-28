"""Lights the narrow sloping strip along each platform edge. It is a centimetre or two wide, about half a pixel of the baked light,
so in places it fell on a black pixel and showed as a thin black line under the yellow strip.

    tools/lidar/.venv/bin/python pipeline/light_platform_edges.py MODEL.glb...            says how many metres are dark, writes nothing
    tools/lidar/.venv/bin/python pipeline/light_platform_edges.py --fix IN.glb OUT.glb    writes the mended model

Each corner of a strip takes the baked light of the upright face right under it, 10 cm down from that face's top. Only light map UVs
change, so the file keeps its size and the floor maps stay right."""
import re, resource, sys
import numpy as np
from light_floor_words import light_at, load, picture, view

EDGE = re.compile(r"_edge(\.|$)")   # stn_platform_edge.s05000_s05030, stn_sfo_edge...
DOWN_M = 0.10        # how far under its top the face's light is read
BESIDE_M = 0.06      # a strip lies this near its face, sideways and in height
DARK = 0.25          # of the light on that face
MOST_GB = 1.5        # macOS keeps no memory limit, so the script watches itself
INSIDE = np.array([(.6, .2, .2), (.2, .6, .2), (.2, .2, .6), (1 / 3, 1 / 3, 1 / 3)])


def small():
    used = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 2**30
    if used > MOST_GB:
        sys.exit(f"stopped at {used:.1f} GB")


def sorted_out(points, tris):
    """The narrow slopes and the upright faces among an edge's triangles."""
    p = points[tris]
    across = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
    twice = np.maximum(np.linalg.norm(across, axis=1), 1e-12)
    slope = np.abs(across[:, 1]) / twice
    long = np.linalg.norm(p - np.roll(p, 1, 1), axis=2).max(1)
    strips = (slope > 0.15) & (slope < 0.95) & (long > 0.3) & (twice / np.maximum(long, 1e-9) < 0.06)
    return tris[strips], tris[(slope < 0.02) & (long > 0.2)]


def face_uv(corner, faces, face_uvs):
    """The light map place on the upright face under a strip's corner, or None when no face lies there."""
    a = faces[:, 0]
    normal = np.cross(faces[:, 1] - a, faces[:, 2] - a)
    normal /= np.linalg.norm(normal, axis=1)[:, None]
    top = faces[..., 1].max(1)
    off = ((corner - a) * normal).sum(1)
    beside = np.flatnonzero((np.abs(off) < BESIDE_M) & (np.abs(corner[1] - top) < BESIDE_M))
    best, uv = -0.02, None
    for i in beside:   # weights of the face's corners at that place; all of them positive means inside it
        way = np.array([-normal[i, 2], 0, normal[i, 0]])
        low = faces[i, :, 1].min()
        place = np.array([corner @ way, max(top[i] - DOWN_M, (top[i] + low) / 2), 1.0])
        grid = np.vstack((faces[i] @ way, faces[i][:, 1], np.ones(3)))
        if abs(np.linalg.det(grid)) < 1e-6:
            continue
        weight = np.linalg.solve(grid, place)
        if weight.min() > best:
            best, uv = weight.min(), weight @ face_uvs[i]
    return uv


def mend(raw, gltf, start, fix):
    """(metres of strip, metres of it that are dark, corners without a face beside them)"""
    metres = dark = alone = 0
    for mesh in gltf["meshes"]:
        for prim in mesh["primitives"]:
            mat, at = gltf["materials"][prim["material"]], prim["attributes"]
            if "emissiveTexture" not in mat or not EDGE.search(mat["name"]):
                continue
            tris = view(raw, gltf, start, prim["indices"]).reshape(-1, 3).astype(int)
            points = view(raw, gltf, start, at["POSITION"]).astype(float)
            strips, faces = sorted_out(points, tris)
            if not len(strips) or not len(faces):
                continue
            uv = view(raw, gltf, start, at[f"TEXCOORD_{mat['emissiveTexture'].get('texCoord', 0)}"])
            assert uv.dtype == np.dtype("<f4")
            corners = np.unique(strips)
            place = {c: face_uv(points[c], points[faces], uv[faces]) for c in corners}
            alone += sum(p is None for p in place.values())
            strips = strips[[all(place[c] is not None for c in t) for t in strips]]
            if not len(strips):
                continue
            right = np.array([[place[c] for c in t] for t in strips])
            im = picture(raw, gltf, start, mat)
            small()
            mine, face = (light_at(im, np.einsum("wc,tcd->twd", INSIDE, x)) for x in (uv[strips], right))
            long = np.linalg.norm(points[strips] - points[np.roll(strips, 1, 1)], axis=2).max(1) / 2   # two triangles a metre
            metres, dark = metres + long.sum(), dark + (long * (mine < DARK * face).mean(1)).sum()
            if fix:
                others = tris[~np.isin(tris, corners).all(1)]
                assert not np.isin(others, corners).any(), f"{mat['name']}: a strip shares corners with another surface"
                for c in np.unique(strips):
                    uv[c] = place[c]
    return metres, dark, alone


if __name__ == "__main__":
    fix = sys.argv[1] == "--fix"
    for path in sys.argv[2:3] if fix else sys.argv[1:]:
        raw, gltf, start = load(path)
        metres, dark, alone = mend(raw, gltf, start, fix)
        print(f"{path.split('/')[-1]}: {metres:.0f} m of edge strip, {dark:.1f} m dark" + (f", {alone} corners without a face" if alone else ""), flush=True)
        if fix:
            assert mend(raw, gltf, start, False)[1] == 0, "still dark"
            open(sys.argv[3], "wb").write(raw)
