"""Cut the fixed weights of Open Sans and Arimo that the station signs need out of the variable font files.

Blender loads a variable font at its default weight (Regular), so a sign that should be bold came out thin.
This writes one plain font file for each weight and width a sign asks for:

  python3 pipeline/sign_fonts.py        # writes data/fonts/OpenSans-w<weight>-<width>.ttf and Arimo-w<weight>.ttf for each of CUTS

Open Sans stands in for Frutiger, BART's typeface today. Arimo stands in for the Helvetica of the older signs. Both are
under the SIL Open Font License (data/fonts/OpenSans-OFL.txt and Arimo-OFL.txt), which allows this. Arimo[wght].ttf comes
from github.com/google/fonts, folder ofl/arimo.
"""
from pathlib import Path

FONTS = Path(__file__).resolve().parent.parent / "data" / "fonts"
VARIABLE = {"OpenSans": FONTS / "OpenSans[wdth,wght].ttf", "Arimo": FONTS / "Arimo[wght].ttf"}
CUTS = (("OpenSans", 630, 100),  # Downtown Berkeley's wall plates: strokes 0.175 of a capital's height, normal width (photos of December 2026)
        ("OpenSans", 630, 93),  # MacArthur's and Richmond's wall plates: Frutiger is narrower, and at the photo's length the wide letters touched
        ("OpenSans", 700, 87),  # names too long for their lit board: El Cerrito Del Norte
        ("OpenSans", 700, 100),  # white words on black boards
        ("Arimo", 550, None),  # NORTH BERKELEY over its platform
        ("Arimo", 700, None))  # BERKELEY over the platform's edges, and other names from before Frutiger


def path(family: str, weight: int, width: int | None) -> Path:
    return FONTS / (f"{family}-w{weight}-{width}.ttf" if width else f"{family}-w{weight}.ttf")


def main() -> None:
    from fontTools.ttLib import TTFont
    from fontTools.varLib.instancer import instantiateVariableFont
    for family, weight, width in CUTS:
        axes = {"wght": weight, "wdth": width} if width else {"wght": weight}
        font = instantiateVariableFont(TTFont(VARIABLE[family]), axes, inplace=True)
        for record in font["name"].names:  # its own name, so that Blender never mistakes one cut for another
            if record.nameID in (1, 4, 16):
                record.string = f"{family} w{weight} {width or ''}".strip()
        out = path(family, weight, width)
        font.save(out)
        print("wrote", out.name, out.stat().st_size // 1024, "KB")


if __name__ == "__main__":
    main()
