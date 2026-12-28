"""Build the walkway and the handrail of the southbound Peninsula boxes, on the wall they share with ours.

  tools/lidar/.venv/bin/python blender/build_south_walkway.py [--out FOLDER]     seconds, without Blender

Writes assets/sf/tunnels/south_walkway.glb and its entry in assets/sf/models.d/ (or both into FOLDER, to look at before
installing); then run pipeline/build_models_index.py. Reads the shared wall out of the Peninsula tunnels' own models, so the
walkway starts and ends with it and carries the same baked light. Run it again after those tunnels are built anew.

Sources
[CABCAM] BART's 2025 ride Richmond to Millbrae (75uZBphGvhE, 5:46 to 6:24, looked at only): the walkway, a dark handrail and the
  lamps are on the left wall all the way, the mirror of the northbound box, and the milepost plates are on the right.
[ASSUMED] the width. The walkway's edge is as far from the train as the northbound one's (blender/tunnel_common.py WALK_EDGE).
  Our two tracks lie closer together than the real ones, so what is left to the wall is 0.2 to 0.9 m where theirs has about 1.1 m.
"""
import argparse
import io
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

import blue_light_parts as shapes
import tunnel_clearance
from plain_glb import Glb
from tunnel_common import BOX_LEFT, FLOOR, WALK_EDGE, WALK_TOP, Track

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline"))
from tunnel_sections import accessor, read_glb  # noqa: E402

SF = ROOT / "assets" / "sf"
SOUTH = SF / "centerline_red_toward_millbrae.json"
TUNNELS = ("tunnel_peninsula_s-14250_s-12000", "tunnel_peninsula_s-12000_s-8250", "tunnel_peninsula_s-8250_s-5250")
# Rows of the lining's picture (blender/tunnel_geometry.py along_profile, counted from the top of the picture): the foot of the wall the
# two boxes share, which no other part of the lining uses, then the back and the edge of the walkway and the foot of its face.
WALL_FOOT, BACK, EDGE, FACE_FOOT = 0.9469, 0.8866, 0.9413, 1.0
CROP = 0.88  # of the picture's height: only what lies under this row is kept
WIDEST_M = BOX_LEFT - WALK_EDGE  # the northbound walkway's
TOP_M = WALK_TOP - FLOOR + 0.03  # over the wall's foot, which lies 3 cm under the floor of our box
RAIL_OFF, RAIL_UP, RAIL_R = 0.10, 1.0, 0.022  # as the northbound rail
GROUP_M = 500.0
END_OUT_M = 0.02  # an end stands this far out of the tunnel mouth, whose face would otherwise lie in the same plane and flicker
JOIN_M = 0.5  # pieces of wall closer together than this are one


def cropped(gltf: dict, blob: bytes, texture: int) -> bytes:
    view = gltf["bufferViews"][gltf["images"][gltf["textures"][texture]["source"]]["bufferView"]]
    at = view.get("byteOffset", 0)
    picture = Image.open(io.BytesIO(blob[at:at + view["byteLength"]])).convert("RGB")
    out = io.BytesIO()
    picture.crop((0, round(CROP * picture.height), picture.width, picture.height)).save(out, "JPEG", quality=90)
    return out.getvalue()


def wall_pieces() -> tuple[list[dict], dict]:
    """Every flat piece of the shared wall's foot from north to south: its two ends in the world, their places along the lining's
    picture, and its material. And each material with its two pictures cut down to the walkway."""
    pieces, looks = [], {}
    for name in TUNNELS:
        gltf, blob = read_glb(SF / "tunnels" / f"{name}.glb")
        for node in gltf["nodes"]:
            for p in gltf["meshes"][node["mesh"]]["primitives"]:
                material = gltf["materials"][p["material"]]
                if not material["name"].startswith("tunnel_peninsula"):
                    continue
                places = accessor(gltf, blob, p["attributes"]["TEXCOORD_0"]).astype(float)
                tri = accessor(gltf, blob, p["indices"]).ravel().astype(int).reshape(-1, 3)
                foot = np.abs(places[tri][..., 1] - WALL_FOOT) < 2e-4
                mine = foot.sum(1) == 2
                if not mine.any():
                    continue
                at = accessor(gltf, blob, p["attributes"]["POSITION"]).astype(float) + node["translation"]
                at = np.stack([at[:, 0], -at[:, 2], at[:, 1]], -1)
                for t, f in zip(tri[mine], foot[mine]):
                    pieces.append({"at": at[t[f]], "u": places[t[f], 0], "look": material["name"]})
                if material["name"] not in looks:
                    looks[material["name"]] = {"of": material, "base": cropped(gltf, blob, material["pbrMetallicRoughness"]["baseColorTexture"]["index"]),
                                               "glow": cropped(gltf, blob, material["emissiveTexture"]["index"])}
    track = Track.load(SOUTH)
    frames = tunnel_clearance.frames(track)
    points = np.array(track.data["points"])
    made = []
    for p in pieces:
        own, along, left, _, k = tunnel_clearance.local(frames, p["at"])
        order = np.argsort(own + along)  # in the direction of a southbound train
        half = max(tunnel_clearance.CAR_HALF) + tunnel_clearance.CLEAR_M + 0.01
        edge = np.maximum(WALK_EDGE + tunnel_clearance.walk_setback(track, own), left - WIDEST_M)
        toward = frames["left"][k] * (1, 1, 0)
        toward /= np.linalg.norm(toward, axis=1)[:, None]
        made.append({key: v[order] for key, v in {"at": p["at"], "u": p["u"], "own": own + along, "s": np.interp(own + along, points[:, 0], points[:, 4]),
                                                  "left": left, "edge": edge, "toward": toward, "least": half + frames["swing"][k]}.items()} | {"look": p["look"]})
    made.sort(key=lambda p: p["own"][0])
    kept = made[:1]
    for p in made[1:]:  # the tunnels' own pieces overlap a little, and so may not the walkway
        if p["own"][1] <= kept[-1]["own"][1] + 1e-3:
            continue
        if p["own"][0] < kept[-1]["own"][1]:
            p = started_at(p, kept[-1]["own"][1])
        kept.append(p)
    return kept, looks


def started_at(p: dict, own: float) -> dict:
    share = (own - p["own"][0]) / (p["own"][1] - p["own"][0])
    return {key: np.stack([v[0] + (v[1] - v[0]) * share, v[1]]) if key != "look" else v for key, v in p.items()}


def stretches(pieces: list[dict]) -> list[list[dict]]:
    out = [[pieces[0]]]
    for p in pieces[1:]:
        if p["own"][0] - out[-1][-1]["own"][1] > JOIN_M:
            out.append([])
        out[-1].append(p)
    return out


def corners(p: dict, end: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """The back and the edge of the walkway's top, and the foot of its face."""
    wall, out = p["at"][end], p["toward"][end]
    back = wall + (0, 0, TOP_M)
    edge = back - out * (p["left"][end] - p["edge"][end])
    return back + out * 0.01, edge, edge - (0, 0, TOP_M + 0.01)


def walkway(pieces: list[dict], first: bool, last: bool) -> dict[str, tuple[list, list]]:
    row = lambda v: (v - CROP) / (1 - CROP)  # noqa: E731
    parts: dict[str, tuple[list, list]] = {}
    for k, p in enumerate(pieces):
        faces, uvs = parts.setdefault(p["look"], ([], []))
        (b0, e0, f0), (b1, e1, f1), (u0, u1) = corners(p, 0), corners(p, 1), p["u"]
        on = (p["at"][1] - p["at"][0]) / np.linalg.norm(p["at"][1] - p["at"][0]) * END_OUT_M
        if first and k == 0:
            b0, e0, f0 = b0 - on, e0 - on, f0 - on
        if last and k == len(pieces) - 1:
            b1, e1, f1 = b1 + on, e1 + on, f1 + on
        faces.append(np.array([b0, e0, e1, b1]))
        uvs.append([(u0, row(BACK)), (u0, row(EDGE)), (u1, row(EDGE)), (u1, row(BACK))])
        faces.append(np.array([e0, f0, f1, e1]))
        uvs.append([(u0, row(EDGE)), (u0, row(FACE_FOOT)), (u1, row(FACE_FOOT)), (u1, row(EDGE))])
        for here, (b, e, f), u, turn in ((first and k == 0, (b0, e0, f0), u0, 1), (last and k == len(pieces) - 1, (b1, e1, f1), u1, -1)):
            if here:  # its end, seen from a station
                wide = np.linalg.norm((b - e)[:2]) / 14.0
                faces.append(np.array([e, b, b - (e - f), f])[::turn])
                uvs.append([(u, row(EDGE)), (u + wide, row(EDGE)), (u + wide, row(FACE_FOOT)), (u, row(FACE_FOOT))][::turn])
    return parts


def rail_runs(run: list[dict], doors: list[float]) -> list[list[np.ndarray]]:
    """The handrail's middle line along one stretch, as far as each door and on from its other side."""
    own = np.array([p["own"][0] for p in run] + [run[-1]["own"][1]])
    off = lambda p, e: min(RAIL_OFF, max(0.05, p["left"][e] - p["least"][e] - RAIL_R))  # noqa: E731  nearer the wall where the train needs the room
    line = np.array([p["at"][e] - p["toward"][e] * off(p, e) for p, e in [(p, 0) for p in run] + [(run[-1], 1)]]) + (0, 0, TOP_M + RAIL_UP)
    at = lambda q: np.array([np.interp(q, own, line[:, k]) for k in range(3)])  # noqa: E731
    cuts = [own[0] + 0.15, *(v for d in doors if own[0] + 1 < d < own[-1] - 1 for v in (d - DOOR_HALF_M, d + DOOR_HALF_M)), own[-1] - 0.15]
    return [[at(a), *line[(own > a + 0.05) & (own < b - 0.05)], at(b)] for a, b in zip(cuts[::2], cuts[1::2]) if b - a > 0.5]


DOOR_HALF_M = 0.96  # from the middle of a door, whose place is 0.1 m from the middle of its leaf, to where the rail stops
RAIL = "tunnel_south_handrail"


def door_places(places: Path) -> list[float]:
    """Where the southbound cross passage doors are, along the southbound line."""
    here = [p["at"] for p in json.loads(places.read_text()) if p["kind"] == "door" and p.get("track") == "south"]
    if not here:
        return []
    own, along, *_ = tunnel_clearance.local(tunnel_clearance.frames(Track.load(SOUTH)), np.array(here, float))
    return sorted((own + along).tolist())


def write(out: Path, places: Path) -> None:
    pieces, looks = wall_pieces()
    glb = Glb()
    for name, look in looks.items():
        of = look["of"]
        glb.material(name, (1, 1, 1), 0.0, 0.9, glb.picture(look["base"], "image/jpeg"), tuple(of["emissiveFactor"]), 1.0, glow_picture=glb.picture(look["glow"], "image/jpeg"))
        glb.gltf["materials"][-1].pop("extensions")
        glb.gltf["materials"][-1]["pbrMetallicRoughness"]["baseColorFactor"] = of["pbrMetallicRoughness"]["baseColorFactor"]
    glb.gltf.pop("extensionsUsed", None)
    glb.material(RAIL, (0.1, 0.1, 0.1), 0.0, 0.6, glow=(0.02, 0.02, 0.019))  # as the northbound one (tunnel_services_lit)
    glb.gltf.pop("extensionsUsed", None)
    glb.gltf["materials"][-1].pop("extensions")
    doors, spans = door_places(places), []
    for run in stretches(pieces):
        spans.append((run[-1]["s"][1], run[0]["s"][0]))
        runs = rail_runs(run, doors)
        for group in sorted({p["s"][0] // GROUP_M for p in run}):
            mine = [p for p in run if p["s"][0] // GROUP_M == group]
            origin = np.round(mine[0]["at"][0], 1)
            made = {look: ([f - origin for f in faces], uvs) for look, (faces, uvs) in walkway(mine, mine[0] is run[0], mine[-1] is run[-1]).items()}
            glb.node(f"south_walkway_{group * GROUP_M:.0f}", origin, made, {"s0": float(mine[-1]["s"][1]), "s1": float(mine[0]["s"][0])})
        for k in range(0, len(runs), 6):
            rail = shapes.Part()
            origin = np.round(runs[k][0], 1)
            for line in runs[k:k + 6]:
                shapes.tube(rail, [tuple((q - origin) * (1, -1, 1)) for q in line], RAIL_R, 6, (0.5, 0.5))
            ends = [tunnel_s(q) for q in (runs[k][0], runs[min(k + 5, len(runs) - 1)][-1])]
            glb.node(f"south_handrail_{ends[0]:.0f}", origin, {RAIL: (rail.faces, None)}, {"s0": min(ends), "s1": max(ends)})
    print("walkway from", ", ".join(f"{b:.0f} to {a:.0f}" for a, b in spans), "with", len(doors), "doors")
    (out / "tunnels").mkdir(parents=True, exist_ok=True)
    (out / "models.d").mkdir(exist_ok=True)
    print(glb.write(out / "tunnels" / "south_walkway.glb"))
    entry = {"url": "sf/tunnels/south_walkway.glb", "kind": "tunnel", "name": "Southbound walkway, Peninsula",
             "s0": round(float(min(a for a, _ in spans)), 1), "s1": round(float(max(b for _, b in spans)), 1), "route": "red"}
    (out / "models.d" / "south_walkway.json").write_text(json.dumps(entry, indent=1) + "\n")


def tunnel_s(at: np.ndarray) -> float:
    """Metres along the northbound line, which the sim counts models by."""
    track = Track.load(SOUTH)
    own, along, *_ = tunnel_clearance.local(tunnel_clearance.frames(track), np.array([at]))
    points = np.array(track.data["points"])
    return float(np.interp(own[0] + along[0], points[:, 0], points[:, 4]))


def main() -> None:
    ask = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ask.add_argument("--out", type=Path, default=SF)
    ask.add_argument("--places", type=Path, default=SF / "cross_passages.json")
    args = ask.parse_args()
    write(args.out, args.places)


if __name__ == "__main__":
    main()
