"""the roof over each open-air station, cast from the station's model, for the game's sky cover (coverMap.js).

One map a station, over both platforms and the tracks between, laid flat in the world: in cells of CELL metres along and
across the track, how much of the cell a roof covers (blurred, so a cell under the roof's edge reads about half) and how
high the roof's underside is over the platform floor (a little spread past the roof's edge, so the blur has a height to
stop at). A roof is what people_floors.py takes for one: anything between ROOF heights over the floor, wider than a sign.
Reads the station models; writes assets/people/roofs.json (the live file the game reads).
   nice -n 15 python3 pipeline/roof_maps.py [part of a station name]       about 30 s a station
"""
import base64
import json
import os
import sys
from pathlib import Path

import numpy as np
from scipy.ndimage import binary_closing, binary_opening, grey_dilation, uniform_filter

sys.path.insert(0, str(Path(__file__).parent))
import people_floors as pf  # noqa: E402  (its main() is not run)
from people_benches import line_points, model_of, to_track, triangles  # noqa: E402

OPEN_AIR = ['Colma', 'Daly City', 'El Cerrito Del Norte', 'El Cerrito Plaza', 'MacArthur', 'Millbrae', 'Richmond', 'West Oakland']
CELL = 0.4  # metres: the sky a point sees changes over metres, not centimetres
BEYOND_M = 12  # past the platform's ends
FAR_BEYOND_M = {'Colma': 40}  # its roof goes on past the platform
REACH_M = (20, 20)  # how far right and left of the track a map goes
# These have roofs farther out, over a second platform or more tracks: a map that ended under them let rain through and left a
# straight line of shade along the platform.
FAR_REACH_M = {'Colma': (20, 44), 'Daly City': (20, 28), 'MacArthur': (20, 34), 'Millbrae': (32, 24)}
BLUR_M = 1.4  # the blur's reach either way (box, twice)
UNDER_STEP_M = 0.1
OUT = Path(os.environ.get('ROOFS_OUT', Path(__file__).parents[1] / 'assets' / 'people' / 'roofs.json'))


def centre_row(name: str) -> tuple[str, dict]:
    """The station's centre line file and row: Millbrae's own branch file for Millbrae (as people_floors.py), else the main line."""
    for file in (['centerline_red_millbrae'] if name == 'Millbrae' else []) + ['centerline_red']:
        for row in json.loads((pf.SF / f'{file}.json').read_text())['stations']:
            if row['name'] == name and row.get('s_platform_start') is not None:
                return file, row
    raise KeyError(name)


def at(line: np.ndarray, s: float) -> np.ndarray:
    """x, y, z of the centre line at s; past its end, straight on. Millbrae's begins at the platform, inside the map."""
    k = int(np.clip(np.searchsorted(line[:, 0], s) - 1, 0, len(line) - 2))
    a, b = line[k], line[k + 1]
    return (a + (s - a[0]) / (b[0] - a[0]) * (b - a))[1:4]


def roof_map(name: str) -> dict:
    file, row = centre_row(name)
    line = line_points(file)
    top = json.loads((pf.PEOPLE / 'platforms_red.json').read_text())['stations'][name]['platform']['top']
    beyond_m = FAR_BEYOND_M.get(name, BEYOND_M)
    s0, s1 = row['s_platform_start'] - beyond_m, row['s_platform_end'] + beyond_m
    right_m, left_m = FAR_REACH_M.get(name, REACH_M)
    low = np.array([s0, -right_m])
    size = np.array([int((s1 - s0) / CELL), int((right_m + left_m) / CELL)])
    tris = triangles(model_of(name))
    near = line[(line[:, 0] > s0 - 50) & (line[:, 0] < s1 + 50)]
    here = to_track(tris.reshape(-1, 3), near).reshape(-1, 3, 3)
    here[..., 2] -= top  # height over the platform floor
    keep = (here[..., 2].max(1) > pf.ROOF[0]) & (here[..., 2].min(1) < pf.ROOF[1])
    over = np.zeros(size, dtype=bool)
    under = np.full(size, np.inf)
    for points in pf.samples(here[keep]):
        points = points[(points[:, 2] > pf.ROOF[0]) & (points[:, 2] < pf.ROOF[1])]
        cell = np.floor((points[:, :2] - low) / CELL).astype(int)
        ok = ((cell >= 0) & (cell < size)).all(1)
        over[tuple(cell[ok].T)] = True
        np.minimum.at(under, tuple(cell[ok].T), points[ok, 2])
    sign = int(round(0.9 / CELL)) | 1  # narrower than 90 cm it is a lamp, a post or a sign (people_floors.py SIGN)
    roof = binary_opening(binary_closing(over), np.ones((sign, sign), dtype=bool))
    reach = int(round(BLUR_M / CELL))
    cover = roof.astype(float)
    for _ in range(2):
        cover = uniform_filter(cover, 2 * reach + 1, mode='constant')
    height = np.where(roof & np.isfinite(under), under, 0.0)
    height = grey_dilation(height, size=(4 * reach + 1, 4 * reach + 1))  # out past the edge, as far as the blur reaches
    # The world frame: the map's corner and the vectors that give u and v from a world offset (x, z), as coverMap.js reads them.
    a, b = at(line, s0), at(line, s1)
    ahead = (b - a)[[0, 2]] / np.linalg.norm((b - a)[[0, 2]])
    left = np.array([ahead[1], -ahead[0]])  # people.js frameAt: (ahead.z, -ahead.x)
    length, width = size * CELL
    origin = a[[0, 2]] + left * low[1]
    middle = line[(line[:, 0] >= s0) & (line[:, 0] <= s1)]
    chord = np.abs((middle[:, [1, 3]] - a[[0, 2]]) @ left).max()
    to_bytes = lambda v: base64.b64encode(np.clip(np.round(v), 0, 255).astype(np.uint8).T.copy().tobytes()).decode()  # noqa: E731  rows of l
    return {
        'centre': [round(float(v), 2) for v in (a[[0, 2]] + b[[0, 2]]) / 2],
        'origin': [round(float(v), 3) for v in origin],
        'along': [float(v) for v in ahead / length], 'across': [float(v) for v in left / width],
        'floor': [round(float(a[1] + top), 3), round(float(b[1] - a[1]), 3)],
        'ns': int(size[0]), 'nl': int(size[1]),
        'cover': to_bytes(cover * 255), 'under': to_bytes(np.where(height > 0, height / UNDER_STEP_M, 0)),
        'chord_m': round(float(chord), 3), 'model': [model_of(name).name, model_of(name).stat().st_size],
        'roofed_cells': int(roof.sum()),
    }


def main() -> None:
    wanted = sys.argv[1] if len(sys.argv) > 1 else ''
    before = json.loads(OUT.read_text())['stations'] if OUT.exists() else {}
    for name in OPEN_AIR:
        if wanted in name or name in wanted.split(','):
            before[name] = roof_map(name)
            m = before[name]
            print(f"{name:22s} {m['ns']} x {m['nl']} cells, {m['roofed_cells']} roofed, chord {m['chord_m']} m", flush=True)
    OUT.write_text(json.dumps({'what': 'Roofs over the open-air stations for the sky cover; see pipeline/roof_maps.py',
                               'cell': CELL, 'under_step': UNDER_STEP_M, 'stations': before}, separators=(',', ':')))
    print('wrote', OUT, f'{OUT.stat().st_size / 1024:.0f} KB')


if __name__ == '__main__':
    main()
