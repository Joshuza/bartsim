"""What the public aerial shows where the map's tags are short of it: a road's through lanes each way, counted
on USGS NAIP Plus (public domain, 0.6 m), with where they were counted. street_corridors paints no way with more
lanes than its own tags give; a road in this table is painted with the measured count instead, as far as its room
holds, for the map can undercount as well (Alemany Boulevard, mapped 2, has three lanes a side)."""
from __future__ import annotations

from typing import NamedTuple

import numpy as np


class Measured(NamedTuple):
    name: str
    box: tuple[float, float, float, float]  # world east, north: x0, y0, x1, y1 (metres)
    lanes: int | None  # through lanes each way; a divided road's: each carriageway's (None: the map's)
    kerb_line: bool   # the aerial shows a line between the lanes and the parking strip
    source: str
    width_m: float | None = None   # kerb to kerb; a divided road's: each carriageway's (None: street_widths' rule)
    median_m: float | None = None  # a divided road's planted median between its carriageways (None: from the map's gap)


MEASURED = (
    # San Pablo Avenue in El Cerrito is not here: its ways carry their own lane tags (3 on some, 2 on others), the NAIP
    # Plus aerial predates the 2025 protected bikeway at Del Norte (Knott to Potrero Avenue), and on it the north-east
    # carriageway at 10647,20270 shows one lane line, two lanes and a kerb strip, as way 415785808 is mapped.
    # Alemany Boulevard: the aerial has a solid line at the kerb (a bike lane): on again once the street is drawn at its real width, as
    # drawn at class width the strip beyond is a lane wide and the line reads as one between two lanes
    Measured("Alemany Boulevard", (-1700.0, -2920.0, -730.0, -2200.0), 3, False,
             "NAIP Plus at -1546,-2814, -1220,-2552 and -860,-2335: two lane lines each side, a solid line at the kerb; mapped 2"),
    # widths and medians read on NAIP Plus on a 2 m grid, and a second reading
    # of the same aerials: San Pablo median 3 to 4 m, John Daly 3 to 4 m, Junipero Serra 5 to 6 m
    Measured("John Daly Boulevard", (-3000.0, -3700.0, -2300.0, -3300.0), None, False,
             "NAIP Plus at -2715,-3515: each carriageway about 10 m kerb to kerb, a planted median about 3 m", 10.0, 3.5),
    Measured("Junipero Serra Boulevard", (-3300.0, -5200.0, -3000.0, -3600.0), None, False,
             "NAIP Plus at -3133,-3840 and -3125,-4250: a planted median about 4.5 m", None, 5.0),
    Measured("San Pablo Avenue", (9600.0, 17900.0, 11900.0, 22000.0), None, False,
             "NAIP Plus at 10841,19951 and 10647,20270: a planted median with trees, about 3.5 m", None, 3.5),
    # from the aerial beside the game at 14270,7575: 14th Street's parking strips are right as drawn
    Measured("14th Street", (13700.0, 7200.0, 14900.0, 7900.0), None, False,
             "NAIP Plus beside the game: as drawn (13 m), its parking strips right", 13.0),
)


# mapped crossings with no crossing:markings tag that the aerial shows painted as ladders (thick bars along the walk),
# by way id; without a tag they were left to the road's own two plain lines
LADDERS = {
    684211876: "Richmond Street north of Fairmount Avenue: NAIP Plus at 12088,18340",
    684211875: "Fairmount Avenue east of Richmond Street: NAIP Plus at 12115,18330",
}



class Seen(NamedTuple):
    place: str
    paths: tuple[tuple[tuple[float, float], tuple[float, float]], ...]  # each walk, world east, north (metres), kerb to kerb
    style: str  # how it is painted, as walks_of gives a mapped crossing: 'bars' or 'lines'
    tile: str   # the near tile whose NAIP photo (data/red_line/ground/TILE.naip.jpg, 0.6 m) shows it
    source: str


# crosswalks the map does not have that the aerial shows, at junctions a rider sees from the train. There is
# no general rule for minor streets, as many real ones are unmarked; paint only where the photo shows
# the bands. Lines were read on the raw pixel rows (0.755 m a row): two one-row light lines about 3 m apart (WALK_M)
# across the carriageway, 10 or more above the rows beside them; bars are plain at this scale
SEEN_WALKS = (
    Seen("53rd Street at Martin Luther King Junior Way, across MLK's east carriageway",
         (((14642.0, 11236.7), (14653.0, 11236.7)),), "lines", "near_s26000",
         "light rows at n 11238.2 and 11235.2 from e 14643 to 14652; the west carriageway is in UNSETTLED"),
    Seen("47th Street at Martin Luther King Junior Way, across MLK",
         (((14802.0, 10881.7), (14822.0, 10879.2)),), "lines", "near_s25500",
         "two light rows 3.5 m apart, falling 2 m to the east with the street: n 10883.4 and 10879.6 at e 14804"),
    Seen("55th Street at Martin Luther King Junior Way, across MLK's east carriageway on 55th's north side",
         (((14590.5, 11433.0), (14609.0, 11434.3)),), "lines", "near_s26000",
         "light rows at n 11434.6 and 11431.6 (e 14592 to 14600), 11435.8 and 11432.4 (e 14598 to 14605)"),
    Seen("Aileen Street at Martin Luther King Junior Way, across both carriageways",
         (((14539.5, 11601.2), (14555.0, 11601.2)), ((14562.5, 11603.3), (14576.0, 11603.3))), "bars", "near_s26000",
         "bars n 11599 to 11603 on the west carriageway, 11601.5 to 11605 on the east"),
    Seen("61st Street at Martin Luther King Junior Way, across 61st on MLK's east side",
         (((14492.5, 12124.0), (14492.5, 12113.0)),), "bars", "near_s26500", "bars e 14490 to 14495"),
    Seen("5th Street at Brush Street, West Oakland: across 5th west of Brush, across Brush south and north of 5th",
         (((13480.0, 7123.0), (13477.5, 7106.0)), ((13477.5, 7104.0), (13487.0, 7097.0)), ((13490.5, 7119.5), (13506.0, 7112.0))),
         "bars", "near_s20500", "three ladders, each about 4 m wide"),
    Seen("5th Street at Castro Street, West Oakland: across Castro north and south of 5th",
         (((13588.0, 7069.0), (13599.0, 7061.0)), ((13580.0, 7052.5), (13591.5, 7046.0))), "bars", "near_s20500",
         "two ladders"),
    Seen("Key Route Boulevard at Solano Avenue, Albany: across Key Route north of Solano, across Solano east of Key Route",
         (((12510.0, 17070.8), (12532.0, 17070.8)), ((12537.1, 17069.0), (12537.1, 17052.0))), "lines", "near_s33000",
         "light rows at n 17072.3 and 17069.3; light columns at e 12535.6 and 12538.6"),
    Seen("Masonic Avenue at Washington Avenue, Albany: all four sides",
         (((12409.0, 17322.0), (12426.0, 17322.0)), ((12413.0, 17304.5), (12425.0, 17304.5)),
          ((12407.0, 17315.0), (12407.0, 17305.0)), ((12427.5, 17320.0), (12427.5, 17308.0))), "bars", "near_s33500",
         "four ladders round the junction"),
)

# junctions a rider sees where the photo hints at paint but 0.6 m a pixel cannot settle it: left unpainted.
# The other unmapped junctions a rider sees showed no paint at all
UNSETTLED = (
    ("53rd Street at Martin Luther King Junior Way, west carriageway", (14628.0, 11241.0),
     "a light patch 13 m by 3 m at n 11240 to 11243, too bright and wide for lines: a vehicle or a repair"),
    ("5th Street at Market Street, West Oakland", (13390.0, 7152.0), "a light strip across 5th, one band only"),
    ("52nd Street at Martin Luther King Junior Way", (14700.0, 11133.0), "light strokes on the east carriageway, not two rows"),
    ("54th Street at Martin Luther King Junior Way", (14618.0, 11324.0), "a light block on the east carriageway"),
    ("59th Street at Martin Luther King Junior Way", (14494.0, 11914.0), "faint transverse strokes"),
    ("60th Street at Martin Luther King Junior Way", (14499.0, 12017.0), "faint transverse strokes"),
    ("Dartmouth Street at Masonic Avenue, Albany", (12644.0, 16425.0), "faint lines"),
    ("Masonic Avenue at Solano Avenue, Albany", (12482.0, 17057.0), "faint lines along Masonic"),
    ("Cutting Boulevard at Kearney Street, Richmond", (10353.0, 20965.0), "one light line"),
    ("Conlon Avenue at San Pablo Avenue, Richmond", (10033.0, 21392.0), "light lines, crossed by shadows"),
    ("22nd and 23rd Streets at Carlson Boulevard, Richmond", (7732.0, 21667.0), "light lines beside the viaduct"),
)


class Kept(NamedTuple):
    place: str
    centre: tuple[float, float]  # world east, north (metres)
    radius: float                # the paint within this of centre is the kept one (street_markings.KEPT_PAINT)
    tile: str                    # the near tile it was taken from
    source: str


# places where the paint keeps an earlier drawing, because every later layout paints them worse.
# street_markings.KEPT_PAINT holds the lines, taken from the earlier code
KEPT = (
    Kept("Telegraph Avenue where it parts into a one-way pair, 15160,10760", (15159.0, 10757.0), 18.0, "near_s25500",
         "the pair fans out 30 degrees; every later layout ran the double yellow down the middle of the V, across both ways"),
    Kept("Adeline Street north of Martin Luther King Junior Way, 14497,12690", (14497.0, 12690.0), 9.0, "near_s27500",
         "a 13 m yellow the later layouts lose to a crossing fault where the two roads meet"),
)


# places where each stretch of road within the radius takes the old layout (street_corridors_old),
# whatever the picker's counts, because every later layout paints these worse (street_markings.picked). All lie within 40 m of the track, so a rider sees them.
AS_OLD = (
    Kept("Adeline Street at Ashby, 14600,12950", (14600.0, 12950.0), 10.0, "near_s28000",
         "the later layouts lose the double yellow and the bike lanes' lines beside the track"),
    Kept("Adeline Street south of Ashby, 14578,12881", (14578.0, 12881.0), 5.0, "near_s28000", "a lane count worse"),
    Kept("a junction by the viaduct, 10509,20787", (10509.0, 20787.0), 5.0, "near_s38000",
         "short stray white lines and a yellow that ends early"),
)

# places where each stretch within the radius takes the new layout (street_corridors) whatever the picker's counts: the
# old one won there on the counts but draws what today's paint does not (street_markings.picked)
AS_NEW = (
    Kept("the divided road beside the track at Daly City, -3150,-3680", (-3152.6, -3678.6), 12.0, "near_s-3000",
         "the old layout's 280 m solid white line weaving down the lanes and a broken median yellow, 16 m from the track"),
    Kept("7th Street's north side under the West Oakland viaduct, 11790,7766", (11790.0, 7766.0), 4.0, "near_s19000",
         "the old layout's kerb-side white lines follow the mapped road's bends, up to 4 m off the kerb"),
    Kept("7th Street's south side west of Union Street, 10790,7957", (10790.0, 7957.0), 2.0, "near_s18000",
         "the old layout's kerb-side white line runs from the kerb to 4 m off it, 10 m from the track"),
)


def inside(m: Measured, xy: np.ndarray) -> np.ndarray:
    x0, y0, x1, y1 = m.box
    return (xy[:, 0] >= x0) & (xy[:, 0] <= x1) & (xy[:, 1] >= y0) & (xy[:, 1] <= y1)


def measured_at(name: str, xy: np.ndarray, field: str) -> np.ndarray:
    """A measured field (lanes, width_m, median_m) at each point xy (n, 2) of a road of this name; NaN where none is."""
    out = np.full(len(xy), np.nan)
    for m in MEASURED:
        if m.name == name and getattr(m, field) is not None:
            out[inside(m, xy)] = getattr(m, field)
    return out


def lanes_at(name: str, xy: np.ndarray) -> np.ndarray:
    """The measured through lanes each way at each point xy (n, 2) of a road of this name; NaN where none is."""
    return measured_at(name, xy, "lanes")


def width_at(name: str, xy: np.ndarray) -> np.ndarray:
    """The measured kerb-to-kerb width (a divided road's: each carriageway's); NaN where none is."""
    return measured_at(name, xy, "width_m")


def median_at(name: str, xy: np.ndarray) -> np.ndarray:
    """The measured planted median of a divided road; NaN where none is."""
    return measured_at(name, xy, "median_m")


def kerb_lined(name: str, xy: np.ndarray) -> np.ndarray:
    """Where the aerial shows a line along the parking strip of a road of this name."""
    out = np.zeros(len(xy), bool)
    for m in MEASURED:
        if m.name == name and m.kerb_line:
            out |= inside(m, xy)
    return out


if __name__ == "__main__":
    pts = np.array([[-1546.0, -2814.0], [0.0, 0.0]])
    got = lanes_at("Alemany Boulevard", pts)
    assert got[0] == 3 and np.isnan(got[1]), got
    assert np.isnan(lanes_at("Fairmount Avenue", pts)).all()
    assert np.isnan(lanes_at("San Pablo Avenue", np.array([[10841.0, 19951.0]]))).all()
    assert not kerb_lined("Alemany Boulevard", pts).any()
    assert 684211876 in LADDERS
    assert all(w.style in ("bars", "lines") and w.tile.startswith("near_s") for w in SEEN_WALKS)
    assert width_at("John Daly Boulevard", np.array([[-2715.0, -3515.0]]))[0] == 10.0
    assert median_at("San Pablo Avenue", np.array([[10841.0, 19951.0]]))[0] == 3.5
    assert np.isnan(lanes_at("John Daly Boulevard", np.array([[-2715.0, -3515.0]]))).all()
    print("ok")
