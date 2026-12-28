"""Build the wayside signals the film shows south of Daly City, one small model per place.

  python3 blender/build_wayside_signals.py [--out FOLDER]     a second, without Blender

Writes assets/sf/track_signal_<place>.glb and its entry in assets/sf/models.d/ (or both into FOLDER, to look at before
installing); then run pipeline/build_models_index.py. San Francisco's signals come from blender/tunnel_layout.py and
Oakland's from blender/oakland_wye.py.

A signal faces a northbound driver unless SOUTHBOUND names it. Measures are metres ahead of the signal, left of the
track its drivers run on and over that track's rail.

Sources: [FILM] a northbound cab ride, watched and measured only. The places come from the film's times and a speed model, good
to about 50 m; San Bruno's is good to some 5 m. Lamp and plate heights there are read off the frame against the ceiling.
The yellow plates by the signals: blender/build_operator_signs.py.
[ASSUMED] the sizes of posts, heads and hoods.
[REDDIT] the two-lens heads at Daly City and SFO: BART's Cab Cam runs linked from r/Bart, 2025-09-09
(https://www.reddit.com/r/Bart/comments/1ncblbq/, film 75uZBphGvhE at 5:22.8 to 5:23.5) and 2025-10-22
(https://www.reddit.com/r/Bart/comments/1ocwbbn/, film yYVpPqd66FA at 0:35.2 to 0:37); frames and notes in
data/reference/reddit/answers/signals.md. The films are time-lapses: places good to about 100 m, set by the side tracks.
Red over green, the lit lens the one the film shows: [ASSUMED] the lens count and order.
"""
import argparse
import json
import math
from collections.abc import Callable
from pathlib import Path

import numpy as np

from build_crossovers import SF, Line
from plain_glb import Glb

TRAIN_CLEAR_M = 1.75  # as in pipeline/place_mileposts.py: half a car across its open doors is 1.68
FLOOR = -0.43  # the tunnel box's floor
WALKWAY = 0.73  # the top of the walkway left of our track in the Peninsula's boxes
LAMP_R, HOOD_LONG, SIDES = 0.10, 0.22, 12

# name: (colour, roughness, glow colour, glow strength); the green is oakland_wye.py's
LOOKS = {
    "signal_case": ((0.03, 0.032, 0.035), 0.6, None, 0.0),
    "signal_mast": ((0.30, 0.31, 0.32), 0.6, None, 0.0),
    "signal_post": ((0.07, 0.07, 0.07), 0.7, None, 0.0),  # [FILM] the thin posts in the tunnels are nearly black
    "signal_dark_lens": ((0.02, 0.02, 0.025), 0.2, None, 0.0),
    "signal_top_lens": ((0.02, 0.02, 0.025), 0.2, None, 0.0),  # dark as modelled; sim/src/startSignals.js lights it red
    "signal_green": ((0.1, 0.8, 0.35), 0.4, (0.05, 1.0, 0.4), 9.0),
    "signal_red": ((0.8, 0.08, 0.06), 0.4, (1.0, 0.08, 0.05), 9.0),
    "signal_white_plate": ((0.75, 0.75, 0.72), 0.6, (0.75, 0.75, 0.72), 0.25),
}
Point = tuple[float, float, float]
Put = Callable[[str, list[Point]], None]


def wall_signal(put: Put) -> None:
    """[FILM] One green lamp on a thin post at the right wall."""
    l = -2.08
    box(put, "signal_post", (-0.025, 0.025), (l - 0.025, l + 0.025), (FLOOR, 2.70))
    lamp(put, l, 2.80, "signal_green")


def walkway_signal(put: Put) -> None:
    """[FILM] One green lamp on a thin post on the walkway along the right wall, where a box is turned round inside
    (blender/build_red_tunnels.py TURNED_INSIDE: the wall 2.75 m right, the walkway from 1.67 m)."""
    l = -2.58
    box(put, "signal_post", (-0.025, 0.025), (l - 0.025, l + 0.025), (WALKWAY, 2.70))
    lamp(put, l, 2.80, "signal_green")


def white_plate(put: Put) -> None:
    """[FILM] A white plate on a short post left of our track, on the walkway."""
    box(put, "signal_mast", (-0.02, 0.02), (2.28, 2.32), (WALKWAY, 1.80))
    box(put, "signal_white_plate", (-0.04, -0.02), (2.18, 2.42), (1.48, 1.80))


def colma_mast(put: Put) -> None:
    """[FILM] A large hooded lamp, unlit, on a grey mast with a box at its foot, between the tracks."""
    l = 2.25
    box(put, "signal_mast", (-0.13, 0.13), (l - 0.13, l + 0.13), (-0.32, 0.65))
    box(put, "signal_mast", (-0.05, 0.05), (l - 0.05, l + 0.05), (0.65, 1.90))
    lamp(put, l, 2.02, "signal_dark_lens", 1.35)


def airport_mast(put: Put) -> None:
    """[FILM] Three hooded lamps in a column on a tall mast at the deck's left edge, none of them lit."""
    l = 2.0
    box(put, "signal_mast", (-0.05, 0.05), (l - 0.05, l + 0.05), (-0.45, 3.10))
    for up in (2.62, 2.90, 3.18):
        lamp(put, l, up, "signal_dark_lens")


DECK = -0.45  # an aerial's deck under the rail (blender/build_red_aerial.py FLOOR)
HEAD_TOP, HEAD_HALF = 2.6, 0.15  # [FILM] short masts; the head's top over the rail and its half width


def two_lens_head(l: float, aspect: str, top: float = HEAD_TOP) -> Callable[[Put], None]:
    """[REDDIT] A head of two lenses, red over green, on a post standing on the deck; the aspect's lens lit."""
    def part(put: Put) -> None:
        box(put, "signal_post", (-0.04, 0.04), (l - 0.04, l + 0.04), (DECK, top - 0.62))
        box(put, "signal_case", (-0.05, 0.10), (l - HEAD_HALF, l + HEAD_HALF), (top - 0.62, top))
        lamp(put, l, top - 0.17, "signal_red" if aspect == "red" else "signal_dark_lens")
        lamp(put, l, top - 0.45, "signal_green" if aspect == "green" else "signal_dark_lens")
    return part


FOUR_PITCH, FOUR_SIZE = 0.17, 0.7  # [FILM] Tunnel Vision 15:20 and 16:01: four lamps close together in a head about 2.4 times as tall as wide


def four_lens_head(l: float, top: float) -> Callable[[Put], None]:
    """[FILM] A head of four lenses on a post, the bottom one green and the top one in a material of its own
    (signal_top_lens), which sim/src/startSignals.js turns red while our train stands at the platform."""
    height = 4 * FOUR_PITCH + 0.06

    def part(put: Put) -> None:
        box(put, "signal_post", (-0.04, 0.04), (l - 0.04, l + 0.04), (DECK, top - height))
        box(put, "signal_case", (-0.05, 0.10), (l - HEAD_HALF, l + HEAD_HALF), (top - height, top))
        for k, lens in enumerate(("signal_top_lens", "signal_dark_lens", "signal_dark_lens", "signal_green")):
            lamp(put, l, top - 0.03 - FOUR_PITCH * (k + 0.5), lens, FOUR_SIZE)
    return part


# place: (name, kind, s, parts). Not here: the two places between the Colma tunnel and Balboa Park, whose track is due to
# move, and the red lamps of the next track, which would stand behind the wall between our two boxes.
PLACES = {
    "sfo_aerial": ("Signal north of SFO", "track", -14840.0, (airport_mast,)),
    "sfo_wye": ("Signal in the tunnel of the SFO wye", "tunnel", -13550.0, (wall_signal, white_plate)),
    "san_bruno": ("Signal north of San Bruno", "tunnel", -11850.0, (wall_signal,)),
    "san_bruno_north": ("Signal past the crossover at San Bruno", "tunnel", -11470.0, (wall_signal, white_plate)),
    "colma_south": ("Signal south of Colma", "track", -5395.0, (colma_mast,)),
    "colma_tunnel": ("Signal in the tunnel north of Colma", "tunnel", -3643.0, (walkway_signal,)),  # turned box
    # Leaving Daly City toward Colma, just before the points: green at the deck's edge right of the southbound
    # track, red between it and the middle track (track_20, 4.8 m off), and red between that and ours (9.9 m off).
    "daly_city_south": ("Signals leaving Daly City toward Colma", "track", -2945.0,
                        (two_lens_head(-2.3, "green"), two_lens_head(2.4, "red"), two_lens_head(7.33, "red"))),
    # Leaving Daly City north, 25 m past the platform's end by the film (15 to 30 m), before the first switch:
    # a four-lamp head on a tall mast right of our track, by the fence, green on the bottom lamp as the train leaves
    # (Cab Cam yYVpPqd66FA at 1:56.5, data/reference/reddit/img/signals/yYVpPqd66FA_114_8.jpg; the height [ASSUMED] off it;
    # the four lamps from Tunnel Vision 15:20 and 16:01).
    "daly_city_north": ("Signal leaving Daly City north", "track", -2345.0, (four_lens_head(-3.2, 4.5),)),
    # Leaving SFO north, short of the crossovers under the airport's ramps: green on the walk between ours
    # and track_09 (3.8 m right), and further on a red between ours and track_31 (4.4 m left).
    "sfo_north": ("Signal leaving SFO north", "track", -15180.0, (two_lens_head(-1.91, "green"),)),
    "sfo_north_far": ("Signal before the crossovers north of SFO", "track", -15110.0, (two_lens_head(2.2, "red"),)),
}
SOUTHBOUND = {"daly_city_south"}  # these face drivers toward Millbrae, on assets/sf/centerline_red_toward_millbrae.json


class Southbound:
    """The track toward Millbrae: (metres ahead of its driver, metres to their left, metres over its rail) at a place s on
    our track to the same measures on ours. Ahead of them is down our s, their left is toward ours."""

    def __init__(self, line: Line) -> None:
        points = np.array(json.loads((SF / "centerline_red_toward_millbrae.json").read_text())["points"], float)
        points = points[np.argsort(points[:, 4])]
        self.line, self.s, self.xyz = line, points[:, 4], points[:, 1:4].T

    def to_ours(self, s: float, ahead: float, left: float, up: float) -> Point:
        here = s - ahead
        rel = np.array([np.interp(here, self.s, v) for v in self.xyz]) - self.line.middle(here)
        t = self.line.ahead(here)
        track_left = (t[0] * rel[1] - t[1] * rel[0]) / math.hypot(t[0], t[1])
        return -ahead, float(track_left - left), float(up + rel[2])


def box(put: Put, material_name: str, ahead: tuple[float, float], left: tuple[float, float], up: tuple[float, float]) -> None:
    (a, b), (c, d), (e, f) = ahead, left, up
    for face in ([(a, c, e), (a, c, f), (a, d, f), (a, d, e)], [(b, c, e), (b, d, e), (b, d, f), (b, c, f)],
                 [(a, c, e), (b, c, e), (b, c, f), (a, c, f)], [(a, d, e), (a, d, f), (b, d, f), (b, d, e)],
                 [(a, c, f), (b, c, f), (b, d, f), (a, d, f)], [(a, c, e), (a, d, e), (b, d, e), (b, c, e)]):
        put(material_name, face)


def lamp(put: Put, l: float, up: float, lens: str, size: float = 1.0) -> None:
    """A short drum facing the driver, its lens, and the hood over the lens's upper half."""
    r = LAMP_R * size
    ring = [(math.cos(a), math.sin(a)) for a in np.linspace(0, 2 * math.pi, SIDES, endpoint=False)]

    def circle(ahead: float, radius: float) -> list[Point]:
        return [(ahead, l + c * radius, up + v * radius) for c, v in ring]

    front, back = circle(-0.08, r * 1.3), circle(0.10, r * 1.3)
    put(lens, circle(-0.095, r)[::-1])
    put("signal_case", front[::-1])
    put("signal_case", back)
    for k in range(SIDES):
        n = (k + 1) % SIDES
        put("signal_case", [front[k], front[n], back[n], back[k]])
    near, far = circle(-0.08, r * 1.12), circle(-0.08 - HOOD_LONG * size, r * 1.12)
    for k in range(SIDES // 2):  # a thin sheet, seen from above and from below
        strip = [near[k], near[k + 1], far[k + 1], far[k]]
        put("signal_case", strip)
        put("signal_case", strip[::-1])


def add_material(glb: Glb, name: str) -> None:
    colour, roughness, glow, strength = LOOKS[name]
    glb.material(name, colour, 0.0, roughness, glow=glow, strength=strength)


def build(key: str, line: Line, out_dir: Path) -> None:
    title, kind, s, parts = PLACES[key]
    south = Southbound(line) if key in SOUTHBOUND else None
    faces: dict[str, list[list[Point]]] = {}
    for part in parts:
        part(lambda name, corners: faces.setdefault(name, []).append(corners))
    near = min(abs(l) for shapes in faces.values() for face in shapes for _, l, _ in face)
    assert near >= TRAIN_CLEAR_M, f"{key}: a part stands {near:.2f} m from the middle of our track"
    origin, glb, extras = line.middle(s), Glb(), {"s0": s - 5.0, "s1": s + 5.0}
    made = {}
    for name, shapes in faces.items():
        add_material(glb, name)
        ours = [[south.to_ours(s, *p) if south else p for p in face] for face in shapes]
        bent = [np.array([line.at(s + a, l, u) for a, l, u in face]) - origin for face in ours]
        made[name] = bent, None
    glb.node(f"track_signal_{key}", origin, made, extras)
    print("wrote", glb.write(out_dir / f"track_signal_{key}.glb"))
    (out_dir / "models.d").mkdir(exist_ok=True)
    entry = {"url": f"sf/track_signal_{key}.glb", "kind": kind, "name": title, **extras, "route": "red"}
    (out_dir / "models.d" / f"track_signal_{key}.json").write_text(json.dumps(entry, indent=1) + "\n")


def main() -> None:
    ask = argparse.ArgumentParser(description="Build the wayside signals from Daly City south.")
    ask.add_argument("--out", type=Path, default=SF)
    out_dir, line = ask.parse_args().out, Line()
    for key in PLACES:
        build(key, line, out_dir)


if __name__ == "__main__":
    main()
