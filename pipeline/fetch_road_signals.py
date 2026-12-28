"""The main streets, traffic lights and stop signs beside the open-air Red Line, from OpenStreetMap, for road_traffic.py.
The near tiles only have the streets to 180 m from the track, and cars drive on to 500 m.

  python3 pipeline/fetch_road_signals.py      two requests to the Overpass API, unless the replies are in the cache
                                              (with SSL_CERT_FILE=/etc/ssl/cert.pem if Python finds no certificates)

Source: OpenStreetMap contributors, ODbL, https://www.openstreetmap.org/copyright
  lights and stop signs: https://wiki.openstreetmap.org/wiki/Tag:highway%3Dtraffic_signals
Writes data/open_air/cache/main_streets.json and road_signals.json
"""
from __future__ import annotations

import json
import urllib.parse
from pathlib import Path

import build_centerline as bc
import open_air_data as oa
import red_line_ground as rg

MAIN_STREETS, SIGNALS = oa.CACHE / "main_streets.json", oa.CACHE / "road_signals.json"
STREETS_M, SIGNALS_M = 520, 420   # how far from the track to ask for
EVERY, GAP_M = 75, 2000           # every 75th point of the line; a longer way underground starts a new stretch


def open_stretches() -> list[str]:
    """The open-air parts of the line as latitude and longitude lists, the way Overpass reads them."""
    line = rg.Line()
    is_open = line.measure(line.xy)[3] != "tunnel"
    lonlat, s = line.frame.lonlat(line.xy[is_open][::EVERY]), line.s[is_open][::EVERY]
    breaks = [0] + [i for i in range(1, len(s)) if s[i] - s[i - 1] > GAP_M] + [len(s)]
    return [",".join(f"{lat:.5f},{lon:.5f}" for lon, lat in lonlat[a:b]) for a, b in zip(breaks, breaks[1:])]


def ask(path: Path, what: str, radius_m: int, stretches: list[str], out: str) -> int:
    """Fetches what lies within radius_m of the stretches, and returns how many things came back."""
    kind, tags = what.split("[", 1)
    near = "".join(f"{kind}(around:{radius_m},{points})[{tags};" for points in stretches)
    query = f"[out:json][timeout:180];({near});{out};"
    bc.fetch(bc.OVERPASS_URL, path, post=urllib.parse.urlencode({"data": query}).encode(), timeout=300)
    return len(json.loads(path.read_text())["elements"])


def main() -> None:
    stretches = open_stretches()
    streets = ask(MAIN_STREETS, 'way[highway~"^(primary|secondary|tertiary)$"]', STREETS_M, stretches, "out geom")
    signals = ask(SIGNALS, 'node[highway~"^(traffic_signals|stop|give_way|crossing)$"]', SIGNALS_M, stretches, "out")
    print(f"{streets} main streets, {signals} lights, signs and crossings")


if __name__ == "__main__":
    main()
