"""Big low buildings of the far city get tall doors along the ground in place of rows of small windows.

A hangar or warehouse was a box with house windows all over. Buildings of LEAST_M2 and more, at most MOST_H tall, now
show one door opening per BAY metres, from the ground to 43 % of the wall (ASSUMED, by eye). Those the map calls homes,
schools, hospitals, offices, hotels or garages keep their windows, and so do San Francisco's big unnamed blocks, which
are mostly flats. Only texture coordinates change. Running it twice gives the same files.

Run after blender/build_far_world.py or build_far_city.py has rewritten a tile, then make the web copies:
  uv run --no-project --with duckdb --with numpy --with shapely python pipeline/far_sheds.py --uses   (after a new map)
  tools/lidar/.venv/bin/python pipeline/far_sheds.py OUT_DIR    changed tiles in OUT_DIR, with list.txt
Reads  data/far_city/buildings.parquet (--uses), data/far_city/uses.npz, assets/sf/far_world/houses_*.glb, assets/sf/far_city
"""

import json
import struct
import sys
from collections import Counter
from pathlib import Path

import numpy as np

R = Path(__file__).resolve().parent.parent
CITY = R / "data/far_city"
LEAST_M2, MOST_H, SINK, BAY = 2500.0, 20.0, 2.5, 9.0
V0, SPAN = 0.32, 0.92  # window_tile(): the pane starts at 0.32 of the tile, the next one's frame at 1.28
KEEP = (
    "residential/",
    "education/",
    "medical/",
    "religious/",
    "civic/",
    "entertainment/",
    "commercial/hotel",
    "transportation/parking",
    "commercial/office",
)


def uses() -> None:
    """Middle, area and use of every footprint of 2,000 m2 and more, in the game's metres."""
    import math

    import duckdb
    import shapely

    O = (37.7369, -122.4352)
    a, f = 6378137.0, 1 / 298.257223563
    e2, sn = f * (2 - f), math.sin(math.radians(O[0]))
    n = math.radians(a * (1 - e2) / (1 - e2 * sn * sn) ** 1.5)
    e = math.radians(a / math.sqrt(1 - e2 * sn * sn) * math.cos(math.radians(O[0])))
    r = duckdb.sql(f"select subtype,class,wkb from '{CITY / 'buildings.parquet'}'").fetchall()
    g = shapely.transform(shapely.from_wkb([bytes(x[2]) for x in r]), lambda p: (p - (O[1], O[0])) * (e, n))
    ar = shapely.area(g)
    k = np.flatnonzero(ar >= 2000)
    c = shapely.get_coordinates(shapely.centroid(g[k]))
    np.savez(CITY / "uses.npz", xy=c, area=ar[k], use=np.array([f"{r[i][0]}/{r[i][1]}" for i in k]))
    print(len(k))


def load(p):
    raw = p.read_bytes()
    n = struct.unpack_from("<I", raw, 12)[0]
    g = json.loads(raw[20 : 20 + n])
    return raw, g, 20 + n + 8


def arr(raw, g, b, i):
    a = g["accessors"][i]
    v = g["bufferViews"][a["bufferView"]]
    k = {"VEC3": 3, "VEC2": 2, "VEC4": 4, "SCALAR": 1}[a["type"]]
    t = {5126: "<f4", 5125: "<u4", 5123: "<u2", 5121: "u1"}[a["componentType"]]
    off = b + v.get("byteOffset", 0) + a.get("byteOffset", 0)
    assert "byteStride" not in v
    return np.frombuffer(raw, t, a["count"] * k, off).reshape(-1, k), off


def doors(OUT: Path) -> None:
    from scipy.spatial import cKDTree

    u = np.load(CITY / "uses.npz")
    near = cKDTree(u["xy"])
    tot = Counter()
    uses = Counter()
    places = []
    files = sorted((R / "assets/sf/far_world").glob("houses_*[0-9].glb")) + [R / f"assets/sf/far_city/city_s{a}.glb" for a in (-6000, -3000, 0)]
    for p in files:
        raw, g, b = load(p)
        new = bytearray(raw)
        changed = 0
        for m in g["meshes"]:
            q = m["primitives"][0]
            at = q["attributes"]
            P, _ = arr(raw, g, b, at["POSITION"])
            U, off = arr(raw, g, b, at["TEXCOORD_0"])
            U = U.copy()
            # A box starts with its ring of ten wall points: bottom, top, five times, the fifth over the first.
            i = np.arange(len(P) - 13)
            ok = (
                (U[i, 0] == 0)
                & (U[i + 1, 0] == 0)
                & (np.abs(P[i] - P[i + 8]).max(1) < 1e-3)
                & (np.abs(P[i + 1] - P[i + 9]).max(1) < 1e-3)
                & (np.abs(P[i][:, [0, 2]] - P[i + 1][:, [0, 2]]).max(1) < 1e-3)
                & (P[i + 1, 1] > P[i, 1])
            )
            ok &= U[i + 8, 0] >= 4
            i = i[ok]
            tot["boxes"] += len(i)
            w = np.hypot(*(P[i + 2] - P[i])[:, [0, 2]].T)
            d = np.hypot(*(P[i + 4] - P[i + 2])[:, [0, 2]].T)
            h = P[i + 1, 1] - P[i, 1] - SINK
            big = (w * d >= LEAST_M2) & (h <= MOST_H) & (h >= 3)
            mid = (P[i] + P[i + 4]) / 2
            dist, near_i = near.query(np.c_[mid[:, 0], -mid[:, 2]])
            for k in np.flatnonzero(big):
                use = str(u["use"][near_i[k]]) if dist[k] < max(20, 0.2 * max(w[k], d[k])) else "no match"
                if use.startswith(KEEP) or (
                    use in ("None/None", "no match") and p.name.startswith("city_")
                ):  # in San Francisco a big unnamed box is mostly a block of flats
                    tot["kept"] += 1
                    continue
                uses[use] += 1
                j = i[k]
                s = 0.0
                top = V0 + SPAN
                bot = V0 - SPAN * SINK / h[k]
                for c in range(5):
                    U[j + 2 * c] = (s, 1 - bot)
                    U[j + 2 * c + 1] = (s, 1 - top)  # glTF v runs down
                    s += max(1, round((w if c % 2 == 0 else d)[k] / BAY))
                changed += 1
                places.append(
                    (
                        p.name,
                        round(float(mid[k, 0]), 1),
                        round(float(-mid[k, 2]), 1),
                        round(float(w[k])),
                        round(float(d[k])),
                        round(float(h[k]), 1),
                        use,
                    )
                )
            data = U.astype("<f4").tobytes()
            new[off : off + len(data)] = data
            a = g["accessors"][at["TEXCOORD_0"]]
            assert "min" not in a
        tot["changed"] += changed
        if changed:
            (OUT / p.parent.name).mkdir(parents=True, exist_ok=True)
            (OUT / p.parent.name / p.name).write_bytes(new)
            assert len(new) == len(raw)
        print(p.name, changed)
    (OUT / "list.txt").write_text("\n".join(map(str, places)))
    print(tot, uses.most_common(20))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    uses() if sys.argv[1] == "--uses" else doors(Path(sys.argv[1]))
