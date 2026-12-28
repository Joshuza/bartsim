"""Measure the thin seams left where tunnel pieces and stations meet, for blender/build_tunnel_seams.py to close.

    python3 pipeline/tunnel_seams.py [--models FOLDER] [--out FILE]     writes data/tunnel_kit/seams.json unless --out

A tunnel's rings stand square to the track, which climbs; a station's walls stand plumb. Both stop at the same place, so
a wedge stays open between them, up to 16 cm wide near the roof. This looks at cuts across the track every
centimetre round each joint. Where a ray from the middle of the tunnel gets out between two walls that are flush, the place
goes in the list: two edges a little behind the walls, one on each side of the gap. Most seams show only something dark
behind them; only those that can be seen through from the track are kept. The larger holes are listed by hand in tunnel_plates.py and
added to the same list.
"""
import argparse
import json
from pathlib import Path

import numpy as np

from place_mileposts import TUNNELS
import tunnel_pipe_ends
import tunnel_plates
from tunnel_sections import SF, Line, triangles

ROOT = SF.parent.parent
OUT = ROOT / "data" / "tunnel_kit" / "seams.json"
LINES = {"north": "centerline_red", "south": "centerline_red_toward_millbrae"}
STEP_M, REACH_M, EYE_UP_M = 0.01, 0.45, 2.0
VOID_M = 15.0  # a ray that meets nothing nearer has got out
SEAM_M = (0.02, 0.5)  # a narrower gap is only two edges touching; a wider one is a room or a doorway
BEHIND_M, LAP_M = 0.03, 0.02  # how far behind the walls the strip lies, and how far it reaches past the gap
FLUSH_M = 0.03  # where the two walls are further apart than this there is a step, and a strip would stand out in front of it
EYES_M, EYE_CAB_M = (-12.0, -5.0, -2.0, 2.0, 5.0, 12.0), 2.6  # where to look from, and how high over the rail
MIN_RAYS, SPREAD = 5, 2
LAST_S = 1.0  # up to here the sky and the trees show through a seam; under the city a gap only shows darkness
ANGLES = np.radians(np.arange(360.0))
RAYS = np.stack([np.cos(ANGLES), np.sin(ANGLES)], 1)


def models(instead: Path | None) -> list[tuple[float, float, Path]]:
    out = []
    for f in sorted((SF / "models.d").glob("*.json")):
        d = json.loads(f.read_text())
        if d.get("kind") in ("tunnel", "station") and not any(w in d["url"] for w in ("mileposts", "tunnel_seams")):
            path = SF.parent / d["url"]
            trial = instead / path.name if instead else path
            out.append((d["s0"], d["s1"], trial if trial.is_file() else path))
    return out


def depths(tri: np.ndarray, line: Line, own: float) -> np.ndarray:
    """How far each ray goes in the cut across the track at own, up to VOID_M."""
    middle, ahead = line.pos(own) + [0, 0, EYE_UP_M], line.ahead(own)
    at = tri - middle
    along = at @ ahead
    cut = (along.min(1) < 0) & (along.max(1) >= 0)
    at, along = at[cut], along[cut]
    if not len(at):
        return np.full(len(RAYS), VOID_M)
    behind, n = along < 0, np.arange(len(at))
    lone = np.where(behind.sum(1) == 1, behind.argmax(1), (~behind).argmax(1))  # the corner alone on its side
    flat = np.stack([at @ np.array([-ahead[1], ahead[0], 0]), at[..., 2]], -1)
    ends = []
    for k in (1, 2):
        other = (lone + k) % 3
        share = (along[n, lone] / (along[n, lone] - along[n, other]))[:, None]
        ends.append(flat[n, lone] + (flat[n, other] - flat[n, lone]) * share)
    a, e = ends[0], ends[1] - ends[0]
    with np.errstate(all="ignore"):
        det = RAYS[:, :1] * e[:, 1] - RAYS[:, 1:] * e[:, 0]
        far = (a[:, 0] * e[:, 1] - a[:, 1] * e[:, 0]) / det
        where = (a[:, 0] * RAYS[:, 1:] - a[:, 1] * RAYS[:, :1]) / det
    hit = (np.abs(det) > 1e-9) & (where >= -1e-4) & (where <= 1.0001) & (far > 0.05)
    return np.minimum(np.where(hit, far, VOID_M).min(1), VOID_M)


def gaps(own: np.ndarray, deep: np.ndarray) -> dict[int, tuple[float, float, float]]:
    """{ray: (from, to, how far out the strip goes)} for the rays that get out between two walls."""
    out = {}
    for k in range(deep.shape[1]):
        open_ = np.flatnonzero(deep[:, k] >= VOID_M)
        if not len(open_) or open_[0] == 0 or open_[-1] == len(own) - 1:
            continue
        i, j = open_[0] - 1, open_[-1] + 1
        if not SEAM_M[0] <= own[j] - own[i] - STEP_M <= SEAM_M[1]:
            continue
        if abs(deep[i, k] - deep[j, k]) <= FLUSH_M:
            out[k] = (own[i] - LAP_M, own[j] + LAP_M, max(deep[i, k], deep[j, k]) + BEHIND_M)
    return out


def around(parts: list[np.ndarray], here: np.ndarray, reach: float) -> np.ndarray:
    return np.concatenate([t[((t[..., :2].min(1) < here + reach) & (t[..., :2].max(1) > here - reach)).all(1)] for t in parts])


def strips(line: Line, found: dict) -> list[list[list[list[float]]]]:
    """The gaps as strips of world points, [near edge, far edge] per ray, each a little wider than the gap."""
    wide = dict(found)
    for k in found:
        for d in range(-SPREAD, SPREAD + 1):
            wide.setdefault((k + d) % 360, found[k])
    out, run = [], []
    start = next((k for k in range(360) if k not in wide), 0)
    for k in [(start + i) % 360 for i in range(361)]:
        if k in wide and len(run) < 361:
            a, b, r = wide[k]
            run.append([[round(float(v), 4) for v in edge(line, q, r, k)] for q in (a, b)])
        elif run:
            out.append(run)
            run = []
    return out + ([run] if run else [])


def edge(line: Line, own: float, far: float, ray: int) -> np.ndarray:
    ahead = line.ahead(own)
    left = np.array([-ahead[1], ahead[0], 0])
    return line.pos(own) + left * far * RAYS[ray, 0] + np.array([0, 0, EYE_UP_M + far * RAYS[ray, 1]])


def seen_through(tri: np.ndarray, line: Line, own: float, found: list) -> int:
    """How many sight lines from the track get out through the strips' places. tri is everything near the joint."""
    aims = np.array([np.add(a, np.subtract(b, a) * share) for strip in found for a, b in strip[::3] for share in (0.3, 0.5, 0.7)])
    e1, e2, out = tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0], 0
    for eye in (line.pos(own + d) + [0, 0, EYE_CAB_M] for d in EYES_M):
        a = tri[:, 0] - eye
        q = np.cross(-a, e1)
        for ray in aims - eye:
            with np.errstate(all="ignore"):
                p = np.cross(ray, e2)
                det = (e1 * p).sum(1)
                u, v, far = -(a * p).sum(1) / det, (q @ ray) / det, (e2 * q).sum(1) / det
                out += not ((u >= -1e-6) & (v >= -1e-6) & (u + v <= 1 + 1e-6) & (far > 0)).any()
    return out


def joints(all_models: list) -> list[float]:
    """Every place (main s) where a model or a section of the San Francisco tunnels ends, under a roof, up to LAST_S."""
    used = json.loads((ROOT / "data/tunnel_kit/sections_used.json").read_text())
    ends = sorted({round(v, 2) for a, b, _ in all_models for v in (a, b)} | {round(r[k], 2) for r in used for k in ("s0", "s1")})
    ends = [e for e in ends if e <= LAST_S and any(a + 1 < e < b - 1 for a, b in TUNNELS)]
    return [e for i, e in enumerate(ends) if i == 0 or e - ends[i - 1] > REACH_M]


def main() -> None:
    ask = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ask.add_argument("--models", type=Path, help="a folder of models to use in place of the live ones")
    ask.add_argument("--out", type=Path, default=OUT)
    args = ask.parse_args()
    all_models, rows = models(args.models), []
    for track, name in LINES.items():
        line = Line(name)
        for s in joints(all_models):
            own = np.arange(line.own(s) - REACH_M, line.own(s) + REACH_M, STEP_M)
            here = line.pos(line.own(s))[:2]
            wide = around([triangles(p) for a, b, p in all_models if a - 150 <= s <= b + 150], here, 60)
            near = around([wide], here, 20)
            found = gaps(own, np.array([depths(near, line, q) for q in own]))
            shown = seen_through(wide, line, line.own(s), strips(line, found)) if len(found) >= MIN_RAYS else 0
            if shown:
                width = max(b - a for a, b, _ in found.values()) - 2 * LAP_M
                rows.append({"track": track, "s": s, "width": round(float(width), 2), "rays": len(found), "shown": shown, "strips": strips(line, found)})
                print(track, s, f"{len(found)} of 360 rays, {width:.2f} m wide, {shown} sight lines get out", flush=True)
    plates, ends = tunnel_plates.rows(), tunnel_pipe_ends.rows()
    args.out.write_text(json.dumps(rows + plates + ends))
    print(len(rows), "seams,", len(plates), "plates and pipe ends at", len(ends), "places")


if __name__ == "__main__":
    main()
