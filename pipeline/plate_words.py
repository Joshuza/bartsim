"""The words on the three-line name plates at 12th St Oakland, held off the plate's edges and screws as on the real plate.

Measured on BART's Cab Cam film, northbound at 296.3 s, flattened by the plate's corners: 3.3
percent of the plate's height is free under the y and 6.7 over the top line, and 4.6 percent of its width beside the slash. Ours had
1.1 and 4.8, so the words are BY as large about the plate's middle; blender/wall_names.py draws them so at the next build.

  tools/lidar/.venv/bin/python pipeline/plate_words.py IN.glb OUT.glb       makes the words smaller, once: a mended file is refused
  tools/lidar/.venv/bin/python pipeline/plate_words.py --check FILE.glb     fails where a word stands too near the plate's foot or a letter is torn at a joint
"""
import json
import struct
import sys

import numpy as np

BY, LEAST = 0.96, 0.025
SCREW, JOIN = 0.012, 0.001  # metres: a screw's head is 9 mm across; a letter cut between two baked pieces meets within 1 mm
T = {5121: np.uint8, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}; N = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4}
class Glb:
    def __init__(self, path):
        b = open(path, 'rb').read(); n = struct.unpack('<I', b[12:16])[0]; self.head = b[:20 + n + 8]; self.g = json.loads(b[20:20 + n]); self.bin = bytearray(b[28 + n:])
    def where(self, i):
        a = self.g['accessors'][i]; v = self.g['bufferViews'][a['bufferView']]; t = np.dtype(T[a['componentType']]); k = N[a['type']]; st = v.get('byteStride') or t.itemsize * k
        return v.get('byteOffset', 0) + a.get('byteOffset', 0), a['count'], k, st, t
    def read(self, i):
        o, c, k, st, t = self.where(i); raw = np.frombuffer(bytes(self.bin[o:o + st * (c - 1) + t.itemsize * k]), np.uint8)
        return np.lib.stride_tricks.as_strided(raw, (c, t.itemsize * k), (st, 1)).copy().view(t).reshape(c, k)
    def write_positions(self, i, P):
        o, c, k, st, t = self.where(i); P = P.astype(np.float32)
        for r in range(c): self.bin[o + r * st:o + r * st + 12] = P[r].tobytes()
def parts(P, I):
    """Which connected part each vertex is in, joining vertices at one place."""
    _, at = np.unique(np.round(P * 1e4).astype(np.int64), axis=0, return_inverse=True); at = at.ravel(); up = np.arange(at.max() + 1)
    def top(a):
        while up[a] != a: up[a] = up[up[a]]; a = up[a]
        return a
    for a, b, c in at[I]:
        a, b, c = top(a), top(b), top(c); up[b] = a; up[top(c)] = a
    return np.array([top(a) for a in at])
def boards(G):
    out = []
    for m, mesh in enumerate(G.g['meshes']):
        for p in mesh['primitives']:
            if not G.g['materials'][p['material']]['name'].startswith('stn_name_plate'): continue
            P = G.read(p['attributes']['POSITION']); lab = parts(P, G.read(p['indices']).reshape(-1, 3).astype(int))
            for k in np.unique(lab):
                q = P[lab == k]; size = np.ptp(q, 0)
                along = np.hypot(size[0], size[2]); out.append((m, q, along, size[1]))
    return out

def strays(G, m, lo, hi, at):
    """The parts of a plate's letters that were baked with the neighbour piece: (accessor, which corners), screws left out."""
    for k, mesh in enumerate(G.g['meshes']):
        for p in mesh['primitives'] if k != m else ():
            if G.g['materials'][p['material']]['name'].startswith('stn_name_plate'): continue
            a = p['attributes']['POSITION']; P = at(a); on = ((P > lo) & (P < hi)).all(1)
            if not on.any(): continue
            tri = G.read(p['indices']).reshape(-1, 3).astype(int); tri = tri[on[tri].all(1)]; lab = parts(P, tri)
            for part in np.unique(lab[on]):
                corners = on & (lab == part)
                if np.ptp(P[corners], 0).max() > SCREW: yield a, corners

def split(path):
    """How many letters are torn at the joint of two baked pieces: a stray part must share two corners with the rest of its letter."""
    G = Glb(path); torn = found = 0; at = lambda a: G.read(a).astype(float)
    for m, q, along, high in boards(G):
        if along < 1: continue
        lo, hi = q.min(0) - .02, q.max(0) + .02
        home = np.concatenate([at(p['attributes']['POSITION']) for p in G.g['meshes'][m]['primitives'] if not G.g['materials'][p['material']]['name'].startswith('stn_name_plate')])
        home = home[((home > lo) & (home < hi)).all(1)]
        for a, corners in strays(G, m, lo, hi, at):
            P = np.unique(np.round(at(a)[corners], 4), axis=0); found += 1
            torn += (np.linalg.norm(P[:, None] - home[None], axis=2).min(1) < JOIN).sum() < 2
    return torn, found

def shrink(src, out):
    G = Glb(src); was = {}; moved = {}; new = {}; plates = 0
    for m, q, along, high in boards(G):
        if along < 1: continue
        plates += 1; c = (q.min(0) + q.max(0)) / 2; d = q - q.mean(0); n = np.linalg.svd(np.unique(np.round(d, 5), axis=0), full_matrices=False)[2][2]
        lo, hi = q.min(0) - .02, q.max(0) + .02
        for p in G.g['meshes'][m]['primitives']:
            if G.g['materials'][p['material']]['name'].startswith('stn_name_plate'): continue
            a = p['attributes']['POSITION']
            if a not in was: was[a] = G.read(a).astype(float); moved[a] = was[a].copy()
            on = ((was[a] > lo) & (was[a] < hi)).all(1)
            if on.sum() <= 80: continue  # the screws are at most 80 corners
            assert np.array_equal(moved[a][on], was[a][on]), 'a letter on two plates'
            e = was[a][on] - c; e -= (e * n).sum(1, keepdims=True) * n; moved[a][on] = was[a][on] - (1 - BY) * e
        def at(a):
            if a not in was: was[a] = G.read(a).astype(float); moved[a] = was[a].copy()
            return was[a]
        for a, on in strays(G, m, lo, hi, at):
            e = was[a][on] - c; e -= (e * n).sum(1, keepdims=True) * n; moved[a][on] = was[a][on] - (1 - BY) * e
    done = 0
    for a, P in moved.items():
        if np.array_equal(P, was[a]): continue
        G.write_positions(a, P); done += 1; f = P.astype(np.float32); new[a] = (f.min(0).tolist(), f.max(0).tolist())
    for a, (lo, hi) in new.items(): G.g['accessors'][a]['min'], G.g['accessors'][a]['max'] = lo, hi
    j, b = json.dumps(G.g, separators=(',', ':')).encode(), bytes(G.bin)
    j += b' ' * max(-len(j) % 4, len(G.head) - 28 - len(j))  # as long as before: pipeline/floors_stale.py goes by a model's size
    open(out, 'wb').write(struct.pack('<4sII', b'glTF', 2, 28 + len(j) + len(b)) + struct.pack('<I4s', len(j), b'JSON') + j + struct.pack('<I4s', len(b), b'BIN\0') + b)
    print(plates, 'plates,', done, 'letter meshes moved,', out)

def free_under(path):
    """The part of its height each plate has free under its lowest letter."""
    G = Glb(path); out = []
    for m, q, along, high in boards(G):
        if along < 1: continue
        lo, hi = q.min(0) - .02, q.max(0) + .02; ink = []
        for p in G.g['meshes'][m]['primitives']:
            if G.g['materials'][p['material']]['name'].startswith('stn_name_plate'): continue
            P = G.read(p['attributes']['POSITION']); on = ((P > lo) & (P < hi)).all(1)
            if on.sum() > 80: ink.append(P[on, 1].min())
        out.append((min(ink) - q[:, 1].min()) / np.ptp(q[:, 1]))
    return out


if __name__ == '__main__':
    path = sys.argv[-1] if sys.argv[1] == '--check' else sys.argv[1]
    free = free_under(path); print(len(free), 'plates, least free under the words', round(min(free), 3))
    torn, found = split(path); print(found, 'letter parts in a neighbour piece,', torn, 'torn off')
    if sys.argv[1] == '--check': sys.exit(bool(min(free) < LEAST or len(free) < 30 or torn > 0))
    if min(free) >= LEAST: sys.exit('the words are mended already')
    shrink(path, sys.argv[2])
