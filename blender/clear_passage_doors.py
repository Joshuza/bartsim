"""Take out of the Peninsula's tunnels what would stand in front of a cross passage door.

  tools/lidar/.venv/bin/python blender/clear_passage_doors.py [--from FOLDER] [--out FOLDER] [--places FILE]     seconds, without Blender

Two things go, in the tunnels' own files in assets/sf/tunnels/ (or in copies in --out):
  the white strip lamp over each door, on both tracks: an amber lamp of blender/build_cross_passages.py hangs in its place;
  the three low cables along the southbound box's left wall. BART's 2025 ride Richmond to Millbrae (75uZBphGvhE, 5:46 to 6:24)
    shows only a handrail on that wall, which blender/build_south_walkway.py draws.
Their triangles are emptied where they are, so nothing else in a file moves. Where several pieces of a tunnel share one list of
triangles, the piece with the door first gets a list of its own: emptying the shared one put out lamps far from any door. Run it again after a Peninsula tunnel is built anew,
then make its web copy; on tunnels it has been through already it changes nothing.
"""
import argparse
import json
import struct
from collections import Counter
from pathlib import Path

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

import tunnel_clearance
from build_south_walkway import SF, SOUTH
from tunnel_common import WALK_TOP, Track

TUNNELS = ("tunnel_peninsula_*.glb", "tunnel_millbrae_*.glb")
LAMP_INDICES = 36  # a housing and a lamp are a box each, until blender/round_wall_lamps.py has shaped them and noted their size
SAME_PLACE_M, NEAR_M = 0.25, 1.5  # along the wall, and out from it
CABLES_UP = (WALK_TOP + 0.06, WALK_TOP + 0.39)  # blender/tunnel_geometry.py service_profiles: 0.12 to 0.34 m over the walkway, 4 cm thick
SHARED_WALL = (1.5, 3.1)  # how far left of the southbound track the wall between the two boxes stands
KINDS = {5123: "<u2", 5125: "<u4", 5126: "<f4"}


class Tunnel:
    """One tunnel's file, whose triangles can be emptied in place."""

    def __init__(self, path: Path) -> None:
        raw = path.read_bytes()
        size = struct.unpack("<I", raw[12:16])[0]
        self.gltf, self.blob = json.loads(raw[20:20 + size]), bytearray(raw[28 + size:])
        self.users = Counter(p["indices"] for mesh in self.gltf["meshes"] for p in mesh["primitives"])

    def numbers(self, index: int, wide: int) -> np.ndarray:
        a = self.gltf["accessors"][index]
        view = self.gltf["bufferViews"][a["bufferView"]]
        count = a["count"] * (1 if a["type"] == "SCALAR" else wide)
        return np.frombuffer(bytes(self.blob), KINDS[a["componentType"]], count, view.get("byteOffset", 0) + a.get("byteOffset", 0)).reshape(-1, wide)

    def parts(self, *materials: str):
        """Each part of these materials: the part, its triangles, and its points in the world."""
        for node in self.gltf["nodes"]:
            for p in self.gltf["meshes"][node["mesh"]]["primitives"] if "mesh" in node else ():
                if self.gltf["materials"][p["material"]]["name"] in materials:
                    q = self.numbers(p["attributes"]["POSITION"], 3).astype(float) + node.get("translation", (0, 0, 0))
                    yield p, self.numbers(p["indices"], 3), np.stack([q[:, 0], -q[:, 2], q[:, 1]], 1)

    def empty(self, part: dict, tri: np.ndarray, gone: np.ndarray) -> int:
        """Empties the triangles marked in `gone`; how many of them were still drawn."""
        drawn = int((gone & tri.any(1)).sum())
        if not drawn:
            return 0
        accessor = self.gltf["accessors"][part["indices"]]
        if self.users[part["indices"]] > 1:
            self.users[part["indices"]] -= 1
            self.gltf["bufferViews"].append(self.gltf["bufferViews"][accessor["bufferView"]] | {"byteOffset": len(self.blob), "byteLength": tri.nbytes})
            accessor = {k: v for k, v in accessor.items() if k != "byteOffset"} | {"bufferView": len(self.gltf["bufferViews"]) - 1}
            part["indices"] = len(self.gltf["accessors"])
            self.users[part["indices"]] = 1
            self.gltf["accessors"].append(accessor)
            self.blob += bytes(tri.nbytes + -tri.nbytes % 4)
        at = self.gltf["bufferViews"][accessor["bufferView"]].get("byteOffset", 0) + accessor.get("byteOffset", 0)
        self.blob[at:at + tri.nbytes] = np.where(gone[:, None], 0, tri).astype(tri.dtype).tobytes()
        return drawn

    def write(self, path: Path) -> None:
        self.gltf["buffers"][0]["byteLength"] = len(self.blob)
        text = json.dumps(self.gltf, separators=(",", ":")).encode()
        text += b" " * (-len(text) % 4)
        head = struct.pack("<4sII", b"glTF", 2, 28 + len(text) + len(self.blob))
        path.write_bytes(head + struct.pack("<I4s", len(text), b"JSON") + text + struct.pack("<I4s", len(self.blob), b"BIN\0") + self.blob)


def clear_lamps(tunnel: Tunnel, places: list[dict]) -> int:
    lamps = [p for p in places if p["kind"] == "lamp"]
    at = np.array([p["at"] for p in lamps])
    out = np.array([[p["ahead"][1], -p["ahead"][0], 0.0] for p in lamps])
    count = 0
    for part, tri, points in tunnel.parts("tunnel_housing", "tunnel_lamp"):
        size = part.get("extras", {}).get("lampIndices", LAMP_INDICES)
        boxes = points[tri.reshape(-1, size)]
        middles = (boxes.min(1) + boxes.max(1)) / 2
        rel = middles[:, None] - at[None]
        near = np.linalg.norm(rel, axis=2)
        k = near.argmin(1)
        mine = rel[np.arange(len(k)), k]
        off = (mine * out[k]).sum(1)
        along = np.linalg.norm((mine - off[:, None] * out[k])[:, :2], axis=1)
        over_door = (near.min(1) < NEAR_M) & (off >= 0) & (along < SAME_PLACE_M)  # off < 0: the other track's, through the wall
        count += tunnel.empty(part, tri, np.repeat(over_door, size // 3))
    return count


def clear_cables(tunnel: Tunnel, frames: dict) -> int:
    count = 0
    for part, tri, points in tunnel.parts("tunnel_services", "tunnel_services_lit"):
        _, _, left, up, _ = tunnel_clearance.local(frames, points)
        if not len(left):
            continue
        same = np.unique(points.round(4), axis=0, return_inverse=True)[1].ravel()
        t = same[tri]
        links = (np.r_[t[:, 0], t[:, 1]], np.r_[t[:, 1], t[:, 2]])
        cable = connected_components(coo_matrix((np.ones(2 * len(t)), links), (same.max() + 1,) * 2), False)[1][same]
        low = (up > CABLES_UP[0]) & (up < CABLES_UP[1])
        whole = np.array([low[cable == c].all() and ((left > SHARED_WALL[0]) & (left < SHARED_WALL[1]))[cable == c].any() for c in range(cable.max() + 1)])
        count += tunnel.empty(part, tri, whole[cable[tri[:, 0]]])
    return count


def main() -> None:
    ask = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ask.add_argument("--from", dest="source", type=Path, default=SF / "tunnels")
    ask.add_argument("--out", type=Path, default=None)
    ask.add_argument("--places", type=Path, default=SF / "cross_passages.json")
    args = ask.parse_args()
    places, frames = json.loads(args.places.read_text()), tunnel_clearance.frames(Track.load(SOUTH))
    for path in sorted(p for pattern in TUNNELS for p in args.source.glob(pattern) if not p.name.endswith(".web.glb")):
        tunnel = Tunnel(path)
        lamps, cables = clear_lamps(tunnel, places), clear_cables(tunnel, frames)
        print(f"{path.name}: {lamps} triangles of lamps and {cables} of cables taken out")
        if lamps or cables:
            tunnel.write((args.out or args.source) / path.name)


if __name__ == "__main__":
    main()
