"""[DRAWN] BART's Title VI notice, which it posts in every station: the pictures on Powell's bank-end notices,
market_street_climbs.notice_print). Typeset after two of BART's own sheets, the English FTA notice
(bart.gov/sites/default/files/docs/ENGLISH FTA Title VI Notice 22.pdf) and the Spanish legal-size poster
(bart.gov/sites/default/files/docs/Title_VI_Poster_Legal_Size_12-29-09_SPANISH.pdf): their wording and their layout (a blue
heading with the title in white, three paragraphs, the address block, "Title VI is the Law"), in Arial, with no BART artwork
copied; the web address and the e-mail address are left out and the phone numbers are made up, 555-01xx. Each is drawn at the sheet's own shape (0.47 by 0.67 m) at 2 px a millimetre.

Plain Python 3 with Pillow:  python3 blender/bart_notices.py OUT_DIR   (powell_textures.py calls write() with its TEX)"""
from __future__ import annotations

import sys
from pathlib import Path

W, H = 940, 1340
FONTS = Path("/System/Library/Fonts/Supplemental")
BLUE, INK, WHITE = (0, 98, 172), (20, 20, 22), (250, 250, 247)  # the heading's blue read off the English sheet
MARGIN = 48
NAMES = {"en": "notice_title6_en.jpg", "es": "notice_title6_es.jpg"}

ADDRESS = ["San Francisco Bay Area Rapid Transit District (BART)", "ATTN: Office of Civil Rights", "2150 Webster Street, Suite #0414",
           "Oakland, CA 94612", "(510) 555-0110 \u2022 Fax (510) 555-0111"]
NOTICES = {
    "en": {
        "title": ["Your Rights under", "Title VI", "of the Civil Rights Act of 1964"],
        "paras": [
            "Title VI of the Civil Rights Act of 1964 requires that no person in the United States on the ground of race, color or "
            "national origin be excluded from, be denied the benefits of, or be subjected to discrimination under any program or "
            "activity receiving federal financial assistance. Presidential Executive Order 12898 addresses environmental justice in "
            "minority and low-income populations. Presidential Executive Order 13166 addresses services to those individuals with "
            "limited English proficiency.",
            "Any person who believes that they have been excluded from or denied the benefits of the San Francisco Bay Area Rapid "
            "Transit District (BART)'s service or programs, or been subjected to discrimination on the basis of race, color or "
            "national origin may file a written complaint with the BART's Office of Civil Rights. Federal and State law requires "
            "complaints be filed within one-hundred eighty (180) calendar days of the last alleged incident.",
            "To request additional information on BART's non-discrimination obligations or to file a Title VI Complaint, please "
            "submit your request to:"],
        "address": ADDRESS + ["Complaint Forms can also be obtained", "from any Station Agent."],
        "law": "Title VI is the Law",
        "foot": "FEDERAL TRANSIT ADMINISTRATION",
    },
    "es": {
        "title": ["Sus derechos seg\u00fan el T\u00edtulo VI", "de la Ley de Derechos Civiles", "de 1964"],
        "paras": [
            "El T\u00edtulo VI de la Ley de Derechos Civiles de 1964 establece que ninguna persona de los Estados Unidos ser\u00e1 "
            "excluida de participar en cualquier programa o actividad que reciba asistencia financiera federal, ni se le negar\u00e1 "
            "los beneficios de dichos programas o actividades, ni ser\u00e1 discriminado en ellos, por causa de su raza, color o "
            "nacionalidad. El decreto presidencial 12898 aborda la justicia del medio ambiente en las poblaciones de minor\u00edas y "
            "de bajos ingresos. El decreto presidencial 13166 aborda el tema de los servicios para aquellas personas que tienen "
            "conocimientos limitados del idioma ingl\u00e9s.",
            "Toda persona que crea haber sido excluida, que se le negaron los beneficios, o que fue discriminada puede presentar "
            "una queja por escrito a la Oficina de Derechos Civiles del Distrito de Tr\u00e1nsito R\u00e1pido del \u00c1rea de la Bah\u00eda "
            "de San Francisco. La legislaci\u00f3n federal y estatal exige que las quejas sean presentadas dentro de los ciento "
            "ochenta (180) d\u00edas calendario del \u00faltimo supuesto incidente.",
            "Para obtener informaci\u00f3n adicional sobre las obligaciones de no discriminaci\u00f3n de BART o para presentar una "
            "queja de T\u00edtulo VI, por favor comun\u00edquese con:"],
        "address": ADDRESS + ["Los formularios de queja tambi\u00e9n est\u00e1n disponibles", "con el agente de la estaci\u00f3n."],
        "law": "El T\u00edtulo VI es la ley",
        "boxed": True,  # the Spanish poster sets this line in a ruled box
    },
}


def font(bold: bool, size: int):
    from PIL import ImageFont
    return ImageFont.truetype(str(FONTS / ("Arial Bold.ttf" if bold else "Arial.ttf")), size)


def justified(d, text: str, f, top: float, left: float, right: float, gap: float) -> float:
    """A paragraph set full width, its last line flush left. Returns the y under it."""
    lines, line = [], []
    for word in text.split():
        if line and d.textlength(" ".join(line + [word]), font=f) > right - left:
            lines.append(line)
            line = []
        line.append(word)
    lines.append(line)
    for k, line in enumerate(lines):
        if k == len(lines) - 1 or len(line) == 1:
            d.text((left, top), " ".join(line), font=f, fill=INK)
        else:
            spare = (right - left - sum(d.textlength(w, font=f) for w in line)) / (len(line) - 1)
            x = left
            for word in line:
                d.text((x, top), word, font=f, fill=INK)
                x += d.textlength(word, font=f) + spare
        top += gap
    return top


def centred(d, text: str, f, y: float, fill=INK, spacing: float = 0.0) -> None:
    width = sum(d.textlength(c, font=f) for c in text) + spacing * (len(text) - 1)
    x = (W - width) / 2
    for c in text:
        d.text((x, y), c, font=f, fill=fill)
        x += d.textlength(c, font=f) + spacing


def draw(n: dict):
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (W, H), WHITE)
    d = ImageDraw.Draw(im)
    rows = len(n["title"])
    d.rectangle((MARGIN, MARGIN, W - MARGIN, MARGIN + 30 + 54 * rows), fill=BLUE)
    for k, t in enumerate(n["title"]):
        centred(d, t, font(True, 44), MARGIN + 18 + 54 * k, WHITE, 1.5)
    y = MARGIN + 60 + 54 * rows
    body = font(True, 22)
    for p in n["paras"]:
        y = justified(d, p, body, y, MARGIN + 10, W - MARGIN - 10, 29) + 24
    for t in n["address"]:
        centred(d, t, body, y)
        y += 29
    y += 26
    if n.get("boxed"):
        d.rectangle((MARGIN + 30, y - 10, W - MARGIN - 30, y + 62), outline=INK, width=4)
    centred(d, n["law"], font(True, 44), y, INK, 4)
    y += 96
    centred(d, "B A R T", font(True, 40), y)
    d.rectangle((W / 2 - 92, y + 52, W / 2 + 92, y + 60), fill=BLUE)
    if n.get("foot"):
        centred(d, n["foot"], font(True, 26), H - MARGIN - 34)
    if y + 60 > H - MARGIN - 40:
        raise ValueError(f"the notice's text runs to {y + 60} px, past its sheet ({H} px)")
    return im


def write(out: Path) -> list[Path]:
    out.mkdir(parents=True, exist_ok=True)
    paths = []
    for tag, n in NOTICES.items():
        paths.append(out / NAMES[tag])
        draw(n).save(paths[-1], quality=88)
    return paths


if __name__ == "__main__":
    print(*write(Path(sys.argv[1])), sep="\n")
