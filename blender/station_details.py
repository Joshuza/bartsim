"""Detail pieces that the stations share, so a station reads as built rather than boxed in.

Imported by blender/build_station_<name>.py; needs Blender (bpy). Built from station_kit's
vocabulary and in its station frame (s along the track, l left of the track centre, u up from
the top of rail). Repeated pieces are modelled once and repeated with an Array modifier; the
kit realizes them before the bake, because every copy needs its own lightmap texels.

What is here:
  coping            the platform edge's face with its chamfered nosing and the lip under it.
  trackbed          the concrete trackbed under the station's track, so the station's light is
                    baked onto it (the track model's own slab is lit by the headlight alone).
  refuge_conduits   conduits on the back wall of the refuge under the platform edge, on clamps.
  trapeze_conduits  conduits hung under the trackway ceiling on trapeze hangers (two rods and
                    a strut channel), the most common fitting over BART's station tracks.
  wall_conduits     conduits run along a wall on strut channel clamps.
  stone_panels      a wall face of slabs with chamfered edges and dark joints between them
                    (granite end walls, panelled walls).
  fluorescent       a run of surface-mounted fluorescent fittings: a housing with chamfered
                    sides and a lit diffuser.
  panel_wall        a trackway wall of enamel or stone panels laid as stone_panels, phased to the
                    texture so its drawn joints meet the real ones.
  map_case, slab_bench
                    a framed display case and a stone bench, as the photos show on the platforms.

Sources, as tags next to the numbers:
  [PHOTO]  Commons photos listed in each station's sources.csv; the conduits and hangers are
           in Civic Center's January 2026 photo and in stopped film frames at every station.
  [BFS]    BART Facilities Standards, Criteria, Architecture, Passenger Stations, release R3.0
           (January 2013), https://www.bart.gov/sites/default/files/docs/Criteria%20-%20Architecture%20-%20Passenger%20Stations.pdf :
           5.4.G an emergency refuge under the platform edge with the platform cantilevered over
           it; 14.3.2.A a spray-applied acoustic coating on the underside of that overhang.
  [STRUT]  Unistrut P1000 channel, 1 5/8 in by 1 5/8 in, 12 gauge:
           https://unistrutstore.com/1-58-metal-framing/unistrut-channel/p1000/unistrut-p1000.html
  [RMC]    rigid metal conduit outside diameters by trade size (2 in 2.374, 3 in 3.500, 4 in
           4.500 in), ABB Thomas & Betts imperial dimensions catalogue:
           https://tnb.ca.abb.com/en/pdf-catalogues/fittings-and-conduit-systems/commercial-grade-fittings/Imperial-dimensions.pdf
  [T8]     a 4 ft fluorescent fitting: the F32T8 lamp is 48 in nominal (47.7 to 47.8 in overall),
           1 in across, TCP data sheet https://elliottelectric.com/Media/31032841-TCP
  [ASSUMED] not found in a source: a size chosen to look right from the cab.

Check (no Blender needed): python3 blender/station_details.py
"""
from __future__ import annotations

import math
from pathlib import Path

try:
    import bpy  # noqa: F401  (station_kit needs it; imported here so a missing Blender fails early)
except ImportError:  # the self-check below runs in plain Python
    bpy = None

import station_kit as K
from station_kit import FT, IN

STRUT = 1.625 * IN  # [STRUT] Unistrut P1000, 41 mm square
ROD_R = 0.008  # [ASSUMED] 5/8 in threaded rod for trapeze hangers; no BART or catalogue figure found for these
CONDUIT_R = {2: 2.374 * IN / 2, 3: 3.5 * IN / 2, 4: 4.5 * IN / 2}  # [RMC] rigid conduit outside radius by trade size


# JPEG quality for a station's images in its .glb (station_kit.export_glb). Measured on a Powell
# lightmap: quality 75 is 32 % smaller than the default 85 (104 KB against 153 KB) at
# 39 dB PSNR, which soft baked light hides; the lightmaps are most of each station's download.
JPEG_QUALITY = 75


def coping_profile(edge: float, top: float, bottom: float, chamfer: float = 0.02, lip: float = 0.03) -> list[K.LU]:
    """(l, u) points of the platform edge from the walking surface down its face: a chamfered
    nosing, the face, and a small lip set back under it where the cantilevered slab ends [BFS 5.4.G];
    the chamfer and lip sizes are [ASSUMED]."""
    return [(edge + chamfer, top), (edge, top - chamfer), (edge, bottom + lip), (edge + lip, bottom)]


def coping(st: K.Station, name: str, s: tuple[float, float], edge: float, top: float, bottom: float, mat,
           toward: K.LU = (0.5, 2.0), tile: tuple[float, float] = (2.0, 2.0)) -> "bpy.types.Object":
    """The platform edge's face as a profiled sweep, in place of a flat sheet."""
    return K.sweep(st, name, coping_profile(edge, top, bottom), *s, mat, toward, tile=tile)


# The direct fixation slab of blender/build_track.py (slab_section): a flat invert with a concrete
# plinth under each rail. Copied, since build_track runs its build when imported.
TRACK_RAIL_X = 66 * IN / 2 + 2.65625 * IN / 2  # gauge 5 ft 6 in, measured between the rail heads' inner faces
TRACK_PLINTH_W, TRACK_PLINTH_TOP, TRACK_INVERT = 0.70, -6.8125 * IN - 0.04, -0.42
TRACKBED_LIFT = 0.006  # drawn this far over the track model's slab, so the baked copy is the one seen


def trackbed_profile(l_from: float, l_to: float, floor: float) -> list[K.LU]:
    """(l, u) points across the floor from l_from to l_to, over the plinths under both rails,
    every face TRACKBED_LIFT outside the track model's own slab."""
    up = max(floor, TRACK_INVERT) + TRACKBED_LIFT
    top = TRACK_PLINTH_TOP + TRACKBED_LIFT
    outer, inner = TRACK_RAIL_X + TRACK_PLINTH_W / 2 + TRACKBED_LIFT, TRACK_RAIL_X - TRACK_PLINTH_W / 2 - TRACKBED_LIFT
    plinths = [(-outer, up), (-outer, top), (-inner, top), (-inner, up), (inner, up), (inner, top), (outer, top), (outer, up)]
    return [(l_from, up)] + plinths + [(l_to, up)]


BED_PICTURES = Path(__file__).resolve().parent.parent / "data" / "tunnel_kit" / "tex" / "track"
BED_TILE_M = 4.0  # the picture is 4 m wide and repeats every 4 m along the track (proc_track.py TILE_M)


def bed_picture(level: int) -> Path:
    """The subway floor's picture for a station that bakes its own floor. level: its mean brightness in
    thousandths, one of proc_track.py's STATION_LEVELS."""
    path = BED_PICTURES / f"trackbed_station_{level:03d}.jpg"
    if not path.exists():
        raise FileNotFoundError(f"{path}: add {level} to STATION_LEVELS in proc_track.py and run procedural_textures.py track")
    return path


def bed_uv(s: float, l: float) -> tuple[float, float]:
    """Where a floor point lies in that picture: its middle on the track's middle, its height along the track."""
    return 0.5 + l / BED_TILE_M, s / BED_TILE_M


def lay_bed_picture(st: K.Station, obj: "bpy.types.Object") -> "bpy.types.Object":
    """Puts the picture's drain line and dirt where they belong on a floor piece. Call it before the piece is mirrored."""
    uv = obj.data.uv_layers["UVMap"].data
    for loop in obj.data.loops:
        co = obj.data.vertices[loop.vertex_index].co
        uv[loop.index].uv = bed_uv(co.x + st.s0, co.y)
    return obj


def trackbed(st: K.Station, name: str, s: tuple[float, float], l: tuple[float, float], floor: float, mat,
             toward: K.LU = (0.0, 3.0), picture: bool = False) -> "bpy.types.Object":
    """The trackway floor from l[0] to l[1] with the track's slab and plinths in it, in a lit material.
    The 2025 Cab Cam shows the slab and fasteners clearly in station light. picture: mat shows bed_picture(), which has to lie just so across the track."""
    obj = K.sweep(st, name, trackbed_profile(l[0], l[1], floor), *s, mat, toward, tile=(2.0, 2.0))
    return lay_bed_picture(st, obj) if picture else obj


def refuge_conduits(st: K.Station, name: str, s: tuple[float, float], wall: float, us: tuple[float, ...], mat, clamp_mat,
                    radius: float = CONDUIT_R[3], pitch: float = 3.0) -> list:
    """Conduits along the back wall of the refuge under the platform [BFS 5.4.G] (wall at l = wall,
    facing the track), held by strut clamps every pitch metres. The refuge is in deep shadow in
    every stopped film frame, so the number of conduits, their heights and the clamp spacing are
    [ASSUMED]; they give the refuge the depth the film shows instead of a flat dark wall."""
    return wall_conduits(st, name, s, wall, us, mat, clamp_mat, radius, pitch, side=-1)


def wall_conduits(st: K.Station, name: str, s: tuple[float, float], wall: float, us: tuple[float, ...], mat, clamp_mat,
                  radius: float = CONDUIT_R[2], pitch: float = 2.4, side: int = 1) -> list:
    """Conduits at heights us along a wall face at l = wall, standing off it on vertical strut
    channels every pitch metres. side: +1 if the wall is on the right of the track (conduits at
    larger l than the wall), -1 if on the left."""
    off = side * (STRUT + radius)
    pipes = [K.pipe(st, f"{name}_{i}", [(st.x(s[0]), wall + off, u), (st.x(s[1]), wall + off, u)], radius, mat)
             for i, u in enumerate(us)]
    lo, hi = min(us) - radius - 0.06, max(us) + radius + 0.06
    a = s[0] + pitch / 2
    strut = K.box(st, f"{name}_struts", (a - STRUT / 2, a + STRUT / 2), sorted((wall, wall + side * STRUT)), (lo, hi), clamp_mat, drop="z-")
    count = max(1, int((s[1] - a) / pitch) + 1)
    return pipes + [K.array(strut, count, pitch)]


def trapeze_conduits(st: K.Station, name: str, s: tuple[float, float], l: tuple[float, float], ceiling: float, u: float,
                     conduits: tuple[float, ...], mat, hanger_mat, radius: float = CONDUIT_R[4], pitch: float = 3.0) -> list:
    """Conduits along the track hung from the ceiling: every pitch metres a strut channel across
    l[0]..l[1] at height u, hung on two threaded rods from the ceiling, and the conduits (at the l
    values in conduits) lying on the channels [PHOTO Civic Center 2026, film frames at the portals]."""
    a = s[0] + pitch / 2
    count = max(1, int((s[1] - a) / pitch) + 1)
    bar = K.box(st, f"{name}_strut", (a - STRUT / 2, a + STRUT / 2), l, (u - STRUT, u), hanger_mat)
    out = [K.array(bar, count, pitch)]
    for j, rod_l in enumerate((l[0] + 0.05, l[1] - 0.05)):
        out.append(K.array(K.cylinder(st, f"{name}_rod_{j}", a, rod_l, (u - STRUT, ceiling), ROD_R, hanger_mat, 6), count, pitch))
    out += [K.pipe(st, f"{name}_{i}", [(st.x(s[0]), cl, u + radius), (st.x(s[1]), cl, u + radius)], radius, mat)
            for i, cl in enumerate(conduits)]
    return out


def stone_panels(st: K.Station, name: str, plane: str, at: float, a: tuple[float, float], b: tuple[float, float],
                 size: tuple[float, float], mat, joint_mat, chamfer: float = 0.006, joint: float = 0.006,
                 facing: int = -1, segments: int = 1, depth: float = 0.03, pitch: float | None = None,
                 uv_u: tuple[float, float] = (0.0, 1.0)) -> list:
    """A wall of stone slabs: the face at `at` on `plane` ('l' for a wall along the track, 's' for
    a wall across it), spanning a (along the wall's first axis: s for an 'l' wall, l for an 's' wall)
    and b (u), in slabs of `size` with a chamfer on every edge and a dark joint behind them.
    facing: the side the face looks to along the plane's normal (-1 towards smaller l or s).
    segments > 1 rounds the slab edges instead of chamfering them; depth: how far the slab stands
    proud of its joint. pitch (default: the slab width) and uv_u (the part of the texture across one
    slab) let a texture that holds two panels be laid on alternate slabs: call twice, each with
    pitch two slabs wide, one showing the texture's left half and one its right."""
    w, h = size
    step = pitch or w
    n_a, n_b = max(1, round((a[1] - a[0]) / step)), max(1, round((b[1] - b[0]) / h))
    if pitch is None:
        w = step = (a[1] - a[0]) / n_a
    h = (b[1] - b[0]) / n_b
    front, back = at + facing * depth, at
    slab_a, slab_b = (a[0] + joint / 2, a[0] + w - joint / 2), (b[0] + joint / 2, b[0] + h - joint / 2)
    thick = tuple(sorted((back, front)))
    if plane == "l":
        slab = K.box(st, f"{name}_slab", slab_a, thick, slab_b, mat, (w, h), drop="y+" if facing < 0 else "y-")
        # a sweep, not a box: its faces end every 10 m, so a long wall is cut into chunks cleanly
        backing = K.sweep(st, f"{name}_joints", [(back, b[0]), (back, b[1])], *a, joint_mat, (back + facing, (b[0] + b[1]) / 2))
        axis_a = 0
    else:
        slab = K.box(st, f"{name}_slab", thick, slab_a, slab_b, mat, (w, h), drop="x+" if facing < 0 else "x-")
        backing = K.box(st, f"{name}_joints", tuple(sorted((back, back + facing * 0.002))), a, b, joint_mat, drop="x+" if facing < 0 else "x-")
        axis_a = 1
    one_slab_uv(slab, 1 - axis_a, uv_u)
    K.bevelled(slab, chamfer, segments)
    K.array(slab, n_a, step, axis=axis_a)
    K.array(slab, n_b, h, axis=2)
    return [slab, backing]


def panel_wall(st: K.Station, name: str, wall: float, s: tuple[float, float], u: tuple[float, float], panel_w: float,
               joint_s: float, per_texture: int, mat, joint_mat, toward: K.LU, facing: int = 1, joint: float = 0.03,
               round_r: float = 0.03, depth: float = 0.04) -> list:
    """A trackway wall of panels from s[0] to s[1] between heights u, whose texture holds per_texture
    panels laid from joint_s on (as the old flat sweeps had it, so nothing on the wall moves): each
    panel becomes a slab with rounded edges proud of a dark joint, and the part-panels at either end
    stay a flat sweep. The slab faces are at l = wall; the joints are depth behind them."""
    tile = per_texture * panel_w
    first = joint_s - panel_w * math.floor((joint_s - s[0]) / panel_w)  # the first whole panel's start
    n = math.floor((s[1] - first) / panel_w)
    last = first + n * panel_w
    out = [K.sweep(st, f"{name}_end_{k}", [(wall, u[0]), (wall, u[1])], a, b, mat, toward, tile=(tile, u[1] - u[0]), s_origin=joint_s)
           for k, (a, b) in enumerate(((s[0], first), (last, s[1]))) if b - a > 0.01]
    for k in range(per_texture):  # every per_texture-th panel shows the same part of the texture
        start = first + k * panel_w
        phase = round((start - joint_s) / panel_w) % per_texture
        count = len(range(k, n, per_texture))
        if count == 0:
            continue
        out += stone_panels(st, f"{name}_{k}", "l", wall - facing * depth, (start, start + count * tile), u, (panel_w, u[1] - u[0]),
                            mat, joint_mat, chamfer=round_r, joint=joint, facing=facing, segments=3, depth=depth, pitch=tile,
                            uv_u=(phase / per_texture, (phase + 1) / per_texture))
    return out


def one_slab_uv(obj: "bpy.types.Object", axis: int, uv_u: tuple[float, float] = (0.0, 1.0)) -> None:
    """Map a slab's face (the faces whose normal is along axis, 0 for s, 1 for l) onto uv_u across
    and 0..1 up: with the slab's size as the tile, every arrayed copy then shows the texture once,
    joint to joint, so a texture cut from one panel (as Civic Center's is) meets the real joints."""
    mesh = obj.data
    loops = [i for p in mesh.polygons if abs(p.normal[axis]) > 0.9 for i in p.loop_indices]
    uv = mesh.uv_layers[0].data
    us, vs = [uv[i].uv[0] for i in loops], [uv[i].uv[1] for i in loops]
    u0, v0, span = min(us), min(vs), max(us) - min(us)
    for i in loops:
        u, v = uv[i].uv
        uv[i].uv = (uv_u[0] + (u - u0) / span * (uv_u[1] - uv_u[0]), (v - v0) / (max(vs) - v0))


def fluorescent(st: K.Station, name: str, s: tuple[float, float], l: float, u: float, housing, diffuser,
                length: float = 1.22, pitch: float = 1.25, width: float = 0.16, depth: float = 0.09,
                hanging: float = 0.0, rod_mat=None) -> list:
    """A row of surface or pendant fluorescent fittings centred on l, their tops at u: a steel housing
    with chamfered sides and a lit diffuser on its underside, one every pitch metres from s[0] to
    s[1] [PHOTO; the 4 ft lamp length is [T8], the housing's section is ASSUMED]. hanging > 0
    drops the fittings that far below u on two rods."""
    top = u - hanging
    half, ch = width / 2, min(0.03, depth / 3)
    outline = [(l - half + ch, top - depth), (l + half - ch, top - depth), (l + half, top - depth + ch), (l + half, top),
               (l - half, top), (l - half, top - depth + ch)]
    a = s[0] + (pitch - length) / 2
    count = max(1, int((s[1] - a) / pitch))
    body = K.prism(st, f"{name}_housing", outline, (a, a + length), housing, drop_top=hanging == 0.0)
    lens = K.box(st, f"{name}_diffuser", (a + 0.03, a + length - 0.03), (l - half + ch, l + half - ch),
                 (top - depth - 0.004, top - depth), diffuser, crisp=True, drop="z+")
    out = [K.array(body, count, pitch), K.array(lens, count, pitch)]
    if hanging > 0 and rod_mat is not None:
        for j, x in enumerate((a + 0.15, a + length - 0.15)):
            out.append(K.array(K.cylinder(st, f"{name}_rod_{j}", x, l, (top, u), 0.005, rod_mat, 6), count, pitch))
    return out


def map_case(st: K.Station, name: str, s: float, l: float, u: tuple[float, float], width: float, frame, poster,
             uv: tuple[float, float, float, float] = (0.0, 0.0, 1.0, 1.0), facing: int = -1, crisp: bool = True, proud: float = 0.001) -> list:
    """A framed display case for a system map or notice, flat on a wall at l, facing smaller l (facing
    -1) or larger l (+1): a black frame with chamfered edges round a poster [PHOTO Glen Park 2018];
    frame depth and chamfer [ASSUMED]. proud: the poster before the frame; 6 mm keeps the two from flickering."""
    t = sorted((l, l + facing * 0.06))
    out = [K.bevelled(K.box(st, f"{name}_frame", (s - width / 2, s + width / 2), t, u, frame), 0.015)]
    face = l + facing * (0.06 + proud)
    a, b = (s - width / 2 + 0.05, s + width / 2 - 0.05) if facing < 0 else (s + width / 2 - 0.05, s - width / 2 + 0.05)  # left to right for who looks at it
    out.append(K.picture(st, f"{name}_poster", (st.x(a), face, u[1] - 0.05), (b - a, 0, 0), (0, 0, -(u[1] - u[0] - 0.10)), poster, crisp, uv))
    return out


def slab_bench(st: K.Station, name: str, s: float, l: float, floor: float, length: float, mat, base_mat=None,
               along: bool = True, seat: float = 0.46, depth: float = 0.55) -> list:
    """A stone bench standing on the platform at height floor: a slab with chamfered edges on two
    set-back plinths [PHOTO]; the photos give the form, the sizes are [ASSUMED] (the BFS points to
    standard drawings that are not published). along: its length runs along the track (False: across it)."""
    half_s, half_l = (length / 2, depth / 2) if along else (depth / 2, length / 2)
    top = K.bevelled(K.box(st, f"{name}_seat", (s - half_s, s + half_s), (l - half_l, l + half_l), (floor + seat - 0.09, floor + seat), mat, (1.2, 1.2)), 0.015)
    out = [top]
    legs = (-half_s + 0.35, half_s - 0.35) if along else (-half_l + 0.35, half_l - 0.35)
    for k, d in enumerate(legs):
        ss, ll = (s + d, l) if along else (s, l + d)
        leg = K.box(st, f"{name}_plinth_{k}", (ss - (0.12 if along else half_s - 0.06), ss + (0.12 if along else half_s - 0.06)),
                    (ll - (half_l - 0.06 if along else 0.12), ll + (half_l - 0.06 if along else 0.12)), (floor, floor + seat - 0.09),
                    base_mat or mat, (1.2, 1.2), drop="z-")
        out.append(leg)
    return out


# ---------------------------------------------------------------- boarding marks for the Fleet of the Future

# Door centres of the car models (assets/train/fotf_d_car.glb and fotf_e_car.glb), measured from
# each model's origin backwards: the middle of each pair of door leaves, door_left_1a/1b to 3a/3b.
# The D car's origin is its nose face and its rear coupler face is 20.936 m behind it; the E car's
# origin is its front coupler face and its rear one 21.336 m (70 ft) behind it. The simulator
# lays the cars coupler face to coupler face (sim/src/consist.js) with the D car's nose at the
# stopping point, which is the platform's head end (sim/src/track.js stopPoint).
D_DOORS, E_DOORS = (5.490, 10.600, 15.710), (5.558, 10.668, 15.778)
D_REAR, E_LEN = 20.936, 21.336


def fotf_doors(stop_s: float, cars: int = 10) -> list[tuple[float, bool]]:
    """(s, is_middle_door) for every door of a Fleet of the Future train of `cars` cars standing
    with its nose at stop_s on straight track: a D car at the head, E cars behind it, and a D car
    turned round at the tail, as BART runs them and the simulator lays them out."""
    out = [(stop_s - d, k == 1) for k, d in enumerate(D_DOORS)]
    face = stop_s - D_REAR
    for _ in range(cars - 2):
        out += [(face - d, k == 1) for k, d in enumerate(E_DOORS)]
        face -= E_LEN
    nose = face - D_REAR  # the tail D car runs backwards: its nose is the train's tail
    out += [(nose + d, k == 1) for k, d in enumerate(D_DOORS)]
    return sorted(out)


def door_marks(stop_s: float, lo: float, hi: float) -> tuple[list[float], list[float]]:
    """Where the platform marks the doors of a stopped train: (end doors, middle doors) inside lo..hi.

    BART on its new cars (https://www.bart.gov/about/projects/cars , "Accessibility"): the first and
    third doors of each car line up with the platform's door markers, and middle door markers are
    added between them; its Accessibility Task Force minutes of 15 November 2023 add blue-edged
    "Middle Door" decals beside the warning strip for the middle doors, the easiest access for
    wheelchairs (https://www.bart.gov/sites/default/files/2023-12/BATF%2011-15-2023%20minutes.pdf).
    The marks follow a 10-car train; the tail D car of an 8-car train puts its doors within 0.33 m
    of the same marks, inside a door tile's length."""
    doors = [(s, mid) for s, mid in fotf_doors(stop_s, 10) if lo + 0.6 < s < hi - 0.6]
    return [s for s, mid in doors if not mid], [s for s, mid in doors if mid]


def stop_point(name: str) -> float:
    """Where the simulator stops a train's nose at a station: centerline.json's platform end."""
    return K.station_gap(name, 0.0)[1]


# The tops of the middle door decal's dark base, its blue edges and its words over the floor. The web copy rounds a station's points
# to steps of up to 1.5 mm, so layers that lie on one another stand 5 mm apart (pipeline/check_flicker.py).
DECAL_UP = (0.010, 0.015, 0.016)


def middle_door_decal(st: K.Station, name: str, s: float, inner: float, plat: float, base, blue, ink, font=None) -> list:
    """The blue-edged "Middle Door" decal on the platform beside the warning strip [BATF 2023-11-15,
    door_marks]; its wording is BART's from those minutes. The size (0.9 m across, 1.2 m along the
    track) are [ASSUMED]: no photo of this decal was found. The dark centre follows BART's photo of its
    earlier door-marker decal at Daly City (bart.gov/node/21896): a black gritty base about 0.11 of the
    white paint's brightness, which 0.10 against 0.90 matches. The layers stand DECAL_UP over the floor: at 3 mm they
    flickered through it from about 70 m away."""
    base_up, blue_up, words_up = DECAL_UP
    l0, l1, a, b = inner, inner + 0.9, s - 0.6, s + 0.6
    out = [K.box(st, f"{name}_base", (a, b), (l0, l1), (plat, plat + base_up), base, drop="z-")]
    for k, (e0, e1) in enumerate(((a, a + 0.10), (b - 0.10, b))):
        out.append(K.box(st, f"{name}_blue_{k}", (e0, e1), (l0, l1), (plat + base_up, plat + blue_up), blue, drop="z-"))
    t = K.text(st, f"{name}_text", "Middle Door", 0.11, ink, font=font)
    # [ASSUMED] the words run across the platform, read by someone looking along it: no photo of an installed decal was found, and the
    # BATF agenda and minutes of 15 November 2023 give its wording and blue sides only. On an island's other face K.mirrored gives
    # the words a twin that reads the right way, not a mirror image.
    t.location, t.rotation_euler = (st.x(s), (l0 + l1) / 2, plat + words_up), (0.0, 0.0, -math.pi / 2)
    out.append(t)
    return out


WAIT_UP = 0.004  # metres: the sticker's height over the floor


def waiting_zones(st: K.Station, name: str, s: float, inner: float, plat: float, picture) -> list:
    """BART's waiting-zone sticker at a door tile: a pale yellow lane with red arrows over the door tile, for riders getting off,
    between two green zones with shoe soles, laid from the warning strip into the platform. Its parts and their lengths are
    read from a 2025 walk-through still and the Cab Cam at Montgomery (blender/waiting_zone_drawn.py): the lane
    1.70 m long, centred on the door tile at s, the whole 4.54 m by 0.86 m. One flat printed picture on one quad WAIT_UP over
    the floor, with no sides and nothing stacked, so no two of its faces share a plane. Its material's name starts with decal_,
    so the game draws it as nearer the camera than the floor (sim/src/models.js liftDecals), and its picture's alpha lets the
    floor's joints show through faintly, as in the still."""
    import waiting_zone_drawn as Z
    # top left of the picture at the side away from the track; down runs toward the track, which keeps the face upward
    quad = K.picture(st, f"{name}_zone", (st.x(s - Z.LONG / 2), inner + Z.DEEP, plat + WAIT_UP), (Z.LONG, 0.0, 0.0), (0.0, -Z.DEEP, 0.0),
                     picture, crisp=False)
    return [quad]


def turned(st: K.Station, obj: "bpy.types.Object", s_mid: float, centre: float) -> "bpy.types.Object":
    """Turn obj half round, in place, about the upright line at (s_mid, centre): s goes to 2 s_mid - s and l to
    2 centre - l. An island's other face, for a train on the other track: each track's train stops at its own end of
    the platform, so its door marks are the near face's turned about the platform's middle. Mirroring them across the
    centre line left them where the near track's doors open, up to about 3 m from the other train's. Build the
    far face's marks over the reflected range of s, then turn them. Words stay readable, as a turn is no mirror image."""
    from mathutils import Matrix
    pivot = Matrix.Translation((st.x(s_mid), centre, 0.0))
    obj.matrix_basis = pivot @ Matrix.Rotation(math.pi, 4, "Z") @ pivot.inverted() @ obj.matrix_basis
    obj.name = f"{obj.name}_far"
    return obj


def island_middle(name: str) -> float:
    """The middle between an island's two stops: the near track's train stops its nose at centerline.json's
    platform end, the far track's, running the other way, at its start."""
    return sum(K.station_gap(name, 0.0)) / 2


def both_faces(st: K.Station, s: tuple[float, float], middle: float, centre: float, make) -> None:
    """Door marks on both faces of an island whose tracks run opposite ways. make(tag, (a, b)) draws one face's marks
    over a..b and returns its parts. The near face is drawn as given, the far face over the reflected range and then
    turned in place (turned), so it covers the same stretch of platform with the marks of the far track's own stop."""
    make("", s)
    for piece in make("_far", (2 * middle - s[1], 2 * middle - s[0])):
        turned(st, piece, middle, centre)


def tactile_strip(st: K.Station, name: str, s: tuple[float, float], doors: list[float], tile_len: float, l_in: float, l_out: float,
                  plat: float, yellow, black, toward: K.LU, tile_w: float) -> list:
    """The yellow warning strip from s[0] to s[1] with a dark door tile of tile_len centred on each
    of `doors`: yellow tiles three to a texture repeat, each door tile one."""
    cuts = [s[0]] + [m + d for m in doors for d in (-tile_len / 2, tile_len / 2)] + [s[1]]
    out = []
    for i, (a, b) in enumerate(zip(cuts, cuts[1:])):
        if b - a < 0.005:
            continue
        door = i % 2 == 1
        uv = dict(tile=(tile_len, tile_w), s_origin=a) if door else dict(tile=(3 * tile_w, tile_w))
        out.append(K.sweep(st, f"{name}_{i:02d}", [(l_in, plat), (l_out, plat)], a, b, black if door else yellow, toward, **uv))
    return out


def boarding_marks(st: K.Station, name: str, station_name: str, s: tuple[float, float], tile_len: float, l_in: float, l_out: float,
                   plat: float, yellow, black, toward: K.LU, font=None, stop: float | None = None, base_tone: float = 0.10) -> list:
    """Everything that marks where the doors of a stopped Fleet of the Future train open on one face of
    the platform: the warning strip with a door tile at each first and third door, a "Middle Door"
    decal beside the strip at each middle door (door_marks, middle_door_decal). The directional bars
    are laid on the finished model by pipeline/door_bars.py. l_in is the strip's inner edge. stop: the train's
    stopping point, for a line whose stations are not in centerline.json (the Red Line's). base_tone: the decal's dark base, linear;
    Market Street's white halls draw 0.10 pale, so they ask for less."""
    ends, mids = door_marks(stop_point(station_name) if stop is None else stop, *s)
    return tactile_strip(st, f"{name}_strip", s, ends, tile_len, l_in, l_out, plat, yellow, black, toward, abs(l_in - l_out)) \
        + middle_marks(st, name, mids, l_in, plat, font, base_tone)


def middle_marks(st: K.Station, name: str, mids: list[float], l_in: float, plat: float, font=None, base_tone: float = 0.10) -> list:
    """A "Middle Door" decal beside the strip at each of `mids`."""
    base = K.material("decal_dark", (base_tone, base_tone, base_tone * 1.1), 0.95)  # base to white 0.11 and matte grit, as in bart.gov/node/21896's decal photo
    blue = K.material("decal_blue", (0.04, 0.22, 0.62), 0.6)
    ink = K.material("decal_white", (0.90, 0.90, 0.88), 0.6)
    return [o for k, m in enumerate(mids) for o in middle_door_decal(st, f"{name}_middle_{k:02d}", m, l_in, plat, base, blue, ink, font)]


if __name__ == "__main__":
    # The coping profile runs down the face with the nosing on the walking side and the lip set back.
    pts = coping_profile(1.65, 1.07, 0.75)
    assert pts[0] == (1.67, 1.07) and pts[-1][1] == 0.75 and all(p[0] >= 1.65 for p in pts), pts
    assert abs(CONDUIT_R[4] - 0.05715) < 1e-6 and abs(STRUT - 0.041275) < 1e-6
    # The trackbed runs left to right, lies just over the track model's invert, and its plinths
    # stand under the rails (0.84 m out) with their tops just over the track model's plinths.
    bed = trackbed_profile(-1.8, 2.3, -0.43)
    assert [p[0] for p in bed] == sorted(p[0] for p in bed) and bed[0] == (-1.8, -0.414) and bed[-1] == (2.3, -0.414), bed
    assert abs(bed[2][1] - (TRACK_PLINTH_TOP + TRACKBED_LIFT)) < 1e-9 and bed[2][0] < -TRACK_RAIL_X < bed[3][0], bed
    assert bed_uv(8.0, 0.0) == (0.5, 2.0) and bed_uv(0.0, 2.0)[0] == 1.0
    # A 10-car train has 30 doors, one in three a middle door; consecutive doors are 5.1 to 11.1 m apart,
    # and the whole train (two D cars and eight E cars) is 212.6 m from nose to tail.
    doors = fotf_doors(1000.0)
    gaps = [b[0] - a[0] for a, b in zip(doors, doors[1:])]
    assert len(doors) == 30 and sum(m for _, m in doors) == 10 and 5.0 < min(gaps) and max(gaps) < 11.2, gaps
    assert abs(doors[-1][0] - (1000.0 - D_DOORS[0])) < 1e-9 and doors[0][0] > 1000.0 - 2 * D_REAR - 8 * E_LEN
    ends, mids = door_marks(1000.0, 780.0, 1000.5)
    assert len(ends) == 20 and len(mids) == 10
    # plan_offset: on a 600 m radius curve, a point modelled 1.69 m left of the chord's middle lands
    # 1.69 m left of the curved track (its distance from the curve's centre is R - 1.69).
    from types import SimpleNamespace
    import numpy as np
    R, ss = 600.0, np.arange(0.0, 300.0, 0.5)
    pts = np.stack([ss, R * np.sin(ss / R), R - R * np.cos(ss / R), np.zeros_like(ss)], 1)  # bends to the left
    st = SimpleNamespace(s0=0.0, pts=pts, root=SimpleNamespace(rotation_euler=SimpleNamespace(z=math.atan2(pts[-1, 2], pts[-1, 1]))),
                         at=lambda s: np.array([np.interp(s, pts[:, 0], pts[:, i]) for i in (1, 2, 3)]))
    x, y = K.plan_offset(st, np.array([150.0]), np.array([1.69]))[0]
    c, si = math.cos(st.root.rotation_euler.z), math.sin(st.root.rotation_euler.z)
    e, n = c * x - si * y, si * x + c * y
    assert abs(math.hypot(e, n - R) - (R - 1.69)) < 0.01, math.hypot(e, n - R)
    print("station_details: ok")
