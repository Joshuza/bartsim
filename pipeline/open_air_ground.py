"""What the ground near the track is made of, painted from data in place of the stretched aerial photo.

The Red Line's near ground tiles (pipeline/red_line_ground.py, blender/build_red_ground.py) drape
each 500 m of track with the 0.6 m NAIP aerial. Seen from the cab that photo is a blue-grey smear.
Within NEAR_M of the open track this paints each pixel from what is there instead, after the
berkeley-campus ground map (its pipeline/bake/groundmap.py and surfaces.py; the approach only, no code):
  OSM streets       asphalt, at a width per street class, with a concrete sidewalk band each side
  OSM parking       asphalt;   footways and paths: concrete;   railway lines: ballast
  (street lines and crosswalks are strips of their own: pipeline/street_markings.py)
  everything else   read from the aerial's colour: green plants, dry grass and dirt, and the rest (the lot:
                    pavement, yards, roofs, marsh) in five steps from dark asphalt to pale concrete (LOT_STEPS)
Every surface has its own colours and procedural grain (blender/procedural_textures.py noise). The aerial
says what lies where and no pixel of it is shown: a photo with 0.6 m to the pixel read from the train as a smear,
and no photo ships.

Colours: from the Cab Cam (BART Cab Cam: Yellow Line from SFO Airport to Antioch,
2KqdAlQvj1A, frames at 228 s, 230 s and 240 s on the aerial into and out of West Oakland: CABCAM
below), matched in scene light. pipeline/grade_model.py's inverse() undoes the sim's tone mapping
and film grade, and on the painted freeway asphalt beside s 18650 a sim frame and the film at 228 s
then agree within 4% per channel, with the sim's light at 2.07 times the texture's linear
albedo. Each colour below is the film's scene light divided by that gain, except dry and green, which
are set from real albedos (see CABCAM). The asphalt value sits within 13% of it as first taken; the
lot came out 1.32 times too bright and is darker now. These albedos land at about 0.3 to 0.8 of physical values (asphalt 0.04 against 0.05
new to 0.12 aged, a gravel lot 0.07 against 0.2 to 0.3), because the sim's daylight is about twice
as strong as the film's (the fit to daylit concrete gives 0.5); the lights are set elsewhere.

  tools/lidar/.venv/bin/python pipeline/open_air_ground.py --part west_oakland --fetch   (downloads only)
  tools/lidar/.venv/bin/python pipeline/open_air_ground.py --part west_oakland
then build the tiles again: ... blender/build_red_ground.py -- --part west_oakland

Reads  data/red_line/ground/tiles.json, <near tile>.npz (its box) and <near tile>.jpg (the aerial,
       kept the first time as <near tile>.naip.jpg, which later runs read), and OSM over each box
       (Overpass, cached in data/open_air/cache/ground_<tile>.json).
Writes <near tile>.jpg (the painted ground, same size and box, so the tile's mesh and UVs stand),
       far_<part>.jpg scaled the same way (the original kept as far_<part>.naip.jpg) and
       data/open_air/ground/<near tile>_classes.png (the surface classes, for checking).
"""
from __future__ import annotations

import argparse
import functools
import json
import shutil
import sys
import urllib.parse
from pathlib import Path

import numpy as np
import shapely
from PIL import Image, ImageDraw, ImageFilter
from scipy import ndimage
from scipy.spatial import cKDTree

import build_centerline as bc
import open_air_data as oa
import red_line_ground as rg

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "blender"))
from procedural_textures import mottle, noise  # noqa: E402
import yard_paving  # noqa: E402

NEAR_M = 150.0
# The painted ground's level over the aerial's, per channel. Over the same streets the aerial is about 1.65 times as
# bright as the film (West Oakland, near_s17500 to near_s20000): over the 65 red near tiles the painted mean is
# (64.4, 64.5, 60.7) against the NAIP's (99.6, 99.7, 97.5). The far photo (far_<part>.naip.jpg) is a coarser export
# that comes out bluer than the near tiles' NAIP over the same boxes, (0.874, 0.879, 0.832) the median over the same
# 65 (spread 0.05); FAR_PHOTO takes the colour of that ratio, so the far ground is no bluer than the near.
FAR_GAIN = np.array([0.647, 0.647, 0.623], np.float32)
FAR_PHOTO = np.array([1.014, 1.020, 0.965], np.float32)
# The lot class takes everything unmapped that is neither green nor dry: gravel, but also unmapped pavement, dark
# marsh, the Port of Oakland's container yards and the Union Pacific yard's tracks. One flat gravel there read as
# water at SFO (s -16250) and as a blank plane at the port (s 18300), so the lot
# takes one of five paints by how light the aerial is: container rows, yard tracks and aprons keep their pattern.
# Each step: the aerial's brightness where it begins, and its paint (sRGB; the aerial's levels times FAR_GAIN,
# drawn toward the Cab Cam's asphalt and gravel below; ASSUMED).
LOT_STEPS = ((0, (43, 44, 43)), (66, (56, 56, 54)), (92, (69, 67, 62)), (116, (83, 80, 73)), (146, (106, 104, 98)))
LOT_EDGE = 5.0  # brightness over which one paint gives way to the next, so the edges are clean but not stepped
# Dry and green patches narrower than SPECK_M are rusty containers, rail and single shrubs in the
# aerial, not grass; they stay with the lot's photo instead of becoming flat yellow and green flecks.
SPECK_M = 3.0
PLANTED_M = 12.0  # in the port's yards only green or dry patches this wide are planting; smaller ones are rust, shade and containers
BLUE_FULL = 14.0  # a pixel this much bluer than it is red and green goes all the way to grey
# No data in the aerial service's answer comes back pure black: blocks of NODATA_MIN_PX or more pixels
# whose channels sum under NODATA_SUM, filled from a rim NODATA_RIM_PX wide (filled()): from its water
# where at least NODATA_WATER_SHARE of the rim is water (ASSUMED: such a block lies mostly over water).
NODATA_SUM, NODATA_MIN_PX, NODATA_RIM_PX, NODATA_WATER_SHARE = 15, 400, 4, 0.3
# The aerial's own shadow of an aerial guideway lies beside it as a dark band (West Oakland, s 18300),
# which the sim's overcast light never casts; within SHADOW_M of aerial track the lot stays painted.
SHADOW_M = 15.0
OUT = oa.OUT / "ground"
# Surface classes, bottom to top as painted.
LOT, DRY, GREEN, BALLAST, CONCRETE, ASPHALT, TRACK = range(7)  # times 40 in _classes.png, so no more than 7
NAMES = ("lot", "dry", "green", "ballast", "concrete", "asphalt", "track")
# sRGB albedos from the Cab Cam frames, matched in scene light (see the header). ASSUMED where marked.
CABCAM = {
    "asphalt": (58, 59, 58),    # 7th Street beside the aerial, frame 228 s: (54, 60, 63) over two boxes, grade taken out
    "dry": (71, 66, 55),        # dry grass: MODELS.paintGain takes it to an albedo of 0.23, 0.18, 0.105 (straw). The film's own
                                # (74, 62, 40), frame 228 s, came out pumpkin orange once that gain was on it
    "green": (40, 49, 33),      # shrubs and lawn: 0.075, 0.098, 0.042 after the gain. The film's (48, 68, 36) rendered neon
    "lot": (74, 73, 70),        # the gravel lot east of the station, frame 240 s (102, 99, 91) in scene light, less 10%:
                                # most of this class is yards and roofs' surrounds, darker than open gravel
    "concrete": (87, 86, 82),   # ASSUMED: the lot's hue, 1.37 times its linear albedo (sidewalks are pale cast concrete)
    "track": (84, 49, 43),      # ASSUMED: a school's red running track, 0.30, 0.10, 0.07 after the gain
    "ballast": (70, 67, 63),    # ASSUMED: between the lot and the dry verge in scene light (no rail yard ballast in frame)
}
# Verges are never one colour: straw, bare earth and green weeds in patches (the Cab Cam's verges at s 38600 and 788).
# Each patch colour, and the share of the class it takes. ASSUMED, by eye.
PATCHES = {"dry": (((80, 73, 57), 0.25), ((62, 57, 48), 0.22), ((55, 59, 41), 0.16)),
           "green": (((33, 42, 27), 0.28), ((56, 58, 40), 0.16)),
           "ballast": (((62, 60, 57), 0.3), ((70, 70, 56), 0.08))}
GRAIN = {"asphalt": 0.06, "dry": 0.14, "green": 0.18, "lot": 0.09, "concrete": 0.05, "ballast": 0.12, "track": 0.04}
# Street widths kerb to kerb, metres (ASSUMED from typical Oakland and San Francisco streets: a local
# street of 34 ft, arterials with four lanes and parking), and the sidewalk each side (about 10 ft).
STREET_W = {"motorway": 14.0, "trunk": 15.0, "primary": 15.0, "secondary": 13.0, "tertiary": 12.0,
            "residential": 10.4, "unclassified": 9.0, "living_street": 8.0, "service": 5.0,
            "motorway_link": 7.0, "trunk_link": 7.0, "primary_link": 7.0, "secondary_link": 7.0, "tertiary_link": 7.0}
SIDEWALK_ON = {"trunk", "primary", "secondary", "tertiary", "residential", "unclassified", "living_street"}
AIRFIELD_W = {"taxiway": 22.9, "runway": 61.0}  # 75 ft and 200 ft (FAA AC 150/5300-13B, design group V)
SIDEWALK_M, FOOTWAY_M, BALLAST_M = 3.0, 2.5, 4.0
# ASSUMED: our own trackway is ballast this far from either track's centre on open ground. OSM tags BART
# railway=subway, which the strokes above leave out, so where the two tracks run 6 m apart the strip between
# their beds took the aerial's class and showed as a dark trench (s -150 at Balboa Park).
TRACKWAY_M = 3.5
# The floor of a walled cut is the trackway's from wall to wall this near a track (Cab Cam s -4500 and -4000: none of
# the grass the aerial suggests), and so is the ground between our two tracks at grade.
CUT_FLOOR_M, BETWEEN_M = 9.0, 30.0
# [CABCAM] 115 to 121 s: from Daly City station to the aerial at s -1616 the tracks cross a yard of grey stained
# concrete and ballast, from a service road 9 m right of our track to the sidings on the left.
MEDIAN_M = 14.0
YARDS = ((-2400.0, -1620.0, -9.0, 22.0),)
# Long dry grass beside the tracks where the aerial's colour gave gravel: (s from, s to, metres left from, to). [CABCAM] The banks between
# Daly City's yard and the viaduct, and the strips between the tracks south of MacArthur.
GRASS_VERGES = ((-1990.0, -1610.0, -26.0, -9.0), (-1990.0, -1610.0, 16.0, 40.0), (24590.0, 24975.0, 2.0, 30.0), (25025.0, 25100.0, 2.0, 10.0))
WALL_T_M = 0.3  # a retaining wall's thickness, ASSUMED: streets stop at its back
FOOT = {"footway", "path", "pedestrian", "cycleway", "steps"}
# The aerial's own colour for what OSM does not map: excess green (2G - R - B) for plants, warm and
# not bright for dry grass and dirt (thresholds ASSUMED, set by eye on the West Oakland tiles).
GREEN_EXG, DRY_WARM, DRY_MAX_LUM = 8.0, 9.0, 150.0
# A tree from above is mostly its own shade, too grey for GREEN_EXG: the tree banks beside the line became bare gravel under their
# trees. Darker than this and still a little green is a crown. Measured at s -1830 to -1250: 78 to 92 % of the crowns'
# pixels and 0 to 2 % of the streets' and the freeway's.
CROWN_LUM, CROWN_EXG = 85.0, 1.0
YARD_TRACKS_M = 9.0  # a yard (YARDS) keeps the trees the aerial shows this far or farther from our tracks


def osm_ground(line: rg.Line, box: np.ndarray, name: str) -> dict:
    lon0, lat0, lon1, lat1 = rg.lonlat_box(line, *box)
    bb = f"{lat0:.6f},{lon0:.6f},{lat1:.6f},{lon1:.6f}"
    query = (f'[out:json][timeout:600];(way["highway"]({bb});way["amenity"="parking"]({bb});'
             f'way["railway"]({bb});way["leisure"]({bb});way["landuse"]({bb}););out geom;')
    path = rg.retry(lambda: bc.fetch(bc.OVERPASS_URL, oa.CACHE / f"ground_{name}.json",
                                     post=urllib.parse.urlencode({"data": query}).encode(), timeout=900))
    return json.loads(path.read_text())


@functools.cache
def airfield() -> list[dict]:
    """SFO's aprons, taxiways and runways (pipeline/sfo_airport.py's OSM download)."""
    path = oa.CACHE / "osm_sfo.json"
    if not path.exists():
        raise SystemExit(f"{path} is missing: run pipeline/sfo_airport.py first")
    return [e for e in json.loads(path.read_text())["elements"] if e.get("tags", {}).get("aeroway") in ("apron", *AIRFIELD_W)]


# Sports grounds, as OpenStreetMap maps them: the Cab Cam looks down on a red running track round a green field south of
# El Cerrito Plaza and on a park's lawn at s 40500, where the aerial gave blurred brown.
LAWN_SPORTS = ("soccer", "football", "baseball", "softball", "rugby", "lacrosse", "cricket")
LANES_M = 9.8  # eight lanes of 1.22 m (World Athletics, Track and Field Facilities Manual, 2.2.1)


def sports_ground(tags: dict) -> int | None:
    """The surface of a pitch or court, where the map tells."""
    if tags.get("leisure") != "pitch":
        return None
    if tags.get("surface") in ("asphalt", "concrete"):
        return ASPHALT
    if any(s in tags.get("sport", "") for s in LAWN_SPORTS):
        return GREEN
    return ASPHALT if any(s in tags.get("sport", "") for s in ("tennis", "basketball")) else None


def running_tracks(ways: list) -> list:
    """The rings with a playing field inside. Loops painted on a school's yard have none and stay asphalt."""
    ring = lambda xy: len(xy) >= 4 and np.allclose(xy[0], xy[-1])  # noqa: E731
    fields = [shapely.Polygon(xy).centroid for tags, xy in ways if ring(xy) and sports_ground(tags) == GREEN]
    return [xy for tags, xy in ways if tags.get("leisure") == "track" and ring(xy) and any(shapely.make_valid(shapely.Polygon(xy)).contains(f) for f in fields)]


# Ways OpenStreetMap puts on a layer over the ground without a bridge: 22nd Street by Richmond, which lies on the ground
# at s 41272 to 41294 (the other 13 such ways line-wide are service ways, so this is no rule).
ON_THE_GROUND = frozenset({417537479})
# 7th Street under the freight tracks near West Oakland: its road is drawn through, at its own depth (underpass_ground.py).
UNDERPASS = frozenset({36014137, 36014142})


def as_it_lies(way: dict) -> dict:
    """An OpenStreetMap element, without its layer where that is wrong (ON_THE_GROUND), or its tunnel where that is drawn (UNDERPASS)."""
    if way.get("id") not in ON_THE_GROUND | UNDERPASS:
        return way
    return {**way, "tags": {k: v for k, v in way["tags"].items() if k not in ("layer", "tunnel")}}


def lifted(tags: dict) -> bool:
    """On a bridge or in a tunnel: not on the ground here."""
    layer = tags.get("layer", "0")
    return tags.get("bridge", "no") != "no" or tags.get("tunnel", "no") != "no" or (layer.lstrip("-").isdigit() and int(layer) != 0)


@functools.cache
def mapped_areas(line: rg.Line) -> list[tuple[int, shapely.Geometry]]:
    """[(surface, area)]: car parks and plazas along the whole line that OpenStreetMap draws as a relation of several rings, with
    their planted islands left out. The tiles' own downloads hold only ways, so these were bare earth."""
    tiles = [t["name"] for t in json.loads((rg.OUT / "tiles.json").read_text())["tiles"] if t["name"].startswith("near")]
    boxes = [rg.lonlat_box(line, *np.load(rg.OUT / f"{name}.npz")["box"]) for name in tiles]
    kinds = ('["amenity"="parking"]', '["highway"~"^(pedestrian|footway)$"]')
    parts = "".join(f"relation{k}({b[1]:.6f},{b[0]:.6f},{b[3]:.6f},{b[2]:.6f});" for b in boxes for k in kinds)
    path = rg.retry(lambda: bc.fetch(bc.OVERPASS_URL, oa.CACHE / "ground_areas_red.json", timeout=900,
                                     post=urllib.parse.urlencode({"data": f"[out:json][timeout:600];({parts});out geom;"}).encode()))
    return [found for rel in json.loads(path.read_text())["elements"] if (found := relation_area(line, rel))]


def relation_area(line: rg.Line, rel: dict) -> tuple[int, shapely.Geometry] | None:
    """The surface and the ground of one relation, or nothing when it is a garage, lifted, or no whole ring."""
    tags = rel.get("tags", {})
    if lifted(tags) or tags.get("parking", "surface") != "surface":
        return None

    def ground(role: str) -> shapely.Geometry:
        ways = [oa.way_xy(line, m["geometry"]) for m in rel["members"] if m["type"] == "way" and (m.get("role") or "outer") == role and len(m.get("geometry", [])) > 1]
        return shapely.union_all(shapely.get_parts(shapely.polygonize([shapely.LineString(xy) for xy in ways]))) if ways else shapely.Polygon()

    area = ground("outer").difference(ground("inner"))
    return None if area.is_empty else (ASPHALT if tags.get("amenity") == "parking" else CONCRETE, area)


@functools.cache
def paved_yards() -> list[list]:
    """Outlines of the port's container yards: rust and shade between the boxes look like dry grass from the air."""
    return json.loads((bc.DATA / "landmarks" / "paved_yards.json").read_text())["port"]


@functools.cache
def paved_stations() -> dict:
    """{"asphalt" or "concrete": {place: outline}}: car parks and forecourts of open-air stations that are not mapped, drawn
    by eye from the NAIP aerial. Their trees and planted islands stay green."""
    return json.loads((bc.DATA / "landmarks" / "paved_stations.json").read_text())


@functools.cache
def working_land(line: rg.Line) -> shapely.Geometry:
    """The port's terminals, sheds and rail yards by OpenStreetMap: ground that is paved or bare all over."""
    ways = json.loads((oa.CACHE / "landuse_west_oakland.json").read_text())["elements"]
    rings = [oa.way_xy(line, e["geometry"]) for e in ways if e["type"] == "way" and e.get("tags", {}).get("landuse") in ("industrial", "railway")]
    return shapely.union_all([shapely.make_valid(shapely.Polygon(xy)) for xy in rings if len(xy) > 3])


def on_image(area: shapely.Geometry, box: np.ndarray, shape: tuple[int, int]) -> np.ndarray:
    """True for each pixel of a picture of box (north row first) that lies in area."""
    h, w = shape
    img = Image.new("1", (w, h))
    to_px = lambda ring: [((x - box[0]) / (box[2] - box[0]) * w, (box[3] - y) / (box[3] - box[1]) * h) for x, y in ring.coords]  # noqa: E731
    for part in shapely.get_parts(shapely.intersection(area, shapely.box(*map(float, box)))):
        if part.geom_type == "Polygon" and not part.is_empty:
            ImageDraw.Draw(img).polygon(to_px(part.exterior), fill=1)
            for hole in part.interiors:
                ImageDraw.Draw(img).polygon(to_px(hole), fill=0)
    return np.asarray(img)


def wide(mask: np.ndarray, px_m: float) -> np.ndarray:
    """The patches of mask that a disc PLANTED_M across fits in, without the thin parts."""
    if not mask.any():
        return mask
    r = PLANTED_M / 2 / px_m
    core = ndimage.distance_transform_edt(mask) > r
    return (ndimage.distance_transform_edt(~core) <= r) & mask if core.any() else core


def drawn_widths(line: rg.Line) -> dict[int, float]:
    """street_surfaces' widths by way id, so the painted ground under a street is as wide as the street drawn on it.
A test's fake line has none."""
    if not isinstance(line, rg.Line):
        return {}
    import street_surfaces  # noqa: PLC0415  (it imports this module)
    return street_surfaces.drawn_widths(line)


def classes(line: rg.Line, data: dict, box: np.ndarray, naip: np.ndarray, yards: shapely.Geometry | None = None,
            areas: list[tuple[int, shapely.Geometry]] = ()) -> np.ndarray:
    """The surface class of every pixel of the tile's image (north row first). yards: working_land(). areas: mapped_areas()."""
    h, w = naip.shape[:2]
    px = (box[2] - box[0]) / w, (box[3] - box[1]) / h
    to_px = lambda xy: [((x - box[0]) / px[0], (box[3] - y) / px[1]) for x, y in xy]  # noqa: E731
    r, g, b = (naip[..., k].astype(np.float32) for k in range(3))
    out = np.full((h, w), LOT, np.uint8)
    k = max(1, round(SPECK_M / px[0]))
    disc = np.hypot(*np.mgrid[-(k // 2):k // 2 + 1, -(k // 2):k // 2 + 1]) <= k / 2
    opened = lambda m: ndimage.binary_opening(m, disc)  # noqa: E731  (drops specks under SPECK_M)
    ragged = 1.6 * mottle(h, w, 1 / px[0], seed=int(abs(box[0])) + 7, scales_m=(5.0, 1.5))  # no plant stops along a smooth line
    out[opened((r - b > DRY_WARM + ragged) & ((r + g + b) / 3 < DRY_MAX_LUM))] = DRY
    out[opened(2 * g - r - b > GREEN_EXG + ragged) | opened(((r + g + b) / 3 < CROWN_LUM) & (2 * g - r - b > CROWN_EXG))] = GREEN
    if yards is not None and (on := on_image(yards, box, (h, w))).any():
        out[on & ~(wide(out == GREEN, px[0]) | wide(out == DRY, px[0]))] = LOT
    drawn = drawn_widths(line)
    ways = [({**e["tags"], "drawn_m": drawn[e["id"]]} if e.get("id") in drawn else e["tags"], oa.way_xy(line, e["geometry"]))
            for e in map(as_it_lies, data["elements"] + airfield()) if e["type"] == "way" and len(e.get("geometry", [])) >= 2]
    park = Image.new("1", (w, h))
    for tags, xy in ways:
        if tags.get("leisure") == "park" and len(xy) >= 4 and np.allclose(xy[0], xy[-1]):
            ImageDraw.Draw(park).polygon(to_px(xy), fill=1)
    out[np.asarray(park) & (out == LOT)] = DRY  # a park's bare patches are dry grass, not a gravel yard
    img = Image.fromarray(out)
    draw = ImageDraw.Draw(img)

    def stroke(xy, width_m: float, cls: int) -> None:
        draw.line(to_px(xy), fill=cls, width=max(1, round(width_m / px[0])), joint="curve")

    for tags, xy in ways:  # areas first
        closed = len(xy) >= 4 and np.allclose(xy[0], xy[-1])
        if closed and sports_ground(tags) is not None:
            draw.polygon(to_px(xy), fill=sports_ground(tags))
        elif closed and tags.get("amenity") == "parking" and tags.get("parking", "surface") == "surface" and not lifted(tags):
            draw.polygon(to_px(xy), fill=ASPHALT)
        elif closed and ((tags.get("highway") in FOOT and tags.get("area") == "yes") or tags.get("aeroway") == "apron"):
            draw.polygon(to_px(xy), fill=CONCRETE)
    for cls, area in areas:
        img.paste(cls, None, Image.fromarray(on_image(area, box, (h, w))))
    for ring in paved_yards():
        if np.all(np.max(ring, 0) > box[:2]) and np.all(np.min(ring, 0) < box[2:]):
            draw.polygon(to_px(ring), fill=ASPHALT)
    for name, cls in (("asphalt", ASPHALT), ("concrete", CONCRETE)):
        inside = Image.new("1", (w, h))
        for ring in paved_stations()[name].values():
            ImageDraw.Draw(inside).polygon(to_px(ring), fill=1)
        img.paste(cls, None, Image.fromarray(np.asarray(inside) & (np.asarray(img) != GREEN)))
    for xy in running_tracks(ways):
        stroke(xy, LANES_M, TRACK)
    for tags, xy in ways:
        if tags.get("aeroway") in AIRFIELD_W:
            stroke(xy, AIRFIELD_W[tags["aeroway"]], ASPHALT)
    for tags, xy in ways:
        if tags.get("railway") in ("rail", "light_rail", "spur", "siding") and not lifted(tags):  # "yard" is a yard's outline, no track
            stroke(xy, BALLAST_M, BALLAST)
    for tags, xy in ways:  # sidewalks under the streets, then the streets
        kind = tags.get("highway")
        if kind in SIDEWALK_ON and not lifted(tags) and tags.get("sidewalk") not in ("no", "none", "separate"):
            stroke(xy, tags.get("drawn_m", STREET_W[kind]) + 2 * SIDEWALK_M, CONCRETE)
    for tags, xy in ways:
        kind = tags.get("highway")
        if kind in FOOT and tags.get("area") != "yes" and not lifted(tags):
            stroke(xy, FOOTWAY_M, CONCRETE)
    for tags, xy in ways:
        kind = tags.get("highway")
        if kind in STREET_W and not lifted(tags):
            width = tags.get("drawn_m", STREET_W[kind]) if tags.get("service") != "parking_aisle" else 6.0
            stroke(xy, width, ASPHALT)
    return np.asarray(img)


def lot_paint(naip: np.ndarray, px_m: float) -> np.ndarray:
    """The lot's paint for every pixel, by how light the aerial is there (LOT_STEPS). Specks under a metre are dropped."""
    light = naip.astype(np.float32).mean(-1)
    light = ndimage.median_filter(light, size=3) if px_m < 2 else light
    out = np.broadcast_to(np.float32(LOT_STEPS[0][1]), (*light.shape, 3)).copy()
    for start, colour in LOT_STEPS[1:]:
        over = np.clip((light - start) / LOT_EDGE + 0.5, 0, 1)[..., None]
        out += over * (np.float32(colour) - out)
    return out


def paint(cls: np.ndarray, lots: np.ndarray, px_m: float, seed: int) -> np.ndarray:
    """sRGB image of the classes, each in its own colour and patches (PATCHES), with procedural grain. lots: lot_paint()."""
    h, w = cls.shape
    out = np.zeros((h, w, 3), np.float32)
    patches = mottle(h, w, 1 / px_m, seed, scales_m=(8.0, 2.0, 0.6))  # unit spread, metre-scale patches
    fine = noise(h, w, (0.6, 0.6), seed + 1)
    for k, name in enumerate(NAMES):
        m = cls == k
        if not m.any():
            continue
        colour = lots[m] if k == LOT else np.tile(np.float32(CABCAM[name]), (int(m.sum()), 1))
        for j, (other, share) in enumerate(PATCHES.get(name, ())):
            field = mottle(h, w, 1 / px_m, seed + 10 + j, scales_m=(4.0, 1.4))[m]
            here = np.clip((field - np.quantile(field, 1 - share)) / 0.35 + 0.5, 0, 1)[:, None]
            colour += here * (np.float32(other) - colour)
        out[m] = colour * (1 + GRAIN[name] * (0.7 * patches[m] + 0.3 * fine[m]))[:, None]
    return np.clip(out, 0, 255)


def unblued(naip: np.ndarray) -> np.ndarray:
    """The aerial with its blue things (a playground's court, roofs, tarpaulins, shade) turned grey: seen flat
    from the cab they were water (the blue court in Cayuga Playground, s -500)."""
    img = naip.astype(np.float32)
    blue = np.clip((img[..., 2:] - img[..., :2].mean(-1, keepdims=True)) / BLUE_FULL, 0, 1)
    return img + blue * (img.mean(-1, keepdims=True) - img)


def track_distance(line: rg.Line, part_ranges: list[tuple[float, float]], box: np.ndarray, shape: tuple[int, int]) -> np.ndarray:
    """Metres from each pixel to the nearest of either track in the ranges (north row first), on a 4-pixel
    lattice upsampled. The other track lies line.off to the left of ours."""
    h, w = shape
    keep = np.zeros(len(line.s), bool)
    for a, b in part_ranges:
        keep |= (line.s >= a) & (line.s <= b)
    if not keep.any():
        return np.full((h, w), np.inf, np.float32)
    left = np.column_stack([-line.t[keep, 1], line.t[keep, 0]])
    other = (line.xy[keep] + line.off[keep, None] * left)[line.off[keep] != 0]
    tree = cKDTree(np.vstack([line.xy[keep], other]))
    xs = np.linspace(box[0], box[2], w // 4 + 1)
    ys = np.linspace(box[3], box[1], h // 4 + 1)
    X, Y = np.meshgrid(xs, ys)
    d = tree.query(np.column_stack([X.ravel(), Y.ravel()]))[0].reshape(X.shape).astype(np.float32)
    return np.asarray(Image.fromarray(d).resize((w, h), Image.BILINEAR))


def open_track(line: rg.Line) -> list[tuple[float, float]]:
    return [(g["s0"], g["s1"]) for g in line.data["segments"] if g["kind"] != "tunnel"]


def trenches(line: rg.Line) -> shapely.Geometry:
    """The floor between the track and each retaining wall the lidar found beside it (open_air_walls.py).
    OpenStreetMap's street on top of a wall is a centre line and the width is ours, so it reached over
    the wall and lay beside the rails (s -3495 south of Daly City)."""
    floors = []
    for path in sorted(oa.OUT.glob("*/walls.json")):
        for w in json.loads(path.read_text())["walls"]:
            face = np.array([p[:2] for p in w["points"]])
            on = (line.s >= w["s0"]) & (line.s <= w["s1"])
            if on.sum() > 1:
                floors.append(shapely.Polygon(np.vstack([line.xy[on], face[::-1]])).buffer(WALL_T_M))
    return shapely.union_all(floors)


def barriers(line: rg.Line) -> tuple[np.ndarray, np.ndarray]:
    """How far to the right and to the left of our track a freeway's edge lies at each point, 0 where none is
    within MEDIAN_M. The Cab Cam shows bare gravel and concrete from the track to the barrier in the Oakland
    and Richmond medians (s 25000), where the photo gave grass."""
    best = {-1.0: np.zeros(len(line.s)), 1.0: np.zeros(len(line.s))}
    rows = [c for p in sorted(oa.OUT.glob("*/freeway.json")) for c in json.loads(p.read_text())["carriageways"]
            if c["highway"].startswith("motorway") and not c["bridge"]]
    at = np.array([[*p[:2], c["width"] / 2] for c in rows for p in c["points"]])
    _, near = cKDTree(at[:, :2]).query(line.xy, k=12, distance_upper_bound=MEDIAN_M + 15)
    for k, row in enumerate(near):
        for j in row[row < len(at)]:
            rel = at[j, :2] - line.xy[k]
            across = float(line.t[k, 0] * rel[1] - line.t[k, 1] * rel[0])
            edge, side = abs(across) - at[j, 2], float(np.sign(across)) or 1.0
            if abs(rel @ line.t[k]) < 5 and 1.0 < edge < MEDIAN_M and (best[side][k] == 0 or edge < best[side][k]):
                best[side][k] = edge
    return best[-1.0], best[1.0]


def strips(line: rg.Line, yards: tuple = YARDS, medians: bool = True) -> shapely.Geometry:
    """The ground between our two tracks at grade, from them to a freeway beside them, and the yards (YARDS), or those given; medians: with the ground between the tracks."""
    left = np.column_stack([-line.t[:, 1], line.t[:, 0]])
    out = []
    def strip(a: float, b: float, l0: np.ndarray, l1: np.ndarray) -> None:
        on = (line.s >= a) & (line.s <= b)
        for k in np.array_split(np.flatnonzero(on), max(1, on.sum() // 50)):  # short pieces: a curve's long one may cross itself
            k = np.r_[k, min(k[-1] + 1, len(line.s) - 1)]
            out.append(shapely.Polygon(np.vstack([line.xy[k] + l0[k, None] * left[k], (line.xy[k] + l1[k, None] * left[k])[::-1]])).buffer(0.2))
    near = np.abs(line.off) < BETWEEN_M
    segments = line.data["segments"] if medians else ()
    for g in segments:
        if g["kind"] in ("at_grade", "cut"):
            strip(g["s0"], g["s1"], np.zeros(len(line.s)), np.where(near, line.off, 0.0))
    for side, reach in zip((-1.0, 1.0), barriers(line)) if medians else ():
        for g in segments:
            if g["kind"] in ("at_grade", "cut"):
                strip(g["s0"], g["s1"], np.zeros(len(line.s)), side * reach)
    for a, b, l0, l1 in yards:
        strip(a, b, np.full(len(line.s), l0), np.full(len(line.s), l1))
    return shapely.union_all(out)


def at_grade(line: rg.Line) -> list[tuple[float, float]]:
    return [(g["s0"], g["s1"]) for g in line.data["segments"] if g["kind"] == "at_grade"]


ROAD_CLASSES = (ASPHALT, CONCRETE)


def yard_ground(line: rg.Line, cls: np.ndarray, box: np.ndarray) -> np.ndarray:
    """The pixels of the port's paved yards: all its land but sidewalks, rail beds and planting. Streets have
    surfaces of their own over it (street_surfaces.py)."""
    x0, y0, x1, y1 = yard_paving.PORT
    if box[2] <= x0 or box[0] >= x1 or box[3] <= y0 or box[1] >= y1:
        return np.zeros(cls.shape, bool)
    return on_image(shapely.MultiPolygon([shapely.Polygon(yard_paving.LAND), shapely.Polygon(yard_paving.POST)]), box, cls.shape) & np.isin(cls, (LOT, DRY, ASPHALT))


def tile(line: rg.Line, name: str) -> dict:
    g = np.load(rg.OUT / f"{name}.npz")
    box = g["box"]
    photo, naip_path = rg.OUT / f"{name}.jpg", rg.OUT / f"{name}.naip.jpg"
    if not naip_path.exists():
        shutil.copyfile(photo, naip_path)  # the aerial as red_line_ground.photo made it, kept for later runs
    naip_img = Image.open(naip_path).convert("RGB")
    naip = np.asarray(naip_img)
    h, w = naip.shape[:2]
    px_m = float(box[2] - box[0]) / w
    data = osm_ground(line, box, name)
    cls = classes(line, data, box, np.asarray(naip_img.filter(ImageFilter.GaussianBlur(1.0))), working_land(line), mapped_areas(line))
    cls = np.where(track_distance(line, at_grade(line), box, (h, w)) < TRACKWAY_M, BALLAST, cls).astype(cls.dtype)

    def mask(shape: shapely.Geometry) -> np.ndarray:
        img = Image.new("1", (w, h))
        for part in shapely.get_parts(shape.intersection(shapely.box(*box))):
            if part.area > 1:  # not the sliver where a floor only touches the tile
                ring = shapely.get_coordinates(part.exterior)
                ImageDraw.Draw(img).polygon([((x - box[0]) / px_m, (box[3] - y) * h / (box[3] - box[1])) for x, y in ring], fill=1)  # pixels are not square
        return np.asarray(img)

    to_open = track_distance(line, open_track(line), box, (h, w))
    cls = np.where(mask(trenches(line)) & (np.isin(cls, ROAD_CLASSES) | (to_open < CUT_FLOOR_M)), BALLAST, cls).astype(cls.dtype)
    planted = (cls == GREEN) & (to_open > YARD_TRACKS_M) & mask(strips(line, YARDS, medians=False)) & ~mask(strips(line, ()))
    cls = np.where(mask(strips(line)) & (cls != ASPHALT) & ~planted, BALLAST, cls).astype(cls.dtype)
    cls = np.where(mask(strips(line, GRASS_VERGES, medians=False)) & ((cls == LOT) | (cls == BALLAST)), DRY, cls).astype(cls.dtype)
    aerial = [(g["s0"], g["s1"]) for g in line.data["segments"] if g["kind"] == "bridge"]
    shade = track_distance(line, aerial, box, (h, w)) < SHADOW_M if aerial else None
    lots = lot_paint(unblued(naip), px_m)
    if shade is not None:
        lots[shade] = CABCAM["lot"]
    out = paint(cls, lots, px_m, seed=int(abs(box[0])))
    if (yard := yard_ground(line, cls, box)).any():  # the port's yards are paved
        out[yard] = yard_paving.paving(naip, box, px_m)[yard]
    d = track_distance(line, open_track(line), box, (h, w))
    # The sim's gain turned the file's coarse steps of colour into green and pink blocks on the port's grey.
    fine = {"subsampling": 0, "qtables": yard_paving.FINE_COLOUR} if yard.any() else {"quality": 85}
    Image.fromarray((out + 0.5).astype(np.uint8)).save(photo, **fine)
    OUT.mkdir(parents=True, exist_ok=True)
    Image.fromarray((cls * 40).astype(np.uint8)).save(OUT / f"{name}_classes.png")
    share = {n: round(float((cls[d < NEAR_M] == k).mean()), 3) for k, n in enumerate(NAMES)}
    bc.log(f"  {name}: near-track share {share}")
    return {"share": share}


def check() -> None:
    """A street over a green field: asphalt in the middle, its sidewalk at the edges, green beyond."""
    class FakeLine:
        frame = bc.Frame(37.7369, -122.4352)
    naip = np.full((200, 200, 3), (60, 110, 50), np.uint8)
    lat, lon = FakeLine.frame.lonlat(np.array([[50.0, 0.0], [50.0, 100.0]]))[:, ::-1].T
    data = {"elements": [{"type": "way", "tags": {"highway": "residential"},
                          "geometry": [{"lat": float(a), "lon": float(o)} for a, o in zip(lat, lon)]}]}
    cls = classes(FakeLine, data, np.array([0.0, 0.0, 100.0, 100.0]), naip)
    row = cls[100]
    fence = {"elements": [{**e, "tags": {"railway": "yard", "landuse": "railway"}} for e in data["elements"]]}
    assert not (classes(FakeLine, fence, np.array([0.0, 0.0, 100.0, 100.0]), naip) == BALLAST).any(), "a yard's outline is no track"
    assert [sports_ground({"leisure": "pitch", **t}) for t in ({"sport": "american_football;soccer", "surface": "artificial_turf"}, {"sport": "tennis"}, {"sport": "bmx"})] == [GREEN, ASPHALT, None]
    box_ = lambda a: np.array([(-a, -a), (a, -a), (a, a), (-a, a), (-a, -a)], float)  # noqa: E731
    at = lambda xy: [{"lat": float(a), "lon": float(o)} for o, a in FakeLine.frame.lonlat(np.asarray(xy, float))]  # noqa: E731
    way = lambda role, xy: {"type": "way", "role": role, "geometry": at(xy)}  # noqa: E731
    lot = {"tags": {"amenity": "parking"}, "members": [way("outer", box_(20)[:3]), way("outer", box_(20)[2:]), way("inner", box_(5))]}
    surface, area = relation_area(FakeLine, lot)
    assert surface == ASPHALT and abs(area.area - 1500) < 2, "a car park of two open pieces, without its planted island"
    assert relation_area(FakeLine, {**lot, "tags": {"amenity": "parking", "parking": "multi-storey"}}) is None, "a garage is a building"
    field, loop = ({"leisure": "pitch", "sport": "soccer"}, box_(30)), ({"leisure": "track", "sport": "running"}, box_(10) + 200)
    assert len(running_tracks([field, loop])) == 0 and len(running_tracks([field, loop, ({"leisure": "track"}, box_(50))])) == 1
    assert row[100] == ASPHALT and row[100 + 13] == CONCRETE and row[100 + 25] == GREEN, row[85:130]
    painted = paint(cls, lot_paint(naip, 0.5), 0.5, 1)
    assert painted[100, 100].mean() < painted[100, 113].mean(), "asphalt darker than the sidewalk"
    aerial = np.full((200, 200, 3), 100, np.uint8)
    aerial[:, :50] = 40  # dark marsh in a pale lot
    lots = lot_paint(aerial, 0.5)
    assert lots[0, 0].tolist() == list(LOT_STEPS[0][1]) and lots[0, 199].tolist() == list(LOT_STEPS[2][1]), "light and dark lots take their own paint"
    court = unblued(np.array([[[60, 95, 130], [110, 100, 90]]], np.uint8))[0]
    assert np.ptp(court[0]) < 1 and np.allclose(court[1], (110, 100, 90)), "a blue court is grey, the ground stays"
    rusty = np.full((200, 200, 3), 90, np.uint8)  # grey yard with one 1 m rusty container and a 20 m dry field
    rusty[10:12, 10:12] = (120, 100, 80)
    rusty[100:140, 100:140] = (120, 100, 80)
    specks = classes(FakeLine, {"elements": []}, np.array([0.0, 0.0, 100.0, 100.0]), rusty)
    assert specks[11, 11] == LOT and specks[120, 120] == DRY, "a speck stays lot, a field turns dry"
    rusty[20:32, 20:32] = (120, 100, 80)  # 6 m of rust, which is no speck
    yard = classes(FakeLine, {"elements": []}, np.array([0.0, 0.0, 100.0, 100.0]), rusty, shapely.box(0, 0, 100, 100))
    assert yard[26, 26] == LOT and yard[120, 120] == DRY, "a yard's rust stays lot, its field stays dry"
    assert classes(FakeLine, {"elements": []}, np.array([0.0, 0.0, 100.0, 100.0]), rusty)[26, 26] == DRY, "off the yards the same patch is dry grass"
    two = type("TwoTracks", (), {})()  # our track along y = 20, the other 6 m to its left (y = 26)
    two.s = np.arange(0.0, 101.0); two.xy = np.column_stack([two.s, np.full(101, 20.0)])
    two.t = np.tile([1.0, 0.0], (101, 1)); two.off = np.full(101, 6.0)
    d = track_distance(two, [(0.0, 100.0)], np.array([0.0, 0.0, 100.0, 100.0]), (200, 200))
    row = lambda y: int(round((100 - y) / 0.5))  # noqa: E731  (north row first)
    assert d[row(23.0), 100] < TRACKWAY_M and d[row(27.0), 100] < 1.5 and d[row(33.0), 100] > TRACKWAY_M, "both tracks count"
    grey = np.full(3, 100.0, np.float32) * FAR_GAIN * FAR_PHOTO
    assert grey[0] > grey[2] * 1.05, "a neutral far aerial comes out warm, as the painted ground does, not violet"
    sea = np.full((200, 200, 3), 60, np.float32)
    sea[:, :100] = (30, 50, 55)
    sea[:, 40:60] += 9  # a flight line
    sea[50:60, 150:160] = (30, 50, 55)  # a blue roof
    sea = far_paint(sea)
    assert np.ptp(sea[20:180, 5:95].reshape(-1, 3), axis=0).max() < 1e-3, "open water is one colour, with no flight lines"
    assert sea[55, 155, 2] < sea[55, 155, 0], "a blue roof is not a pond"
    sea = np.zeros((60, 60, 3), np.float32)
    sea[:, :30], sea[:, 30:] = (80, 100, 110), (110, 100, 90)  # water on the left, land on the right
    sea[20:40, 20:40] = 0  # a no-data block astride the shore
    fixed = filled(sea)
    assert fixed[30, 30].tolist() == [80, 100, 110] and fixed[0, 59].tolist() == [110, 100, 90], "a no-data block takes the water round it"


FAR_PLANTS = 0.8  # how far the far ground's plants go to their painted colour; its pixels are bigger than one patch of them
# The near tiles have their streets and yards drawn in dark over the lots, and the far picture has none, so its land was
# 5 to 55% lighter than the tiles beside it and bleached the view over the port. This brings the two level.
FAR_LOTS = 0.86
WATER_PX = 3  # of the far ground's picture: narrower blue patches than twice this are roofs and shade
WATER_MIN_PX = 4000  # and so are smaller ones: the Bay, the ocean and the reservoirs are all bigger


def paint_far(part: str) -> None:
    """The part's far ground in the near tiles' paints, so their boxes do not show from high up and no photo ships
    (the aerial kept as far_<part>.naip.jpg)."""
    photo, naip_path = rg.OUT / f"far_{part}.jpg", rg.OUT / f"far_{part}.naip.jpg"
    if not naip_path.exists():
        shutil.copyfile(photo, naip_path)
    far = filled(np.asarray(Image.open(naip_path).convert("RGB"), np.float32)) * FAR_PHOTO
    Image.fromarray((far_paint(far) + 0.5).astype(np.uint8)).save(photo, quality=85)


def far_paint(far: np.ndarray) -> np.ndarray:
    r, g, b = (far[..., k] for k in range(3))
    out, level = lot_paint(far, rg.FAR_PX_M) * FAR_LOTS, far.mean(-1, keepdims=True) * FAR_GAIN.mean()
    blue, n = ndimage.label(ndimage.binary_opening(b > r + 4, iterations=WATER_PX))
    water = np.isin(blue, 1 + np.flatnonzero(ndimage.sum_labels(blue > 0, blue, np.arange(1, n + 1)) >= WATER_MIN_PX))
    for over, name in (((r - b - DRY_WARM) / 8, "dry"), ((2 * g - r - b - GREEN_EXG) / 8, "green")):
        share = FAR_PLANTS * np.clip(over, 0, 1)[..., None]
        paint_ = np.float32(CABCAM[name]) * np.clip(level / np.mean(CABCAM[name]), 0.7, 1.3)
        out += share * (paint_ - out)
    if water.any():  # one colour: the aerial's own shows its flight lines
        out[water] = np.median(far[water], axis=0) * FAR_GAIN
    return out


def filled(img: np.ndarray) -> np.ndarray:
    """The photo with each block the service left black (no data: in far_skirt three over the bay and
    the ocean, 6% of it, and one over the ocean in far_south) painted the median colour of the ground
    just round it, so open water does not show as a black slab."""
    out = img.copy()
    blocks, n = ndimage.label(img.sum(axis=2) < NODATA_SUM)
    for k in range(1, n + 1):
        block = blocks == k
        if block.sum() < NODATA_MIN_PX:
            continue
        rim = img[ndimage.binary_dilation(block, iterations=NODATA_RIM_PX) & (blocks == 0)]
        water = rim[rim[:, 2] > rim[:, 0]]  # bluer than red: the bay and the ocean, not the shore's land
        out[block] = np.median(water if len(water) >= NODATA_WATER_SHARE * len(rim) else rim, axis=0)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--part", required=True, help="a red_line_ground part: west_oakland, north or south")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--tile", help="only these near tiles of the part, NAME,NAME; the far sheet stays")
    ap.add_argument("--fetch", action="store_true", help="only download each tile's OSM")
    args = ap.parse_args()
    if args.check:
        check()
        print("open_air_ground checks pass")
        return
    line = rg.Line()
    tiles = json.loads((rg.OUT / "tiles.json").read_text())["tiles"]
    if args.fetch:  # Overpass is slow and often busy, so the downloads are a step of their own
        for t in tiles:
            if t.get("part") == args.part and t["name"].startswith("near"):
                osm_ground(line, np.load(rg.OUT / f"{t['name']}.npz")["box"], t["name"])
        return
    names = [t["name"] for t in tiles if t.get("part") == args.part and t["name"].startswith("near")]
    only = args.tile.split(",") if args.tile else names
    assert set(only) <= set(names), f"not in the {args.part} part: {sorted(set(only) - set(names))}"
    report = {name: tile(line, name) for name in only}
    if args.tile:
        report = {**json.loads((OUT / f"{args.part}.json").read_text()), **report}
    else:
        paint_far(args.part)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{args.part}.json").write_text(json.dumps(report, indent=1) + "\n")


if __name__ == "__main__":
    main()
