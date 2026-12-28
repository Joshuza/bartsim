"""Blank sign plates: a sign, exit, notice, board or plate that shows no words and no picture.

Every flat piece of a sign-like material with no picture of its own is tested: from points spread over its face a short ray
goes out of its front. Letters, symbols and pictures stand on a sign or just in front of it, so some rays meet them; a blank
plate's rays meet nothing. A piece covered all over within SEEN_M (a back to a wall, a face behind a picture) is never seen and
is left out, and so are faces under NARROW_M across (a box's sides) and tops and undersides. Reads only.

  tools/lidar/.venv/bin/python pipeline/check_blank_signs.py MODEL.glb [...]           every blank plate, one line each
  tools/lidar/.venv/bin/python pipeline/check_blank_signs.py --test MODEL.glb [...]    exit 1 for one not in KNOWN

Columns: model, material, area m2, size (across x up, m), s l h of its middle, its facing (glTF axes, y up), share of rays that
met something. KNOWN holds the plates that are blank on purpose, or whose real words no source shows, each with its reason."""
from __future__ import annotations

import re
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_step_soffits as cs  # noqa: E402
from check_signs import IS_SIGN, NOT_SIGN, first_hit, pieces  # noqa: E402
from glb import line_points, to_track  # noqa: E402
from lay_signs import GRID  # noqa: E402

PLATE = re.compile(r"sign|exit|notice|poster|board|plate|panel|led\b|screen|label|marker|lightbox|_red\b", re.I)
NOT_PLATE = re.compile(r"lamp|tube|globe|window|daylight|downlight|letters?\b|ink|words|text|glass|edge_plate|boarding|board_formed|kick|"
                       r"_go\b|blue_light|marker_blue|letters_lit", re.I)  # lamps, letters, and the green and blue lights, which are lamps
LED = re.compile(r"^stn_(?:[a-z0-9]+_)?led(?:_red|_sign)?(?:\.\d+)?$")  # sim/src/platformSigns.js LED_MATERIAL: the game writes on these
AHEAD_M, LEAST_M2, MOST_M2, NARROW_M, BEHIND_M, SEEN_M = 0.10, 0.01, 8.0, 0.15, 0.002, 1.0
BLANK, HIDDEN, MOST_RAYS = 0.02, 0.9, 160
# A plain board of any other material is a blank plate too when it is the size of a map or notice case and stands on a wall
# (South San Francisco's blue panel by the climbs, 1.0 x 1.25 m): a whole board (_boards) each way within PANEL_M, with a
# wall within PANEL_DEEP_M behind it all round its edges (_on_wall).
NOT_PANEL = re.compile(r"^stn_plain_\d|trim", re.I)  # the bake's merged finishes and the trims: frames, backs and box sides
PANEL_M, PANEL_DEEP_M, PANEL_SEEN_M, RING_M, WALL_SHARE = (0.6, 1.6), 0.12, 0.3, 0.08, 0.75  # a board under a stair is seen past the stair's side

# (model, material, size across x up within 4 cm): why it may stay as it is
KNOWN = {
    ("red_south_san_francisco", "stn_ss_red", None): "the red wall band and its trim, a finish and no sign",
    ("glen_park", "stn_white_panel", None): "the white wall cladding",
    ("montgomery", "stn_end_panel", None): "[CABCAM] the white wall cladding across both platform ends",
    ("glen_park", "stn_name_board", (0.16, 2.06)): "the name boards' ends; their faces carry GLEN PARK",
    ("glen_park", "stn_name_board", (0.15, 2.06)): "the name boards' ends",
    (None, "stn_sign_amber_0", (0.18, 0.19)): "the end of the amber square on an EXIT board, whose arrow is on its face",
    (None, "stn_sign_amber_board", None): "the black EXIT boards' ends and backs",
    ("red_macarthur", "stn_ma_sign", (0.40, 0.65)): "[7wOTtEzvqhg 9.5 s] framed notice cases on the canopy's end blocks; no source shows their words",
    (None, "stn_ma_sign", (0.38, 0.33)): "ticket machine screens (station_down.ticket_machines), a lit screen",
    (None, "stn_dc_sign", (0.38, 0.33)): "ticket machine screens (station_down.ticket_machines), a lit screen",
    (None, "stn_hall_screen", (0.38, 0.33)): "ticket machine screens (station_down.ticket_machines), a lit screen",
    (None, "stn_sb_screen", (0.38, 0.33)): "ticket machine screens (station_down.ticket_machines), a lit screen",
    ("red_19th_street_oakland", "stn_name_plate", (1.52, 0.77)): "the backs of the name plates, toward the trackway walls of the tunnel model",
    ("red_el_cerrito_plaza", "stn_ecp_sign", (3.35, 0.47)): "the backs of the lit names over the doors, lettered on the hall's side only",
    ("red_el_cerrito_del_norte", "stn_ecd_sign", None): "[CABCAM] white notices high on the platform cabinet; no source shows their words",
    ("red_el_cerrito_plaza", "stn_ecp_label", None): "[CABCAM] white notices high on the platform cabinet; no source shows their words",
    ("balboa_park", "stn_poster_case", (0.40, 1.70)): "the ends of the poster cases; the posters are on their faces",
    ("red_el_cerrito_plaza", "stn_hall_board", (0.70, 0.70)): "the Addfare cube's sides; its words face the gates",
}


# Like KNOWN, but only for the plates at these places (s, l, h of the plate's middle, within AT_M). Empty: the
# 12th and 19th St end gates have Embarcadero's bold DANGER sheet.
AT_M = 0.03
KNOWN_AT: dict = {}


def _known(model: str, material: str, size: tuple[float, float], at: tuple[float, float, float] | None = None) -> str | None:
    """Why the plate may stay blank, or None. A KNOWN_AT entry counts only with `at`, the plate's s, l, h, near one of its places."""
    def same(m, mat, shape) -> bool:
        return m in (None, model) and mat == material.split(".")[0] and (shape is None or all(
            abs(a - b) < 0.04 for a, b in zip(sorted(shape), sorted(size))))
    for key, why in KNOWN.items():
        if same(*key):
            return why
    for key, (why, places) in KNOWN_AT.items():
        if at is not None and same(*key) and any(all(abs(a - b) <= AT_M for a, b in zip(at, place)) for place in places):
            return why
    return None


def _face(n: np.ndarray, corners: np.ndarray) -> tuple[float, float] | None:
    """The face's size across and up, or None for a top, an underside or a face too narrow to be a sign (glTF's y is up)."""
    if abs(n[1]) > 0.7:
        return None
    across = np.cross([0.0, 1.0, 0.0], n)
    across /= np.linalg.norm(across)
    wide, tall = float(np.ptp(corners @ across)), float(np.ptp(corners[:, 1]))
    return None if min(wide, tall) < NARROW_M else (wide, tall)


def _boards(tris: np.ndarray, normal: np.ndarray) -> np.ndarray:
    """The number of the board each triangle belongs to: in one plane and touching within 1 cm, so that a face cut into pieces is
    one board, and cladding tiled edge to edge is one wide wall."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    from scipy.spatial import cKDTree

    mid = tris.mean(1)
    plane = np.concatenate([np.round(normal * 20), np.round(np.einsum("ij,ij->i", mid, normal) * 100)[:, None]], 1)
    _, group = np.unique(plane, axis=0, return_inverse=True)
    lo, hi, pairs = tris.min(1), tris.max(1), []
    for g in np.unique(group):
        mine = np.flatnonzero(group.ravel() == g)
        if len(mine) > 1:
            near = np.array(sorted(cKDTree(mid[mine]).query_pairs(2.0)), int).reshape(-1, 2)
            a, b = mine[near[:, 0]], mine[near[:, 1]]
            touch = ((hi[a] + 0.01 >= lo[b]) & (hi[b] + 0.01 >= lo[a])).all(1)
            pairs.append(np.stack([a[touch], b[touch]], 1))
    pairs = np.concatenate(pairs) if pairs else np.zeros((0, 2), int)
    return connected_components(coo_matrix((np.ones(len(pairs)), (pairs[:, 0], pairs[:, 1])), shape=(len(tris),) * 2), directed=False)[1]


def _on_wall(face: np.ndarray, n: np.ndarray, every: np.ndarray, low: np.ndarray, high: np.ndarray, owner: np.ndarray, k: int) -> bool:
    """Whether a board hangs on a wall: rays back from a ring just outside its edges meet something within PANEL_DEEP_M behind its face
    (the ends of a box or a sign hanging in the air have nothing there)."""
    corners = face.reshape(-1, 3)
    across = np.cross([0.0, 1.0, 0.0], n)
    across /= np.linalg.norm(across)
    a, b = corners @ across, corners[:, 1]
    mid = corners.mean(0)
    edge = np.linspace(0, 1, 6)
    ring = [(a.min() - RING_M + (np.ptp(a) + 2 * RING_M) * f, side) for f in edge for side in (b.min() - RING_M, b.max() + RING_M)]
    ring += [(side, b.min() + np.ptp(b) * f) for f in edge[1:-1] for side in (a.min() - RING_M, a.max() + RING_M)]
    pts = np.array([mid + across * (x - mid @ across) + np.array([0.0, y - mid[1], 0.0]) for x, y in ring]) + n * BEHIND_M
    lo, hi = np.minimum(pts.min(0), (pts - n * PANEL_DEEP_M).min(0)) - 0.01, np.maximum(pts.max(0), (pts - n * PANEL_DEEP_M).max(0)) + 0.01
    back = np.flatnonzero((high >= lo).all(1) & (low <= hi).all(1))
    back = back[owner[back] != k]
    if not len(back):
        return False
    return float((first_hit(pts, -n, every[back], PANEL_DEEP_M + BEHIND_M) < PANEL_DEEP_M + BEHIND_M).mean()) >= WALL_SHARE


def _share(pts: np.ndarray, n: np.ndarray, every: np.ndarray, near: np.ndarray, seen: float = SEEN_M) -> float | None:
    """The share of rays out of the face that meet something within AHEAD_M, or None when it is covered all over."""
    if not len(near):
        return 0.0
    gone = first_hit(pts - n * BEHIND_M, n, every[near], seen + BEHIND_M)  # from just behind: a wall flush with the face counts
    if float((gone < seen + BEHIND_M).mean()) > HIDDEN:
        return None
    return float((gone < AHEAD_M + BEHIND_M).mean())


def scan(path: Path, line) -> list[tuple]:
    glb, parts, world = cs.load(path)
    pictured = {m["name"] for m in glb.json["materials"] if "baseColorTexture" in m.get("pbrMetallicRoughness", {})}
    tris = [w[p.triangles] for p, w in zip(parts, world)]
    every = np.concatenate(tris)
    owner = np.concatenate([np.full(len(t), k) for k, t in enumerate(tris)])
    low, high = every.min(1), every.max(1)
    found = []
    for k, part in enumerate(parts):
        name = part.material
        if name in pictured or LED.match(name) or NOT_PLATE.search(name) or NOT_SIGN.search(name):
            continue
        panel = not (PLATE.search(name) or IS_SIGN.search(name))  # any other plain material counts only as a PANEL-sized board on a wall
        if panel and NOT_PANEL.search(name):
            continue
        t = tris[k]
        cross = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
        size = np.linalg.norm(cross, axis=1)
        t, cross, size = t[size > 1e-9], cross[size > 1e-9], size[size > 1e-9]
        if not len(t):
            continue
        normal = cross / size[:, None]
        ids = _boards(t, normal) if panel else pieces(t, normal)
        for piece in np.unique(ids):
            mine = ids == piece
            area = size[mine].sum() / 2
            n = normal[mine][np.argmax(size[mine])]
            shape = _face(n, t[mine].reshape(-1, 3)) if LEAST_M2 <= area <= MOST_M2 else None
            if shape is None or panel and not (all(PANEL_M[0] <= v <= PANEL_M[1] for v in shape) and area > 0.8 * shape[0] * shape[1]):
                continue
            pts = np.einsum("gk,tkj->tgj", GRID, t[mine]).reshape(-1, 3)
            if len(pts) > MOST_RAYS:
                pts = pts[np.random.default_rng(0).choice(len(pts), MOST_RAYS, replace=False)]
            mid = pts.mean(0)
            pts = mid + 0.85 * (pts - mid)  # off the rim, where frames and cases meet the face
            box_lo = np.minimum(pts.min(0), (pts + n * SEEN_M).min(0)) - 0.01
            box_hi = np.maximum(pts.max(0), (pts + n * SEEN_M).max(0)) + 0.01
            near = np.flatnonzero((high >= box_lo).all(1) & (low <= box_hi).all(1))
            if panel and not _on_wall(t[mine], n, every, low, high, owner, k):
                continue
            share = _share(pts, n, every, near[owner[near] != k], PANEL_SEEN_M if panel else SEEN_M)
            if share is None or share >= BLANK:
                continue
            s, l, h = to_track(mid[None], line)[0]
            found.append((path.stem, name, round(area, 3), shape, round(s, 2), round(l, 2), round(h, 2), " ".join(f"{x:+.0f}" for x in n), round(share, 3)))
    return found


def main(args: list[str]) -> int:
    testing = args[:1] == ["--test"]
    line, bad = line_points("centerline_red"), 0
    for arg in args[testing:]:
        for row in scan(Path(arg), line):
            why = _known(row[0], row[1], row[3], row[4:7])
            if testing and why:
                continue
            bad += 1
            print("\t".join(f"{x[0]:.2f}x{x[1]:.2f}" if isinstance(x, tuple) else str(x) for x in row) + (f"\t{why}" if why else ""), flush=True)
    if testing and bad:
        print(f"{bad} blank sign plates: give them their words or picture, or add them to KNOWN with the reason", file=sys.stderr)
    return 1 if testing and bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
