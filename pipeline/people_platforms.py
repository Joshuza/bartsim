"""Where people may stand on the Red line's platforms outside San Francisco, for sim/src/people.js.

The SF platforms are written by hand in sim/src/peoplePlacement.js (PLATFORMS) and peopleFlow.js
(EXITS). Every other Red station's builder writes data/stations/<key>/people.json in the Red north
frame (assets/sf/centerline_red.json: s its arclength, l metres left of the Richmond-bound track):

  name      the station as centerline_red.json names it
  kind      "island" or "side";  side: "left", "right" or "both", where the platform is from that track
  edge      |l| of the platform edge on the track's side;  centre (island) its centre line's l;
  back      (side platform) |l| of the platform's back wall;  top: platform top over the rail;
  inner     how close to the centre line or the back wall people may stand
  obstacles [[s0, s1, l0, l1]] boxes on the platform, used here only to find the back wall of a side platform:
            what people walk round is read from the finished model (pipeline/people_floors.py)
  exits     [[s, l, dir, rise_deg, kind]]

This gathers them, with every Red station's s_center (people.js tells from those which way a route
runs), into assets/people/platforms_red.json. Run from the repo root:  python3 pipeline/people_platforms.py

The builders draw every platform 1.66 m from the track with its top 1.07 m over the rail. BART's own are 1.616 m
and 0.991 m, so a station model is fitted to those by data/stations/platform_fit/fit.py NAME before
it is installed. Unfitted, the train's doors stand 7.7 cm off the edge. The fit moves the model only: its people.json
keeps the drawn numbers. So a station already fitted in platforms_red.json keeps its fitted edge, top and `down`
(how far the floor went) while its people.json still has the drawn ones. Then run pipeline/people_floors.py.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CENTERLINE = ROOT / "assets" / "sf" / "centerline_red.json"
OUT = ROOT / "assets" / "people" / "platforms_red.json"
SAN_FRANCISCO = (0.0, 10642.0)  # the subway stations between these, whose platforms are in peoplePlacement.js
MILLBRAE_LEG = ROOT / "assets" / "sf" / "centerline_red_millbrae.json"  # Millbrae to SFO
HALF_PLATFORM_M = 120.0  # BART's platforms are 213 m long (700 ft); a stair may start a little past the end
STRIP_M = 0.61  # 24 in, ADA 705: the yellow strip people stand behind


def red_stations(millbrae_leg: list, main_line: list) -> list:
    """Every Red station once. SFO is in both files: its trains leave by the way they came, so the leg from
    Millbrae has an arclength of its own there (214 m off). The station model, its exits and its obstacles
    are on the main line, so the main line's SFO is the one kept."""
    return list({st["name"]: st for st in [*millbrae_leg, *main_line]}.values())


def check_on_platform(d: dict, s_center: float) -> None:
    """Stops if a station's exits are not round its centre. The game looks for the platform floor there, and
    where it finds none it leaves the station empty without a word."""
    off = [e[0] for e in d.get("exits", []) if abs(e[0] - s_center) > HALF_PLATFORM_M]
    if off:
        raise SystemExit(f"{d['name']}: exits at s {off} are more than {HALF_PLATFORM_M:.0f} m from its centre, {s_center}. Nothing written.")


def platform(d: dict, on_right: bool) -> tuple[dict, list]:
    """people.js's PLATFORMS shape. A platform on the track's right (centerline_red.json's
    platform_side) is stored with l made positive; people.js turns it back with the route's own
    platform_side. A side platform's back wall is a metre past its furthest obstacle, at least 4 m
    from the edge [ASSUMED]: people.js only keeps spots whose ray lands on the platform floor."""
    sign = -1.0 if on_right else 1.0
    island = d["kind"] == "island"
    near = [abs(l) for b in d.get("obstacles", []) for l in b[2:] if sign * l > 0]
    back = d.get("back") or max([d["edge"] + 3.0, *near]) + 1.0
    out = {"kind": d["kind"], "edge": d["edge"], "strip": d["edge"] + STRIP_M, "centre": d["centre"] if island else back,
           "inner": d["inner"], "top": d["top"]}
    assert out["strip"] + 0.3 < out["centre"] - out["inner"], (d["name"], "no room to stand")
    # an exit may carry a sixth value, across: a level doorway walked through across the track (metres in l),
    # and a seventh, deep: a stair's landing, which people cross on a way up; on a way down they go out of sight there,
    # unless an eighth, foot, says how far down the way goes on in plain sight: then they cross the landing and walk down to it.
    # A ninth, rail, is the l of a handrail up a stair's middle: l is then the middle of one half, and each way takes its own
    exits = [{"s": e[0], "l": sign * e[1], "dir": int(e[2]), "rise": e[3], "kind": e[4], **({"across": sign * e[5]} if len(e) > 5 and e[5] else {}), **({"deep": e[6]} if len(e) > 6 and e[6] else {}), **({"foot": e[7]} if len(e) > 7 and e[7] else {}), **({"rail": sign * e[8]} if len(e) > 8 and e[8] else {})}
             for e in d.get("exits", [])]
    return out, exits


def kept_fit(drawn: dict, before: dict | None) -> dict:
    """A platform as its people.json draws it, with the fit (platform_fit.py) it had in platforms_red.json kept: the edge, top
    and down, the strip as wide as drawn. A platform never fitted, or drawn lower than before, is taken as drawn.
    Known limit: a station built again and installed without the fit keeps its old fit too; reading the model's own
    top (fit.py measure) would tell, once that tool lives in pipeline/."""
    if not before or "down" not in before or drawn["top"] <= before["top"]:
        return drawn
    return {**drawn, "edge": before["edge"], "strip": round(before["edge"] + drawn["strip"] - drawn["edge"], 3),
            "top": before["top"], "down": before["down"]}


def below_fit(exits: list, platform: dict) -> list:
    """The fit (platform_fit.py) lowers the platform by down but leaves what lies below the rails where it is, so a way down's
    landing (deep) and foot are that much nearer the fitted top (del Norte's tower riders sank 10 cm into its floor)."""
    down = platform.get("down", 0.0)
    if not down:
        return exits
    near = lambda e, k: {k: round(e[k] - down, 3)} if k in e and e["rise"] < 0 else {}  # noqa: E731
    return [{**e, **near(e, "deep"), **near(e, "foot")} for e in exits]


def main() -> None:
    old = json.loads(OUT.read_text())["stations"] if OUT.exists() else {}
    listed = red_stations(json.loads(MILLBRAE_LEG.read_text())["stations"], json.loads(CENTERLINE.read_text())["stations"])
    stations = {st["name"]: {"s_center": st["s_center"]} for st in listed}
    sides = {st["name"]: st.get("platform_side") for st in listed}
    for path in sorted((ROOT / "data" / "stations").glob("*/people.json")):
        d = json.loads(path.read_text())
        assert d["name"] in stations, (path, "not a station of centerline_red.json")
        check_on_platform(d, stations[d["name"]]["s_center"])
        drawn, stations[d["name"]]["exits"] = platform(d, sides[d["name"]] == "right")
        stations[d["name"]]["platform"] = kept_fit(drawn, old.get(d["name"], {}).get("platform"))
        stations[d["name"]]["exits"] = below_fit(stations[d["name"]]["exits"], stations[d["name"]]["platform"])
        fit = " fitted" if "down" in stations[d["name"]]["platform"] else ""
        print(f"{d['name']:34s} {d['kind']:6s} {len(d.get('obstacles', [])):3d} obstacles {len(d.get('exits', [])):2d} exits  ({path.parent.name}){fit}")
    # Without this, a station whose builder has not run would lose its passengers without a word.
    bare = [name for name, st in stations.items() if "platform" not in st and not SAN_FRANCISCO[0] < st["s_center"] < SAN_FRANCISCO[1]]
    if bare:
        raise SystemExit(f"no data/stations/*/people.json for {', '.join(bare)}: run their blender/build_station_*.py. Nothing written.")
    OUT.write_text(json.dumps({"what": "Red north frame; see pipeline/people_platforms.py", "stations": stations}, indent=1))
    print("wrote", OUT, f"({sum('platform' in v for v in stations.values())} platforms)")


if __name__ == "__main__":
    main()
