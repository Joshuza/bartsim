"""The yellow steel railing on the left edge of our deck south of Daly City, where it parts from the next deck.

  python3 blender/build_deck_railing.py [--out FOLDER]     a second, without Blender

Writes assets/sf/deck_railing_daly_city_south.glb and its entry in assets/sf/models.d/ (or both into FOLDER, to look at
before installing); then run pipeline/build_models_index.py.

[FILM] Tunnel Vision 14:00.5 to 14:13, watched and measured only: a
yellow railing on posts runs along the left edge of our deck for about 170 m, from where the next deck parts from ours.
Places from film_at.py, good to about 50 m. [GAME] the edge: aerial_red_s-3263.glb's deck top ends 1.8 m left of our
track's middle there, 0.32 m under the rail. [ASSUMED] a two-bar railing 42 in high, posts every 2 m, as
blender/san_bruno_railing.py has it.
"""
import argparse
import json
from pathlib import Path

import numpy as np

from build_crossovers import SF, Line
from plain_glb import Glb

S0, S1 = -2875.0, -2710.0  # [FILM]
EDGE_L = 1.78              # [GAME] the post's middle, just inside the deck's edge at 1.8 m
DECK_U = -0.32             # [GAME] the deck's top under our rail
POST_EVERY_M, POST_W, BAR_W = 2.0, 0.06, 0.05
BARS_UP = (1.07, 0.62)     # over the deck: 42 in at the top, a mid bar
FOOT_IN_M = 0.10           # the posts start this far into the deck, so no gap shows at their foot
YELLOW = (0.72, 0.42, 0.02)  # [FILM] linear; safety yellow gone a little orange
TRAIN_CLEAR_M = 1.70       # half a car across its open doors is 1.68 (pipeline/place_mileposts.py)
NAME = "deck_railing_daly_city_south"


def bar(s0: float, s1: float, l: float, u: float, w: float, h: float) -> list[list[tuple]]:
    """The four long sides of a bar from s0 to s1, w across and h high, its middle at l and u; in (s, l, u)."""
    a, b, c, d = (l - w / 2, u - h / 2), (l + w / 2, u - h / 2), (l + w / 2, u + h / 2), (l - w / 2, u + h / 2)
    return [[(s0, *p), (s1, *p), (s1, *q), (s0, *q)] for p, q in ((a, b), (b, c), (c, d), (d, a))]


def post(s: float, l: float, u0: float, u1: float, w: float) -> list[list[tuple]]:
    """A square post from u0 to u1: its four sides and its top."""
    sides = bar(u0, u1, 0.0, 0.0, w, w)  # built along the first axis, then turned upright
    upright = [[(s + x, l + y, z) for z, y, x in face] for face in sides]
    h = w / 2
    top = [(s - h, l - h, u1), (s + h, l - h, u1), (s + h, l + h, u1), (s - h, l + h, u1)]
    return upright + [top]


def faces() -> list[list[tuple]]:
    """Every face of the railing, in (s, l, u): posts every POST_EVERY_M and the two bars between them."""
    stops = np.linspace(S0, S1, int(round((S1 - S0) / POST_EVERY_M)) + 1)
    out = []
    for s in stops:
        out += post(float(s), EDGE_L, DECK_U - FOOT_IN_M, DECK_U + BARS_UP[0] + BAR_W / 2, POST_W)
    for a, b in zip(stops, stops[1:]):
        out += [f for up in BARS_UP for f in bar(float(a), float(b), EDGE_L, DECK_U + up, BAR_W, BAR_W)]
    return out


def outward(points: np.ndarray, centre: np.ndarray) -> np.ndarray:
    """The face's corners, wound so its normal points away from the middle of the bar or post it belongs to."""
    normal = np.cross(points[1] - points[0], points[2] - points[0])
    return points if normal @ (points.mean(0) - centre) >= 0 else points[::-1]


def build(out_dir: Path) -> Path:
    line, glb = Line(), Glb()
    shapes = faces()
    near = min(l for face in shapes for _, l, _ in face)
    assert near >= TRAIN_CLEAR_M, f"the railing stands {near:.2f} m from the middle of our track"
    origin = line.middle((S0 + S1) / 2)
    bent = []
    for face in shapes:
        pts = np.array([line.at(s, l, u) for s, l, u in face]) - origin
        s_mid = float(np.mean([p[0] for p in face]))
        u_mid = float(np.mean([p[2] for p in face]))
        core = line.at(s_mid, EDGE_L, u_mid) - origin  # the bar's or post's own axis, near this face
        bent.append(outward(pts, core))
    glb.material("railing_yellow", YELLOW, 0.0, 0.6)
    extras = {"s0": S0, "s1": S1}
    glb.node(NAME, origin, {"railing_yellow": (bent, None)}, extras)
    path = out_dir / f"{NAME}.glb"
    print("wrote", glb.write(path))
    (out_dir / "models.d").mkdir(exist_ok=True)
    entry = {"url": f"sf/{NAME}.glb", "kind": "above_ground", "name": "Railing on the deck's left edge south of Daly City",
             **extras, "route": "red"}
    (out_dir / "models.d" / f"{NAME}.json").write_text(json.dumps(entry, indent=1) + "\n")
    return path


def main() -> None:
    ask = argparse.ArgumentParser(description="Build the yellow deck railing south of Daly City.")
    ask.add_argument("--out", type=Path, default=SF)
    build(ask.parse_args().out)


if __name__ == "__main__":
    main()
