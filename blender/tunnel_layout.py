"""Where each kit goes along the line, and building it there.

load_sections reads the section types in assets/sf/sections.json (measured from the film)
and cuts out the station boxes; section_lights and light_segments place the fixtures and
phase the lining texture so each baked pool of light sits on its fixture and pick a lining
variant for each; build_piece lays one kit along a stretch (lining, services, lights, ring joints,
hangers, wall cabinets, the double box's centre wall, the bulkhead, signals, switch machines,
decals, and in the Peninsula boxes the cross passage doors with the arrows to them), each section tinted with the film's colour cast there (tunnel_common.FILM_TINT, film_colour); portal
closes a change of section size, and build_all joins everything into 250 m chunks.

Imported by build_tunnels.py. Reads assets/sf/sections.json.
"""
import functools
import json
import math
from typing import Callable

import bmesh
import bpy
import numpy as np
from mathutils import Matrix

from tunnel_common import (
    BORE_R, BOX_LEFT, BOX_RIGHT, BOX_TOP, CHUNK_M, FILM_TINT, FLOOR, KIT_TINT, LAMPS_PER_TILE, film_colour, type_fit, LIGHT_PHASE,
    RING, RINGS_FROM_HEADWALL, RINGS_TO_HEADWALL, SECTIONS, STATION_BOX_M, TILE, TILE_RINGS, VARIANTS, Track, WALK_EDGE, WALK_TOP,
    OTHER_TRACK, PIER_LEFT, PIER_RIGHT, arg, log, other_track_left,
)
from tunnel_clearance import CAR_HALF, CLEAR_M, walk_setback
from tunnel_decals import decals
from tunnel_geometry import (
    HAUNCH_ACROSS_M, HAUNCH_DOWN_M, Kit, bore_arc, circle_point, curve_object, discard, grid_positions, link, mesh_co,
    placed, polygon, realized, segment_u, service_profiles, sweep,
)
from tunnel_materials import HEADWALL_TILE_M, tinted
from tunnel_parts import BULKHEAD_S, RAIL_LEFT, RAIL_UP


# ------------------------------------------------------------ sections

KIT_OF_TYPE = {"bored_ring": "steel", "bored_smooth": "concrete", "box": "box", "portal_transition": "box",
               "crossover": "wide", "open_cut": None, "station_platform": None, "at_grade": None}
# open_cut and at_grade are the above-ground model's (assets/sf/above_ground.glb, from lidar); the
# portal_transition boxes that lead out to them are built here as box, open at the daylight end.
KIT_WORDS = (("box", ("box", "cut_and_cover", "cut-and-cover", "cut and cover", "rect", "portal")),
             ("concrete", ("concrete", "rock", "smooth", "horseshoe", "mined")),
             ("steel", ("steel", "ring", "bore", "tube", "circular")))
SIZE = {"steel": 0, "concrete": 0, "box": 1, "wide": 2}  # which section's opening fits inside which


def kit_for(text: str, notes: str = "") -> str | None:
    """The kit for a sections.json type; a box the notes call a double box gets the wide kit."""
    text, notes = text.lower(), notes.lower()
    if text in KIT_OF_TYPE:
        kit = KIT_OF_TYPE[text]
        return "wide" if kit == "box" and "double box" in notes else kit
    if any(w in text for w in ("station", "platform", "grade", "aerial", "yard", "none")):
        return None
    return next((kit for kit, words in KIT_WORDS if any(w in text for w in words)), None)


@functools.cache
def landmarks(kind: str) -> list[float] | None:
    """Arclengths of one landmark type found in the film (sections.json), or None when there is
    no such list and those parts go on an even grid instead."""
    marks = json.loads(SECTIONS.read_text()).get("landmarks", [])
    return tuple(sorted(m["s"] for m in marks if m.get("type") == kind)) or None


def gap_start(st: dict) -> float:
    """Where the kit's bore stops before a station: STATION_BOX_M short of the platform, or on at
    the headwall where the film shows the rings running up to it (RINGS_TO_HEADWALL, main-track s;
    on the other track the same name lies elsewhere, so the value is used only inside the box)."""
    s = st["s_platform_start"] - STATION_BOX_M
    wall = next((v for k, v in RINGS_TO_HEADWALL.items() if st["name"].startswith(k)), None)
    return wall if wall is not None and s < wall < st["s_platform_start"] else s


def gap_end(st: dict) -> float:
    """Where the kit's bore starts again past a station: STATION_BOX_M past the platform, or back
    at the far headwall (RINGS_FROM_HEADWALL, used as gap_start uses RINGS_TO_HEADWALL)."""
    s = st["s_platform_end"] + STATION_BOX_M
    wall = next((v for k, v in RINGS_FROM_HEADWALL.items() if st["name"].startswith(k)), None)
    return wall if wall is not None and st["s_platform_end"] < wall < s else s


# [FILM] what the film shows before sections.json starts at Balboa Park (s 300): from a collar at s 0 a round ringed
# bore, then from about s 125 the box again (18:17 to 18:23). (s0, s1, kit), good to about 15 m.
BEFORE_SURVEY = ((0.0, 125.0, "steel"),)


def load_sections(track: Track) -> list[dict]:
    """[{s0, s1, kit, tint, source}] for every stretch that gets built, in order, with the
    station boxes cut out. sections.json is {"sections": [...]} (or a bare list) with s0, s1 and
    a type. Open air is left to the above-ground model and station platforms to the station
    models. Centerline tunnel the film's
    sections do not reach (south of Balboa Park, past Embarcadero) gets the plain box, ASSUMED, or what
    BEFORE_SURVEY says."""
    rows, covered, daylight = [], [], []
    raw = json.loads(SECTIONS.read_text())
    for r in raw["sections"] if isinstance(raw, dict) else raw:
        s0 = next(r[k] for k in ("s0", "from", "start", "s_start") if k in r)
        s1 = next(r[k] for k in ("s1", "to", "end", "s_end") if k in r)
        if float(s0) >= track.s[-1]:  # sections.json also covers the line beyond this centerline
            continue
        covered.append((float(s0), float(s1)))
        text = " ".join(str(r[k]) for k in ("kind", "type", "section", "lining") if k in r)
        notes = str(r.get("notes", "")).lower()
        if kit := kit_for(text, notes):
            tint = FILM_TINT.get(round(float(s0)))
            if tint is None:  # FILM_TINT is keyed by the section's s0; a moved boundary lands here
                log(f"no film tint for the {text} at s {float(s0):.0f}; using the {kit} kit's typical one")
                tint = KIT_TINT[kit]
            rows.append({"s0": float(s0), "s1": float(s1), "kit": kit, "tint": type_fit(film_colour(tint, kit), f"sf {kit}"), "source": f"sections.json: {text} at s {s0:.0f}"})
        elif any(w in text for w in ("open_cut", "at_grade", "aerial")):
            daylight.append((float(s0), float(s1)))
    for r in rows:  # a section that opens onto the open air: its mouth (section_lights)
        r["daylight"] = any(abs(r["s0"] - b) < 1 or abs(r["s1"] - a) < 1 for a, b in daylight)
    for g in track.data["segments"]:
        if g["kind"] != "tunnel":
            continue
        cuts = sorted({g["s0"], g["s1"], *[v for c in (*covered, *BEFORE_SURVEY) for v in c[:2] if g["s0"] < v < g["s1"]]})
        for a, b in zip(cuts, cuts[1:]):
            if not any(c0 <= (a + b) / 2 <= c1 for c0, c1 in covered):
                seen = next((k for s0, s1, k in BEFORE_SURVEY if s0 <= (a + b) / 2 <= s1), None)
                kit, source = seen or "box", "film" if seen else "centerline tunnel outside the film's sections, ASSUMED box"
                rows.append({"s0": a, "s1": b, "kit": kit, "tint": type_fit(film_colour(KIT_TINT[kit], kit), f"sf {kit}"), "source": source})
    gaps = [(gap_start(st), gap_end(st)) for st in track.data["stations"]]
    out = []
    for r in sorted(rows, key=lambda r: r["s0"]):
        cuts = sorted({r["s0"], r["s1"], *[v for g in gaps for v in g if r["s0"] < v < r["s1"]]})
        for a, b in zip(cuts, cuts[1:]):
            if b - a > 1.0 and not any(g0 <= (a + b) / 2 <= g1 for g0, g1 in gaps):
                out.append({**r, "s0": a, "s1": b})
    lo, hi = (float(v) for v in arg("--range", f"{track.s[0]},{track.s[-1]}").split(","))
    return [{**r, "s0": max(r["s0"], lo), "s1": min(r["s1"], hi)} for r in out if r["s1"] > lo and r["s0"] < hi]


def ring_centre(s: float) -> float:
    return (math.floor(s / RING) + 0.5) * RING


def section_lights(sec: dict, listed: list[float] | None) -> list[float]:
    """Fixture positions in one section: the film's wall lights (sections.json), snapped to the
    middle of a ring and at least half a tile apart. Bores also get a light in every gap the
    detector missed (longer than 1.6 tiles, filled evenly), since the film shows them about every
    15.3 m, and so do boxes: in the film the boxes behind both Glen Park and Balboa Park portals
    are lit along their whole length, a lamp on the left wall about every second, 15 to 20 m at
    the train's speed there (frames 29100 to 29270), where the detector found one. A section the
    list does not reach at all gets the regular grid. A portal mouth onto the open air gets none:
    the film is dark just inside it, and what the detector took for a lamp there is daylight."""
    if sec.get("daylight") and "portal_transition" in sec["source"]:
        return []
    lo, hi = sec["s0"] + 0.7, sec["s1"] - 0.7
    got: list[float] = []
    for s in listed or []:
        if lo <= s < hi and (not got or ring_centre(s) - got[-1] >= TILE / 2):
            got.append(ring_centre(s))
    if not got:
        first, count = grid_positions(lo, hi, TILE, LIGHT_PHASE)
        return [first + i * TILE for i in range(count)]
    if sec["kit"] == "wide":
        return got
    pts, out = [lo - TILE / 2, *got, hi + TILE / 2], []
    for p, q in zip(pts, pts[1:]):
        if p >= lo:
            out.append(p)
        if q - p > 1.6 * TILE:
            n = round((q - p) / TILE)
            out += [ring_centre(p + j * (q - p) / n) for j in range(1, n)]
    return [s for s in out if lo <= s < hi]


def variant_at(s: float) -> int:
    """Which lining variant the light at s (or the stretch between lights starting at s) gets:
    scrambled, but the same every run and on both sides of a chunk edge."""
    return (round(s / RING) * 2654435761 >> 9) % VARIANTS


def mirrored_at(s: float) -> bool:
    """Whether the segment starting at s lays its lining mirrored along the tunnel: with
    VARIANTS linings that makes twice as many looks from the same textures. Another bit of the
    same scramble as variant_at, so it is independent of the variant."""
    return bool((round(s / RING) * 2654435761 >> 17) & 1)


def light_segments(lights: list[float], a: float, b: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(edges, u shifts, material index) along [a, b]: up to half a tile either side of each
    light the lit texture is shifted so its pool sits on that light; elsewhere the flat one.
    Each segment gets one of the VARIANTS linings (index v lit, VARIANTS + v between lights,
    the order of tunnel_materials.skin_materials). Segment ends sit on ring joints, behind a flange.
    Some segments are mirrored (mirrored_at): u runs backwards about the light (lit) or a ring centre
    (between lights), so the pool stays on its light and the joints, fins and hangers stay on the
    texture's rings. build_all plans a whole section at once, so a chunk edge never changes the plan.
    Returns (edges, shifts, material indices, mirror flags)."""
    joint = lambda s: round(s / RING) * RING  # noqa: E731
    edges, shifts, mats, flips = [a], [], [], []
    for i, l in enumerate(lights):
        lo = max(l - TILE / 2, (lights[i - 1] + l) / 2 if i else -1e9)
        hi = min(l + TILE / 2, (l + lights[i + 1]) / 2 if i + 1 < len(lights) else 1e9)
        lo, hi = max(joint(lo), edges[-1]), min(joint(hi), b)
        if hi - lo < 0.05:
            continue
        if lo > edges[-1] + 0.05:
            mats.append(VARIANTS + variant_at(edges[-1])), flips.append(mirrored_at(edges[-1])), edges.append(lo), shifts.append(0.0)
        edges.append(hi), shifts.append((l - LIGHT_PHASE) / TILE), mats.append(variant_at(l)), flips.append(mirrored_at(l))
    if b > edges[-1] + 0.05:
        mats.append(VARIANTS + variant_at(edges[-1])), flips.append(mirrored_at(edges[-1])), edges.append(b), shifts.append(0.0)
    edges[-1] = b
    return np.array(edges), np.array(shifts), np.array(mats), np.array(flips, bool)



def tile_phase(s: float, segs: tuple) -> float:
    """Where s falls in the texture tile (0 to 1) under the segment plan."""
    edges, shifts, mats, flips = segs
    i = int(np.clip(np.searchsorted(edges, s) - 1, 0, len(shifts) - 1))
    return float(segment_u(s, shifts[i], mats[i] < VARIANTS, flips[i])) % 1.0

# ------------------------------------------------------------ building the stretch

HAUNCHED_BOXES: list[tuple[float, float]] = []  # where a box has sloped top corners (build_red_tunnels.HAUNCHED_BOXES)
TURNED_INSIDE: list[tuple[float, float]] = []  # our sections with the walkway on the right wall (build_red_tunnels.TURNED_INSIDE)


def turned_at(s: float) -> bool:
    """Whether our section at s (our arclength) is turned round inside, its walkway on the right (TURNED_INSIDE)."""
    return any(a - 1.0 <= s <= b + 1.0 for a, b in TURNED_INSIDE)


def turned_shape(track: Track, kind: str):
    """sweep's shape for a section turned round inside. The box is mirrored about the track, and so its lining,
    pipes, decals and sloped corners. The wide hall keeps its bay on the left: the walkway beside ours goes down to the
    floor, and the right wall steps out to where the turned box's is, with the walkway on it. The walkway's edge is set
    back to the right as far as sweep sets the left one back."""
    height = WALK_TOP - FLOOR

    def box(s: np.ndarray, left: np.ndarray, up: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        edge = np.abs(left - WALK_EDGE) < 1e-6
        return -2.0 * left - 2.0 * edge * walk_setback(track, s), np.zeros_like(up)

    def hall(s: np.ndarray, left: np.ndarray, up: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        edge = np.abs(left - WALK_EDGE) < 1e-6  # the walkway's face, mirrored and turned upside down
        top = (np.abs(up - WALK_TOP) < 1e-6) & (left > WALK_EDGE + 1e-6) & (left < PIER_RIGHT + 1e-6)
        right = left < BOX_RIGHT + 0.3  # the right wall and what runs along it
        out = np.where(edge, -2.0 * left - 2.0 * walk_setback(track, s), np.where(right, -(BOX_LEFT + BOX_RIGHT), 0.0))
        over = np.where(edge, FLOOR + WALK_TOP - 2.0 * up,
                        np.where(top, -height, np.where(right, height * (BOX_TOP - up) / (BOX_TOP - FLOOR), 0.0)))
        return out, over
    return box if kind == "box" else hall


def turned_part(kit: Kit, key: str) -> bpy.types.Mesh:
    """A part mirrored onto the other wall, for a section turned round inside."""
    name = f"{key}_turned"
    if name not in kit.parts:
        bm = bmesh.new()
        bm.from_mesh(kit.parts[key])
        bmesh.ops.scale(bm, vec=(1, -1, 1), verts=bm.verts)
        bmesh.ops.reverse_faces(bm, faces=bm.faces)
        mesh = bpy.data.meshes.new(name)
        bm.to_mesh(mesh)
        bm.free()
        for m in kit.parts[key].materials:
            mesh.materials.append(m)
        mesh.use_fake_user = True
        kit.parts[name] = mesh
    return kit.parts[name]


def sloped(ring: list[tuple[float, float]], s: float) -> list[tuple[float, float]]:
    """A square mouth with its two top corners cut off where the box has sloped ones (HAUNCHED_BOXES)."""
    if not any(a - 1.0 <= s <= b + 1.0 for a, b in HAUNCHED_BOXES):
        return ring
    tops, out = [l for l, u in ring if u == BOX_TOP], []
    before = ring[-1]
    for l, u in ring:
        if u != BOX_TOP:
            out.append((l, u))
        else:
            slope = [(l, BOX_TOP - HAUNCH_DOWN_M), (l + HAUNCH_ACROSS_M * (1 if l == min(tops) else -1), BOX_TOP)]
            out += slope if before[1] != BOX_TOP else slope[::-1]
        before = (l, u)
    return out


# (from s, to s, the right wall's l at s): a box widened on its right for a track that leaves ours at a switch inside it and
# runs out of the mouth beside ours (Millbrae's station end). The section's own shape moves the walls; this list tells
# the headwall's hole and edge and the cover outside where that wall is. In our arclength.
RIGHT_WALLS: list[tuple[float, float, Callable[[float], float]]] = []


def right_wall_at(s: float) -> float:
    """Where the box's right wall stands at s: BOX_RIGHT, or further right where RIGHT_WALLS widens it."""
    return next((min(float(wall(s)), BOX_RIGHT) for a, b, wall in RIGHT_WALLS if a - 1.0 <= s <= b + 1.0), BOX_RIGHT)


def opening(kind: str, s: float = 0.0) -> list[tuple[float, float]] | None:
    """The hole a section leaves in a headwall at s (our arclength), in (left, up)."""
    if kind in ("steel", "concrete"):
        a0, a1 = bore_arc(BORE_R)
        return [circle_point(a0 + (a1 - a0) * i / 24, BORE_R) for i in range(25)] + [(WALK_EDGE, FLOOR), (WALK_EDGE, WALK_TOP)]
    if kind == "box":  # the face covers the hollow under the walkway, as the bore's does (open at Ashby's other-track mouth)
        right = right_wall_at(s)  # past BOX_RIGHT where a switch runs out of the mouth (RIGHT_WALLS)
        hole = sloped([(WALK_EDGE, FLOOR), (WALK_EDGE, WALK_TOP), (BOX_LEFT, WALK_TOP), (BOX_LEFT, BOX_TOP), (right, BOX_TOP), (right, FLOOR)], s)
        # Turned: mirrored, its right edge kept where the plain box's is, so the face stands as a jamb before the wider
        # right wall and covers the ground tile's mouth face, which stops at BOX_RIGHT
        return [(max(-l, BOX_RIGHT), u) for l, u in hole] if turned_at(s) else hole
    if kind != "wide":
        return None
    left = float(bay_left(s)) + BOX_LEFT  # the wide bay's far wall stands where build_piece's far_shift puts it, past the other track
    if turned_at(s):  # the walkway on the right wall (turned_shape): the face covers the hollow under it
        return [(left, FLOOR), (left, BOX_TOP), (-BOX_LEFT, BOX_TOP), (-BOX_LEFT, WALK_TOP), (-WALK_EDGE, WALK_TOP), (-WALK_EDGE, FLOOR)]
    return [(left, FLOOR), (left, BOX_TOP), (BOX_RIGHT, BOX_TOP), (BOX_RIGHT, FLOOR)]


assert not any(l > WALK_EDGE + 1e-6 and u < WALK_TOP - 1e-6 for l, u in opening("box")), "the box's hole leaves the hollow under the walkway open"


def within(hole: list[tuple[float, float]], room: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """hole held inside room's bounds. The bore's ring reaches 15 cm past the box's left wall at mid-height and 3 cm past
    its right one, so a face with the whole ring cut out left a tall slit between the end of the box's wall and the first
    ring, open to the ground outside (the Oakland wye). Held to the box, the face closes it."""
    ls, us = [l for l, _ in room], [u for _, u in room]
    return [(min(max(l, min(ls)), max(ls)), min(max(u, min(us)), max(us))) for l, u in hole]


assert all(BOX_RIGHT <= l <= BOX_LEFT for l, _ in within(opening("steel"), opening("box"))), "a ring's hole reaches past the box's walls"
assert max(l for l, _ in opening("steel")) > BOX_LEFT, "the ring no longer reaches past the box: within() may go"


def outline(kind: str, s: float = 0.0) -> list[tuple[float, float]]:
    """The headwall's outer edge at s when this section is the bigger of the two (the wide
    kit's reaches past the other track, wherever that runs)."""
    if kind in ("headwall", "headwall_wide"):  # a portal onto open air: wider and taller, past the other track's box or bay
        twin = kind == "headwall_wide" or twin_at(s)
        reach = reach_left(s)  # a wide hall's bay, listed in BAY_REACH, runs past far_left; elsewhere far_left as before
        left = ((far_left(s) if reach is None else max(far_left(s), reach)) if twin else 0.0) + BOX_LEFT + (SHARED_WALL_M - LAP_M if own_at(s) else HEADWALL_M[0])
        if (yard := yard_hall(s)) is not None:  # on past the yard box's mouths
            left = max(left, yard[1] + BOX_LEFT + HEADWALL_M[0])
        top = next((h for a, b, h in HIGH_HEADWALLS if a <= s <= b), BOX_TOP + HEADWALL_M[1])
        right = min(next((r for a, b, r in WIDE_HEADWALLS if a <= s <= b), BOX_RIGHT - HEADWALL_M[0]), right_wall_at(s) - HEADWALL_M[0])
        return [(left, FLOOR - 0.8), (left, top), (right, top), (right, FLOOR - 0.8)]
    left, right, bottom, top = {"box": (BOX_LEFT + 0.6, right_wall_at(s) - 0.9, FLOOR - 0.8, BOX_TOP + 0.5),
                                "wide": (float(bay_left(s)) + BOX_LEFT + 0.6, BOX_RIGHT - 0.9, FLOOR - 0.8, BOX_TOP + 0.5)}[kind]
    return [(left, bottom), (left, top), (right, top), (right, bottom)]


def twin_at(s: float) -> bool:
    """Whether the other track's own box runs beside ours at s (TWIN_BOX)."""
    return any(t0 - 1.0 <= s <= t1 + 1.0 for t0, t1 in TWIN_BOX)


def own_at(s: float) -> bool:
    """Whether the other track is in a tunnel of its own at s, so that the box beside ours holds only the third
    track (OWN_BOX)."""
    return any(t0 - 1.0 <= s <= t1 + 1.0 for t0, t1 in OWN_BOX)


def twin_opening(s: float) -> list[tuple[float, float]]:
    """The mouth of the box beside ours in a headwall at s, in (left, up): it is ours moved over by
    other_track_left(s) (the third track's way where the other has its own, far_left), short of our left
    wall by a thin shared wall."""
    left = far_left(s) if own_at(s) else float(other_track_left(s))
    return sloped([(max(left + BOX_RIGHT, BOX_LEFT + 0.1), FLOOR), (max(left + BOX_RIGHT, BOX_LEFT + 0.1), BOX_TOP),
                   (left + BOX_LEFT, BOX_TOP), (left + BOX_LEFT, FLOOR)], s)


def yard_left(s: float) -> float | None:
    """How far left of ours the third track, if any, runs at s (YARD_BOX)."""
    return next((float(np.interp(s, (a, b), (la, lb))) for a, b, la, lb in YARD_BOX if a - 1.0 <= s <= b + 1.0), None)


def reach_left(s: float) -> float | None:
    """How far left of ours the third track a wide hall reaches to runs at s, or None where BAY_REACH lists no hall."""
    return next((float(np.interp(s, (a, b), (la, lb))) for a, b, la, lb in BAY_REACH if a - 1.0 <= s <= b + 1.0), None)


def yard_hall(s: float) -> tuple[float, float] | None:
    """How far left of ours the two tracks of the yard box beside a wide hall run at s (YARD_HALLS), or None."""
    return next(((float(np.interp(s, (a, b), (na, nb))), float(np.interp(s, (a, b), (fa, fb))))
                 for a, b, na, nb, fa, fb in YARD_HALLS if a - 1.0 <= s <= b + 1.0), None)


def yard_walls(s: float) -> tuple[float, float, float]:
    """The yard box at s, in metres left of ours: its near wall (behind the hall's left wall), the middle of its column
    row and its far wall."""
    near, far = yard_hall(s)
    return float(bay_left(s)) + BOX_LEFT + YARD_WALL_M, (near + far) / 2, far + BOX_LEFT


def yard_mouths(s: float) -> list[list[tuple[float, float]]]:
    """The yard box's two narrow mouths in a headwall at s, split by the column row's pier, or none."""
    if yard_hall(s) is None:
        return []
    wall, mid, far = yard_walls(s)
    half = (PIER_LEFT - PIER_RIGHT) / 2
    return [[(wall, FLOOR), (wall, BOX_TOP), (mid - half, BOX_TOP), (mid - half, FLOOR)],
            [(mid + half, FLOOR), (mid + half, BOX_TOP), (far, BOX_TOP), (far, FLOOR)]]


def bay_left(s: np.ndarray | float) -> np.ndarray:
    """How far left of ours the wide bay's farthest track runs at s: the other track, or the third track BAY_REACH lists."""
    s = np.asarray(s, float)
    out = np.asarray(other_track_left(s), float)
    for a, b, la, lb in BAY_REACH:
        out = np.where((s >= a - 1.0) & (s <= b + 1.0), np.interp(s, (a, b), (la, lb)), out)
    return out


def far_left(s: float) -> float:
    """How far left the farthest track in the box beside ours runs at s. Where the other track has a box of its own,
    that is the third track, drawn in as far as the wall the two boxes share needs."""
    if own_at(s):
        return min(yard_left(s), float(other_track_left(s)) - 2 * BOX_LEFT - SHARED_WALL_M)
    return max(float(other_track_left(s)), yard_left(s) or 0.0)


def yard_opening(s: float) -> list[list[tuple[float, float]]]:
    """The third track's mouth in a headwall at s, between or beyond the other two."""
    yard, other = yard_left(s), float(other_track_left(s))
    if yard is None or own_at(s):  # twin_opening is the third track's there
        return []
    right = max(yard + BOX_RIGHT, (BOX_LEFT if yard < other else other + BOX_LEFT) + 0.1)
    left = min(yard + BOX_LEFT, other + BOX_RIGHT - 0.3) if yard < other else yard + BOX_LEFT
    return [sloped([(right, FLOOR), (right, BOX_TOP), (left, BOX_TOP), (left, FLOOR)], s)]


def portal_rings(small: str, big: str, s: float, main: bool) -> list[list[tuple[float, float]]]:
    """The headwall where two sections meet, in (left, up): its outer edge, then its holes. s is our
    arclength, main whether this is our track's tunnel or the other's. The other track must be able to run
    through (these plates stood across it): where the plate spans that track its
    mouth is cut out too, its own box's (twin_opening) or our opening mirrored; anywhere else the plate
    stops where that mouth begins."""
    edge, ours = outline(big, s), opening(small, s)
    if small in ("steel", "concrete") and big in ("box", "wide"):  # a ring meets a box: the face covers what the ring has past its walls
        ours = within(ours, opening(big, s))
    away, own_left = float(other_track_left(s)), max(l for l, _ in ours)
    if small == "wide":  # the bay holds both tracks; a yard box beside it has two mouths of its own
        return [edge, ours, *yard_mouths(s)]
    if big == "headwall" and not main:  # the other track's own mouth: our cut is on its left, so the face ends with its wall there
        if CUT_ON_RIGHT:
            return [[(min(max(l, BOX_RIGHT - COVER_WALL_M), BOX_LEFT + HEADWALL_M[0]), u) for l, u in edge], ours]
        return [[(min(l, BOX_LEFT + COVER_WALL_M), u) for l, u in edge], ours]
    twin = main and twin_at(s)
    theirs = twin_opening(s) if twin else [(away - l, u) for l, u in ours]
    if big == "wide" or (big == "headwall" and twin):
        return [edge, ours, theirs, *yard_opening(s)]
    mouth = min(l for l, _ in theirs)
    if mouth < own_left + 0.1 - 1e-6:  # the other track runs under or over ours here (downtown Oakland, the SFO wye)
        if big == "box" and STACKED_RIM_M is not None:  # the slab between the two levels is 0.6 m thick
            return [[(l, max(u, FLOOR - STACKED_RIM_M)) for l, u in edge], ours]
        return [edge, ours]
    return [[(min(l, mouth), u) for l, u in edge], ours]


def blocked(rings: list[list[tuple[float, float]]], centre: float, half: float) -> bool:
    """Whether the plate (rings: outer edge, then holes) stands in a train's outline: within half of a
    track centre, LOWEST_M to 3.5 m over the rail."""
    def inside(l: float, u: float, ring: list[tuple[float, float]]) -> bool:
        odd = False
        for (l0, u0), (l1, u1) in zip(ring, ring[1:] + ring[:1]):
            if (u0 > u) != (u1 > u) and l < l0 + (u - u0) * (l1 - l0) / (u1 - u0):
                odd = not odd
        return odd
    return any(inside(l, u, rings[0]) and not any(inside(l, u, hole) for hole in rings[1:])
               for l in np.linspace(centre - half, centre + half, 12) for u in np.linspace(0.9, 2.9, 9))


def dead_end_ring(ring: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """The opening's outline grown to the box behind it: the box's lining stands 5 cm nearer our track and 3 cm lower
    than the opening, and daylight showed through those slits round the plate. The side by our track goes to just behind our
    wall's face, the others a little into the far wall, floor and roof. Only points on the outermost edges move."""
    ls, us = [l for l, _ in ring], [u for _, u in ring]
    tuck, far, down, top = DEAD_END_GROW_M
    return [(BOX_LEFT + tuck if l == min(ls) else l + far if l == max(ls) else l,
             u - down if u == min(us) else u + top if u == max(us) else u) for l, u in ring]


def dead_end(kit: Kit, track: Track, s: float, tint: tuple) -> bpy.types.Object:
    """The wall across the far end of a box that only the third track runs into (OWN_BOX). That track goes on in life and
    is not modelled, so the wall is nearly black and looks like a tunnel going on."""
    _, left, up = track.frame(s)
    ring = dead_end_ring(twin_opening(s))
    mesh = bpy.data.meshes.new("dead_end")
    mesh.from_pydata([l * left + u * up for l, u in ring], [], [(0, 1, 2, 3)])
    mesh.uv_layers.new(name="UVMap")
    mesh.materials.append(tinted(kit, kit.materials["portal"], tuple(c * DEAD_END_TINT for c in tint)))
    obj = link(bpy.data.objects.new("dead_end", mesh))
    obj.location = track.pos(s)
    return obj


def daylight(track: Track, s: float) -> bool:
    """Whether a tunnel end at s opens onto the open air (a portal), not onto a station's box."""
    near = STATION_BOX_M + 5.0
    return not any(st["s_platform_start"] - near <= s <= st["s_platform_end"] + near for st in track.data["stations"])


MOUTH_M = 25.0  # the film's portals and the map's differ by up to 21 m (Glen Park, s 768 and 789)


def open_mouth(track: Track, s: float) -> bool:
    """Whether a tunnel end at s stands in daylight: a portal where the centerline leaves the tunnel.
    Other ends face a station's box, the Transbay Tube or the next part of the tunnels."""
    in_air = any(g["kind"] != "tunnel" and min(abs(g["s0"] - s), abs(g["s1"] - s)) < MOUTH_M for g in track.data["segments"])
    return in_air and daylight(track, s)


def to_mouth(track: Track, s: float) -> float:
    """How far s is from the nearest place where the centerline leaves the tunnel."""
    return min((min(abs(g["s0"] - s), abs(g["s1"] - s)) for g in track.data["segments"] if g["kind"] != "tunnel"), default=np.inf)


def headwall(kit: Kit, s_main: float) -> bpy.types.Material:
    """The face of a mouth in daylight at s_main: pale where the walls beside it are (PALE_HEADWALLS)."""
    pale = kit.materials.get("headwall_pale")
    return pale if pale is not None and any(a <= s_main <= b for a, b in PALE_HEADWALLS) else kit.materials["headwall"]


def flute(kit: Kit, mesh: bpy.types.Mesh, over: float) -> None:
    """Upright flutes on a headwall from `over` up, in (left, up) coordinates: cut there, the upper part in its own material."""
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.bisect_plane(bm, geom=[*bm.verts, *bm.edges, *bm.faces], plane_co=(0, over, 0), plane_no=(0, 1, 0))
    for face in bm.faces:
        face.material_index = int(face.calc_center_median().y > over)
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.append(kit.materials["headwall_fluted"])


def plate(kit: Kit, track: Track, s: float, rings: list[list[tuple[float, float]]], material: bpy.types.Material, fluted: bool = False) -> bpy.types.Object:
    """A plate across the track at s from its outline in (left, up), first the outer edge, then the holes."""
    cu = curve_object("portal", rings, "2D", cyclic=True)
    cu.data.fill_mode = "BOTH"
    mesh = realized(cu)
    discard(cu)
    mesh.materials.clear()
    mesh.materials.append(material)
    if fluted and material.name.startswith("tunnel_headwall"):
        flute(kit, mesh, max(u for ring in rings[1:] for _, u in ring) + FLUTE_CLEAR_M)
    t, left, up = track.frame(s)
    co = mesh_co(mesh)
    co[np.abs(co[:, 0] - WALK_EDGE) < 1e-4, 0] += float(walk_setback(track, s))  # as the walkway it meets (sweep)
    if turned_at(s):  # a turned section's walkway edge, set back to the right (turned_shape)
        co[np.abs(co[:, 0] + WALK_EDGE) < 1e-4, 0] -= float(walk_setback(track, s))
    world = np.outer(co[:, 0], left) + np.outer(co[:, 1], up)
    mesh.vertices.foreach_set("co", world.ravel())
    vi = np.empty(len(mesh.loops), np.int32)
    mesh.loops.foreach_get("vertex_index", vi)
    uv = mesh.uv_layers.active or mesh.uv_layers.new(name="UVMap")
    if material.name.startswith("tunnel_headwall"):
        uvs = co[vi, :2] / HEADWALL_TILE_M
    else:
        uvs = np.column_stack([co[vi, 0] / TILE, 0.25 + co[vi, 1] / 20])
    uv.data.foreach_set("uv", uvs.ravel())
    mesh.update()
    obj = link(bpy.data.objects.new("portal", mesh))
    obj.location = track.pos(s)
    return obj


def portal(kit: Kit, track: Track, s: float, small: str, big: str, material: bpy.types.Material, s_main: float | None = None) -> bpy.types.Object:
    """The headwall where two sections meet: a plate across the track the size of the bigger
    section with the smaller one's opening cut out of it (a filled 2D curve with holes, portal_rings).
    s_main is our arclength beside s when this is the other track's tunnel."""
    beside = s if s_main is None else float(s_main)
    rings = portal_rings(small, big, beside, s_main is None)
    away = float(other_track_left(beside))
    if away > SAME_LEVEL_M:
        assert not blocked(rings, away, CAR_HALF_M), f"the {small} to {big} headwall at s {s:.1f} stands across the other track, {away:.2f} m over"
    return plate(kit, track, s, rings, material, any(a <= beside <= b for a, b in FLUTED_HEADWALLS))


# [LOOK] the centre wall between the two tracks of the double box before Embarcadero, from the
# film's frames 45880 to 46050 (s on film_alignment.json): solid in 6 m panels up to s 10045, an
# opening, the long pier with its clearance stripes, the crossover, then columns. (start s, part)
CENTRE_WALL = [*[(9996.0 + 6 * k, "wall") for k in range(8)], (10055.0, "pier"),
               *[(10071.5 + 7 * k, "column") for k in range(5)]]
PART_ALONG = {"wall": 6.0, "pier": 6.0, "column": 1.0}
# The box stretches behind the two portals to the open air, where the other track runs in its own
# box beside ours (its centre 4.9 to 6.1 m to the left at the portals, OSM, and 7.3 m by the Glen Park
# headwall, pipeline/other_track.py MIN_BORE_TRACKS_M; the film shows our left wall with a door
# in it). Its box is built too, so the other track has a tunnel mouth at each portal: Balboa Park
# (s 533 to 768) and Glen Park (s 1461 to the headwall into the bores at 1616.5, film frame 29271).
# Unlit stretches (main s) just inside a box that opens onto an open-cut station: both 2025 Red
# Line Cab Cams show Balboa Park's north mouth as a black opening from the platform,
# so the first 42 m past the station gap (s 533) get no lamps, and their lining is darkened to
# DARK_MOUTH_TINT of the section's tint (the lining's baked light still reads grey without it).
DARK_MOUTHS = [(513.2, 575.0)]
DARK_MOUTH_TINT = 0.3
# A portal onto the open air gets a headwall this much wider each side and taller than the box
# (left/right, up), so the earth (the ground model) has a face to meet. ASSUMED: the 2025 Red
# Line Cab Cams show plain concrete headwalls at the Colma and Daly City boxes, sizes not measured.
HEADWALL_M = (3.0, 2.0)
FLUTED_HEADWALLS = [(-3790.0, -3770.0)]  # [FILM] main-line s of the faces with upright flutes over their openings
FLUTE_CLEAR_M = 0.3  # by eye in the same frames: the plain band between an opening and the flutes
PALE_HEADWALLS: list[tuple[float, float]] = []  # (from s, to s) on the main line where the faces take kit.materials["headwall_pale"]
HIGH_HEADWALLS: list[tuple[float, float, float]] = []  # (from s, to s, top over the rail) where the face goes on up to a road
WIDE_HEADWALLS: list[tuple[float, float, float]] = []  # (from s, to s, right edge in l) where the face reaches on to the hill beside
HEADWALL_PORTALS = False  # build scripts for the Red Line's new tunnels turn this on (San Francisco's portals are the film's)
TWIN_BOX = [(513.2, 768.1), (1461.1, 1616.5)]  # build scripts for other lines replace this list
# Where a third track (a pocket or yard track) shares the box beside ours: (s0, s1, its metres left of ours
# at each). Red Line builds fill it from OSM's tracks (build_red_tunnels.yard_boxes).
YARD_BOX: list[tuple[float, float, float, float]] = []
# Wide boxes whose bay runs on past the other track to a third one, with no wall between: (s0, s1, the third track's
# metres left of ours at each). Red Line builds fill it (build_red_tunnels.WIDE_HALLS); left empty, every
# wide bay stops at the other track.
BAY_REACH: list[tuple[float, float, float, float]] = []
# A box of its own beside a wide hall for two more tracks, behind the hall's left wall: (s0, s1, the nearer track's metres
# left of ours at s0 and s1, the farther one's at s0 and s1). Red Line builds fill it (build_red_tunnels.YARD_HALLS).
YARD_HALLS: list[tuple[float, float, float, float, float, float]] = []
YARD_WALL_M = 1.0  # [FILM] the pier between the hall's mouth and the first narrow one, about 1 m
YARD_COLUMN_PITCH_M = 7.0  # ASSUMED, as the columns past the Embarcadero crossover (CENTRE_WALL)
# Boxes of TWIN_BOX the other track does not use, as it went underground earlier in a box of its own further left
# (build_red_tunnels.OWN_MOUTHS), and the concrete left between the two.
OWN_BOX: list[tuple[float, float]] = []
SHARED_WALL_M = 0.3
DEAD_ENDS: list[float] = []  # where a box beside ours starts in the dark, its track not modelled any further (build_red_tunnels.py)
# Ends (our s) without a plate, as another piece goes on there or closes them (oakland_wye.py).
OPEN_ENDS: list[float] = []
CUT_ON_RIGHT = False  # on while the other track's tunnel is built turned round (build_red_tunnels.turned): our side is its right then
SHAPE_STEP_M = 1.0  # between two outlines where a section has a shape of its own
# [GUESS] a pipe run that stops bends this far into its wall over this length: 0.15 m buries the box's pipes, which stand
# 0.07 m off the concrete with radii to 0.045 m, and the handrail, 0.10 m off
TUCK_M, TUCK_DEEP_M = 0.6, 0.15
DEAD_END_TINT = 0.04  # [LOOK] dark, with the lining's grain still in it
# How far the dead end's plate reaches past the opening (dead_end_ring): its near side to this far behind our wall's face
# (BOX_LEFT), then out past the far wall, down under the floor and up into the roof. Each is over the web copy's 4 mm rounding.
DEAD_END_GROW_M = (0.015, 0.05, 0.10, 0.02)
SAME_LEVEL_M = 4.0  # tracks nearer than this in plan are not side by side: one passes over the other (the nearest pair is 4.3 m)
# Sections and 250 m chunks cut each other at any length; only a sliver this short is left out. At half a
# metre, the 0.4 m of box between s 749.6 and 750 was dropped, and the sky showed through the slit.
MIN_PIECE_M = 0.02
CAR_HALF_M = max(CAR_HALF) + CLEAR_M
LAP_M = 0.05
# The same where a section of one size runs into the next. Those two differ in tint or light, so a long lap in one plane
# shimmered. Just over the 4 mm the web copy rounds to, so the joint stays shut.
SECTION_LAP_M = 0.005
# Where two sections of different size meet, the bigger one (the one the headwall plate faces) runs this far past the
# plate. Edge to edge, the Oakland wye's box wall and the plate's hole edge left a seam riders saw out through at a
# slant, and the web copy's rounding can open it (north main s 21722).
JOINT_LAP_M = 0.015
WHITE_PAINT = 1.5  # [LOOK] the piers are painted and read brighter than the walls


def brighter(tint: tuple, by: float) -> tuple:
    return tuple(min(1.0, c * by) for c in tint)


# A tunnel's kit is drawn from inside. Where the earth does not cover it, its outside is this much concrete.
COVER_WALL_M = 0.6
# How far a box's rim reaches under its floor where the other track runs right under it. None: as before,
# the rim at the box's own outline. build_red_tunnels.py sets 0.5 for the East Bay only.
STACKED_RIM_M: float | None = None
COVER_ALL_M, COVER_MOUTH_M = 200.0, 40.0  # tunnels shorter than the first are covered whole, longer ones this far in from an open mouth


def strips(track: Track, name: str, ring_s: np.ndarray, lines_at, material: bpy.types.Material, closed: bool) -> bpy.types.Object:
    """Walls along the track at ring_s: lines_at(s) gives the same polylines (left, up) at every s, each drawn
    facing the side that lies left of it as it is walked, seen toward growing s. Texture in metres."""
    origin, co, uv, faces = track.pos(ring_s[0]), [], [], []
    for s in ring_s:
        _, left, up = track.frame(s)
        for line in lines_at(float(s)):
            p = np.array([*line, line[0]] if closed else line, float)
            run = np.r_[0.0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]
            co.append(track.pos(s) - origin + np.outer(p[:, 0], left) + np.outer(p[:, 1], up))
            uv.append(np.column_stack([np.full(len(p), s - ring_s[0]), run]) / HEADWALL_TILE_M)
    sizes = [len(line) + closed for line in lines_at(float(ring_s[0]))]
    ring = sum(sizes)
    for i in range(len(ring_s) - 1):
        first = i * ring
        for n in sizes:
            faces += [(first + j, first + j + 1, first + ring + j + 1, first + ring + j) for j in range(n - 1)]
            first += n
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(np.vstack(co), [], faces)
    mesh.uv_layers.new(name="UVMap").data.foreach_set("uv", np.vstack(uv)[np.ravel(faces)].ravel())
    mesh.materials.append(material)
    obj = link(bpy.data.objects.new(name, mesh))
    obj.location = origin
    return obj


def cover_line(kind: str, s: float, main: bool) -> list[tuple[float, float]]:
    """The tunnel's outside at s (our arclength): up the left, over the roof, down the right."""
    edge = outline("wide" if kind == "wide" else "box", s)
    left, right, bottom, top = max(p[0] for p in edge), min(p[0] for p in edge), min(p[1] for p in edge), max(p[1] for p in edge)
    if kind == "wide" and yard_hall(s) is not None:  # round the yard box beside the hall too
        left = yard_walls(s)[2] + 0.6
    if kind == "box" and main and twin_at(s):
        left = far_left(s) + BOX_LEFT + (SHARED_WALL_M - LAP_M if own_at(s) else COVER_WALL_M)
    if CUT_ON_RIGHT:
        right = BOX_RIGHT - COVER_WALL_M
    if kind in ("steel", "concrete"):
        top = max(top, circle_point(math.pi / 2, BORE_R)[1] + 0.3)
    return [(left, bottom), (left, top), (right, top), (right, bottom)]


def cover(kit: Kit, track: Track, sec: dict, c0: float, c1: float, to_main, main: bool) -> list[bpy.types.Object]:
    """The outside of one section between c0 and c1: the boxes under the freeways by
    MacArthur and at I-80 stand above the ground beside them, and one saw their inside through their walls."""
    a, b = sec["s0"], sec["s1"]
    spans = [(a, b)] if b - a < COVER_ALL_M and (open_mouth(track, a) or open_mouth(track, b)) else \
        [(a, a + COVER_MOUTH_M)] * open_mouth(track, a) + [(b - COVER_MOUTH_M, b)] * open_mouth(track, b)
    out = []
    for x, y in spans:
        x, y = max(x, c0), min(y, c1)
        if y - x < MIN_PIECE_M:
            continue
        ring = track.path_s(x, y)
        at = lambda s: cover_line(sec["kit"], float(to_main(s)), main)  # noqa: E731
        away = [abs(float(other_track_left(float(to_main(s))))) for s in ring]
        alone = sec["kit"] != "wide" and not (main and sec["kit"] == "box" and twin_at(float(to_main((x + y) / 2))))
        if alone and min(away) < at(x)[0][0] + CAR_HALF_M:  # the wall would stand across the other track
            continue
        out.append(strips(track, f"cover_{x:.0f}", ring, lambda s: [at(s)], headwall(kit, float(to_main((x + y) / 2))), False))
    return out


def twin_pipes(s: float) -> list[list[tuple[float, float]]]:
    """The pipes of the box beside ours: the lining there is ours mirrored, with the shadows of ours."""
    near, far = BOX_LEFT + 0.05, far_left(s) + BOX_LEFT
    out = []
    for ring in service_profiles("box")[1:]:  # the first is the walkway's handrail; that box has no walkway
        x = sum(l for l, _ in ring) / len(ring)
        centre = near + (BOX_LEFT - x) if x > BOX_LEFT - 0.3 else far - (x - BOX_RIGHT) if x < BOX_RIGHT + 0.3 \
            else near + (BOX_LEFT - x) / (BOX_LEFT - BOX_RIGHT) * (far - near)
        out.append([(centre + l - x, u) for l, u in ring])
    return out


def tucked(s: float, tuck: list[float], left: float, up: float) -> tuple[float, float]:
    """How far (left, up) a box pipe centred at (left, up) bends into its nearest wall or the roof at s: fully at each place in
    `tuck`, eased out over TUCK_M either side, so a run that stops there ends inside the concrete."""
    w = max((max(0.0, 1.0 - abs(s - t) / TUCK_M) for t in tuck), default=0.0)
    w = w * w * (3.0 - 2.0 * w)
    gaps = {(1.0, 0.0): BOX_LEFT - left, (-1.0, 0.0): left - BOX_RIGHT, (0.0, 1.0): BOX_TOP - up}
    dl, du = min(gaps, key=gaps.get)
    return dl * TUCK_DEEP_M * w, du * TUCK_DEEP_M * w


def shaped_services(kit: Kit, track: Track, name: str, kind: str, ring_s: np.ndarray, shape, tuck=(),
                    material: bpy.types.Material | None = None, extra=()) -> bpy.types.Object:
    """The pipes and the handrail of a section whose outline moves along the way: each pipe goes with its wall, and into it
    near each place in `tuck`. `extra`: outlines that stay where they are."""
    tuck = list(tuck)
    if tuck:  # rings every TUCK_M / 4 through each bend
        bends = (np.asarray(tuck)[:, None] + np.linspace(-TUCK_M, TUCK_M, 9)[None, :]).ravel()
        ring_s = np.unique(np.concatenate([ring_s, bends[(bends > ring_s[0]) & (bends < ring_s[-1])]]))

    def lines(s: float) -> list[list[tuple[float, float]]]:
        out = []
        for ring in service_profiles(kind):
            cl, cu = np.mean(ring, axis=0)
            dl, du = shape(np.array([s]), np.array([cl]), np.array([cu]))
            tl, tu = tucked(s, tuck, cl, cu)
            out.append([(l + float(dl[0]) + tl, u + float(du[0]) + tu) for l, u in ring])
        return out + [list(ring) for ring in extra]
    return strips(track, name, ring_s, lines, material or kit.materials["services"], True)


RAIL_POST_M = 2.0  # [FILM] about this far apart along the wide boxes' railing (film 3:08 to 3:14), ASSUMED


def fittings(sec: dict, a: float, b: float) -> list[float]:
    """Where the light fittings hang in [a, b]: one at each of the section's lights, or, for a lining
    lit by LAMPS_PER_TILE fittings to a tile, that many spread evenly over each light's tile."""
    n = LAMPS_PER_TILE.get(sec.get("skin"), 1)
    if n == 1:
        return [s for s in sec["lights"] if a <= s < b]
    spread = [s + k * TILE / n for s in sec["lights"] for k in range(-(n // 2), n - n // 2)]
    return sorted(s for s in spread if a <= s < b and sec["s0"] + 0.7 <= s < sec["s1"] - 0.7)  # clear of the ends


def build_piece(kit: Kit, track: Track, sec: dict, a: float, b: float, u0: float) -> list[bpy.types.Object]:
    """One kit along [a, b]: lining, services, ring joints, lights, hangers, wall cabinets,
    the centre wall and its piers, the bulkhead, signals, switch machines and decals. The lining
    texture is phased per light (light_segments), and the ring joints and hangers follow that
    phase, so the baked pools, flange rows and hanger glints line up. Everything that carries the
    lining's baked light is tinted with the section's film colour."""
    kind, tag, tint = sec["kit"], f"{a:.0f}", sec["tint"]
    pre = kind if kind in ("box", "wide") else "bore"
    # in this chunk, and clear of the section's ends (not the chunk's)
    inside = lambda s, margin=0.7: a <= s < b and sec["s0"] + margin <= s < sec["s1"] - margin  # noqa: E731
    lights = fittings(sec, a, b)
    segs = sec.get("segs") or light_segments(sec["lights"], sec["s0"], sec["s1"])
    shape = sec.get("shape")
    turned = sec.get("twin", True) and any(t0 - 1.0 <= sec["s0"] and sec["s1"] <= t1 + 1.0 for t0, t1 in TURNED_INSIDE)
    if turned:
        shape = turned_shape(track, kind)
    part_of = (lambda key: turned_part(kit, key)) if turned else (lambda key: kit.parts[key])  # noqa: E731
    dense = np.arange(a, b, SHAPE_STEP_M) if shape else []
    ring_s = np.unique(np.concatenate([track.path_s(a, b), dense, segs[0][(segs[0] > a) & (segs[0] < b)]]))
    if b < sec["s1"]:  # into the next piece, so no light shows between the two
        ring_s[-1] += LAP_M
    elif sec.get("runs_on"):  # into the next section of the same size
        ring_s[-1] += SECTION_LAP_M
    elif sec.get("lap_end"):  # past the plate into a smaller section (JOINT_LAP_M)
        ring_s[-1] += JOINT_LAP_M
    if a == sec["s0"] and sec.get("lap_start"):
        ring_s[0] -= JOINT_LAP_M
    mats = [tinted(kit, m, tint) for m in kit.skins[sec.get("skin", kind)]]  # skin: a SKIN_VARIANTS lining
    far = (lambda s: bay_left(s) - OTHER_TRACK) if kind == "wide" else None  # noqa: E731  the bay reaches the other track (or BAY_REACH's)
    services = kit.materials["services_lit" if sec.get("skin") in LAMPS_PER_TILE else "services"]  # lit by a row of fittings
    out = [sweep(kit, track, f"skin_{tag}", f"skin_{kind}", ring_s, mats, True, u0, segs, far, shape),
           shaped_services(kit, track, f"services_{tag}", f"{'lit' if sec.get('skin') in LAMPS_PER_TILE else ''}{kind}", ring_s, shape,
                           (), services, [polygon(-BOX_LEFT + 0.10, WALK_TOP + 1.0, 0.022)] if kind == "wide" else ()) if turned else
           shaped_services(kit, track, f"services_{tag}", kind, ring_s, shape, sec.get("tuck", ())) if shape else
           sweep(kit, track, f"services_{tag}", f"services_{'lit' if sec.get('skin') in LAMPS_PER_TILE else ''}{kind}", ring_s, services, False)]
    if kind == "box" and sec.get("twin", True):  # our own track's box only: the list is in our arclength
        for t0, t1 in HAUNCHED_BOXES:
            lo, hi = max(a, t0), min(b, t1)
            if hi - lo > MIN_PIECE_M:
                rings = np.unique(np.concatenate([[lo, hi], ring_s[(ring_s > lo) & (ring_s < hi)]]))
                out += [sweep(kit, track, f"{side}_{tag}", f"skin_{side}", rings, mats, True, u0, segs, None, shape if turned else None)
                        for side in ("haunchleft", "haunchright")]
    if lights:
        out.append(placed(kit, track, f"lights_{tag}", part_of("box_light" if turned else f"{pre}_light"), lights, a, b))  # turned: on the right wall
    if sec.get("skin") == "peninsula_wide" and sec.get("railing", True):  # the pipe railing between the tracks
        rails = lambda s: [polygon(RAIL_LEFT, WALK_TOP + up, 0.025) for up in RAIL_UP]  # noqa: E731
        out.append(strips(track, f"railing_{tag}", ring_s, rails, services, True))
        posts = [s for s in np.arange(math.ceil(a / RAIL_POST_M) * RAIL_POST_M, b, RAIL_POST_M) if inside(s)]
        if posts:
            out.append(placed(kit, track, f"posts_{tag}", kit.parts["rail_post"], posts, a, b))
    if kind == "steel":
        joints = [k * RING for k in range(math.ceil(a / RING), math.floor(b / RING) + 1)]
        rows = [round(tile_phase(s, segs) * TILE_RINGS) % TILE_RINGS / TILE_RINGS for s in joints]
        out.append(placed(kit, track, f"fins_{tag}", kit.parts["fin"], joints, a, b, rows))
        out[-1].data.materials[0] = tinted(kit, out[-1].data.materials[0], tint)
        if sec.get("landmarks", True) and inside(BULKHEAD_S):  # landmarks are on this track's arclength
            out.append(placed(kit, track, f"bulkhead_{tag}", kit.parts["bulkhead"], [BULKHEAD_S], a, b))
    if pre == "bore":  # hangers on ring centres 0, 4, 8, ... of the tile, as in the bake
        centres = [ring_centre(a) + k * RING for k in range(int((b - a) / RING) + 2)]
        hang = [s for s in centres if inside(s) and round(tile_phase(s, segs) * TILE_RINGS - 0.5) % 4 == 0]
        if hang:
            out.append(placed(kit, track, f"hangers_{tag}", kit.parts["bore_bracket"], hang, a, b))
    # The other track's box, over the part of [a, b] listed: TWIN_BOX is in our arclength, so only our own
    # track's pieces draw it (the other track's did too, at the same numbers along its own
    # line, and put a wall across our track at s 10103).
    for t0, t1 in TWIN_BOX if kind == "box" and sec.get("twin", True) else []:
        lo, hi = max(a, t0), min(b, t1)
        if hi - lo > MIN_PIECE_M:
            # The box lining with its own lamps, beside ours: the 2025 Cab Cam southbound
            # (75uZBphGvhE) shows the other track's boxes lit from their left wall all the way down the
            # Peninsula. tunnel_geometry.along_profile puts the baked pools on that wall.
            rings = np.unique(np.concatenate([track.path_s(lo, hi), segs[0][(segs[0] > lo) & (segs[0] < hi)]]))
            if hi < t1:
                rings[-1] += SECTION_LAP_M if hi == sec["s1"] and sec.get("runs_on") else LAP_M
            out.append(sweep(kit, track, f"twin_{lo:.0f}", "skin_twin", rings, mats, True, u0, segs,
                             lambda q: np.array([far_left(v) for v in np.atleast_1d(q)]) - OTHER_TRACK))
            out.append(strips(track, f"twin_services_{lo:.0f}", track.path_s(lo, hi), twin_pipes, services, True))
            if here := [s for s in lights if lo <= s < hi]:
                out.append(placed(kit, track, f"twin_lights_{lo:.0f}", kit.parts["twin_light"], here, lo, hi))
    if kind == "wide":
        for part in PART_ALONG:
            here = [s + PART_ALONG[part] / 2 for s, p in CENTRE_WALL if p == part and inside(s, 0)]  # bent on past b if it must
            if here:
                out.append(placed(kit, track, f"{part}_{tag}", kit.parts[part], here, a, b))
                out[-1].data.materials[0] = tinted(kit, kit.materials["portal"], brighter(tint, WHITE_PAINT))
        out += yard_box(kit, track, a, b, mats, u0, segs, lights, tint)
    for kind_of, name_of in (("signal", "signal"), ("switch", "switch_machine")):
        here = [s for s in (landmarks(kind_of) if sec.get("landmarks", True) else None) or [] if inside(s)]
        if here and pre != "bore":
            out.append(placed(kit, track, f"{name_of}_{tag}", part_of(name_of), here, a, b))
    if stains := decals(track, kind, a, b, tinted(kit, kit.materials["decals"], tint), f"decals_{tag}", far, shape):
        out.append(stains)
    return out


def yard_shape(s: np.ndarray, left: np.ndarray, up: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """sweep's shape for the yard box: the twin box's near wall (BOX_LEFT + 0.05) moved to the yard box's near wall,
    its far wall (OTHER_TRACK + BOX_LEFT) to the yard box's far one."""
    walls = np.array([yard_walls(float(v)) for v in s])
    far = left >= OTHER_TRACK + BOX_LEFT - 1e-6
    out = np.where(far, walls[:, 2] - (OTHER_TRACK + BOX_LEFT), walls[:, 0] - (BOX_LEFT + 0.05))
    return out, np.zeros_like(out)


def yard_box(kit: Kit, track: Track, a: float, b: float, mats: list, u0: float, segs: tuple, lights: list[float],
             tint) -> list[bpy.types.Object]:
    """The yard box beside a wide hall over [a, b] (YARD_HALLS): its lining, a row of columns down its middle
    and the hall's lamps on its near wall."""
    out, half = [], (PIER_LEFT - PIER_RIGHT) / 2 + 0.04  # the column's plinth stands 4 cm proud
    for h0, h1, *_ in YARD_HALLS:
        lo, hi = max(a, h0), min(b, h1)
        if hi - lo <= MIN_PIECE_M:
            continue
        rings = np.unique(np.concatenate([track.path_s(lo, hi), segs[0][(segs[0] > lo) & (segs[0] < hi)]]))
        rings[-1] += LAP_M if hi < h1 else 0.0
        for s in rings:
            (near, far), (wall, mid, _) = yard_hall(float(s)), yard_walls(float(s))
            assert wall + CAR_HALF_M <= near <= mid - half - CAR_HALF_M and far >= mid + half + CAR_HALF_M, \
                f"the yard box at s {s:.1f} stands in a train's way (wall {wall:.2f}, tracks {near:.2f} {far:.2f}, columns {mid:.2f})"
        out.append(sweep(kit, track, f"yard_{lo:.0f}", "skin_twin", rings, mats, True, u0, segs, None, yard_shape))
        columns = h0 + YARD_COLUMN_PITCH_M * (np.arange(int((h1 - h0) // YARD_COLUMN_PITCH_M)) + 0.5)
        if here := [float(s) for s in columns if lo <= s < hi]:
            out.append(placed(kit, track, f"yard_columns_{lo:.0f}", kit.parts["column"], here, lo, hi,
                              l_offsets=[yard_walls(s)[1] - (PIER_LEFT + PIER_RIGHT) / 2 for s in here]))
            out[-1].data.materials[0] = tinted(kit, kit.materials["portal"], tint)
        if here := [s for s in lights if lo <= s < hi]:
            out.append(placed(kit, track, f"yard_lights_{lo:.0f}", kit.parts["twin_light"], here, lo, hi,
                              l_offsets=[yard_walls(s)[0] - (BOX_LEFT + 0.05) for s in here]))
    return out


def join(objs: list[bpy.types.Object], name: str) -> bpy.types.Object:
    for o in objs[1:]:  # bake the differing origins into the meshes before joining
        o.data.transform(Matrix.Translation(o.location - objs[0].location))
        o.location = objs[0].location
    if len(objs) > 1:
        with bpy.context.temp_override(active_object=objs[0], selected_editable_objects=objs, selected_objects=objs):
            bpy.ops.object.join()
    objs[0].name = objs[0].data.name = name
    return objs[0]


def dark_mouths(sections: list[dict]) -> list[dict]:
    """Sections cut at the DARK_MOUTHS edges, the pieces inside darkened (main track only)."""
    out = []
    for sec in sections:
        cuts = sorted({sec["s0"], sec["s1"], *[v for g in DARK_MOUTHS for v in g if sec["s0"] < v < sec["s1"]]})
        for a, b in zip(cuts, cuts[1:]):
            dark = any(g0 <= (a + b) / 2 < g1 for g0, g1 in DARK_MOUTHS)
            out.append({**sec, "s0": a, "s1": b, **({"tint": tuple(c * DARK_MOUTH_TINT for c in sec["tint"])} if dark else {})})
    return out


def build_all(kit: Kit, track: Track, sections: list[dict], name: str = "tunnel", s_main=None) -> list[bpy.types.Object]:
    """Every section in 250 m chunks named <name>_s<s0>_s<s1>, with the headwalls where the section
    changes size and an end plate wherever the kit stops at a station, so the tunnel's outside never
    shows from the station. For the other track (s_main given: its arclength -> this track's), the
    film's landmarks are left out and each chunk's s0 and s1 extras are on the player's track, which
    is what the sim culls by."""
    main = s_main is None
    listed = landmarks("wall_light") if main else None
    to_main = s_main or (lambda s: s)  # noqa: E731
    if main:
        sections = dark_mouths(sections)
    for sec in sections:
        sec["lights"] = [s for s in section_lights(sec, listed) if not any(a <= float(to_main(s)) < b for a, b in DARK_MOUTHS)]
        sec["segs"] = light_segments(sec["lights"], sec["s0"], sec["s1"])
        sec["twin"] = main
        if sec.get("shape"):  # it is given in our arclength
            sec["shape"] = lambda q, l, u, at=sec["shape"]: at(to_main(q), l, u)
    for prev, nxt in zip(sections, sections[1:]):
        prev["runs_on"] = prev["kit"] == nxt["kit"] and abs(prev["s1"] - nxt["s0"]) < 0.5
        if abs(prev["s1"] - nxt["s0"]) < 0.5:  # a headwall plate stands here when the sizes differ: the bigger runs past it
            prev["lap_end"], nxt["lap_start"] = SIZE[prev["kit"]] > SIZE[nxt["kit"]], SIZE[nxt["kit"]] > SIZE[prev["kit"]]
    beside = lambda s: None if main else float(to_main(s))  # noqa: E731
    ends = []  # (s, kit, tint) where a section meets nothing (a station gap or the end of the line)
    for i, sec in enumerate(sections):
        if i == 0 or abs(sections[i - 1]["s1"] - sec["s0"]) > 0.5:
            ends.append((sec["s0"], sec["kit"], sec["tint"]))
        if i + 1 == len(sections) or abs(sections[i + 1]["s0"] - sec["s1"]) > 0.5:
            ends.append((sec["s1"], sec["kit"], sec["tint"]))
    chunks = []
    edges = np.arange(math.floor(track.s[0] / CHUNK_M) * CHUNK_M, track.s[-1] + CHUNK_M, CHUNK_M)  # on the 250 m grid, s may start below 0
    for c0, c1 in zip(edges, edges[1:]):
        parts = []
        for sec in sections:
            a, b = max(sec["s0"], c0), min(sec["s1"], c1)
            if b - a > MIN_PIECE_M:
                parts += build_piece(kit, track, sec, a, b, math.floor(c0 / TILE))
                parts += cover(kit, track, sec, a, b, to_main, main) if HEADWALL_PORTALS else []
        for prev, nxt in zip(sections, sections[1:]):  # a headwall where the section changes size
            sizes = sorted([prev["kit"], nxt["kit"]], key=SIZE.get)
            if abs(prev["s1"] - nxt["s0"]) < 0.5 and c0 <= nxt["s0"] < c1 and SIZE[sizes[0]] != SIZE[sizes[1]]:
                parts.append(portal(kit, track, nxt["s0"], *sizes, tinted(kit, kit.materials["portal"], nxt["tint"]), beside(nxt["s0"])))
        # The other track's only boxes are those at its own mouths, so they get a headwall as ours do.
        for s, kind, tint in ends:  # the plate round the opening where the kit meets a station's own tunnel stub, or a headwall at a portal
            if c0 <= s < c1 or (s == track.s[-1] and c0 < s <= c1):
                outer = ("headwall_wide" if kind == "wide" else "headwall") if HEADWALL_PORTALS and (main or kind == "box") and daylight(track, s) \
                    else ("wide" if kind == "wide" else "box")
                face = headwall(kit, float(to_main(s))) if open_mouth(track, s) else tinted(kit, kit.materials["portal"], tint)
                if not any(abs(float(to_main(s)) - v) < 0.5 for v in OPEN_ENDS):
                    parts.append(portal(kit, track, s, kind, outer, face, beside(s)))
        if main:
            for t0, t1 in OWN_BOX:  # at the end away from the mouth
                # the end nearer the daylight mouth stays open: a short box (Oakland's 10 m square piece) has both ends
                # within MOUTH_M of it, which put the wall in the face before the pocket track
                end = t0 + LAP_M if open_mouth(track, t1) and to_mouth(track, t1) <= to_mouth(track, t0) else t1 - LAP_M
                parts += [dead_end(kit, track, end, sections[0]["tint"])] if c0 <= end < c1 else []
            parts += [dead_end(kit, track, t0 + LAP_M, sections[0]["tint"]) for t0 in DEAD_ENDS if c0 <= t0 < c1]
        if parts:
            lo, hi = (float(c0), float(min(c1, track.s[-1]))) if main else \
                (float(np.min(s_main(np.linspace(c0, c1, 50)))), float(np.max(s_main(np.linspace(c0, c1, 50)))))
            obj = join(parts, f"{name}_s{round(lo):05d}_s{round(hi):05d}")
            obj["s0"], obj["s1"] = lo, hi
            chunks.append(obj)
            for me in [m for m in bpy.data.meshes if m.users == 0 and not m.use_fake_user]:
                bpy.data.meshes.remove(me)
    return chunks
