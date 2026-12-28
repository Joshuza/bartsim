"""Balboa Park's signs, drawn into one image so that every sign in a stretch of the station is one draw call.

Run `python3 blender/balboa_signs.py` (plain Python with Pillow) to draw data/stations/balboa_park/tex_proc/boards.png.
The station's scripts ask uv(name) where a sign lies in that image and SIZE[name] how large it hangs.

Sources: [FILM] cab film frames 26743 to 27110, for wording, colour and size (good to about 10 %).
[PHOTO] "North end of Balboa Park station platform, March 2018" and "Balboa Park BART station platform 2",
Wikimedia Commons, for the row of street names and "PLATFORM 1" and "2". [GUESS] anything too small to read there.
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "stations" / "balboa_park" / "tex_proc" / "boards.png"
FONT = ROOT / "data" / "fonts" / "OpenSans[wdth,wght].ttf"  # the Frutiger stand-in the other stations use
SHEET, PX_M, GAP = (2048, 1024), 360, 6

# width and height in metres; the order packs the image, tallest first
SIZE = {
    "map": (1.20, 1.33), "notice": (0.60, 0.80), "danger": (0.85, 0.60), "name": (1.90, 0.45),
    "way_exit": (1.80, 0.42), "way_1": (1.80, 0.42), "way_2": (1.80, 0.42), "exit_only": (2.00, 0.36),
    "exit_pair": (2.20, 0.34), "streets": (2.20, 0.26), "ledge": (2.00, 0.28), "exit_up": (1.00, 0.26),
    "platform_1": (0.80, 0.14), "platform_2": (0.80, 0.14),
}
WHITE, INK, BLACK = (244, 244, 240), (16, 34, 62), (22, 23, 26)
RED, GREEN, AMBER = (186, 22, 30), (0, 122, 72), (255, 206, 90)


def places() -> dict[str, tuple[int, int, int, int]]:
    """Each sign's pixels in the image, left to right in rows."""
    out, x, y, row = {}, 0, 0, 0
    for name, (w, h) in SIZE.items():
        pw, ph = round(w * PX_M), round(h * PX_M)
        if x + pw > SHEET[0]:
            x, y, row = 0, y + row + GAP, 0
        out[name] = (x, y, x + pw, y + ph)
        x, row = x + pw + GAP, max(row, ph)
    assert max(b[3] for b in out.values()) <= SHEET[1], "the signs do not fit the image"
    return out


def uv(name: str) -> tuple[float, float, float, float]:
    """(u0, v0, u1, v1) for station_kit.picture, half a pixel inside the sign."""
    x0, y0, x1, y1 = places()[name]
    w, h = SHEET
    return (x0 + 0.5) / w, 1 - (y1 - 0.5) / h, (x1 - 0.5) / w, 1 - (y0 + 0.5) / h


# ================================================================ drawing (Pillow from here on)

def _type(px: int, weight: int = 700):
    from PIL import ImageFont
    font = ImageFont.truetype(str(FONT), px)
    font.set_variation_by_axes([100, weight] if font.get_variation_axes()[0]["name"] in (b"Width", "Width") else [weight, 100])
    return font


def _arrow(draw, x: float, y: float, r: float, way: str, fill) -> None:
    """An arrow about 2 r across at (x, y), pointing up, left or right."""
    up = [(0, -1), (0.85, -0.1), (0.5, 0.2), (0.22, -0.1), (0.22, 1), (-0.22, 1), (-0.22, -0.1), (-0.5, 0.2), (-0.85, -0.1)]
    turn = {"up": lambda a, b: (a, b), "right": lambda a, b: (-b, a), "left": lambda a, b: (b, -a)}[way]
    draw.polygon([(x + r * p, y + r * q) for p, q in (turn(a, b) for a, b in up)], fill=fill)


def _panel(name: str, ground):
    from PIL import Image, ImageDraw
    img = Image.new("RGB", tuple(round(v * PX_M) for v in SIZE[name]), ground)
    return img, ImageDraw.Draw(img), *img.size


def _words(name: str, words: str, ground, ink, share: float = 0.55, weight: int = 700):
    img, draw, w, h = _panel(name, ground)
    draw.text((w / 2, h / 2), words, fill=ink, font=_type(round(h * share), weight), anchor="mm")
    return img


def way_board(name: str, lines: tuple[str, ...], way: str, number: str | None, ground=BLACK):
    """[FILM] the black boards hung before each climb: an arrow on the side it points to and the line ends or
    "Exit", with the platform's number in a white square."""
    img, draw, w, h = _panel(name, ground)
    right = way == "right"
    edge = h * 0.42
    _arrow(draw, w - edge if right else edge, h / 2, h * 0.24, way, WHITE)
    x, anchor = (w - edge * 2, "rm") if right else (edge * 2, "lm")
    if number:
        q = h * 0.26
        cx = x - q if right else x + q
        draw.rectangle((cx - q, h / 2 - q, cx + q, h / 2 + q), fill=WHITE)
        draw.text((cx, h / 2), number, fill=BLACK, font=_type(round(h * 0.42)), anchor="mm")
        x += -2.5 * q if right else 2.5 * q
    for k, words in enumerate(lines):
        draw.text((x, h * (k + 0.5 + (0.08 if k == 0 else -0.08) * (len(lines) > 1)) / len(lines)), words, fill=WHITE,
                  font=_type(round(h * (0.27 if len(lines) > 1 else 0.36)), 600), anchor=anchor)
    return img


def ledge_board():
    """[FILM] white lit "Balboa Park" signs on the canopies, with a block of small pictograms at one end."""
    img, draw, w, h = _panel("ledge", WHITE)
    draw.text((w * 0.43, h / 2), "Balboa Park", fill=INK, font=_type(round(h * 0.62), 600), anchor="mm")
    q = h * 0.38
    for k in range(4):
        x, y = w - h * 1.0 + (k % 2) * q * 1.12, h * 0.1 + (k // 2) * q * 1.12
        draw.rectangle((x, y, x + q, y + q), fill=(0, 92, 170) if k == 0 else INK)
        draw.ellipse((x + q * 0.35, y + q * 0.15, x + q * 0.65, y + q * 0.45), fill=WHITE)
        draw.rectangle((x + q * 0.38, y + q * 0.5, x + q * 0.62, y + q * 0.85), fill=WHITE)
    return img


def _square_arrow(draw, x: float, h: int, way: str) -> None:
    """A dark arrow in a white square in the middle of a board h high."""
    q = h * 0.32
    draw.rectangle((x - q, h / 2 - q, x + q, h / 2 + q), fill=WHITE)
    _arrow(draw, x, h / 2, q * 0.75, way, BLACK)


def exit_pair():
    """[PHOTO platform 2] two lit boxes end to end over the north escalator, so it does read "EXIT EXIT": each has
    its word by the joint and its arrow at the outer end."""
    img, draw, w, h = _panel("exit_pair", (52, 58, 66))
    draw.line((w / 2, 0, w / 2, h), fill=BLACK, width=8)
    for side, anchor in ((-1, "rm"), (1, "lm")):
        draw.text((w / 2 + side * h * 0.22, h / 2), "EXIT", fill=WHITE, font=_type(round(h * 0.66)), anchor=anchor)
        _square_arrow(draw, w / 2 + side * (w / 2 - h * 0.6), h, "up")
    return img


def streets():
    """[PHOTO platform 2] the row under it, three boxes: each way to a train at the ends, the street in the middle."""
    img, draw, w, h = _panel("streets", (52, 58, 66))
    font, arrow = _type(round(h * 0.30), 600), h * 0.40  # arrow: from a box's end to the middle of its arrow
    boxes = (("East Bay", ("left", None)), ("Geneva Ave", ("up", "up")), ("Millbrae SFO", (None, "right")))
    needs = [font.getlength(words) + 2 * arrow * sum(1 for way in ways if way) for words, ways in boxes]
    spare = (w - sum(needs)) / len(boxes)
    assert spare > 12, "the words do not fit their boxes"
    a = 0.0
    for (words, ways), need in zip(boxes, needs):
        b = a + need + spare
        for x, way in zip((a + arrow, b - arrow), ways):
            if way:
                _square_arrow(draw, x, h, way)
        room = (a + 2 * arrow * bool(ways[0]), b - 2 * arrow * bool(ways[1]))
        draw.text((sum(room) / 2, h / 2), words, fill=WHITE, font=font, anchor="mm")
        if a:
            draw.line((a, 0, a, h), fill=BLACK, width=6)
        a = b
    return img


def danger():
    """[FILM] the sign on the gate to the tunnel walkway (frame 27300)."""
    img, draw, w, h = _panel("danger", WHITE)
    draw.rectangle((0, 0, w, h * 0.34), fill=RED)
    draw.text((w / 2, h * 0.17), "DANGER", fill=WHITE, font=_type(round(h * 0.25)), anchor="mm")
    for k, words in enumerate(("ELECTRIC THIRD RAIL", "DO NOT ENTER")):
        draw.text((w / 2, h * (0.53 + 0.25 * k)), words, fill=RED, font=_type(round(h * 0.115)), anchor="mm")
    return img


def notice():
    """[PHOTO south end, 2018] a white notice with red type by the headwall's door; its words are a [GUESS]."""
    img, draw, w, h = _panel("notice", WHITE)
    for k, (words, ink) in enumerate((("NO EXIT", RED), ("Authorized", INK), ("staff only", INK))):
        draw.text((w / 2, h * (0.24 + 0.26 * k)), words, fill=ink, font=_type(round(h * (0.17 if k == 0 else 0.12))), anchor="mm")
    return img


def exit_up():
    """[FILM][PHOTO bench] the small lit "EXIT" with an arrow over the map on the north escalator's pier."""
    img, draw, w, h = _panel("exit_up", BLACK)
    draw.text((w * 0.4, h / 2), "EXIT", fill=AMBER, font=_type(round(h * 0.66)), anchor="mm")
    _arrow(draw, w * 0.82, h / 2, h * 0.3, "up", AMBER)
    return img


def system_map():
    import numpy as np
    from PIL import Image
    import station_map_drawn
    w, h = (round(v * PX_M) for v in SIZE["map"])
    return Image.fromarray((station_map_drawn.system_map(w, h) * 255).astype(np.uint8))


def draw_all() -> None:
    from PIL import Image
    boards = {
        "map": system_map(), "notice": notice(), "danger": danger(), "name": _words("name", "Balboa Park", WHITE, INK, 0.62, 600),
        "way_exit": way_board("way_exit", ("Exit", "Elevator"), "up", None, GREEN), "way_1": way_board("way_1", ("Daly City, Millbrae", "SFO Airport"), "left", "1"),
        "way_2": way_board("way_2", ("Richmond, Antioch", "Dublin, Berryessa"), "right", "2"),
        "exit_only": _words("exit_only", "EXIT  Emergency Exit Only", RED, WHITE, 0.36), "exit_pair": exit_pair(), "streets": streets(),
        "ledge": ledge_board(), "exit_up": exit_up(), "platform_1": _words("platform_1", "PLATFORM 1", WHITE, INK, 0.66),
        "platform_2": _words("platform_2", "PLATFORM 2", WHITE, INK, 0.66),
    }
    assert boards.keys() == SIZE.keys()
    sheet = Image.new("RGB", SHEET, BLACK)
    for name, (x0, y0, x1, y1) in places().items():
        assert boards[name].size == (x1 - x0, y1 - y0), name
        sheet.paste(boards[name], (x0, y0))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(OUT)
    print("balboa_signs: wrote", OUT)


if __name__ == "__main__":
    boxes = list(places().values())
    assert all(a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1] for k, a in enumerate(boxes) for b in boxes[k + 1:]), "signs overlap"
    draw_all()
