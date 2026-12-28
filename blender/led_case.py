"""BART's red train boards as they hang on the platforms: a black front in a case of cream metal, wider at the top than at the
foot, held close under a beam by two clamps.

Sources (North Berkeley where no other station is named):
  [PHOTO]   Commons, "North Berkeley BART station platform January 2026" at 8150 px and "... 2016 1": the front is 2.83 times as wide
            as it is high, black up to a thin cream edge; the lit window is 0.88 of its width and 0.67 of its height, set a little
            high; PLATFORM 1 or 2 in white at the reader's lower left; the end plates are cream, with a hook along the top on both
            sides; the foot is cream too; two dark clamps with bolts hold it 8 cm under the beam. The metres come from the
            ceiling's width in the same picture.
  [PHOTO]   Commons, "Platforms 1 and 2 of Daly City station north", August 2026: the same case on other steel, PLATFORM 2 at the lower left.
  [YOUTUBE] OdRCbAlknHc stills 001, 008, 018 and 026: the end plates from the side, and that both sides are lit.

The words on the front are the game's: sim/src/platformSigns.js puts them over the faces named M.led, and leans them with the case.
Everything here is "crisp": it stays out of the baked light. The sizes are checked without Blender: python3 blender/led_case.py
"""
from __future__ import annotations

WIDE, HIGH = 1.68, 0.594  # [PHOTO]
HANG = 0.10  # [PHOTO] from the case to the beam at North Berkeley; Daly City's hang a little lower
# [PHOTO] one half of the end plate from the top down: (out from the middle, down from the top)
SIDE = ((0.165, 0.0), (0.165, 0.030), (0.152, 0.062), (0.145, 0.095), (0.100, HIGH))
WINDOW_WIDE, WINDOW_DOWN = 1.36, (0.115, 0.515)  # [PHOTO] the lit part
# platformSigns.js makes a lit face this much larger to each side and to the top (GROW_M), for the smaller faces of older boards
GROW = 0.05
PLATE, RIM = 0.012, 0.005  # the end plates' thickness, and how far they stand out round the body
FACE_OUT = 0.003  # the lit face before the front
CLAMP_AT = 0.27  # [PHOTO] from the middle, as a part of the width
WORDS_CAP, WORDS_DOWN, WORDS_IN = 0.040, 0.570, 0.080  # [PHOTO] PLATFORM 1: a capital, the baseline from the top, in from the end
WORDS_LONG = 8.7  # [PHOTO] Daly City, August 2026: the line's length in capitals
WORDS_FONT = "Arimo-w550.ttf"  # [PHOTO] small plain capitals


def out_at(down: float) -> float:
    """How far the front stands out from the middle, this far below the top."""
    for (a, u), (b, v) in zip(SIDE, SIDE[1:]):
        if u <= down <= v and v > u:
            return a + (b - a) * (down - u) / (v - u)
    raise ValueError(down)


def materials(M) -> None:
    import station_kit as K
    if hasattr(M, "led_case"):
        return
    M.led_case = K.material("led_case", (0.60, 0.575, 0.50), 0.45, emit=0.32)  # [PHOTO] cream enamel. It lights itself a little, as nothing here is baked
    M.led_foot = K.material("led_foot", (0.60, 0.575, 0.50), 0.45, emit=0.20)  # its underside is in shade
    M.led_front = K.material("led_front", (0.010, 0.010, 0.012), 0.16)  # [PHOTO] black acrylic
    M.led_words = K.material("led_words", (0.85, 0.85, 0.83), 0.5, emit=0.25)
    M.led_clamp = K.material("led_clamp", (0.030, 0.030, 0.032), 0.5, 0.3)


def _shell(st, name: str, l: tuple[float, float], s: float, top: float, grow: float, mats: tuple, ends: bool) -> None:
    """The case's outline drawn out from l[0] to l[1]: mats are its front's, its top's and its foot's."""
    import bmesh
    import station_kit as K
    half = [(o + grow, d if 0 < d < HIGH else d + (grow if d else -grow)) for o, d in SIDE]
    ring = [(o, top - d) for o, d in half] + [(-o, top - d) for o, d in reversed(half)]
    bm = bmesh.new()
    rows = [[bm.verts.new((st.x(s + o), at, u)) for o, u in ring] for at in l]
    n = len(ring)
    for k in range(n):
        f = bm.faces.new((rows[0][k], rows[0][(k + 1) % n], rows[1][(k + 1) % n], rows[1][k]))
        f.material_index = {len(half) - 1: 2, n - 1: 1}.get(k, 0)
    if ends:
        for row in rows:
            bm.faces.new(row)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    K.uv_box(bm)
    K.mesh_object(st, name, bm, list(mats), True)


def _faces(st, M, name: str, s: float, l: float, top: float) -> None:
    """The two lit faces, flat on the leaning fronts. Smaller than the window by what the game adds."""
    import bmesh
    import station_kit as K
    half, u0, u1 = WINDOW_WIDE / 2 - GROW, WINDOW_DOWN[1], WINDOW_DOWN[0] + GROW
    bm = bmesh.new()
    for f in (-1, 1):
        at = lambda y, down: bm.verts.new((st.x(s + f * (out_at(down) + FACE_OUT)), y, top - down))  # noqa: B023, E731
        q = [at(l - half, u0), at(l + half, u0), at(l + half, u1), at(l - half, u1)]
        bm.faces.new(q if f > 0 else q[::-1])
    K.uv_box(bm)
    K.mesh_object(st, name, bm, [M.led], True)


def board(st, M, name: str, s: float, l: float, under: float, platform: int | None = None, hang: float = HANG) -> None:
    """One board across the platform with its middle at (s, l), clamped to what is overhead at the height `under`.
    platform: the number both sides name at their foot. hang: from there down to the case. Needs M.led."""
    import sign_lettering as T
    import station_kit as K
    materials(M)
    assert hang >= HANG - 0.02, "the clamps need their room"
    top, a, b = under - hang, l - WIDE / 2, l + WIDE / 2
    _shell(st, f"{name}_case", (a + PLATE, b - PLATE), s, top, 0.0, (M.led_front, M.led_case, M.led_foot), False)
    for k, ends in enumerate(((a, a + PLATE), (b - PLATE, b))):
        _shell(st, f"{name}_end_{k}", ends, s, top, RIM, (M.led_case, M.led_case, M.led_foot), True)
    for f in (-1, 1):  # [PHOTO] the thin cream edge over the black
        K.box(st, f"{name}_edge_{f}", tuple(sorted((s + f * (SIDE[0][0] - 0.02), s + f * (SIDE[0][0] + RIM)))), (a + PLATE, b - PLATE), (top + 0.0005, top + RIM), M.led_case, crisp=True)
        if platform is not None:
            long = WORDS_LONG * WORDS_CAP
            T.line(st, f"{name}_platform_{f}", f"PLATFORM {platform}", WORDS_CAP, (s + f * (out_at(WORDS_DOWN - WORDS_CAP) + 0.002), l + f * (WORDS_IN + long - WIDE / 2 - long / 2), top - WORDS_DOWN),
                   f, M.led_words, font=T.FONTS / WORDS_FONT, long=long, across=True)
    _faces(st, M, f"{name}_face", s, l, top)
    for k, w in enumerate((-CLAMP_AT * WIDE, CLAMP_AT * WIDE)):  # [PHOTO] a plate against the beam, a neck, a pad on the case, two bolts
        at = l + w
        for part, ds, dl, u in (("plate", 0.045, 0.115, (under - 0.014, under)), ("block", 0.040, 0.050, (under - 0.045, under - 0.014)), ("pad", 0.050, 0.055, (top + RIM, top + 0.022))):
            K.box(st, f"{name}_clamp_{k}_{part}", (s - ds, s + ds), (at - dl, at + dl), u, M.led_clamp, crisp=True)
        K.cylinder(st, f"{name}_clamp_{k}_neck", s, at, (top + 0.022, under - 0.045), 0.020, M.led_clamp, 12, crisp=True)
        for j, dl in enumerate((-0.09, 0.09)):
            K.cylinder(st, f"{name}_clamp_{k}_bolt_{j}", s, at + dl, (under - 0.034, under - 0.014), 0.011, M.led_clamp, 8, caps=True, crisp=True)


def check() -> None:
    lit = WINDOW_DOWN[1] - WINDOW_DOWN[0]
    assert abs(WINDOW_WIDE / lit - 136 / 40) < 0.01, "the window has the shape of platformSignText.js SIGN, or the words stand to one side"
    assert WINDOW_DOWN[0] >= SIDE[3][1] and 2 * (out_at(WINDOW_DOWN[0]) + FACE_OUT) < 0.30, "flat front, and both faces near enough to count as one sign (JOIN_GAP_M)"
    assert WORDS_DOWN - WORDS_CAP > WINDOW_DOWN[1] and WORDS_DOWN < HIGH
    assert HANG > 0.045 + 0.022 + 0.01


if __name__ == "__main__":
    check()
    print("led_case: sizes fit")
