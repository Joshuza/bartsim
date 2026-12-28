"""The four tracks of the Oakland wye that leave the Red Line for Lake Merritt, as far as anyone can see into them.

At Oakland's south end BART's lines from San Francisco, Richmond and Lake Merritt meet underground on two levels. Ours and the
tracks A and C are on the upper level, the southbound track with B and D on the lower one. Each of the four has one switch
on our line. The trains of the Blue, Green and Orange lines use them; the sim does not run those here yet.

How: a track leaves its main track at the switch and curves away evenly until the wall that divides the two tunnels begins.
From there it bends on toward Lake Merritt as one arc and stops 100 to 150 m past the wall, in the dark behind the curve. All
four run the way the Red Line runs (toward Richmond), so the tunnel kit puts each walkway on its left.

Sources:
  [CABCAM] BART's 2025 rides, timed by the milepost plates and good to about 8 m: yYVpPqd66FA (Red, to Richmond), 75uZBphGvhE
           (Red, to Millbrae), Klw8SRR6eFw and cK6rSb_XNwo (Blue, tracks A and B), hwVf3bIWm2Q and a6C6z0BRYEM (Orange, C
           and D). They give the place of each switch and of each dividing wall, and the walkways.
  [SCOA]   Arup for BART, "Sustainable Capacity and Operations Assessment" (2013), Fig. 8 and 10: which track joins which, 18 mph
  [OSM]    the levels, and where the line to Lake Merritt runs. It marks its places here as approximate.
  [GUESS]  the distance between two tracks where the wall begins, the arcs after it (they meet the line to Lake Merritt on
           the map), and that a track keeps its level where it is built

Run:   tools/lidar/.venv/bin/python pipeline/oakland_wye.py   (after pipeline/red_corridor_tracks.py, which clears the folder)
Reads  assets/sf/centerline_red.json, centerline_red_other.json
Writes data/red_line/corridor/track_wye_a.json to track_wye_d.json (points [s, east, north, up, s_main]). blender/
       build_corridor_tracks.sh lays their rails, blender/oakland_wye.py builds their tunnels.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import NamedTuple

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
SF = ROOT / "assets" / "sf"
OUT = ROOT / "data" / "red_line" / "corridor"


class Leg(NamedTuple):
    name: str
    title: str
    line: str  # the main track it leaves
    points: float  # our s at the switch [CABCAM]
    wall: float  # our s where the dividing wall begins [CABCAM]
    radius: float  # of the arc after the wall [GUESS]
    built: float  # this much past the wall, 20 m or more beyond where the last sight line ends


# C's and D's switches were read at s 22042 and 22039. Here they stand up to 9 m further north, or their curves would be too tight.
LEGS = (Leg("a", "West Oakland to Lake Merritt", "centerline_red", 21661.0, 21705.0, 267.0, 150.0),
        Leg("b", "Lake Merritt to West Oakland", "centerline_red_other", 21676.0, 21720.0, 231.0, 115.0),
        Leg("c", "Lake Merritt to 12th Street", "centerline_red", 22048.0, 22010.0, 174.0, 100.0),
        Leg("d", "12th Street to Lake Merritt", "centerline_red_other", 22048.0, 22010.0, 179.0, 100.0))
APART_M = 5.45  # [GUESS] between the two tracks where the wall begins: the kit's two boxes and 0.3 m of wall
BLADE_M = 0.03  # the rails start where they lie this far from the main track's, as a switch's blades do
SLAB_W = 3.8  # build_track.py's slab: the two lie over each other while the tracks are nearer than this
SINK_M = 0.020  # there the track lies this much lower, or the picture flickers between two surfaces in one plane
EASE_M = 20.0  # from the switch's curve into the arc
LEVEL_M = 40.0  # past the wall the main track's grade dies out over this length
STEP_M, OUT_STEP_M = 0.5, 2.0


def main_line(name: str) -> np.ndarray:
    """Points [our s, east, north, up] of a main track, in the order our s grows."""
    pts = np.array(json.loads((SF / f"{name}.json").read_text())["points"], float)
    pts = pts[:, [0, 1, 2, 3]] if pts.shape[1] == 4 else pts[:, [4, 1, 2, 3]]
    return pts[np.argsort(pts[:, 0])]


def at(line: np.ndarray, s: np.ndarray) -> np.ndarray:
    """(east, north, up) at our s."""
    return np.column_stack([np.interp(s, line[:, 0], line[:, k]) for k in (1, 2, 3)])


def heading(line: np.ndarray, s: float, half: float = 4.0) -> float:
    d = at(line, np.array([s + half]))[0] - at(line, np.array([s - half]))[0]
    return float(np.arctan2(d[1], d[0]))


def beside(line: np.ndarray, leg: Leg) -> np.ndarray:
    """(east, north, up, our s) from the blades to the dividing wall: APART_M to the right there, by the square of the way."""
    way = np.sign(leg.wall - leg.points)
    long = abs(leg.wall - leg.points)
    d = np.append(np.arange(long * np.sqrt(BLADE_M / APART_M), long - 0.01, STEP_M), long)
    s = leg.points + way * d
    turn = np.array([heading(line, v) for v in s])
    apart = APART_M * (d / long) ** 2
    p = at(line, s)
    p[:, :2] += apart[:, None] * np.column_stack([np.sin(turn), -np.cos(turn)])
    p[:, 2] -= SINK_M * np.clip((APART_M - 0.2 - apart) / (APART_M - 0.2 - SLAB_W), 0, 1)
    return np.column_stack([p, s])


def past_the_wall(line: np.ndarray, leg: Leg, start: np.ndarray) -> np.ndarray:
    """(east, north, up) from the wall on, seen going away from our line: the switch's curve eases into the arc."""
    way = np.sign(leg.wall - leg.points)
    bend = -way  # going away the tracks with the Red Line's direction turn right, the others left
    turn = [heading(line, leg.wall + way * k) for k in (-12.0, 0.0)]
    main_bend = way * (turn[1] - turn[0]) / 12.0 * way  # per metre of going away, + left
    at_wall = main_bend + bend * 2 * APART_M / abs(leg.wall - leg.points) ** 2
    d = np.arange(0.0, leg.built + STEP_M / 2, STEP_M)
    k = at_wall + (bend / leg.radius - at_wall) * np.clip(d / EASE_M, 0, 1)
    ahead = start[-1, :2] - start[-2, :2]
    h = np.arctan2(ahead[1], ahead[0]) + np.concatenate([[0.0], np.cumsum((k[1:] + k[:-1]) / 2 * STEP_M)])
    mid = (h[1:] + h[:-1]) / 2
    xy = start[-1, :2] + np.vstack([[0.0, 0.0], np.cumsum(STEP_M * np.column_stack([np.cos(mid), np.sin(mid)]), axis=0)])
    u = at(line, np.array([leg.wall, leg.wall + way]))[:, 2]
    grade = (u[1] - u[0]) * np.clip(1 - d / LEVEL_M, 0, 1)
    up = start[-1, 2] + np.concatenate([[0.0], np.cumsum((grade[1:] + grade[:-1]) / 2 * STEP_M)])
    return np.column_stack([xy, up])


def our_s(ours: np.ndarray, xy: np.ndarray) -> np.ndarray:
    """Our s beside each point."""
    d = np.hypot(xy[:, None, 0] - ours[None, :, 1], xy[:, None, 1] - ours[None, :, 2])
    i = np.clip(d.argmin(1), 1, len(ours) - 2)
    t = ours[i + 1, 1:3] - ours[i - 1, 1:3]
    t /= np.linalg.norm(t, axis=1)[:, None]
    return ours[i, 0] + np.einsum("ij,ij->i", xy - ours[i, 1:3], t)


def build(leg: Leg) -> dict:
    line, ours = main_line(leg.line), main_line("centerline_red")
    near = beside(line, leg)
    ours = ours[np.abs(ours[:, 0] - leg.wall) < 400]
    far = past_the_wall(line, leg, near[:, :3])
    p = np.vstack([near[:, :3], far[1:]])
    s_main = np.concatenate([near[:, 3], our_s(ours, far[1:, :2])])
    own = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(p[:, :2], axis=0).T))])
    wall = float(own[len(near) - 1])
    if leg.wall < leg.points:  # all four run toward Richmond
        own, p, s_main, wall = (own[-1] - own)[::-1], p[::-1], s_main[::-1], float(own[-1]) - wall
    keep = np.unique(np.concatenate([np.arange(0.0, own[-1], OUT_STEP_M), [own[-1]]]))
    cols = [np.interp(keep, own, p[:, k]) for k in range(3)] + [np.maximum.accumulate(np.interp(keep, own, s_main))]
    return {
        "origin": json.loads((SF / "centerline_red.json").read_text())["origin"],
        "name": leg.title, "leaves": leg.line, "points_s": leg.points, "wall_s": leg.wall, "wall_own_s": round(wall, 3),
        "points": [[round(float(v), 3) for v in row] for row in zip(keep, *cols)],
        "segments": [{"s0": 0.0, "s1": round(float(keep[-1]), 3), "kind": "tunnel"}], "stations": [],
        "third_rail_side": -1,  # the walkway is on the left
        "sources": "see pipeline/oakland_wye.py",
    }


def check(leg: Leg, data: dict) -> None:
    """No kink, no curve tighter than the switch needs, and the far end in the dark."""
    p = np.array(data["points"])
    fine = np.arange(4.0, p[-1, 0] - 4.0, 1.0)
    h = np.unwrap([heading(p[:, :4], s) for s in fine])
    bend = np.abs(np.gradient(h, fine))
    turned = np.degrees(abs(h[-1] - h[0]))
    assert bend.max() < 1 / 95.0, f"{leg.name}: a curve of {1 / bend.max():.0f} m"
    assert np.all(np.diff(p[:, 4]) >= 0), f"{leg.name}: our s falls along it"
    print(f"track_wye_{leg.name}: {leg.title}, {p[-1, 0]:.0f} m beside our s {p[0, 4]:.0f} to {p[-1, 4]:.0f}, tightest curve "
          f"{1 / bend.max():.0f} m, turns {turned:.0f} degrees, height {p[0, 3]:.2f} to {p[-1, 3]:.2f}")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for leg in LEGS:
        data = build(leg)
        check(leg, data)
        (OUT / f"track_wye_{leg.name}.json").write_text(json.dumps(data, separators=(",", ":")) + "\n")


if __name__ == "__main__":
    main()
