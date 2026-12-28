"""BART's directional bars as the photos show them, on a finished station model, without a bake.

BART's Accessibility Guide (May 2026) says the bars mark the entrances to the two middle cars of a train. In photos of fifteen
stations they are a dark ribbed panel about a foot deep, right behind the black door tile, its ribs running toward the train.
So the four middle door tiles of each platform face (doors 9 to 12 of a 10-car train's 20 first and third doors) get a panel,
and the yellow 3 ft by 4 ft patch between two cars becomes floor again.

    tools/lidar/.venv/bin/python pipeline/door_bars.py IN.glb OUT.glb MODEL      MODEL such as red_daly_city; twice changes nothing

Richmond's November 2025 photo shows the newer kind, 3 ft along the platform and 4 ft into it, yellow, behind a door tile.
Stations in neither list have no photo of a panel and get none.

The panel is the door tile's own strip mirrored over its inner edge, so it has the tile's material and baked light."""
from __future__ import annotations

import io
import json
import re
import sys
from pathlib import Path

import numpy as np
from PIL import Image, JpegImagePlugin

from lay_signs import Glb

DOOR = re.compile(r"stn_(\w\w_|sfo_|ecd_|ecp_)?(door_tile|tactile_black)(\.s.*)?$")
YELLOW = re.compile(r"stn_(\w\w_|sfo_|ecd_|ecp_)?(tactile|tactile_yellow)(\.s.*)?$")
DEEP, RIBS, GAP, LIFT = 0.305, 14, 0.35, 0.006  # [PHOTO] half as deep as the 0.61 m tile; about 14 ribs along it with narrow dark gaps; LIFT clears the web copy's rounding
DARK_AT = {"montgomery", "civic_center", "embarcadero", "glen_park", "balboa_park", "16th_mission", "24th_mission", "west_oakland",
           "red_12th_street_oakland_city_center", "red_daly_city", "red_north_berkeley", "red_san_bruno", "red_south_san_francisco",
           "red_san_francisco_international_airport"}
YELLOW_AT = {"red_richmond"}
DONE = "door_bars"  # the mark in the file's extras that this has run
PATCH = (0.914, 1.219)
PITCH = (9.9, 11.4)  # metres between neighbouring first and third doors


def pieces(glb, parts, rule, level=False):
    """Connected pieces of the materials that fit: lists of (part, triangle index), with their corners in the station."""
    rows, keys = [], {}
    parent = []

    def top(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for part in parts:
        if not rule.match(part.material):
            continue
        pos = world(glb, part)
        for k, t in enumerate(part.triangles):
            if level and np.ptp(pos[t][:, 1]) > 0.0015:
                continue
            parent.append(len(parent))
            me = parent[-1]
            rows.append((part, k, pos[t]))
            for corner in np.round(pos[t] * (500, 1000, 500)).astype(int):
                other = keys.setdefault(tuple(corner), me)
                parent[top(me)] = top(other)
    groups = {}
    for i, row in enumerate(rows):
        groups.setdefault(top(i), []).append(row)
    return list(groups.values())


def world(glb, part):
    pos = glb.read(part.primitive["attributes"]["POSITION"]).astype(float)
    return pos @ part.place[:3, :3].T + part.place[:3, 3]


def frame(points):
    """Middle, long direction in plan and length of a door tile, by its corners' spread."""
    flat = np.unique(np.round(points[:, [0, 2]], 3), axis=0)
    mid = (flat.min(0) + flat.max(0)) / 2
    best, along = 1e9, None
    for angle in np.linspace(0, np.pi, 721)[:-1]:  # the narrowest way across the tile
        way = np.array([np.cos(angle), np.sin(angle)])
        width = np.ptp(flat @ np.array([-way[1], way[0]]))
        if width < best:
            best, along = width, way
    across = np.array([-along[1], along[0]])
    mid = along * (flat @ along).min() / 2 + along * (flat @ along).max() / 2 + across * ((flat @ across).min() + (flat @ across).max()) / 2
    return np.array([mid[0], points[:, 1].max(), mid[1]]), along, np.ptp(flat @ along), best


def chains(tiles):
    """Door tiles in order along each platform face."""
    left, out = set(range(len(tiles))), []
    mids = np.array([t["mid"][[0, 2]] for t in tiles])

    def follow(i, sign):
        run = []
        while True:
            away = mids - mids[i]
            along = away @ tiles[i]["along"] * sign
            side = np.abs(away @ np.array([-tiles[i]["along"][1], tiles[i]["along"][0]]))
            near = [j for j in left if PITCH[0] < along[j] < PITCH[1] and side[j] < 0.9]
            if not near:
                return run
            j = min(near, key=lambda j: side[j])
            sign = sign if tiles[i]["along"] @ tiles[j]["along"] > 0 else -sign
            left.discard(j)
            run.append(j)
            i = j

    while left:
        i = left.pop()
        ahead = follow(i, 1)
        out.append(follow(i, -1)[::-1] + [i] + ahead)
    return out


class Floors:
    """Every level triangle of the model, to find what lies at a spot."""

    def __init__(self, glb, parts):
        rows = []
        for n, part in enumerate(parts):
            pos = world(glb, part)[part.triangles]
            normal = np.cross(pos[:, 1] - pos[:, 0], pos[:, 2] - pos[:, 0])
            size = np.linalg.norm(normal, axis=1)
            for k in np.flatnonzero((normal[:, 1] > 0.99 * size) & (size > 1e-9)):
                rows.append((n, k, pos[k]))
        self.rows, self.tri = rows, np.array([r[2] for r in rows])
        self.low, self.high = self.tri.min(1), self.tri.max(1)

    def at(self, x, z, low, high):
        ok = (self.low[:, 0] <= x) & (self.high[:, 0] >= x) & (self.low[:, 2] <= z) & (self.high[:, 2] >= z) & (self.low[:, 1] < high) & (self.high[:, 1] > low)
        found = []
        for i in np.flatnonzero(ok):
            a, b, c = self.tri[i][:, [0, 2]]
            m = np.column_stack((b - a, c - a))
            u, v = np.linalg.solve(m, np.array([x, z]) - a)
            if u >= -1e-6 and v >= -1e-6 and u + v <= 1 + 1e-6:
                height = self.tri[i][:, 1] @ (1 - u - v, u, v)
                if low < height < high:
                    found.append((height, i))
        return sorted(found, reverse=True)


def light_under(glb, floors, floor, number, corners):
    """The bake left the floor black under a patch and dim round it: that floor takes the light of the floor just outside."""
    material = next(m for m in glb.json["materials"] if m["name"] == floor.material)
    if "emissiveTexture" not in material:
        return
    image = glb.json["images"][glb.json["textures"][material["emissiveTexture"]["index"]]["source"]]
    view = glb.json["bufferViews"][image["bufferView"]]
    start = view.get("byteOffset", 0)
    picture = Image.open(io.BytesIO(bytes(glb.body[start:start + view["byteLength"]])))
    if picture.format != "JPEG":
        raise SystemExit(f"{floor.material}: baked light in {picture.format}, expected JPEG")
    light = np.asarray(picture.convert("RGB")).copy()
    size = np.array(light.shape[1::-1])
    uv = np.array(glb.read(floor.primitive["attributes"]["TEXCOORD_1"])).astype(float) * size
    mid = corners.mean(0)
    sides = corners[:, [0, 2]] - corners[0, [0, 2]]
    along = min((d for d in sides if np.linalg.norm(d) > 0.1), key=np.linalg.norm)
    along = along / np.linalg.norm(along)
    axes = np.array([along, [-along[1], along[0]]])
    half = np.abs((corners[:, [0, 2]] - mid[[0, 2]]) @ axes.T).max(0)

    def triangles(reach):
        """The floor's triangles near the patch: index, and the way from light pixels to metres from the patch's middle."""
        for (n, k, tri), low, high in zip(floors.rows, floors.low, floors.high):
            r = np.linalg.norm(half) + reach
            if n != number or abs(tri[:, 1].mean() - mid[1]) > 0.03 or (low[[0, 2]] > mid[[0, 2]] + r).any() or (high[[0, 2]] < mid[[0, 2]] - r).any():
                continue
            place = uv[floor.triangles[k]]
            if abs(np.linalg.det(np.column_stack((place, np.ones(3))))) > 1e-6:
                yield place, np.linalg.solve(np.column_stack((place, np.ones(3))), (tri[:, [0, 2]] - mid[[0, 2]]) @ axes.T)

    near = list(triangles(0.6))
    pitch = max(np.linalg.norm(m[:2], axis=1).max() for _, m in near)  # metres a light pixel
    dim = half + 0.06 + 3 * pitch
    targets, lit = {}, {}
    for place, to_metres in near:
        low, high = np.floor(place.min(0) - 2).astype(int), np.ceil(place.max(0) + 2).astype(int)
        middle = np.linalg.solve(np.vstack((to_metres[:2].T, [0, 0]))[:2], -to_metres[2])  # the patch's middle, in light pixels
        reach = int(np.ceil((np.linalg.norm(half) + 0.6) / np.linalg.norm(to_metres[:2], axis=1).min()))
        low, high = np.maximum(np.maximum(low, middle.astype(int) - reach), 0), np.minimum(np.minimum(high, middle.astype(int) + reach), size - 1)
        if (high < low).any():
            continue
        x, y = (g.ravel() for g in np.meshgrid(np.arange(low[0], high[0] + 1), np.arange(low[1], high[1] + 1)))
        spots = np.column_stack((x + 0.5, y + 0.5, np.ones(len(x))))
        metres = spots @ to_metres
        edges = np.linalg.solve(np.column_stack((place, np.ones(3))).T, spots.T).T  # barycentric
        heights = abs(np.linalg.det(np.column_stack((place, np.ones(3))))) / np.linalg.norm(np.roll(place, -1, 0) - np.roll(place, 1, 0), axis=1)
        out = (edges * heights).min(1)  # pixels inside the triangle, less than none outside
        inside = (np.abs(metres) < dim).all(1)
        ring = ~inside & (np.abs(metres) < dim + 0.25).all(1) & (out > 0)
        targets.update({(a, b): m for a, b, m in zip(x[inside & (out > -1.5)], y[inside & (out > -1.5)], metres[inside & (out > -1.5)])})
        lit.update({(a, b): m for a, b, m in zip(x[ring], y[ring], metres[ring])})
    spots, colours = np.array(list(lit.values())), np.array([light[b, a] for a, b in lit]).astype(float)
    grey = colours.mean(1)
    keep = grey > 0.6 * np.median(grey)  # not a dim place of something else
    for (a, b), m in targets.items():
        weight = 1 / np.maximum(np.linalg.norm(spots[keep] - m, axis=1), pitch) ** 3
        light[b, a] = np.round(weight @ colours[keep] / weight.sum())
    store = io.BytesIO()
    Image.fromarray(light).save(store, "JPEG", qtables=picture.quantization, subsampling=JpegImagePlugin.get_sampling(picture), optimize=True)
    data = store.getvalue()
    if len(data) > view["byteLength"]:
        start = len(glb.body)
        glb.body = glb.body + data + b"\0" * (-len(data) % 4)
    else:
        glb.body[start:start + len(data)] = data
    view.update(byteOffset=start, byteLength=len(data))


def shades(glb, material):
    """A dark and a middling place in the tile's picture, away from its rim, as texture places."""
    m = next(m for m in glb.json["materials"] if m["name"] == material)
    image = glb.json["images"][glb.json["textures"][m["pbrMetallicRoughness"]["baseColorTexture"]["index"]]["source"]]
    view = glb.json["bufferViews"][image["bufferView"]]
    raw = bytes(glb.body[view.get("byteOffset", 0):view.get("byteOffset", 0) + view["byteLength"]])
    grey = np.asarray(Image.open(io.BytesIO(raw)).convert("L").resize((187, 107), Image.BOX), float)[8:-8, 8:-8]
    spots = []
    for share in (0.03, 0.85):  # a dark but not the darkest place for the gaps, a middling one for the ribs: the photos' ribs are faint
        y, x = np.unravel_index(np.abs(grey - np.quantile(grey, share)).argmin(), grey.shape)
        spots.append(((x + 8.5) / 187, (y + 8.5) / 107))
    return spots, np.quantile(grey, (0.03, 0.85))


def append(glb, part, pos_world, like, uv0, uv1):
    """Add level quads (n x 4 corners, wound upward) to a part. like: a corner of it to copy every other attribute from."""
    at = part.primitive["attributes"]
    n = len(glb.read(at["POSITION"]))
    back = np.linalg.inv(part.place)
    pos = pos_world.reshape(-1, 3) @ back[:3, :3].T + back[:3, 3]
    for key, index in list(at.items()):
        old = np.array(glb.read(index))
        new = np.repeat(old[like][None], len(pos), 0)
        if key == "POSITION":
            new = pos.astype(old.dtype)
        elif key == "TEXCOORD_0":
            new = uv0.reshape(-1, 2).astype(old.dtype)
        elif key == "TEXCOORD_1" and uv1 is not None:
            new = uv1.reshape(-1, 2).astype(old.dtype)
        at[key] = glb.add(index, np.concatenate((old, new)), 34962)
    corners = n + np.arange(len(pos)).reshape(-1, 4)
    faces = np.concatenate((corners[:, [0, 1, 2]], corners[:, [0, 2, 3]]))
    old = np.array(glb.read(part.primitive["indices"])).ravel()
    kind = np.uint32 if n + len(pos) > 65535 else old.dtype
    part.primitive["indices"] = glb.add(part.primitive["indices"], np.concatenate((old, faces.ravel())).astype(kind)[:, None], 34963)


def uv_at(glb, part, triangle, key, xz):
    """The part's texture places at the given spots, by the slope of one of its triangles."""
    pos = world(glb, part)[part.triangles[triangle]][:, [0, 2]]
    uv = np.array(glb.read(part.primitive["attributes"][key]))[part.triangles[triangle]].astype(float)
    m = np.linalg.solve(np.column_stack((pos, np.ones(3))), uv)
    return np.column_stack((xz, np.ones(len(xz)))) @ m


def upward(quad):
    turn = np.cross(quad[1] - quad[0], quad[2] - quad[0])[1]
    return turn > 0


def panel(glb, floors, tile, dark_light, yellow=None):
    """The ribbed panel behind one door tile."""
    part, triangle, _ = tile["rows"][0]
    along, across = tile["along"], np.array([-tile["along"][1], tile["along"][0]])
    pts = np.concatenate([r[2] for r in tile["rows"]])
    a, c = (pts[:, [0, 2]] - tile["mid"][[0, 2]]) @ along, (pts[:, [0, 2]] - tile["mid"][[0, 2]]) @ across
    top, half, wide = pts[:, 1].max(), (a.max() - a.min()) / 2, (c.max() - c.min()) / 2
    spot = lambda s, t: tile["mid"][[0, 2]] + s * along + t * across  # noqa: E731
    seen = {}
    for sign in (1, -1):
        hits = [floors.at(*spot(s, sign * (wide + d)), top - 0.05, top + 0.05) for s in (-0.9 * half, 0, 0.9 * half) for d in (0.03, 0.15, 0.28)]
        seen[sign] = hits if all(hits) else None
    sides = [s for s in (1, -1) if seen[s]]
    if len(sides) != 1:
        return f"floor on {len(sides)} sides"
    sign = sides[0]
    deep = PATCH[1] if yellow else DEEP
    if yellow:
        part, half = yellow, PATCH[0] / 2
    y = max(h[0][0] for h in seen[sign]) + LIFT
    pitch = 2 * half / (RIBS + GAP)
    edges = np.append((-half + pitch * (np.arange(RIBS + 1)[:, None] + (0, GAP))).ravel(), half)[:2 * RIBS + 2]  # gap, rib, gap, ... rib, gap
    edges[-1] = half
    quads, uv0, uv1 = [], [], []
    lit = "emissiveTexture" in next(m for m in glb.json["materials"] if m["name"] == part.material)
    if yellow and lit:
        return "yellow patches in baked light are not written"
    for k, (s0, s1) in enumerate(zip(edges, edges[1:])):
        flat = np.array([spot(s0, sign * wide), spot(s0, sign * (wide + deep)), spot(s1, sign * (wide + deep)), spot(s1, sign * wide)])
        light = np.array([spot(s0, sign * wide * 0.9), spot(s0, sign * wide * 0.1), spot(s1, sign * wide * 0.1), spot(s1, sign * wide * 0.9)])
        quad = np.column_stack((flat[:, 0], np.full(4, y), flat[:, 1]))
        order = [0, 1, 2, 3] if upward(quad) else [3, 2, 1, 0]
        quads.append(quad[order])
        uv0.append(np.tile(dark_light[k % 2], (4, 1)))
        if lit:
            uv1.append(uv_at(glb, part, triangle, "TEXCOORD_1", light)[order])
    append(glb, part, np.array(quads), part.triangles[0 if yellow else triangle][0], np.array(uv0), np.array(uv1) if lit else None)
    return None


def main() -> None:
    source, out, model = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
    glb = Glb(source)
    if glb.json["asset"].get("extras", {}).get(DONE):
        out.write_bytes(source.read_bytes())
        print(f"{model}: has its bars already")
        return
    glb.json["asset"].setdefault("extras", {})[DONE] = True
    parts = glb.parts()
    floors = Floors(glb, parts)
    say = [model]

    patches = 0
    for rows in pieces(glb, parts, YELLOW, level=True):
        pts = np.concatenate([r[2] for r in rows])
        level = rows
        if len(level) != 2:
            continue
        sizes = sorted(np.linalg.norm(np.roll(level[0][2], -1, 0) - level[0][2], axis=1))[:2]
        if abs(sizes[0] - PATCH[0]) > 0.02 or not PATCH[1] - 0.03 < sizes[1] < PATCH[1] + 0.17:  # platform_fit stretched some
            continue
        corners = np.unique(np.round(np.concatenate([r[2] for r in level]), 5), axis=0)
        mid = corners.mean(0)
        below = [h for h in floors.at(mid[0], mid[2], mid[1] - 0.03, mid[1] - 0.001) if not YELLOW.match(parts[floors.rows[h[1]][0]].material)]
        light_under(glb, floors, parts[floors.rows[below[0][1]][0]], floors.rows[below[0][1]][0], corners)
        for p in parts:  # the box's top and its four thin sides
            if YELLOW.match(p.material):
                box = world(glb, p)[p.triangles]
                inside = (box > corners.min(0) - (0.002, 0.008, 0.002)).all((1, 2)) & (box < corners.max(0) + (0.002, 0.001, 0.002)).all((1, 2))
                sides = inside & (np.abs(box[:, :, 1] - mid[1]) < 0.001).any(1)
                p.primitive["_drop"] = p.primitive.get("_drop", set()) | {tuple(t) for t in p.triangles[sides]}
        patches += 1
    for part in parts:
        drop = part.primitive.pop("_drop", None)
        if drop:
            tris = np.array(glb.read(part.primitive["indices"])).reshape(-1, 3)
            keep = np.array([t for t in tris if tuple(t) not in drop], tris.dtype)
            part.primitive["indices"] = glb.add(part.primitive["indices"], keep.reshape(-1, 1), 34963)
    say.append(f"{patches} yellow patches now floor")

    if model in DARK_AT | YELLOW_AT:
        tiles = []
        for rows in pieces(glb, parts, DOOR):
            level = [r for r in rows if np.ptp(r[2][:, 1]) < 0.02]
            pts = np.concatenate([r[2] for r in level])
            if not level or len(pts) < 6:
                continue
            mid, along, long, wide = frame(pts)
            if not (0.9 < long < 1.4 and 0.5 < wide < 0.8):
                say.append(f"not a door tile: {long:.2f} x {wide:.2f} at {np.round(mid, 1).tolist()}")
                continue
            tiles.append(dict(rows=level, mid=mid, along=along))
        yellow = next(p for p in parts if YELLOW.match(p.material)) if model in YELLOW_AT else None
        faces, shade = chains(tiles), None
        say.append(f"{len(tiles)} tiles in faces of {[len(c) for c in faces]}")
        done = 0
        for face in faces:
            if len(face) != 20:
                say.append(f"FACE OF {len(face)} at {np.round(tiles[face[0]]['mid'], 1)}: left alone")
                continue
            for i in face[8:12]:
                material = (yellow or tiles[i]["rows"][0][0]).material
                shade = shade or shades(glb, material)
                wrong = panel(glb, floors, tiles[i], shade[0], yellow)
                if wrong:
                    say.append(f"tile at {np.round(tiles[i]['mid'], 1)}: {wrong}")
                else:
                    done += 1
                    say.append(f"{np.round(tiles[i]['mid'], 1).tolist()}")
        say.insert(2, f"{done} panels, greys {shade and np.round(shade[1])}")
    glb.write(out)
    print("  ".join(map(str, say)))


if __name__ == "__main__":
    main()
