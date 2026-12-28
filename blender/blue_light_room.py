"""Whether a blue light station has room where it stands: nothing may cut through its cabinet, lamp, conduit or
sign, no strip light may hang right over it, and the wall must be close behind the cabinet.

Used by blender/build_blue_lights.py, which slides each station along the wall until this finds nothing wrong.
Places are measured facing the wall: right, out of the wall, and up, from the wall behind the lamp.
"""
import re
from pathlib import Path

import numpy as np

from tunnel_sections import accessor, node_matrix, read_glb

import blue_light_parts as parts

LINING = re.compile(r"tunnel_(box|peninsula|concrete|steel_v|tube_v|berkeley|wide|twin|portal|floor|gallery)|decal|glow")  # the wall itself, and dirt on it
IN_THE_WALL = re.compile(LINING.pattern + r"|stn_(?!ring_flange)")  # the cabinet's back plate may go into any wall, not into a ring or a pipe
STRIP = ("tunnel_housing", "tunnel_lamp")
NEAR_M = 4.0
STRIP_CLEAR_M = 0.35  # along the track, between a strip light and the lamp or the cabinet under it
BACK_M = 0.14  # how deep the cabinet's back plate goes: the wall may lean this far away behind it


def cuts_box(tri: np.ndarray, low, high) -> np.ndarray:
    """Which triangles touch the box (separating axes)."""
    low, high = np.asarray(low, float), np.asarray(high, float)
    half, v = (high - low) / 2, tri - (low + high) / 2
    edges = np.roll(v, -1, 1) - v
    normal = np.cross(edges[:, 0], edges[:, 1])
    ok = ((v.min(1) < half) & (v.max(1) > -half)).all(1) & (np.abs((normal * v[:, 0]).sum(1)) <= np.abs(normal) @ half)
    for i in range(3):
        for axis in np.eye(3):
            across = np.cross(axis, edges[:, i])
            d, reach = (v * across[:, None]).sum(2), np.abs(across) @ half
            ok &= (d.min(1) <= reach) & (d.max(1) >= -reach)
    return ok


class Room:
    def __init__(self, models: list[tuple[float, float, Path]]) -> None:
        self.models, self.read, self.middle = models, {}, None

    def model(self, path: Path) -> tuple[np.ndarray, np.ndarray]:
        """Its triangles in the world (east, north, up) and the material of each."""
        if path not in self.read:
            if len(self.read) > 3:
                self.read.pop(next(iter(self.read)))
            gltf, blob = read_glb(path)
            found, names = [np.empty((0, 3, 3))], []

            def walk(index: int, parent: np.ndarray) -> None:
                node = gltf["nodes"][index]
                here = parent @ node_matrix(node)
                for p in gltf["meshes"][node["mesh"]]["primitives"] if "mesh" in node else []:
                    with np.errstate(all="ignore"):  # numpy on some Macs warns about matrix products that are fine
                        at = accessor(gltf, blob, p["attributes"]["POSITION"]).astype(float) @ here[:3, :3].T + here[:3, 3]
                    tri = at[accessor(gltf, blob, p["indices"]).ravel().astype(int)].reshape(-1, 3, 3)
                    found.append(np.stack([tri[..., 0], -tri[..., 2], tri[..., 1]], -1))
                    names.extend([gltf["materials"][p["material"]]["name"] if "material" in p else "plain"] * len(tri))
                for child in node.get("children", []):
                    walk(child, here)

            for root in gltf["scenes"][gltf.get("scene", 0)]["nodes"]:
                walk(root, np.eye(4))
            tri, names = np.concatenate(found), np.array(names, dtype=object)
            real = np.ptp(tri, axis=1).max(1) > 1e-4  # a triangle of one corner is one taken out
            self.read[path] = tri[real], names[real]
        return self.read[path]

    def around(self, place: dict) -> tuple[np.ndarray, np.ndarray]:
        at, right = np.array(place["lamp"]["at"]), np.array(place["lamp"]["ahead"])
        if self.middle is None or np.linalg.norm(at - self.middle) > 20:  # what is near this place, once for all the tries at it
            near = [(t[m], k[m]) for t, k in (self.model(p) for a, b, p in self.models if a - 30 <= place["s"] <= b + 30)
                    for m in [(np.abs(t - at).min(1) < 30).all(1)]]
            self.middle, self.near = at, (np.concatenate([t for t, _ in near]), np.concatenate([k for _, k in near]))
        tri, names = self.near
        mine = (np.abs(tri - at).min(1) < NEAR_M).all(1)
        return (tri[mine] - at) @ np.stack([right, (right[1], -right[0], 0.0), (0, 0, 1.0)]).T, names[mine]

    def wrong(self, place: dict, case_at: tuple, path: list, sign_at: tuple | None) -> list[str]:
        """What is wrong with this place, in words; nothing when it has room."""
        tri, names = self.around(place)
        solid = np.array([not LINING.search(n) for n in names], bool)
        ring = np.array([not IN_THE_WALL.search(n) for n in names], bool)
        dirt = np.array(["decal" in n or "glow" in n for n in names], bool)
        box = lambda at, x, y, z: tuple(np.array(at) + [(x[k], y[k], z[k]) for k in (0, 1)])  # noqa: E731
        case = box(case_at, (parts.CASE_X[0] - 0.02, parts.CASE_X[1] + 0.01), (0.02, 0.17), (parts.CASE_Z[0] - 0.01, parts.CASE_Z[1] + 0.02))
        back = box(case_at, parts.CASE_X, (-BACK_M, 0.0), parts.CASE_Z)
        lamp = box((0, 0, 0), (-0.07, 0.07), (parts.LAMP_OUT - 0.07, parts.LAMP_OUT + 0.07), (parts.OUTLET_Z[0], parts.CAGE_TOP))
        tries = [("cabinet", case, solid), ("back plate", back, ring), ("lamp", lamp, ~dirt)]
        if sign_at:
            tries.append(("sign", box(sign_at, (-0.45, 0.45), (-0.25, 0.02), (-0.19, 0.19)), ring))  # nor hang in front of a door
        for a, b in zip(path[1:], path[2:]):
            a, b = np.array(a), np.array(b)
            for share in np.linspace(0, 1, max(2, int(np.linalg.norm(b - a) / 0.02))):
                at = a + (b - a) * share
                tries.append(("conduit", (at - parts.PIPE_R * 0.8, at + parts.PIPE_R * 0.8), ~dirt))
        found = {f"{what} in {n}" for what, (low, high), which in tries for n in set(names[which][cuts_box(tri[which], low, high)])}
        strips = tri[np.isin(names, STRIP)]
        strips = strips[(np.abs(strips[..., 1].mean(1)) < 1.6)]
        for what, (low, high) in (("lamp", lamp), ("cabinet", case)):
            if len(strips) and np.maximum(strips[..., 0].min(1) - high[0], low[0] - strips[..., 0].max(1)).min() < STRIP_CLEAR_M:
                found.add(f"strip light over the {what}")
        return sorted(found)


def check() -> None:
    flat = np.array([[(-1, 0, 0), (1, 0, 0), (0, 0, 1.0)]])
    assert cuts_box(flat, (-0.1, -0.1, 0.1), (0.1, 0.1, 0.3)).all() and not cuts_box(flat, (-0.1, 0.01, 0.1), (0.1, 0.1, 0.3)).any()
    assert not cuts_box(flat, (0.8, -0.1, 0.8), (1.0, 0.1, 1.0)).any(), "past the slanting edge"


if __name__ == "__main__":
    check()
    print("ok")
