"""What San Bruno shows to the street: the parapets of glass blocks round the openings to the sky, the curved roof over the entrance on
the Tanforan side with its blue posts, the striped wall at its north end, and the coloured glass in the north gable.

Sources:
  [PHOTO street]  "BART-sanbruno.jpg", from the north-west: slate parapets with glass blocks in pairs, the entrance's curved roof, the dark
                  panes right of the gable's middle (the coloured glass seen from behind).
  [PHOTO gates]   "San Bruno BART station interior": that glass from inside, gold with a blue field, and the red band across the gable.
  [LIDAR]         data/stations/signs_1215/sb_canopy_lidar.py: the entrance roof's outer edge, its section, the flat roof beside the hall.
  [GUESS]         the entrance roof's inner edge, how many posts, the outside of the long wall. The parapet's far end bows out a little
                  in the photo; ours is straight.

Self-check, no Blender needed: python3 blender/san_bruno_outside.py
"""
from __future__ import annotations

import re

import san_bruno_curves as V
import san_bruno_hall as W
import san_bruno_roof as R
import station_kit as K
from station_modelling import street_copy

F = W.FLOOR_U
PARAPET_OUT, PARAPET_THICK = 0.55, 0.22  # its outer face past the opening's edge
GLASS_U, CAP_U = (9.5, 11.05), (11.05, R.PARAPET_U)  # [PHOTO street, LIDAR]
PAIR, WIDE_POST, THIN_POST = W.BAY / 3, 0.42, 0.14  # [PHOTO street] two panels of glass between two wide posts
CROWN, FALL, SPAN, OUTER = 13.1, 0.0425, 7.0, 5.7  # [LIDAR] the entrance roof's top, how fast it falls, its width, the top's distance from the outer edge
ROOF_THICK = 0.16
SUNK = 0.4  # posts and walls reach this far under the hall's floor: the street beside it is up to 0.3 m lower in places
POSTS, POST_IN, POST_R = [-11965.0 + 7.4 * k for k in range(6)], 1.7, 0.22  # [PHOTO street] blue round posts; how many [GUESS]
FLAT = (-11980.0, -11924.0), (W.WALLS[1], 17.6), (12.5, 12.8)  # [LIDAR] the flat roof between the hall and the entrance's
END_WALL = (-11925.6, -11921.8), (W.WALLS[1] + 0.12, 19.6), 12.6  # [PHOTO street] the striped block at the north end
BACK_WALL = (-12000.5, -11971.0)  # the long wall's outside
DARK = (8.55, 13.35), (9.85, 14.07), 3  # [PHOTO street, gates] the coloured glass in the north gable: l, u, panes each way
BLUE = (9.4, 11.2), (10.75, 13.35)  # [PHOTO gates] the blue field in it
RED_U = (11.65, 12.05)  # [PHOTO gates] the red band across the gable


def parapet_path(k: int, left: float) -> V.Path2:
    """Round one opening, with the street at the walker's right, open toward the hall."""
    (a, b), right = R.OPENINGS[k], W.DECK_EDGE - PARAPET_OUT
    if abs(b - W.HALL[0]) < 0.1:
        return [(b, left), (a, left), (a, right), (b, right)]
    if abs(a - W.HALL[1]) < 0.1:
        return [(a, right), (b, right), (b, left), (a, left)]
    return [(a, right), (b, right), (b, left), (a, left), (a, right)]


def fence(st, M, name: str, path: V.Path2, up: float = 0.0) -> None:
    """[PHOTO street] a slate foot, glass blocks between slate posts and a slate cap along a path, up metres higher than round the openings."""
    out, glass, cap = PARAPET_THICK, tuple(u + up for u in GLASS_U), tuple(u + up for u in CAP_U)
    V.upright(st, f"{name}_foot", path, (F - SUNK, glass[0]), M.parapet_blue, crisp=True)
    V.rail(st, f"{name}_sill", path, (-out, 0.04), (glass[0] - 0.1, glass[0]), M.parapet_blue, crisp=True)
    V.rail(st, f"{name}_cap", path, (-out, 0.04), cap, M.parapet_blue, crisp=True)
    for side in (1, -1):
        V.upright(st, f"{name}_glass_{side}", V.beside(path, -out / 2 + side * 0.05), glass, M.blocks_out, side=side, tile=(1.2, 1.2), floor=glass[0], crisp=True)
    for j, (p, q) in enumerate(zip(path, path[1:])):
        long = V.length([p, q])
        n = 2 * max(1, round(long / PAIR))
        for i in range(n + 1):
            wide = WIDE_POST if i % 2 == 0 else THIN_POST
            d = min(max(long * i / n, wide / 2), long - wide / 2)
            V.rail(st, f"{name}_post_{j}_{i}", V.part([p, q], d - wide / 2, d + wide / 2), (-out + 0.01, 0.02), glass, M.parapet_blue, crisp=True, foot=False)


def roof_height(d: float) -> float:
    """d: metres out from the roof's highest line."""
    return CROWN - FALL * d * d


def entrance_roof(st, M) -> None:
    """[LIDAR, PHOTO street] curved in plan along its outer edge and arched in section."""
    s0, s1 = V.ROOF_OUT[0][0], V.ROOF_OUT[-1][0]
    rows = []
    for s, out in V.stretch(lambda s: V.at(V.ROOF_OUT, s), s0, s1, 1.5):
        rows.append([(s, out - SPAN + SPAN * j / 10, roof_height(OUTER - SPAN + SPAN * j / 10)) for j in range(11)])
    V.skin(st, "entrance_top", rows, M.hall_roof, up=True, crisp=True)
    V.skin(st, "entrance_under", [[(s, l, u - ROOF_THICK) for s, l, u in row] for row in rows], M.hall_roof, up=False, crisp=True)
    ring = [*rows[0], *[row[-1] for row in rows[1:-1]], *rows[-1][::-1], *[row[0] for row in rows[-2:0:-1]]]
    edge = K.pipe(st, "entrance_edge", [(st.x(s), l, u - ROOF_THICK / 2) for s, l, u in ring], 0.13, M.canopy)  # one tube all round, so that no corner shows a cut end
    edge.data.splines[0].use_cyclic_u, edge.data.bevel_resolution, edge["crisp"] = True, 3, 1
    for k, s in enumerate(POSTS):
        l = V.at(V.ROOF_OUT, s) - POST_IN
        K.cylinder(st, f"entrance_post_{k}", s, l, (F - SUNK, roof_height(OUTER - POST_IN) - ROOF_THICK), POST_R, M.parapet_blue, 40, crisp=True)
        K.pipe(st, f"entrance_beam_{k}", [(st.x(s), l + d, roof_height(OUTER - POST_IN + d) - ROOF_THICK - 0.12) for d in (1.2, 0.0, -1.5, -3.0, -4.6)], 0.11, M.red)["crisp"] = 1


def striped(st, M, name: str, s: tuple[float, float], l: tuple[float, float], top: float, n: int = 7) -> None:
    for j in range(n):
        u = (F + (top - F) * j / n if j else F - SUNK, F + (top - F) * (j + 1) / n)
        K.box(st, f"{name}_{j}", s, l, u, M.band_silver if j % 2 else M.band_grey, (2.4, 1.0), crisp=True, drop="z-" if j == n - 1 else "z- z+")  # [PHOTO 2018] silver and navy as the middle block


def gable_glass(st, M) -> None:
    """[PHOTO gates, street] gold glass with a blue field from inside, dark from outside, in white bars; the red band beside it."""
    s, ((l0, l1), (u0, u1), n) = W.HALL[1], DARK
    K.box(st, "gold_glass", (s - 0.065, s - 0.045), (l0, l1), (u0, u1), M.pane_yellow, (1.5, 1.5), crisp=True, drop="x+")
    K.box(st, "blue_glass", (s - 0.085, s - 0.066), *BLUE, M.pane_blue, crisp=True)
    K.box(st, "dark_glass", (s + 0.045, s + 0.065), (l0, l1), (u0, u1), M.dark_pane, crisp=True, drop="x-")
    K.box(st, "dark_corner", (s + 0.045, s + 0.065), (W.WALLS[1] - 1.15, W.WALLS[1] - 0.05), (F, R.height(R.LOW, W.WALLS[1]) - R.END_GLASS - 0.05), M.dark_pane, crisp=True, drop="x-")  # [PHOTO street] behind the zigzag at the corner
    for side, l in (("east", (W.WALLS[0] + 0.05, l0)), ("west", (l1, W.WALLS[1] - 0.05))):
        K.box(st, f"gable_red_{side}", (s - 0.06, s - 0.045), l, RED_U, M.red_band, crisp=True, drop="x+")
    for k in range(n + 1):
        a, b = l0 + (l1 - l0) * k / n, u0 + (u1 - u0) * k / n
        K.box(st, f"dark_bar_up_{k}", (s + 0.05, s + 0.11), (a - 0.05, a + 0.05), (u0, u1), M.hall_panel, crisp=True)
        K.box(st, f"dark_bar_flat_{k}", (s + 0.05, s + 0.10), (l0, l1), (b - 0.05, b + 0.05), M.hall_panel, crisp=True)


# What only the street sees. The simulator counts the station as tunnel and keeps daylight out of it; these parts stand in the open air.
STREET = re.compile(r"(parapet_|south_(roof|edge_\d|wall|gable|street|yard|unit|small)_|entrance_(top|under|edge|post|beam)|flat_roof|end_wall|back_wall|dark_(glass|corner|bar)|edge_(high_)?(south|north)_|eaves_|corner_|porch_)"
                    r"|(roof|gable|portal|windows|middle)_\w*_out$|gable_\w+_(gap|bar_top)$|portal_slit_\w+_edge$")


def build(st, M, L) -> None:
    left = L.wall_l + R.COVE[0] + 0.3
    for k in range(len(R.OPENINGS)):
        fence(st, M, f"parapet_{k}", parapet_path(k, left))
    entrance_roof(st, M)
    K.box(st, "flat_roof", *FLAT, M.hall_roof, (1.0, 1.0), crisp=True)
    striped(st, M, "end_wall", *END_WALL)
    striped(st, M, "back_wall", BACK_WALL, (W.WALLS[1] + 0.1, W.WALLS[1] + 0.2), F + W.V_TOP)
    gable_glass(st, M)


def in_daylight(st) -> int:
    """Give the parts the street sees their own materials, named ..._street: sim/src/models.js lights those as it lights the open air."""
    own, count = {}, 0
    for obj in st.coll.objects:
        if obj.type not in ("MESH", "CURVE") or not STREET.match(obj.name.removeprefix(f"{st.key}_")):
            continue
        assert obj.get("crisp"), f"{obj.name} is seen from the street and would be baked with the hall's lamps"
        for slot in obj.material_slots:
            if slot.material.name not in own:
                own[slot.material.name] = street_copy(slot.material)
            slot.material = own[slot.material.name]
        count += 1
    return count


def self_check() -> None:
    assert all(STREET.match(n) for n in ("parapet_0_foot", "roof_south_out", "gable_north_bar_3_out", "windows_east_south_panes_out", "portal_slit_0_out", "edge_high_south_out_3.0", "south_edge_1_True_in_4.0", "south_wall_0", "south_small_roof"))
    assert not any(STREET.match(n) for n in ("headwall_out_0", "room_out_side_1", "entrance_truss_2_low", "dark_panel_4", "gable_north_bar_3_in", "roof_south_under", "edge_0_channel_0", "south_edge", "south_ledge", "south_beam", "south_curb", "south_rail"))
    assert 11.6 < roof_height(OUTER) < 12.0 and 12.8 < roof_height(OUTER - SPAN) < 13.1  # [LIDAR]
    assert R.height(R.LOW, DARK[0][1]) - R.END_GLASS > DARK[1][1] + 0.1, "the coloured glass reaches into the roof"
    assert FLAT[0][0] < V.ROOF_OUT[0][0] < POSTS[0] and POSTS[-1] < V.ROOF_OUT[-1][0] and len(POSTS) == 6
    for k in range(3):
        path = parapet_path(k, 15.0)
        area = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(path, path[1:] + path[:1]))
        assert area > 0, "the street lies at the walker's right"
    print("san_bruno_outside: self-check passed")


if __name__ == "__main__":
    self_check()
