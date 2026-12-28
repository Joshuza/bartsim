"""rounds the corners of the Fleet of the Future's window surrounds, seen from inside, in a finished car: nine pieces a corner for three.
The old points stay where they are and the new ones lie on the curve the builder draws (fotf_saloon_walls.build_window_frames, seg=9), so
nothing else of the car changes and its baked light is kept. A newly built car has them already.

  tools/lidar/.venv/bin/python pipeline/round_frames.py e|d IN.glb OUT.glb
  tools/lidar/.venv/bin/python pipeline/round_frames.py e|d --check CAR.glb     fails if a corner is not round
"""
import sys
from collections import defaultdict
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT / "blender"))
import fotf_layout as F  # noqa: E402
from lay_signs import Glb, from_car, to_car  # noqa: E402

MORE = 3
lining = F.SHELL + 0.012
RINGS = [(0.0, -lining), (0.008, -lining - 0.022), (0.022, -lining - 0.026), (0.062, -lining + 0.012)]
MID = 10.668
WINDOWS = {"e": F.window_frames((MID - F.DOOR_PITCH_E, MID, MID + F.DOOR_PITCH_E), F.WINDOWS_TO_END_E, True),
           "d": [(2.68, 3.62)] + F.window_frames(tuple(5.24 + k * F.DOOR_PITCH_D for k in range(3)), F.WINDOWS_TO_END_D, False)}


def corner(points, i, r, t):
    a, b, c = (np.array(points[j % 4], float) for j in (i - 1, i, i + 1))
    la, lc = np.linalg.norm(a - b), np.linalg.norm(c - b); m = min(r, .45 * la, .45 * lc)
    p0, p1 = b + (a - b) / la * m, b + (c - b) / lc * m; t = np.asarray(t, float)[:, None]
    return (1 - t) ** 2 * p0 + 2 * t * (1 - t) * b + t * t * p1


def curves(windows):
    """{(window, side, corner, ring): the points of that corner's curve in the file's axes, 9 pieces}"""
    out = {}
    for w, f in enumerate(windows):
        (y0, y1), (z0, z1) = F.opening(f), F.WINDOW_Z
        y0, y1, z0, z1 = y0 - .055, y1 + .055, z0 - .085, z1 + .03
        for g, (d, lift) in enumerate(RINGS):
            box = [(y0 + d, z0 + d), (y1 - d, z0 + d), (y1 - d, z1 - d), (y0 + d, z1 - d)]
            for i in range(4):
                yz = corner(box, i, max(.02, .17 - d), np.linspace(0, 1, 3 * MORE + 1))
                for s in (1, -1):
                    out[w, s, i, g] = np.array([(s * (F.half_width(z) + lift), z, -y) for y, z in yz])
    return out


def shrink(glb):
    """Leaves out the numbers nothing uses any more."""
    J = glb.json; spots = [(p["attributes"], k) for m in J["meshes"] for p in m["primitives"] for k in p["attributes"]] + [(p, "indices") for m in J["meshes"] for p in m["primitives"] if "indices" in p]
    assert not J.get("skins") and not any("targets" in p for m in J["meshes"] for p in m["primitives"])
    spots += [(s, k) for a in J.get("animations", []) for s in a["samplers"] for k in ("input", "output")]
    spots += [(e["attributes"], k) for n in J["nodes"] for e in [n.get("extensions", {}).get("EXT_mesh_gpu_instancing")] if e for k in e["attributes"]]
    used = sorted({o[k] for o, k in spots}); to = {a: i for i, a in enumerate(used)}
    for o, k in spots: o[k] = to[o[k]]
    J["accessors"] = [J["accessors"][a] for a in used]; holders = J["accessors"] + [i for i in J.get("images", []) if "bufferView" in i]
    views = sorted({h["bufferView"] for h in holders}); to = {v: i for i, v in enumerate(views)}; body = bytearray(); kept = []
    for v in views:
        view = dict(J["bufferViews"][v]); start = view.get("byteOffset", 0); view["byteOffset"] = len(body)
        body += glb.body[start:start + view["byteLength"]]; body += b"\0" * (-len(body) % 4); kept.append(view)
    for h in holders: h["bufferView"] = to[h["bufferView"]]
    J["bufferViews"], glb.body = kept, body


def check(kind, path):
    """Every point of every corner's curve is a point of the car."""
    glb = Glb(Path(path)); part = next(p for p in glb.parts() if p.material == "fotf_saloon_lit_saloon_body")
    pos = to_car(glb.read(part.primitive["attributes"]["POSITION"]).astype(float), part.place)
    missing = sum(np.linalg.norm(pos - p, axis=1).min() > 6e-4 for c in curves(WINDOWS[kind]).values() for p in c)
    assert not missing, f"{path}: {missing} points of the window surrounds' round corners are missing"


def main(kind, source, target):
    glb = Glb(Path(source)); part = next(p for p in glb.parts() if p.material == "fotf_saloon_lit_saloon_body")
    names = part.primitive["attributes"]; data = {k: np.array(glb.read(v)) for k, v in names.items()}
    pos = to_car(data["POSITION"].astype(float), part.place); C = curves(WINDOWS[kind]); near = defaultdict(list)
    keys, spots = zip(*[((*k, n // MORE), c[n]) for k, c in C.items() for n in range(0, 3 * MORE + 1, MORE)]); spots = np.array(spots)
    label = {}
    for v, p in enumerate(pos):
        gap = np.linalg.norm(spots - p, axis=1); n = int(gap.argmin())
        if gap[n] < 6e-4: label[v] = keys[n]
    tris = part.triangles; quads = defaultdict(list)
    for t, tri in enumerate(tris):
        if all(v in label for v in tri):
            L = [label[v] for v in tri]
            if len({l[:3] for l in L}) == 1 and len({l[3] for l in L}) == 2 and len({l[4] for l in L}) == 2:
                quads[(*L[0][:3], min(l[3] for l in L), min(l[4] for l in L))].append(t)
    want = len(WINDOWS[kind]) * 2 * 4 * 3 * 3
    print(kind, "windows", len(WINDOWS[kind]), "quads", len(quads), "of", want, "two triangles each", all(len(q) == 2 for q in quads.values()))
    assert len(quads) == want and all(len(q) == 2 for q in quads.values())
    add = {k: [] for k in data}; new = []; n0 = len(pos); flat = []
    for (w, s, i, g, k), pair in quads.items():
        at = {label[v][3:]: v for t in pair for v in tris[t]}; a0, a1, b0, b1 = at[g, k], at[g, k + 1], at[g + 1, k], at[g + 1, k + 1]
        a, b, c = tris[pair[0]]; face = np.cross(pos[b] - pos[a], pos[c] - pos[a]); flat.append(np.linalg.norm(data["NORMAL"][a0] - data["NORMAL"][a1]) < 1e-4)
        first = n0 + len(add["POSITION"])
        for j in range(MORE + 1):
            for g_, v0, v1 in ((g, a0, a1), (g + 1, b0, b1)):
                for name, x in data.items():
                    m = x[v0] + (x[v1] - x[v0]) * j / MORE
                    if name == "NORMAL": m = m / np.linalg.norm(m)
                    if name == "POSITION": m = x[v0] if j == 0 else x[v1] if j == MORE else from_car(C[w, s, i, g_][k * MORE + j][None], part.place)[0]
                    add[name].append(m)
        for j in range(MORE):
            p, q, r, t = (first + 2 * j + m for m in (0, 1, 2, 3)); P = [np.array(add["POSITION"][x - n0]) for x in (p, r, q)]
            turn = np.dot(np.cross(P[1] - P[0], P[2] - P[0]) @ part.place[:3, :3].T, face) > 0
            new += [(p, r, q), (q, r, t)] if turn else [(p, q, r), (q, t, r)]
    print("flat shaded faces", sum(flat), "of", len(flat))
    gone = {t for q in quads.values() for t in q}; keep = tris[[t for t in range(len(tris)) if t not in gone]]
    every = np.vstack([keep, new]); whole = np.hstack([np.vstack([x, np.array(add[name])]) for name, x in data.items()]).astype("f4")
    first, same = np.unique(whole, axis=0, return_index=True, return_inverse=True)[1:]; every = first[same.reshape(-1)][every]  # points that are alike in everything are one
    used = np.unique(every); remap = np.full(n0 + len(add["POSITION"]), -1); remap[used] = np.arange(len(used))
    for name, x in data.items():
        names[name] = glb.add(names[name], np.vstack([x, np.array(add[name])]).astype(x.dtype)[used], 34962)
    part.primitive["indices"] = glb.add(part.primitive["indices"], remap[every].astype(glb.read(part.primitive["indices"]).dtype if len(used) < 65536 else "u4").reshape(-1, 1), 34963)
    shrink(glb); glb.write(Path(target)); print("triangles", len(tris), "to", len(every), "points", n0, "to", len(used), "bytes", Path(source).stat().st_size, "to", Path(target).stat().st_size)


if __name__ == "__main__":
    check(sys.argv[1], sys.argv[3]) if sys.argv[2] == "--check" else main(*sys.argv[1:4])
