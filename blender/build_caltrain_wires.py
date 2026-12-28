"""Build the overhead line of Caltrain's two tracks beside BART, from Millbrae station north past our tunnel's mouth:
steel masts, the arms that hold the wires, and four wires over each track.

Run headless:
  /Applications/Blender.app/Contents/MacOS/Blender --background --python blender/build_caltrain_wires.py -- [--out FOLDER]
One mast, one arm and one piece of each wire are drawn once; the game draws the rest as copies (as build_power_lines.py).

[OCS] Santa Clara County Fire Department, "Caltrain OCS Safety Awareness": the contact wire hangs about 22 ft over the rail,
      and each track has four wires: messenger, contact, feeder and static.
[PAO] Palo Alto Online, 29 January 2020: masts 30 to 50 ft tall, about 180 ft apart.
[CABCAM] Red north yYVpPqd66FA, 3 s, 11.5 s and 12 s: straight masts on the outer side of each track, the near row between
      Caltrain's tracks and ours, with arms toward the track.
[ASSUMED] the arms' sizes, the sag, the masts' distance from the track, and the low wires under Millbrae's terminal.

Reads data/open_air/red_millbrae/rail.json (the tracks) and assets/sf/centerline_red_millbrae.json (the station's part of them).
Writes assets/sf/open_air/caltrain_wires.glb and assets/sf/models.d/open_air_caltrain_wires.json.
"""
from __future__ import annotations

import json
import math
import struct
import sys
from pathlib import Path
from typing import NamedTuple

import bpy
import numpy as np
from mathutils import Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_power_lines import Shape, bar, copies  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SF = ROOT / "assets" / "sf"
ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []

NEAR_WAYS, FAR_WAYS = (826634055, 826634054, 119527502), (826634052, 826634053, 259275851)  # [OSM] each track, going north
STATION_S = (-18581.0, -18349.53)  # where blender/build_station_millbrae.py draws the tracks
NEAR_L, FAR_L, STATION_RAIL = 15.3, 21.8, 0.85  # its CALTRAIN and CALTRAIN_RAIL
TERMINAL_S = (-18522.0, -18430.0)  # its concourse over the near track
SOFFIT_M = 6.2  # the concourse's underside over Caltrain's rail
END_S = -16200.0  # north of here Caltrain has left our line for San Bruno, and the model is put away
RAIL_M = 0.206  # the rail's top over rail.json's bed (build_open_air_rail.py RAIL_H and PLATE_M)

EVERY_M = 51.5  # [PAO] about 180 ft; this much puts masts at both ends of the terminal and at the south end of the drawn tracks
CONTACT_M, MESSENGER_M = 6.7, 1.3  # [OCS] 22 ft over the rail; the messenger wire over the contact wire
LOW_CONTACT_M, LOW_MESSENGER_M = 5.5, 0.4  # under the terminal
MAST_OUT_M, MAST_M, MAST_FOOT_M, MAST_W = 3.2, 11.0, 2.0, 0.3  # from the track; over the rail (36 ft); under it; across
FEEDER_M, FEEDER_OUT_M, STATIC_M, STATIC_OUT_M = 10.4, 0.55, 9.2, 0.25  # both hang clear of the mast on the side away from the track
SAG_M, FEEDER_SAG_M = 0.8, 1.2
WIRE_M, WIRE_PARTS = 0.035, 8  # about twice the real one, so a screen still shows it
DROPS_AT = (0.1, 0.3, 0.5, 0.7, 0.9)  # the short wires that carry the contact wire, along a span


class Support(NamedTuple):
    """Where a track's wires are held: a place on the track at the rail's top, and how high the wires are there."""
    rail: np.ndarray
    out: np.ndarray  # level, from the track to its mast
    s: float
    contact: float
    messenger: float  # over the contact wire
    mast: bool


def log(*a: object) -> None:
    print("[caltrain_wires]", *a, flush=True)


def path(ways: tuple[int, ...], left: float, line: np.ndarray, tracks: dict[int, dict]) -> np.ndarray:
    """A track from the station north, (s of our line, east, north, rail top)."""
    station = line[(line[:, 0] >= STATION_S[0]) & (line[:, 0] < STATION_S[1])]
    way = np.gradient(line[:, 1:3], axis=0)
    way = (way / np.linalg.norm(way, axis=1)[:, None])[(line[:, 0] >= STATION_S[0]) & (line[:, 0] < STATION_S[1])]
    out = [np.column_stack([station[:, 0], station[:, 1] - left * way[:, 1], station[:, 2] + left * way[:, 0], station[:, 3] + STATION_RAIL])]
    for w in ways:
        p = np.array([q[:3] for q in tracks[w]["points"]], float) + (0, 0, RAIL_M)
        s = np.array(tracks[w]["s"], float)
        if np.linalg.norm(p[0, :2] - out[-1][-1, 1:3]) > np.linalg.norm(p[-1, :2] - out[-1][-1, 1:3]):
            p, s = p[::-1], s[::-1]
        gap = np.linalg.norm(p[0, :2] - out[-1][-1, 1:3])
        assert gap < 4.0, f"way {w} starts {gap:.1f} m from the end of the one before it"
        out.append(np.column_stack([s, p])[0 if w == ways[0] else 1:])
    return np.vstack(out)


def supports(track: np.ndarray, near: bool) -> list[Support]:
    """A track's masts. The near track's wires go down to pass under the terminal, where they hang from its underside."""
    run = np.r_[0, np.cumsum(np.linalg.norm(np.diff(track[:, 1:3], axis=0), axis=1))]
    under = np.interp(np.mean(TERMINAL_S), track[:, 0], run)
    at = under + EVERY_M * np.arange(-math.floor(under / EVERY_M), math.floor((run[-1] - under) / EVERY_M) + 1)
    out = []
    for r in at:
        here, a, c = (np.array([np.interp(x, run, track[:, k]) for k in range(1, 4)]) for x in (r, r - 2.0, r + 2.0))
        ahead = (c - a)[:2] / np.linalg.norm((c - a)[:2])
        side = np.array([ahead[1], -ahead[0], 0.0]) * (1 if near else -1)  # the near track's masts stand on our side of it
        s, away = float(np.interp(r, run, track[:, 0])), round(abs(r - under) / EVERY_M)
        low = near and away <= 1
        contact = LOW_CONTACT_M if low else (LOW_CONTACT_M + CONTACT_M) / 2 if near and away == 2 else CONTACT_M
        out.append(Support(here, side, s, contact, LOW_MESSENGER_M if low else MESSENGER_M, not (near and away == 0)))
    return out


def mast() -> Shape:
    """An H-shaped steel mast at the rail's top, the track toward +x."""
    b, h = Shape("caltrain_mast", (0.3, 0.31, 0.31), 0.55, 0.3), MAST_W / 2
    low, high = -MAST_FOOT_M, MAST_M
    for x in (-h, h):
        b.add([(x, -h, low), (x, h, low), (x, h, high), (x, -h, high)], [(0, 1, 2, 3)])
    b.add([(-h, 0, low), (h, 0, low), (h, 0, high), (-h, 0, high)], [(0, 1, 2, 3)])
    bar(b, (-h, 0, FEEDER_M + 0.35), (-FEEDER_OUT_M, 0, FEEDER_M + 0.35), 0.1)
    bar(b, (-FEEDER_OUT_M, 0, FEEDER_M + 0.4), (-FEEDER_OUT_M, 0, FEEDER_M), 0.14)  # its insulator
    bar(b, (-h, 0, STATIC_M), (-STATIC_OUT_M - 0.03, 0, STATIC_M), 0.08)
    return b


def arm() -> Shape:
    """The arm, from its contact wire: the mast's face is at x = MAST_W / 2 - MAST_OUT_M."""
    b, foot = Shape("caltrain_arm", (0.3, 0.31, 0.31), 0.55, 0.3), MAST_W / 2 - MAST_OUT_M
    low, high = np.array((foot, 0, 0.0)), np.array((0.0, 0, MESSENGER_M - 0.03))
    bar(b, (foot, 0, MESSENGER_M + 0.25), high, 0.06)
    bar(b, low, high, 0.07)
    knee = low + 0.35 * (high - low)
    bar(b, knee, (0.7, 0, knee[2]), 0.05)
    bar(b, (0.7, 0, knee[2]), (0, 0, 0.02), 0.035)  # the light arm that steadies the contact wire
    for end, other in ((low, high), (np.array((foot, 0, MESSENGER_M + 0.25)), high)):
        bar(b, end, end + 0.4 * (other - end) / np.linalg.norm(other - end), 0.14)  # insulators
    return b


def strip(name: str, points: list[tuple[float, float]], thick: float) -> Shape:
    """A wire along x through (x, z) points, a flat strip and an upright one `thick` in the mesh's own z."""
    b, n = Shape(name, (0.1, 0.1, 0.105), 0.7), len(points)
    for wide, tall in ((WIRE_M / 2, 0.0), (0.0, thick / 2)):
        b.add([(x, k * wide, z + k * tall) for x, z in points for k in (-1, 1)], [(2 * k, 2 * k + 1, 2 * k + 3, 2 * k + 2) for k in range(n - 1)])
    return b


def drop() -> Shape:
    """A metre of upright wire, from its foot."""
    b, h = Shape("caltrain_drop", (0.1, 0.1, 0.105), 0.7), 0.01
    for x, y in ((h, 0), (0, h)):
        b.add([(-x, -y, 0), (x, y, 0), (x, y, 1), (-x, -y, 1)], [(0, 1, 2, 3)])
    return b


def stretched(a: np.ndarray, c: np.ndarray, tall: float) -> Matrix:
    """A metre of wire along x laid from a to c, its own z by `tall`."""
    run = Vector((c - a).tolist())
    return Matrix.Translation(a.tolist()) @ run.to_track_quat("X", "Z").to_matrix().to_4x4() @ Matrix.Diagonal((run.length, 1.0, tall, 1.0))


def standing(p: np.ndarray, out: np.ndarray, tall: float = 1.0) -> Matrix:
    return Matrix.Translation(p.tolist()) @ Matrix.Rotation(math.atan2(-out[1], -out[0]), 4, "Z") @ Matrix.Diagonal((1.0, 1.0, tall, 1.0))


UP = np.array([0.0, 0.0, 1.0])


def places(track: list[Support]) -> dict[str, list[Matrix]]:
    """Every copy one track needs, by the piece."""
    out: dict[str, list[Matrix]] = {k: [] for k in ("mast", "arm", "straight", "hung", "drop")}
    for p in track:
        wire = p.rail + p.contact * UP
        if p.mast:
            out["mast"].append(standing(p.rail + MAST_OUT_M * p.out, p.out))
            out["arm"].append(standing(wire, p.out, p.messenger / MESSENGER_M))
        else:  # held from the terminal's underside
            out["drop"].append(standing(wire + 0.03 * UP, p.out, SOFFIT_M - p.contact - 0.05) @ Matrix.Diagonal((3.0, 3.0, 1.0, 1.0)))
    for p, q in zip(track, track[1:]):
        a, c = p.rail + p.contact * UP, q.rail + q.contact * UP
        sag = min(SAG_M, 0.65 * min(p.messenger, q.messenger))
        out["straight"].append(stretched(a, c, 1.0))
        out["hung"].append(stretched(a + p.messenger * UP, c + q.messenger * UP, sag))
        for t in DROPS_AT:
            tall = p.messenger + (q.messenger - p.messenger) * t - 4 * sag * t * (1 - t)
            out["drop"].append(standing(a + (c - a) * t, p.out, tall))
        if p.contact == q.contact == CONTACT_M:  # not past the terminal, whose roof stands over the near track's masts
            for up, side in ((FEEDER_M, MAST_OUT_M + FEEDER_OUT_M), (STATIC_M, MAST_OUT_M + STATIC_OUT_M)):
                out["hung"].append(stretched(p.rail + side * p.out + up * UP, q.rail + side * q.out + up * UP, FEEDER_SAG_M))
    return out


def check(tracks: list[tuple[np.ndarray, list[Support]]]) -> None:
    """The wires stay over their tracks round the bends, and the line has no long or doubled span."""
    for track, held in tracks:
        long = [float(np.linalg.norm(q.rail - p.rail)) for p, q in zip(held, held[1:])]
        run = np.r_[0, np.cumsum(np.linalg.norm(np.diff(track[:, 1:3], axis=0), axis=1))]
        fine = np.column_stack([np.interp(np.arange(0, run[-1], 0.1), run, track[:, k]) for k in (1, 2)])
        off = max(float(np.linalg.norm(fine - (p.rail + (q.rail - p.rail) * t)[:2], axis=1).min())
                  for p, q in zip(held, held[1:]) for t in (0.25, 0.5, 0.75))
        log(f"{len(held)} supports, spans {min(long):.1f} to {max(long):.1f} m, the wire at most {off:.2f} m from the track's middle, s {held[0].s:.0f} to {held[-1].s:.0f}")
        assert max(long) < EVERY_M + 1 and min(long) > EVERY_M - 2 and off < 1.2


def export(out: Path | None, count: int) -> None:
    glb = (out or SF / "open_air") / "caltrain_wires.glb"
    bpy.ops.export_scene.gltf(filepath=str(glb), export_format="GLB", export_yup=True, export_texcoords=False, export_gpu_instances=True,
                              export_animations=False)
    raw = glb.read_bytes()
    gltf = json.loads(raw[20:20 + struct.unpack_from("<I", raw, 12)[0]])
    drawn = sum(gltf["accessors"][n["extensions"]["EXT_mesh_gpu_instancing"]["attributes"]["TRANSLATION"]]["count"]
                for n in gltf["nodes"] if "EXT_mesh_gpu_instancing" in n.get("extensions", {}))
    assert drawn == count, f"{drawn} of the {count} copies are instances"
    entry = {"url": f"sf/open_air/{glb.name}", "kind": "above_ground", "route": "red", "name": "Overhead line of Caltrain's tracks north of Millbrae",
             "s0": STATION_S[0], "s1": END_S}
    ((out or SF / "models.d") / "open_air_caltrain_wires.json").write_text(json.dumps(entry, indent=1) + "\n")
    log(f"{count} copies, {len(raw) / 1e3:.0f} kB")


def main() -> None:
    out = Path(ARGS[ARGS.index("--out") + 1]).resolve() if "--out" in ARGS else None
    line = np.array(json.loads((SF / "centerline_red_millbrae.json").read_text())["points"], float)[:, :4]
    ways = {t["osm_way"]: t for t in json.loads((ROOT / "data/open_air/red_millbrae/rail.json").read_text())["tracks"]}
    tracks = [(p, supports(p, near)) for p, near in ((path(NEAR_WAYS, NEAR_L, line, ways), True), (path(FAR_WAYS, FAR_L, line, ways), False))]
    check(tracks)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    origin = Vector(np.mean([p.rail for _, held in tracks for p in held], axis=0).tolist())
    pieces = {"mast": mast(), "arm": arm(), "drop": drop(), "straight": strip("caltrain_contact", [(0, 0), (1, 0)], WIRE_M),
              "hung": strip("caltrain_hung", [(x, 4 * x * (x - 1)) for x in np.linspace(0, 1, WIRE_PARTS + 1)], WIRE_M)}
    each = [places(held) for _, held in tracks]
    count = triangles = 0
    for name, shape in pieces.items():
        mesh, at = shape.mesh(), [m for p in each for m in p[name]]
        mesh.calc_loop_triangles()
        count += copies(f"caltrain_{name}s", mesh, at, origin)
        triangles += len(mesh.loop_triangles) * len(at)
        log(f"{name}: {len(at)} copies of {len(mesh.loop_triangles)} triangles")
    log(f"{triangles} triangles in all")
    export(out, count)


if __name__ == "__main__":
    main()
