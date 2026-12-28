"""The banks that carry the Richmond Greenway up to its box over the line at s 39375.

The path lies on the old Santa Fe grade, 4 to 5 m over the rail on both sides of the cut (OpenStreetMap ways 45302086 and 45302088;
in USGS 3DEP lidar a broad bank with a flat top). The near tile raises our ground behind the cut's walls, but beside the box itself, where
no cut wall stands, it runs level with the track, so the roof ended in a sharp corner over a hole. This lays the lidar's own ground over
ours wherever ours lies lower, takes it down to ours at the bank's far ends, and paints the path on top.

ASSUMED: the path is 3 m of asphalt with a strip of gravel along each side (NAIP shows a pale strip about that wide).

  tools/lidar/.venv/bin/python pipeline/greenway_bank.py [OUT_DIR]
Reads  data/open_air/red_north/{lidar_s39000.npz,walls.json}, data/open_air/cache/osm_red_north.json, the near tiles of s 39000 and 39500 as
       built (assets/sf/ground_red): run it again when those change.
Writes data/open_air/red_north/greenway_bank.json and .jpg (blender/build_greenway_underpass.py builds them).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import gaussian_filter

import red_line_ground as rg
from gltf_patch import Patch
from ground_paint import painted

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "open_air" / "red_north"
STEP_M = 2.5
# A bank's stretch, the lengths over which its two ends come down to our ground, and how far it may reach from the track.
SIDES = {"right": {"s": (39235.0, 39432.0), "fade": (35.0, 45.0), "out": 34.0, "way": 45302086},
         "left": {"s": (39372.0, 39500.0), "fade": (10.0, 45.0), "out": 36.0, "way": 45302088}}
BRIDGE_WAY = 35553237
WALL_BACK_M, OPEN_M = 0.35, 6.5  # behind a cut wall's face (it is 0.4 thick); where there is no wall, the bank starts this far from the track
LEAST_M, OVER_M, BY_PATH_M = 0.15, 0.12, 4.0  # it is laid where the lidar is this much over our ground, and this far over ours along the path
TUCK_M = 0.35  # where the lidar lies under our ground the bank goes this far under it, so the two cross at an angle and never lie in one plane
UNDER_WALL_M = 0.10  # a bank stays this far under the concrete of the wall that holds it
BOX_WALLS = {"right": (39352.0, 39373.0, 6.4), "left": (39379.0, 39400.0, 7.4)}  # the box's own walls where no cut wall holds the bank: s, s, the back's l
ROOF_TOP_M, ROOF_NEAR_M = 4.75, 5.0  # build_greenway_underpass.py ROOF_U; the ground comes up to the roof's edge over this distance
UNDER_ROOF_M = 0.06
PX_M, PATH_M, SHOULDER_M = 0.2, 3.0, 0.6
ASPHALT, GRAVEL = (74, 73, 72), (124, 114, 100)  # as the painted ground's streets and bare earth


def mid_s(l: np.ndarray) -> np.ndarray:
    return 39375.4 + 2.625 * l  # build_greenway_underpass.py MID_S, ALONG_PER_LEFT


def ground(tile: int, middle: np.ndarray, reach_m: float = 220.0) -> np.ndarray:
    """The triangles of a near tile's earth (not its streets) as built, x east, y north, z up."""
    model, found = Patch(ROOT / f"assets/sf/ground_red/near_s{tile}.glb"), []
    for mesh in model.g["meshes"]:
        for p in mesh["primitives"]:
            if model.g["materials"][p["material"]]["name"].startswith(f"red_ground_near_s{tile}"):
                v = model.array(p["attributes"]["POSITION"]).astype(float)
                found.append(np.column_stack([v[:, 0], -v[:, 2], v[:, 1]])[model.array(p["indices"]).astype(int).reshape(-1, 3)])
    tris = np.concatenate(found)
    flat = np.abs(np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])[:, 2])  # twice its area on the map: an upright one has none
    return tris[(np.hypot(*(tris[:, 0, :2] - middle).T) < reach_m) & (flat > 1e-4)]


def off(line: np.ndarray, xy: np.ndarray) -> np.ndarray:
    """How far each place lies from a bent line."""
    a, d = line[:-1, None], np.diff(line, axis=0)[:, None]
    t = np.clip(((xy - a) * d).sum(-1) / (d * d).sum(-1), 0, 1)[..., None]
    return np.hypot(*np.moveaxis(xy - a - t * d, -1, 0)).min(0)


class Place:
    """Our track, both grounds and the walls, all by (s, l) with heights over the rail."""

    def __init__(self) -> None:
        self.line = np.array([p[:4] for p in json.loads((ROOT / "assets/sf/centerline_red.json").read_text())["points"]], float)
        self.line = self.line[(self.line[:, 0] > 39100) & (self.line[:, 0] < 39650)]
        lidar = np.load(DATA / "lidar_s39000.npz")
        self.corner, self.lidar = lidar["near_box"][:2], gaussian_filter(np.where(np.isfinite(lidar["dtm"]), lidar["dtm"], 16.0), 1.0)
        self.tris = np.concatenate([ground(s, self.xyz(np.array([39370.0]), np.array([0.0]))[0, :2]) for s in (39000, 39500)])
        self.walls = {"left": [], "right": []}
        for run in json.loads((DATA / "walls.json").read_text())["walls"]:
            if run["s1"] > 39240 and run["s0"] < 39500:
                p = np.array(run["points"], float)
                s, l, rail = self.beside(p[:, :2])
                self.walls[run["side"]].append((s, abs(l), p[:, 3] - rail))

    def drawn(self, xy: np.ndarray) -> np.ndarray:
        """The height of the top drawn ground at each place."""
        a, b, c = self.tris.transpose(1, 0, 2)
        size = (b[:, 1] - c[:, 1]) * (a[:, 0] - c[:, 0]) + (c[:, 0] - b[:, 0]) * (a[:, 1] - c[:, 1])
        high = []
        for x, y in xy:
            u = ((b[:, 1] - c[:, 1]) * (x - c[:, 0]) + (c[:, 0] - b[:, 0]) * (y - c[:, 1])) / size
            v = ((c[:, 1] - a[:, 1]) * (x - c[:, 0]) + (a[:, 0] - c[:, 0]) * (y - c[:, 1])) / size
            on = (u > -1e-6) & (v > -1e-6) & (u + v < 1 + 1e-6)
            high.append((u * a[:, 2] + v * b[:, 2] + (1 - u - v) * c[:, 2])[on].max(initial=-99.0))
        assert min(high) > 0, "a place outside the near tiles"
        return np.array(high)

    def xyz(self, s: np.ndarray, l: np.ndarray) -> np.ndarray:
        x, y, z = (np.interp(s, self.line[:, 0], self.line[:, k]) for k in (1, 2, 3))
        dx, dy = (np.interp(s + 1, self.line[:, 0], self.line[:, k]) - np.interp(s - 1, self.line[:, 0], self.line[:, k]) for k in (1, 2))
        n = np.hypot(dx, dy)
        return np.column_stack([x - l * dy / n, y + l * dx / n, z])

    def beside(self, xy: np.ndarray) -> tuple:
        k = np.clip(np.hypot(*(self.line[:, None, 1:3] - xy).transpose(2, 0, 1)).argmin(0), 1, len(self.line) - 2)
        t = self.line[k + 1, 1:3] - self.line[k - 1, 1:3]
        t /= np.hypot(*t.T)[:, None]
        d = xy - self.line[k, 1:3]
        return self.line[k, 0] + (d * t).sum(1), t[:, 0] * d[:, 1] - t[:, 1] * d[:, 0], self.line[k, 3]

    def inner(self, side: str, s: np.ndarray) -> tuple:
        """How far out the bank starts at s, and the highest it may stand there."""
        start, top = np.full(len(s), OPEN_M), np.full(len(s), np.nan)
        for ws, wl, wt in self.walls[side]:
            order = np.argsort(ws)
            on = (s >= ws.min()) & (s <= ws.max())
            start[on], top[on] = np.interp(s[on], ws[order], wl[order]) + WALL_BACK_M, np.interp(s[on], ws[order], wt[order]) - UNDER_WALL_M
        s0, s1, l = BOX_WALLS[side]
        on = (s >= s0) & (s <= s1)
        start[on], top[on] = l + 0.1, ROOF_TOP_M - UNDER_ROOF_M
        return start, top


def bank(place: Place, side: str, lines: list[np.ndarray]) -> dict:
    cfg, sign = SIDES[side], -1.0 if side == "right" else 1.0
    s = np.arange(*cfg["s"], STEP_M)
    start, top = place.inner(side, s)
    share = np.linspace(0, 1, round((cfg["out"] - OPEN_M) / STEP_M) + 1)
    l = sign * (start[:, None] + (cfg["out"] - start)[:, None] * share)
    flat = place.xyz(np.repeat(s, l.shape[1]), l.ravel())
    ours = place.drawn(flat[:, :2])
    i, j = ((flat[:, :2] - place.corner) / 0.5).astype(int).T
    real = place.lidar[j, i]
    # The roof: how far a place lies outside its slab along the line, 0 on it.
    past = np.maximum(np.abs(np.repeat(s, l.shape[1]) - mid_s(l.ravel())) - 13.3, 0) * 0.36  # along the line, so times the sine of 21 degrees
    beyond = np.maximum(np.abs(l.ravel()) - (10.0 if side == "right" else 12.0), 0)
    near = np.clip(1 - np.hypot(past, beyond) / ROOF_NEAR_M, 0, 1) * (np.abs(l.ravel()) > 6.3) * (real - flat[:, 2] > 2.0)
    real += near * (flat[:, 2] + ROOF_TOP_M - UNDER_ROOF_M - real)
    a, c = cfg["fade"]
    ends = np.clip(np.minimum((s - s[0]) / a, (s[-1] - s) / c), 0, 1)
    ends = np.repeat(ends * ends * (3 - 2 * ends), l.shape[1])
    along = np.minimum.reduce([off(line, flat[:, :2]) for line in lines]) < BY_PATH_M
    up = ours + np.maximum(real - ours, 0) * ends
    up = np.where(along & (ends > 0), np.maximum(up, ours + OVER_M), np.where(up - ours > LEAST_M, up, ours - TUCK_M))
    up, ours = up.reshape(l.shape), ours.reshape(l.shape)
    # The back of a wall is filled to just under its top and the bank may rise from there one in one; without a wall it starts in our ground.
    walled, rail = np.isfinite(top), flat[:, 2].reshape(l.shape)
    limit = rail + np.where(walled, top, 99.0)[:, None] + np.abs(l) - start[:, None]
    up = np.minimum(up, limit)
    up[:, 0] = np.where(walled & (up[:, 1] > ours[:, 1]), np.minimum(up[:, 1], limit[:, 0]), ours[:, 0] - TUCK_M)
    points = np.column_stack([flat[:, :2], up.ravel()]).reshape(*l.shape, 3)
    over = up - ours
    seen = np.maximum.reduce([over[:-1, :-1], over[1:, :-1], over[:-1, 1:], over[1:, 1:]]) > 0
    return {"rows": points.round(3).tolist(), "seen": seen.tolist(), "side": side}


def paths() -> list[np.ndarray]:
    """The path on both banks, from the map, joined to the bridge's ends."""
    frame, found = rg.Line().frame, {}
    for way in json.loads((ROOT / "data/open_air/cache/osm_red_north.json").read_text())["elements"]:
        if way.get("id") in (BRIDGE_WAY, *(c["way"] for c in SIDES.values())) and way["type"] == "way":
            found[way["id"]] = frame.en([(q["lat"], q["lon"]) for q in way["geometry"]])
    assert len(found) == 3, found.keys()
    return list(found.values())


def picture(box: tuple, lines: list[np.ndarray]) -> Image.Image:
    wide = 4  # drawn larger and brought down, for even edges
    ground = painted(box, ["near_s39000", "near_s39500"], PX_M)
    mask = {w: Image.new("L", (ground.width * wide, ground.height * wide)) for w in (PATH_M + 2 * SHOULDER_M, PATH_M)}
    for (w, m), paint in zip(mask.items(), (GRAVEL, ASPHALT)):
        d = ImageDraw.Draw(m)
        for line in lines:
            at = [((x - box[0]) / PX_M * wide, (box[3] - y) / PX_M * wide) for x, y in line]
            d.line(at, fill=255, width=round(w / PX_M * wide), joint="curve")
        ground.paste(Image.new("RGB", ground.size, paint), mask=m.resize(ground.size, Image.LANCZOS))
    return ground


def main() -> None:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else DATA
    place = Place()
    lines = paths()
    banks = [bank(place, side, lines) for side in SIDES]
    points = np.concatenate([np.array(b["rows"]).reshape(-1, 3) for b in banks])
    box = tuple(float(v) for v in (*points[:, :2].min(0) - 1, *points[:, :2].max(0) + 1))
    picture(box, lines).save(out / "greenway_bank.jpg", quality=88)
    (out / "greenway_bank.json").write_text(json.dumps({"box": box, "banks": banks, "s0": SIDES["right"]["s"][0], "s1": SIDES["left"]["s"][1]}))
    for b in banks:
        print(b["side"], np.array(b["rows"]).shape, "cells seen", int(np.sum(b["seen"])))


if __name__ == "__main__":
    main()
