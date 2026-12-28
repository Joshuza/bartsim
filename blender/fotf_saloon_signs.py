"""The picture the saloon's surfaces are coloured from (saloon.jpg): plain colours along the top, then the floor,
the threshold, the vents and what an end door's window shows, all drawn here.

Imported by fotf_saloon.py. The map screens and the amber signs stay black: the simulator draws
their words and maps on the same places (sim/src/trainSigns.js). The printed signs and posters have a
finer picture of their own (fotf_saloon_cards.py).
"""
from __future__ import annotations

import numpy as np

from fotf_paint import Sheet, box, rgb
from fotf_parts import WORK, write_image
from fotf_saloon_cards import SYMBOLS, outlines
from fotf_saloon_parts import ATLAS, BOXES, CELL, SWATCHES

INK = rgb(30, 32, 36)
# What glows is drawn as light (fotf_saloon.py): this much of a sign's colour, so that a white one is as
# bright as the lit wall it hangs on and well under the lamps. By eye in the simulator.
SIGN_LIGHT = 0.73


def swatch(name: str) -> np.ndarray:
    return np.array(SWATCHES[name]) / 255.0


class Card(Sheet):
    """One picture, in its own pixels: x to the right, z up from its lower edge."""

    def __init__(self, name: str, ground: np.ndarray) -> None:
        x0, y0, x1, y1 = BOXES[name]
        super().__init__(0, x1 - x0, 0, y1 - y0, 1.0)
        self.img[:] = ground


def floor_card() -> Card:
    """Grey sheet flooring with a fine light fleck [PHOTO] commons_90399746."""
    card, rng = Card("floor", swatch("floor")), np.random.default_rng(7)
    card.img += rng.normal(0, 0.012, (card.h, card.w, 1))
    card.img[rng.random((card.h, card.w)) > 0.985] = swatch("floor") * 1.35
    card.img[rng.random((card.h, card.w)) > 0.990] = swatch("floor") * 0.72
    return card


def grille_card() -> Card:
    """The ceiling's air diffuser: thin dark slots along the car."""
    card = Card("grille", swatch("panel") * 0.82)
    for z in range(9, card.h - 8, 7):
        card.fill(box(6, card.w - 6, z, z + 3), INK * 1.8)
    return card


def sill_card() -> Card:
    """A third of a metre of threshold: ribs along the doorway and a joint across them. Its foot is the side toward the
    aisle [PHOTO] commons_184221171, commons_90399746."""
    card = Card("sill", swatch("threshold"))
    for z in range(6, card.h - 6, 9):
        card.fill(box(0, card.w, z, z + 4), swatch("threshold") * 0.66)
        card.fill(box(0, card.w, z + 4, z + 5.5), swatch("threshold") * 1.18)
    card.fill(box(card.w - 4, card.w, 0, card.h), swatch("threshold") * 0.45)
    return card


def vent_card() -> Card:
    """A metre of the steel kick panel at the foot of a wall, half of it pierced with small holes for the warm air
    [PHOTO] commons_149504860, commons_90399746."""
    card, rng = Card("vent", swatch("kick")), np.random.default_rng(3)
    card.img *= 1 + rng.normal(0, 0.03, (1, card.w, 1))  # upright brush marks
    for i, x in enumerate(range(24, card.w // 2, 8)):
        for z in range(14 + 4 * (i % 2), card.h - 12, 8):
            card.fill(box(x, x + 4, z, z + 4, 2), swatch("kick") * 0.4, (x - 1, x + 5, z - 1, z + 5))
    for x in (4, card.w // 2 + 8):
        card.fill(box(x, x + 2, 0, card.h), swatch("kick") * 0.6)
    return card


def wheelchair_card() -> Card:
    """The symbol on the floor of a wheelchair space: the older, plain figure [PHOTO] commons_90399746."""
    card = Card("wheelchair", swatch("floor"))
    symbol, size = SYMBOLS["wheelchair"], card.h - 20
    left = (card.w - symbol["width"] * size / 1000) / 2
    card.fill(outlines([np.array(loop).reshape(-1, 2) * size / 1000 + (left, 10) for loop in symbol["loops"]]), swatch("floor_edge"))
    return card


def atlas_image():
    """Put every picture in its place under the rows of plain colours, and write saloon.jpg."""
    img = np.zeros((ATLAS, ATLAS, 3))
    for i, colour in enumerate(SWATCHES.values()):
        r, c = divmod(i, ATLAS // CELL)
        img[r * CELL:(r + 1) * CELL, c * CELL:(c + 1) * CELL] = np.array(colour) / 255.0
    cards = {"floor": floor_card(), "grille": grille_card(), "sill": sill_card(), "vent": vent_card(),
             "wheelchair": wheelchair_card()}
    for name, card in cards.items():
        x0, y0, x1, y1 = BOXES[name]
        img[y0:y1, x0:x1] = np.clip(card.img, 0, 1) * (SIGN_LIGHT if name == "grille" else 1.0)
    return write_image(img, WORK / "tex" / "saloon.jpg", quality=93)
