"""The other track's tunnels: the southbound track beside the player's, built with the same kits.

Between stations BART's two tracks run in twin bores (J. David Rogers and Ralph B. Peck,
"Engineering Geology of the Bay Area Rapid Transit (BART) System, 1964-75", 2000: "The twin
tunnels were lined with 30 inch wide steel ring liners"; mirror at
http://sonic.net/~mly/www.geolith.com/bart/). Where they run is OpenStreetMap's, through
assets/sf/centerline_other.json, whose points carry s_main, the player's arclength beside them.
Each of the player's sections is repeated along the other track over the same s_main range with
the same kit, tint and lights on the regular grid (the film only shows the player's side). The
double box and crossovers ("wide") already hold the other track in their bay, and the twin boxes
behind the two portals already build its box (tunnel_layout.TWIN_BOX), so those are left out here
and no wall is doubled. Its walkway is on its own left, toward the player's bore, as the player's
is toward it (sections.json, walkway and other track both on the left).

Imported by build_tunnels.py (--track other). Reads assets/sf/centerline_other.json.
"""
import json

import numpy as np

from tunnel_common import OTHER_CENTERLINE, Track
from tunnel_layout import TWIN_BOX


def other_track(main: Track) -> tuple[Track, callable]:
    """The other track as a Track on its own arclength, and its s -> the player's s. Its file
    gives no heights (its vertical_profile note), so the rails are at the player's height beside."""
    data = json.loads(OTHER_CENTERLINE.read_text())
    pts = np.array(data["points"])  # s, east, north, up, s_main
    xyz = np.column_stack([pts[:, 1], pts[:, 2], main.pos(pts[:, 4])[:, 2]])
    s, s_main = pts[:, 0], pts[:, 4]
    return Track(s, xyz, data), lambda q: np.interp(q, s, s_main)


# Where a station model leaves the other track bare at one of its ends, the other bore runs on into
# the station's 20 m end zone (STATION_BOX_M) up to the platform: {where the bore ends, where it now
# ends}, in the player's arclength. Found by sampling the reverse lines for any tunnel or station
# mesh beside and over the train (a gap there shows as a black void): Embarcadero's south end, 16th St's
# and Glen Park's north ends and Glen Park's south end. At Glen Park, 16th St and 24th St (EXTRA below) the ends lie
# inside the thickness of the stations' end walls: the faces stood 0.4 to 1.3 m in front of them, dark slabs on the platforms.
INTO_STATION = {10108.9: 10128.9, 6465.1: 6458.67, 2382.9: 2364.35, 2129.4: 2148.86,
                9779.3: 9778.0}  # Montgomery's north headwall: up to its face, over the mirrored stub, or wedges show between the two
# 24th St's north end is the crossover's ("wide", whose bay holds the other track), which stops at
# the station's end zone: the other track gets its own box over that zone (s 5036 to 5055).
EXTRA = [{"s0": 5036.22, "s1": 5055.0, "kit": "box", "source": "24th St north end zone, ASSUMED box"}]


def into_station(r: dict) -> dict:
    """r with an end moved into the station beside it where INTO_STATION lists that end."""
    out = dict(r)
    for end, to in INTO_STATION.items():
        if abs(r["s1"] - end) < 0.5 and to > end:
            out["s1"] = to
        if abs(r["s0"] - end) < 0.5 and to < end:
            out["s0"] = to
    return out


def other_sections(sections: list[dict]) -> list[dict]:
    """The player's built sections carried over to the other track, in its own arclength, without
    the wide sections and twin boxes that already hold it."""
    pts = np.array(json.loads(OTHER_CENTERLINE.read_text())["points"])
    order = np.argsort(pts[:, 4])
    main_sorted, other_sorted = pts[order, 4], pts[order, 0]  # the player's s rises as the other's falls
    rows = []
    tint_of = lambda s: next((r["tint"] for r in sections if r["kit"] != "wide" and r["s0"] - 50 <= s <= r["s1"] + 50), None)  # noqa: E731
    extra = [{**e, "tint": tint_of(e["s0"])} for e in EXTRA if tint_of(e["s0"]) is not None and
             any(r["s0"] <= e["s1"] + 1 and e["s0"] - 1 <= r["s1"] for r in sections)]
    for r in [into_station(r) for r in sections] + extra:
        if r["kit"] == "wide" or (r["kit"] == "box" and any(t0 <= r["s0"] and r["s1"] <= t1 for t0, t1 in TWIN_BOX)):
            continue
        if r["s1"] < main_sorted[0] or r["s0"] > main_sorted[-1]:
            continue
        a, b = sorted(float(v) for v in np.interp([r["s0"], r["s1"]], main_sorted, other_sorted))
        if b - a > 1.0:
            rows.append({"s0": a, "s1": b, "kit": r["kit"], "tint": r["tint"], "landmarks": False,
                         "source": f"other track beside {r['source']}"})
    return sorted(rows, key=lambda r: r["s0"])
