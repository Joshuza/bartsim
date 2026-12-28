"""Huntington Avenue before San Bruno station as it really is.

Everywhere else the streets get one width for their kind, because OpenStreetMap has no widths (street_surfaces.py). Here four
roadways run side by side in front of the station, and at those widths they grew into one sheet of asphalt 40 m wide. So this
stretch, 525 m of it, is traced from the public aerial instead: the kerbs, the medians, the island beside the drop-off lane, the
path across the street, and every painted line.

  tools/lidar/.venv/bin/python pipeline/san_bruno_huntington.py --check    the self-check
street_surfaces.py and street_markings.py call the rest.

Reads  data/red_line/ground/san_bruno_trace.json: x, y in metres on the track's frame (its source is in the file)
"""
from __future__ import annotations

import functools
import json
import sys

import numpy as np
import shapely
from shapely.geometry import LineString, Polygon
from shapely.ops import substring

import red_line_ground as rg  # puts blender/ on the path
from shoreline import polygons

LANE_M, GUTTER_M = 3.5, 0.5   # outside the trace a one-way street is as wide as its mapped lanes, with a gutter each side
TAPER_S = (-12500.0, -12440.0, -11570.0, -11500.0)  # it widens to its kind's usual width again at the tiles' ends
CORNER_R_M, NOSE_R_M = 3.0, 0.9  # the kerb's radius at a corner and round an island's end
KERB_W_M = 0.15               # a planted bed keeps its kerb's width of concrete
LINE_M, WIDE_M, GAP_M = 0.10, 0.30, 0.10  # lane lines 4 in, stop and crosswalk lines 12 in, between the two yellow lines 4 in
DASH_M, SPACE_M = 3.05, 9.15  # 10 ft dashes, 30 ft gaps (California MUTCD 3A.06)
WHITE, YELLOW, RED = 0, 1, 2
RED_UP_M = 0.155              # the drop-off island's red kerb, over the asphalt
FADE_M, FADE_STEPS = 18.0, 4      # past the traced stretch its dark asphalt fades into the paler streets
# sRGB as painted (see street_surfaces.ASPHALT). Beside the paler streets around it this asphalt is an albedo of 0.07, as in the
# aerial, where it is about half as bright as the sidewalks.
ASPHALT = (39, 40, 41)


@functools.cache
def trace() -> dict:
    return json.loads((rg.OUT / "san_bruno_trace.json").read_text())


def merged(rings: list) -> shapely.Geometry:
    return shapely.union_all([shapely.make_valid(Polygon(r)) for r in rings])


@functools.cache
def zone() -> shapely.Geometry:
    """The traced stretch, from the station's walls to the houses' fronts."""
    return merged([trace()["zone"]])


@functools.cache
def parts() -> dict[str, shapely.Geometry]:
    """The traced stretch as asphalt ("road"), concrete at kerb height ("walk") and planted beds ("bed")."""
    t = trace()
    asphalt = shapely.union_all([merged(street).buffer(CORNER_R_M, quad_segs=4).buffer(-CORNER_R_M, quad_segs=4) for street in t["asphalt"]])
    islands = merged(t["islands"]).buffer(-NOSE_R_M, quad_segs=4).buffer(NOSE_R_M, quad_segs=4)
    road = asphalt.difference(islands).simplify(0.02)
    raised = shapely.union_all([zone(), merged(t["walks"])]).difference(road)
    paved = shapely.union_all([merged(t["walks"]), islands.difference(merged(t["beds"]))])
    bed = raised.difference(paved).intersection(raised.buffer(-KERB_W_M, join_style="mitre"))
    bed = shapely.union_all(polygons(bed.buffer(-0.2).buffer(0.2), 1.0))
    return {"road": road, "walk": raised.difference(bed), "bed": bed}


def widths(line: rg.Line, ways: list[tuple[dict, np.ndarray]], usual: dict[str, float]) -> list[tuple[dict, np.ndarray]]:
    """The ways near the traced stretch, its one-way roadways cut short and marked with their lanes' width ("drawn_m")."""
    out = []
    for tags, xy in ways:
        kind = tags.get("highway")
        if kind != "tertiary" or tags.get("oneway") != "yes":
            out.append((tags, xy))
            continue
        path = LineString(xy)
        cuts = np.linspace(0, path.length, max(int(path.length // 6), 1) + 1)
        lanes = int(tags.get("lanes", 2)) * LANE_M + 2 * GUTTER_M
        for a, b in zip(cuts, cuts[1:]):
            piece = shapely.get_coordinates(substring(path, a, b))
            s = float(line.measure(piece.mean(0)[None])[0][0])
            share = np.interp(s, TAPER_S, (0.0, 1.0, 1.0, 0.0))
            out.append(({**tags, "drawn_m": usual[kind] + share * (lanes - usual[kind])}, piece))
    return out


def openings(asphalt: shapely.Geometry) -> shapely.Geometry:
    """The lines where the other streets' asphalt meets the traced one."""
    return asphalt.boundary.intersection(parts()["road"].buffer(0.1))


def bands(asphalt: shapely.Geometry) -> list[shapely.Geometry]:
    """The other streets' asphalt cut into strips by the way from the openings, so that a fade has corners to run over."""
    lines, out = openings(asphalt), []
    for k in range(1, FADE_STEPS + 1):
        near = lines.buffer(FADE_M * k / FADE_STEPS)
        out.append(asphalt.intersection(near))
        asphalt = asphalt.difference(near)
    return [*out, asphalt]


def shade(xy: np.ndarray, asphalt: shapely.Geometry, pale: tuple[int, int, int]) -> np.ndarray:
    """What the pale asphalt's colour is multiplied by at points: at an opening it looks like the traced asphalt, 1 past the fade."""
    dark = (np.mean(ASPHALT) / np.mean(pale)) ** 2.2  # the pictures are sRGB, corner colours are linear
    return np.interp(shapely.distance(shapely.points(xy), openings(asphalt)), (0, FADE_M), (dark, 1.0))


def along(xy: np.ndarray) -> np.ndarray:
    """(metres along the street, metres to the left of its middle) of points, for pictures that run with the street."""
    axis = LineString(trace()["axis"])
    at = shapely.line_locate_point(axis, shapely.points(xy))
    foot, ahead = (shapely.get_coordinates(shapely.line_interpolate_point(axis, np.clip(at + d, 0, axis.length))) for d in (0.0, 0.5))
    back = shapely.get_coordinates(shapely.line_interpolate_point(axis, np.clip(at - 0.5, 0, axis.length)))
    t = (ahead - back) / np.linalg.norm(ahead - back, axis=1)[:, None]
    d = xy - foot
    return np.column_stack([at, t[:, 0] * d[:, 1] - t[:, 1] * d[:, 0]])


def painted() -> list[tuple[LineString, float, int]]:
    """(line, width, colour) of everything painted on the asphalt."""
    out = []
    for row in trace()["lines"]:
        path, colour = LineString(row["points"]), YELLOW if row["colour"] == "yellow" else WHITE
        if row["kind"] == "dashes":
            out += [(substring(path, a, a + DASH_M), LINE_M, colour) for a in np.arange(0, path.length - DASH_M, DASH_M + SPACE_M)]
        elif row["kind"] == "double":
            out += [(path.offset_curve(side * (GAP_M + LINE_M) / 2), LINE_M, colour) for side in (-1, 1)]
        else:
            out.append((path, LINE_M if row["kind"] == "solid" else WIDE_M, colour))
    return out


def arrows() -> list[np.ndarray]:
    """The lane arrows as quads (4, 2): a stem 2.4 m long and a head, as on the street, ahead or to the left (Caltrans plan A24A)."""
    stem, tip = [(-1.2, 0.08), (-1.2, -0.08), (0.9, -0.08), (0.9, 0.08)], [(0.9, 0.35), (0.9, -0.35), (1.9, -0.01), (1.9, 0.01)]
    turn = [(0.74, 0.08), (0.9, 0.08), (0.9, 0.55), (0.74, 0.55)]
    head = [(0.45, 0.55), (1.2, 0.55), (0.83, 1.15), (0.82, 1.15)]
    out = []
    for row in trace()["arrows"]:
        at = np.array(row["at"])
        a = (np.array(row["to"]) - at) / np.linalg.norm(np.array(row["to"]) - at)
        turned = np.array([a, [-a[1], a[0]]])
        out += [at + np.array(q) @ turned for q in ([stem, turn, head] if row["kind"] == "left" else [stem, tip])]
    return out


def red_kerb() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(vertices, heights over the asphalt, quads) of the red paint on the drop-off island's kerb, its top and its side."""
    island = merged([trace()["islands"][0]]).buffer(-NOSE_R_M, quad_segs=4).buffer(NOSE_R_M, quad_segs=4)
    ring = shapely.geometry.polygon.orient(island).exterior
    rail = LineString(trace()["railing"])
    rings = [np.asarray(shapely.segmentize(LineString(ring.coords), 4.0).coords)]
    edge = rings[0]
    t = np.roll(edge[:-1], -1, 0) - np.roll(edge[:-1], 1, 0)
    n = np.column_stack([-t[:, 1], t[:, 0]]) / np.linalg.norm(t, axis=1)[:, None]  # to the inside
    n = np.vstack([n, n[:1]])
    rows = [edge + 0.14 * n, edge - 0.008 * n, edge - 0.008 * n]
    k = np.arange(len(edge) - 1)
    near = np.array([rail.distance(shapely.Point(p)) for p in (edge[:-1] + edge[1:]) / 2]) < 0.8  # the side of the drop-off lane
    k, m = k[near], len(edge)
    quads = np.vstack([np.column_stack([k + r * m, k + r * m + m, k + r * m + m + 1, k + r * m + 1]) for r in (0, 1)])
    return np.vstack(rows), np.repeat([RED_UP_M, RED_UP_M, 0.0], m), quads[:, ::-1]


def check() -> None:
    p = parts()
    assert all(a.intersection(b).area < 0.5 for a, b in ((p["road"], p["walk"]), (p["road"], p["bed"]), (p["walk"], p["bed"]))), "the parts lie side by side"
    assert abs(sum(g.area for g in p.values()) - shapely.union_all(list(p.values())).area) < 1, "and fill the stretch"
    rail = LineString(trace()["railing"])
    assert p["walk"].buffer(0.05).contains(rail), "the railing stands on its island"
    for row in trace()["lines"]:
        path = LineString(row["points"])
        assert path.intersection(p["road"]).length > 0.93 * path.length, f"a {row['kind']} line lies on the asphalt, not {path.intersection(p['road']).length / path.length:.2f}"
    verts, up, quads = red_kerb()
    assert len(quads) > 60 and quads.max() < len(verts) == len(up)
    print({k: round(g.area) for k, g in p.items()}, "m2")


if __name__ == "__main__" and "--check" in sys.argv:
    check()
    print("san_bruno_huntington checks pass")
