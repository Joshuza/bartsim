"""Puts every container, trailer, wagon and lamp mast of the Port of Oakland's yards on the ground the game draws.

port_sites.py gives each one the lidar's ground, but the game draws its ground coarser and shapes it round the tracks and streets,
so some hung as much as 1.8 m in the air. This reads today's ground under the corners and the middle of each and writes the
lowest of them as its height, so none has air under it. One that would stand on a bank (BANK_M) is left out.
The boxes stay level, so on a slope a trailer near the track gets a height for each wheel and leg too (port_feet.json).

Run it after port_sites.py, or when the ground beside West Oakland has changed, then rebuild with blender/landmarks_west_port.py:
  tools/lidar/.venv/bin/python pipeline/port_ground.py [--out FILE]
  tools/lidar/.venv/bin/python pipeline/port_ground.py --check [--out FILE]   fails where one does not stand on it
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

import car_ground

SITES = Path(__file__).resolve().parents[1] / "data" / "landmarks" / "sites_port.json"
FEET = SITES.with_name("port_feet.json")
LEG_M, AXLES_M = (3.3, 0.95), ((1.2, 1.19), (2.2, 1.19))  # from a trailer's ends and beside its middle: as blender/landmarks_west_port.py draws them
HALF_WIDE_M = 1.1    # a container's corners, just inside its 2.44 m
BANK_M = 0.5         # the ground under one container never differs by more than this in a yard; 99 in 100 are under 0.26
OVER_M = 2.5         # a surface this far over the lidar's ground is a bridge or a roof, not the yard
OFF_M = 0.05         # --check: how far a height may be from today's ground


def feet(x: float, y: float, turn: float, long: float) -> np.ndarray:
    a = np.radians(turn)
    nose, side = np.array([np.cos(a), np.sin(a)]) * long * 0.45, np.array([-np.sin(a), np.cos(a)]) * HALF_WIDE_M
    return np.array([x, y]) + [nose * 0, nose + side, nose - side, side - nose, -nose - side]


def stood(things: list, places: list, heights: car_ground.Heights) -> tuple[np.ndarray, np.ndarray]:
    """The lowest ground under each thing, and how much the ground under it differs. NaN where the game draws none."""
    ground = heights(np.concatenate(places), np.repeat([t[2] for t in things], 5).astype(float), OVER_M).reshape(-1, 5)
    return ground.min(1), np.ptp(ground, axis=1)


def settled(sites: dict, heights: car_ground.Heights = car_ground.drawn_under) -> tuple[dict, int]:
    """The sites with their units and masts on the ground, and how many units stood on a bank and had to go."""
    yards = [key for key, site in sites.items() if "units" in site]
    units = [(key, u) for key in yards for u in sites[key]["units"]]
    masts = [(key, m) for key in yards for m in sites[key]["masts"]]
    things = [t for _, t in units + masts]
    low, differs = stood(things, [feet(*u[:2], u[3], u[4]) for _, u in units] + [feet(*m[:2], 0, 1) for _, m in masts], heights)
    out = {key: {**site, "units": [], "masts": []} if "units" in site else site for key, site in sites.items()}
    gone = 0
    for i, (key, thing) in enumerate(units + masts):
        is_unit = i < len(units)
        if is_unit and differs[i] > BANK_M:
            gone += 1
            continue
        z = round(float(low[i]), 2) if np.isfinite(low[i]) else thing[2]
        out[key]["units" if is_unit else "masts"].append([*thing[:2], z, *thing[3:]])
    return out, gone


def trailer_feet(sites: dict, heights: car_ground.Heights = car_ground.drawn_under) -> dict:
    """{"x y": the ground under the legs, the last axle's wheels and the other's, left before right} of the trailers near the track."""
    near = [u for site in sites.values() for u in site.get("units", []) if u[6] == "chassis" and u[8]]
    places = []
    for x, y, _z, turn, long, *_ in near:
        a = np.radians(turn)
        nose, left = np.array([np.cos(a), np.sin(a)]), np.array([-np.sin(a), np.cos(a)])
        for along, beside in ((LEG_M[0] - long / 2, LEG_M[1]), *((long / 2 - u, v) for u, v in AXLES_M)):
            places += [[x, y] + nose * along + left * beside * side for side in (1, -1)]
    z = np.repeat([u[2] for u in near], 6).astype(float)
    ground = heights(np.array(places).reshape(-1, 2), z, OVER_M)
    ground = np.where(np.abs(ground - z) < BANK_M, ground, z).round(2).reshape(-1, 6)  # a kerb or a wall beside it is not what it stands on
    return {f"{u[0]} {u[1]}": row for u, row in zip(near, ground.tolist())}


def misses(sites: dict, heights: car_ground.Heights = car_ground.drawn_under) -> list[tuple]:
    """Every thing that is not where settled() would put it: (yard, x, y, how far over the ground)."""
    after, _ = settled(sites, heights)
    out = []
    for key, site in sites.items():
        for kind in ("units", "masts") if "units" in site else ():
            new = {(*t[:2], *t[3:]): t[2] for t in after[key][kind]}
            for t in site[kind]:
                z = new.get((*t[:2], *t[3:]))
                if z is None or abs(t[2] - z) > OFF_M:
                    out.append((key, *t[:2], "on a bank" if z is None else round(t[2] - z, 2)))
    return out


def check_rules() -> None:
    """The rules on a made-up ground: flat at 4 m, a gentle slope east of x 100 and a bank east of x 200."""
    def heights(xy, cap, over):
        x = xy[:, 0]
        return 4 + np.clip(x - 100, 0, 100) * 0.02 + np.clip(x - 200, 0, None) * 0.3
    unit = lambda x: [x, 0.0, 5.0, 0.0, 12.19, 1, "", "white", 1]  # noqa: E731
    sites = {"yard": {"units": [unit(50.0), unit(150.0), unit(250.0)], "masts": [[50.0, 9.0, 5.0, 31.6]]}, "shed": {"parts": []}}
    out, gone = settled(sites, heights)
    assert gone == 1 and [u[2] for u in out["yard"]["units"]] == [4.0, 4.89] and out["yard"]["masts"][0] == [50.0, 9.0, 4.0, 31.6], out
    trailer = [150.0, 0.0, 4.89, 0.0, 12.19, 1, "chassis", "white", 1]
    assert trailer_feet({"yard": {"units": [trailer, unit(50.0)]}}, heights) == {"150.0 0.0": [4.94, 4.94, 5.1, 5.1, 5.08, 5.08]}
    assert len(misses(sites, heights)) == 4 and not misses(out, heights) and out["shed"] is sites["shed"]


def main() -> None:
    ask = argparse.ArgumentParser()
    ask.add_argument("--check", action="store_true")
    ask.add_argument("--out", type=Path, default=SITES)
    a = ask.parse_args()
    check_rules()
    if a.check:
        off = misses(json.loads(a.out.read_text()))
        print(f"{len(off)} of the yards' things are not on today's ground", off[:8])
        old, new = json.loads(FEET.read_text()), trailer_feet(json.loads(a.out.read_text()))
        feet_off = [at for at, row in new.items() if np.abs(np.subtract(row, old.get(at, [99] * 6))).max() > OFF_M]
        print(f"{len(feet_off)} of the trailers' wheels and legs are not", feet_off[:8])
        raise SystemExit(bool(off or feet_off))
    out, gone = settled(json.loads(SITES.read_text()))
    a.out.write_text(json.dumps(out) + "\n")
    a.out.with_name(FEET.name).write_text(json.dumps(trailer_feet(out)) + "\n")
    print(f"{sum(len(s.get('units', [])) for s in out.values())} containers and trailers on the ground, {gone} left out on a bank -> {a.out}")


if __name__ == "__main__":
    main()
