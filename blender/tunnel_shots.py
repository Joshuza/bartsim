"""Cab views of the built tunnel, lit the way the simulator lights it, for comparing with the film.

render_shots renders the film camera's view ([FILM] position, 86 degree lens) at fixed
arclengths (SHOTS, pick_shots) with the sim's own lighting, read from sim/src/config.js: the
baked light scaled by MODELS.emissiveScale.tunnel, the headlight spot, the hemisphere fill and
Neutral tone mapping at LOOK.exposure (Blender's "Khronos PBR Neutral" is the same curve as
three.js NeutralToneMapping). The sim's fog is left out: it starts at 40 m and takes off under
3 % by 60 m, so it barely touches the walls that fill the frame.

Writes data/tunnel_kit/shots/kit_<label>_s<s>.png and kit_shots.json (label, s, file). The
film's grade is not applied here: pipeline/tunnel_film_colour.py applies the sim's grade
table to these renders, puts them beside the film and measures both.

Imported by build_tunnels.py (renders unless --no-render; --calib adds views spread over every
built stretch, for measuring colour per stretch; --emissive 1 overrides the config's scale).
"""
import json
import math
import re

import bpy
import numpy as np
from mathutils import Matrix, Vector

from tunnel_common import ARGS, CAM_HFOV, CAM_LEFT, CAM_UP, ROOT, SHOTS_DIR, TRACK_GLB, Track, arg, log
from tunnel_geometry import link

SIM_CONFIG = ROOT / "sim" / "src" / "config.js"
SHOT_W, SHOT_H = 1280, 720
SHOTS = [("ring_bore", 8500.0), ("smooth_bore", 2800.0), ("approach_montgomery", 9400.0), ("bore_to_box", 9962.0),
         ("double_box", 10012.0), ("crossover_embarcadero", 10045.0), ("crossover_24th", 5062.0),
         ("box_to_bore_24th", 5152.0), ("box_balboa", 600.0), ("bulkhead", 4160.0)]
CALIB_EVERY_M = 400  # --calib: one view per this much of each stretch, at least one per stretch


def sim_look() -> dict[str, float]:
    """The numbers the sim lights the tunnel with, read from sim/src/config.js."""
    text = SIM_CONFIG.read_text()

    def number(pattern: str) -> float:
        hit = re.search(pattern, text)
        assert hit, f"{SIM_CONFIG} no longer matches {pattern!r}"
        return float(hit.group(1))
    return {"emissive": number(r"emissiveScale:\s*\{[^}]*tunnel:\s*([\d.]+)"),
            "headlight_cd": number(r"headlightCd:\s*([\d.]+)"), "headlight_angle": number(r"headlightAngleRad:\s*([\d.]+)"),
            "headlight_up": number(r"headlightHeightM:\s*([\d.]+)"), "headlight_aim": number(r"headlightAimAheadM:\s*([\d.]+)"),
            "ambient": number(r"\bambient:\s*([\d.]+)"), "exposure": number(r"\bexposure:\s*([\d.]+)")}


def aim_rotation(direction: np.ndarray) -> Matrix:
    """A rotation that points a light's -Z along direction."""
    return Vector(tuple(direction)).to_track_quat("-Z", "Y").to_matrix().to_4x4()


def light_like_the_sim(look: dict[str, float]) -> bpy.types.Object:
    """Scene settings and lights as the sim has them; returns the headlight to move per shot.
    three.js takes a spot light's candela as W/sr, so the Blender spot gets cd * 4 pi W. Its
    hemisphere fill (sky 0xdfe4f0, ground 0x2a2a2a) gives a wall about intensity / pi times the
    mean of the two colours, which a grey world of that strength matches closely enough."""
    scene = bpy.context.scene
    for name in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
        try:
            scene.render.engine = name
            break
        except TypeError:
            pass
    scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage = SHOT_W, SHOT_H, 100
    scene.eevee.taa_render_samples = 24
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "Khronos PBR Neutral"
    scene.view_settings.look = "None"
    scene.view_settings.exposure = math.log2(look["exposure"])
    world = bpy.data.worlds.new("fill")
    world.use_nodes = True
    fill = look["ambient"] / math.pi * (0.80 + 0.02) / 2  # the two colours in linear
    next(n for n in world.node_tree.nodes if n.type == "BACKGROUND").inputs[0].default_value = (fill, fill, fill, 1)
    scene.world = world
    for mat in bpy.data.materials:  # the sim scales the tunnel's baked light by this
        if mat.name.startswith("tunnel_") and mat.node_tree:
            for n in mat.node_tree.nodes:
                if n.type == "BSDF_PRINCIPLED":
                    n.inputs["Emission Strength"].default_value *= look["emissive"]
    lamp = bpy.data.lights.new("headlight", "SPOT")
    lamp.spot_size, lamp.spot_blend = 2 * look["headlight_angle"], 1.0  # three.js penumbra 1
    lamp.energy = look["headlight_cd"] * 4 * math.pi
    lamp.color = (1.0, 0.94, 0.85)  # 0xfff0d8
    return link(bpy.data.objects.new("headlight", lamp))


def render_shots(track: Track, shots: list[tuple[str, float]], stretches: list[dict] | None = None) -> None:
    """Render each (label, s) from the film camera and list them in kit_shots.json, with the
    stretches that were built (kit and tint), which the film comparison needs."""
    scene = bpy.context.scene
    if (TRACK_GLB.parent / "track_other.glb").exists():  # the other track's rails, in the bay of the double box
        bpy.ops.import_scene.gltf(filepath=str(TRACK_GLB.parent / "track_other.glb"))
    if TRACK_GLB.exists():  # rails and slab, so the floor is what the sim shows
        bpy.ops.import_scene.gltf(filepath=str(TRACK_GLB))
    else:
        log(f"WARNING: no {TRACK_GLB}, so these renders have no rails or slab and their colour numbers are off")
    look = sim_look()
    if arg("--emissive"):  # render as the sim will look with a new emissive scale, before config.js has it
        look["emissive"] = float(arg("--emissive"))
    head = light_like_the_sim(look)
    cam = link(bpy.data.objects.new("cab", bpy.data.cameras.new("cab")))
    cam.data.sensor_width, cam.data.clip_start, cam.data.clip_end = 36.0, 0.05, 3000
    cam.data.lens = 18.0 / math.tan(math.radians(CAM_HFOV) / 2)
    scene.camera = cam
    SHOTS_DIR.mkdir(parents=True, exist_ok=True)
    done = []
    for label, s in shots:
        t, left, up = track.frame(s)
        m = np.eye(4)
        m[:3, :3] = np.column_stack([-left, up, -t])  # camera x right, y up, looks down -z
        m[:3, 3] = track.pos(s) + CAM_LEFT * left + CAM_UP * up
        cam.matrix_world = Matrix(m.tolist())
        nose = track.pos(s + 1.5) + look["headlight_up"] * up
        head.matrix_world = Matrix.Translation(nose) @ aim_rotation(track.pos(s + look["headlight_aim"]) - nose)
        out = SHOTS_DIR / f"kit_{label}_s{round(s):05d}.png"
        scene.render.filepath = str(out)
        bpy.ops.render.render(write_still=True)
        done.append({"label": label, "s": round(s, 1), "file": out.name})
    (SHOTS_DIR / "kit_shots.json").write_text(json.dumps({"sim_look": look, "shots": done, "stretches": stretches or []}, indent=1))
    log(f"rendered {len(done)} cab views with the sim's lighting (emissive x{look['emissive']})")


def pick_shots(track: Track, sections: list[dict]) -> list[tuple[str, float]]:
    """The fixed views (SHOTS) that fall inside what was built, plus the tightest bend in a ring
    bore; with --calib also views spread over every stretch; --shots 850,2800 adds views."""
    def has(s: float, kit: str | None = None, ahead: float = 40) -> bool:
        """s is inside a built section of that kit, and so is the track `ahead` metres on."""
        return any(r["s0"] + 3 <= s <= r["s1"] and kit in (None, r["kit"]) for r in sections) and \
            any(r["s0"] <= s + ahead <= r["s1"] for r in sections)
    shots = [(label, s) for label, s in SHOTS if has(s)]
    cand = np.arange(track.s[0] + 30, track.s[-1] - 80, 10.0)
    bend = [np.linalg.norm(track.frame(s + 30)[0] - track.frame(s)[0]) if has(s, "steel", 60) else -1 for s in cand]
    if max(bend) > 0:
        shots.insert(1, ("bend", float(cand[int(np.argmax(bend))])))
    if "--calib" in ARGS:
        for r in sections:
            n = max(1, round((r["s1"] - r["s0"]) / CALIB_EVERY_M))
            for k in range(n):
                s = r["s0"] + (r["s1"] - r["s0"]) * (k + 0.5) / n
                if has(s, ahead=30):
                    shots.append((f"calib_{r['kit']}", round(s, 1)))
    extra = arg("--shots")
    return shots + ([(f"at{v}", float(v)) for v in extra.split(",")] if extra else [])
