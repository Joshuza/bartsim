"""Letters for station signs, set at their true size.

station_modelling.text() takes a height that no letter really has: its capitals come out at 0.70 to 0.95 of it,
depending on the font. Here the height is the height of a capital in metres, which is what a photo shows and what
BART's sign standards give, and the fonts are cuts of one weight (pipeline/sign_fonts.py).
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import station_kit as K  # noqa: E402

FONTS = Path(__file__).resolve().parent.parent / "data" / "fonts"
PLATE_FONT = FONTS / "OpenSans-w630-100.ttf"  # for Frutiger, today's signs
SLIM_FONT = FONTS / "OpenSans-w630-93.ttf"  # the same a little narrower, where the photo shows more air between the letters
NARROW_FONT = FONTS / "OpenSans-w700-87.ttf"  # for Frutiger Condensed, on boards too short for their name
BOLD_FONT = FONTS / "OpenSans-w700-100.ttf"  # white on black, where the real letters are a little bolder
OLD_FONT = FONTS / "Arimo-w700.ttf"  # for Helvetica, the signs from before
_capital: dict[str, float] = {}


def capital(font: Path) -> float:
    """How high a capital of this font stands when Blender's text size is 1."""
    import bpy
    key = str(font)
    if key not in _capital:
        curve = bpy.data.curves.new("capital", "FONT")
        curve.body, curve.size = "H", 1.0
        curve.font = bpy.data.fonts.load(key, check_existing=True)
        obj = bpy.data.objects.new("capital", curve)
        bpy.context.scene.collection.objects.link(obj)
        bpy.context.view_layer.update()
        _capital[key] = obj.dimensions.y
        bpy.data.objects.remove(obj)
        bpy.data.curves.remove(curve)
    return _capital[key]


def line(st: K.Station, name: str, words: str, cap: float, at: tuple[float, float, float], facing: int, mat, *,
         font: Path = PLATE_FONT, long: float | None = None, across: bool = False, word_gap: float = 1.0):
    """One line of crisp letters on an upright face. cap: a capital's height; at: (s, l, u) of the line's middle on its
    baseline; facing: +1 or -1, the l direction it looks, or the s direction for a face across the track (across=True);
    long: its length, reached by moving the letters apart or together; word_gap: the space between words, in the font's own."""
    import bpy
    s, l, u = at
    text = K.text(st, name, words, 0.72 * cap / capital(font), mat, font=font, crisp=True)
    text.location, text.rotation_euler = (st.x(s), l, u), (math.pi / 2, 0.0, facing * math.pi / 2 if across else math.pi if facing > 0 else 0.0)
    text.data.space_word = word_gap
    if long is not None:
        for _ in range(3):  # the length follows the spacing in a straight line, up to the first and last letters' edges
            bpy.context.view_layer.update()
            wide = text.dimensions.x
            text.data.space_character += (long - wide) / (wide - cap * 0.6) * text.data.space_character
        bpy.context.view_layer.update()
        assert abs(text.dimensions.x - long) < 0.02 * long, (words, text.dimensions.x, long)
    return text


def screws(st: K.Station, name: str, places: list[tuple[float, float]], l: float, facing: int, radius: float, mat):
    """Round screw heads on an upright face: places are their (s, u)."""
    import bmesh
    bm = bmesh.new()
    for s, u in places:
        ring = [bm.verts.new((st.x(s) + radius * math.cos(math.tau * k / 8), l, u + radius * math.sin(math.tau * k / 8))) for k in range(8)]
        bm.faces.new(ring if facing < 0 else ring[::-1])
    return K.mesh_object(st, name, bm, [mat], True)
