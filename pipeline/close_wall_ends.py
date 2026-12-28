"""close_wall_ends.py 12th|19th IN.glb OUT.glb : closes the gap beside the track walls at the station's ends.
The rebuilt walls stand 0.4 m nearer to the track, the round opening of the end wall is as wide as before, so a train
coming in looked past the wall into the space behind it. Each wall gets a return: from its end 0.9 m outward, just inside
the end wall, in the wall's own material and with the light it has a metre further in.
tools/lidar/.venv/bin/python, from the repo root. Never writes into the game."""
import json
import re
import sys
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

R = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(R / "pipeline")]
from mend_way_boards import Station  # noqa: E402

ENDS = {"12th": (22069.12, 22346.04), "19th": (22650.0, 22928.0)}  # where the walls end, about: see edge() for the exact place
OUT, INSIDE, LIGHT = 0.90, 0.50, 1.4  # metres: outward past the opening, the return's place in from the wall's end, where its light is taken
OURS = 5.0  # the far track's walls (l over this) have a dark plate behind their opening


class Line:
    def __init__(self, a: float, b: float) -> None:
        p = np.array(sorted(q[:4] for q in json.loads((R / "assets/sf/centerline_red.json").read_text())["points"]), float)
        self.s = np.arange(a - 60, b + 60, 0.02)
        self.at = np.stack([np.interp(self.s, p[:, 0], p[:, c]) for c in (1, 2, 3)], 1)
        t = np.gradient(self.at[:, :2], axis=0)
        self.t = t / np.linalg.norm(t, axis=1)[:, None]
        self.tree = cKDTree(self.at[:, :2])

    def slu(self, q: np.ndarray) -> np.ndarray:
        x, y = q[:, 0], -q[:, 2]
        i = self.tree.query(np.c_[x, y])[1]
        v = np.c_[x, y] - self.at[i, :2]
        along = (v * self.t[i]).sum(1)
        return np.c_[self.s[i] + along, -self.t[i, 1] * v[:, 0] + self.t[i, 0] * v[:, 1], q[:, 1] - self.at[i, 2]]

    def ways(self, s: float) -> tuple[np.ndarray, np.ndarray]:
        """Along the track and out to its right (l falling), in the model's x, y up, z."""
        x, y = self.t[int(np.abs(self.s - s).argmin())]
        return np.array([x, 0, -y]), np.array([y, 0, x])


def close(st: Station, line: Line, k: int, ends: tuple[float, float]) -> int:
    p, at = st.parts[k], st.points[k]
    q, faces, model = line.slu(at), p.faces, st.model
    made, pairs, shares, places, normal, new = 0, [], [], [], [], []
    for end, sign in zip(ends, (1, -1)):
        near = np.abs(q[:, 0] - end) < 0.3
        for f in faces:
            edge = [i for i in f if near[i] and q[i, 1] < OURS]
            if len(edge) != 2 or abs(q[edge[0], 2] - q[edge[1], 2]) < 0.05:
                continue
            along, out = line.ways(end)
            base, corner = len(at) + len(pairs), []
            for i in sorted(edge, key=lambda i: q[i, 2]):
                level = [j for g in faces[(faces == i).any(1)] for j in g if not near[j] and np.abs(q[j, 1:] - q[i, 1:]).max() < 0.7]
                j = min(level, key=lambda j: np.abs(q[j, 1:] - q[i, 1:]).max())
                far = np.linalg.norm(at[j] - at[i])
                pairs += [(i, j)] * 2
                shares += [LIGHT / far] * 2
                inside = at[i] + along * sign * INSIDE
                corner.append(inside)
                wall = min(q[e, 1] for e in edge)  # the band leans: both its corners go out as far as the wall behind it
                places += [inside, inside + out * (OUT + q[i, 1] - wall)]
                normal += [-along * sign] * 2
            a, b, c, d = base, base + 1, base + 2, base + 3  # low in, low out, high in, high out
            quad = [(a, b, c), (b, d, c)]
            v = np.array(places[-4:])
            if np.dot(np.cross(v[1] - v[0], v[2] - v[0]), normal[-1]) < 0:
                quad = [t[::-1] for t in quad]
            new += quad
            made += 1
            print(f"  {p.material}  s {q[edge, 0].mean():.2f}  l {q[edge, 1].round(2)}  u {q[edge, 2].round(2)}  light from {far:.1f} m off")
    if made:
        first = len(at)
        st.put_points(k)
        model.longer(p, np.r_[faces, np.array(new)], np.array(pairs), np.array(shares))
        own = model.read(p.position).astype(float)
        own[first:] = model.back(p, np.array(places))
        model.put(p.position, own)
        uv = model.read(p.fields["TEXCOORD_0"]).astype(float)  # the wall's picture goes on round the corner
        for m, (i, j) in list(enumerate(pairs))[1::2]:
            uv[first + m] = uv[first + m - 1] + (uv[i] - uv[j]) / np.linalg.norm(at[j] - at[i]) * np.linalg.norm(places[m] - places[m - 1])
        model.put(p.fields["TEXCOORD_0"], uv)
        n = model.read(p.fields["NORMAL"]).astype(float)
        n[first:] = model.back(p, np.array(normal), shift=False)
        model.put(p.fields["NORMAL"], n)
    return made


def main(key: str, src: str, out: str) -> None:
    st, line = Station(Path(src)), Line(*ENDS[key])
    walls = [k for k, p in enumerate(st.parts) if re.match(r"stn_(wall_foot|wall_white|band)\b", p.material)]
    s = np.concatenate([line.slu(st.points[k])[:, 0] for k in walls])
    ends = (s.min(), s.max())
    made = sum(close(st, line, k, ends) for k in walls)
    assert made == 12, f"{made} returns, expected 3 materials on 2 levels at 2 ends"
    st.write(Path(out))
    print(f"{Path(src).name}: {made} returns, walls from s {ends[0]:.2f} to {ends[1]:.2f}")


if __name__ == "__main__":
    main(*sys.argv[1:])
