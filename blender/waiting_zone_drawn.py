"""BART's 2025 waiting-zone sticker, drawn as one picture for one flat quad on the platform floor (station_details.waiting_zones).

[CABCAM] 2025 Cab Cam yYVpPqd66FA t209.8 at Montgomery, and a still of a 2025 walk-through video: three printed parts side by side along the track. The middle one is a clear pale yellow
lane over the dark door tile, with two thin dark red arrows pointing away from the track, for riders getting off. The two outer
ones are green, each with two pairs of dark green shoe soles that point along the track toward the lane, one foot behind the
other, each pair turned a little its own way. A thin pale border runs round the print and between the parts, wider and see-through
on the platform side. The film is thin enough that the floor's joints show faintly through it, and it is glossy.

Lengths: one perspective fitted to the still's dark door tile (1.10 m along, 0.61 m deep,
build_station_montgomery DOOR_TILE and TACTILE) and to the corners of all three parts: greens 1.40 m, the lane 1.70 m centred on
the tile, 0.75 m of print in depth (10 px rms). No published drawing of the sticker was found.

Colours: each part as bright beside the floor as in the still, measured in the game. In the still the lane's luminance
is 1.55 times the floor beside it and the green's 0.92, in linear light; drawn first by the floor texture's ratio, the game showed
them at 2.41 and 1.88 (the sealed floor mirrors the lamps, which the print does not), so the print's colours were scaled in linear
light by 0.62 (lane, arrows, border) and 0.45 (greens), allowing for the floor seen through the print. Each keeps its hue: the
lane red and green about equal, a clear pale yellow in the game.

Run with numpy and Pillow (no Blender): python3 blender/waiting_zone_drawn.py
It writes data/stations/montgomery/tex/waiting_zone.png (RGBA); the top of the picture is the side away from the track.
Pillow is imported only to draw, so station_details can read LONG and DEEP inside Blender.
"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np

PARTS = (1.40, 1.70, 1.40)  # metres along the track: green, lane, green
PRINT = 0.75  # metres of print in depth from the track-side border
TRACK_EDGE, END_EDGE, LINE_M, PLATFORM_EDGE = 0.015, 0.02, 0.015, 0.09  # the pale border, and between the parts
LONG, DEEP = sum(PARTS) + 2 * END_EDGE, TRACK_EDGE + PRINT + PLATFORM_EDGE  # the whole sticker
PX_M, AA = 256, 3  # pixels a metre, and the oversampling that smooths the edges
OUT = Path(__file__).resolve().parent.parent / "data" / "stations" / "montgomery" / "tex" / "waiting_zone.png"

GREEN, SOLE = (21, 95, 54), (13, 64, 26)  # sRGB, measured in the game against the floor beside it (see the docstring)
LANE, STREAK = (148, 145, 89), (142, 138, 83)
ARROW, BORDER = (98, 35, 29), (166, 164, 152)
PRINT_ALPHA, LINE_ALPHA, CLEAR_ALPHA = 0.86, 0.75, 0.30  # the floor shows faintly through the print, more through the clear edge


def size() -> tuple[int, int]:
    return round(LONG * PX_M), round(DEEP * PX_M)


def row(m: float, k: float) -> float:
    """The picture row of a line m metres from the sticker's track-side edge."""
    return k * (DEEP - m)


def spans() -> list[tuple[float, float]]:
    """Where each of the three parts starts and ends along the sticker, inside the borders."""
    out, at = [], END_EDGE
    for j, length in enumerate(PARTS):
        out.append((at + (0 if j == 0 else LINE_M / 2), at + length - (0 if j == 2 else LINE_M / 2)))
        at += length
    return out


def sole(d: "ImageDraw.ImageDraw", toe: tuple[float, float], heading: float, inner: float, turn: float, k: float) -> None:
    """One shoe sole 0.27 m long with its toes at `toe` (metres along, metres from the track side), pointing `heading` (+1 or -1
    along the track) and turned `turn` radians: a broad forefoot that leans to the big toe's side (`inner`, +1 away from the
    track), a narrow waist and a round heel, as one outline."""
    t = np.linspace(0.0, 1.0, 41)  # from the toe to the heel
    half = (0.031 + 0.020 * np.exp(-((t - 0.27) / 0.17) ** 2) + 0.007 * np.exp(-((t - 0.84) / 0.10) ** 2)) * np.sqrt(np.clip(1 - np.abs(2 * t - 1) ** 5, 0, 1))
    lean = inner * 0.009 * np.exp(-((t - 0.18) / 0.20) ** 2)
    back = -heading * 0.27 * t
    c, s = math.cos(turn), math.sin(turn)
    ring = [(back[i], lean[i] + half[i]) for i in range(len(t))] + [(back[i], lean[i] - half[i]) for i in reversed(range(len(t)))]
    d.polygon([(k * (toe[0] + c * a - s * b), row(toe[1] + s * a + c * b, k)) for a, b in ring], fill=SOLE)


def arrow(d: "ImageDraw.ImageDraw", along: float, k: float) -> None:
    """A thin shaft from near the strip to a pointed head, away from the track (up the picture)."""
    half, foot, neck, tip, head_half = 0.016, TRACK_EDGE + 0.10, TRACK_EDGE + 0.53, TRACK_EDGE + 0.70, 0.07
    d.rectangle([k * (along - half), row(neck, k), k * (along + half), row(foot, k)], fill=ARROW)
    d.polygon([(k * (along - head_half), row(neck, k)), (k * (along + head_half), row(neck, k)), (k * along, row(tip, k))], fill=ARROW)


# Each green's two pairs: (metres from the part's middle toward the lane, metres of the front foot from the track side, turn in
# degrees), spread and turned unevenly like the still's
PAIRS = ((-0.36, 0.22, 7.0), (0.30, 0.30, -5.0))


def drawn(k: float) -> "Image.Image":
    from PIL import Image, ImageDraw
    w, h = round(LONG * k), round(DEEP * k)
    pic = Image.new("RGBA", (w, h), (*BORDER, round(255 * LINE_ALPHA)))
    d = ImageDraw.Draw(pic)
    d.rectangle([0, 0, w, row(TRACK_EDGE + PRINT, k)], fill=(*BORDER, round(255 * CLEAR_ALPHA)))  # the clear edge, platform side
    parts = spans()
    for (a, b), fill in zip(parts, (GREEN, LANE, GREEN)):
        d.rectangle([k * a, row(TRACK_EDGE + PRINT, k), k * b, row(TRACK_EDGE, k)], fill=(*fill, round(255 * PRINT_ALPHA)))
    lane_a, lane_b = parts[1]
    streaks = Image.new("L", pic.size, 0)
    sd = ImageDraw.Draw(streaks)
    for x0 in np.arange(lane_a - DEEP, lane_b, 0.18):  # faint slanted wear across the lane, as in the still
        sd.polygon([(k * x0, k * DEEP), (k * (x0 + 0.03), k * DEEP), (k * (x0 + 0.53), 0), (k * (x0 + 0.5), 0)], fill=255)
    lane = Image.new("L", pic.size, 0)
    ImageDraw.Draw(lane).rectangle([k * lane_a, row(TRACK_EDGE + PRINT, k), k * lane_b, row(TRACK_EDGE, k)], fill=255)
    pic.paste((*STREAK, round(255 * PRINT_ALPHA)), mask=Image.fromarray(np.minimum(np.asarray(streaks), np.asarray(lane))))
    for (a, b), heading in ((parts[0], 1.0), (parts[2], -1.0)):  # toes toward the lane
        for toward, front, turn in PAIRS:
            toe = (a + b) / 2 + heading * (toward + 0.135)
            for depth, later, inner in ((front, 0.0, -1.0), (front + 0.21, 0.03, 1.0)):  # a left and a right foot
                sole(d, (toe - heading * later, TRACK_EDGE + depth), heading, inner, heading * math.radians(turn + 3 * inner), k)
    for along in ((lane_a + lane_b) / 2 - 0.34, (lane_a + lane_b) / 2 + 0.34):
        arrow(d, along, k)
    return pic


def wear(img: np.ndarray, seed: int) -> np.ndarray:
    """Soft blotches a few per cent lighter and darker, and pale scuffs, on the colour; the alpha is left as drawn."""
    from PIL import Image
    rng = np.random.default_rng(seed)
    h, w, _ = img.shape
    blot = np.asarray(Image.fromarray((rng.random((h // 16, w // 16)) * 255).astype(np.uint8)).resize((w, h), Image.BICUBIC), float) / 255
    out = img.copy()
    out[..., :3] *= (0.94 + 0.10 * blot)[..., None]
    scuff = rng.random((h, w)) > 0.996
    out[scuff, :3] = out[scuff, :3] * 0.6 + np.array(BORDER) * 0.4
    return out


def draw() -> np.ndarray:
    from PIL import Image, ImageFilter
    w, h = size()
    small = drawn(PX_M * AA).filter(ImageFilter.GaussianBlur(AA * 0.4)).resize((w, h), Image.LANCZOS)
    return np.clip(wear(np.asarray(small, float), 2195), 0, 255).astype(np.uint8)


def check(img: np.ndarray) -> None:
    w, h = size()
    assert img.shape == (h, w, 4), img.shape
    a, b = spans()[1]
    middle = round(h * (1 - (TRACK_EDGE + PRINT / 2) / DEEP))
    lane = img[middle - 10: middle + 10, round(PX_M * (a + 0.05)): round(PX_M * (a + 0.2))].reshape(-1, 4).mean(0)
    green = img[middle - 10: middle + 10, round(PX_M * 0.06): round(PX_M * 0.16)].reshape(-1, 4).mean(0)
    assert abs(lane[0] - lane[1]) < 15 and lane[0] > lane[2] + 50, f"the lane is a clear yellow, red and green about equal: {lane}"
    assert green[1] > green[0] + 60 and green[1] <= 160, f"the green is no brighter than the still's under the same light: {green}"
    clear = img[2: round(PX_M * PLATFORM_EDGE) - 4, w // 2, 3].mean()
    assert abs(clear - 255 * CLEAR_ALPHA) < 20 and abs(lane[3] - 255 * PRINT_ALPHA) < 20, (clear, lane[3])


if __name__ == "__main__":
    from PIL import Image
    picture = draw()
    check(picture)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(picture, "RGBA").save(OUT)
    print(f"wrote {OUT} {picture.shape[1]} x {picture.shape[0]}, {LONG:.2f} by {DEEP:.3f} m")
