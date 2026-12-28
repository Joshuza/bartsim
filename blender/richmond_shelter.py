"""The white shelter beside the entrance tower at Richmond station, right of the northbound track: one sloping roof on two
pairs of posts, and the small roof over the tower's door.

  [LIDAR]   USGS 3DEP point cloud of 2017 to 2018 (public domain), in half-metre cells: both outlines and how the roofs slope. A plane
            fits the 240 cells of the large roof to 0.11 m. The ground under it is 2.1 m below the rail.
  [CABCAM]  BART's 2025 Cab Cam northbound, 448.4 and 448.6 s: the white edge and the greyer underside, and the posts, one upright and
            one leaning to the high side in each pair.
  [ASSUMED] the posts' exact places along the low edge, and how thick the small roof is.

Imported by build_station_richmond.py. Places are (s, l, u): s along the track, l left of it, u over the rail. Plain Python runs the
checks:  python3 blender/richmond_shelter.py
"""
from __future__ import annotations

import numpy as np

# [LIDAR] the outline going round, from the low corner a train passes first
ROOF = np.array([(41862.8, -14.6), (41859.6, -16.3), (41859.9, -19.2), (41873.4, -28.6), (41875.6, -23.2)])
DOOR_ROOF = np.array([(41872.5, -15.7), (41871.2, -17.3), (41874.2, -19.8), (41875.5, -18.2)])
SLOPES = {"roof": ((41867.38, -21.48), (-0.0921, -0.1267), 2.55), "door": ((41873.58, -17.83), (-0.0693, -0.1311), 1.48)}  # [LIDAR] a place, the slope along s and l, the top there
THICK = {"roof": 0.28, "door": 0.12}  # [CABCAM] the white edge of the large one
FEET, GROUND = ((41865.2, -16.4), (41874.3, -22.6)), -2.1  # [CABCAM] each pair stands from one foot; [LIDAR]
DEEP = -5.6  # the upright posts go on down to here: our near ground lies up to 2.8 m lower at this spot than the lidar's
POST = 0.22  # [CABCAM] across
LEANS = 1.0  # [CABCAM] how far the leaning post's head stands from the upright one's
WHITE, UNDERSIDE = (0.80, 0.81, 0.82), (0.50, 0.51, 0.51)

Quad = tuple[str, np.ndarray, bool]  # as in richmond_pylon.py: the material's name, the corners seen from outside, no picture


def top_at(which: str, place: np.ndarray) -> float:
    middle, slope, top = SLOPES[which]
    return top + float((np.asarray(place) - middle) @ slope)


def prism(low: np.ndarray, high: np.ndarray, under: str) -> list[Quad]:
    """The six faces between two rings of four corners that stand over one another."""
    middle = np.concatenate([low, high]).mean(0)
    faces = [(under, low), ("shelter_white", high)] + [("shelter_white", np.array([low[k], low[k - 1], high[k - 1], high[k]])) for k in range(4)]
    out = []
    for name, ring in faces:
        n = np.cross(ring[1] - ring[0], ring[3] - ring[0])
        out.append((name, ring if n @ (ring.mean(0) - middle) > 0 else ring[::-1], False))
    return out


def slab(which: str, ring: np.ndarray) -> list[Quad]:
    high = np.array([[*p, top_at(which, p)] for p in ring])
    return prism(high - [0, 0, THICK[which]], high, "shelter_under")


def post(foot: np.ndarray, head: np.ndarray) -> list[Quad]:
    """A square post that ends inside the roof."""
    square = np.array([(-1, -1), (1, -1), (1, 1), (-1, 1)]) * POST / 2
    ends = [np.column_stack([square + end[:2], np.full(4, end[2])]) for end in (foot, head)]
    return prism(*ends, "shelter_white")


def quads() -> list[Quad]:
    a, b, c, d, e = ROOF
    part = a + 0.3 * (e - a)  # the five corners as two pieces of four; the faces where they meet lie inside and are left out
    inside = np.array([*(part + c) / 2, 0])[:2]
    out = [q for ring in ((a, b, c, part), (part, c, d, e)) for q in slab("roof", np.array(ring)) if np.abs(q[1][:, :2].mean(0) - inside).max() > 0.01]
    out += slab("door", DOOR_ROOF)
    along = (e - a) / np.linalg.norm(e - a)
    to_high = np.array([along[1], -along[0]])
    to_high *= np.sign(to_high @ (d - e))
    for foot in np.array(FEET):
        for lean in (0.0, LEANS):
            head = foot + to_high * lean
            out += post(np.array([*foot, GROUND if lean else DEEP]), np.array([*head, top_at("roof", head) - THICK["roof"] / 2]))
    return out


def build(st) -> None:
    """The shelter in the station's model."""
    import station_kit as K
    from richmond_pylon import add_quads
    add_quads(st, "shelter", quads(), {"shelter_white": K.material("ri_shelter_white", WHITE, 0.5), "shelter_under": K.material("ri_shelter_under", UNDERSIDE, 0.6)})


def check() -> None:
    made = quads()
    assert len(made) == 10 + 6 + 4 * 6, "two open pieces of roof, the small roof and four posts"
    assert all(q[:, 1].max() < -14.0 for _, q, _ in made), "clear of the track and its fence"
    flat = [np.linalg.svd(q - q.mean(0))[1][2] for _, q, _ in made]
    assert max(flat) < 1e-6, "every face is flat"
    tops = [top_at("roof", p) for p in ROOF]
    assert 1.9 < min(tops) < 2.2 and 2.8 < max(tops) < 3.1, "the edges as high as the lidar's"
    print(f"richmond_shelter: {len(made)} faces, the roof's corners {np.round(tops, 2).tolist()} m over the rail; checks passed")


if __name__ == "__main__":
    check()
