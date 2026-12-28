"""The pictures of the legacy saloon, all drawn here: legacy_saloon.jpg (plain colours, seats, floor, wall panels, grilles)
and legacy_signs.jpg (what is printed: the system map, the safety signs, the posters). Imported by legacy_saloon.py.

SIGNS [PHOTO] flickr_51443900896, commons_49273470, commons_55080505, commons_110847682, flickr_4281234394 (docs/car-sources.csv):
  a framed system map beside a doorway; PRIORITY SEATING in white on blue with the line of the law under it; BICYCLE PRIORITY
  AREA; DANGER, do not lean, on the door windows; FIRE EXTINGUISHER and OPERATOR CALL, one letter under the other, on the end
  walls; WARNING about the cameras; NO SMOKING and NO EATING on the pillars between windows; the police number. The real type
  was not identified, so all of it is Open Sans. Small print that cannot be read is left out or marked GUESS.
POSTERS  the real cars carried adverts; none is copied. These three carry on the stations' invented campaigns.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from fotf_paint import Sheet, box, outline, polygon, rgb
from fotf_parts import WORK, write_image
from fotf_saloon_cards import Card, bicycle, cigarette, door_card, food, evacuation_poster, holding, pregnant, ringed, senior, type_line
from legacy_saloon_parts import ATLAS, BOXES, SIGN_BOXES, SIGN_SHEET, SWATCHES

WHITE, INK, RED, BLUE = rgb(242, 241, 235), rgb(30, 31, 34), rgb(192, 38, 34), rgb(28, 62, 142)
CREAM, WARN_RED = rgb(226, 214, 176), rgb(178, 66, 34)
LINES = {"red": rgb(226, 34, 38), "yellow": rgb(244, 204, 30), "orange": rgb(240, 144, 40), "green": rgb(64, 160, 70), "blue": rgb(24, 128, 190)}
MAP_JSON = Path(__file__).resolve().parents[1] / "assets" / "map" / "bart_map.json"


def colour(name: str) -> np.ndarray:
    return np.array(SWATCHES[name]) / 255.0


class Sign(Card):
    """A card of the legacy sheet: x to the right, z up, in its own pixels."""

    def __init__(self, name: str, ground: np.ndarray, boxes: dict = SIGN_BOXES) -> None:
        x0, y0, x1, y1 = boxes[name]
        Sheet.__init__(self, 0, x1 - x0, 0, y1 - y0, 1.0)
        self.img[:] = ground


# ---------------------------------------------------------------- surfaces

def fleck(rng, h: int, w: int, amount: float) -> np.ndarray:
    return rng.normal(0, amount, (h, w, 1))


def seam(card: Sign, points: list, shade: np.ndarray, width: float = 2.2) -> None:
    card.strokes([points], width, shade)


def vinyl(name: str, tone: str, seed: int) -> Sign:
    """The front of one back or one cushion: plain bolsters and head roll round a lighter flecked insert, stitched
    seams. New and clean [PHOTO] flickr_7435280466, commons_110847682."""
    rng = np.random.default_rng(seed)
    base = colour(tone)
    card = Sign(name, base, BOXES)
    w, h, back = card.w, card.h, name.startswith("back")
    x0, x1 = 0.17 * w, 0.83 * w
    z0, z1 = (0.0, 0.755 * h) if back else (0.0, 0.86 * h)
    light = np.clip(base * (1.12 if tone == "sage" else 1.05), 0, 1)
    card.block(x0, x1, z0, z1, light)
    grain = rng.normal(0, 1, (h, w, 1))
    inside = np.zeros((h, w, 1))
    inside[h - int(z1):h - int(z0), int(x0):int(x1)] = 1
    clumps = np.kron(rng.normal(0, 1, (h // 5 + 1, w // 4 + 1)), np.ones((5, 4)))[:h, :w, None]  # the weave: upright flecks of 5 by 6 mm, which still show from the next seat
    card.img *= 1 + grain * 0.016 + (0.030 if tone == "sage" else 0.012) * inside * clumps
    dark = base * 0.55
    for x in (x0, x1):
        seam(card, [(x, z0), (x, z1)], dark)
    seam(card, [(0, z1), (w, z1)], dark)
    u, v = np.meshgrid(np.linspace(0, 1, w), np.linspace(1, 0, h))
    edge = np.minimum(np.minimum(u, 1 - u) / 0.05, 1.0) * np.minimum((v if back else 1.0) / 0.06 + 0.35, 1.0)
    card.img *= (0.86 + 0.14 * np.clip(edge, 0, 1))[..., None]  # it curves away and darkens toward its neighbours
    return card


def floor(name: str, seed: int, tone: tuple = (149, 146, 139)) -> Sign:
    """A metre of speckled grey sheet vinyl [PHOTO] commons_49273470, flickr_51443900896."""
    rng = np.random.default_rng(seed)
    base = np.array(tone) / 255
    card = Sign(name, base, BOXES)
    h, w = card.h, card.w
    card.img += fleck(rng, h, w, 0.012)
    for share, shade in ((0.0030, 1.40), (0.0035, 0.66)):
        spots = rng.random((h, w)) < share
        spots |= np.roll(spots, 1, 1)
        spots |= np.roll(spots, 1, 0)  # 4 mm, or they melt into the ground a few steps away
        card.img[spots] = base * shade
    return card


def marker() -> Sign:
    """The cream-yellow band of the same sheet across the aisle, a thin joint at the left and right of the card
    [PHOTO] Interior_of_BART_B_car_Sep_2021."""
    card = floor("marker", 3, (204, 193, 164))
    x = np.arange(card.w)
    joint = np.minimum(x, card.w - 1 - x)[None, :, None]
    card.img *= 1 - 0.25 * (joint < 5)  # 3 of these pixels are cut off as the card's margin
    return card


def panel() -> Sign:
    """The wall under the windows: cream laminate with a fine grain [PHOTO] commons_110847682."""
    rng, card = np.random.default_rng(5), Sign("panel", colour("wall"), BOXES)
    card.img += fleck(rng, card.h, card.w, 0.008)
    return card


def slotted(name: str, ground: str, pitch: int, slot: int) -> Sign:
    card = Sign(name, colour(ground), BOXES)
    for z in range(8, card.h - 8, pitch):
        card.block(10, card.w - 10, z, z + slot, colour(ground) * 0.28)
    return card


def sill() -> Sign:
    """The aluminium threshold with its ribs [PHOTO] commons_49273470."""
    card = Sign("sill", colour("aluminium"), BOXES)
    for z in range(8, card.h - 8, 9):  # the ribs run on from card to card
        card.block(0, card.w, z, z + 4, colour("aluminium") * 0.62)
    card.img += fleck(np.random.default_rng(8), card.h, card.w, 0.01)
    return card


def kick_plate() -> Sign:
    """The brushed steel plate on a door post's slope [PHOTO] commons_49273470."""
    rng, card = np.random.default_rng(9), Sign("kick_plate", colour("aluminium"), BOXES)
    card.img *= 1 + rng.normal(0, 0.015, (1, card.w, 1))
    for x in (12, card.w - 12):
        for z in (12, card.h - 12):
            card.disc(x, z, 4, colour("screw") * 0.7)
    return card


def atlas_image():
    img = np.zeros((ATLAS, ATLAS, 3))
    for i, c in enumerate(SWATCHES):
        row, col = divmod(i, ATLAS // 32)
        img[row * 32:row * 32 + 32, col * 32:col * 32 + 32] = colour(c)
    cards = {f"{part}_{tone}": vinyl(f"{part}_{tone}", tone, k) for k, (part, tone) in
             enumerate((p, t) for p in ("back", "cushion") for t in ("sage", "yellow"))}
    cards |= {"floor": floor("floor", 1), "floor_aisle": floor("floor_aisle", 2), "marker": marker(), "vent": slotted("vent", "lamp_frame", 7, 3), "sill": sill(),
              "panel": panel(), "kick_plate": kick_plate(), "grille": slotted("grille", "kick", 8, 4)}
    for name, card in cards.items():
        x0, y0, x1, y1 = BOXES[name]
        img[y0:y1, x0:x1] = np.clip(card.img, 0, 1)
    return write_image(img, WORK / "tex" / "legacy_saloon.jpg", quality=90)


# ---------------------------------------------------------------- what is printed

def system_map() -> Sign:
    """The system map in its frame, drawn from the game's own map data: pale water, white land, the five lines
    side by side, a dot for each station [PHOTO] flickr_51443900896 (its look, not its artwork)."""
    data, card = json.loads(MAP_JSON.read_text()), Sign("map", rgb(236, 237, 232))
    x0, x1, y0, y1 = -21000, 65500, -43000, 38000  # the whole system in 2023, in metres
    k = card.w / (x1 - x0)
    at = lambda x, y: ((x - x0) * k, 18 + (y - y0) * k)  # noqa: E731
    near = lambda ring: any(x0 - 9e3 < p[0] < x1 + 9e3 and y0 - 9e3 < p[1] < y1 + 9e3 for p in ring)  # noqa: E731
    for shape in data["water"]:
        for ring, shade in zip(shape, [rgb(204, 218, 222)] + [rgb(236, 237, 232)] * 99):
            if len(ring) > 3 and near(ring):
                card.fill(polygon([at(*p) for p in ring[::max(1, len(ring) // 500)]]), shade)
    for leg in data["legs"]:
        pts = np.array([at(*p) for p in leg["points"]])
        if len(pts) < 2:
            continue
        d = np.gradient(pts, axis=0)
        n = np.stack([-d[:, 1], d[:, 0]], 1) / np.maximum(np.hypot(*d.T), 1e-6)[:, None]
        names = [c for c in LINES if c in leg["lines"]]
        for i, c in enumerate(names):
            card.strokes([[tuple(p) for p in pts + n * (i - (len(names) - 1) / 2) * 3.4]], 3.4, LINES[c])
    dots = []
    for station in data["stations"].values():
        x, z = at(station["x"], station["y"])
        card.disc(x, z, 4.2, INK)
        card.disc(x, z, 2.6, WHITE)
        dots.append((x, z, station["name"]))
    taken = [(x - 5, z - 5, x + 5, z + 5) for x, z, _ in dots]
    for x, z, name in dots:  # each name where it covers nothing: right, left, then a little higher or lower
        size, wide = 5.6, type_line(name, True)[1] * 5.6
        spots = [(x + dx, z - 3 + dz) for dz in (0, 6, -6, 11, -11, 16, -16) for dx in (8, -8 - wide)]
        free = lambda a, b: 2 < a < card.w - wide and not any(a < p[2] and a + wide > p[0] and b - 1 < p[3] and b + size + 1 > p[1] for p in taken)  # noqa: E731
        spot = next((s for s in spots if free(*s)), spots[0])
        taken.append((spot[0], spot[1] - 1, spot[0] + wide, spot[1] + size + 1))
        card.line(name, *spot, size, INK, True)
    card.block(0, card.w, card.h - 54, card.h, rgb(236, 237, 232))
    card.line("BART System Map", 18, card.h - 40, 20, INK, True)
    card.block(18, 150, 26, 142, WHITE)
    for i, (name, c) in enumerate(LINES.items()):
        card.block(26, 52, 122 - 20 * i, 130 - 20 * i, c)
        card.line(f"{name.title()} Line", 60, 122 - 20 * i, 7, INK, True)
    card.line("Map data © OpenStreetMap contributors", card.w - 10, 8, 5, INK, align=1.0)
    return card


def fitted(name: str, full: Card) -> Sign:
    """A card of the current train at the size this sheet has for it."""
    from fotf_parts import resize
    card = Sign(name, WHITE)
    card.img[:] = resize(np.clip(full.img, 0, 1).astype(np.float32), card.w, card.h)
    return card


def priority() -> Sign:
    card = Sign("priority", BLUE)
    card.line("PRIORITY SEATING", card.w / 2, card.h - 30, 18, WHITE, True, 0.5)
    for k, x in enumerate((90, 240, 390)):
        (pregnant if k == 1 else lambda *a: senior(*a, False))(card, x - 6, 8, 74)
    return card


def law() -> Sign:
    card = Sign("law", colour("board"))
    card.line("FEDERAL LAW REQUIRES THESE SEATS BE MADE", card.w / 2, 42, 14, INK, True, 0.5)
    card.line("AVAILABLE TO SENIORS & PERSONS WITH DISABILITIES", card.w / 2, 14, 14, INK, True, 0.5)
    return card


def space() -> Sign:
    card = Sign("space", BLUE)
    card.symbol("wheelchair", 16, 12, card.h - 24)
    card.line("FEDERAL LAW REQUIRES THIS SPACE BE", 124, 72, 14, WHITE, True)
    card.line("MADE AVAILABLE TO WHEELCHAIR USERS", 124, 40, 14, WHITE, True)
    return card


def bike() -> Sign:
    card = Sign("bike", BLUE)
    card.line("BICYCLE PRIORITY AREA", card.w / 2, card.h - 24, 10.5, WHITE, True, 0.5)
    bicycle(card, 42, 12, 126)
    return card


def notice() -> Sign:
    """The code of conduct sheet: a blue head, two rows of ringed pictures, lines of text too small to read [PHOTO] car 1802."""
    card, blue = Sign("notice", WHITE), rgb(74, 150, 200)
    card.block(0, card.w, card.h - 36, card.h, blue)
    card.line("Public", 28, card.h - 15, 8, WHITE, True)
    card.line("Notice", 28, card.h - 30, 8, WHITE, True)
    card.block(0, card.w, 0, 8, blue)
    card.line("Code of Conduct", card.w / 2, 133, 5.5, INK, True, 0.5)
    for k in range(8):
        x, z = 14 + 21.5 * (k % 4), 117 - 22 * (k // 4)
        card.disc(x, z, 9, RED)
        card.disc(x, z, 7, WHITE)
        card.block(x - 1.5, x + 1.5, z - 4, z + 4, INK)
    for z in range(14, 78, 5):
        card.block(10, card.w - 12 - (z * 7) % 23, z, z + 1.6, rgb(150, 152, 156))
    return card


def round_sign() -> Sign:
    """The red disc with an arrow that points to the fire extinguisher, on the left end door [PHOTO] car 1802."""
    card = Sign("round", rgb(70, 74, 78))
    card.disc(60, 76, 58, RED)
    card.fill(polygon([(28, 34), (92, 34), (60, 2)]), RED)
    card.line("FIRE", 60, 92, 13, WHITE, True, 0.5)
    card.line("EXTINGUISHER", 60, 68, 8.5, WHITE, True, 0.5)
    return card


def rule(name: str, words: tuple[str, str], draw) -> Sign:
    card = Sign(name, WHITE)
    draw(card, card.w / 2, card.h - 56, 40)
    ringed(card, card.w / 2, card.h - 56, 40)
    for k, line in enumerate(words):
        card.line(line, card.w / 2, 40 - 20 * k, 10, RED if k == 0 else INK, True, 0.5)
    return card


def police() -> Sign:
    """Whom to call; the words are on commons_110847682. The real card carries the BART Police badge and number: the game leaves
    the badge out and has a made-up number from the 555-01xx range."""
    card = Sign("rule_police", WHITE)
    for words, size, z in (("For security", 11, 134), ("matters, call", 11, 110), ("BART Police", 11, 86), ("510-555-0100", 10.5, 52)):
        card.line(words, 55, z, size, INK, size < 11, 0.5)
    return card


def upright(name: str, words: str, foot: str) -> Sign:
    """Letters one under the other, red on cream, with an arrow at the foot."""
    card = Sign(name, CREAM)
    step = (card.h - 40) / len(words)
    for k, letter in enumerate(words):
        if letter != " ":
            card.line(letter, card.w / 2, card.h - 8 - step * (k + 0.85), step * 0.68, WARN_RED, True, 0.5)
    x, d = card.w / 2, 1 if foot == "down" else -1
    if foot == "down":
        card.fill(polygon([(x - 12, 20), (x + 12, 20), (x, 5)]), WARN_RED)
        card.block(x - 4, x + 4, 18, 34, WARN_RED)
    else:
        card.fill(polygon([(x + 10, 6), (x + 10, 32), (x - 12, 19)]), WARN_RED)
    return card


def plate(name: str, rows: tuple, ground=WHITE, ink=INK) -> Sign:
    """A small printed plate: (words, size) for each line."""
    card = Sign(name, ground)
    card.fill(outline(2, card.w - 2, 2, card.h - 2, 2), ink * 0.6 + ground * 0.4)
    gap = card.h / (len(rows) + 0.6)
    for k, (words, size) in enumerate(rows):
        card.line(words, card.w / 2, card.h - gap * (k + 0.8) - size / 2, size, ink, True, 0.5)
    return card


def posters() -> dict:
    """The three advert posters, drawn beforehand by pipeline/car_ads.py, as Blender has no Pillow."""
    out = {}
    for name, art in zip(("poster_a", "poster_b", "poster_c"), np.load(WORK / "tex" / "legacy_posters.npy")):
        out[name] = Sign(name, WHITE)
        assert art.shape == out[name].img.shape, f"{name}: run pipeline/car_ads.py draw"
        out[name].img[:] = art
    return out


def signs_image():
    cards = {
        "map": system_map(), "emergency": fitted("emergency", evacuation_poster()), "door_hold": fitted("door_hold", door_card("door_hold", "hold doors", holding)), "priority": priority(), "law": law(), "space": space(), "bike": bike(), "notice": notice(), "round": round_sign(),
        "rule_smoke": rule("rule_smoke", ("NO", "SMOKING"), cigarette), "rule_food": rule("rule_food", ("NO EATING", "OR DRINKING"), food),
        "rule_police": police(), "extinguisher": upright("extinguisher", "FIRE EXTINGUISHER", "down"), "call": upright("call", "OPERATOR CALL", "side"),
        "camera": plate("camera", (("WARNING", 13), ("Cameras record", 7), ("this car", 7)), WHITE, RED), "block_door": plate("block_door", (("PLEASE DO NOT BLOCK DOOR", 11),)),
        "between": plate("between", (("DO NOT", 11), ("STAND", 11), ("BETWEEN", 11), ("CARS", 11)), RED, WHITE),
        "release": plate("release", (("EMERGENCY", 13), ("DOOR RELEASE", 13)), WHITE, RED),
        **posters(),
    }
    w, h = SIGN_SHEET
    sheet = np.ones((h, w, 3)) * 0.7
    for name, card in cards.items():
        x0, y0, x1, y1 = SIGN_BOXES[name]
        sheet[y0:y1, x0:x1] = np.clip(card.img, 0, 1)
    return write_image(sheet, WORK / "tex" / "legacy_signs.jpg", quality=85)
