"""The second track between SFO and Millbrae, beside the one the sim drives.

BART has two tracks here, on one concrete deck over the wye's south curve, then on the ground and into the tunnel.
The sim had one track and 62 m of the other, which ended in the air at both ends.

How: the new track is the Millbrae leg's own line moved BESIDE_M to the left (seen towards SFO), at the same height (SINK_M lower where the two slabs
overlap). At the wye it swings onto the leg, as its switch does. It ends INTO_TUNNEL_M inside the tunnel, where nobody sees the end.

Sources:
  [LIDAR]  USGS 3DEP surface over the curve (data/open_air/red_millbrae): the deck reaches from 2.4 m right to 7.6 m left
           of our track, so the two tracks are 5.1 m apart. OpenStreetMap draws 6.9 m, which is on the deck's wall.
  [OSM]    ways 217716342, 210856131 and 654576660 (ODbL): where the track leaves ours, and that it goes on into the tunnel
  [CABCAM] BART's 2025 ride "Red Line from Millbrae to Richmond" (yYVpPqd66FA, video 11 to 16 s): both tracks on one deck,
           a solid wall on either side, and our third rail on the outside. ASSUMED: the other track's is outside too.

Run with the lidar environment:  tools/lidar/.venv/bin/python pipeline/millbrae_second_track.py
Reads  assets/sf/centerline_red_millbrae.json
Writes data/red_line/corridor/track_leg2.json (points [s, east, north, up, s_main], s from the wye towards Millbrae and
       s_main the leg's own arclength). It stays out of tracks.json, whose tracks are measured against the Red Line.
       data/red_line/aerial_piers_millbrae.json: the same piers, each with its column under the middle of both tracks.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
LEG = ROOT / "assets" / "sf" / "centerline_red_millbrae.json"
OUT = ROOT / "data" / "red_line" / "corridor" / "track_leg2.json"
PIERS = ROOT / "data" / "red_line" / "aerial_piers_millbrae.json"
BESIDE_M = 5.1
PARTS_AT, BESIDE_FROM = -16225.0, -16380.0  # it leaves our track at the first and has its full distance at the second [OSM]
BLADE_M = 0.03  # the rails start where they lie this far from ours, as a switch's blades do
INTO_TUNNEL_M = 300.0  # past the curve ~130 m in, so its end stays out of sight from the mouth
SLAB_W = 3.32  # build_track.py's slab: the two lie over each other while the tracks are nearer than this
SINK_M = 0.010  # there the new track lies this much lower, or the picture flickers between two surfaces in one plane
STEP_M = 2.0
TIGHTEST_M = 150.0  # no curve under this radius; the leg's own tightest is about 190 m


def offset(s: np.ndarray) -> np.ndarray:
    """Metres left of the leg at its arclength s: none at the switch, BESIDE_M past the curve's start, no jolt between."""
    k = np.clip((PARTS_AT - s) / (PARTS_AT - BESIDE_FROM), 0, 1)
    return BESIDE_M * k**3 * (10 - 15 * k + 6 * k * k)


def beside(points: np.ndarray, s: np.ndarray) -> np.ndarray:
    """(east, north, up) of the second track at the leg's arclengths s."""
    east, north, up = (np.interp(s, points[:, 0], points[:, k]) for k in (1, 2, 3))
    ahead, back = (np.column_stack([np.interp(s + d, points[:, 0], points[:, k]) for k in (1, 2)]) for d in (2.0, -2.0))
    along = (ahead - back) / np.linalg.norm(ahead - back, axis=1)[:, None]
    moved = np.column_stack([east, north]) + offset(s)[:, None] * np.column_stack([-along[:, 1], along[:, 0]])
    sink = SINK_M * np.clip((BESIDE_M - offset(s)) / (BESIDE_M - SLAB_W), 0, 1)
    return np.column_stack([moved, up - sink])


def segments(leg: dict, s_main: np.ndarray, own: np.ndarray) -> list[dict]:
    """The leg's bridge, ground and tunnel stretches in the new track's arclength."""
    out = []
    for g in reversed(leg["segments"]):
        a, b = (float(np.interp(-g[k], -s_main, own)) for k in ("s1", "s0"))  # s_main falls along own
        if b - a > 0.01:
            out.append({"s0": round(a, 3), "s1": round(b, 3), "kind": g["kind"]})
    return out


def second_track(leg: dict) -> dict:
    points = np.array(leg["points"], float)
    mouth = next(g["s1"] for g in leg["segments"] if g["kind"] == "tunnel")
    fine = np.arange(BESIDE_FROM, PARTS_AT, 0.1)
    start = float(fine[offset(fine) >= BLADE_M][-1])
    s_main = np.append(np.arange(start, mouth - INTO_TUNNEL_M, -STEP_M), mouth - INTO_TUNNEL_M)
    en = beside(points, s_main)
    own = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(en[:, :2], axis=0), axis=1))]
    return {
        "origin": leg["origin"],
        "points": [[round(float(v), 3) for v in (a, *p)] + [round(float(m), 2)] for a, p, m in zip(own, en, s_main)],
        "segments": segments(leg, s_main, own), "stations": [], "third_rail_side": -1,
        "osm_way_ids": [217716342, 210856131, 654576660],
        "sources": "USGS 3DEP lidar for the distance between the tracks, OpenStreetMap (ODbL) for where they part; pipeline/millbrae_second_track.py",
    }


def moved_piers(leg: dict, rows: list[dict]) -> list[dict]:
    """Each pier's column halfway between the two tracks. Its place along the track and its ground height stay."""
    points, out = np.array(leg["points"], float), []
    for p in rows:
        s = np.array([p["s"]])
        half = float(offset(s)[0]) / 2
        ours = np.array([np.interp(p["s"], points[:, 0], points[:, k]) for k in (1, 2)])
        across = (beside(points, s)[0, :2] - ours) / 2
        out.append({**p, "l": round(half, 3), "east": round(float(ours[0] + across[0]), 3), "north": round(float(ours[1] + across[1]), 3)})
    return out


def check(leg: dict, track: dict) -> None:
    """Even steps, no sharp bend, and the two tracks as far apart as meant."""
    ours, new = np.array(leg["points"], float), np.array(track["points"], float)
    step = np.linalg.norm(np.diff(new[:, 1:3], axis=0), axis=1)
    assert step[:-1].min() > 1.9 and step.max() < 2.15, "the new track jumps"  # outside our curve it is up to 5 percent longer
    a, b, c = new[:-10:5, 1:3], new[5:-5:5, 1:3], new[10::5, 1:3]
    n = min(len(a), len(b), len(c))
    ab, bc = b[:n] - a[:n], c[:n] - b[:n]
    turn = np.abs(np.arctan2(ab[:, 0] * bc[:, 1] - ab[:, 1] * bc[:, 0], (ab * bc).sum(1)))
    radius = np.linalg.norm(ab, axis=1) / np.maximum(turn, 1e-9)
    full = new[new[:, 4] < BESIDE_FROM]
    gap = np.array([np.linalg.norm(ours[:, 1:3] - p, axis=1).min() for p in full[:, 1:3]])
    assert radius.min() > TIGHTEST_M, f"a bend of {radius.min():.0f} m"
    assert np.abs(gap - BESIDE_M).max() < 0.15, "the tracks are not as far apart as meant"
    over = new[offset(new[:, 4]) < SLAB_W]
    assert (np.interp(over[:, 4], ours[:, 0], ours[:, 3]) - over[:, 3] > SINK_M - 0.002).all(), "the two slabs lie in one plane"
    print(f"track_leg2: {new[-1, 0]:.0f} m, leg s {new[0, 4]:.0f} to {new[-1, 4]:.0f}, tightest bend {radius.min():.0f} m, "
          f"{gap.min():.2f} to {gap.max():.2f} m beside ours; " + ", ".join(f"{g['kind']} {g['s1'] - g['s0']:.0f} m" for g in track["segments"]))


def main() -> None:
    leg = json.loads(LEG.read_text())
    track = second_track(leg)
    check(leg, track)
    OUT.write_text(json.dumps(track, separators=(",", ":")) + "\n")
    listing = json.loads(PIERS.read_text())
    PIERS.write_text(json.dumps({**listing, "piers": moved_piers(leg, listing["piers"])}, indent=1))
    print(f"wrote {OUT.relative_to(ROOT)} and {PIERS.relative_to(ROOT)} ({len(listing['piers'])} piers)")


if __name__ == "__main__":
    main()
