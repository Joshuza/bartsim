"""Find slits at the joints between two tunnel shapes, where a rider looks out of the tunnel. At the Oakland wye
the round bore met the square box with a gap between the end of the box's wall and the first ring, and the ground showed
through it. pipeline/check_leaks.py asks the same of a station.

A joint is a place where a plate of a tunnel_portal material stands across a track, at least 30 m from a station's
platform and from a mouth onto open air (both are meant to open). At each one, riders' eyes on the track 3 to 15 m either
side (both sides of the car and the middle, seated and standing) look at points just outside the walls on both sides,
LEFT_M (RIGHT_M) to 0.3 m further out, within 3 m of the joint. A sight line through such a point that meets no drawn
face before it, with no roof over the point, looks out of the tunnel: a hole. Faces drawn from one side only are seen through from behind, as in the game; points in another track's room are left
out. One model is read at a time and only triangles within NEAR_M of the joint are kept.

  python3 pipeline/check_joints.py                       every joint on the line; exit 1 when any is open
  python3 pipeline/check_joints.py north 22004 [--models DIR]     the joints at these main s (north or south), DIR's
                                                         models in place of the live ones of the same name
  python3 pipeline/check_joints.py --test                checks itself
"""
from __future__ import annotations

import json
import struct
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipeline"))
from tunnel_sections import Line, accessor, node_matrix  # noqa: E402

SF = ROOT / "assets" / "sf"
LINES = {"north": "centerline_red", "south": "centerline_red_toward_millbrae"}
LEGS = ROOT / "data" / "red_line" / "corridor"  # the wye's four side tracks
NEAR_M = 25.0
EYE_S = (-15.0, -8.0, -3.0, 3.0, 8.0, 15.0)
EYE_LEFT, EYE_UP = (-1.3, 0.0, 1.3), (2.0, 2.6)  # seats either side and the middle (the driver at 2.6)
LEFT_M = 3.1  # past the box's left wall (2.75) and the bore's (2.90 at most, 3.05 in the wye's northbound rings)
RIGHT_M = 2.6  # past the box's right wall (2.25) and the bore's (2.28)
OUT_ALONG = np.arange(-3.0, 3.01, 0.1)
OUT_ACROSS = np.arange(0.0, 0.31, 0.1)
OUT_UP = np.arange(0.8, 2.61, 0.2)
INSIDE_M = 3.2  # a point this near another track (across) is in that track's room
STATION_M = 30.0
MIN_PLATE_M2 = 0.5


def faces(path: Path, materials: str | None = None) -> tuple[np.ndarray, np.ndarray]:
    """Triangles (n, 3, 3) of a .glb, x east, y north, z up, and whether each is drawn from both sides; only those whose
    material name starts with materials, if given."""
    raw = path.read_bytes()
    length = struct.unpack_from("<I", raw, 12)[0]
    gltf, blob = json.loads(raw[20:20 + length]), raw[28 + length:]
    mats = gltf.get("materials", [])
    tris, flags = [np.zeros((0, 3, 3))], [np.zeros(0, bool)]

    def walk(index: int, parent: np.ndarray) -> None:
        node = gltf["nodes"][index]
        here = parent @ node_matrix(node)
        for p in gltf["meshes"][node["mesh"]]["primitives"] if "mesh" in node else []:
            m = mats[p["material"]] if "material" in p else {}
            if materials and not m.get("name", "").startswith(materials):
                continue
            with np.errstate(all="ignore"):
                at = accessor(gltf, blob, p["attributes"]["POSITION"]).astype(float) @ here[:3, :3].T + here[:3, 3]
            tri = at[accessor(gltf, blob, p["indices"]).ravel().astype(int)].reshape(-1, 3, 3)
            if np.linalg.det(here[:3, :3]) < 0:
                tri = tri[:, ::-1]
            tris.append(np.stack([tri[..., 0], -tri[..., 2], tri[..., 1]], -1))
            flags.append(np.full(len(tri), bool(m.get("doubleSided"))))
        for child in node.get("children", []):
            walk(child, here)

    for root in gltf["scenes"][gltf.get("scene", 0)]["nodes"]:
        walk(root, np.eye(4))
    return np.concatenate(tris), np.concatenate(flags)


def models(kinds: tuple[str, ...], folder: Path | None):
    """(models.d entry, path) of every listed model of these kinds, a staged one from folder in place of the live one."""
    for f in sorted((SF / "models.d").glob("*.json")):
        d = json.loads(f.read_text())
        if d.get("kind") in kinds and "s0" in d:
            path = SF.parent / d["url"]
            yield d, folder / path.name if folder is not None and (folder / path.name).is_file() else path


def first_hit(o: np.ndarray, d: np.ndarray, tri: np.ndarray, both: np.ndarray) -> np.ndarray:
    """Distance along each ray (o, d unit) to the nearest drawn face, inf for none (Moller-Trumbore, 16 rays at a time).
    A face is drawn where the ray meets its front (counter-clockwise, as glTF draws), or on both sides if both says so."""
    v0, e1, e2 = tri[:, 0], tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]
    out = np.full(len(d), np.inf)
    for k in range(0, len(d), 16):
        dd = d[k:k + 16, None, :]
        p = np.cross(dd, e2[None])
        det = (e1[None] * p).sum(-1)
        with np.errstate(all="ignore"):
            inv = 1.0 / det
            t0 = o[None, None, :] - v0[None]
            u = (t0 * p).sum(-1) * inv
            q = np.cross(t0, e1[None])
            v = (dd * q).sum(-1) * inv
            t = (e2[None] * q).sum(-1) * inv
            ok = (np.abs(det) > 1e-12) & (u >= -1e-6) & (v >= -1e-6) & (u + v <= 1 + 1e-6) & (t > 1e-3) & ((det > 0) | both[None])
        out[k:k + 16] = np.where(ok, t, np.inf).min(1)
    return out


def seen(eyes: np.ndarray, points: np.ndarray, tri: np.ndarray, both: np.ndarray) -> np.ndarray:
    """How many of the eyes see each point outside the tunnel: no drawn face between, and no roof over the point. A point
    under a roof is in a room (two tracks sharing one box, a crossover hall); one in the ground beside a wall has none.
    Looking only up keeps the test short: a sight line along a long box would leave the triangles kept round the joint."""
    count = np.zeros(len(points), int)
    for eye in eyes:
        d = points - eye
        dist = np.linalg.norm(d, axis=1)
        count += first_hit(eye, d / dist[:, None], tri, both) > dist - 1e-3
    if count.any():
        roof = np.array([np.isfinite(first_hit(q, np.array([[0.0, 0.0, 1.0]]), tri, np.ones(len(tri), bool))[0]) if c else False
                         for q, c in zip(points, count)])
        count[roof] = 0
    return count


def frame(line: Line, s: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    ahead = line.ahead(s)
    return line.pos(s), np.array([-ahead[1], ahead[0], 0.0]), np.array([0.0, 0.0, 1.0])


def in_room(points: np.ndarray, tracks: np.ndarray) -> np.ndarray:
    """Points within INSIDE_M across of one of these tracks, from 1 m under its rail to 6 m over it."""
    out = np.zeros(len(points), bool)
    for k, q in enumerate(points):
        near = tracks[np.hypot(*(tracks[:, :2] - q[:2]).T) < INSIDE_M]
        out[k] = bool(((q[2] - near[:, 2] > -1.0) & (q[2] - near[:, 2] < 6.0)).any()) if len(near) else False
    return out


def joint(track: str, main_s: float, folder: Path | None) -> str:
    """One line on the joint at main_s: closed, or how many points outside its walls the riders see, and where."""
    line = Line(LINES[track])
    own = line.own(main_s)
    rail = line.pos(own)
    tri, both = [np.zeros((0, 3, 3))], [np.zeros(0, bool)]
    for d, path in models(("tunnel", "station"), folder):
        if d["s0"] - NEAR_M <= main_s <= d["s1"] + NEAR_M:
            t, b = faces(path)
            keep = (np.abs(t - rail).max(2) < NEAR_M).any(1)
            tri.append(t[keep])
            both.append(b[keep])
            del t, b
    tri, both = np.concatenate(tri), np.concatenate(both)
    pts, where = [], []
    for a in OUT_ALONG:
        at, left, up = frame(line, own + a)
        for side, base in ((1, LEFT_M), (-1, -RIGHT_M)):
            for c in OUT_ACROSS:
                for u in OUT_UP:
                    pts.append(at + (base + side * c) * left + u * up)
                    where.append((a, base + side * c, u))
    pts, where = np.array(pts), np.array(where)
    others = [np.array(json.loads((SF / f"{LINES[o]}.json").read_text())["points"])[:, 1:4] for o in LINES if o != track]
    others += [np.array(json.loads(f.read_text())["points"])[:, 1:4] for f in sorted(LEGS.glob("track_wye_*.json"))]
    keep = ~in_room(pts, np.concatenate(others))
    pts, where = pts[keep], where[keep]
    eyes = []
    for ds in EYE_S:
        at, left, up = frame(line, own + ds)
        eyes += [at + el * left + eu * up for el in EYE_LEFT for eu in EYE_UP]
    count = seen(np.array(eyes), pts, tri, both)
    head = f"{track} main s {main_s:.1f} (own {own:.1f})"
    k = np.flatnonzero(count)
    if not len(k):
        return f"{head}: closed ({len(pts)} points)"
    w = where[k]
    return (f"{head}: OPEN, {len(k)} of {len(pts)} points outside the walls seen, by up to {count.max()} eyes: along "
            f"{w[:, 0].min():+.1f}..{w[:, 0].max():+.1f}, left {w[:, 1].min():+.1f}..{w[:, 1].max():+.1f}, up {w[:, 2].min():.1f}..{w[:, 2].max():.1f}")


def joints(folder: Path | None) -> list[tuple[str, float]]:
    """(track, main s) of every place a tunnel_portal plate stands across a track, away from stations and mouths."""
    lines = {k: Line(v) for k, v in LINES.items()}
    data = {k: json.loads((SF / f"{v}.json").read_text()) for k, v in LINES.items()}
    stations = {k: [(st["s_platform_start"], st["s_platform_end"]) for st in d["stations"]] for k, d in data.items()}
    mouths = {k: [b["s0"] for a, b in zip(d["segments"], d["segments"][1:]) if (a["kind"] == "tunnel") != (b["kind"] == "tunnel")]
              for k, d in data.items()}
    found: dict[tuple[str, int], list] = {}
    for d, path in models(("tunnel",), folder):
        if "tunnel_seams" in d["url"] or "mileposts" in d["url"]:
            continue
        tri, _ = faces(path, "tunnel_portal")
        n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
        area = np.linalg.norm(n, axis=1) / 2
        ok = area > 1e-9
        centre, normal, area = tri.mean(1)[ok], n[ok] / (2 * area[ok, None]), area[ok]
        for track, line in lines.items():
            for c, nn, a in zip(centre, normal, area):
                k = int(np.argmin(np.hypot(*(line.xyz[:, :2] - c[:2]).T)))
                if np.hypot(*(line.xyz[k, :2] - c[:2])) > 8.0 or abs(c[2] - line.xyz[k, 2]) > 7:
                    continue
                s = float(line.s[k])
                if abs(nn @ line.ahead(s)) < 0.95 or any(s0 - STATION_M <= s <= s1 + STATION_M for s0, s1 in stations[track]) \
                        or any(abs(s - m) <= STATION_M for m in mouths[track]):
                    continue
                found.setdefault((track, round(s)), [0.0, float(line.main[k])])[0] += a
        del tri
    out: list[tuple[str, float, int]] = []
    for (track, s), (a, main) in sorted(found.items()):
        if a >= MIN_PLATE_M2 and not (out and out[-1][0] == track and abs(out[-1][2] - s) <= 2):
            out.append((track, round(main, 1), s))  # one joint, not one per metre of a slanting plate
    return [(t, m) for t, m, _ in out]


def test() -> None:
    """A box meets a ring room reaching 0.3 m further left; a plate at x 0 faces the box (x > 0). From the ring's side
    one sees through the plate's back to a point past the box's left wall; with the plate drawn on both sides, not."""
    def facing(tris: list, axis: int, sign: float) -> list:
        return [t if np.sign(np.cross(t[1] - t[0], t[2] - t[0])[axis]) == sign else t[::-1] for t in tris]

    def quad(*c: tuple) -> list:
        a, b, cc, d = (np.array(p, float) for p in c)
        return [np.array([a, b, cc]), np.array([a, cc, d])]

    box = facing(quad((0, 2.75, 0), (20, 2.75, 0), (20, 2.75, 4), (0, 2.75, 4)), 1, -1)  # the box's left wall, facing in
    ring = facing(quad((-20, 3.05, 0), (0, 3.05, 0), (0, 3.05, 4), (-20, 3.05, 4)), 1, -1)
    strip = facing(quad((0, 2.75, 0), (0, 3.05, 0), (0, 3.05, 4), (0, 2.75, 4)), 0, 1)  # the plate past the box's wall, facing the box
    tri = np.array(box + ring + strip)
    none = np.zeros(len(tri), bool)
    point = np.array([[1.0, 3.2, 2.0]])
    assert seen(np.array([[-8.0, 1.3, 2.0]]), point, tri, none)[0] == 1, "a rider in the rings sees out through a plate's back"
    turned = np.concatenate([tri, np.array(strip)[:, ::-1]])
    assert seen(np.array([[-8.0, 1.3, 2.0]]), point, turned, np.zeros(len(turned), bool))[0] == 0, "a two-sided plate closes it"
    assert seen(np.array([[8.0, 1.3, 2.0]]), point, tri, none)[0] == 0, "from the box, its own wall stops the view"
    roof = np.array(facing(quad((-20, -1.0, 4.0), (40, -1.0, 4.0), (40, 8.0, 4.0), (-20, 8.0, 4.0)), 2, -1))  # one box over two tracks
    shared = np.concatenate([tri, roof])
    assert seen(np.array([[-8.0, 1.3, 2.0]]), point, shared, np.zeros(len(shared), bool))[0] == 0, "under a roof: still inside"
    print("ok")


def main() -> int:
    args = sys.argv[1:]
    if "--test" in args:
        test()
        return 0
    folder = None
    if "--models" in args:
        i = args.index("--models")
        folder, args = Path(args[i + 1]), args[:i] + args[i + 2:]
    places = [(args[0], float(a)) for a in args[1:]] if args else joints(folder)
    rows = [joint(t, s, folder) for t, s in places]
    for row in rows:
        print(row, flush=True)
    bad = [row for row in rows if "OPEN" in row]
    print(f"{len(rows)} joints, {len(bad)} open")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
