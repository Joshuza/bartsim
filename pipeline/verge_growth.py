"""What grows on the verges beside the track that the lidar's crowns leave out: weeds and dry grass standing up from
the ground, and the shrubs that line the Ohlone Greenway.

  tools/lidar/.venv/bin/python pipeline/verge_growth.py [near_s34500 ...]     all near tiles, or those named
  tools/lidar/.venv/bin/python pipeline/verge_growth.py --check

Weeds   a flat painted verge read as carpet from the cab. Tufts stand where the painted ground is straw or green
        (pipeline/open_air_ground.py's surfaces), thickest at the edge of the ballast, where nobody mows.
Shrubs  the Cab Cam runs past shrubs and small trees up to the fence on one or both sides at nearly every point from
        s 32700 to 38600 (data/reference, red north). The lidar of 2018 finds a canopy over part of that
        strip only. The bare unpaved rest of it gets shrubs, in clumps. ASSUMED: their places and sizes; they reach
        about the deck's height, as in the film at s 34500, 36500 and 37000.
Trees   where the film has a wall of trees and the lidar's crowns have next to none (FILM_ROWS).
All three keep off streets, paths and buildings and out of the trains' way.

It also finds the lidar's crowns that cannot stand where the plan has them. The lidar took lorries, signs and lamps on
the freeways for crowns, and a row of trees stood across I-280. A crown whose trunk is on a freeway, or that
would come up through a deck, is left out. One on a street moves to the edge of it, up to MOVE_M, or is left out.
The lidar also took lamp posts, masts and signs for trees, and the port's stacked containers: a
thin crown that stands alone over bare ground on the aerial photo is left out, and so is every crown in the port's yards.
And it took overhead wires for rows of trees: returns high up with open air under them, over bare ground.
And the ground near the track is drawn banked to the rails (red_line_ground.Line.shape), up to 10 m off the lidar's, so
trees hung in the air or stood buried. Every crown stands on the ground as it is drawn, but for those behind
a retaining wall (open_air_walls.py), whose tops stay where the lidar has them: their leaves came through the concrete.
A crown more than half inside a house steps away from its wall.
Where the lidar was too thin for the plan to find most of the trees (pipeline/sparse_trees.py), the trees found since
stand with the plan's and take the place of the planned crowns inside them. All of the above holds for them too.
A stretch may have a survey read by hand from its lidar and the films (survey.json): its palms, the
true heights of its crowns or null for those that are none, and the utility poles the lidar's crowns stood for.

Reads  data/open_air/ground/<near tile>_classes.png, data/red_line/ground/<near tile>.npz, data/open_air/*/plan_s*.json, sparse_s*.json,
       lidar_s*.npz (for the photo's edges), aerial_s*.jpg, freeway.json, walls.json and survey.json, data/landmarks/paved_yards.json
Writes data/open_air/ground/<near tile>_growth.json, which blender/build_open_air.py plants:
       weeds [x, y, ground, height], shrubs {x, y, ground, height, radius, species, d_track},
       moved {"x y" of a planned tree: its new [x, y, ground], or null where it is left out} and poles, as a plan has them
"""
from __future__ import annotations

import functools
import json
import sys
from pathlib import Path

import numpy as np
import shapely
from PIL import Image, ImageDraw
from scipy import ndimage
from scipy.spatial import cKDTree

import open_air_data as oa
import parked_yards
import red_line_ground as rg
from drawn_surface import drawn_over
from open_air_ground import ASPHALT, CONCRETE, DRY, GRASS_VERGES, GREEN, LOT, OUT
from port_mouth_ground import drape, tile_triangles
import street_traffic
import yard_paving

WEEDS_M = (1.2, 26.0)  # they stand this far out from the track's bed
WEEDS_PER_M2 = {DRY: 0.40, GREEN: 0.22, LOT: 0.03}  # at the bed's edge, a quarter of it at the far end. ASSUMED
WEEDS_MOST = 900  # in a tile of 500 m
WEED_COVER_M = (0.05, 0.6)  # a surface a model draws this far over a tuft's foot covers it (pipeline/check_cover.py WEED_LOW_M, WEED_H)
WEED_H = (0.25, 0.95)  # wild oats and fennel stand 0.3 to 1.2 m (Calflora, Avena fatua; Foeniculum vulgare)
HIGH_M, HIGH_SHARE = 5.0, 0.35  # seen from a deck this far up, a third as many
# Where shrubs line the track: from, to, the share of the strip they fill, and the tallest. The Greenway, and the dry scrub before
# Richmond (Cab Cam at s 40400, 40736 and 40926). From s 40650 the track climbs to its viaduct, and the film's bushes reach
# up to the deck beside it. Then the side: 1 left, -1 right, 0 both; a run
# on one side stands on a bank, and its bushes grow as tall as they like up to its tallest. Between Daly City's yard and the viaduct the 2023 cab film
# (995 to 1012 s, about 100 m behind its own s there) has a thick green bank over the low wall on the right, and grass with a few
# low bushes on the left. A bank carries only the bushes a rider sees: its front, BANK_FRONT_M from the track, and
# BANK_APART_M from one to the next.
SHRUB_RUNS = ((32700.0, 39100.0, 0.9, np.inf, 0), (40400.0, 40650.0, 0.3, 3.5, 0), (40650.0, 41100.0, 0.75, np.inf, 0),
              (-1990.0, -1610.0, 0.8, 4.5, -1), (-1990.0, -1610.0, 0.3, 3.0, 1))
BANK_FRONT_M, BANK_APART_M = {-1: 14.0, 1: 21.0}, {-1: 3.6, 1: 12.0}
SHRUBS_M = (0.0, 15.0)  # the strip outside the trains' bed, past a shrub's own radius and SHRUB_CLEAR_M
SHRUB_CLEAR_M, SHRUB_STEP_M = 2.6, 2.2
# Trees in a divided road's planted median: one on each dark patch the aerial shows in the bed, as El Cerrito's
# 2006 San Pablo Avenue streetscape plan asked for median trees (archive.epa.gov/region9/eparecovery/web/pdf/spa-brochure-feb2010.pdf).
# The trees there are young and small, and the canopy test (far_trees.canopy) found 3 of the 15 or so one sees in the aerial on
# San Pablo by Del Norte: a tree is a patch darker than the bed's own grass instead.
MEDIAN_TREE_DARKER = 15  # ASSUMED: this much darker (of 255) than the bed's median brightness, and no bluer than green
MEDIAN_TREE_PX = 6  # ASSUMED: a patch this many pixels or more (about 0.5 m2 each) is a tree with its shadow, a smaller one a shrub
MEDIAN_TREE_APART_M = 5.0  # ASSUMED: patches closer than this are one tree and its shadow
MEDIAN_TREE_R = (1.2, 2.5)  # ASSUMED: a crown's radius, from the patch's area (shadow and all), kept within this
MEDIAN_TREE_TALL = 2.4  # ASSUMED: a young street tree stands about this many times its crown's radius
MEDIAN_TREE_STREETS = ("San Pablo Avenue",)  # trees on San Pablo only, as its plan asked; 7th St's medians have their palms
MEDIAN_TREE_NEAR_M = 20.0  # a median this close to one of those streets' mapped centre lines is theirs
SIGNAL_CLEAR_M = 20.0  # ASSUMED: no median tree this close to a traffic signal, so none hides one from a driver
SHRUB_H = (2.2, 1.5)  # the lowest, and how far the tallest may stand over the rail
# (from, to, side: 1 left, -1 right, kind). From the Cab Cam's frames at s 35000, 35500, 36000, 36500, 37000, 37500, 39000
# and 40000 (data/reference, red north). ASSUMED: how far each row runs, and the kind from its colour.
FILM_ROWS = ((34800, 35350, -1, "eucalyptus"), (34900, 35250, 1, "street"), (35350, 35700, -1, "street"), (35350, 35700, 1, "eucalyptus"),
             (35900, 36150, 1, "street"), (36350, 37250, -1, "eucalyptus"), (36950, 37150, 1, "street"), (37350, 37600, 1, "street"),
             (38800, 39080, -1, "street"), (38850, 39080, 1, "eucalyptus"), (39850, 40200, -1, "eucalyptus"), (39850, 40200, 1, "street"),
             (40680, 40800, 1, "street"), (40690, 40880, -1, "street"), (40960, 41080, -1, "street"))
BUS_M = 12.2  # a 40 ft bus, parked across its row
ROW_OUT_M, ROW_OVER_RAIL_M, ROW_SHARE = (3.0, 11.0), (2.0, 7.0), 0.11  # of the places on the shrubs' grid, about a tree every 6 m
# A post: this many times as tall as it is wide to one side, this tall, and this far from the next crown, with the photo
# light and not green within POST_LOOK_M of it. Set on two sheets of 40 crowns each, looked at one by one.
POST_SLIM, POST_MIN_H, POST_ALONE_M, POST_LOOK_M = 5.0, 6.0, 4.0, 2.0
BARE_LIGHT, LEAF_SHARE, LAWN = 85, 0.1, 4  # of 255: paving is lighter than this and a canopy darker; how much greener a lawn is than grey
# A wire: over 7 x 7 half-metre cells the returns are at the top or at the ground and almost none lie between. Set on the two
# known rows of wires at s 18300 to 18490 and looked at on a sheet of 40 more, none of them a tree.
WIRE_MIN_H, WIRE_CELLS = 7.0, 3
WIRE_HIGH, WIRE_BETWEEN = 0.75, (0.3, 0.72)  # of the crown's height: what counts as high, and as between
WIRE_FILLED, WIRE_SEEN, WIRE_EDGE = 0.03, 0.4, 0.15  # most of the high cells with a return between, least with ground seen under them, most of all cells between
WIRE_GREEN, WIRE_LIGHT = 0.02, 0.95  # on the photo: less green than this, and lighter than this part of the photo's middle tone
YARD_EDGE_M = 3.0  # containers stand up to the yards' outlines
BEHIND_M = 20.0  # a wall this near hides a tree's foot
EDGE_MIN_H = 1.0  # what shows over the wall must be this high to be drawn
EDGE_M, EDGE_DROP_M = 0.5, 0.7  # a crown within this of a wall, its foot this far below the wall's top, hangs down its front
HOUSE_SHARE, HOUSE_STEP_M = 0.5, 3.0  # a trunk stands at least this share of its crown's radius from a house's wall, if a step this long gets it there
FOOT_M = 0.3  # a foot no farther than this from the drawn ground stays; the root hides it
PALM_ROOM_M = 2.5  # a planned crown this near a surveyed palm is the palm
MOVE_M, KERB_M, ON_STREET_M = 4.0, 0.6, 0.3  # a trunk farther than ON_STREET_M onto a street moves to KERB_M off it
ROAD_EDGE_M, THROUGH_M = 0.5, 0.5  # a crown may reach this far over a deck's road before it counts as through it


@functools.cache
def freeways() -> tuple[shapely.Geometry, list[tuple[shapely.Geometry, np.ndarray]]]:
    """Where freeways lie on the ground, and each deck as its outline and its points."""
    rows = [c for p in sorted(oa.OUT.glob("*/freeway.json")) for c in json.loads(p.read_text())["carriageways"] if len(c["points"]) > 1]
    wide = [(c, shapely.LineString([q[:2] for q in c["points"]]).buffer(c["width"] / 2 + ROAD_EDGE_M, cap_style="flat")) for c in rows]
    decks = [(shape, np.array([q[:3] for q in c["points"]], float)) for c, shape in wide if c["bridge"]]
    return shapely.union_all([shape for c, shape in wide if not c["bridge"]]), decks


@functools.cache
def walls(line: rg.Line) -> list[tuple[shapely.Geometry, np.ndarray]]:
    """Each retaining wall as its line and its points (x, y, top). A bridge's parapets hold no land, so no tree stands on them."""
    rows = [w["points"] for p in sorted(oa.OUT.glob("*/walls.json")) for w in json.loads(p.read_text())["walls"]
            if len(w["points"]) > 1 and (line.measure(np.array(w["points"], float)[:, :2])[3] == "bridge").mean() < 0.5]
    return [(shapely.LineString([q[:2] for q in points]), np.array([(q[0], q[1], q[3]) for q in points], float)) for points in rows]


def wall_top(tree: dict, rails: cKDTree, held: list) -> float:
    """The top of the highest retaining wall between the tree and the nearest track, or minus infinity."""
    at = np.array([tree["x"], tree["y"]])
    sight = shapely.LineString([at, rails.data[rails.query(at)[1]][:2]])
    tops = [points[np.hypot(points[:, 0] - at[0], points[:, 1] - at[1]).argmin(), 2]
            for shape, points in held if shape.distance(shapely.Point(at)) < BEHIND_M and shape.intersects(sight)]
    return float(max(tops, default=-np.inf))


def on_the_wall(tree: dict, rails: cKDTree, held: list) -> list[float] | None:
    """A tree at a wall's edge whose lidar foot lies part way down the wall: its place on top (x, y, foot, height), or None.
    The lidar saw its crown right, so the top of the tree stays where it was."""
    top, at = wall_top(tree, rails, held), np.array([tree["x"], tree["y"]])
    if not np.isfinite(top) or tree["ground"] > top - EDGE_DROP_M:
        return None
    gap = min(shape.distance(shapely.Point(at)) for shape, _ in held)
    if gap > tree["radius"] + EDGE_M:
        return None
    way = at - rails.data[rails.query(at)[1]][:2]
    new = at + way / np.hypot(*way) * max(tree["radius"] - gap, 0.0)  # back until the crown clears the wall's face
    return [round(float(v), 2) for v in (*new, top, tree["ground"] + tree["height"] - top)]


def off_the_house(tree: dict, at: np.ndarray, houses: shapely.STRtree) -> np.ndarray | None:
    """The place the tree steps to from a house its crown stands half inside, None where it may stay or there is no room."""
    room = min(HOUSE_SHARE * tree["radius"], HOUSE_STEP_M)
    point = shapely.Point(at)
    near = [houses.geometries[i] for i in houses.query(point.buffer(room), predicate="intersects")]
    if not near:
        return None
    house = min(near, key=point.distance)
    edge = np.array(house.exterior.interpolate(house.exterior.project(point)).coords[0])
    way = (edge - at) if house.contains(point) else (at - edge)
    far = float(np.hypot(*way))
    if far < 1e-3 or (house.contains(point) and far > HOUSE_STEP_M):
        return None
    new = edge + way / far * room
    return new if all(house.distance(shapely.Point(new)) > 0.8 * room for house in houses.geometries[houses.query(shapely.Point(new).buffer(room))]) else None


def through_a_deck(tree: dict, decks: list, reach: float = 0.5) -> bool:
    """Whether the crown would come up through a road deck, or stands on one. reach: the share of its radius that counts."""
    at = shapely.Point(tree["x"], tree["y"])
    for shape, points in decks:
        if shape.distance(at) < reach * tree["radius"]:
            deck = points[np.hypot(points[:, 0] - tree["x"], points[:, 1] - tree["y"]).argmin(), 2]
            if tree["ground"] + tree["height"] > deck + THROUGH_M and tree["ground"] < deck + 1.5:
                return True
    return False


def off_the_decks(tree: dict, tile: "Tile", decks: list) -> list[float] | None:
    """The place (x, y, foot) a tree steps to from a road deck whose edge stands in its crown, None where there is no room."""
    at = shapely.Point(tree["x"], tree["y"])
    deck = min((shape for shape, _ in decks), key=at.distance)
    edge = np.array(deck.exterior.interpolate(deck.exterior.project(at)).coords[0])
    way = np.array(at.coords[0]) - edge
    new = edge + way / np.hypot(*way) * (tree["radius"] + 0.05)
    foot, on = float(tile.ground(*new)), tile.pixel(*new)
    clear = np.isfinite(foot) and on is not None and tile.classes[on] != ASPHALT and not shapely.contains_xy(tile.built, *new)
    if not clear or np.hypot(*(new - at.coords[0])) > MOVE_M or through_a_deck({**tree, "x": new[0], "y": new[1], "ground": foot}, decks, 1.0):
        return None
    return [round(float(v), 2) for v in (*new, foot)]


@functools.cache
def yards() -> shapely.Geometry:
    """Where the port's containers stand."""
    rings = json.loads((oa.OUT.parent / "landmarks" / "paved_yards.json").read_text())["port"]
    return shapely.union_all([shapely.Polygon(ring).buffer(YARD_EDGE_M) for ring in rings])


def posts(trees: list[dict], photo: np.ndarray, box: tuple, alone_m: float = POST_ALONE_M) -> set[str]:
    """The planned trees that are lamp posts, masts or signs. photo: the aerial over box (x0, y0, x1, y1), north row first.
    alone_m: how far from the next tree one must stand to be taken for a post."""
    if len(trees) < 2:
        return set()
    at = np.array([(t["x"], t["y"]) for t in trees])
    alone = cKDTree(at).query(at, k=2)[0][:, 1] > alone_m
    scale = photo.shape[1] / (box[2] - box[0])  # pixels a metre
    out, look = set(), round(POST_LOOK_M * scale)
    for t in (t for t, a in zip(trees, alone) if a and t["height"] > max(POST_MIN_H, POST_SLIM * t["radius"])):
        c, r = int((t["x"] - box[0]) * scale), int((box[3] - t["y"]) * photo.shape[0] / (box[3] - box[1]))
        under = photo[max(0, r - look):r + look + 1, max(0, c - look):c + look + 1].reshape(-1, 3).astype(float)
        if not len(under):
            continue
        light, (red, green, blue) = under.mean(axis=1), under.mean(axis=0)
        leafy = ((light < BARE_LIGHT) & (under[:, 1] >= under[:, 0] - 1)).mean()
        if np.percentile(light, 20) > BARE_LIGHT and leafy < LEAF_SHARE and green - max(red, blue) < LAWN:
            out.add(f"{t['x']} {t['y']}")
    return out


def wires(trees: list[dict], grid: dict[str, np.ndarray], photo: np.ndarray, box: tuple) -> set[str]:
    """The planned trees that are overhead wires. grid: the lidar's half-metre grids dsm, low and ground_n from near_box on, south row
    first; photo: the aerial over box (x0, y0, x1, y1), north row first."""
    out, shape, look = set(), grid["dsm"].shape, WIRE_CELLS
    down, across = photo.shape[0] / (box[3] - box[1]), photo.shape[1] / (box[2] - box[0])  # pixels a metre
    middle, reach = np.median(photo[::7, ::7].astype(float).sum(2)), round(POST_LOOK_M * across)
    for t in (t for t in trees if t["height"] >= WIRE_MIN_H):
        c, r = (int((t[k] - edge) / 0.5) for k, edge in zip("xy", grid["near_box"][:2]))
        if not (2 * look < c < shape[1] - 2 * look and 2 * look < r < shape[0] - 2 * look):
            continue
        cells = np.s_[r - look:r + look + 1, c - look:c + look + 1]
        top, low = ((grid[k][cells] - t["ground"]) / t["height"] for k in ("dsm", "low"))
        high, between = top > WIRE_HIGH, lambda v: (v > WIRE_BETWEEN[0]) & (v < WIRE_BETWEEN[1])
        if not high.any() or between(low)[high].mean() >= WIRE_FILLED or (grid["ground_n"][cells][high] > 0).mean() <= WIRE_SEEN or between(top).mean() >= WIRE_EDGE:
            continue
        x, y = int((t["x"] - box[0]) * across), int((box[3] - t["y"]) * down)
        under = photo[max(y - reach, 0):y + reach + 1, max(x - reach, 0):x + reach + 1].reshape(-1, 3)
        if not len(under):
            continue
        red, green, blue = under.mean(axis=0)
        light = red + green + blue
        if (2 * green - red - blue) / light < WIRE_GREEN and light > WIRE_LIGHT * middle:
            out.add(f"{t['x']} {t['y']}")
    return out


def drawn_streets(classes: np.ndarray, box: np.ndarray, streets: Path) -> np.ndarray:
    """The painted classes with the streets' asphalt as pipeline/street_surfaces.py lays it put in as ASPHALT. The paint
    draws each street at its kind's width; the laid asphalt is wider past houses and at its rounded corners, and 94 of the
    plans' crowns stood on it."""
    if not streets.exists():
        return classes
    d = np.load(streets)
    h, w = classes.shape
    scale = np.array([w / (box[2] - box[0]), h / (box[3] - box[1])])
    mask = Image.new("1", (w, h))
    draw = ImageDraw.Draw(mask)
    for tri in d["road_v"][d["road_t"]][..., :2]:
        draw.polygon([((x - box[0]) * scale[0], (box[3] - y) * scale[1]) for x, y in tri], fill=1)
    return np.where(np.asarray(mask), ASPHALT, classes).astype(classes.dtype)


def drawn_ground(tile: dict, mouth: Path):
    """ground(places) or ground(x, y): the height of the triangles the tile draws there, NaN where it draws none. A surface laid
    through the tile's points alone ran straight over the cuts and the mouths, and tufts hung up to 11 m in the air."""
    pieces = np.load(mouth) if mouth.exists() else {"gone": [], "ground_v": np.zeros((0, 3)), "ground_t": np.zeros((0, 3), int)}
    tris, _ = tile_triangles(tile, pieces)
    tree = shapely.STRtree(shapely.polygons(tris[:, :, :2]))

    def ground(*at):  # noqa: ANN002, ANN202
        xy = np.column_stack(at)
        return drape(tris, xy, tree).reshape(np.shape(at[0]) if len(at) == 2 else len(xy))
    return ground


def key(tree: dict) -> str:
    return f"{tree['x']} {tree['y']}"


def both(planned: list[dict], hidden: list[dict]) -> list[dict]:
    """The planned crowns whose middle is in none of the hidden ones, and the hidden ones."""
    at = np.array([(t["x"], t["y"], t["radius"]) for t in hidden]).reshape(-1, 3)
    return [t for t in planned if not (np.hypot(at[:, 0] - t["x"], at[:, 1] - t["y"]) < at[:, 2]).any()] + hidden


class Tile:
    """One near tile's painted surfaces and its ground, with the crowns and buildings that already stand on it."""

    def __init__(self, name: str) -> None:
        g = np.load(rg.OUT / f"{name}.npz")
        self.name, self.box = name, g["box"]
        self.classes = drawn_streets(np.asarray(Image.open(OUT / f"{name}_classes.png")) // 40, g["box"], rg.OUT / f"{name}_streets.npz")
        self.ground = drawn_ground(g, rg.OUT / f"{name}_mouth.npz")
        paths = [p for p in sorted(oa.OUT.glob(f"*/plan_{name.removeprefix('near_')}.json")) if p.parent.name != "glen_park"]
        plans = [json.loads(p.read_text()) for p in paths]
        hidden = [json.loads(p.with_name(p.name.replace("plan", "sparse", 1)).read_text()) for p in paths]
        rows = [both(q["trees"], h) for q, h in zip(plans, hidden)]
        self.trees = [t for row in rows for t in row]
        self.hidden = [t for h in hidden for t in h]
        self.replaced = {key(t) for q in plans for t in q["trees"]} - {key(t) for t in self.trees}
        self.not_trees = {key(t) for t in self.trees if shapely.contains_xy(yards(), t["x"], t["y"])}
        for path, row in zip(paths, rows):
            self.not_trees |= posts(row, *seen_from_above(path)) | wires(row, half_metre_grid(path), *seen_from_above(path))
        surveys = [json.loads(p.with_name("survey.json").read_text()) for p in paths if p.with_name("survey.json").exists()]
        self.survey = {"palms": [p for q in surveys for p in q["palms"]], "heights": {k: h for q in surveys for k, h in q["heights"].items()}, "poles": [p for q in surveys for p in q["poles"]]}
        self.crowns = np.array([(t["x"], t["y"], t["radius"]) for t in self.trees]).reshape(-1, 3)
        self.span = (min(q["s0"] for q in plans), max(q["s1"] for q in plans)) if plans else None
        self.built = shapely.union_all([shapely.Polygon(b["outline"]).buffer(0.6) for q in plans for b in q["buildings"] if len(b.get("outline", ())) > 2])
        shapely.prepare(self.built)
        self.houses = shapely.STRtree([shapely.make_valid(shapely.Polygon(b["outline"])) for q in plans for b in q["buildings"] if len(b.get("outline", ())) > 2])

    @property
    def cell(self) -> np.ndarray:
        """Metres down and across one pixel of the surfaces: they are taller than wide."""
        h, w = self.classes.shape
        return np.array([(self.box[3] - self.box[1]) / h, (self.box[2] - self.box[0]) / w])

    def places(self, rows: np.ndarray, cols: np.ndarray) -> np.ndarray:
        return np.column_stack([self.box[0] + (cols + 0.5) * self.cell[1], self.box[3] - (rows + 0.5) * self.cell[0]])

    def pixel(self, x: float, y: float) -> tuple[int, int] | None:
        """The row and column a place lies in, or None off the tile."""
        r, c = int((self.box[3] - y) // self.cell[0]), int((x - self.box[0]) // self.cell[1])
        return (r, c) if 0 <= r < self.classes.shape[0] and 0 <= c < self.classes.shape[1] else None


def weeds(tile: Tile, line: rg.Line, rng: np.random.Generator, covered=None) -> list[list[float]]:
    """Tufts on the straw and green of the painted ground. covered(feet) says which stand under something a model
    draws there (drawn_surface.drawn_over): roads on the ground, banks, platforms and trackbeds, which the painted
    classes do not know of; those are left out after the draw, so the shrubs' draws stay as they were."""
    rows, cols = np.nonzero(np.isin(tile.classes, list(WEEDS_PER_M2)))
    xy = tile.places(rows, cols)
    near = line.tree.query(xy, distance_upper_bound=WEEDS_M[1] + 40)[0] < np.inf
    rows, cols, xy = rows[near], cols[near], xy[near]
    s, off, outside, kind, rail = line.measure(xy)
    for s0, s1, l0, l1 in GRASS_VERGES:  # grass between two pairs of tracks, where nothing counts as outside; covered() keeps it off the beds
        outside = np.where((s >= s0) & (s < s1) & (off > l0) & (off < l1), np.maximum(outside, WEEDS_M[0] + 0.1), outside)
    ok = (outside > WEEDS_M[0]) & (outside < WEEDS_M[1]) & (kind != "tunnel") & (s >= tile.span[0]) & (s < tile.span[1])
    rows, cols, xy, outside, rail = rows[ok], cols[ok], xy[ok], outside[ok], rail[ok]
    ground = tile.ground(xy)
    share = np.array([WEEDS_PER_M2.get(int(c), 0) for c in tile.classes[rows, cols]]) * tile.cell.prod()
    share *= 1 - 0.75 * (outside - WEEDS_M[0]) / (WEEDS_M[1] - WEEDS_M[0])
    share *= np.where(rail - ground > HIGH_M, HIGH_SHARE, 1.0)
    share *= min(1.0, WEEDS_MOST / max(share.sum(), 1e-6))
    take = (rng.uniform(size=len(xy)) < share) & np.isfinite(ground)
    take[take] = ~shapely.contains_xy(tile.built, xy[take])
    xy = xy[take] + rng.uniform(-0.5, 0.5, (take.sum(), 2)) * tile.cell[::-1]
    tall = rng.uniform(*WEED_H, len(xy)) * np.where(rng.uniform(size=len(xy)) < 0.12, 1.5, 1.0)
    out = np.column_stack([xy, ground[take], tall])
    if covered is not None:
        out = out[~covered(out[:, :3])]
    return [[round(float(v), 2) for v in row] for row in out]


def shrubs(tile: Tile, line: rg.Line, rng: np.random.Generator) -> list[dict]:
    """Candidates on a loose grid along SHRUB_RUNS and FILM_ROWS, kept where the ground is unpaved and nothing stands."""
    if not any(run[0] < tile.span[1] and run[1] > tile.span[0] for run in (*SHRUB_RUNS, *FILM_ROWS)):
        return []
    down, across = (max(1, round(SHRUB_STEP_M / c)) for c in tile.cell)
    rows, cols = (a.ravel() for a in np.mgrid[0:tile.classes.shape[0]:down, 0:tile.classes.shape[1]:across])
    xy = tile.places(rows, cols) + rng.uniform(-0.45, 0.45, (len(rows), 2)) * SHRUB_STEP_M
    clumps = ndimage.gaussian_filter(rng.normal(size=tile.classes.shape), 9 / tile.cell)[rows, cols]
    s, off, outside, kind, rail = line.measure(xy)
    thick, tallest, on_bank = np.zeros(len(s), bool), np.full(len(s), np.inf), np.zeros(len(s), int)
    for s0, s1, share, most, side in SHRUB_RUNS:
        run = (s >= s0) & (s < s1) & (off * side >= 0) & (np.abs(off) < BANK_FRONT_M.get(side, np.inf))
        thick |= run & (clumps > np.quantile(clumps, 1 - share))
        tallest[run], on_bank[run] = most, side
    row = in_film_row(s, off)
    tree = (row != "") & (outside > ROW_OUT_M[0]) & (outside < ROW_OUT_M[1]) & (rng.uniform(size=len(s)) < ROW_SHARE)
    ok = (thick | tree) & (outside < SHRUBS_M[1] + 5) & (kind != "tunnel") & (s >= tile.span[0]) & (s < tile.span[1])
    paved = np.isin(tile.classes, (ASPHALT, CONCRETE))
    to_paving = ndimage.distance_transform_edt(~paved, sampling=tile.cell)
    crowns = cKDTree(tile.crowns[:, :2]) if len(tile.crowns) else None
    out = []
    roads, decks = freeways()
    for (x, y), away, up, tall, most, bank in zip(xy[ok], outside[ok], rail[ok], np.where(tree, row, "")[ok], tallest[ok], on_bank[ok]):
        ground = float(tile.ground(x, y))
        if not np.isfinite(ground):
            continue
        top = most if bank else min(max(SHRUB_H[0] + 1, up - ground + SHRUB_H[1]), most)
        height = max(up - ground, 0) + rng.uniform(*ROW_OVER_RAIL_M) + 2 if tall else rng.uniform(SHRUB_H[0], top)
        radius = min(height * rng.uniform(0.2, 0.28), 3.6) if tall else min(height * rng.uniform(0.36, 0.55), 3.2)
        on = tile.pixel(x, y)
        if on is None or to_paving[on] < 0.4 * radius or not radius + SHRUB_CLEAR_M < away < SHRUBS_M[1] + radius or tile.built.distance(shapely.Point(x, y)) < (1.5 if bank else 0.8) * radius:
            continue
        if crowns is not None and crowns.query((x, y))[0] < 0.8 * tile.crowns[crowns.query((x, y))[1], 2]:
            continue
        if rg_in_station(line, x, y, radius) or shapely.contains_xy(roads, x, y):
            continue
        if through_a_deck({"x": x, "y": y, "ground": ground, "height": height, "radius": radius}, decks, 1.0):
            continue
        if bank and any(np.hypot(b["x"] - x, b["y"] - y) < BANK_APART_M[bank] for b in out):
            continue
        out.append({"x": round(float(x), 2), "y": round(float(y), 2), "ground": round(ground, 2), "height": round(float(height), 2),
                    "radius": round(float(radius), 2), "species": tall or "hedge", "d_track": round(float(line.tree.query((x, y))[0]), 1)})
    return out


def moved(tile: Tile, ground_roads: shapely.Geometry, decks: list, rails: cKDTree, held: list = ()) -> dict[str, list[float] | None]:
    """The planned trees that stand on a road or off the drawn ground: their new places, or None for those left out."""
    street = tile.classes == ASPHALT
    onto, edge = ndimage.distance_transform_edt(street, sampling=tile.cell, return_indices=True)  # how far in from the street's edge, and where that is
    near = [d for d in decks if d[0].intersects(shapely.box(*tile.box).buffer(20))]
    held = [w for w in held if w[0].intersects(shapely.box(*tile.box).buffer(BEHIND_M))]
    out = {}
    for t in tile.trees:
        name = f"{t['x']} {t['y']}"
        if name in tile.not_trees or shapely.contains_xy(ground_roads, t["x"], t["y"]) or through_a_deck(t, near):
            out[name] = None
            continue
        if through_a_deck(t, near, 1.0):
            out[name] = off_the_decks(t, tile, near)
            continue
        if edge_place := on_the_wall(t, rails, held):
            out[name] = edge_place if edge_place[3] >= EDGE_MIN_H else None
            continue
        on = tile.pixel(t["x"], t["y"])
        if on is None or onto[on] <= ON_STREET_M:
            place = off_the_house(t, np.array([t["x"], t["y"]]), tile.houses)
            to = None if place is None else tile.pixel(*place)
            at = (t["x"], t["y"]) if to is None or onto[to] > 0 else tuple(round(float(v), 2) for v in place)
            foot = float(tile.ground(*at))  # not a number off the tile's ground
            tall = {**t, "ground": foot, "height": t["ground"] + t["height"] - foot}
            if t["ground"] - foot > FOOT_M and (edge_place := on_the_wall(tall, rails, held)) and edge_place[:2] != [t["x"], t["y"]]:  # its trunk against the wall, over drawn ground that falls away
                out[name] = edge_place if edge_place[3] >= EDGE_MIN_H else None
            elif t["ground"] - foot > FOOT_M and wall_top(t, rails, held) > foot + FOOT_M:  # behind a wall it keeps its top, and its foot reaches the ground
                out[name] = [*at, round(foot, 2), round(t["ground"] + t["height"] - foot, 2)]
            elif abs(foot - t["ground"]) > FOOT_M or at != (t["x"], t["y"]):
                out[name] = [*at, round(foot if np.isfinite(foot) else t["ground"], 2)]
            continue
        to = tile.places(edge[0][on], edge[1][on])[0]
        way = to - (t["x"], t["y"])
        far = float(np.hypot(*way))
        new = to + way / far * KERB_M
        fits = far <= MOVE_M and not shapely.contains_xy(tile.built, *new) and not shapely.contains_xy(ground_roads, *new)
        foot = float(tile.ground(*new))
        out[name] = [round(float(v), 2) for v in (*new, foot if np.isfinite(foot) else t["ground"])] if fits else None
    return out


def surveyed(tile: Tile, grown: dict, line: rg.Line) -> dict:
    """What grows on a tile with its stretch's survey put in: the crowns' heights, the palms and the poles."""
    palms, heights, poles = (tile.survey[k] for k in ("palms", "heights", "poles"))
    places = dict(grown["moved"])
    for t in tile.trees:
        key = f"{t['x']} {t['y']}"
        to = places.get(key, [t["x"], t["y"], t["ground"]])
        if to is None or not (palms or key in heights):
            continue
        if any(abs(t["x"] - p["x"]) < PALM_ROOM_M and abs(t["y"] - p["y"]) < PALM_ROOM_M for p in palms):
            places[key] = None
        elif key in heights:
            places[key] = None if heights[key] is None else [*to[:3], heights[key]]
    here = lambda rows: [p for p in rows if tile.span[0] <= line.measure(np.array([[p["x"], p["y"]]]))[0][0] < tile.span[1]]  # noqa: E731
    planted = [{**{k: p[k] for k in ("x", "y", "ground", "height", "radius")}, "species": "washingtonia robusta", "d_track": round(abs(p["left"]), 1)} for p in here(palms)]
    return {**grown, "shrubs": grown["shrubs"] + planted, "moved": places, "poles": here(poles)}


def on_a_bus(x: float, y: float, radius: float) -> bool:
    """Whether a crown touches a yard's row of parked buses: the lidar saw the real buses there and they read as trees."""
    return any(shapely.LineString([first, last]).distance(shapely.Point(x, y)) < BUS_M / 2 + radius for _, first, last, *_ in parked_yards.ROWS)


def with_hidden(tile: Tile, grown: dict) -> dict:
    """What grows on a tile with the trees the plan missed among its shrubs, each where moved() put it, and the planned crowns they replace gone.
    An assumed hedge that would touch one is left out: it stood in for them, and both together cost 1 ms a frame at s 38450."""
    places, hidden = grown["moved"], {key(t) for t in tile.hidden}
    stand = [(t, places.get(key(t), [t["x"], t["y"], t["ground"]])) for t in tile.hidden]
    planted = [{**t, "x": to[0], "y": to[1], "ground": to[2], "height": to[3] if len(to) > 3 else t["height"]} for t, to in stand if to is not None and not on_a_bus(*to[:2], t["radius"])]
    at = np.array([(t["x"], t["y"], t["radius"]) for t in planted]).reshape(-1, 3)
    clear = [t for t in grown["shrubs"] if t["species"] != "hedge" or (np.hypot(at[:, 0] - t["x"], at[:, 1] - t["y"]) >= at[:, 2] + t["radius"]).all()]
    return {**grown, "shrubs": clear + planted, "moved": {**{k: to for k, to in places.items() if k not in hidden}, **dict.fromkeys(sorted(tile.replaced))}}


def in_film_row(s: np.ndarray, off: np.ndarray) -> np.ndarray:
    """The kind of tree the film shows at each place, or an empty string."""
    out = np.full(len(s), "", dtype="<U12")
    for s0, s1, side, kind in FILM_ROWS:
        out[(s >= s0) & (s < s1) & (np.sign(off) == side)] = kind
    return out


def rg_in_station(line: rg.Line, x: float, y: float, radius: float) -> bool:
    from open_air_plan import in_station  # noqa: PLC0415  (it reads every plan input, which the check does not need)
    return bool(in_station(line, [[x, y]], pad=radius)[0])


def check() -> None:
    """A straight track along y = 50 over a field with a path: weeds on the straw only, clear of the trains."""
    line = type("Line", (), {})()
    at = np.column_stack([np.arange(0, 101.0), np.full(101, 50.0)])
    line.tree = cKDTree(at)
    line.measure = lambda xy: (xy[:, 0], xy[:, 1] - 50, np.maximum(np.abs(xy[:, 1] - 50) - 3, 0), np.full(len(xy), "at_grade"), np.full(len(xy), 1.0))
    tile = Tile.__new__(Tile)
    tile.name, tile.box, tile.span = "near_s0", np.array([0.0, 0.0, 100.0, 100.0]), (0.0, 100.0)
    tile.classes = np.full((125, 200), DRY, np.uint8)  # 0.8 m by 0.5 m, as the real ones are taller than wide
    tile.classes[:37] = CONCRETE  # y over 70
    tile.ground, tile.crowns = (lambda x, y=None: np.zeros(len(x)) if y is None else 0.0), np.zeros((0, 3))
    tile.built = shapely.box(0, 0, 20, 45)
    out = np.array(weeds(tile, line, np.random.default_rng(1)))
    assert len(out) > 200 and out[:, 1].max() < 70.5 and (np.abs(out[:, 1] - 50) > 3.5).all(), "off the path and the track"
    assert not ((out[:, 0] < 19) & (out[:, 1] < 44)).any(), "none in a house"
    kept = np.array(weeds(tile, line, np.random.default_rng(1), lambda feet: feet[:, 0] > 50))
    assert len(kept) and kept[:, 0].max() <= 50 and np.allclose(kept, out[out[:, 0] <= 50]), "a covered tuft is left out and no other moves"
    assert (np.abs(out[:, 1] - 50) < 8).sum() / 10 > (out[:, 1] < 35).sum() / 12, "thickest beside the track"
    import tempfile  # noqa: PLC0415
    # Two cells 10 m wide on a slope up to x = 20, the second dug out to a cut 9 m deep by its mouth's piece.
    slope = {"verts": np.array([[x, y, x / 2] for x in (0, 10, 20) for y in (0, 10)], float), "faces": np.array([[0, 2, 3, 1], [2, 4, 5, 3]])}
    with tempfile.TemporaryDirectory() as folder:
        assert np.allclose(drawn_ground(slope, Path(folder) / "none.npz")(15.0, 4.0), 7.5)
        np.savez(Path(folder) / "mouth.npz", gone=np.array([1]), ground_v=np.array([[10, 0, -4], [20, 0, -4], [20, 10, -4], [10, 10, -4]], float), ground_t=np.array([[0, 1, 2], [0, 2, 3]]))
        dug = drawn_ground(slope, Path(folder) / "mouth.npz")
        assert np.allclose(dug(np.array([[4.0, 3.0], [15.0, 4.0]])), [2, -4]) and np.isnan(dug(30.0, 4.0)), "a tuft in the cut stands on its floor"
    with tempfile.TemporaryDirectory() as folder:  # a laid street wider than its paint counts as a street
        laid = Path(folder) / "near_s0_streets.npz"
        np.savez(laid, road_v=np.array([[0.0, 60.0, 0.0], [100.0, 60.0, 0.0], [100.0, 66.0, 0.0], [0.0, 66.0, 0.0]]), road_t=np.array([[0, 1, 2], [0, 2, 3]]))
        got = drawn_streets(np.full((125, 200), DRY, np.uint8), tile.box, laid)
    assert got[tile.pixel(50.0, 63.0)] == ASPHALT and got[tile.pixel(50.0, 58.0)] == DRY and got[tile.pixel(50.0, 68.0)] == DRY, "the laid asphalt is a street"
    # A street along y = 70.4 to 80 and a freeway along y = 90: a crown at the street's edge moves off it, one in the
    # middle of the freeway is left out, and one under a deck stays unless it would come up through it.
    tile.classes[:] = DRY
    tile.classes[25:37] = ASPHALT
    tree = lambda y, height=6.0: {"x": 50.0, "y": y, "ground": 0.0, "height": height, "radius": 2.0}  # noqa: E731
    tile.trees = [tree(72.5), tree(90.0), tree(60.0), tree(30.0), tree(31.0, 12.0), {**tree(56.0), "ground": 4.0}]  # the last on ground that is drawn 4 m lower
    tile.not_trees, tile.houses = set(), shapely.STRtree([])
    deck = (shapely.box(0, 25, 100, 35), np.array([[x, 30.0, 8.0] for x in range(0, 101, 5)]))
    got = moved(tile, shapely.box(0, 85, 100, 95), [deck], line.tree)
    assert set(got) == {"50.0 72.5", "50.0 90.0", "50.0 31.0", "50.0 56.0"} and got["50.0 90.0"] is None and got["50.0 31.0"] is None, got
    assert 68.5 < got["50.0 72.5"][1] < 70.4 and got["50.0 72.5"][2] == 0.0, got
    planned, tile.trees = tile.trees, [tree(36.0, 12.0), tree(36.1)]  # half a crown's width from the deck: one taller than it, one that stays under it
    beside = moved(tile, shapely.box(0, 85, 100, 95), [deck], line.tree)
    assert beside == {"50.0 36.0": [50.0, 37.05, 0.0]}, f"only the tall one steps clear of the deck: {beside}"
    tile.trees = planned
    assert got["50.0 56.0"] == [50.0, 56.0, 0.0], f"it stands on the drawn ground: {got}"
    tile.survey = {"palms": [{"x": 50.5, "y": 61.0, "ground": 0.0, "height": 12.0, "radius": 1.6, "left": 11.0}],
                   "heights": {"50.0 30.0": 2.5, "50.0 56.0": None}, "poles": [{"x": 10.0, "y": 70.0}, {"x": 150.0, "y": 70.0}]}
    known = surveyed(tile, {"weeds": [], "shrubs": [], "moved": got}, line)
    assert known["moved"]["50.0 30.0"] == [50.0, 30.0, 0.0, 2.5] and known["moved"]["50.0 56.0"] is None, "a crown takes its surveyed height or goes"
    assert known["moved"]["50.0 60.0"] is None and known["moved"]["50.0 90.0"] is None and len(known["shrubs"]) == 1, "the palm takes the crown's place"
    assert known["poles"] == [{"x": 10.0, "y": 70.0}], "only the tile's own poles"
    hidden = [{**tree(60.0), "radius": 3.0}, tree(62.0), tree(20.0)]
    planned = [tree(61.0), tree(66.0)]
    tile.hidden, tile.replaced = hidden, {key(planned[0])}
    assert both(planned, hidden) == [planned[1], *hidden], "a planned crown inside a found one gives way"
    hedges = [{**tree(y), "species": kind} for y, kind in ((63.0, "hedge"), (63.5, "street"), (90.0, "hedge"))]  # against the first tree, and one clear of them all
    (_, (bus_x, bus_y), *_), = parked_yards.ROWS
    assert on_a_bus(bus_x, bus_y + 5, 1.3) and not on_a_bus(bus_x, bus_y + 9, 1.3), "no tree in a parked bus"
    grown = with_hidden(tile, {"shrubs": hedges, "moved": {"50.0 62.0": None, "50.0 20.0": [50.0, 21.0, 0.5], "50.0 66.0": [50.0, 67.0, 0.0]}})
    assert grown["moved"] == {"50.0 66.0": [50.0, 67.0, 0.0], "50.0 61.0": None}, "the plan's crowns only"
    assert [(t["y"], t["ground"]) for t in grown["shrubs"]] == [(63.5, 0.0), (90.0, 0.0), (60.0, 0.0), (21.0, 0.5)], "planted where moved() put them, or left out"
    wall = lambda top: [(shapely.LineString([(0, 54), (100, 54)]), np.array([[x, 54.0, top] for x in range(0, 101, 2)]))]  # noqa: E731
    behind = moved(tile, shapely.box(0, 85, 100, 95), [deck], line.tree, wall(4.3))["50.0 56.0"]
    assert behind == [50.0, 56.0, 0.0, 10.0], f"behind a wall its foot reaches the ground and its top stays: {behind}"
    planned, tile.trees = tile.trees, [{**tree(54.5), "ground": 4.0}]  # at the wall's edge by the lidar, but the drawn ground is 4 m lower
    assert moved(tile, shapely.box(0, 85, 100, 95), [deck], line.tree, wall(4.3)) == {"50.0 54.5": [50.0, 56.0, 4.3, 5.7]}, "on top of the wall, not down its front"
    tile.trees = planned
    house = shapely.STRtree([shapely.box(40, 20, 60, 29)])  # a house south of y = 29: a crown of 2 m at y = 29.2 steps to 30
    assert off_the_house(tree(29.2), np.array([50.0, 29.2]), house).round(2).tolist() == [50.0, 30.0], "off the wall"
    assert off_the_house(tree(28.5), np.array([50.0, 28.5]), house).round(2).tolist() == [50.0, 30.0], "out of the house"
    assert off_the_house(tree(33.0), np.array([50.0, 33.0]), house) is None, "one clear of it stays"
    at_edge = {**tree(54.5), "ground": 1.0}  # half a metre behind a wall 4.3 m high, its foot 1 m up the wall
    assert on_the_wall(at_edge, line.tree, wall(4.3)) == [50.0, 56.0, 4.3, 2.7], "on top, clear of the face, its tip as high as before"
    assert on_the_wall({**at_edge, "y": 58.0}, line.tree, wall(4.3)) is None, "not one well behind the wall"


def check_posts() -> None:
    """On a photo of paving with a dark canopy and a lawn, only the thin shape that stands alone on the paving is a post."""
    photo = np.full((100, 100, 3), 110, np.uint8)
    photo[:, :30] = (50, 60, 50)  # a canopy, west of x = 30
    photo[:, 70:] = (95, 110, 80)  # a lawn, east of x = 70
    shape = lambda x, y, height, radius: {"x": x, "y": y, "ground": 0.0, "height": height, "radius": radius}  # noqa: E731
    trees = [shape(50.0, 50.0, 14.0, 1.2), shape(15.0, 50.0, 14.0, 1.2), shape(85.0, 50.0, 14.0, 1.2), shape(50.0, 20.0, 8.0, 3.0),
             shape(50.0, 80.0, 14.0, 1.2), shape(52.0, 80.0, 14.0, 1.2)]
    assert posts(trees, photo, (0.0, 0.0, 100.0, 100.0)) == {"50.0 50.0"}, "not the canopy, the lawn, the wide crown or the pair"
    assert posts(trees, photo, (0.0, 0.0, 100.0, 100.0), 0.0) == {"50.0 50.0", "50.0 80.0", "52.0 80.0"}, "the pair too where a row can be posts"


def check_wires() -> None:
    """Two shapes 12 m up over paving: one with nothing under it is a wire, one filled half way up is a tree; a wire over a lawn stays."""
    flat = lambda v: np.full((200, 200), v, np.float32)  # noqa: E731
    grid = {"dsm": flat(0.0), "low": flat(0.0), "ground_n": flat(1.0), "near_box": np.array([0.0, 0.0, 100.0, 100.0])}
    photo = np.full((200, 200, 3), 110, np.uint8)
    photo[:, 150:] = (95, 115, 80)  # a lawn, east of x = 75
    for x in (25, 50, 85):
        grid["dsm"][98:103, 2 * x - 6:2 * x + 7] = 12.0
    grid["low"][98:103, 94:107] = 6.0
    trees = [{"x": float(x), "y": 50.0, "ground": 0.0, "height": 12.0, "radius": 2.0} for x in (25, 50, 85)]
    assert wires(trees, grid, photo, (0.0, 0.0, 100.0, 100.0)) == {"25.0 50.0"}, wires(trees, grid, photo, (0.0, 0.0, 100.0, 100.0))


def seen_from_above(plan: Path) -> tuple[np.ndarray, tuple]:
    """The aerial photo a plan was made with, and the box it covers."""
    photo = Image.open(plan.with_name(plan.name.replace("plan_", "aerial_").replace(".json", ".jpg")))
    return np.asarray(photo.convert("RGB")), np.load(plan.with_name(plan.name.replace("plan_", "lidar_").replace(".json", ".npz")))["mid_box"]


def half_metre_grid(plan: Path) -> dict[str, np.ndarray]:
    """The lidar's half-metre grids a plan was made with."""
    grid = np.load(plan.with_name(plan.name.replace("plan_", "lidar_").replace(".json", ".npz")))
    return {k: grid[k] for k in ("dsm", "low", "ground_n", "near_box")}


def glen_park() -> None:
    """Leaves out Glen Park's false trees; its own models plant the rest (build_above_ground.py). Posts need not stand alone
    there: the lamps and barrier of I-280 and the rail of a bridge make rows of thin shapes 2 m apart."""
    for plan in sorted((oa.OUT / "glen_park").glob("plan_s*.json")):
        trees = json.loads(plan.read_text())["trees"]
        out = posts(trees, *seen_from_above(plan), alone_m=0.0)
        (OUT / f"glen_park_{plan.stem.removeprefix('plan_')}_growth.json").write_text(json.dumps({"weeds": [], "shrubs": [], "moved": dict.fromkeys(sorted(out))}) + "\n")
        print(f"  glen_park {plan.stem}: {len(out)} of {len(trees)} crowns are posts")


def median_trees(tile: Tile, line: rg.Line, signals: np.ndarray, streets_with_trees: shapely.Geometry) -> list[dict]:
    """A tree on each dark patch the aerial shows inside the tile's planted medians (pipeline/street_surfaces.py), where no
    crown stands already and no traffic signal is near. signals: their (x, y); streets_with_trees: where the medians may have trees."""
    streets = rg.OUT / f"{tile.name}_streets.npz"
    d = np.load(streets) if streets.exists() else {}
    if "bed_v" not in d or not len(d["bed_t"]):
        return []
    beds = d["bed_v"][d["bed_t"]]
    photo = np.asarray(Image.open(rg.OUT / f"{tile.name}.naip.jpg").convert("RGB"))
    box, (rows, cols) = tile.box, photo.shape[:2]
    scale = np.array([cols / (box[2] - box[0]), rows / (box[3] - box[1])])  # pixels a metre
    mask = Image.new("1", (cols, rows))
    draw = ImageDraw.Draw(mask)
    for tri in beds[..., :2]:
        draw.polygon([((x - box[0]) * scale[0], (box[3] - y) * scale[1]) for x, y in tri], fill=1)
    inside = ndimage.binary_erosion(np.asarray(mask))  # not the kerb's edge
    if not inside.any():
        return []
    light = photo.mean(axis=2)
    dark = inside & (light < np.median(light[inside]) - MEDIAN_TREE_DARKER) & (photo[..., 1] >= photo[..., 2])
    patches, n = ndimage.label(dark)
    if not n:
        return []
    sizes = ndimage.sum_labels(np.ones_like(patches), patches, range(1, n + 1))
    centres = np.array(ndimage.center_of_mass(np.ones_like(patches), patches, range(1, n + 1))).reshape(-1, 2)
    near_signal = cKDTree(signals) if len(signals) else None
    crowns = cKDTree(tile.crowns[:, :2]) if len(tile.crowns) else None
    bed_points = cKDTree(d["bed_v"][:, :2])
    out = []
    for size, (r, c) in sorted(zip(sizes, centres), key=lambda p: -p[0]):  # the largest first, the tree before its shadow
        x, y = box[0] + (c + 0.5) / scale[0], box[3] - (r + 0.5) / scale[1]
        radius = float(np.clip(np.sqrt(size / scale.prod() / np.pi), *MEDIAN_TREE_R))
        if size < MEDIAN_TREE_PX or not shapely.contains_xy(streets_with_trees, x, y) or (near_signal is not None and near_signal.query((x, y))[0] < SIGNAL_CLEAR_M):
            continue
        if crowns is not None and crowns.query((x, y))[0] < radius + tile.crowns[crowns.query((x, y))[1], 2]:
            continue
        if any(np.hypot(x - t["x"], y - t["y"]) < MEDIAN_TREE_APART_M for t in out):
            continue
        ground = float(d["bed_v"][bed_points.query((x, y))[1], 2])
        out.append({"x": round(float(x), 2), "y": round(float(y), 2), "ground": round(ground, 2), "height": round(radius * MEDIAN_TREE_TALL, 2),
                    "radius": round(radius, 2), "species": "median tree", "d_track": round(float(line.tree.query((x, y))[0]), 1)})
    return out


def main() -> None:
    if "--check" in sys.argv:
        check()
        check_posts()
        check_wires()
        print("verge_growth checks pass")
        return
    names = sys.argv[1:] or [t["name"] for t in json.loads((rg.OUT / "tiles.json").read_text())["tiles"] if t["name"].startswith("near")]
    glen_park()
    line = rg.Line()
    signals = street_traffic.signs(line)[1]
    with_trees = shapely.union_all([shapely.LineString(xy).buffer(MEDIAN_TREE_NEAR_M) for tags, xy in street_traffic.all_ways(line)[0]
                                    if tags.get("name") in MEDIAN_TREE_STREETS and len(xy) > 1])
    for name in names:
        tile, rng = Tile(name), np.random.default_rng(abs(int(float(name.removeprefix("near_s")))))
        if tile.span is None:
            print(f"  {name}: no open-air plan, nothing grows")
            continue
        out = {"weeds": weeds(tile, line, rng, lambda feet: drawn_over(feet, *WEED_COVER_M) | shapely.contains_xy(freeways()[0], feet[:, 0], feet[:, 1])
                            | yard_paving.paved(feet)), "shrubs": shrubs(tile, line, rng), "moved": moved(tile, *freeways(), line.tree, walls(line))}
        out = with_hidden(tile, surveyed(tile, out, line))
        out = {**out, "shrubs": out["shrubs"] + median_trees(tile, line, signals, with_trees)}
        (OUT / f"{name}_growth.json").write_text(json.dumps(out) + "\n")
        print(f"  {name}: {len(out['weeds'])} weeds, {len(out['shrubs'])} shrubs and trees, {sum(v is None for v in out['moved'].values())} of {len(tile.trees)} crowns left out, {sum(v is not None for v in out['moved'].values())} moved")


if __name__ == "__main__":
    main()
