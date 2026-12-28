"""The ceiling over North Berkeley's island and what is fixed to it (build_station_north_berkeley.py).

Sources:
  [PHOTO]   Commons, "North Berkeley BART station platform January 2026" at 8150 px, "... 2016 1" and "2016 2": between the edge
            beams stand fifteen pressed panels on each side of a beam, in sheets of three with a dark joint, their ridges shaped like
            leaves; a plain band runs over them and a smooth foot with two joints under them. The soffit between two beams is laid in
            square tan metal tiles, fifteen across. In some bays four lamps with long lenses stand beside the beam, with two square
            loudspeaker plates and a grille; in others a lamp hangs on two round rods from small domes.

Everything is built bay by bay. Each part carries the "strip" attribute on its corners: metres along it, metres across it when laid
out flat, and its number. north_berkeley_ceiling_bake.py lays the light picture out with it, so light runs smoothly over a whole
beam (before, every pressed panel had a scrap of the picture to itself, and the scraps' edges showed as smears).
"""
from __future__ import annotations

from types import SimpleNamespace

import station_kit as K

PANELS_ACROSS, SOFFIT_BAY = 15, 8  # [PHOTO] panels, and tiles, from edge beam to edge beam; tiles from beam to beam
PANEL_ROWS = ((0.0, 0.0), (0.22, 0.74), (0.5, 1.0), (0.78, 0.74), (1.0, 0.0))  # up a panel: where, and what part of the full hollow
RIDGE = 0.06  # one side of a ridge, as a part of a panel's width
BAND_HIGH, BAND_OUT = 0.055, 0.012  # [PHOTO] the plain band over the panels
CHAMFER = 0.008
LAMP_IN = 0.36  # [PHOTO] the lens lamps' middle from the beam's
STRIP = "strip"


class Sheet:
    """One object's mesh, made of strips: grids of points that lie flat side by side in the light picture."""

    def __init__(self, x: float, strip: int):
        import bmesh
        self.bm, self.x, self.strip, self.down = bmesh.new(), x, strip, 0.0
        self.uv = self.bm.loops.layers.uv.new("UVMap")
        self.flat = self.bm.loops.layers.float_vector.new(STRIP)

    def grid(self, rows: list, toward: tuple[float, float, float], mat: int, smooth: bool) -> None:
        """rows of (place, uv, metres along, metres across), all as long; toward: the side the faces look to."""
        from mathutils import Vector
        verts = [[self.bm.verts.new((p[0] - self.x, p[1], p[2])) for p, *_ in row] for row in rows]
        for r in range(len(rows) - 1):
            for c in range(len(rows[0]) - 1):
                at = [(r, c), (r, c + 1), (r + 1, c + 1), (r + 1, c)]
                f = self.bm.faces.new([verts[i][j] for i, j in at])
                f.normal_update()
                if f.normal.dot(Vector(toward)) < 0:
                    f.normal_flip()
                f.smooth, f.material_index = smooth, mat
                where = {verts[i][j]: rows[i][j] for i, j in at}
                for loop in f.loops:
                    _, uv, along, across = where[loop.vert]
                    loop[self.uv].uv = uv
                    loop[self.flat] = (along, across, float(self.strip))

    def object(self, st, name: str, mats: list):
        obj = K.mesh_object(st, name, self.bm, mats)
        obj.location.x = self.x
        return obj


def _bar(sheet: Sheet, start: tuple, along: tuple, out: tuple, span: tuple[float, float], profile: list[tuple[float, float]], joints: float) -> None:
    """A long smooth part: its profile (out, u) carried from span[0] to span[1] along. joints: metres between its dark joints."""
    x, l = start
    mid = (sum(p[0] for p in profile) / len(profile), sum(p[1] for p in profile) / len(profile))
    for (a, u), (b, v) in zip(profile, profile[1:]):
        long = ((a - b) ** 2 + (u - v) ** 2) ** 0.5
        nx, nu = (v - u), -(b - a)  # square to this side, then turned away from the profile's middle
        if nx * ((a + b) / 2 - mid[0]) + nu * ((u + v) / 2 - mid[1]) < 0:
            nx, nu = -nx, -nu
        row = lambda o, h, down: [((x + along[0] * t + out[0] * o, l + along[1] * t + out[1] * o, h), (t / joints, down), t, down) for t in span]  # noqa: B023, E731
        sheet.grid([row(a, u, sheet.down), row(b, v, sheet.down + long)], (out[0] * nx, out[1] * nx, nu), 1, False)
        sheet.down += long


def _panels(sheet: Sheet, start: tuple, along: tuple, out: tuple, span: tuple[float, float], u: tuple[float, float], count: int, deep: float, upward: bool) -> None:
    """A row of `count` pressed panels: each is hollow, deepest at mid height, and between two hollows stands a ridge."""
    x, l = start
    wide, high = (span[1] - span[0]) / count, u[1] - u[0]
    columns = [(j + c, 0.0 if c in (0.0, 1.0) else 1.0) for j in range(count) for c in ((0.0, RIDGE, 1 - RIDGE) + ((1.0,) if j == count - 1 else ()))]
    rows = []
    for v, hollow in PANEL_ROWS:
        across = sheet.down + (v if upward else 1 - v) * high
        rows.append([((x + along[0] * (span[0] + c * wide) - out[0] * hollow * h * deep, l + along[1] * (span[0] + c * wide) - out[1] * hollow * h * deep, u[0] + v * high),
                      (c / 3, v), span[0] + c * wide, across) for c, h in columns])
    sheet.grid(rows, (*out, 0.0), 0, True)
    sheet.down += high


def _band(top: float, back: float = 0.0) -> list[tuple[float, float]]:
    return [(back + BAND_OUT, top), (back + BAND_OUT, top - BAND_HIGH), (back, top - BAND_HIGH - 0.004)]


def coffer(st, M, C: SimpleNamespace) -> None:
    """The beams, the edge beams and the soffit. C: a, b (the ceiling's ends along the line), beams (their middles), l0, l1 (inside
    the edge beams), top (the soffit), under (the beams' foot), foot (how high that foot is), thick and wide (the beam and its foot), deep
    (a panel's hollow)."""
    lip, half, step = C.under + C.foot, C.thick / 2, (C.wide - C.thick) / 2
    mats, across = [M.louvre, M.beam_foot], C.l1 - C.l0
    panel_u = (lip, C.top - BAND_HIGH)
    n = 0
    for k, s in enumerate(C.beams):
        x = st.x(s)
        sheet = Sheet(x, n)
        for d in (-1, 1):
            face, out, span = (x + d * half, C.l0), (d, 0.0), (0.0, across)
            if d < 0:  # laid out from the soffit down one side, round the foot and up the other
                _bar(sheet, face, (0.0, 1.0), out, span, _band(C.top), across / 3)
                _panels(sheet, face, (0.0, 1.0), out, span, panel_u, PANELS_ACROSS, C.deep, False)
                w, c = C.wide / 2, CHAMFER
                ring = [(-half, lip), (-w + c, lip), (-w, lip - c), (-w, C.under + c), (-w + c, C.under), (w - c, C.under), (w, C.under + c), (w, lip - c), (w - c, lip), (half, lip)]
                _bar(sheet, (x, C.l0), (0.0, 1.0), (1.0, 0.0), (step, across - step), ring, across / 3)
            else:
                _panels(sheet, face, (0.0, 1.0), out, span, panel_u, PANELS_ACROSS, C.deep, True)
                _bar(sheet, face, (0.0, 1.0), out, span, _band(C.top)[::-1], across / 3)
        sheet.object(st, f"beam_{k:02d}", mats)
        n += 1
    ends = [C.a - half, *C.beams, C.b + half]
    for k, (s, e) in enumerate(zip(ends, ends[1:])):
        s0, s1 = s + half, e - half  # between the beams' faces
        count = max(1, round((s1 - s0) / (across / PANELS_ACROSS)))
        for side, l, d in (("r", C.l0, 1), ("l", C.l1, -1)):  # d: toward the coffer
            sheet, start, out = Sheet(st.x(s0), n), (st.x(s0), l), (0.0, d)
            _bar(sheet, start, (1.0, 0.0), out, (0.0, s1 - s0), _band(C.top), s1 - s0)
            _panels(sheet, start, (1.0, 0.0), out, (0.0, s1 - s0), panel_u, count, C.deep, False)
            under, c = C.under - 0.004, CHAMFER  # 4 mm lower than the beams' feet that run into it, or the two would share a plane
            ring = [(0.0, lip), (step - c, lip), (step, lip - c), (step, under + c), (step - c, under), (-C.thick + c, under), (-C.thick, under + c), (-C.thick, lip)]
            _bar(sheet, start, (1.0, 0.0), out, (max(s, C.a) - s0, min(e, C.b) - s0), ring, (e - s) / 2)
            sheet.object(st, f"edge_{side}_{k:02d}", mats)
            n += 1
        sheet = Sheet(st.x(s0), n)
        tiles = max(1, round(SOFFIT_BAY * (s1 - s0) / (C.beams[1] - C.beams[0] - C.thick)))
        rows = [[((st.x(s0) + t * (s1 - s0), C.l0 + w * across, C.top), (w * PANELS_ACROSS / 4, t * tiles / 4), w * across, t * (s1 - s0)) for w in (0.0, 0.25, 0.5, 0.75, 1.0)] for t in (0.0, 1.0)]
        sheet.grid(rows, (0.0, 0.0, -1.0), 0, False)
        sheet.object(st, f"soffit_{k:02d}", [M.ceiling])
        n += 1


def _extrude(st, name: str, s: float, l: tuple[float, float], profile: list[tuple[float, float]], mat, caps: bool = True) -> None:
    """A closed profile of (along the track from s, u) carried across the platform."""
    import bmesh
    bm = bmesh.new()
    rows = [[bm.verts.new((st.x(s + o), at, u)) for o, u in profile] for at in l]
    n = len(profile)
    for k in range(n):
        bm.faces.new((rows[0][k], rows[0][(k + 1) % n], rows[1][(k + 1) % n], rows[1][k]))
    if caps:
        for row in rows:
            bm.faces.new(row)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    K.uv_box(bm)
    K.mesh_object(st, name, bm, [mat], True)


def lens_lamps(st, M, tag: str, s: float, l: tuple[float, float], top: float) -> None:
    """[PHOTO] four lamps end to end beside a beam at s: a white tray with end caps, and a long lens under it."""
    s, wide = s + LAMP_IN, (l[1] - l[0]) / 4
    for j in range(4):
        a, b = l[0] + j * wide + 0.03, l[0] + (j + 1) * wide - 0.03
        _extrude(st, f"tubes_{tag}_{j}_tray", s, (a, b), [(-0.085, top), (-0.085, top - 0.022), (0.085, top - 0.022), (0.085, top)], M.fixture)
        _extrude(st, f"tubes_{tag}_{j}", s, (a + 0.022, b - 0.022), [(-0.062, top - 0.022), (-0.055, top - 0.052), (-0.034, top - 0.070), (0.034, top - 0.070), (0.055, top - 0.052), (0.062, top - 0.022)], M.lamp, caps=False)
        for k, e in enumerate(((a, a + 0.022), (b - 0.022, b))):
            _extrude(st, f"tubes_{tag}_{j}_cap_{k}", s, e, [(-0.072, top - 0.022), (-0.064, top - 0.058), (-0.038, top - 0.077), (0.038, top - 0.077), (0.064, top - 0.058), (0.072, top - 0.022)], M.fixture)


def plates(st, M, tag: str, s: float, mid: float, top: float) -> None:
    """[PHOTO] two square loudspeakers and a grille in the soffit of a bay with lens lamps."""
    for name, l, half, slots in (("speaker_0", mid - 1.45, 0.15, 7), ("speaker_1", mid + 1.45, 0.15, 7), ("grille", mid, 0.20, 9)):
        K.box(st, f"{name}_{tag}", (s - half, s + half), (l - half, l + half), (top - 0.012, top), M.fixture, crisp=True, drop="z+")
        inner = half - 0.03
        for j in range(slots):
            m = s - inner + 2 * inner * (j + 0.5) / slots
            K.box(st, f"{name}_{tag}_slot_{j}", (m - 0.35 * inner / slots, m + 0.35 * inner / slots), (l - inner, l + inner), (top - 0.0145, top - 0.012), M.trim, crisp=True, drop="z+")


def pendant(st, M, tag: str, s: float, mid: float, under: float, top: float) -> None:
    """[PHOTO] a lamp 1.2 m long across the platform: a metal channel, a lens under it, end caps, and two round rods up to small domes."""
    half = 0.62
    _extrude(st, f"pendant_{tag}", s, (mid - half, mid + half), [(-0.075, under + 0.035), (-0.075, under + 0.085), (-0.045, under + 0.115), (0.045, under + 0.115), (0.075, under + 0.085), (0.075, under + 0.035)], M.fixture)
    _extrude(st, f"pendant_{tag}_light", s, (mid - half + 0.02, mid + half - 0.02), [(-0.070, under + 0.035), (-0.064, under + 0.005), (-0.042, under - 0.015), (0.042, under - 0.015), (0.064, under + 0.005), (0.070, under + 0.035)], M.tube, caps=False)
    for k, e in enumerate(((mid - half - 0.004, mid - half + 0.02), (mid + half - 0.02, mid + half + 0.004))):
        _extrude(st, f"pendant_{tag}_cap_{k}", s, e, [(-0.080, under + 0.088), (-0.080, under + 0.003), (-0.048, under - 0.021), (0.048, under - 0.021), (0.080, under + 0.003), (0.080, under + 0.088), (0.047, under + 0.119), (-0.047, under + 0.119)], M.fixture)
    for k, l in enumerate((mid - 0.42, mid + 0.42)):
        K.cylinder(st, f"pendant_{tag}_rod_{k}", s, l, (under + 0.12, top - 0.02), 0.009, M.fixture, 10, crisp=True)
        for part, u, r in (("nut", (under + 0.115, under + 0.150), 0.019), ("collar", (top - 0.052, top - 0.030), 0.018), ("dome", (top - 0.030, top - 0.014), 0.040), ("plate", (top - 0.014, top), 0.060)):
            K.cylinder(st, f"pendant_{tag}_{part}_{k}", s, l, u, r, M.fixture, 16, caps=True, crisp=True)
