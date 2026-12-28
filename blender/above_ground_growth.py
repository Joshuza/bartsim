"""Ivy and weeds of the open cut north of Balboa Park, where the cab film shows them.

build_above_ground.py calls ivy() and weeds() for each chunk. IVY and WEEDS were read by eye from stills of the 2160p
cab film (Tunnel Vision, Millbrae to Richmond) every 15 to 30 m from s 800 to 1455: good to about 5 m along the line,
0.5 m in the ivy's depth and 0.1 m in the weeds' height. Where each single tuft stands inside its strip is drawn at
random. The ivy is the same draped sheet the open-air walls use (wall_ivy.py), the weeds are tree_shapes.py's patch.
"""
from __future__ import annotations

import math

import numpy as np

import wall_ivy

# wall side, s from, s to, how far the runners hang below the wall's top, how far they stand out, how high they pile up on it
IVY = (
    ("left", 795.0, 884.0, 2.1, 0.55, 1.0),
    ("left", 882.0, 936.0, 1.1, 0.5, 1.1),
    ("left", 934.0, 950.0, 0.4, 0.2, 0.3),
    ("left", 978.0, 998.0, 0.6, 0.3, 0.6),
    ("left", 1389.0, 1395.0, 2.4, 0.3, 0.5),  # one long strand by itself
    ("left", 1410.0, 1460.0, 1.5, 0.6, 1.3),
    ("right", 807.0, 824.0, 1.5, 0.5, 1.2),
    ("right", 1062.0, 1083.0, 1.5, 0.6, 1.8),
    ("right", 1184.0, 1214.0, 3.6, 0.7, 1.8),
    ("right", 1228.0, 1235.0, 1.0, 0.2, 0.3),
    ("right", 1239.0, 1247.0, 1.2, 0.25, 0.3),
)
MOUTH_HANG_M, MOUTH_OUT_M, MOUTH_CREST_M = 0.85, 0.4, 0.8  # over the other track's tunnel mouth at the north end
MOUTH_FROM_L = 2.4  # from the post between the two mouths to the left wall

# strip, s from, s to, tufts per metre, how tall (m)
WEEDS = (
    ("beside", 794.0, 818.0, 7.0, (0.12, 0.38)),   # thick and green against our left rail
    ("between", 862.0, 886.0, 3.0, (0.06, 0.14)),  # from 886 to 914 the tracks lie in a concrete crossing
    ("between", 914.0, 948.0, 5.0, (0.07, 0.2)),
    ("between", 948.0, 990.0, 1.2, (0.06, 0.14)),
    ("between", 990.0, 1022.0, 4.0, (0.08, 0.26)),
    ("between", 1022.0, 1330.0, 0.25, (0.05, 0.12)),
    ("between", 1330.0, 1400.0, 1.2, (0.06, 0.16)),
    ("between", 1400.0, 1452.0, 3.5, (0.07, 0.24)),
    ("other", 1354.0, 1378.0, 3.0, (0.06, 0.14)),  # low mats between the other track's rails
    ("foot", 800.0, 828.0, 1.2, (0.12, 0.3)),
    ("foot", 914.0, 1064.0, 2.2, (0.1, 0.32)),
    ("foot", 1064.0, 1180.0, 0.5, (0.1, 0.25)),
    ("foot", 1180.0, 1262.0, 4.0, (0.2, 0.6)),     # the fullest: green bushes up to knee height
    ("foot", 1262.0, 1400.0, 1.6, (0.1, 0.3)),
    ("foot", 1400.0, 1455.0, 5.0, (0.14, 0.42)),
)
FOOT_L = -3.5  # where the wall stands farther off than this the strip stays beside the track
CLEAR_M = 1.95  # a tuft on the wall's side stays this far from our track's centre: outside the third rail and its cover
GREEN = (0.44, 1.0, 0.5)  # linear, on the drawn dry grass: the film's weeds here are fresh green, a little yellower than its ivy
SUNK_M = 0.02  # a tuft's foot stands this far down in the ballast


def ivy(b, plan: dict, track, s_from: float, s_to: float, mouth_top: float, mat) -> None:
    """The clumps that start between two places, and the one over the north mouth when it does."""
    cut = plan["in_cut"]
    s, rail = plan["s"][cut], plan["rail"][cut]
    pos, _, n = track.frame(s)
    runs = [run for run in IVY if s_from <= run[1] < s_to]
    for side, face, top, away in (("left", "wall_lL", "wall_topL", n), ("right", "wall_lR", "wall_topR", -n)):
        wall_ivy.ivy(b, side, s, pos[:, :2] + plan[face][cut][:, None] * n, rail + plan[top][cut], away, mat, runs)
    end = plan["cut"][1]
    if s_from <= end < s_to:
        at = np.linspace(MOUTH_FROM_L, float(np.interp(end, s, plan["wall_lL"][cut])), 8)
        pos, t, n = track.frame(np.full(len(at), end))
        run = ("mouth", at[0], at[-1], MOUTH_HANG_M, MOUTH_OUT_M, MOUTH_CREST_M)
        wall_ivy.ivy(b, "mouth", at, pos[:, :2] + at[:, None] * n, np.full(len(at), np.interp(end, s, rail) + mouth_top), t, mat, [run])


def spots(plan: dict, s_from: float, s_to: float, bed: tuple, spread: float, seed: int) -> list[tuple[float, ...]]:
    """(s, l, height over the rail, half-width scale, tall) of every tuft. bed is the ballast's (half-width of its top,
    its top, half-width at its toe, its toe), spread how far the patch reaches from its middle at scale 1."""
    rng = np.random.default_rng(seed)
    half, bed_top, toe_half, toe = bed
    at = lambda key, s: float(np.interp(s, plan["s"], plan[key]))  # noqa: E731
    out = []
    for strip, s0, s1, per_m, (low, high) in WEEDS:
        a, z = max(s0, s_from), min(s1, s_to)
        for s in rng.uniform(a, z, rng.poisson(per_m * (z - a))) if z > a else ():
            other, tall = at("l_other", s), rng.uniform(low, high)
            wide, room = tall * rng.uniform(0.9, 1.6), math.inf
            if strip == "between":
                l = other / 2 + rng.normal(0, 0.45)
            elif strip == "beside":
                l = rng.uniform(1.35, 1.95)
            elif strip == "other":
                l = other + rng.uniform(-0.55, 0.55)
            else:
                l = max(at("wall_lR", s), FOOT_L) + rng.uniform(0.08, 0.55)
                room = -CLEAR_M - l
            wide = min(wide, room / spread)
            off = min(abs(l), abs(l - other))
            up = max(plan["floor_u"], float(np.interp(off, (half, toe_half), (bed_top, toe))))
            out.append((float(s), l, up - SUNK_M, wide, tall))
    return out


def green(mesh):
    """The patch of weeds in GREEN: a copy with its depth shading tinted, so it needs no material of its own."""
    import bpy  # noqa: PLC0415
    name = f"{mesh.name}_green"
    if name in bpy.data.meshes:
        return bpy.data.meshes[name]
    copy = mesh.copy()
    copy.name = name
    for c in copy.color_attributes["Col"].data:
        c.color = (*(v * g for v, g in zip(c.color, GREEN)), c.color[3])
    return copy


def weeds(parent, plan: dict, track, models: dict, s_from: float, s_to: float, bed: tuple, seed: int) -> int:
    """Every tuft between two places as an instance under parent."""
    import bpy  # noqa: PLC0415  (check() runs without Blender)
    mesh = green(*models[("weeds", 1.0)])
    spread = max(math.hypot(v.co.x, v.co.y) for v in mesh.vertices)
    found = spots(plan, s_from, s_to, bed, spread, seed)
    turns = np.random.default_rng(seed + 1).uniform(0, 2 * math.pi, len(found))
    for i, ((s, l, up, wide, tall), turn) in enumerate(zip(found, turns)):
        pos, _, n = track.frame(np.array([s]))
        obj = bpy.data.objects.new(f"{mesh.name}.{parent.name}.{i}", mesh)
        obj.location = (*(pos[0, :2] + l * n[0]), float(np.interp(s, plan["s"], plan["rail"])) + up)
        obj.rotation_euler, obj.scale = (0.0, 0.0, turn), (wide, wide, tall)
        obj.parent = parent
        bpy.context.scene.collection.objects.link(obj)
    return len(found)


def check() -> None:
    """Tufts stand on the bed, below the trains' floor, and on the wall's side clear of the third rail."""
    s = np.arange(768.0, 1462.0, 2.0)
    flat = lambda v: np.full(len(s), v)  # noqa: E731
    plan = {"s": s, "l_other": flat(5.3), "wall_lR": flat(-3.1), "floor_u": -0.45}
    bed, spread = (1.75, -0.21, 2.6, -0.75), 1.0
    found = np.array(spots(plan, 700.0, 1500.0, bed, spread, 1))
    _, l, up, wide, tall = found.T
    assert len(found) > 500 and wide.min() > 0
    assert (up >= -0.45 - SUNK_M - 1e-9).all() and (up <= bed[1]).all()
    near = np.minimum(abs(l), abs(l - 5.3)) < 2.2
    assert (up + tall)[near].max() < 0.3, "nothing taller than a rail beside the trains"
    foot = l < 0
    assert (l + wide * spread)[foot].max() <= -CLEAR_M + 1e-9
    assert all(s1 - s0 >= 2 * wall_ivy.STEP_M for _, s0, s1, *_ in IVY)
    print("above_ground_growth: ok,", len(found), "tufts")


if __name__ == "__main__":
    check()
