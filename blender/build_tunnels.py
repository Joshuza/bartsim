"""Build the tunnels of the SF stretch from a repeating kit and export glTF.

Run headless (one Blender at a time; a full build peaked at 2.0 GB, measured with /usr/bin/time -l):
  nice -n 10 /Applications/Blender.app/Contents/MacOS/Blender --background \
      --python blender/build_tunnels.py -- [--rebake] [--no-render] [--range 9300,9600 --out /tmp/x.glb] [--shots 850,2800] [--calib]
  then the other track:  ... --python blender/build_tunnels.py -- --track other --no-render

What it makes
  1. Kits, each a cross-section swept along the real centerline as a Blender curve with a
     bevel profile: "steel" (bored_ring), "concrete" (bored_smooth), "box" (box and
     portal_transition), "wide" (crossover and the double box before Embarcadero: the other
     track's bay behind a centre wall with openings). Each tunnel kit has a walkway ledge, a handrail, conduit runs,
     emissive light fixtures and blue-light boxes, bent onto the path with Curve modifiers.
     Headwalls close every change of section size (bore to box, box to wide).
     Wall lights and blue boxes sit at the positions sections.json lists from the film; bores
     get a light in each gap the detector missed, and the lining texture is phased per light
     so its baked pool of light sits on the fixture (light_segments), with a pool-free copy
     of the texture between fixtures. Each light's stretch gets one of three variants of the
     lining (dirt in different places), and stains, water streaks, rust runs and soot are laid
     over it as see-through decals at random but repeatable places (tunnel_decals.py).
     Each section is tinted to the film's mean colour there (tunnel_common.FILM_TINT, measured
     by pipeline/tunnel_film_colour.py), so the sim shows it at MODELS.emissiveScale.tunnel 1.
     Also: the double box's centre wall, piers and columns before Embarcadero, the bulkhead ring
     in the bore before 24th St, signal heads and switch machines at the crossovers.
     The steel bore also has its liner flanges as real geometry: one thin radial fin per ring
     joint (arrayed every 30 in) and the longitudinal ribs folded into the swept profile,
     because from the cab the lining is seen at a grazing angle and it is those flange faces,
     not the skin behind them, that you see.
  2. Tiling textures baked in Cycles from one straight 20-ring (15.24 m) tile of each kit: base colour,
     normal, occlusion + roughness, and an emissive map holding the light the fixtures throw
     on the lining (so the sim needs no real-time lights in the tunnel). Cached in
     data/tunnel_kit/tex/; --rebake forces a new bake.
  3. In the frame of track.glb, in chunks named tunnel_s00500_s00750 with s0 and s1 as extras:
     one file per stretch between stations, assets/sf/tunnels/tunnel_s<s0>_s<s1>.glb, each with
     its assets/sf/models.d/ entry (s0, s1) so the sim loads it ahead and can free it behind;
     and the whole line in assets/sf/tunnel.glb for Blender scripts that import it.
  4. Cab renders with the sim's lighting in data/tunnel_kit/shots/ (kit_<label>_s<s>.png and
     kit_shots.json; --calib adds views over every stretch). pipeline/tunnel_film_colour.py then
     makes kit_compare.jpg, the film beside them, and measures both.

Which kit goes where comes from the section types in assets/sf/sections.json (load_sections,
KIT_OF_TYPE); centerline tunnel those sections do not cover (south of Balboa Park, past
Embarcadero) is plain box, ASSUMED. at_grade is left open. Station boxes (platform plus 20 m
each end) are left empty for the station models. Run the script again when sections.json
changes. Textures are cached by BAKE_VERSION; --retone redoes only the tone and occlusion pass.

The code is split by job; this file runs them in order and exports:
  tunnel_common.py     paths, dimensions and their sources, the command line, Track
  tunnel_geometry.py   cross-section profiles, sweeping them along the track, arraying parts
  tunnel_parts.py      small parts: lights, blue boxes, hangers, flanges, piers, bulkhead, signals
  tunnel_decals.py     stains, streaks and soot over the lining
  tunnel_materials.py  materials, baking the kit tiles, the texture cache
  tunnel_layout.py     which kit goes where (sections.json), lights, headwalls, 250 m chunks
  tunnel_shots.py      cab renders with the sim's lighting, for the film comparison
  tunnel_other.py      the other (southbound) track's tunnels, along its own centerline
Dimensions and where they come from are listed in tunnel_common.py.
"""
import json
import math
import struct
import subprocess
import sys
from pathlib import Path

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))  # Blender does not put the script's folder on the path
from tunnel_common import (  # noqa: E402
    ARGS, BOX_LEFT, BOX_TOP, CHUNK_M, GLB, KIT_DIR, MODELS_D, ROOT, TUNNELS_DIR, Track, arg, log, other_track_left,
)
from tunnel_geometry import Kit, discard, mesh_co  # noqa: E402
from tunnel_parts import make_parts  # noqa: E402
from tunnel_decals import decal_material  # noqa: E402
from tunnel_materials import base_materials, flat_material, headwall_material, kit_textures, sim_material, skin_materials  # noqa: E402
from tunnel_layout import SIZE, build_all, load_sections  # noqa: E402
from tunnel_other import other_sections, other_track  # noqa: E402
from tunnel_shots import pick_shots, render_shots  # noqa: E402
import tunnel_clearance  # noqa: E402


def self_check(track: Track, chunks: list[bpy.types.Object]) -> int:
    """Triangle count, and every vertex stays near the track: no farther from the centreline
    than the wide kit's headwall corner reaches (past the other track, BOX_TOP + 0.5 up), plus
    the chord of a 2 m sample spacing. Catches a part bent onto the wrong place or a broken sweep."""
    tris = sum(sum(len(p.vertices) - 2 for p in c.data.polygons) for c in chunks)
    limit = math.hypot(float(np.max(other_track_left(track.s))) + BOX_LEFT + 0.6, BOX_TOP + 0.5) + 1.0
    worst = 0.0
    for c in chunks:
        co = mesh_co(c.data) + np.array(c.location)
        near = float(track.s[np.linalg.norm(track.xyz - co.mean(0), axis=1).argmin()])  # s0/s1 may be the other track's
        line = track.pos(np.clip(np.arange(near - CHUNK_M, near + CHUNK_M, 2.0), track.s[0], track.s[-1]))
        for part in np.array_split(co, max(1, len(co) // 20000)):
            worst = max(worst, float(np.linalg.norm(part[:, None, :] - line[None], axis=2).min(1).max()))
    assert worst < limit, f"something is {worst:.1f} m from the track (limit {limit:.1f} m)"
    log(f"{len(chunks)} chunks, {tris:,} triangles, farthest vertex {worst:.2f} m from the track centreline")
    return tris


def clear_check(chunks: list[bpy.types.Object], track: Track, far: Track | None, far_bored: list) -> None:
    """tunnel_clearance.py on every chunk: nothing in either track's train envelope or inside the
    other track's bore. Fails the build on any hit."""
    found = tunnel_clearance.check([(c.name, mesh_co(c.data) + np.array(c.location)) for c in chunks], track, far, far_bored)
    log(f"clearance check: {len(found)} problems" + "".join(f"\n  {line}" for line in found))
    assert not found, "a tunnel part stands in a train's way or inside the other bore (see the log)"


def export_glb(chunks: list[bpy.types.Object], path: Path) -> dict:
    """Write the chunks to one .glb and check it: frame, triangle count, s0/s1 extras."""
    bpy.context.view_layer.update()
    for o in bpy.context.scene.objects:
        o.select_set(o in chunks)
    bpy.context.view_layer.objects.active = chunks[0]
    wanted = dict(
        filepath=str(path), export_format="GLB", use_selection=True, export_yup=True,
        export_draco_mesh_compression_enable=False, export_texcoords=True, export_normals=True,
        export_tangents=False, export_materials="EXPORT", export_image_format="JPEG", export_image_quality=88,
        export_extras=True, export_apply=False, export_cameras=False, export_lights=False, export_animations=False,
    )
    known = bpy.ops.export_scene.gltf.get_rna_type().properties.keys()
    path.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.export_scene.gltf(**{k: v for k, v in wanted.items() if k in known})
    raw = path.read_bytes()
    gltf = json.loads(raw[20:20 + struct.unpack_from("<I", raw, 12)[0]])
    tris = sum(gltf["accessors"][p["indices"]]["count"] // 3 for m in gltf["meshes"] for p in m["primitives"])
    first = next(n for n in gltf["nodes"] if n["name"] == chunks[0].name)
    loc = chunks[0].location
    assert np.allclose(first["translation"], [loc.x, loc.z, -loc.y], atol=1e-3), "glb is not x east, y up, z -north"
    assert all("s0" in n.get("extras", {}) for n in gltf["nodes"]), "chunks lost their s0/s1 extras"
    res = {"mb": round(len(raw) / 1e6, 2), "triangles": tris, "nodes": len(gltf["nodes"]),
           "materials": len(gltf["materials"]), "images": len(gltf.get("images", []))}
    log(f"wrote {path}: {json.dumps(res)}")
    return res


def export_for_sim(track: Track, chunks: list[bpy.types.Object], prefix: str = "tunnel", stops: list[float] | None = None) -> None:
    """One file per stretch between two stations (assets/sf/tunnels/), each listed in
    assets/sf/models.d/ with its s0 and s1, so the sim loads them ahead of the train and can let
    them go behind it. assets/sf/tunnel.glb keeps the whole line in one file for the Blender
    scripts that import it (station and car renders); the sim does not list it. `stops` splits the
    files (default: the player's platform starts, the arclength chunk s0 and s1 are on)."""
    if stops is None:
        stops = [st["s_platform_start"] for st in Track.load().data["stations"]]
    hops: dict[int, list[bpy.types.Object]] = {}
    for c in chunks:
        hops.setdefault(sum(s < (c["s0"] + c["s1"]) / 2 for s in stops), []).append(c)
    pattern = "tunnel_s*" if prefix == "tunnel" else f"{prefix}_s*"  # the player's and the other track's files apart
    for old in [*TUNNELS_DIR.glob(f"{pattern}.glb"), *MODELS_D.glob(f"{pattern}.json"), *MODELS_D.glob("tunnel.json")]:
        old.unlink()
    total = 0.0
    for hop in hops.values():
        s0, s1 = min(c["s0"] for c in hop), max(c["s1"] for c in hop)
        name = f"{prefix}_s{round(s0):05d}_s{round(s1):05d}"
        total += export_glb(hop, TUNNELS_DIR / f"{name}.glb")["mb"]
        (MODELS_D / f"{name}.json").write_text(json.dumps(
            {"url": f"sf/tunnels/{name}.glb", "kind": "tunnel", "s0": round(s0, 1), "s1": round(s1, 1)}) + "\n")
    log(f"{len(hops)} files for the sim, {total:.1f} MB in all (then run npm run optimize in sim/)")
    subprocess.run([sys.executable if Path(sys.executable).name.startswith("python") else "python3",
                    str(ROOT / "pipeline" / "build_models_index.py")], check=True)
    if prefix == "tunnel":
        export_glb(chunks, GLB)


def main() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    track = Track.load()
    sections = load_sections(track)
    for kit_name in SIZE:
        log(f"{kit_name}: {sum(r['s1'] - r['s0'] for r in sections if r['kit'] == kit_name):.0f} m in {sum(r['kit'] == kit_name for r in sections)} stretches")
    kit = Kit()
    base_materials(kit)
    kit.materials["fins"] = flat_material("placeholder_fins", (0.4, 0.4, 0.4), 0.6)  # swapped for the baked one below
    make_parts(kit)
    kinds = sorted({r["kit"] for r in sections} | {"box"})  # box also textures the headwalls and piers
    tex = kit_textures(kit, kinds)
    for kind in kinds:
        kit.skins[kind] = skin_materials(kit, kind, tex)
    box = tex["box"]["skin"]  # headwalls and piers: the box lining between lights, seen from both sides
    kit.materials["portal"] = sim_material("tunnel_portal", box["baseao"][0], box["normal"], box["orm"], box["emitflat"][0], double_sided=True)
    kit.materials["headwall"] = headwall_material()
    kit.materials["decals"] = decal_material()
    if "steel" in kinds:
        fins = tex["steel"]["fins"]
        kit.parts["fin"].materials[0] = sim_material("tunnel_steel_fins", fins["baseao"][0], fins["normal"], fins["orm"], fins["emitao"][0], double_sided=True)
    main_track, main_sections = track, sections
    other, s_main = other_track(main_track)
    if arg("--track") == "other":  # the southbound track's tunnels, in their own files
        track = other
        sections = other_sections(sections)
        chunks = build_all(kit, track, sections, "tunnel_other", s_main)
        far, far_bored = main_track, tunnel_clearance.bored_spans(main_sections)
    else:
        chunks = build_all(kit, track, sections)
        far, far_bored = other, tunnel_clearance.bored_spans(other_sections(sections))
    used = [{k: v for k, v in r.items() if k != "segs"} for r in sections]  # with the light positions
    KIT_DIR.mkdir(parents=True, exist_ok=True)
    out = Path(arg("--out")) if arg("--out") else None  # a trial range in one file, without touching the real assets
    used_file = KIT_DIR / ("sections_used_other.json" if arg("--track") == "other" else "sections_used.json")
    (out.with_suffix(".sections.json") if out else used_file).write_text(json.dumps(used, indent=1))
    discard(*kit.profiles.values())
    self_check(track, chunks)
    clear_check(chunks, track, far, far_bored)
    if out:
        export_glb(chunks, out)
    else:
        export_for_sim(track, chunks, "tunnel_other" if arg("--track") == "other" else "tunnel")
    if "--no-render" not in ARGS:
        render_shots(track, pick_shots(track, sections), used)
    log("done")


if __name__ == "__main__":
    main()
