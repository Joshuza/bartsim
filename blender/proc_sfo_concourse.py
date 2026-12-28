"""Procedural surfaces and signs for the terminal end of San Francisco International Airport station. Run
`python3 blender/procedural_textures.py sfo_concourse`; build_station_sfo_concourse.py reads data/stations/sfo_concourse/tex_proc/.

What each surface looks like was read off photos of the station. All drawn here, in Open Sans
and Arimo. Every flat sign is a part of one picture (signs.jpg), so that they all cost one draw.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))
import procedural_textures as P  # noqa: E402
import sign_symbols as Y  # noqa: E402
from sfo_concourse_layout import JOINT_M, OUT, PAGE, SPOTS, Spot  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SANS, BOLD = ROOT / "data/fonts/OpenSans-w630-100.ttf", ROOT / "data/fonts/OpenSans-w700-100.ttf"
SLAT_M = 0.1  # one ceiling slat
BLACK, AMBER, WHITE, BLUE, GREY = (12, 12, 14), (245, 190, 40), (240, 240, 238), (18, 78, 150), (70, 74, 76)


def slats(px_m: float) -> np.ndarray:
    """Dark grey metal slats that run across the hall, one every SLAT_M along the track."""
    img = P.concrete((1.2, 1.2), px_m, P.albedo((112, 116, 120), 0.17), 81, patch=0.03, holes=0, grain=0.01)
    x = (np.arange(img.shape[1]) + 0.5) / px_m % SLAT_M
    return img * np.where(x < 0.014, 0.22, np.where(x < 0.024, 1.25, 1.0))[None, :, None]


def terrazzo(px_m: float) -> np.ndarray:
    """[PHOTO] warm grey terrazzo, thick with dark and pale chips up to a centimetre wide, and a thin dark joint round each JOINT_M square."""
    img = P.granite((JOINT_M, JOINT_M), px_m, P.albedo((198, 186, 170), 0.30), 82)
    chips = Image.fromarray(np.random.default_rng(87).integers(0, 256, (int(JOINT_M / 0.011),) * 2, dtype=np.uint8))
    chips = np.asarray(chips.resize(img.shape[1::-1], Image.Resampling.BICUBIC), float)
    img = img * np.where(chips > 218, 1.32, np.where(chips < 42, 0.62, 1.0))[:, :, None]
    x, y = ((np.arange(n) + 0.5) / px_m for n in (img.shape[1], img.shape[0]))
    joint = (np.minimum(x, JOINT_M - x)[None, :] < 0.008) | (np.minimum(y, JOINT_M - y)[:, None] < 0.008)
    return img * np.where(joint, 0.45, 1.0)[:, :, None]


def wall_panels(px_m: float, size: tuple[float, float], colour: np.ndarray, seed: int, spread: float) -> np.ndarray:
    return P.tiles((2, 2), size, px_m, colour, colour * 0.35, 0.010, 0.0, spread, seed, dirt=0.03)


def font(size: int, face: Path = SANS) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(face), size)


class Page:
    """The page of signs."""

    def __init__(self) -> None:
        self.img = Image.new("RGB", (PAGE, PAGE), BLACK)
        self.d = ImageDraw.Draw(self.img)

    def ground(self, name: str, colour: tuple) -> Spot:
        p = SPOTS[name]
        self.d.rectangle((p.x, p.y, p.x + p.w - 1, p.y + p.h - 1), fill=colour)
        return p

    def words(self, at: tuple[float, float], text: str, size: int, ink: tuple, anchor: str = "mm", face: Path = SANS) -> None:
        self.d.text(at, text, fill=ink, font=font(size, face), anchor=anchor)

    def symbol(self, kind: str, x: float, y: float, size: int, paper: tuple, ink: tuple, around: tuple) -> None:
        self.img.paste(Y.tile(kind, paper, ink, around, size), (round(x), round(y)))

    def arrow(self, x: float, y: float, size: int) -> None:
        """A black arrow pointing up on an amber square."""
        self.d.rounded_rectangle((x, y, x + size, y + size), size * 0.07, fill=AMBER)
        m, w = x + size / 2, round(size * 0.12)
        self.d.line([(m, y + size * 0.84), (m, y + size * 0.2)], fill=BLACK, width=w)
        self.d.line([(m - size * 0.27, y + size * 0.46), (m, y + size * 0.17), (m + size * 0.27, y + size * 0.46)], fill=BLACK, width=w, joint="curve")

    def boards(self) -> None:
        p = self.ground("welcome", BLACK)
        self.words((p.x + p.w / 2, p.y + p.h / 2), "Welcome to SFO International Terminal", 46, WHITE)
        p = self.ground("city", BLACK)
        self.symbol("train", p.x + 250, p.y + 25, 70, WHITE, BLACK, BLACK)
        self.words((p.x + 340, p.y + p.h / 2), "BART Trains to City", 56, WHITE, "lm")
        p = self.ground("airport", GREY)
        self.words((p.x + p.w / 2, p.y + p.h / 2), "Welcome to San Francisco International Airport", 54, WHITE)
        p = self.ground("exit_green", (20, 24, 22))
        self.words((p.x + p.w / 2, p.y + p.h / 2), "EXIT", 96, (60, 235, 120), face=BOLD)
        p = self.ground("way_out", BLACK)
        self.arrow(p.x + 40, p.y + 32, 72)
        self.symbol("plane", p.x + 124, p.y + 32, 72, AMBER, BLACK, BLACK)
        self.words((p.x + 215, p.y + p.h / 2), "Terminals", 56, AMBER, "lm", BOLD)
        self.arrow(p.x + 640, p.y + 32, 72)
        self.words((p.x + 735, p.y + p.h / 2), "EXIT", 72, AMBER, "lm", BOLD)
        p = self.ground("to_trains", BLACK)
        self.words((p.x + 60, p.y + p.h / 2), "No Smoking", 56, AMBER, "lm", BOLD)
        self.arrow(p.x + 470, p.y + 32, 72)
        self.words((p.x + 565, p.y + p.h / 2), "To All Trains", 56, AMBER, "lm", BOLD)
        for name, text, paper in (("tickets", "Tickets", BLACK), ("information", "Information", BLUE), ("agent", "BART Station Agent", BLUE)):
            p = self.ground(name, paper)
            self.words((p.x + p.w / 2, p.y + p.h / 2), text, 50, WHITE)

    def machines(self) -> None:
        """The ticket and change machines' fronts: steel, a screen, slots and a tray."""
        for name, title in (("machine", "Tickets"), ("change", "Change")):
            p = self.ground(name, (150, 153, 155))
            box = lambda x0, y0, x1, y1, c, p=p: self.d.rectangle((p.x + x0, p.y + y0, p.x + x1, p.y + y1), fill=c)  # noqa: E731
            box(0, 0, p.w - 1, 95, BLUE)
            self.words((p.x + p.w / 2, p.y + 48), title, 58, WHITE)
            box(24, 130, 214, 290, (18, 22, 28))
            box(34, 140, 204, 280, (96, 150, 200) if name == "machine" else (28, 60, 44))
            for k, c in enumerate(((30, 32, 34), (30, 32, 34), (18, 78, 150))):
                box(244, 140 + 58 * k, 334, 172 + 58 * k, c)
            box(24, 330, 334, 336, (95, 98, 100))
            for k in range(3):
                box(40 + 100 * k, 360, 110 + 100 * k, 376, (24, 24, 26))
            box(60, 450, 300, 540, (40, 42, 44))
            box(70, 462, 290, 540, (14, 14, 16))
            box(0, 690, p.w - 1, p.h - 1, (60, 62, 64))

    def map(self) -> None:
        """A map of the lines without names, as it reads from a few metres."""
        p = self.ground("map", (232, 236, 238))
        self.d.rectangle((p.x, p.y, p.x + p.w, p.y + 80), fill=BLUE)
        self.words((p.x + 24, p.y + 40), "BART System Map", 40, WHITE, "lm")
        lines = (((226, 40, 40), [(300, 130), (290, 240), (250, 320), (120, 380), (90, 520), (130, 640)]),
                 ((250, 200, 20), [(460, 150), (380, 260), (264, 334), (130, 394), (104, 524), (146, 636)]),
                 ((40, 150, 80), [(400, 660), (380, 480), (300, 360), (140, 408), (118, 500)]),
                 ((40, 140, 210), [(470, 470), (376, 450), (300, 376), (150, 422), (132, 500)]),
                 ((240, 140, 40), [(314, 130), (304, 240), (320, 360), (394, 480), (414, 660)]))
        for colour, points in lines:
            self.d.line([(p.x + x, p.y + y) for x, y in points], fill=colour, width=11, joint="curve")
            for x, y in points:
                self.d.ellipse((p.x + x - 8, p.y + y - 8, p.x + x + 8, p.y + y + 8), fill=WHITE, outline=(40, 40, 40), width=2)

    def small(self) -> None:
        p = self.ground("screen", (8, 10, 14))
        self.d.rectangle((p.x, p.y, p.x + p.w, p.y + 70), fill=(40, 60, 90))
        self.words((p.x + 24, p.y + 35), "BART Departures", 40, WHITE, "lm")
        for k, (name, colour) in enumerate((("Richmond", (226, 40, 40)), ("Antioch", (250, 200, 20)), ("Millbrae", (226, 40, 40)))):
            y = p.y + 130 + 100 * k
            self.d.ellipse((p.x + 30, y - 22, p.x + 74, y + 22), fill=colour)
            self.words((p.x + 100, y), name, 54, WHITE, "lm")
        p = self.ground("hours", BLACK)  # [PHOTO] the board between the doors; the hours are BART's own, bart.gov/guide/faq
        for k, text in enumerate(("BART Hours", "of Operation")):
            self.words((p.x + 18, p.y + 32 + 38 * k), text, 34, WHITE, "lm")
        for k, text in enumerate(("Weekdays 5 am to midnight", "Saturday 6 am to midnight", "Sunday 8 am to midnight")):
            self.words((p.x + 18, p.y + 128 + 40 * k), text, 22, WHITE, "lm")
        p = self.ground("wet", (250, 214, 30))  # [CABCAM] the yellow board with a falling figure
        self.words((p.x + p.w / 2, p.y + 34), "CAUTION", 38, BLACK, face=BOLD)
        self.d.rectangle((p.x + 14, p.y + 64, p.x + p.w - 14, p.y + 198), fill=WHITE)
        x, y = p.x + 92, p.y + 72
        self.d.ellipse((x + 18, y, x + 44, y + 26), fill=BLACK)
        for line in (((26, 30), (-4, 78)), ((20, 40), (58, 30)), ((20, 40), (-22, 24)), ((-4, 78), (42, 92)), ((-4, 78), (28, 112))):
            self.d.line([(x + a, y + b) for a, b in line], fill=BLACK, width=11)
        self.d.line([(p.x + 26, p.y + 190), (p.x + p.w - 26, p.y + 190)], fill=BLACK, width=5)
        self.words((p.x + p.w / 2, p.y + 228), "Wet floor", 34, BLACK, face=BOLD)
        p = self.ground("stand", (120, 178, 220))
        self.d.rectangle((p.x, p.y + 430, p.x + p.w, p.y + p.h), fill=(20, 34, 60))
        for k, text in enumerate(("Need a", "Clipper", "Card?")):
            self.words((p.x + 30, p.y + 80 + 92 * k), text, 78, (14, 28, 52), "lm", BOLD)
        for k, text in enumerate(("Buy one at the", "ticket machines.")):
            self.words((p.x + 30, p.y + 500 + 62 * k), text, 44, WHITE, "lm")
        p = self.ground("poster", (228, 230, 232))  # [CABCAM] a blue notice about the elevator and escalators
        self.d.rectangle((p.x, p.y, p.x + p.w, p.y + 176), fill=(20, 96, 176))
        for k, text in enumerate(("Elevator,", "escalators", "and stairs")):
            self.words((p.x + 18, p.y + 38 + 50 * k), text, 40, WHITE, "lm", BOLD)
        for k, text in enumerate(("Follow the", "platform away", "from the gates.")):
            self.words((p.x + 18, p.y + 220 + 46 * k), text, 32, (24, 30, 38), "lm")

    def notices(self) -> None:
        """[CABCAM] The three boards behind the fence at the end of the track, two white and one blue. The blue one told of free buses
        for one weekend's closure and the others cannot be read, so they hold plain facts, the usual rules and the way on."""
        ink, blue = (24, 30, 38), (28, 58, 128)
        p = self.ground("trains", (232, 234, 236))
        self.d.rectangle((p.x, p.y, p.x + p.w, p.y + 92), fill=blue)
        self.words((p.x + 22, p.y + 46), "Trains from SFO", 50, WHITE, "lm", BOLD)
        for k, (name, colour, to, dark) in enumerate((("Red Line", (214, 32, 40), "San Francisco, Richmond", False), ("Yellow Line", (250, 206, 20), "San Francisco, Antioch", True))):
            y = p.y + 112 + 124 * k
            self.d.rounded_rectangle((p.x + 22, y, p.x + 226, y + 50), 8, fill=colour)
            self.words((p.x + 124, y + 25), name, 34, BLACK if dark else WHITE, face=BOLD)
            self.words((p.x + 22, y + 80), to, 32, ink, "lm")
        self.d.rectangle((p.x, p.y + p.h - 18, p.x + p.w, p.y + p.h), fill=blue)
        p = self.ground("manners", (232, 234, 236))
        self.d.rectangle((p.x, p.y, p.x + p.w, p.y + 92), fill=blue)
        self.words((p.x + 22, p.y + 46), "On the platform", 50, WHITE, "lm", BOLD)
        for k, text in enumerate(("Stay behind the", "yellow strip.", "Let people off first.", "No smoking or vaping.")):
            self.words((p.x + 22, p.y + 130 + 54 * k + (14 if k > 1 else 0)), text, 38, ink, "lm")
        self.d.rectangle((p.x, p.y + p.h - 18, p.x + p.w, p.y + p.h), fill=blue)
        p = self.ground("terminals", (20, 78, 178))
        self.words((p.x + p.w / 2, p.y + 58), "Airport terminals", 48, WHITE, face=BOLD)
        self.words((p.x + p.w / 2, p.y + 116), "and AirTrain", 48, WHITE, face=BOLD)
        self.d.line((p.x + 60, p.y + 168, p.x + p.w - 60, p.y + 168), fill=WHITE, width=4)
        for k, text in enumerate(("Go through the", "fare gates and the", "glass doors.")):
            self.words((p.x + p.w / 2, p.y + 212 + 56 * k), text, 40, WHITE)

    def pictures(self) -> None:
        """Three prints of hills and water for the corridor, our own."""
        rng = np.random.default_rng(83)
        skies = (((236, 196, 150), (120, 150, 178)), ((196, 214, 224), (86, 124, 150)), ((244, 214, 170), (178, 110, 96)))
        for k, (low, high) in enumerate(skies):
            p = SPOTS[f"picture_{k}"]
            y = np.linspace(0, 1, p.h)[:, None, None]
            img = Image.fromarray(np.broadcast_to(np.array(high) * (1 - y) + np.array(low) * y, (p.h, p.w, 3)).astype(np.uint8).copy())
            d = ImageDraw.Draw(img)
            for j in range(4):  # ridge behind ridge, darker as they come nearer
                x = np.arange(0, p.w + 12, 12)
                wave = sum(np.sin(x / rng.uniform(40, 150) + rng.uniform(0, 6)) * rng.uniform(6, 24) for _ in range(3))
                shade = tuple(int(c * (0.72 - 0.16 * j)) for c in high)
                d.polygon([(0, p.h), *zip(x.tolist(), (p.h * (0.48 + 0.13 * j) + wave).tolist()), (p.w, p.h)], fill=shade)
            self.img.paste(img, (p.x, p.y))


def signs() -> np.ndarray:
    page = Page()
    for draw in (page.boards, page.machines, page.map, page.small, page.notices, page.pictures):
        draw()
    return P.linear(np.asarray(page.img))


def images() -> dict[str, np.ndarray]:
    return {
        "slats": slats(256),
        "floor": terrazzo(340),
        "white": wall_panels(170, (1.5, 0.9), P.albedo((224, 223, 217), 0.52), 84, 0.012),
        "charcoal": wall_panels(170, (1.5, 1.05), P.albedo((92, 94, 98), 0.085), 85, 0.05),
        "signs": signs(),
    }


def check() -> None:
    spots = list(SPOTS.items())
    for k, (name, a) in enumerate(spots):
        assert a.x + a.w <= PAGE and a.y + a.h <= PAGE, name
        for other, b in spots[k + 1:]:
            assert a.x + a.w <= b.x or b.x + b.w <= a.x or a.y + a.h <= b.y or b.y + b.h <= a.y, (name, other)


if __name__ == "__main__":
    check()
    print("proc_sfo_concourse: checks passed")
