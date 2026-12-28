"""The steel-sided escalator of BART's older stations, for every builder that shows one up close.

station_fittings.escalator is the plain one: balustrades 0.25 m wide with nothing at their ends. This one has what a person at the
foot sees: balustrades at their real width with a steel deck and its studs, round steel shells at the ends with the handrail going
down their front, the low boxes under them, the grooved plate in the floor and the yellow line in front of the steps. A builder
changes over by calling steel_escalator at its next full bake: the shapes differ, so light baked on the old one does not fit.

Sizes:
  [PHOTO] "Platforms of Glen Park station in 2026" by Evan0512, Wikimedia Commons, CC BY-SA 4.0: on the line of the boxes' fronts one
          balustrade is 0.37 of the clear width between them, so with a 40 inch step the whole is 1.75 m wide. Within 3 cm.
  [MAKER] KONE TransitMaster 210/220, configurations and dimensions: for a 1000 mm step the handrails' middles are 1262 mm apart and
          the whole is 1602 mm wide; TransitMaster 140: 1694 mm. https://www.kone.us (tcm25-78293), https://www.kone.vn (tcm150-19064)
Heights are over the line of the steps' noses, distances `fwd` run from the foot away from the climb. Run this file for its check."""
from __future__ import annotations

import math
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))

SIDE = 0.36        # [PHOTO] one balustrade, from its outer face to the steps
DECK_W = 0.19      # [PHOTO] the steel deck outside the handrail, 2.6 times as wide as the rail
RAIL_AT = 0.232    # [PHOTO] the handrail's middle from the outer face; 1.256 m between the two [MAKER 1.262]
RAIL_R = 0.042     # [PHOTO] half the handrail's width
PANEL = (0.262, 0.285)  # [PHOTO] the black panel just inside the handrail
DECK_U = 0.94      # the deck's top; the handrail stands 5 cm over it
DECK_THICK = 0.05
SKIRT_U = 0.10     # [PHOTO] the dark ledge between panel and steps, with a bright edge; +- 4 cm
SHELL_R, SHELL_U = 0.34, 0.60   # [PHOTO] the round front: its radius and its middle's height, +- 5 cm
SHELL_BACK = 0.35  # how far the shell reaches back over the first steps, +- 10 cm
BOX_U = 0.25       # [PHOTO] the low box under a shell
BOX_FRONT = (0.34, 0.28)  # its front leans back: at the floor and at the top
COMB = -0.45       # [PHOTO] the yellow line, 0.75 m behind the boxes' front, +- 15 cm
PLATE_OUT = 1.03   # [PHOTO] the plate's front edge, 0.7 m before the boxes
TEX = Path(__file__).resolve().parents[1] / "data" / "stations" / "glen_park" / "tex_proc"  # the ribs and grooves, drawn by proc_glen_park.py
STUD_R, STUD_H = 0.035, 0.03    # [PHOTO] the round studs that keep people from sliding down the deck
STUDS_FOOT, STUD_EVERY = (0.5, 0.9), 2.45  # [PHOTO] two over the level steps, then one every 2.8 m of slope, +- 0.4 m


def shell_front() -> list[tuple[float, float]]:
    """(fwd, height) down the round front of a shell, from the deck to just over the box."""
    turns = (math.radians(d) for d in range(90, -76, -5))
    return [(SHELL_R * math.cos(t), SHELL_U + SHELL_R * math.sin(t)) for t in turns]


def rail_front() -> list[tuple[float, float]]:
    """(fwd, height) of the handrail's middle round the same front and into the top of the box."""
    r = SHELL_R + 0.015
    turns = (math.radians(d) for d in range(90, -41, -10))
    return [*((r * math.cos(t), SHELL_U + r * math.sin(t)) for t in turns), (BOX_FRONT[1] - 0.02, BOX_U - 0.02)]


def stud_places(run: float) -> list[float]:
    """Distances from the foot up the climb where a stud sits on the deck."""
    last = STUDS_FOOT[-1]
    return [*STUDS_FOOT, *(last + k * STUD_EVERY for k in range(1, int((run - 0.5 - last) / STUD_EVERY) + 1))]


def look(side, bright, box, panel, steps="step") -> SimpleNamespace:
    """The finishes of one escalator. side: the sheets outside; bright: the deck and the shells; box: the low boxes at the foot; panel: what
    stands between handrail and steps; steps: which set of drawn pictures, the dark "step" or the bare "steel_step". The rest is the same everywhere [PHOTO]: near black and grey on the screen, where the film look would
    turn a plain dark grey navy, so the paint is warm (data/stations/climbs_1215/grade_paint.py)."""
    import bpy
    import station_kit as K
    own = lambda name, *how, **more: bpy.data.materials.get(K.PREFIX + name) or K.material(name, *how, **more)  # once for all escalators
    return SimpleNamespace(side=side, bright=bright, box=box, panel=panel,
                           riser=own("escalator_riser", (0.13, 0.085, 0.05), 0.55, tex=TEX / f"{steps}_riser.jpg"),
                           tread=own("escalator_tread", (0.13, 0.085, 0.05), 0.55, tex=TEX / f"{steps}_tread.jpg"),
                           nose=own("escalator_nose", (0.20, 0.15, 0.105), 0.5),  # the edge of each step, worn a little brighter
                           plate=own("escalator_grating", (0.30, 0.27, 0.234), 0.5, tex=TEX / f"{steps}_plate.jpg"),
                           rail=own("escalator_handrail", (0.10, 0.065, 0.04), 0.45),  # black rubber
                           yellow=own("escalator_yellow", (0.75, 0.48, 0.05), 0.6))


def steel_escalator(st, look: SimpleNamespace, name: str, foot: float, d: int, l: tuple[float, float], top_u: float, u0: float) -> float:
    """An escalator from s foot climbing toward d to top_u, l[0] to l[1] over everything, in the finishes of look(). The space under it
    stays open. Returns the s of the top."""
    import station_fittings as S
    run = S.ESC_LANDING + (top_u - u0) / S.ESC_SLOPE
    way = SimpleNamespace(st=st, look=look, name=name, foot=foot, d=d, l=l, u0=u0, run=run, line=S._incline(foot, d, u0, S.ESC_SLOPE, S.ESC_LANDING),
                          xs=(0.0, S.ESC_LANDING, (run + S.ESC_LANDING) / 2, run))
    _steps(way)
    for tag, outer, inward in (("l0", l[0], 1), ("l1", l[1], -1)):
        across = lambda a, b, o=outer, w=inward: tuple(sorted((o + w * a, o + w * b)))
        _balustrade(way, tag, across)
        _end(way, tag, across)
    return foot + d * run


def _steps(way: SimpleNamespace) -> None:
    """Steps and the plate: between the sides, level at first, then climbing."""
    import station_fittings as S
    import station_kit as K
    st, look, line, across = way.st, way.look, way.line, (way.l[0] + SIDE, way.l[1] - SIDE)
    along = lambda x0, x1: tuple(sorted((way.foot + way.d * x0, way.foot + way.d * x1)))
    rise = S.ESC_STEP * S.ESC_SLOPE
    for k in range(int((way.run - S.ESC_LANDING) / S.ESC_STEP)):
        x, u = S.ESC_LANDING + k * S.ESC_STEP, line(S.ESC_LANDING + k * S.ESC_STEP)
        K.box(st, f"{way.name}_riser_{k}", along(x, x + S.ESC_STEP), across, (u - 0.1, u + rise - 0.008), look.riser, drop="z- z+")
        K.box(st, f"{way.name}_tread_{k}", along(x, x + S.ESC_STEP), across, (u + rise - 0.008, u + rise), look.tread, drop="z-")
        K.box(st, f"{way.name}_nose_{k}", along(x - 0.004, x + 0.02), across, (u + rise - 0.012, u + rise + 0.004), look.nose, drop="z-")
    K.box(st, f"{way.name}_level_steps", along(-COMB, S.ESC_LANDING), across, (way.u0, way.u0 + 0.014), look.tread, drop="z-")
    K.box(st, f"{way.name}_step_line", along(S.ESC_LANDING - 0.02, S.ESC_LANDING), across, (way.u0 + 0.014, way.u0 + 0.017), look.yellow, drop="z-")
    K.box(st, f"{way.name}_comb_line", along(-COMB - 0.035, -COMB), across, (way.u0, way.u0 + 0.018), look.yellow, drop="z-")
    K.box(st, f"{way.name}_plate", along(-PLATE_OUT, -COMB - 0.035), (way.l[0] - 0.08, way.l[1] + 0.08), (way.u0, way.u0 + 0.016), look.plate, drop="z-")


def _balustrade(way: SimpleNamespace, tag: str, across) -> None:
    """One side: the closed lower part, the outer wall with the deck on it, the panel inside the handrail, the ledge beside the steps."""
    import station_fittings as S
    import station_kit as K
    look = way.look
    for part, lo, hi, l, mat in (("truss", -0.75, SKIRT_U, across(0.0, SIDE), look.side), ("wall", SKIRT_U, DECK_U - DECK_THICK, across(0.0, PANEL[0]), look.side),
                                 ("deck", DECK_U - DECK_THICK, DECK_U, across(-0.006, DECK_W), look.bright), ("rail_bed", DECK_U - DECK_THICK, DECK_U - 0.01, across(DECK_W, PANEL[1]), look.panel),
                                 ("panel", SKIRT_U, DECK_U - DECK_THICK, across(*PANEL), look.panel), ("ledge_edge", SKIRT_U, SKIRT_U + 0.02, across(SIDE - 0.02, SIDE + 0.002), look.bright)):
        S._band(way.st, f"{way.name}_{part}_{tag}", way.foot, way.d, way.line, way.xs, lo, hi, l, mat, floor=way.u0 - 0.01)
    middle = sum(across(0.0, DECK_W)) / 2
    for k, x in enumerate(stud_places(way.run)):
        u = way.line(x) + DECK_U
        K.cylinder(way.st, f"{way.name}_stud_{tag}_{k}", way.foot + way.d * x, middle, (u - 0.02, u + STUD_H), STUD_R, look.bright, 10, caps=True)


def _end(way: SimpleNamespace, tag: str, across) -> None:
    """The round shell over its box, and the handrail from the top of the climb down into the box."""
    import station_kit as K
    st, look, u0 = way.st, way.look, way.u0
    place = lambda points: [(way.foot - way.d * fwd, u0 + u) for fwd, u in points]
    front = shell_front()
    shell = [(-SHELL_BACK, DECK_U + 0.004), (0.0, DECK_U + 0.004), *front[1:], (front[-1][0], BOX_U - 0.01), (-SHELL_BACK, BOX_U - 0.01)]
    K.bevelled(K.cross_prism(st, f"{way.name}_shell_{tag}", place(shell), across(-0.01, SIDE + 0.004), look.bright, tile=(1.5, 1.5)), 0.012)
    box = [(-SHELL_BACK, 0.0), (BOX_FRONT[0], 0.0), (BOX_FRONT[1], BOX_U), (-SHELL_BACK, BOX_U)]
    K.cross_prism(st, f"{way.name}_box_{tag}", place(box), across(-0.014, SIDE + 0.008), look.box)
    middle = sum(across(RAIL_AT, RAIL_AT)) / 2
    level = [(way.foot + way.d * x, way.line(x) + DECK_U + 0.015) for x in (way.run, way.xs[1])]
    K.pipe(st, f"{way.name}_handrail_{tag}", [(st.x(s), middle, u) for s, u in [*level, *place(rail_front())]], RAIL_R, look.rail)
    s, _ = place([(BOX_FRONT[1] - 0.03, 0.0)])[0]
    K.cylinder(st, f"{way.name}_rail_inlet_{tag}", s, middle, (u0 + BOX_U - 0.06, u0 + BOX_U + 0.03), 0.062, look.rail, 14, caps=True)


def check() -> None:
    """The sizes fit each other, the photo and the maker's sheet."""
    whole = 1.016 + 2 * SIDE
    assert 1.602 <= whole <= 1.77 and abs(whole - 2 * RAIL_AT - 1.262) < 0.03, "as wide as a real one"
    assert DECK_W <= RAIL_AT - RAIL_R + 0.005 and RAIL_AT + RAIL_R <= PANEL[1] < SIDE, "deck, handrail, panel and ledge side by side"
    front, rail = shell_front(), rail_front()
    assert abs(front[0][1] - DECK_U) < 1e-9 and front[-1][1] >= BOX_U, "the shell runs from the deck to the box"
    assert abs(rail[0][1] - (DECK_U + 0.015)) < 1e-9 and rail[-1][1] < BOX_U, "the handrail meets its level run and ends inside the box"
    assert all(math.hypot(x, u - SHELL_U) >= SHELL_R - 1e-9 for x, u in rail[:-1]), "the handrail lies outside the shell"
    assert -COMB < 1.6 and PLATE_OUT > BOX_FRONT[0] > BOX_FRONT[1] > 0, "plate, boxes and yellow line in their order"
    studs = stud_places(17.0)
    assert studs == sorted(studs) and studs[-1] < 17.0 and len(studs) == 8, studs
    print(f"station_escalator: checks passed; {whole:.2f} m over all, handrails {whole - 2 * RAIL_AT:.3f} m apart")


if __name__ == "__main__":
    check()
