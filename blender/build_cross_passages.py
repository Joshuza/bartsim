"""Build the yellow cross passage doors of the Peninsula's boxes and the yellow arrows that point to them.

  tools/lidar/.venv/bin/python blender/build_cross_passages.py [--out FOLDER]     seconds, without Blender

Reads assets/sf/cross_passages.json, the list of where each door, its lamp and each arrow is on its wall, and writes
assets/sf/cross_passages/cross_passages.glb with its entry in assets/sf/models.d/ (or both into FOLDER, to look at before
installing); then run pipeline/build_models_index.py. One door and one arrow are modelled and every place is a copy.
Each door is in the wall between the two tracks' boxes, so it has a face on both walkways (blender/build_south_walkway.py is the southbound one). Every 85 m there is a door (the Fire
Manual: 250 to 300 ft apart; which spots exactly is ASSUMED), and between two doors stand two arrows, each pointing to the nearer one.

Sources
[FILM] a northbound cab ride in real time, watched and measured only: nothing is copied from it, sizes are measured on it with the
  handrail's 1.0 m over the walkway as the ruler. The sliding door at 3:50, 4:15, 7:11 and 9:12: a broad yellow cover on the
  south side, the leaf with four rows of letters over a dark slot of a handle and two rows under it, a grey gap, a narrow
  yellow post, a foot bracket, a dark track over the top and an amber lamp that colours the wall and the walkway. The
  handrail stops at the door. The arrow at 5:23: a pointed head, a long shaft with one row of letters, a notched tail wider
  than the shaft, and under it, close over the handrail, a small plate with round ends and one row of letters.
[BFS] BART Facilities Standards 08 31 19: sliding flush steel doors on a track mounted on the wall, a cover plate over the
  counterweight, binders the full height. 84130: the amber lamp over a cross passage door.
[PHOTO] a cross passage door in BART's board slides of 2017-05-11, page 15, looked at only: black stencil on yellow, EXIT / TO
  OPPOSITE / TRACK over a bar, C-LINE / TRACK-1 under it. The Peninsula is the W line, its northbound track is number 2 and its southbound one number 1 (BART Fire Manual, September 2016: "W-Line: Colma to Millbrae").
  https://www.bart.gov/sites/default/files/better-bart/BART%20Board%20FBBO%20RR%20Bond%20Implementation%202017-05-11.pdf
[GUIDE] BART's safety guide, 2012, page 9: "Yellow arrows painted on the wall indicate the distance and direction to the
  nearest door." https://www.bart.gov/sites/default/files/docs/BART_SAFETY_GUIDE_ENGLISH_01_2012_0.pdf
[ASSUMED] the words on the arrow, which no picture shows sharply enough to read. The distance on the plate is ours.
"""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

import blue_light_parts as shapes
from plain_glb import Glb, to_gltf, turn_of

SF = Path(__file__).resolve().parent.parent / "assets" / "sf"
PLACES = SF / "cross_passages.json"
GROUP_M = 500.0  # of the line, drawn together

# ---------------------------------------------------------------------------- the picture, PX to a metre on the wall

PX = 440.0
SHEET = shapes.SHEET
YELLOW, INK = (232, 200, 10), (26, 23, 18)
LEAF, LEAF_M = (0, 0, 484, 924), (1.10, 2.10)
WORD, WORD_ROOM = (500, 0, 896, 56), 346  # 0.90 m, of which the letters take
FEET = (500, 60, 720, 111)  # the whole plate
PAINT = (500, 120, 1012, 1012)  # plain old yellow paint
SWATCHES = {"black": (24, 960), "grey": (72, 960), "steel": (120, 960), "housing": (216, 960)}
COLOURS = {"black": INK, "grey": (96, 97, 98), "steel": (150, 151, 150), "housing": (120, 116, 104)}
ROWS = (("EXIT", 0.33, 0.150), ("TO OPPOSITE", 0.52, 0.085), ("TRACK", 0.65, 0.085), ("W-LINE", 1.42, 0.085))  # [PHOTO] from the top, tall
TRACK_ROW = (1.55, 0.085)
HANDLE_Z = 1.05  # [FILM] level with the handrail


def stencil(pen: ImageDraw.ImageDraw, middle: tuple[float, float], text: str, tall: float) -> None:
    """Letters `tall` pixels high round a point, with a stencil's bridges across the closed ones."""
    font = ImageFont.truetype(str(shapes.FONT), round(tall / 0.70))
    x = middle[0] - pen.textlength(text, font=font) / 2
    for letter in text:
        wide = pen.textlength(letter, font=font)
        pen.text((x, middle[1] + tall / 2), letter, font=font, fill=INK, anchor="ls")
        if letter in "OPARD":
            pen.rectangle((x + wide / 2 - tall * 0.035, middle[1] - tall * 0.6, x + wide / 2 + tall * 0.035, middle[1] + tall * 0.6), fill=YELLOW)
        x += wide


def draw_picture(track: int) -> Image.Image:
    sheet = Image.new("RGB", (SHEET, SHEET), YELLOW)
    pen = ImageDraw.Draw(sheet)
    for text, down, tall in (*ROWS, (f"TRACK-{track}", *TRACK_ROW)):
        stencil(pen, (LEAF[2] / 2, down * PX), text, tall * PX)
    middle = lambda r: ((r[0] + r[2]) / 2, (r[1] + r[3]) / 2)  # noqa: E731
    wide = Image.new("RGB", (460, WORD[3]), YELLOW)
    stencil(ImageDraw.Draw(wide), (230, WORD[3] / 2), "CROSS PASSAGE DOOR", 0.066 * PX)
    sheet.paste(wide.resize((WORD_ROOM, WORD[3]), Image.LANCZOS), ((WORD[0] + WORD[2] - WORD_ROOM) // 2, WORD[1]))  # tall, narrow letters, as on the shaft
    stencil(pen, middle(FEET), "93 FT", 0.066 * PX)
    px, rng = np.array(sheet, float), np.random.default_rng(2752)
    soft = lambda cells: np.array(Image.fromarray(rng.random(cells).astype(np.float32)).resize((SHEET, SHEET), Image.BICUBIC))  # noqa: E731
    down = np.linspace(0, 1, SHEET)[:, None]
    runs = np.clip(soft((3, 90)) - 0.60, 0, 1) * down  # dust that ran down from the top
    px *= (1 + 0.10 * (soft((7, 7)) - 0.5) + 0.05 * (soft((90, 90)) - 0.5) - 0.45 * runs - 0.16 * np.clip(down * 1.11 - 0.75, 0, 1))[..., None]
    out = Image.fromarray(np.clip(np.round(px), 0, 255).astype(np.uint8))
    pen = ImageDraw.Draw(out)
    for name, (x, y) in SWATCHES.items():
        pen.rectangle((x - 22, y - 22, x + 22, y + 22), fill=COLOURS[name])
    return out


WALL_LIGHT = (0.41, 0.37, 0.30)  # the baked light of the lining over its colour, linear, on average along the wall at a door's height (tunnel_peninsula_v0 to v2)


def draw_glow(picture: Image.Image) -> Image.Image:
    """As much light of its own as the wall it hangs on has baked into it, so that it keeps its colour outside the headlights
    too. Not above 1: the sim takes that for a lamp, and does not dim it with the walls as seen from a seat."""
    px = np.array(picture, float) / 255
    light = np.where(px <= 0.04045, px / 12.92, ((px + 0.055) / 1.055) ** 2.4) * WALL_LIGHT
    px = np.where(light <= 0.0031308, light * 12.92, 1.055 * light ** (1 / 2.4) - 0.055) * 255
    return Image.fromarray(np.round(px).astype(np.uint8))


def draw_wall_glow(size: int = 128) -> Image.Image:
    """[FILM] amber light on the wall and the walkway, strongest by the lamp, fading to nothing at the card's edge."""
    y, x = np.mgrid[0:size, 0:size] / (size - 1) * 2 - 1
    r = np.hypot(x, y)
    px = np.zeros((size, size, 4))
    px[..., :3] = (255, 150, 24)
    px[..., 3] = 255 * 0.50 * np.clip(1 - r, 0, 1) ** 1.5
    return Image.fromarray(np.round(px).astype(np.uint8), "RGBA")


def swatch(name: str) -> tuple[float, float]:
    return shapes.uv(*SWATCHES[name])


def paint(p) -> tuple[float, float]:
    """The place in the plain paint of a point of the door or the arrow."""
    a, b, c, d = PAINT
    return shapes.uv(a + 20 + (p[0] + p[1] + 1.2) * 170 % (c - a - 40), d - 10 - min(max(p[2], 0) / 2.3, 1) * (d - b - 20))


# ---------------------------------------------------------------------------- shapes: x north along the wall, y out of it, z up from the walkway

# From the edge nearest the blue light station: the post, the gap, the leaf and the cover.
COVER_X, LEAF_X, GAP_X, POST_X = (-1.05, -0.62), (-0.62, 0.48), (0.48, 0.67), (0.66, 0.84)
IN_WALL = -0.02
COVER_OUT, LEAF_OUT, GAP_OUT, POST_OUT = 0.23, 0.19, 0.165, 0.21  # [FILM] in this order; all hide the handrail, which runs on to 0.148 m out
TOP = 2.10
LAMP_Z, LAMP_X = 2.42, -0.07  # [FILM] in the row of the wall lamps: the amber one hangs there in place of a white one
FLOOR_GAP = 0.03
FOOT = -0.05  # into the walkway: a door hangs plumb where the walkway climbs up to 3 in 100


def door(way: int = 1) -> shapes.Part:
    """way 1 has the post on the right as one faces it, -1 on the left: the two faces of one door are each other's mirror."""
    part = shapes.Part()
    turned = lambda x: tuple(sorted(way * v for v in x))  # noqa: E731
    box = lambda x, y, z, look, soft=0.0, front=None, back=IN_WALL: shapes.slab(part, turned(x), (back, y), z, 0.012 if soft else 0.0, soft, look, front, steps=1 if soft else 0)  # noqa: E731
    box(COVER_X, COVER_OUT, (FOOT, TOP + 0.10), paint, 0.012)
    box(LEAF_X, LEAF_OUT, (FLOOR_GAP, FLOOR_GAP + LEAF_M[1]), paint, 0.0, shapes.across(LEAF, turned(LEAF_X), (FLOOR_GAP, FLOOR_GAP + LEAF_M[1])))
    box(GAP_X, GAP_OUT, (FOOT, TOP + 0.02), swatch("grey"))
    box(POST_X, POST_OUT, (FOOT, TOP), paint, 0.012)
    track = (LEAF_X[0] + 0.005, POST_X[1] + 0.04)
    box(track, COVER_OUT + 0.03, (TOP + 0.035, TOP + 0.11), swatch("housing"))  # the overhead track's hood, over the leaf's top
    x = (LEAF_X[0] + 0.14, LEAF_X[1] - 0.14)
    box(x, LEAF_OUT + 0.014, (HANDLE_Z - 0.045, HANDLE_Z + 0.045), swatch("black"), back=LEAF_OUT - 0.01)  # the slot of the pull
    shapes.tube(part, [(way * (x[0] + 0.02), LEAF_OUT + 0.034, HANDLE_Z), (way * (x[1] - 0.02), LEAF_OUT + 0.034, HANDLE_Z)], 0.011, 8, swatch("steel"))
    for z in (0.012 + 1.24 + FLOOR_GAP, FLOOR_GAP + 0.30):  # [PHOTO] the bars across the leaf
        box((LEAF_X[0] + 0.01, LEAF_X[1] - 0.01), LEAF_OUT + 0.014, (z - 0.012, z + 0.012), paint, back=LEAF_OUT - 0.01)
    box((LEAF_X[1] - 0.10, GAP_X[1] - 0.02), LEAF_OUT + 0.05, (FOOT + 0.01, 0.15), paint, 0.012, back=GAP_OUT - 0.02)  # the foot bracket that keeps the leaf on the wall
    for z in (0.35, 1.05, 1.75):  # the bolts of the post
        shapes.screw(part, way * sum(POST_X) / 2, POST_OUT, z, 0.012)
    return part


def lamp() -> shapes.Part:
    """Round its middle on the wall. The housing is as large as the white ones' (blender/tunnel_parts.py)."""
    part = shapes.Part()
    shapes.slab(part, (-0.63, 0.63), (IN_WALL, 0.08), (-0.09, 0.09), 0.03, 0.012, swatch("housing"), steps=2)
    return part


def tube() -> shapes.Part:
    part = shapes.Part()
    shapes.tube(part, [(-0.57, 0.085, 0), (0.57, 0.085, 0)], 0.05, 12, (0.5, 0.5))
    return part


GLOW_OFF, WALKWAY_M = 0.018, 1.04  # off the wall and the walkway; the walkway's depth


def door_glow(way: int = 1) -> tuple[shapes.Part, shapes.Part]:
    """The amber light on the wall, and on the walkway."""
    wall, walkway = shapes.Part(), shapes.Part()
    card = lambda part, corners, inside: part.face(corners, [(0, 1), (1, 1), (1, 0), (0, 0)], inside)  # noqa: E731
    x, z = (way * LAMP_X - 2.3, way * LAMP_X + 2.3), (LAMP_Z - 2.2, 3.62)
    card(wall, [(x[0], GLOW_OFF, z[0]), (x[1], GLOW_OFF, z[0]), (x[1], GLOW_OFF, z[1]), (x[0], GLOW_OFF, z[1])], (0, -1, 2))
    card(walkway, [(x[0], GLOW_OFF, GLOW_OFF), (x[1], GLOW_OFF, GLOW_OFF), (x[1], WALKWAY_M, GLOW_OFF), (x[0], WALKWAY_M, GLOW_OFF)], (0, 0.5, -1))
    return wall, walkway


ARROW_Z, PLATE_Z = 1.60, 1.13  # [FILM]
SHAFT, TAIL, HEAD, TIP = 0.064, 0.125, 0.135, 0.64  # half heights; the point, from the middle of the letters
ARROW_OUT = 0.020  # paint on the wall: clear of the lining, and under its stains, which lie 26 to 44 mm out


def arrow(way: int) -> shapes.Part:
    """way 1 points north, -1 south. The letters read the same way on both."""
    part = shapes.Part()
    outline = [(TIP, 0.0), (0.40, HEAD), (0.40, SHAFT), (-0.42, SHAFT), (-0.50, TAIL), (-0.56, TAIL), (-0.49, 0.0),
               (-0.56, -TAIL), (-0.50, -TAIL), (-0.42, -SHAFT), (0.40, -SHAFT), (0.40, -HEAD)]
    at = lambda q, y: (way * q[0], y, ARROW_Z + q[1])  # noqa: E731
    pieces = [[outline[k] for k in (0, 1, 11)], [outline[k] for k in (3, 4, 5, 6)], [outline[k] for k in (6, 7, 8, 9)], [outline[k] for k in (3, 6, 9)]]
    pieces += [[(x0, SHAFT), (x1, SHAFT), (x1, -SHAFT), (x0, -SHAFT)] for x0, x1 in ((-0.42, -0.41), (0.39, 0.40))]
    word = [(-0.41, -SHAFT), (0.39, -SHAFT), (0.39, SHAFT), (-0.41, SHAFT)]
    for piece in pieces:
        part.face([at(q, ARROW_OUT) for q in piece], [paint(at(q, 0)) for q in piece], (0, -9, ARROW_Z))
    middle = way * -0.01
    look = shapes.across(WORD, (middle - 0.45, middle + 0.45), (ARROW_Z - SHAFT, ARROW_Z + SHAFT))
    part.face([at(q, ARROW_OUT) for q in word], [look(at(q, 0)) for q in word], (0, -9, ARROW_Z))
    for a, b in zip(outline, outline[1:] + outline[:1]):  # the sheet's edge, seen from along the wall
        quad = [at(a, IN_WALL), at(b, IN_WALL), at(b, ARROW_OUT), at(a, ARROW_OUT)]
        out = np.array([a[1] - b[1], b[0] - a[0]])  # the outline runs anticlockwise from the head over the top
        out = out if out @ np.array([b[1] - a[1], a[0] - b[0]]) < 0 else -out
        mid = (np.array(a) + b) / 2 - out * 0.01 / np.linalg.norm(out)
        part.face(quad, [paint(p) for p in quad], at(mid, 0) if inside(mid, outline) else at((np.array(a) + b) / 2 + out * 0.01 / np.linalg.norm(out), 0))
    x, z = (-0.25, 0.25), (PLATE_Z - 0.0575, PLATE_Z + 0.0575)
    shapes.slab(part, x, (IN_WALL, ARROW_OUT), z, 0.057, 0.0, paint, shapes.across(FEET, x, z), steps=4)
    return part


def inside(p, outline) -> bool:
    odd = False
    for (x0, y0), (x1, y1) in zip(outline, outline[1:] + outline[:1]):
        if (y0 > p[1]) != (y1 > p[1]) and p[0] < x0 + (p[1] - y0) / (y1 - y0) * (x1 - x0):
            odd = not odd
    return odd


# ---------------------------------------------------------------------------- the file

SOLID, TUBE, GLOW = "cross_passage", "cross_passage_tube", "tunnel_lamp_glow_amber"  # models.js draws a tunnel_lamp... material a little in front of what it lies on


def kinds_of(track: str) -> dict[str, tuple[shapes.Part, str]]:
    """What is drawn for each kind of place. Along the southbound wall x runs south, so there an arrow that points north points back."""
    way, solid = (1, SOLID) if track == "north" else (-1, f"{SOLID}_south")
    wall, walkway = door_glow(way)
    return {"door": (door(way), solid), "door_glow": (wall, GLOW), "door_walkway_glow": (walkway, GLOW), "lamp": (lamp(), solid), "lamp_tube": (tube(), TUBE),
            "arrow_north": (arrow(way), solid), "arrow_south": (arrow(-way), solid)}


def write(places: list[dict], out: Path) -> None:
    glb, png = Glb(), shapes.png
    glb.material(TUBE, (1.0, 0.43, 0.02), 0.0, 0.4, None, (1.0, 0.43, 0.045), 3.0)
    glb.material(GLOW, (0, 0, 0), 0.0, 1.0, glb.picture(png(draw_wall_glow()), "image/png"), (1, 1, 1), 0.8, see_through=True)
    for number, track in ((2, "north"), (1, "south")):
        here = [p for p in places if p.get("track", "north") == track]
        if here:
            picture = draw_picture(number)
            glb.material(kinds_of(track)["door"][1], (1, 1, 1), 0.0, 0.6, glb.picture(png(picture), "image/png"), (1, 1, 1), 1.0, glow_picture=glb.picture(png(draw_glow(picture)), "image/png"))
            add(glb, here, track)
    (out / "cross_passages").mkdir(parents=True, exist_ok=True)
    (out / "models.d").mkdir(exist_ok=True)
    print(glb.write(out / "cross_passages" / "cross_passages.glb"))
    entry = {"url": "sf/cross_passages/cross_passages.glb", "kind": "tunnel", "name": "Cross passage doors and arrows",
             "s0": min(p["s"] for p in places) - 5, "s1": max(p["s"] for p in places) + 5, "route": "red"}
    (out / "models.d" / "cross_passages.json").write_text(json.dumps(entry, indent=1) + "\n")


def add(glb: Glb, places: list[dict], track: str) -> None:
    tag = "" if track == "north" else "_south_track"
    for name, (part, material) in kinds_of(track).items():
        mine, first = [p for p in places if name.startswith(p["kind"])], None
        for group in sorted({p["s"] // GROUP_M for p in mine}):
            here = [p for p in mine if p["s"] // GROUP_M == group]
            origin, extras = np.round(np.array(here[0]["at"]), 1), {"s0": min(p["s"] for p in here) - 5, "s1": max(p["s"] for p in here) + 5}
            called = f"cross_passage_{name}{tag}_{group * GROUP_M:.0f}"
            node = glb.again(called, origin, first, extras) if first else glb.node(called, origin, {material: (part.faces, part.uvs)}, extras)
            first = first or node
            # A door stands as far out as the train leaves room for, and the light on the walkway ends where that does.
            out = [p.get("deep", 1.0) if name == "door" else p.get("ledge", WALKWAY_M) / WALKWAY_M if name == "door_walkway_glow" else 1.0 for p in here]
            glb.copies(node, to_gltf(np.array([p["at"] for p in here]) - origin), np.array([turn_of(np.array(p["ahead"]) * (1, 1, name != "door")) for p in here]), np.array([(1.0, 1.0, v) for v in out]))
        print(f"{track} {name}: {len(mine)} places, {part.triangles} triangles each")


def check(places: list[dict]) -> None:
    for way in (1, -1):
        part = arrow(way)
        tip = max((p for f in part.faces for p in f if abs(p[2] - ARROW_Z) < 1e-6), key=lambda p: way * p[0])
        assert abs(tip[0] - way * TIP) < 1e-9, "an arrow's head is on the wrong end"
    for p in places:
        if p["kind"].startswith("arrow"):
            doors = [q for q in places if q["kind"] == "door" and q.get("track") == p.get("track")]
            nearest = min(doors, key=lambda d: abs(d["s"] - p["s"]))
            assert abs(abs(nearest["s"] - p["s"]) - 28.3) < 1.5, f"the plate at {p['s']:.0f} says 93 feet, its door is {abs(nearest['s'] - p['s']):.1f} m away"
            assert (nearest["s"] > p["s"]) == (p["kind"] == "arrow_north"), f"the arrow at {p['s']:.0f} points away from its nearest door"


def main() -> None:
    ask = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ask.add_argument("--out", type=Path, default=SF)
    ask.add_argument("--places", type=Path, default=PLACES)
    args = ask.parse_args()
    places = json.loads(args.places.read_text())
    check(places)
    write(places, args.out)


if __name__ == "__main__":
    main()
