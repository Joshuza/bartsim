"""Where every control and every label stands on the desk of the D car's cab, and the picture of the labels. Plain numbers:
used by fotf_d_cab_console.py inside Blender. Outside it, with the system's Python (Blender's has no Pillow), this file draws
data/train/tex/cab_labels.png and checks the layout:  python3 blender/fotf_d_cab_desk.py

Frame: x falls to the operator's right, y grows toward the operator, metres (fotf_d_cab_console.py).

[PHOTO] flickr_30323745672 (Nick Doty, CC BY 2.0, measured only) gives the right half of the desk: the plane through its known
buttons puts every other one to about 3 mm. Our display housing turns further toward the seat than the real one, so what stands
beside it is moved up to 3 cm toward the operator, all by one rule. The left half is from a front-on photo of 2018 that is not in the repository.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PICTURE = ROOT / "data" / "train" / "tex" / "cab_labels.png"
PLACES = PICTURE.with_suffix(".json")  # where each label lies in the picture, pixels
FONT = ROOT / "data" / "fonts" / "Arimo-w550.ttf"
INK = (24, 24, 26)
PX_PER_MM = 10
SHEET = (1024, 1024)
STRIP_PX_PER_MM = 4  # the breaker names are read from farther off than the desk
GAP = 0.0008  # metres of bare plate that must stay between a label and anything else

# The desk's front edge: narrow at the left, then a curve out to the wide part at the operator's right hand. [PHOTO] flickr
DESK_FRONT = [(-0.50, 0.60), (-0.62, 0.62), (-0.93, 0.62), (-0.975, 0.665), (-1.01, 0.735), (-1.09, 0.785), (-1.42, 0.80)]
PLATE_IN = 0.030  # the pale plate ends this far behind the desk's edge
HOUSING_SPLIT_X, HOUSING_FOOT_Y, SIDE_TURN = -1.04, 0.50, math.radians(15)

PX = 0.00035


def at_px(u: float, v: float) -> tuple[float, float]:
    """A point on the 2018 photo of the desk (pixels of its 3x crop) as desk (x, y)."""
    return -0.53 - u * PX, 0.494 + v * PX


# Round controls: middle and the radius of all that stands on the plate. Square ones: middle and half sizes.
ROUND = {
    "volume": (*at_px(155, 120), 0.010),
    "air_horn": (*at_px(668, 100), 0.0145),
    "reset": (*at_px(938, 90), 0.014),
    "amber": (*at_px(1070, 88), 0.014),
    "emergency": (*at_px(1128, 168), 0.0195),
    "unlatched": (-0.956, 0.5215, 0.0035),
    "latched": (-0.956, 0.5355, 0.0035),
    "uncouple_1": (-0.979, 0.5255, 0.0150),
    "uncouple_2": (-0.996, 0.5660, 0.0150),
    "jog": (-1.014, 0.6130, 0.0150),
    "heat": (-1.048, 0.541, 0.0145),
    "coupled": (-1.101, 0.5465, 0.0145),
    "hold": (-1.100, 0.700, 0.0165),
    "inspection": (-1.225, 0.7035, 0.0165),
    "mode": (-1.239, 0.636, 0.0310),
}
SCREWS = {f"screw_{k}": (x, y, r) for k, (x, y, r) in enumerate((
    (-0.735, 0.546, 0.0032), (-1.022, 0.5165, 0.0032), (-1.045, 0.668, 0.0038), (-1.345, 0.750, 0.0038), (-1.140, 0.6720, 0.0018), (-1.176, 0.6720, 0.0018)))}
SQUARE = {
    "electric_horn": (*at_px(805, 95), 0.016, 0.015),
    "controller": (-1.112, 0.6170, 0.056, 0.046),
}
# words, x, y, height of the capitals in mm; a line break where the plate has one
LABELS = {
    "volume": ("VOLUME", *at_px(155, 72), 2.4),
    "air_horn": ("AIR HORN", ROUND["air_horn"][0], ROUND["air_horn"][1] + 0.0205, 3.0),
    "electric_horn": ("ELECTRIC HORN", SQUARE["electric_horn"][0], SQUARE["electric_horn"][1] + 0.0205, 3.0),
    "reset": ("RESET", ROUND["reset"][0], ROUND["reset"][1] + 0.0200, 3.0),
    "emergency": ("EMERGENCY STOP", ROUND["emergency"][0] + 0.004, ROUND["emergency"][1] + 0.0250, 3.0),
    "unlatched": ("UNLATCHED", ROUND["unlatched"][0], ROUND["unlatched"][1] - 0.0068, 1.7),
    "latched": ("LATCHED", ROUND["latched"][0], ROUND["latched"][1] + 0.0066, 1.7),
    "uncouple_1": ("UNCOUPLE 1", ROUND["uncouple_1"][0], ROUND["uncouple_1"][1] + 0.0190, 2.4),
    "uncouple_2": ("UNCOUPLE 2", ROUND["uncouple_2"][0], ROUND["uncouple_2"][1] + 0.0190, 2.4),
    "jog": ("REVERSE JOG", ROUND["jog"][0], ROUND["jog"][1] + 0.0195, 2.6),
    "heat_low": ("LOW HEAT", ROUND["heat"][0], ROUND["heat"][1] - 0.0185, 2.2),
    "heat_off": ("OFF", ROUND["heat"][0] + 0.0190, ROUND["heat"][1], 2.2),
    "heat_high": ("HIGH\nHEAT", ROUND["heat"][0] - 0.0205, ROUND["heat"][1], 2.2),
    "heat_vent": ("VENT", ROUND["heat"][0], ROUND["heat"][1] + 0.0182, 2.2),
    "coupled": ("COUPLED / UNCOUPLED", ROUND["coupled"][0], ROUND["coupled"][1] + 0.0185, 2.0),
    "hold": ("HOLD DOOR CLOSE", ROUND["hold"][0] - 0.003, ROUND["hold"][1] + 0.0220, 2.8),
    "inspection": ("INSPECTION LIGHT", ROUND["inspection"][0], ROUND["inspection"][1] + 0.0220, 2.8),
    "mode_auto": ("AUTO", ROUND["mode"][0], ROUND["mode"][1] - 0.0355, 3.0),
    "mode_road": ("ROAD\nMAN", ROUND["mode"][0] + 0.0385, ROUND["mode"][1], 3.0),
    "mode_yard": ("YARD\nMAN", ROUND["mode"][0] - 0.0385, ROUND["mode"][1], 3.0),
    "mode_off": ("OFF", ROUND["mode"][0], ROUND["mode"][1] + 0.0355, 3.0),
}
# On the controller's own plate, from its middle
ON_CONTROLLER = {
    "stop": ("STOP", 0.0400, -0.0175, 2.6),
    "neutral": ("NEUTRAL", 0.0400, -0.0010, 2.6),
    "run": ("RUN", 0.0400, 0.0155, 2.6),
}
# The handle is a steel plate with the words MANUAL CONTROL on a blade that slides in the slot, as in the legacy cars. [PHOTO] the
# same picture: the plate hangs over the controller's far edge and throws a soft shadow on it. sim/src/cabControls.js slides it.
HANDLE = (0.072, 0.017, 0.044)  # wide, deep, its height over the controller
HANDLE_WORDS = {"manual": ("MANUAL CONTROL", 0.0, 0.0, 3.0)}

# The column of buttons on the wall behind the seat, beside the breakers: x and z of each. [PHOTO] Jessica Christian, SF Chronicle, 23
# August 2022, looked at and measured only: heights go by the breaker rows beside them. The photo hides the words by the blue button
# (they end in SE; it closes the doors) and under the mushroom, and the first word over EMERGENCY BYPASS cannot be read.
COLUMN_LEFT, COLUMN_RIGHT = -1.313, -1.256
SWITCHES = {"emergency_bypass": 2.868, "zero_speed": 2.775, "brake": 2.690, "door_close_bypass": 2.597}  # all in the right column
BUTTONS = {
    "rescue": (COLUMN_LEFT, 2.589), "aux_on": (COLUMN_LEFT, 2.511), "aux_off": (COLUMN_RIGHT, 2.511), "mushroom": (COLUMN_RIGHT + 0.003, 2.264),
    "release": (COLUMN_LEFT, 2.180), "horn": (COLUMN_RIGHT, 2.173), "open": (COLUMN_LEFT, 2.084), "close": (COLUMN_RIGHT, 2.084),
}
# words, x, z, height of the capitals in mm
WALL = {
    "wall_emergency_bypass": ("EMERGENCY\nBYPASS", COLUMN_RIGHT + 0.005, SWITCHES["emergency_bypass"] - 0.0280, 2.4),
    "wall_zero_speed": ("ZERO SPEED\nBYPASS", COLUMN_RIGHT, SWITCHES["zero_speed"] - 0.0280, 2.4),
    "wall_brake": ("BRAKE\nBYPASS", COLUMN_RIGHT, SWITCHES["brake"] - 0.0280, 2.4),
    "wall_door_close": ("DOOR CLOSE\nBYPASS", COLUMN_RIGHT, SWITCHES["door_close_bypass"] - 0.0280, 2.4),
    **{f"wall_bypass_{k}": ("BYPASS", COLUMN_RIGHT + 0.0330, z + 0.0220, 2.0) for k, z in enumerate(SWITCHES.values())},
    "wall_rescue": ("RESCUE MODE", COLUMN_LEFT, BUTTONS["rescue"][1] - 0.0210, 2.4),
    "wall_aux_on": ("AUXILIARIES\nON", COLUMN_LEFT, BUTTONS["aux_on"][1] - 0.0235, 2.4),
    "wall_aux_off": ("AUXILIARIES\nOFF", COLUMN_RIGHT, BUTTONS["aux_off"][1] - 0.0235, 2.4),
    "wall_release": ("DOOR\nRELEASE", COLUMN_LEFT, BUTTONS["release"][1] - 0.0235, 2.4),
    "wall_horn": ("HORN", COLUMN_RIGHT, BUTTONS["horn"][1] - 0.0225, 2.4),
    "wall_open": ("OPEN", COLUMN_LEFT, BUTTONS["open"][1] - 0.0245, 2.4),
    "wall_close": ("CLOSE", COLUMN_RIGHT, BUTTONS["close"][1] - 0.0210, 2.4),
}

# The names on the steel strip under each row of breakers: (how far along the strip, its lines). [PHOTO] the same picture of 2022. A line
# "~n" could not be read and is a grey line n letters long. The photo shows four rows; what the fifth says no picture shows.
GREY = ("~5\n~11\n~13\n~10", "~5\n~10\n~12", "~5\n~11\n~9\n~12\n~7")
STRIPS = (
    ((.050, "CB04\nUTILITIES\nON/OFF"), (.117, "CB05\nAUX POWER\nSUPPLY EQUIP"), (.184, "CB100\nINTERIOR\nINFORMATION\nDISPLAY\n2-4-6"),
     (.255, "CB101\nINTERIOR\nINFORMATION\nDISPLAY\n1-3-5"), (.412, "CB200\nSIDE\nDESTINATION\nSIGNS"),
     (.497, "CB201\nINFORMATION\nFRONT\nDESTINATION\nSIGNS"), (.587, "~5\n~5\nCONTROL"), (.787, GREY[0]), (.898, GREY[0])),
    ((.055, "~5\nCAB LIGHTS\nCAB HEATER\nNORM/RESCUE\nCONN. Y END"), (.119, "~5\n~8\nTL CIRCUIT"), (.187, "~5\nCAB MAKE UP\nCIRCUIT"),
     (.259, "CB030\nEND DOOR\nLOCK\nX END"), (.335, "CB040\nFRICTION\nBRAKE\nCONTROL\nY END"), (.416, "CB041\nFRICTION\nBRAKE\nCONTROL\nX END"),
     (.501, "~5\nAIR\nCOMPRESSOR\nCONTROL"), (.591, "~5\nINTERIOR\nLIGHT\nCONTROL UNIT\nX END"), (.690, GREY[0]), (.791, GREY[2]), (.900, GREY[0])),
    ((.050, "~5\nTAIL LIGHTS\nHOSTLING EXT.\nLIGHT X END"), (.116, "~5\nWIPER\nCONTROL\nRESCUE CONN.\nX END"), (.184, "~5\n~9\n~6\nHOSTLING\nCONTROL"),
     (.257, "~5\n~4 INPUT\nMASTER\nCONTROL Y END"), (.334, "~5\nPROPULSION\nCONTROL\nY END"), (.414, "~5\nPROPULSION\nCONTROL\nX END"),
     (.500, "~5\nEVENT\nRECORDER\nLOGIC\nCONTROL UNIT"), (.592, "~5\nRADIO POWER\nSUPPLY"), (.690, GREY[2]), (.793, GREY[2]), (.902, GREY[1])),
    tuple((x, GREY[k % 3]) for k, x in enumerate((.049, .115, .183, .256, .334, .413, .502, .592, .690, .795, .905))),
    tuple((x, GREY[(k + 1) % 3]) for k, x in enumerate((.049, .115, .183, .256, .334, .413, .502, .592, .690, .795, .905))),
)
STRIP_CAP, STRIP_LINE = 3.0, 5.4  # mm: the capitals, and from one line to the next


def strip_words(left: float, width: float, tops: tuple) -> dict:
    """The names as add_labels takes them, {name: (lines, x, z, height)}, for strips `width` long from `left`; `tops`: each one's upper edge."""
    return {f"strip_{r}_{k}": (words, left + at * width, tops[r] - 0.008 - (words.count("\n") + 1) * STRIP_LINE / 2000, STRIP_CAP)
            for r, row in enumerate(STRIPS) for k, (at, words) in enumerate(row)}


def px_per_mm(name: str) -> int:
    return STRIP_PX_PER_MM if name.startswith("strip_") else PX_PER_MM


def front_curve(points: list, dy: float = 0.0) -> list[tuple[float, float]]:
    """A plan polyline (x, y) drawn as one smooth curve through the middles of its sides, moved dy along y. No corner shows."""
    pts = [(x, y + dy) for x, y in points]
    out = [pts[0]]
    for a, b, c in zip(pts[:-2], pts[1:-1], pts[2:]):
        p, q = [tuple((s + t) / 2 for s, t in zip(m, n)) for m, n in ((a, b), (b, c))]
        turn = abs(math.remainder(math.atan2(c[1] - b[1], c[0] - b[0]) - math.atan2(b[1] - a[1], b[0] - a[0]), 2 * math.pi))
        n = max(2, round(turn / math.radians(4)))
        out += [tuple((1 - t) ** 2 * p[i] + 2 * t * (1 - t) * b[i] + t * t * q[i] for i in (0, 1)) for t in (k / n for k in range(n + 1))]
    out.append(pts[-1])
    return [p for k, p in enumerate(out) if k == 0 or math.dist(p, out[k - 1]) > 1e-4]


def side_foot(along: float) -> tuple[float, float]:
    """A point on the foot of the turned part of the housing, `along` metres past the split."""
    return HOUSING_SPLIT_X - along * math.cos(SIDE_TURN), HOUSING_FOOT_Y + along * math.sin(SIDE_TURN)


def plate() -> list[tuple[float, float]]:
    """The outline of the pale plate all of it stands on."""
    ex, ey = side_foot(0.29)
    inner = [(-0.53, DESK_FRONT[0][1])] + DESK_FRONT[1:-1] + [(-1.39, DESK_FRONT[-1][1])]
    return front_curve(inner, -PLATE_IN) + [(-1.39, ey + 0.01), (ex, ey + 0.01), (HOUSING_SPLIT_X, HOUSING_FOOT_Y + 0.008), (-0.53, HOUSING_FOOT_Y + 0.008)]


def places() -> dict:
    """Each label's box in the picture and its size on the desk: {name: (x0, y0, x1, y1)} pixels."""
    return json.loads(PLACES.read_text())


def draw() -> None:
    """The words, black on nothing, 10 pixels to the millimetre."""
    from PIL import Image, ImageDraw, ImageFont
    over = 4
    sheet, boxes = Image.new("L", SHEET, 0), {}
    x = y = 4
    tallest = 0
    for name, (words, _, _, high) in sorted({**LABELS, **ON_CONTROLLER, **HANDLE_WORDS, **WALL}.items(), key=lambda kv: -kv[1][0].count("\n")):
        font = ImageFont.truetype(str(FONT), high * PX_PER_MM * over / 0.716)
        spacing = high * PX_PER_MM * over * 0.62
        a, b, c, d = ImageDraw.Draw(sheet).multiline_textbbox((0, 0), words, font, align="center", spacing=spacing)
        big = Image.new("L", (math.ceil((c - a) / over + 2) * over, math.ceil((d - b) / over + 2) * over), 0)
        ImageDraw.Draw(big).multiline_text((over - a, over - b), words, 255, font, align="center", spacing=spacing)
        small = big.resize((big.width // over, big.height // over), Image.LANCZOS)
        if x + small.width + 4 > SHEET[0]:
            x, y, tallest = 4, y + tallest + 8, 0
        assert y + small.height + 4 <= SHEET[1], "the labels no longer fit on their picture"
        sheet.paste(small, (x, y))
        boxes[name] = (x, y, x + small.width, y + small.height)
        x, tallest = x + small.width + 8, max(tallest, small.height)
    font = ImageFont.truetype(str(FONT), STRIP_CAP * STRIP_PX_PER_MM * over / 0.716)
    letter, line, drawn = font.getlength("N") * 0.92, STRIP_LINE * STRIP_PX_PER_MM * over, {}
    for name, (words, *_) in sorted(strip_words(0, 0, (0,) * len(STRIPS)).items(), key=lambda kv: -kv[1][0].count("\n")):
        if words not in drawn:  # the grey ones share their pictures
            rows = [[(part, int(part[1:]) * letter if part[0] == "~" else font.getlength(part)) for part in row.split(" ")] for row in words.split("\n")]
            wide = [sum(w for _, w in row) + (len(row) - 1) * letter * 0.4 for row in rows]
            big = Image.new("L", (math.ceil(max(wide) / over + 2) * over, round(line * len(rows) / over) * over), 0)
            pen = ImageDraw.Draw(big)
            for r, (row, total) in enumerate(zip(rows, wide)):
                at, middle = (big.width - total) / 2, line * (r + 0.5)
                for part, w in row:
                    if part[0] == "~":
                        pen.rectangle((at, middle - line * 0.17, at + w, middle + line * 0.17), fill=105)
                    else:
                        pen.text((at, middle), part, 255, font, anchor="lm")
                    at += w + letter * 0.4
            small = big.resize((big.width // over, big.height // over), Image.LANCZOS)
            if x + small.width + 4 > SHEET[0]:
                x, y, tallest = 4, y + tallest + 8, 0
            assert y + small.height + 4 <= SHEET[1], "the breaker names no longer fit on their picture"
            sheet.paste(small, (x, y))
            drawn[words] = (x, y, x + small.width, y + small.height)
            x, tallest = x + small.width + 8, max(tallest, small.height)
        boxes[name] = drawn[words]
    picture = Image.new("RGBA", SHEET, (*INK, 0))
    picture.putalpha(sheet.point(lambda v: round(v / 17) * 17))  # 16 steps: half the file, and no eye can tell
    PICTURE.parent.mkdir(parents=True, exist_ok=True)
    picture.save(PICTURE, optimize=True)
    PLACES.write_text(json.dumps(boxes, indent=1))


def label_boxes(labels: dict = LABELS) -> dict:
    """Each label of the plate as (x0, y0, x1, y1) on the desk, metres."""
    out = {}
    for name, (_, x, y, _) in labels.items():
        a, b, c, d = places()[name]
        w, h = (c - a) / PX_PER_MM / 2000, (d - b) / PX_PER_MM / 2000
        out[name] = (x - w, y - h, x + w, y + h)
    return out


def inside(p: tuple[float, float], ring: list) -> bool:
    odd = False
    for (x0, y0), (x1, y1) in zip(ring, ring[1:] + ring[:1]):
        if (y0 > p[1]) != (y1 > p[1]) and p[0] < x0 + (p[1] - y0) / (y1 - y0) * (x1 - x0):
            odd = not odd
    return odd


def faults() -> list[str]:
    """What is wrong with the layout, in words: a label or a control off the plate, or any two that meet."""
    ring, found = plate(), []
    labels = label_boxes()
    squares = {n: (x - a, y - b, x + a, y + b) for n, (x, y, a, b) in SQUARE.items()}

    def on_plate(name, box) -> None:
        x0, y0, x1, y1 = (box[0] - 0.002, box[1] - 0.002, box[2] + 0.002, box[3] + 0.002)
        edge = [(x0 + (x1 - x0) * t / 12, y) for t in range(13) for y in (y0, y1)] + [(x, y0 + (y1 - y0) * t / 12) for t in range(13) for x in (x0, x1)]
        if not all(inside(p, ring) for p in edge):
            found.append(f"{name} leaves the plate")

    def apart(a, b) -> bool:
        return a[2] + GAP <= b[0] or b[2] + GAP <= a[0] or a[3] + GAP <= b[1] or b[3] + GAP <= a[1]
    for name, box in {**{f"label {n}": b for n, b in labels.items()}, **squares}.items():
        on_plate(name, box)
    for name, (x, y, r) in {**ROUND, **SCREWS}.items():
        if not all(inside((x + (r + 0.002) * math.cos(a), y + (r + 0.002) * math.sin(a)), ring) for a in (k * math.pi / 16 for k in range(32))):
            found.append(f"{name} leaves the plate")
    flat = {**{f"label {n}": b for n, b in labels.items()}, **squares}
    wall = {**label_boxes(WALL), **{n: (COLUMN_RIGHT - 0.012, z - 0.019, COLUMN_RIGHT + 0.012, z + 0.030) for n, z in SWITCHES.items()},
            **{n: (x - r, z - r, x + r, z + r) for n, (x, z) in BUTTONS.items() for r in (0.020 if n in ("open", "mushroom") else 0.0175 if n == "horn" else 0.015,)}}
    for group in (flat, wall):
        names = list(group)
        found += [f"{a} meets {b}" for i, a in enumerate(names) for b in names[i + 1:] if not apart(group[a], group[b])]
    for name, (x, y, r) in {**ROUND, **SCREWS}.items():
        for other, (x0, y0, x1, y1) in flat.items():
            if math.hypot(x - min(max(x, x0), x1), y - min(max(y, y0), y1)) < r + GAP:
                found.append(f"{other} meets {name}")
        found += [f"{name} meets {other}" for other, (a, b, q) in {**ROUND, **SCREWS}.items() if other > name and math.hypot(x - a, y - b) < r + q + GAP]
    names = strip_words(0, 0.625, (0.0,) * len(STRIPS))
    for r, row in enumerate(STRIPS):
        ends = [(x + s * (places()[n][2] - places()[n][0]) / STRIP_PX_PER_MM / 2000) for n, (_, x, _, _) in names.items() if n.startswith(f"strip_{r}_") for s in (-1, 1)]
        found += [f"two names meet on strip {r}" for a, b in zip(ends[1::2], ends[2::2]) if b - a < 0.001]
    return found


if __name__ == "__main__":
    draw()
    print("\n".join(faults()) or f"{len(LABELS)} labels and {len(ROUND) + len(SQUARE)} controls stand on the plate and clear of each other")
