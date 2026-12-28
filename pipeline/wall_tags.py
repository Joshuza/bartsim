"""Spray paint on the concrete round the tunnel mouths by MacArthur, where the Cab Cam shows it.

Rays go out from the track to the game's own walls, so the paint has the walls' real shape, folds and slopes included.
Each strip becomes a thin sheet 4 cm in front of its wall, and all of them share one picture. The letters spell no
word: the real pieces are writers' names and are not copied.

  PYTHONPATH=pipeline:blender tools/lidar/.venv/bin/python pipeline/wall_tags.py [FOLDER]
Run it again whenever one of those walls has moved, then make its web copy (sim/scripts/optimize-models.mjs).

Reads  assets/sf/centerline_red.json, the models in MODELS, data/fonts/Arimo-w700.ttf (SIL OFL)
Writes assets/sf/wall_tags_macarthur.glb and assets/sf/models.d/wall_tags_macarthur.json (or both into FOLDER)
"""
from __future__ import annotations

import io
import json
import math
import random
import struct
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

import check_flicker
import red_line_ground as rg

SF = rg.bc.ROOT / "assets" / "sf"
NAME = "wall_tags_macarthur"
FONT = rg.bc.ROOT / "data" / "fonts" / "Arimo-w700.ttf"
MODELS = ("port_macarthur", "port_macarthur_north", "open_air_walls_red_north", "ground_red_near_s25500", "ground_red_near_s23000")
WALLS = ("oa_port_concrete", "oa_port_column", "oa_wall_concrete", "tunnel_headwall")
STEP_M = 0.25    # between two rays
OFF_M = 0.04     # the sheet in front of its wall
FOLD_M = 0.45    # two neighbours further apart in depth than this lie on different walls
PX_M = 56        # pixels to a metre of wall
SIDE_M = 30.0    # as far as a ray to the side looks

# Paint as sRGB. The sun in the game lifts pale colours, so white is a light grey here.
WHITE, SILVER, BLUE, NAVY, GREEN = (196, 197, 192), (142, 148, 152), (38, 78, 150), (22, 34, 72), (92, 164, 62)
PINK, PURPLE, BUFF, INK = (182, 108, 134), (98, 74, 134), (176, 170, 160), (24, 24, 28)
CONCRETE = (150, 149, 143)
PIECES = ((BLUE, GREEN), (WHITE, INK), (PURPLE, INK), (SILVER, NAVY), (BLUE, WHITE), (PINK, INK), (WHITE, PURPLE), (GREEN, INK))  # fill, outline


def beside(s0: float, s1: float, side: int, low: float, high: float) -> tuple:
    """Columns straight out from the track to the left (side 1) or right (-1), in the order they are read from it."""
    along = np.arange(s0, s1 + 0.01, STEP_M)
    return [((s, 0.0), None, side) for s in (along if side > 0 else along[::-1])], low, high


def ahead(s: float, right0: float, right1: float, low: float, high: float) -> tuple:
    """Columns straight ahead from a line across the track at s, from right0 to right1 metres right of it."""
    return [((s, -r), s, 0) for r in np.arange(right0, right1 + 0.01, STEP_M)], low, high


# Heights are over the rail. [CABCAM] yYVpPqd66FA at 344 to 346 s and 75uZBphGvhE at 104 to 106 s: blue and green low on the wing
# right of the mouth, pale pink and white over them, more on the side walls. [FILM] 47:19 for the mouth south of MacArthur
STRIPS = {
    "wing_a": ahead(25725.0, 5.25, 7.25, 0.5, 4.5),
    "wing_b": ahead(25725.0, 9.0, 13.25, 0.5, 3.25),
    "wing_c": ahead(25725.0, 15.0, 16.5, 0.25, 3.5),
    "south_side": beside(25616.0, 25634.0, -1, 0.25, 2.25),
    "north_side": beside(25874.0, 25888.0, -1, 0.25, 2.5),
    "nineteenth": beside(23421.0, 23437.0, -1, 0.25, 3.0),
}


class Scene:
    """The concrete walls of MODELS as triangles, east, north, up."""

    def __init__(self) -> None:
        kept = []
        for name in MODELS:
            url = json.loads((SF / "models.d" / f"{name}.json").read_text())["url"]
            tris, which, mats, _ = check_flicker.read(rg.bc.ROOT / "assets" / url)
            kept.append(tris[np.isin(which, [i for i, (m, _) in enumerate(mats) if m in WALLS])])
        t = np.concatenate(kept)
        self.t = np.stack([t[:, :, 0], -t[:, :, 2], t[:, :, 1]], 2)
        self.line = rg.Line()

    def spot(self, s: float, l: float, h: float) -> np.ndarray:
        """A point s along the track, l to its left, h over its rail."""
        line = self.line
        x, y, u = (np.interp(s, line.s, c) for c in (line.xy[:, 0], line.xy[:, 1], line.u))
        t = np.array([np.interp(s + 0.5, line.s, line.xy[:, k]) - np.interp(s - 0.5, line.s, line.xy[:, k]) for k in (0, 1)])
        t /= np.linalg.norm(t)
        return np.array([x - t[1] * l, y + t[0] * l, u + h])

    def hit(self, start: np.ndarray, way: np.ndarray, reach: float = 45.0) -> float:
        """How far a ray goes to the first wall; inf when it meets none."""
        t = self.t[np.linalg.norm(self.t.mean(1) - start, axis=1) < reach + 15]
        e1, e2 = t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]
        p = np.cross(way, e2)
        det = (e1 * p).sum(1)
        ok = np.abs(det) > 1e-12
        off, e1, e2, p, det = start - t[ok, 0], e1[ok], e2[ok], p[ok], det[ok]
        q = np.cross(off, e1)
        u, v, d = (off * p).sum(1) / det, (q * way).sum(1) / det, (e2 * q).sum(1) / det
        d = d[(u >= 0) & (v >= 0) & (u + v <= 1) & (d > 0.05) & (d < reach)]
        return float(d.min()) if len(d) else np.inf


def sheet(scene: Scene, rays: list[tuple], low: float, high: float) -> np.ndarray:
    """(columns, rows, 3): the wall's points from left to right and from the foot up, OFF_M in front of it."""
    out = []
    for (s, l), across, side in rays:
        foot = scene.spot(s, l, 0.0)
        way = (scene.spot(s + 1.0, l, 0.0) if across else scene.spot(s, l + side, 0.0)) - foot
        way = np.append(way[:2] / np.linalg.norm(way[:2]), 0.0)
        up = np.arange(low, high + 0.01, STEP_M)
        far = np.array([scene.hit(foot + [0, 0, h], way, SIDE_M) for h in up])
        assert np.isfinite(far).all(), f"no wall beside s {s:.1f}, {-l:.1f} m right, at {up[~np.isfinite(far)]}"
        out.append(foot + np.column_stack([np.zeros((len(up), 2)), up]) + np.outer(far - OFF_M, way))
    grid = np.array(out)
    for axis in (0, 1):
        fold = np.linalg.norm(np.diff(grid, axis=axis), axis=2).max()
        assert fold < FOLD_M, f"the wall jumps {fold:.2f} m"
    return grid


def piece(chance: random.Random, high: float, most: float, fill: tuple, edge: tuple) -> Image.Image | None:
    """Fat letters run into one another, bent and slanted, their fill sprayed from one tone into another, with an outline
    and a drop shadow; at most `most` pixels wide, or None. No vowels, so that no word comes out."""
    font, fat = ImageFont.truetype(str(FONT), int(high * 1.4)), max(2, int(high * 0.075))
    letters = []
    for _ in range(chance.randint(4, 6)):  # no letter twice in a row: a double S or K can be read as a hate symbol
        letters.append(chance.choice([c for c in "BDKMNRSTVXZ" if letters[-1:] != [c]]))
    while letters and sum(font.getlength(c) * 0.72 for c in letters) + high * 0.7 > most:
        letters.pop()
    if len(letters) < 2:
        return None
    room = int(high * 1.9)
    wide = int(sum(font.getlength(c) * 0.72 for c in letters) + high * 0.7)
    inner, outer = Image.new("L", (wide, room)), Image.new("L", (wide, room))
    x = high * 0.35
    for c in letters:
        for sheet_, stroke in ((inner, 1), (outer, 1 + fat)):
            one = Image.new("L", (room, room))
            ImageDraw.Draw(one).text((room / 2, room * 0.78), c, 255, font, "ms", stroke_width=stroke)
            chance_ = random.Random(f"{c}{x:.1f}")  # the same turn for the fill and its outline
            one = one.rotate(chance_.uniform(-14, 14), Image.BICUBIC, center=(room / 2, room * 0.5))
            if sheet_ is inner:  # each letter keeps its own outline where it lies on the one before
                rim = one.filter(ImageFilter.MaxFilter(2 * (fat // 2) + 1))
                inner.paste(0, (int(x + font.getlength(c) * 0.36 - room / 2), 0), rim)
            sheet_.paste(255, (int(x + font.getlength(c) * 0.36 - room / 2), 0), one)
        x += font.getlength(c) * 0.72
    slant, wave, turn = chance.uniform(-0.25, 0.25), chance.uniform(0.04, 0.10) * high, chance.uniform(0, 6)
    yy, xx = np.mgrid[0:room, 0:wide].astype(float)
    fx = np.clip(xx + slant * (yy - room / 2) + 0.05 * high * np.sin(yy / high * 7 + turn), 0, wide - 1).astype(int)
    fy = np.clip(yy + wave * np.sin(xx / high * 1.6 + turn), 0, room - 1).astype(int)
    inside, whole = np.asarray(inner)[fy, fx] > 120, np.asarray(outer)[fy, fx] > 120
    shadow = np.roll(whole, (fat, fat), (0, 1))
    shadow[:fat], shadow[:, :fat] = False, False
    other = np.array(mix(fill, chance.choice((WHITE, PINK, NAVY, SILVER)), 0.6), float)
    share = np.clip((yy / room - 0.3) * 1.8 + 0.18 * np.sin(xx / high * 3 + turn), 0, 1)[..., None]
    out = np.zeros((room, wide, 4))
    out[shadow] = (*INK, 255)
    out[whole] = (*edge, 255)
    out[inside, :3] = (np.array(fill, float) * (1 - share) + other * share)[inside]
    return Image.fromarray(out.astype(np.uint8), "RGBA")


def painted(wide: int, high: int, chance: random.Random) -> Image.Image:
    """One wall's paint: painted-over blocks high up, pieces along the foot, thin tags between."""
    image = Image.new("RGBA", (wide + 200, high + 200), (0, 0, 0, 0))
    pen, order = ImageDraw.Draw(image), chance.sample(PIECES, len(PIECES))
    x = chance.uniform(0, 40)
    while x < wide - 60:  # rolled over by the railroad, in paint that never matches
        w = chance.uniform(70, 190)
        top = chance.uniform(0.02, 0.2) * high
        rolled(pen, (x, top, min(x + w, wide - 4), top + chance.uniform(0.25, 0.4) * high), mix(chance.choice((PINK, WHITE, BUFF, BUFF)), CONCRETE, 0.55))
        x += w + chance.uniform(10, 160)
    x, k = chance.uniform(0, 12), 0
    while x < wide:
        tall = min(chance.uniform(0.9, 1.45) * PX_M, 0.6 * high)
        made = piece(chance, tall, wide - x, *order[k % len(order)])
        if made is None:
            break
        image.alpha_composite(made, (int(x), max(0, int(high - made.height * chance.uniform(0.86, 0.92)))))
        x, k = x + made.width + chance.uniform(-0.25, 0.7) * PX_M, k + 1
    for _ in range(max(1, wide // 200)):  # a name in one line of thin paint
        x, y, r = chance.uniform(0, 0.8) * wide, chance.uniform(0.15, 0.4) * high, chance.uniform(7, 13)
        phase = np.arange(0, chance.uniform(9, 16), 0.35)
        lift = [chance.uniform(0.5, 1.3) for _ in range(8)]
        line = [(x + r * (0.45 * f - math.cos(f)), y + r * lift[int(f / 2) % 8] * math.sin(f * 1.1)) for f in phase]
        pen.line(line, chance.choice((INK, NAVY, PURPLE, WHITE)), 2, "curve")
    image = image.crop((0, 0, wide, high)).filter(ImageFilter.GaussianBlur(0.6))
    seen = np.asarray(image).astype(float)
    grain = np.asarray(Image.fromarray(np.random.default_rng(chance.randrange(2**31)).integers(0, 255, (high // 14 + 2, wide // 14 + 2), np.uint8)).resize((wide, high), Image.BICUBIC)).astype(float) / 255
    seen[..., :3] = seen[..., :3] * (0.86 + 0.2 * grain[..., None]) * 0.88 + 0.12 * np.array(BUFF)  # sun and dust
    seen[..., 3] = np.where((seen[..., 3] > 110) & (grain > 0.13), 255, 0)  # flaked away here and there
    seen[:, [0, -1], 3] = seen[[0, -1], :, 3] = 0
    return Image.fromarray(np.clip(seen, 0, 255).astype(np.uint8), "RGBA")


def rolled(pen: ImageDraw.ImageDraw, box: tuple, colour: tuple) -> None:
    """Cover paint from a roller: bands one under the other, each ending somewhere else and a little lighter or darker. As one
    rectangle it looked like a poster in the game."""
    left, top, right, foot = box
    hand, band = random.Random(f"{left:.1f} {top:.1f}"), 0.23 * PX_M  # a roller 9 in wide
    y = top
    while y < foot:
        ends = left + hand.uniform(0, 0.35) * PX_M, right - hand.uniform(0, 0.35) * PX_M
        tone, slant = hand.uniform(0.93, 1.07), hand.uniform(-3, 3)
        if ends[1] - ends[0] > band:
            pen.line([(ends[0], y), (ends[1], y + slant)], tuple(min(255, int(c * tone)) for c in colour), int(band * 1.25))
        y += band


def mix(a: tuple, b: tuple, share: float) -> tuple:
    return tuple(int(x + (y - x) * share) for x, y in zip(a, b))


def packed(sheets: dict[str, np.ndarray]) -> tuple[Image.Image, dict[str, np.ndarray]]:
    """Every wall's paint in one picture, one under the other, and each point's place in it."""
    size = {n: tuple(int(PX_M * STEP_M * (k - 1)) for k in g.shape[:2]) for n, g in sheets.items()}
    at, x, y, deep, most = {}, 0, 0, 0, 1024
    for n in sorted(size, key=lambda n: -size[n][0]):  # in rows, the long walls first
        w, h = size[n]
        if x + w > most:
            x, y, deep = 0, y + deep + 8, 0
        at[n], x, deep = (x, y), x + w + 8, max(deep, h)
    wide, high = most, 64 * math.ceil((y + deep) / 64)
    picture, uv = Image.new("RGBA", (wide, high), (*BUFF, 0)), {}
    for n, (w, h) in size.items():
        picture.paste(painted(w, h, random.Random(n)), at[n])
        a, b = np.meshgrid(np.linspace(0, w, sheets[n].shape[0]), np.linspace(h, 0, sheets[n].shape[1]), indexing="ij")
        uv[n] = np.stack([(a + at[n][0]) / wide, (b + at[n][1]) / high], 2)
    solid = np.asarray(picture).copy()
    clear = solid[..., 3] == 0
    solid[clear, :3] = np.asarray(picture.filter(ImageFilter.GaussianBlur(6)).convert("RGB"))[clear]  # no dark rim from the cut-out's far side
    return Image.fromarray(solid, "RGBA"), uv


def model(sheets: dict[str, np.ndarray]) -> bytes:
    """The sheets as one binary glTF, x east, y up, z south, standing round its own middle."""
    picture, uv = packed(sheets)
    middle = np.concatenate([g.reshape(-1, 3) for g in sheets.values()]).mean(0).round()
    chunks, views, reads, nodes, meshes = [], [], [], [], []

    def add(data: bytes, **view) -> int:
        chunks.append(data + b"\0" * (-len(data) % 4))
        views.append({"buffer": 0, "byteOffset": sum(map(len, chunks[:-1])), "byteLength": len(data), **view})
        return len(views) - 1

    def read(values: np.ndarray, kind: str, component: int, target: int, **more) -> int:
        reads.append({"bufferView": add(values.tobytes(), target=target), "componentType": component, "count": len(values), "type": kind, **more})
        return len(reads) - 1

    for n, g in sheets.items():
        c, r = g.shape[:2]
        p = (g.reshape(-1, 3) - middle)[:, [0, 2, 1]] * [1, 1, -1]
        a = np.arange(c * r).reshape(c, r)
        q = np.stack([a[:-1, :-1], a[1:, :-1], a[1:, 1:], a[:-1, 1:]], 2).reshape(-1, 4)  # from the left, anticlockwise as the train sees it
        tri = np.concatenate([q[:, [0, 1, 2]], q[:, [0, 2, 3]]])
        face = np.cross(p[tri[:, 1]] - p[tri[:, 0]], p[tri[:, 2]] - p[tri[:, 0]])
        normal = np.zeros_like(p)
        for k in range(3):
            np.add.at(normal, tri[:, k], face)
        normal /= np.linalg.norm(normal, axis=1)[:, None]
        p = p.astype(np.float32)
        part = {"attributes": {"POSITION": read(p, "VEC3", 5126, 34962, min=p.min(0).tolist(), max=p.max(0).tolist()),
                               "NORMAL": read(normal.astype(np.float32), "VEC3", 5126, 34962),
                               "TEXCOORD_0": read(uv[n].reshape(-1, 2).astype(np.float32), "VEC2", 5126, 34962)},
                "indices": read(tri.astype(np.uint32).reshape(-1), "SCALAR", 5125, 34963), "material": 0}
        meshes.append({"name": f"wall_tags_{n}", "primitives": [part]})
        nodes.append({"name": f"wall_tags_{n}", "mesh": len(meshes) - 1, "translation": [float(middle[0]), float(middle[2]), float(-middle[1])]})
    png = io.BytesIO()
    picture.save(png, "PNG", optimize=True)
    image = add(png.getvalue())
    blob = b"".join(chunks)
    doc = {"asset": {"version": "2.0", "generator": "pipeline/wall_tags.py"}, "scene": 0, "scenes": [{"nodes": list(range(len(nodes)))}], "nodes": nodes, "meshes": meshes,
           "materials": [{"name": "wall_tags_paint", "alphaMode": "MASK", "alphaCutoff": 0.5,
                          "pbrMetallicRoughness": {"baseColorTexture": {"index": 0}, "metallicFactor": 0, "roughnessFactor": 0.8}}],
           "textures": [{"source": 0, "sampler": 0}], "samplers": [{"magFilter": 9729, "minFilter": 9987, "wrapS": 33071, "wrapT": 33071}],
           "images": [{"name": "wall_tags", "mimeType": "image/png", "bufferView": image}],
           "accessors": reads, "bufferViews": views, "buffers": [{"byteLength": len(blob)}]}
    text = json.dumps(doc, separators=(",", ":")).encode()
    text += b" " * (-len(text) % 4)
    return struct.pack("<III", 0x46546C67, 2, 28 + len(text) + len(blob)) + struct.pack("<II", len(text), 0x4E4F534A) + text + struct.pack("<II", len(blob), 0x004E4942) + blob


def main() -> None:
    scene, sheets = Scene(), {}
    for name, (rays, low, high) in STRIPS.items():
        try:
            sheets[name] = sheet(scene, rays, low, high)
        except AssertionError as why:
            raise SystemExit(f"{name}: {why}; read the wall again and set STRIPS") from None
        print(f"{name}: {len(rays) * STEP_M:.0f} m of wall, {high - low:.1f} m high")
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else SF
    (out / "models.d").mkdir(exist_ok=True)
    (out / f"{NAME}.glb").write_bytes(model(sheets))
    places = [ray[0][0] for rays, _, _ in STRIPS.values() for ray in rays]
    entry = {"url": f"sf/{NAME}.glb", "kind": "above_ground", "route": "red", "name": "Spray paint on the walls round the tunnel mouths by MacArthur",
             "s0": min(places) - 20.0, "s1": max(places) + 20.0}
    (out / "models.d" / f"{NAME}.json").write_text(json.dumps(entry, indent=1) + "\n")


if __name__ == "__main__":
    main()
