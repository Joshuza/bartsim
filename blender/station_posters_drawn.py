"""Advert posters for the station walls and cases, laid out like the real ones and drawn here, so no photo pixels ship.

The 2025 Cab Cam shows BART's adverts only blurred, so these follow what Bay Area transit adverts are like: a few large
words in a heavy sans, one picture, a brand's mark, a QR code and small print. Web addresses are left out: some of the made-up
ones belonged to real owners. The brands, words and pictures are all invented (station_poster_scenes.py draws the pictures). Each poster is laid out for the slot it fills,
upright, wide or square, so nothing is padded or stretched. Three layouts:
  type    a plain ground, the headline large, a product or picture below it (or beside it when wide), a footer
  photo   a picture to the edges, the headline in white over a dark fade, a white footer band with the mark
  poster  a picture to the edges, a title and a block of small lines, as film, festival and exhibition posters have

  python3 blender/station_posters_drawn.py [out.jpg]      draws every poster upright and wide (and checks itself)
"""
from __future__ import annotations

import random
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, str(Path(__file__).resolve().parent))
import station_poster_scenes as S  # noqa: E402

DIDOT = "/System/Library/Fonts/Supplemental/Didot.ttc"  # faces: 0 regular, 2 bold
CONDENSED = "/System/Library/Fonts/Avenir Next Condensed.ttc"  # faces: 0 bold, 5 medium, 8 heavy
WHITE, NEAR_BLACK = (255, 255, 255), (22, 22, 26)
MOST_PX = 2400  # the longest side a poster is drawn at before it is scaled into its slot

# brand, mark, layout, scene and its colours, ground, ink, accent, headline, line under it, line by the mark (no web address), small print
ADS = (
    dict(brand="Ledgerwick", mark="bars", layout="type", scene="ui_card", pal=((92, 64, 200), (226, 220, 246), (24, 22, 40)), ground=(244, 241, 234), ink=(24, 22, 40), accent=(92, 64, 200),
         head="Close the books before lunch.", sub="Accounting software for growing teams.", url="Set up in an afternoon.", fine="Free for 30 days. No card needed."),
    dict(brand="Fernhollow Credit Union", mark="leaf", layout="photo", scene="hills", pal=((70, 96, 150), (240, 172, 124), (56, 68, 60)), ground=WHITE, ink=(30, 66, 52), accent=(30, 110, 80),
         head="Your first home can be in the East Bay.", sub="Home loans with 3% down. Talk to a loan officer near you.", url="Visit any branch.", fine="Equal housing lender. Loans subject to approval."),
    dict(brand="Corvana Health", mark="ring", layout="type", scene="care", pal=((24, 128, 132), (250, 190, 70), (232, 96, 80)), ground=(232, 244, 242), ink=(14, 58, 62), accent=(24, 128, 132),
         head="See a doctor today.", sub="Video visits with a doctor, most within the hour.", url="Open every day of the year.", fine="Most health plans accepted."),
    dict(brand="ORBELLE", mark="dot", layout="poster", scene="fog_bridge", pal=((26, 34, 58), (196, 204, 214), (255, 214, 140)), ground=NEAR_BLACK, ink=WHITE, accent=(255, 214, 140),
         head="THE LAST FERRY", sub="Every crossing keeps a secret.", url="A NEW SERIES · FRIDAY",
         fine="AN ORBELLE ORIGINAL SERIES  CREATED BY NINA AUBREY CASTELLANOS  MUSIC BY TOMAS REIHL  EDITED BY JUNE OKAFOR WHITLEY  PRODUCED BY HARLAN VOSS  DIRECTED BY ADELINE MARCH"),
    dict(brand="MARIGROVE MUSEUM OF ART", mark="none", layout="poster", scene="painting", pal=((24, 64, 110), (70, 130, 160), (232, 210, 170)), ground=(240, 236, 226), ink=WHITE, accent=(232, 210, 170),
         head="Tide Lines", sub="Paintings of the California coast, 1890 to 1940", url="Through March 8", fine="Closed on Mondays."),
    dict(brand="Linnet Valley College", mark="diamond", layout="photo", scene="campus", pal=((84, 132, 196), (214, 196, 170), (70, 120, 70)), ground=WHITE, ink=(20, 50, 96), accent=(204, 60, 40),
         head="Spring classes start January 26.", sub="Register online. Classes in Oakland and on the web.", url="Day and evening classes.", fine="Financial aid is open to all students."),
    dict(brand="Fogwright", mark="drop", layout="type", scene="can", pal=((34, 44, 58), (226, 178, 118), (34, 44, 58)), ground=(214, 226, 230), ink=(26, 34, 46), accent=(176, 110, 60),
         head="Cold brew for the ride home.", sub="In the fridge at corner stores near you.", url="Roasted in Oakland.", fine="", label="COLD BREW"),
    dict(brand="Wrenline Mobile", mark="wave", layout="type", scene="phone", pal=((120, 80, 220), (40, 180, 200), (18, 18, 22)), ground=(244, 94, 68), ink=WHITE, accent=WHITE,
         head="Unlimited data for $25 a month.", sub="Keep your phone and your number.", url="Ask at any Wrenline store.", fine="Taxes and fees extra. Speeds may slow after 50 GB in a month."),
    dict(brand="Kalea Air", mark="plane", layout="photo", scene="ocean_palm", pal=((40, 60, 120), (244, 150, 110), (30, 60, 100)), ground=WHITE, ink=(16, 40, 80), accent=(230, 110, 80),
         head="Oakland to Honolulu from $149.", sub="One way fares. Book by January 31.", url="Nonstop every day.", fine="Seats are limited. Bags extra."),
    dict(brand="Quarry Point 10K", mark="sun", layout="photo", scene="hills", pal=((120, 170, 220), (250, 220, 170), (80, 110, 90)), ground=WHITE, ink=(20, 40, 60), accent=(236, 120, 40),
         head="Run the shoreline on April 12.", sub="10K and 5K. Every finisher gets a medal.", url="Starts at 8 in the morning.", fine="Sign up by March 31 for a shirt."),
    dict(brand="The Alderay", mark="diamond", layout="photo", scene="apartments", pal=((60, 80, 130), (214, 206, 196), (255, 200, 120)), ground=WHITE, ink=(30, 30, 36), accent=(196, 140, 60),
         head="Studios from $2,450 a month.", sub="Now leasing near the station. Tours every day.", url="One and two bedrooms too.", fine="Prices change daily. See the leasing office."),
    dict(brand="Steadlane Insurance", mark="ring", layout="type", scene="car", pal=((190, 220, 240), (232, 72, 60), (90, 94, 100)), ground=WHITE, ink=(18, 34, 64), accent=(232, 72, 60),
         head="A car insurance quote in five minutes.", sub="Drivers who switched saved $412 a year on average.", url="Ask us for a quote.", fine="Average from customer surveys in 2026. Savings vary."),
    dict(brand="LOW TIDE", mark="none", layout="poster", scene="sunburst", pal=((240, 120, 90), (255, 214, 120), (40, 60, 110)), ground=(40, 60, 110), ink=WHITE, accent=(255, 214, 120),
         head="LOW TIDE", sub="MUSIC FESTIVAL", url="AUGUST 22 & 23 · ON THE WATERFRONT",
         fine="THE FOGHORNS • MARIGOLD STATIC • JUNIPER WAY • DEEP CANYON CHOIR • SALT & CEDAR • THE NIGHT BUSES • LUNA PARADE • OKAY HARBOR"),
    dict(brand="Thimbleworks", mark="bars", layout="type", scene="code", pal=((28, 30, 40), (120, 200, 160), (240, 150, 90)), ground=(20, 22, 30), ink=WHITE, accent=(120, 200, 160),
         head="We're hiring engineers who like trains.", sub="Work from home or our Oakland office.", url="Interns welcome.", fine=""),
    dict(brand="Alder County Health", mark="ring", layout="type", scene="bandage", pal=((60, 140, 200), (240, 196, 160), (0, 0, 0)), ground=(236, 244, 250), ink=(16, 52, 92), accent=(60, 140, 200),
         head="Get your flu shot this week.", sub="Free at most pharmacies with your insurance card.", url="No appointment needed.", fine=""),
    dict(brand="Habla Hoy", mark="dot", layout="type", scene="bubbles", pal=((255, 200, 60), (60, 90, 220), (40, 40, 50)), ground=(255, 200, 60), ink=(30, 30, 40), accent=(60, 90, 220),
         head="Learn Spanish on the way to work.", sub="Ten minutes a day. Your first month is free.", url="Lessons for every level.", fine="Then $7.99 a month. Cancel any time."),
)
INSET = {"care", "bandage", "bubbles", "car", "code"}  # pictures with their own ground, set in with rounded corners


# ---- the parts every advert shares
def wrapped(d: ImageDraw.ImageDraw, text: str, f, width: float) -> list[str]:
    lines, line = [], ""
    for word in text.split():
        trial = f"{line} {word}".strip()
        if line and d.textlength(trial, font=f) > width:
            lines.append(line)
            line = word
        else:
            line = trial
    return [*lines, line]


def block(d: ImageDraw.ImageDraw, text: str, path: str, index: int, box, size: float, fill, align: str = "left", lead: float = 1.08) -> float:
    """text wrapped into box at the largest size up to size that fits, from its top; returns the y under it."""
    x0, y0, x1, y1 = box
    while True:
        f = S.font(path, index, size)
        lines = wrapped(d, text, f, x1 - x0)
        if (f.size * lead * len(lines) <= y1 - y0 and all(d.textlength(t, font=f) <= x1 - x0 for t in lines)) or size < 8:
            break
        size *= 0.93
    y = y0
    for t in lines:
        x = {"left": x0, "centre": (x0 + x1 - d.textlength(t, font=f)) / 2, "right": x1 - d.textlength(t, font=f)}[align]
        d.text((x, y), t, fill=fill, font=f)
        y += f.size * lead
    return y


def mark(d: ImageDraw.ImageDraw, kind: str, x: float, y: float, s: float, rgb, back) -> None:
    """A brand's small sign, s high, its top left corner at (x, y)."""
    if kind == "bars":
        for k, h in enumerate((0.45, 0.75, 1.0)):
            d.rounded_rectangle((x + k * s * 0.34, y + s * (1 - h), x + k * s * 0.34 + s * 0.24, y + s), radius=s * 0.06, fill=rgb)
    elif kind == "leaf":
        d.ellipse((x, y + s * 0.1, x + s, y + s * 0.9), fill=rgb)
        d.line((x + s * 0.15, y + s * 0.85, x + s * 0.85, y + s * 0.15), fill=back, width=max(1, int(s * 0.08)))
    elif kind == "ring":
        d.ellipse((x, y, x + s, y + s), fill=rgb)
        d.ellipse((x + s * 0.25, y + s * 0.25, x + s * 0.75, y + s * 0.75), fill=back)
    elif kind == "diamond":
        d.polygon([(x + s / 2, y), (x + s, y + s / 2), (x + s / 2, y + s), (x, y + s / 2)], fill=rgb)
    elif kind == "drop":
        d.ellipse((x + s * 0.1, y + s * 0.3, x + s * 0.9, y + s), fill=rgb)
        d.polygon([(x + s / 2, y), (x + s * 0.12, y + s * 0.6), (x + s * 0.88, y + s * 0.6)], fill=rgb)
    elif kind == "wave":
        for k in range(3):
            d.arc((x - s * 0.3 + k * s * 0.32, y + s * 0.2, x + s * 0.3 + k * s * 0.32, y + s * 0.8), 200, 340, fill=rgb, width=max(2, int(s * 0.16)))
    elif kind == "plane":
        d.ellipse((x, y, x + s, y + s), fill=rgb)
        d.polygon([(x + s * 0.2, y + s * 0.55), (x + s * 0.85, y + s * 0.25), (x + s * 0.55, y + s * 0.75)], fill=back)
    elif kind == "sun":
        d.ellipse((x + s * 0.2, y + s * 0.2, x + s * 0.8, y + s * 0.8), fill=rgb)
        d.rectangle((x, y + s * 0.62, x + s, y + s * 0.72), fill=back)
    elif kind == "dot":
        d.ellipse((x + s * 0.15, y + s * 0.15, x + s * 0.85, y + s * 0.85), fill=rgb)


def logo(d: ImageDraw.ImageDraw, ad: dict, x: float, y: float, h: float, rgb, back, width: float) -> None:
    """The brand's mark and name, h high, from (x, y), no wider than width."""
    if ad["mark"] != "none":
        mark(d, ad["mark"], x, y, h, rgb, back)
        x, width = x + h * 1.3, width - h * 1.3
    d.text((x, y + h / 2), ad["brand"], fill=rgb, font=S.fitted(d, ad["brand"], S.AVENIR, 0, h * 0.82, width), anchor="lm")


def qr(d: ImageDraw.ImageDraw, x: float, y: float, s: float, seed: int) -> None:
    """A QR code's look, s wide: three corner squares and a random field. It holds no address."""
    rng, n = random.Random(seed), 25
    cell = s / (n + 2)
    d.rectangle((x, y, x + s, y + s), fill=WHITE)
    for i in range(n):
        for j in range(n):
            a, b = min(i, n - 1 - i), min(j, n - 1 - j)
            if a < 8 and b < 8 and not (i > n // 2 and j > n // 2):
                on = a < 7 and b < 7 and max(abs(a - 3), abs(b - 3)) in (0, 1, 3)
            else:
                on = rng.random() < 0.5
            if on:
                d.rectangle((x + cell * (i + 1), y + cell * (j + 1), x + cell * (i + 2) - 0.5, y + cell * (j + 2) - 0.5), fill=NEAR_BLACK)


def printed(img: Image.Image, seed: int) -> Image.Image:
    """The faint grain of a printed sheet, so large flat colours are not perfectly even."""
    noise = np.random.default_rng(seed).normal(0, 2.4, (img.height, img.width, 1))
    return Image.fromarray((np.asarray(img, float) + noise).clip(0, 255).astype(np.uint8))


def footer(d, ad, x0: float, y0: float, x1: float, y1: float, ink, back, seed: int) -> None:
    """The mark and one line on the left, small print under them, a QR code on the right."""
    h = y1 - y0
    room = (x1 - x0) - h * 1.15
    logo(d, ad, x0, y0 + h * 0.06, h * 0.34, ink, back, room)
    d.text((x0, y0 + h * 0.52), ad["url"], fill=ink, font=S.fitted(d, ad["url"], S.SANS, 10, h * 0.18, room))
    if ad["fine"]:
        d.text((x0, y0 + h * 0.8), ad["fine"], fill=S.mix(ink, back, 0.35), font=S.fitted(d, ad["fine"], S.SANS, 0, h * 0.12, room))
    qr(d, x1 - h * 0.95, y0 + h * 0.02, h * 0.95, seed)


# ---- the three layouts
def type_layout(img, ad, W: int, H: int, rng) -> None:
    m, wide = min(W, H) * 0.07, W > H * 1.15
    foot = H * 0.2 if wide else max(H * 0.13, W * 0.17)
    if wide:
        text, pic = (m, m, W * 0.5, H - foot - m), (int(W * 0.53), int(m * 0.6), int(W - m * 0.6), int(H - foot - m * 0.4))
    else:
        text, pic = (m, m * 1.1, W - m, H * 0.42), (int(m * 0.6), int(H * 0.45), int(W - m * 0.6), int(H - foot - m * 0.4))
    picture(img, ad, pic, rng, inset=ad["scene"] in INSET)
    d = ImageDraw.Draw(img)
    y = block(d, ad["head"], S.AVENIR, 0, (text[0], text[1], text[2], text[3] - (text[3] - text[1]) * 0.24), min(W, H) * 0.16, ad["ink"], lead=1.04)
    block(d, ad["sub"], S.AVENIR, 5, (text[0], y + m * 0.25, text[2], text[3]), min(W, H) * 0.055, S.mix(ad["ink"], ad["ground"], 0.15))
    d.line((m, H - foot, W - m, H - foot), fill=S.mix(ad["ink"], ad["ground"], 0.75), width=max(1, int(H / 500)))
    footer(d, ad, m, H - foot + m * 0.35, W - m, H - m * 0.45, ad["ink"], ad["ground"], rng.randint(0, 9999))


def photo_layout(img, ad, W: int, H: int, rng) -> None:
    m, wide = min(W, H) * 0.07, W > H * 1.15
    foot = H * 0.2 if wide else max(H * 0.14, W * 0.17)
    picture(img, ad, (0, 0, W, int(H - foot)), rng)
    fade = 0.72 * np.linspace(1, 0, int((H - foot) * 0.62)) ** 1.1
    px = np.asarray(img, float)
    px[: len(fade)] *= (1 - fade)[:, None, None]
    img.paste(Image.fromarray(px.clip(0, 255).astype(np.uint8)))
    d = ImageDraw.Draw(img)
    right = W * (0.62 if wide else 1) - m
    y = block(d, ad["head"], S.AVENIR, 0, (m, m, right, (H - foot) * 0.36), min(W, H) * 0.13, WHITE, lead=1.04)
    block(d, ad["sub"], S.AVENIR, 5, (m, y + m * 0.2, right, (H - foot) * 0.5), min(W, H) * 0.05, (238, 238, 236))
    d.rectangle((0, H - foot, W, H), fill=ad["ground"])
    d.rectangle((0, H - foot, W, H - foot + max(2, H * 0.008)), fill=ad["accent"])
    footer(d, ad, m, H - foot + m * 0.35, W - m, H - m * 0.4, ad["ink"], ad["ground"], rng.randint(0, 9999))


def poster_layout(img, ad, W: int, H: int, rng) -> None:
    m, side = min(W, H) * 0.07, min(W, H)
    picture(img, ad, (0, 0, W, H), rng)
    d = ImageDraw.Draw(img)
    if ad["scene"] == "sunburst":  # festival: the title over the sun, the line-up below
        y = block(d, ad["head"], S.FUTURA, 4, (m, m, W - m, H * 0.3), side * 0.24, ad["ink"], "centre", 0.95)
        block(d, ad["sub"], S.FUTURA, 2, (m, y + m * 0.35, W - m, y + m * 0.35 + H * 0.07), side * 0.06, ad["accent"], "centre")
        block(d, ad["fine"], CONDENSED, 0, (m * 1.5, H * 0.74, W - m * 1.5, H * 0.92), side * 0.055, WHITE, "centre", 1.2)
        block(d, ad["url"], S.FUTURA, 2, (m, H * 0.93, W - m, H - m * 0.3), side * 0.04, ad["accent"], "centre")
    elif ad["scene"] == "painting":  # exhibition: the painting above, its name and dates on a pale band at the foot
        band = H * 0.32
        d.rectangle((0, H - band, W, H), fill=ad["ground"])
        y = block(d, ad["head"], DIDOT, 0, (m, H - band + m * 0.5, W - m, H - band * 0.5), side * 0.16, NEAR_BLACK, lead=1.0)
        y = block(d, ad["sub"], S.SANS, 0, (m, y + m * 0.1, W - m, y + band * 0.2), side * 0.045, (60, 60, 64))
        block(d, ad["url"], S.SANS, 1, (m, y + m * 0.1, W - m, y + band * 0.13), side * 0.045, NEAR_BLACK)
        d.text((m, H - m * 0.7), ad["brand"], fill=NEAR_BLACK, font=S.fitted(d, ad["brand"], S.SANS, 1, side * 0.035, W * 0.6), anchor="lm")
        d.text((W - m, H - m * 0.7), ad["fine"], fill=(60, 60, 64), font=S.font(S.SANS, 0, side * 0.03), anchor="rm")
    else:  # a series: the tagline high, the title in the lower third, the billing block and the service at the foot
        block(d, ad["sub"].upper(), S.FUTURA, 0, (m, m, W - m, H * 0.1), side * 0.04, (220, 222, 226), "centre")
        y = block(d, ad["head"], S.FUTURA, 4, (m, H * 0.58, W - m, H * 0.76), side * 0.16, ad["ink"], "centre", 0.95)
        block(d, ad["url"], S.FUTURA, 2, (m, y + m * 0.2, W - m, y + H * 0.06), side * 0.05, ad["accent"], "centre")
        block(d, ad["fine"], CONDENSED, 5, (m, H * 0.86, W - m, H * 0.94), side * 0.024, (190, 194, 200), "centre", 1.15)
        d.text((W / 2, H - m * 0.5), ad["brand"], fill=WHITE, font=S.font(S.FUTURA, 2, side * 0.035), anchor="mm")


def picture(img, ad, box, rng, inset: bool = False) -> None:
    """The advert's picture in box; an inset one gets rounded corners and keeps a margin of the ground."""
    draw_scene = S.SCENES[ad["scene"]]
    extra = {"label": ad["label"]} if "label" in ad else {}
    if not inset:
        draw_scene(img, box, ad["pal"], rng, **extra)
        return
    x0, y0, x1, y1 = box
    part = Image.new("RGB", (x1 - x0, y1 - y0), ad["ground"])
    draw_scene(part, (0, 0, x1 - x0, y1 - y0), ad["pal"], rng, **extra)
    mask = Image.new("L", part.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, part.width - 1, part.height - 1), radius=min(part.size) * 0.06, fill=255)
    img.paste(part, (x0, y0), mask)


LAYOUTS = {"type": type_layout, "photo": photo_layout, "poster": poster_layout}


def draw(i: int, w: int, h: int) -> Image.Image:
    """Advert i of the set (cycling), drawn large for a w x h slot."""
    ad = ADS[i % len(ADS)]
    k = min(MOST_PX / max(w, h), max(2.0, 900 / min(w, h)))
    W, H = int(w * k), int(h * k)
    img = Image.new("RGB", (W, H), ad["ground"])
    LAYOUTS[ad["layout"]](img, ad, W, H, random.Random(f"{ad['brand']}{i}"))
    return printed(img, i)


def poster(i: int, w: int, h: int) -> np.ndarray:
    """Advert i of the set (cycling) at w x h pixels, sRGB 0 to 1."""
    img = draw(i, w, h).resize((w, h), Image.LANCZOS).filter(ImageFilter.UnsharpMask(1, 40, 2))
    return np.asarray(img, np.float32) / 255


def row(first: int, count: int, w: int, h: int, gap: int = 6) -> np.ndarray:
    """count adverts side by side in w x h pixels, starting with advert `first`, a dark gap between them."""
    out = np.full((h, w, 3), 0.03, np.float32)
    each = (w - gap * (count - 1)) // count
    for k in range(count):
        out[:, k * (each + gap):k * (each + gap) + each] = poster(first + k, each, h)
    return out


if __name__ == "__main__":
    assert poster(3, 300, 200).shape == (200, 300, 3) and row(0, 2, 680, 256).shape == (256, 680, 3)
    assert not np.allclose(poster(0, 64, 64), poster(1, 64, 64)), "neighbours in a case must differ"
    assert len({a["brand"] for a in ADS}) == len(ADS), "every advert has its own brand"
    if len(sys.argv) > 1:
        half = len(ADS) // 2
        tall = np.hstack([poster(i, 300, 400) for i in range(len(ADS))])
        wide = np.hstack([poster(i, 300, 220) for i in range(len(ADS))])
        sheet = np.vstack([tall[:, : half * 300], tall[:, half * 300:], wide[:, : half * 300], wide[:, half * 300:]])
        Image.fromarray((sheet * 255).astype(np.uint8)).save(sys.argv[1], quality=90)
    print("station_posters_drawn self-check passed")
