"""Colma, South San Francisco, San Bruno and Millbrae (house_districts.py): cream and tan houses of the 1940s to 60s
with the garage standing forward under its own gable, two-storey apartment blocks entered from an outside gallery,
and low concrete workshops round a yard. The line is in a tunnel or a cut for most of it; buildings show at Colma,
from San Bruno's portal (s -14070) to the airport, and to Millbrae, mostly 65 m off and farther, so only large
parts are built.

References, looked at only:
  [AIR]  the NAIP aerial, data/open_air/red_south/aerial_s-14500.jpg: s -14030 to -14190, 65 m left of the track, are
         long flat-roofed workshops round a truck yard; s -14210 to -14280 flat-roofed apartment blocks, two of them
         round a court; pitched roofs behind
  [CAB]  BART's 2025 Cab Cam at 40.7 to 42.4 s (s -14500 to -14250): low white, cream and grey walls behind trees
Which building has which part, and all sizes, are ASSUMED.

  tools/lidar/.venv/bin/python blender/district_peninsula.py      runs the check
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import house_details as details  # noqa: E402
import house_fronts as fronts  # noqa: E402
from district_daly_city import IRON, foot, level_yard, room, sample, storeys_of, wall_on  # noqa: E402

PAINTS = {
    "house": ((22, (238, 237, 230)), (20, (234, 225, 204)), (16, (218, 204, 178)), (9, (200, 182, 154)), (11, (206, 208, 206)), (6, (166, 170, 170)),
              (5, (186, 194, 170)), (4, (240, 229, 188)), (3, (188, 204, 214)), (3, (226, 198, 178)), (1, (138, 114, 96))),
    "flats": ((28, (236, 231, 219)), (24, (222, 209, 184)), (16, (204, 190, 166)), (14, (212, 212, 208)), (8, (176, 178, 174)), (6, (226, 202, 180)), (4, (186, 196, 182))),
    "shop": ((30, (234, 229, 216)), (24, (216, 200, 172)), (20, (226, 226, 222)), (12, (196, 182, 160)), (8, (180, 182, 180)), (6, (206, 168, 144))),
    "works": ((30, (222, 221, 214)), (24, (212, 203, 184)), (20, (198, 198, 194)), (14, (186, 174, 154)), (8, (170, 174, 174)), (4, (188, 200, 204))),
}
LONG_M, LARGE_M2, LOW_M = 21.0, 230.0, 5.0  # a flat-roofed building this long, large and low is a workshop, a taller one apartments [AIR]
GALLERY_OUT, GALLERY_POST_M = 1.3, 3.8
GARAGE_OUT, GARAGE_W = 1.6, 5.8
BANDS = ((150, 62, 48), (58, 92, 116), (74, 104, 82), (196, 152, 74), (96, 98, 100))


def kind(row: dict, ring: np.ndarray, height: float) -> str | None:
    """Workshops and apartment blocks that OpenStreetMap does not name: long, large and flat-roofed."""
    long = np.hypot(*(np.roll(ring, -1, axis=0) - ring).T).max()
    if row.get("roof") != "flat" or row.get("works") or row.get("shop") or row.get("type") == "apartments":
        return None
    if long < LONG_M or not LARGE_M2 < abs(fronts.area(ring)) < fronts.BOX_M2:
        return None
    return "works" if height < LOW_M else "flats" if height < fronts.FLATS_STOREYS * fronts.STOREY_M else None


def gallery(b, w: details.Wall) -> None:  # noqa: ANN001
    """The outside walks of a walk-up block: a slab and a railing on each upper storey, posts from the ground to
    the roof and a stair at the end nearer the street."""
    n, d = storeys_of(b), GALLERY_OUT
    step = (b.eave - b.base) / n
    for j in range(1, n):
        z = b.base + j * step
        w.box(0.2, w.length - 0.2, z - 0.2, z, d, details.TRIM, "ftblr")
        w.box(0.2, w.length - 0.2, z + 0.12, z + 0.95, d - 0.04, IRON if b.seed % 2 else details.TRIM, "flr", d - 0.06)
    w.box(0, w.length, b.eave - 0.2, b.eave + 0.05, d + 0.3, details.TRIM, "ftblr")
    count = max(2, int(w.length / GALLERY_POST_M) + 1)
    for x in np.linspace(0.2, w.length - 0.34, count):
        w.box(x, x + 0.14, foot(b), b.eave - 0.2, d, details.TRIM, "flr", d - 0.14)
    low, high, x0, x1 = b.base, b.base + step, 0.6, 0.6 + 1.5 * step
    if w.length > x1 + 4.0 and level_yard(b) and room(b, w.a, w.a + w.along * w.length, d + 0.95):
        for out, order in ((d + 0.95, 1), (d + 0.02, -1)):
            w.quad(((x0, out, low - 0.3), (x1, out, high - 0.3), (x1, out, high + 0.9), (x0, out, low + 0.9))[::order], details.CONCRETE)
        w.quad(((x0, d + 0.95, low), (x1, d + 0.95, high), (x1, d, high), (x0, d, low)), details.CONCRETE)


def garage_wing(b, w: details.Wall, right: bool) -> None:  # noqa: ANN001
    """The garage of a ranch house, a little in front of the rest, with a gable over its door."""
    out, wide = GARAGE_OUT, GARAGE_W
    x0 = w.length - wide if right else 0.0
    x1, top = x0 + wide, b.eave - 0.1
    peak = top + 0.2 * wide
    w.box(x0, x1, b.base, top, out, b.paint, "f", uv=fronts.cell_uv("row_ground", 6, 0.0, wide))
    w.box(x0, x1, b.base, top, out, b.paint, "lr")
    w.box(x0, x1, foot(b), b.base, out, b.paint, "flr")
    w.out.add([w.at(*c) for c in ((x0, out, top), (x1, out, top), ((x0 + x1) / 2, out, peak))], w.plain[:3], b.paint)
    mid, far, e = (x0 + x1) / 2, out + 0.35, 0.3
    roof = tuple(fronts.roof_paint(np.array(b.row.get("roof_rgb", (108, 108, 113)))))
    for eave, flip in ((x0 - e, 1), (x1 + e, -1)):
        low = top - e * 0.4
        w.quad(((eave, far, low), (mid, far, peak), (mid, 0, peak), (eave, 0, low))[::flip], roof)
        w.quad(((eave, far, low - 0.16), (mid, far, peak - 0.16), (mid, far, peak), (eave, far, low))[::flip], details.TRIM)


def pilasters(b, w: details.Wall) -> None:  # noqa: ANN001
    """A tilt-up or block wall's piers, between its bays, and a painted band under the roof."""
    n = max(1, int(round(w.length / fronts.LOT_M)))
    tone = tuple(0.9 * v for v in b.paint)
    for j in range(n + 1):
        x = min(max(w.length * j / n - 0.22, 0.0), w.length - 0.44)
        w.box(x, x + 0.44, foot(b), b.eave, 0.16, tone, "flr")
    w.box(0, w.length, b.eave - 0.42, b.eave - 0.05, 0.1, BANDS[b.seed // 5 % len(BANDS)] if b.seed % 2 else details.TRIM, "ftb")


def office_end(b, w: details.Wall) -> None:  # noqa: ANN001
    """The short end of a workshop, where its office is: a door and a window instead of a blank wall."""
    group = f"works_{b.finish if b.finish in ('ribs', 'block') else 'block'}"
    w.quad(((0, 0.05, b.base), (w.length, 0.05, b.base), (w.length, 0.05, b.eave), (0, 0.05, b.eave)), b.paint, fronts.cell_uv(group, 3))


def store_entrance(b, w: details.Wall) -> None:  # noqa: ANN001
    """The raised portal over a large store's doors, in the chain's colour; no name on it."""
    mid, half, high, tone = w.length * 0.5, min(5.0, w.length * 0.18), b.eave + 1.6, BANDS[b.seed % len(BANDS)]
    for x in (mid - half, mid + half - 0.8):
        w.box(x, x + 0.8, foot(b), high, 0.9, b.paint, "flr")
    w.box(mid - half, mid + half, b.base + 3.0, high, 0.9, b.paint, "ftblr", -0.4)
    w.box(mid - half + 1.0, mid + half - 1.0, high - 1.8, high - 0.5, 1.0, tone, "ftblr", 0.9)
    w.quad(((mid + half, -0.4, b.eave), (mid - half, -0.4, b.eave), (mid - half, -0.4, high), (mid + half, -0.4, high)), b.paint)


def extras(b) -> None:  # noqa: ANN001
    if b.site.d_track > details.EDGE_M:
        return
    seen = [(float(np.hypot(*(q - p))), k, p, q) for k, p, q, level in b.walls(5.0) if level >= details.NEAR or k == b.street()]
    if not seen:
        return
    length, k, p, q = max(seen, key=lambda s: s[0])
    w = wall_on(b, p, q)
    if b.kind == "flats" and storeys_of(b) in (2, 3) and length > 14.0 and b.seed % 3 and room(b, p, q, GALLERY_OUT):
        gallery(b, w)
    elif b.kind == "house" and storeys_of(b) == 1 and length > GARAGE_W + 4.0 and k == b.street() and room(b, p, q, GARAGE_OUT):
        garage_wing(b, w, bool(b.seed % 2))
    elif b.kind == "works":
        for long, _, s, e in seen:
            if long < 1.5 * fronts.LOT_M:
                office_end(b, wall_on(b, s, e))
            else:
                pilasters(b, wall_on(b, s, e))
    elif b.kind == "shop" and length > 22.0 and k == b.street() and room(b, p, q, 1.2):
        store_entrance(b, w)


def check() -> None:
    long = np.array([(0, 0), (30, 0), (30, 12), (0, 12)], float)
    flat = {"roof": "flat", "type": "yes"}
    assert kind(flat, long, 3.4) == "works" and kind(flat, long, 8.5) == "flats"
    assert kind({**flat, "roof": "hipped"}, long, 3.4) is None and kind(flat, long / 2, 3.4) is None
    for what, ring, height in (("flats", long, 6.2), ("house", long / 2, 3.0), ("works", long, 4.0), ("shop", long, 5.0)):
        b = sample(ring, height, details.NEAR, what, seed=1000)
        extras(b)
        count = sum(len(c) - 2 for c in b.out.co)
        assert 10 < count < 160, (what, count)
        for c, uv in zip(b.out.co, b.out.uv):
            assert len(c) == len(uv) and np.isfinite(c).all() and c[:, 1].min() > -2.4, what
    b = sample(long / 2, 3.0, details.NEAR, "house", seed=1000)
    garage_wing(b, wall_on(b, b.ring[0], b.ring[1]), False)
    slopes = [np.cross(c[1] - c[0], c[2] - c[0])[2] for c in b.out.co if len(c) == 4 and np.ptp(c[:, 2]) > 0.5 and np.ptp(c[:, 1]) > 1.0 and np.ptp(c[:, 0]) > 1.0]
    assert len(slopes) == 2 and min(slopes) > 0, "the garage's roof faces up"
    print("district_peninsula: ok")


if __name__ == "__main__":
    check()
