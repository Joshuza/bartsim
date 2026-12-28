"""Build the crossovers between our track and the one beside it, one model per place.

  python3 blender/build_crossovers.py [--out FOLDER] [PLACE ...]     a second or two, without Blender

Without places it builds all of PLACES. Writes assets/sf/track_crossover_<place>.glb and its entry in assets/sf/models.d/
(or both into FOLDER, to look at before installing); then run pipeline/build_models_index.py.

crossover_shapes.py makes the shapes in metres along and beside our track; this script bends them onto the line, and
plain_glb.py writes them. Plates, ties and the switch machines' boxes are copies of one box per material, which the game draws as instances.
The materials carry the names and looks of blender/build_track.py's, so the sim treats them like the rest of the track.

Sources: [OSM] the ways tagged service=crossover (data/osm, ODbL) give each place's ends; the frog numbers follow from
their lengths and the tracks' distance (crossover_shapes.LEAD). The line has more crossovers than PLACES lists.
"""
import argparse
import json
import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np

import crossover_shapes as shapes
import track_open_air
from plain_glb import Glb, to_gltf, turn_of

ROOT = Path(__file__).resolve().parent.parent
SF = ROOT / "assets" / "sf"
TEX = ROOT / "data" / "above_ground" / "tex"

# name: (colour, metallic, roughness, texture), as MATERIALS in blender/build_track.py, which gives their sources
LOOKS = {
    "steel_running_open": ((0.36, 0.27, 0.21), 0.5, 0.55, None),
    "steel_rust_open": ((0.12, 0.088, 0.062), 0.0, 0.85, None),
    "concrete_open": ((0.176, 0.108, 0.070), 0.0, 0.95, None),
    "concrete_shade": ((0.012, 0.013, 0.016), 0.0, 1.0, None),
    "fastener_open": ((0.09, 0.065, 0.05), 0.0, 0.8, None),
    "fiberglass_open": ((0.57, 0.54, 0.44), 0.0, 0.65, None),
    "ballast": ((1.0, 1.0, 1.0), 0.0, 1.0, TEX / "ballast.jpg"),
    "ties": ((1.0, 1.0, 1.0), 0.0, 0.92, TEX / "ties.jpg"),
}


@dataclass(frozen=True)
class Place:
    name: str
    crossovers: tuple[tuple[float, int, int], ...]  # (middle, frog number, rises), as crossover_shapes.Crossover
    other: float | str  # metres to the track beside ours, or the corridor file that has it
    ballast: bool = False
    deck: bool = False  # the tracks stand on two girders, so a deck joins them
    inner_third: tuple[tuple[float, float], ...] = ()  # short third rails between the tracks [CABCAM]
    route: str | None = None  # None: both lines run here


PLACES = {
    # OSM ways 654563365 (s 18899.8 to 18963.5) and 654563364 (18992.9 to 19063.7); the other track is 4.30 m over
    # (build_west_oakland.py OTHER), and the deck is one there already (CROSSOVER)
    "west_oakland": Place("Crossovers before West Oakland", ((18931.6, 10, -1), (19028.3, 10, 1)), 4.30,
                          inner_third=((18862.0, 18898.0), (18966.5, 18993.5))),
    # OSM ways 654376801 (23955.2 to 24044.8) and 654376799 (24262.7 to 24358.1), to the K line's middle track
    "macarthur": Place("Crossovers south of MacArthur", ((24000.0, 15, -1), (24310.4, 15, 1)), "track_13.json", ballast=True, route="red"),
    # OSM ways 549563832 (37864.3 to 37911.2) and 549563831 (37932.6 to 37982.5)
    "del_norte": Place("Crossovers before El Cerrito del Norte", ((37887.8, 8, -1), (37957.6, 8, 1)), 4.70, deck=True,
                       inner_third=((37826.0, 37860.0),), route="red"),
}


def log(*a: object) -> None:
    print("[crossovers]", *a, flush=True)


class Line:
    """Our track: from (s, metres left, metres over the rail) to Blender's east, north, up."""

    def __init__(self) -> None:
        points = np.array(json.loads((SF / "centerline_red.json").read_text())["points"], float)
        self.s, *self.xyz = np.ascontiguousarray(points.T)[:4]  # whole rows: np.interp would copy a column at every call

    def middle(self, s: float) -> np.ndarray:
        return np.array([np.interp(s, self.s, v) for v in self.xyz])

    def ahead(self, s: float) -> np.ndarray:
        step = self.middle(s + 1.0) - self.middle(s - 1.0)
        return step / np.linalg.norm(step)

    def at(self, s: float, l: float, u: float) -> np.ndarray:
        t = self.ahead(s)
        return self.middle(s) + l * np.array([-t[1], t[0], 0.0]) / math.hypot(t[0], t[1]) + [0.0, 0.0, u]


def spacing(line: Line, other: float | str) -> shapes.Spacing:
    if isinstance(other, float):
        return lambda s: np.full_like(np.asarray(s, float), other)
    points = np.array(json.loads((ROOT / "data" / "red_line" / "corridor" / other).read_text())["points"], float)
    beside, left = [], []
    for _, east, north, _, s in points[np.argsort(points[:, 4])]:
        t = line.ahead(s)
        rel = np.array([east, north]) - line.middle(s)[:2]
        beside.append(s)
        left.append((t[0] * rel[1] - t[1] * rel[0]) / math.hypot(t[0], t[1]))
    return lambda s: np.interp(s, beside, left)


def look_of(name: str) -> str:
    """The name of build_track.py's material for a part out in the open."""
    return name if name in LOOKS else f"{name}_open"


def swept(faces: list, line: Line, origin: np.ndarray, textured: bool) -> tuple[list[np.ndarray], list[np.ndarray] | None]:
    """Faces bent onto the line, in metres from origin, and where they lie in the ground's picture, one metre to a picture."""
    bent = [np.array([line.at(*p) for p in face]) - origin for face in faces]
    return bent, [f[:, :2] for f in bent] if textured else None


def unit_box(size: tuple[float, float, float] | None) -> tuple[list[np.ndarray], list[np.ndarray] | None]:
    """A box one metre each way hanging from its top, open underneath: x ahead, y left. Ties pass their size, so their
    picture keeps its scale."""
    (a, b, c) = size or (1.0, 1.0, 1.0)
    x, y = a / 2, b / 2
    p = np.array([(-x, -y, -c), (x, -y, -c), (x, y, -c), (-x, y, -c), (-x, -y, 0), (x, -y, 0), (x, y, 0), (-x, y, 0)])
    sides = (((4, 5, 6, 7), (0, 1)), ((0, 1, 5, 4), (0, 2)), ((1, 2, 6, 5), (1, 2)), ((2, 3, 7, 6), (0, 2)), ((3, 0, 4, 7), (1, 2)))
    return [p[list(k)] for k, _ in sides], [p[list(k)][:, axes] for k, axes in sides] if size else None


def add_copies(glb: Glb, name: str, key: str, boxes: list, line: Line, origin: np.ndarray, extras: dict) -> None:
    """The boxes of one material as copies of one mesh."""
    size = tuple(np.median([b[3] for b in boxes], axis=0).tolist()) if LOOKS[look_of(key)][3] else None
    node = glb.node(f"{name}_{key}_copies", origin, {look_of(key): unit_box(size)}, extras)
    places = np.array([to_gltf(line.at(s, l, top) - origin) for s, l, top, _ in boxes])
    scales = np.array([box for *_, box in boxes]) / np.array(size or (1.0, 1.0, 1.0))
    glb.copies(node, places, np.array([turn_of(line.ahead(s)) for s, *_ in boxes]), scales[:, [0, 2, 1]])  # glTF's y is up


def merged(all_parts: list[shapes.Shapes]) -> shapes.Shapes:
    out = shapes.Shapes()
    for parts in all_parts:
        for key, faces in parts.faces.items():
            out.faces.setdefault(key, []).extend(faces)
        for key, boxes in parts.boxes.items():
            out.boxes.setdefault(key, []).extend(boxes)
    return out


def build(key: str, place: Place, line: Line, out_dir: Path) -> None:
    apart = spacing(line, place.other)
    made, ranges = [], []
    for middle, frog, rises in place.crossovers:
        x = shapes.Crossover(middle, frog, rises, apart)
        parts = shapes.build(x, place.ballast, track_open_air.shade_per_height(tuple(line.ahead(middle)[:2])))
        lo, hi = x.span
        log(f"{key}: No. {frog}, s {lo:.1f} to {hi:.1f}, {hi - lo:.1f} m, tracks {x.apart(middle):.2f} m apart")
        made.append(parts)
        ranges += [lo, hi]
    extra = shapes.Shapes()
    if place.deck:
        shapes.deck(extra, min(ranges) - 3.0, max(ranges) + 3.0, apart)
    for a, b in place.inner_third:
        shapes.inner_third_rail(extra, a, b, shapes.INVERT)
        ranges += [a, b]
    s0, s1 = min(ranges) - 5.0, max(ranges) + 5.0
    origin = line.middle((s0 + s1) / 2)
    parts = merged([*made, extra])
    name, extras, glb = f"track_crossover_{key}", {"s0": round(s0, 1), "s1": round(s1, 1)}, Glb()
    for look in dict.fromkeys(map(look_of, [*parts.faces, *parts.boxes])):
        colour, metallic, roughness, texture = LOOKS[look]
        picture = glb.picture(texture.read_bytes(), "image/jpeg") if texture else None
        glb.material(look, colour, metallic, roughness, picture, two_sided=look.startswith("fiberglass"))  # the cover board is a thin sheet
    glb.node(name, origin, {look_of(k): swept(f, line, origin, LOOKS[look_of(k)][3] is not None) for k, f in parts.faces.items()}, extras)
    for k, boxes in parts.boxes.items():
        add_copies(glb, name, k, boxes, line, origin, extras)
    log("wrote", glb.write(out_dir / f"{name}.glb"))
    (out_dir / "models.d").mkdir(exist_ok=True)
    entry = {"url": f"sf/{name}.glb", "kind": "track", "name": place.name, **extras,
             **({"route": place.route} if place.route else {})}
    (out_dir / "models.d" / f"{name}.json").write_text(json.dumps(entry, indent=1) + "\n")


def main() -> None:
    ask = argparse.ArgumentParser(description="Build the crossovers between the two tracks.")
    ask.add_argument("--out", type=Path, default=SF)
    ask.add_argument("places", nargs="*", metavar="PLACE")
    args = ask.parse_args()
    line = Line()
    for key in args.places or PLACES:
        build(key, PLACES[key], line, args.out)


if __name__ == "__main__":
    main()
