"""Build the Red Line's fourteen new stations as seen from the cab, one small parametric model per
design family, and export glTF for the sim.

The layouts (which side the platform is on, how wide, which other tracks pass, ceilings, canopies,
colours) and their sources are in pipeline/red_line_stations.py; this script only builds them.
These are first versions: plain colours and simple shapes, without the photo textures and baked
lighting of the San Francisco stations (station_kit.py), so the line can be driven end to end.

Families:
  subway       a box over both tracks: walls with a coloured band, a flat or vaulted ceiling with
               lamp lines, the island platform, and the far side's track (in the subway the other
               track's rails are not in track_red_other). Lit by its own glow (kind station).
  open_island  the island under a canopy on a row of columns, any extra tracks and platforms
               beside it. Lit by the sky and sun (kind above_ground).
  aerial_side  a side platform each side with a parapet at the back and concrete canopy frames.
  hall         SFO: platforms either side of the middle track inside an enclosed hall.

Reads  assets/sf/centerline_red.json, assets/sf/centerline_red_other.json, pipeline/red_line_stations.py
Writes assets/sf/stations/red_<name>.glb and assets/sf/models.d/station_red_<name>.json per station.

Run headless (modelling only, no bake), through the heavy slot like every Blender job:
  /usr/bin/time -l /Applications/Blender.app/Contents/MacOS/Blender --background \
      --python blender/build_red_stations.py [-- --only "El Cerrito Plaza"]
"""
import json
import math
import re
import struct
import sys
from pathlib import Path

import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "pipeline"))
import red_line_stations as rls  # noqa: E402
from build_west_oakland import Builder  # noqa: E402
from tunnel_common import STATION_BOX_M, Track, arg  # noqa: E402

ROOT = HERE.parent
SF = ROOT / "assets" / "sf"
PLAT_U = 1.07                 # platform top above rail (build_west_oakland.py PLAT_U, [SRC] there)
TACTILE = 24 * 0.0254         # ADA 705: 24 in detectable warning strip (as build_west_oakland.py)
FLOOR = -0.45                 # trackway floor, just under track.glb's slab
WALL_FROM_TRACK = 2.3         # ASSUMED subway wall from the nearest track centre (car 3.2 m wide)
BAND_U = (1.6, 3.4)           # ASSUMED height of the coloured wall band ([CABCAM]: about door height)
EXTRA_TRACK_PAST_M = 40.0     # tracks the station lays run this far past the platform
COLUMN_EVERY = 9.0            # ASSUMED canopy column spacing (build_west_oakland.py COLUMN_EVERY)
SIGN_EVERY = 60.0             # ASSUMED name signs along the platform
SUBWAY_GLOW = 0.15            # ASSUMED: subway surfaces glow at this share of their colour, standing in for baked light
# (0.45 washed every wall out to flat white in the sim). Ceilings glow most and the
# trackway least, so the box keeps some shading.
LAMP_GLOW = 1.5               # lamp lines
CLEARANCE_HALF_W, CLEARANCE_UP = 1.62, 4.0  # nothing inside this box around our track (car 3.2 m wide)


def log(*a: object) -> None:
    print("[red_stations]", *a, flush=True)


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


def material(name: str, colour: tuple, glow: float = 0.0, rough: float = 0.85) -> bpy.types.Material:
    mat = bpy.data.materials.new(f"red_st_{name}")
    if mat.node_tree is None or not mat.node_tree.nodes:
        mat.use_nodes = True
    bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = (*colour, 1)
    bsdf.inputs["Roughness"].default_value = rough
    if glow > 0:
        bsdf.inputs["Emission Color"].default_value = (*colour, 1)
        bsdf.inputs["Emission Strength"].default_value = glow
    return mat


def materials(p: dict, glow: float) -> dict:
    grey = (0.55, 0.55, 0.53)
    return {"floor": material("floor", p.get("floor", grey), glow * 0.7), "tactile": material("tactile", (0.80, 0.62, 0.10), glow),
            "edge": material("edge", grey, glow * 0.5), "wall": material("wall", p.get("wall", grey), glow * 0.8),
            "band": material("band", p.get("band", grey), glow * 0.8), "ceiling": material("ceiling", p.get("ceiling_colour", grey), glow),
            "roof": material("roof", p.get("roof", grey)), "underside": material("underside", p.get("underside", grey)),
            "column": material("column", (0.60, 0.60, 0.58), glow), "bed": material("bed", (0.42, 0.41, 0.39), glow * 0.35),
            "rail": material("rail", (0.30, 0.22, 0.17), 0, 0.5), "lamp": material("lamp", (1.0, 0.97, 0.90), LAMP_GLOW),
            "sign": material("sign", (0.12, 0.12, 0.13), glow * 0.5), "sign_text": material("sign_text", (0.95, 0.95, 0.95), max(glow, 0.4)),
            "bracing": material("bracing", p.get("bracing", (0.5, 0.2, 0.15)))}


def other_offset(other: Track, s: float) -> float:
    """Metres left of our track to the other Red Line track beside s."""
    near = np.abs(other.s_main - s) < 3.0
    if not near.any():
        return 4.7
    t, left, _ = RED.frame(s)
    return float((other.xyz[near, :2].mean(0) - RED.pos(s)[:2]) @ left[:2])


# ------------------------------------------------------------ pieces

def platform(b: Builder, a: float, c: float, l0: float, l1: float, edges: tuple[bool, bool]) -> None:
    """A platform from l0 to l1 (l0 < l1); edges says which sides face a track (tactile strip and edge)."""
    x0 = l0 + (TACTILE if edges[0] else 0)
    x1 = l1 - (TACTILE if edges[1] else 0)
    b.sweep("floor", a, c, [(x1, PLAT_U), (x0, PLAT_U)], (2.0, 2.0))
    for l, x, is_edge in ((l0, x0, edges[0]), (l1, x1, edges[1])):
        if is_edge:
            b.sweep("tactile", a, c, [(x, PLAT_U), (l, PLAT_U)], (0.6, 0.6))
        b.sweep("edge", a, c, [(l, PLAT_U), (l, FLOOR)], (2.0, 1.0))


def track(b: Builder, a: float, c: float, l: float) -> None:
    """Another track the station lays: its bed and two rails (as build_west_oakland.py rails())."""
    b.sweep("bed", a, c, [(l + 1.9, -0.42), (l - 1.9, -0.42)], (1.2, 2.0))
    for x in (l + 0.873, l - 0.873):
        b.sweep("rail", a, c, [(x + 0.035, -0.17), (x + 0.035, 0), (x - 0.035, 0), (x - 0.035, -0.17)], (2.0, 0.5))


def columns(b: Builder, a: float, c: float, l: float, top: float, w: float = 0.45) -> None:
    for s in np.arange(math.ceil(a / COLUMN_EVERY) * COLUMN_EVERY, c, COLUMN_EVERY):
        b.block("column", s, (l - w / 2, l + w / 2), (PLAT_U, top), w)


def canopy(b: Builder, a: float, c: float, l0: float, l1: float, u: float) -> None:
    """A flat roof 0.4 m thick from l0 to l1 with its underside at u."""
    b.sweep("underside", a, c, [(l0, u), (l1, u)], (1.0, 1.0))
    b.sweep("roof", a, c, [(l1, u), (l1, u + 0.4), (l0, u + 0.4), (l0, u)], (2.0, 1.0))


def lamp_line(b: Builder, a: float, c: float, l: float, u: float) -> None:
    b.sweep("lamp", a, c, [(l - 0.15, u - 0.05), (l + 0.15, u - 0.05)], (1.0, 1.0))


def vault(l0: float, l1: float, spring: float, rise: float, n: int = 12) -> list[tuple[float, float]]:
    """A circular-segment ceiling from l1 to l0, springing at spring and rising by rise."""
    half = (l1 - l0) / 2
    r = (half * half + rise * rise) / (2 * rise)
    centre_u = spring + rise - r
    out = []
    for k in range(n + 1):
        x = l1 - k * (l1 - l0) / n
        out.append((x, centre_u + math.sqrt(max(r * r - (x - (l0 + half)) ** 2, 0))))
    return out


# ------------------------------------------------------------ families

def subway(b: Builder, st: dict, p: dict, a: float, c: float) -> None:
    far = max([0.0, *p["tracks"]])
    right, left = -WALL_FROM_TRACK, far + WALL_FROM_TRACK
    ceil = p["ceiling"]
    for t in p["tracks"]:
        track(b, a, c, t)
    for l0, l1 in p["platforms"]:
        platform(b, st["s_platform_start"], st["s_platform_end"], l0, l1, (True, True))
    b.sweep("bed", a, c, [(left, FLOOR), (right, FLOOR)], (2.0, 2.0))
    for l in (right, left):
        b.sweep("wall", a, c, [(l, FLOOR), (l, BAND_U[0])], (2.0, 2.0))
        b.sweep("band", a, c, [(l, BAND_U[0]), (l, BAND_U[1])], (2.0, 2.0))
        b.sweep("wall", a, c, [(l, BAND_U[1]), (l, ceil - (1.5 if p.get("vault") else 0))], (2.0, 2.0))
    if p.get("vault"):
        b.sweep("ceiling", a, c, vault(right, left, ceil - 1.5, 2.0), (2.0, 2.0))
    else:
        b.sweep("ceiling", a, c, [(left, ceil), (right, ceil)], (2.0, 2.0))
    for l0, l1 in p["platforms"]:  # [CABCAM] lamp lines along the platform edges
        for l in (l0 + 1.0, l1 - 1.0):
            lamp_line(b, st["s_platform_start"], st["s_platform_end"], l, ceil if not p.get("vault") else ceil - 0.3)
    lamp_line(b, a, c, right + 0.4, ceil - 1.6)  # over the trackway, on the right wall


def open_island(b: Builder, st: dict, p: dict, a: float, c: float, off: float) -> None:
    s0, s1 = st["s_platform_start"], st["s_platform_end"]
    for t in p["tracks"]:
        track(b, a, c, t)
    for k, (l0, l1) in enumerate(p["platforms"]):
        both = k == 0 or any(abs(l1 + rls.EDGE_M - t) < 0.5 for t in p["tracks"] + [off])
        platform(b, s0, s1, l0, l1, (True, both))
    l0, l1 = p["platforms"][0]
    c0, c1 = s0 + p["canopy"][0] * (s1 - s0), s0 + p["canopy"][1] * (s1 - s0)
    canopy(b, c0, c1, l0 + 0.2, l1 - 0.2, p["roof_u"])
    columns(b, c0, c1, (l0 + l1) / 2, p["roof_u"])
    if len(p["platforms"]) > 1:
        m0, m1 = p["platforms"][1]
        canopy(b, c0, c1, m0 + 0.2, m1 - 0.2, p["roof_u"])
        columns(b, c0, c1, (m0 + m1) / 2, p["roof_u"])
    if "bracing" in p:  # [CABCAM] MacArthur: red steel frames on the right, beside the freeway
        for s in np.arange(math.ceil(a / COLUMN_EVERY) * COLUMN_EVERY, c, COLUMN_EVERY):
            b.block("bracing", s, (-2.75, -2.45), (FLOOR, 5.0), 0.3)
        b.sweep("bracing", a, c, [(-2.45, 5.0), (-2.75, 5.0), (-2.75, 4.7), (-2.45, 4.7)], (2.0, 1.0))
    if "wall_right" in p:  # [CABCAM] Colma: a tall wall on the right
        b.sweep("wall", a, c, [(-2.6, FLOOR), (-2.6, p["wall_right"])], (2.0, 2.0))


def aerial_side(b: Builder, st: dict, p: dict, a: float, c: float, off: float) -> None:
    s0, s1 = st["s_platform_start"], st["s_platform_end"]
    sides = [(p["platforms"][0], -1)]
    if p.get("other_platform"):
        sides.append(((off + rls.EDGE_M, off + rls.EDGE_M + rls.SIDE_M), 1))
    c0, c1 = s0 + p["canopy"][0] * (s1 - s0), s0 + p["canopy"][1] * (s1 - s0)
    for (l0, l1), side in sides:
        edge, back = (l1, l0) if side < 0 else (l0, l1)
        platform(b, s0, s1, l0, l1, (side > 0, side < 0))
        b.sweep("wall", s0, s1, [(back, PLAT_U), (back, PLAT_U + 1.1), (back + side * 0.2, PLAT_U + 1.1), (back + side * 0.2, FLOOR)], (2.0, 1.0))
        # [CABCAM] f0822: a column at the back carrying a beam out over the platform, joined along the top
        columns(b, c0, c1, back - side * 0.4, p["roof_u"] + 0.5)
        reach = sorted((back - side * 0.2, edge + side * 0.5))
        for s in np.arange(math.ceil(c0 / COLUMN_EVERY) * COLUMN_EVERY, c1, COLUMN_EVERY):
            b.block("roof", s, reach, (p["roof_u"], p["roof_u"] + 0.5), 0.35)
        for l in (back - side * 0.4, edge + side * 0.7):
            b.sweep("roof", c0, c1, [(l - 0.2, p["roof_u"] + 0.5), (l + 0.2, p["roof_u"] + 0.5), (l + 0.2, p["roof_u"] + 0.9), (l - 0.2, p["roof_u"] + 0.9)], (2.0, 1.0))


def hall(b: Builder, st: dict, p: dict, a: float, c: float) -> None:
    for t in p["tracks"]:
        track(b, a, c, t)
    for l0, l1 in p["platforms"]:
        platform(b, st["s_platform_start"], st["s_platform_end"], l0, l1, (True, True))
    right, left = min(p["tracks"]) - WALL_FROM_TRACK, max(p["tracks"]) + WALL_FROM_TRACK
    b.sweep("bed", a, c, [(left, FLOOR), (right, FLOOR)], (2.0, 2.0))
    for l in (right, left):
        b.sweep("wall", a, c, [(l, FLOOR), (l, p["ceiling"])], (2.0, 2.0))
        b.sweep("band", a, c, [(l, PLAT_U), (l, PLAT_U + 2.4)], (2.0, 2.0))
    b.sweep("ceiling", a, c, [(left, p["ceiling"]), (right, p["ceiling"])], (2.0, 2.0))
    for l in (-1.5, 1.5, *[sum(x) / 2 for x in p["platforms"]]):
        lamp_line(b, a, c, l, p["ceiling"])


# ------------------------------------------------------------ signs, checks, export

def sign_spots(st: dict, p: dict, off: float) -> list[tuple[float, float, float, int]]:
    """(s, l, u, facing) for name signs: facing +1 reads from the left of the sign (toward +l)."""
    s0, s1 = st["s_platform_start"], st["s_platform_end"]
    along = np.arange(s0 + 25, s1 - 20, SIGN_EVERY)
    if p["family"] == "subway":
        return [(s, -WALL_FROM_TRACK + 0.05, 2.5, 1) for s in along]
    if p["family"] == "aerial_side":
        l0, _ = p["platforms"][0]
        return [(s, l0 + 0.6, PLAT_U + 2.6, 1) for s in along]
    l0, _ = p["platforms"][0]
    if p["family"] == "hall":
        return [(s, l0 + 1.2, PLAT_U + 2.6, -1) for s in along]
    return [(s, l0 + 1.2, PLAT_U + 2.6, -1) for s in along]


def label(st: dict) -> str:
    return st["name"].replace("San Francisco International Airport", "SFO Airport")


def signs(b: Builder, st: dict, spots: list, mats: dict) -> list:
    """Dark boards with the name in white, standing across nothing: flat on the track side."""
    texts = []
    for s, l, u, facing in spots:
        b.block("sign", s, (l - 0.03, l + 0.03), (u - 0.25, u + 0.25), max(3.2, 0.19 * len(label(st)) + 0.6))
        t, left, _ = RED.frame(s)
        curve = bpy.data.curves.new("name", "FONT")
        curve.body, curve.size, curve.align_x, curve.align_y = label(st), 0.3, "CENTER", "CENTER"
        obj = bpy.data.objects.new("name", curve)
        bpy.context.scene.collection.objects.link(obj)
        heading = math.atan2(t[1], t[0]) + (math.pi if facing > 0 else 0)  # text faces +l after the half turn
        obj.rotation_euler = (math.pi / 2, 0, heading)
        obj.location = RED.pos(s) + (l + facing * 0.04) * left + np.array([0, 0, u])
        curve.materials.append(mats["sign_text"])
        texts.append(obj)
    return texts


def join_text(obj: bpy.types.Object, texts: list, mats: dict) -> None:
    dg = bpy.context.evaluated_depsgraph_get()
    parts = []
    for o in texts:
        mesh = bpy.data.meshes.new_from_object(o.evaluated_get(dg))
        mesh.transform(o.matrix_world)
        mesh.materials.clear()
        mesh.materials.append(mats["sign_text"])
        t = bpy.data.objects.new("text", mesh)
        bpy.context.scene.collection.objects.link(t)
        parts.append(t)
        bpy.data.objects.remove(o)
    if parts:
        with bpy.context.temp_override(active_object=obj, selected_editable_objects=[obj, *parts], selected_objects=[obj, *parts]):
            bpy.ops.object.join()


def check(obj: bpy.types.Object, st: dict) -> None:
    """Nothing inside our train's clearance, and our platform edge where the doors are."""
    co = np.array([v.co for v in obj.data.vertices])
    for s in np.arange(obj["s0"], obj["s1"], 5.0):
        t, left, _ = RED.frame(s)
        rel = co - RED.pos(s)
        near = np.abs(rel @ t) < 2.5
        lat, up = rel[near] @ left, rel[near][:, 2]
        inside = (np.abs(lat) < CLEARANCE_HALF_W) & (up > 0.05) & (up < CLEARANCE_UP)
        assert not inside.any(), f"{st['name']}: {inside.sum()} vertices inside the clearance at s {s:.0f}: l, u {np.c_[lat, up][inside][:3].round(2).tolist()}"


def export(obj: bpy.types.Object, st: dict, kind: str) -> float:
    name = f"red_{slug(st['name'])}"
    path = SF / "stations" / f"{name}.glb"
    for o in bpy.context.scene.objects:
        o.select_set(o is obj)
    bpy.context.view_layer.objects.active = obj
    wanted = dict(filepath=str(path), export_format="GLB", use_selection=True, export_yup=True, export_texcoords=True,
                  export_normals=True, export_materials="EXPORT", export_extras=True, export_apply=False,
                  export_cameras=False, export_lights=False, export_animations=False)
    known = bpy.ops.export_scene.gltf.get_rna_type().properties.keys()
    bpy.ops.export_scene.gltf(**{k: v for k, v in wanted.items() if k in known})
    raw = path.read_bytes()
    gltf = json.loads(raw[20:20 + struct.unpack_from("<I", raw, 12)[0]])
    assert all("s0" in n.get("extras", {}) for n in gltf["nodes"]), "the station lost its s0/s1 extras"
    (SF / "models.d" / f"station_{name}.json").write_text(json.dumps(
        {"url": f"sf/stations/{name}.glb", "kind": kind, "route": "red", "name": st["name"], "s0": obj["s0"], "s1": obj["s1"]}, indent=1) + "\n")
    return len(raw) / 1e6


def build(st: dict, p: dict, other: Track) -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    lit_by_glow = p["family"] in ("subway", "hall") and not p.get("daylight")
    mats = materials(p, SUBWAY_GLOW if lit_by_glow else 0.0)
    b = Builder(RED, mats)
    a = st["s_platform_start"] - (STATION_BOX_M if p["family"] in ("subway", "hall") else EXTRA_TRACK_PAST_M)
    c = st["s_platform_end"] + (STATION_BOX_M if p["family"] in ("subway", "hall") else EXTRA_TRACK_PAST_M)
    if p["family"] == "hall":
        a = max(a, float(RED.s[0]))  # SFO ends at the bumper
    off = other_offset(other, st["s_center"])
    {"subway": lambda: subway(b, st, p, a, c), "hall": lambda: hall(b, st, p, a, c),
     "open_island": lambda: open_island(b, st, p, a, c, off), "aerial_side": lambda: aerial_side(b, st, p, a, c, off)}[p["family"]]()
    texts = signs(b, st, sign_spots(st, p, off), mats)
    obj = b.finish(f"station_red_{slug(st['name'])}_s{round(a):06d}_s{round(c):06d}")
    join_text(obj, texts, mats)
    obj["s0"], obj["s1"] = float(a), float(c)
    check(obj, st)
    tris = sum(len(f.vertices) - 2 for f in obj.data.polygons)
    mb = export(obj, st, "station" if lit_by_glow else "above_ground")
    log(f"{st['name']}: {p['family']}, s {a:.0f} to {c:.0f}, {tris:,} triangles, {mb:.2f} MB")


RED = Track.load(SF / "centerline_red.json")
# stations rebuilt to the San Francisco standard by their own script, which writes the same file names
OWN_BUILDER = {"12th Street / Oakland City Center": "build_station_red_oakland.py", "19th Street Oakland": "build_station_red_oakland.py",
               "MacArthur": "build_station_macarthur.py", "Daly City": "build_station_daly_city.py", "Colma": "build_station_colma.py",
               "South San Francisco": "build_station_south_san_francisco.py",
               "San Bruno": "build_station_san_bruno.py", "San Francisco International Airport": "build_station_sfo.py",
               "Downtown Berkeley": "build_station_downtown_berkeley.py", "Ashby": "build_station_ashby.py",
               "Richmond": "build_station_richmond.py", "North Berkeley": "build_station_north_berkeley.py",
               "El Cerrito Plaza": "build_station_el_cerrito.py", "El Cerrito Del Norte": "build_station_el_cerrito.py"}


def main() -> None:
    other = Track.load(SF / "centerline_red_other.json")
    other.s_main = np.array(other.data["points"])[:, 4]
    only = arg("--only")
    (SF / "stations").mkdir(exist_ok=True)
    for st in RED.data["stations"]:
        p = rls.STATIONS.get(st["name"])
        if p is None or st["name"] in OWN_BUILDER or (only and st["name"] != only):
            continue
        build(st, p, other)
    log("done")


if __name__ == "__main__":
    main()
