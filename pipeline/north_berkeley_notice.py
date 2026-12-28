"""Put real words on the 988 notice at North Berkeley's north end, where grey bars stood for them.

The words are Embarcadero's (blender/embarcadero_textures.py): In a crisis? Call or text 988. Any hour, free. The bars go out of
the finished model and the letters go in as flat shapes in the same plane, with the light and paint of what lay there.

Run:  tools/lidar/.venv/bin/python pipeline/north_berkeley_notice.py OUT.glb [MODEL.glb]     a changed copy of the live model
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from matplotlib.font_manager import FontProperties
from matplotlib.textpath import TextPath
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from shapely import constrained_delaunay_triangles
from shapely.geometry import Polygon
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline"))
from clear_shared_faces import Model  # noqa: E402

MODEL = ROOT / "assets" / "sf" / "stations" / "red_north_berkeley.glb"
FONT = ROOT / "data" / "fonts" / "OpenSans-w700-100.ttf"
BAR, RED, INK = (0.42, 0.42, 0.42), (0.62, 0.07, 0.08), (0.03, 0.03, 0.03)  # paint in the model; INK is the sheet's black
BARS = 6
LINES = (("In a crisis?", 0.052, 0.225), ("Call or text", 0.044, 0.150), ("Any hour, free", 0.036, -0.075))  # size of the type and its baseline over the 988's foot, metres


def pieces(points: np.ndarray, faces: np.ndarray) -> np.ndarray:
    """Which connected part each face belongs to."""
    corner = np.unique(points.round(4), axis=0, return_inverse=True)[1].ravel()[faces]
    links = np.vstack([corner[:, :2], corner[:, 1:]])
    n = corner.max() + 1
    return connected_components(coo_matrix((np.ones(len(links)), links.T), shape=(n, n)), directed=False)[1][corner[:, 0]]


def letters(words: str, size: float) -> np.ndarray:
    """Triangles of the words, flat, centred on x = 0, standing on y = 0. Rows of 3 corners, counter-clockwise."""
    path = TextPath((0, 0), words, size=size, prop=FontProperties(fname=str(FONT)))
    rings = [Polygon(p) for p in path.to_polygons(closed_only=True) if len(p) > 3]
    shape = Polygon()
    for ring in rings:  # a ring inside another is its hole
        shape = shape.symmetric_difference(ring.buffer(0))
    faces = [np.array(t.exterior.coords)[:3] for part in getattr(unary_union(shape), "geoms", [shape]) for t in constrained_delaunay_triangles(part).geoms]
    out = np.array(faces)
    (ax, ay), (bx, by) = (out[:, 1] - out[:, 0]).T, (out[:, 2] - out[:, 0]).T
    turn = ax * by - ay * bx < 0
    out[turn] = out[turn][:, ::-1]
    out[..., 0] -= (out[..., 0].min() + out[..., 0].max()) / 2
    return out


def main() -> None:
    out, model = Path(sys.argv[1]), Model(Path(sys.argv[2]) if len(sys.argv) > 2 else MODEL)
    done = 0
    for part in model.parts():
        if "COLOR_0" not in part["attributes"]:
            continue
        values = {k: model.values(i).astype(float) for k, i in part["attributes"].items()}
        faces = model.values(part["indices"]).reshape(-1, 3).astype(int)
        paint = values["COLOR_0"][faces[:, 0], :3]
        red = np.abs(paint - RED).max(1) < 0.004
        if not red.any() or not (np.abs(paint - BAR).max(1) < 0.004).any():
            continue
        which = pieces(values["POSITION"], faces)
        number = values["POSITION"][faces[red]].reshape(-1, 3)
        foot, middle = number[:, 1].min(), (number.min(0) + number.max(0)) / 2
        near = np.array([np.linalg.norm(values["POSITION"][faces[which == k]].reshape(-1, 3).mean(0) - middle) < 0.4 for k in range(which.max() + 1)])
        bars = (np.abs(paint - BAR).max(1) < 0.004) & near[which]
        assert len(np.unique(which[bars])) == BARS, f"{len(np.unique(which[bars]))} bars"
        model_corner = faces[red][0, 0]
        ahead = values["NORMAL"][model_corner] / np.linalg.norm(values["NORMAL"][model_corner])
        right = np.cross((0.0, 1.0, 0.0), ahead)
        rows = {k: [v] for k, v in values.items()}
        count, order = len(values["POSITION"]), [faces[~bars]]
        for words, size, up in LINES:
            flat = letters(words, size).reshape(-1, 2)
            at = middle + flat[:, :1] * right + np.outer(flat[:, 1] + foot + up - middle[1], (0, 1, 0))
            for name in rows:
                rows[name].append(np.repeat(values[name][model_corner][None], len(at), axis=0))
            rows["POSITION"][-1] = at
            rows["COLOR_0"][-1][:, :3] = INK
            order.append(np.arange(count, count + len(at)).reshape(-1, 3))
            count += len(at)
        order = np.vstack(order)
        used, order = np.unique(order, return_inverse=True)
        for name, i in list(part["attributes"].items()):
            part["attributes"][name] = model.replace(i, np.vstack(rows[name])[used])
        part["indices"] = model.replace(part["indices"], order.reshape(-1, 1))
        done += 1
        print(f"{int(bars.sum())} triangles of bars out, {sum(len(r) for r in rows['POSITION'][1:]) // 3} of letters in; facing {ahead.round(2)}")
    assert done == 1, f"{done} notices found"
    model.path = out
    model.write()


if __name__ == "__main__":
    main()
