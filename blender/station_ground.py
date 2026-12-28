"""Does an underground station stay under the street? Plain Python (numpy), no Blender.

The simulator draws the lidar ground (assets/sf/ground_*/*.glb, the near pieces and the far ground)
wherever it is, so a station ceiling that reaches above the street is seen from below as the
ground's underside: a black lid. check_under_ground samples every ground model
over a station's footprint and fails when the station's top comes within SLAB_M of the lowest
ground there.

  import station_kit as K
  K.check_built(GLB)                                               # every vertex of a built .glb
  K.check_under_ground(CENTERLINE, (a, b), (l_right, l_left), top_u)   # a design height, before building

The models are found through assets/sf/models.d (every entry whose url has "ground" in it and whose
route is the station's or none), read straight from the .glb files.
"""
from __future__ import annotations

import json
import struct
from functools import cache
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
MODELS_D = ROOT / "assets" / "sf" / "models.d"
SLAB_M = 1.0  # [ASSUMED] the roof slab and the road over it, the least room above a station's ceiling
STEP_M = 2.0  # how closely the footprint is sampled, along and across
COMPONENTS = {5126: np.float32, 5125: np.uint32, 5123: np.uint16, 5121: np.uint8}


def _accessor(gltf: dict, binary: bytes, index: int) -> np.ndarray:
    acc = gltf["accessors"][index]
    view = gltf["bufferViews"][acc["bufferView"]]
    width = {"SCALAR": 1, "VEC3": 3}[acc["type"]]
    start = view.get("byteOffset", 0) + acc.get("byteOffset", 0)
    data = np.frombuffer(binary, COMPONENTS[acc["componentType"]], acc["count"] * width, start)
    return data.reshape(-1, width) if width > 1 else data


def _rotation(q: tuple[float, float, float, float]) -> np.ndarray:
    """The 3 x 3 matrix of a glTF quaternion (x, y, z, w)."""
    x, y, z, w = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


@cache
def _triangles(glb: Path) -> np.ndarray:
    """Every triangle of a ground .glb in the simulator's frame (x east, y up, z -north), (n, 3, 3)."""
    raw = glb.read_bytes()
    json_len = struct.unpack("<I", raw[12:16])[0]
    gltf = json.loads(raw[20:20 + json_len])
    binary = raw[20 + json_len + 8:]
    out = []
    for node in gltf["nodes"]:
        if "mesh" not in node:
            continue
        if "matrix" in node or node.get("children"):
            raise ValueError(f"{glb.name}: node {node.get('name')} has a matrix or children; only flat TRS nodes are read")
        move = np.asarray(node.get("translation", (0, 0, 0)), np.float64)
        scale = np.asarray(node.get("scale", (1, 1, 1)), np.float64)
        turn = _rotation(node.get("rotation", (0, 0, 0, 1)))
        for prim in gltf["meshes"][node["mesh"]]["primitives"]:
            if prim.get("mode", 4) != 4 or "indices" not in prim:
                raise ValueError(f"{glb.name}: only indexed triangle lists are read")
            with np.errstate(all="ignore"):  # numpy 2.2 on Apple's Accelerate warns on every matmul, finite or not
                pos = (_accessor(gltf, binary, prim["attributes"]["POSITION"]).astype(np.float64) * scale) @ turn.T + move
            if not np.isfinite(pos).all():
                raise ValueError(f"{glb.name}: node {node.get('name')} gives non-finite positions")
            out.append(pos[_accessor(gltf, binary, prim["indices"]).astype(np.int64).reshape(-1, 3)])
    return np.concatenate(out) if out else np.zeros((0, 3, 3))


def ground_models(route: str) -> list[Path]:
    """The ground drawn at street height. The far ground (far_*.glb) is left out: near the track it is sunk
    20 m so it stays under the near pieces, and counting it failed every underground station by 25 m."""
    found = []
    for entry in sorted(MODELS_D.glob("*.json")):
        meta = json.loads(entry.read_text())
        url = meta.get("url", "")
        if "ground" in url and "/far_" not in url and meta.get("route") in (None, route):
            found.append(ROOT / "assets" / meta["url"])
    return found


def ground_under(points: np.ndarray, glbs: list[Path]) -> np.ndarray:
    """The lowest ground height over each (x, z) point, NaN where no ground model covers it."""
    low = np.full(len(points), np.nan)
    x0, z0 = points.min(0) - 1.0
    x1, z1 = points.max(0) + 1.0
    for glb in glbs:
        tri = _triangles(glb)
        near = (tri[:, :, 0].max(1) >= x0) & (tri[:, :, 0].min(1) <= x1) & (tri[:, :, 2].max(1) >= z0) & (tri[:, :, 2].min(1) <= z1)
        for a, b, c in tri[near]:
            # barycentric weights of every point in this triangle's plan (x, z)
            d = (b[2] - c[2]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[2] - c[2])
            if abs(d) < 1e-9:
                continue
            w0 = ((b[2] - c[2]) * (points[:, 0] - c[0]) + (c[0] - b[0]) * (points[:, 1] - c[2])) / d
            w1 = ((c[2] - a[2]) * (points[:, 0] - c[0]) + (a[0] - c[0]) * (points[:, 1] - c[2])) / d
            w2 = 1.0 - w0 - w1
            inside = (w0 >= -1e-6) & (w1 >= -1e-6) & (w2 >= -1e-6)
            y = w0 * a[1] + w1 * b[1] + w2 * c[1]
            low[inside] = np.fmin(low[inside], y[inside])
    return low


def footprint(centerline: Path, s: tuple[float, float], l: tuple[float, float]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Plan points (x, z) over the station's footprint, the rail's height under each, and their s."""
    pts = np.asarray([p[:4] for p in json.loads(centerline.read_text())["points"]], np.float64)
    ss = np.arange(s[0], s[1] + 1e-6, STEP_M)
    ls = np.arange(min(l), max(l) + 1e-6, STEP_M)
    east, north, rail = (np.interp(ss, pts[:, 0], pts[:, k]) for k in (1, 2, 3))
    de, dn = np.gradient(east), np.gradient(north)
    norm = np.hypot(de, dn)
    left_e, left_n = -dn / norm, de / norm  # the unit vector to the track's left in plan
    xs = east[:, None] + left_e[:, None] * ls[None, :]
    zs = -(north[:, None] + left_n[:, None] * ls[None, :])
    return np.stack([xs.ravel(), zs.ravel()], 1), np.repeat(rail, len(ls)), np.repeat(ss, len(ls))


def check_under_ground(centerline: Path, s: tuple[float, float], l: tuple[float, float], top_u: float,
                       route: str = "red") -> float:
    """Fail unless the station's top (top_u over the rail) stays SLAB_M under the lowest ground over
    its footprint (s along the track, l across it). Returns the least room found, in metres."""
    points, rail, ss = footprint(centerline, s, l)
    ground = ground_under(points, ground_models(route))
    room = ground - (rail + top_u)
    if np.all(np.isnan(room)):
        print(f"[ground] no ground model over s {s[0]:.0f} to {s[1]:.0f}; nothing to check")
        return float("inf")
    worst = int(np.nanargmin(room))
    least = float(room[worst])
    assert least >= SLAB_M, (f"the station's top at u {top_u:.2f} comes within {least:.2f} m of the ground at s "
                             f"{ss[worst]:.0f} (ground {ground[worst]:.2f}, rail {rail[worst]:.2f}); keep {SLAB_M} m")
    print(f"[ground] s {s[0]:.0f} to {s[1]:.0f}: at least {least:.2f} m of ground over the station's top")
    return least


def glb_room(glb: Path, route: str = "red") -> tuple[float, np.ndarray]:
    """The least room between a built station's vertices and the ground over them, and where it is."""
    verts = np.unique(_triangles(glb).reshape(-1, 3).round(2), axis=0)
    ground = ground_under(verts[:, [0, 2]], ground_models(route))
    room = ground - verts[:, 1]
    if np.all(np.isnan(room)):
        return float("inf"), verts[0]
    worst = int(np.nanargmin(room))
    return float(room[worst]), verts[worst]


def check_built(glb: Path, route: str = "red") -> float:
    """Fail unless every vertex of a built station stays SLAB_M under the ground over it: the
    builders' self-check, the same measure as this module's standalone run."""
    least, where = glb_room(glb, route)
    assert least >= SLAB_M, (f"{glb.name}: the vertex at x {where[0]:.1f} y {where[1]:.2f} z {where[2]:.1f} has only "
                             f"{least:.2f} m of ground over it; keep {SLAB_M} m")
    print(f"[ground] {glb.name}: " + ("NOT CHECKED, no near ground model over it" if np.isinf(least) else f"at least {least:.2f} m of ground over every vertex"))
    return least


if __name__ == "__main__":
    # Every underground station model on the Red route: how much ground stands over its highest parts.
    for entry in sorted(MODELS_D.glob("station_red_*.json")):
        meta = json.loads(entry.read_text())
        if meta.get("kind") != "station":
            continue
        least, where = glb_room(ROOT / "assets" / meta["url"])
        flag = "ok" if least >= SLAB_M else "ABOVE THE STREET" if least < 0 else "too close"
        print(f"{meta['name']:40s} least room {least:7.2f} m at x {where[0]:.0f} y {where[1]:.1f} z {where[2]:.0f}  {flag}")
