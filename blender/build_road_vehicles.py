"""The cars, trucks and buses beside the line. The bodies of the eleven cars and vans are ready models under CC BY
(road_vehicle_ready.py). Their far grade, which needs very few triangles, is modelled here from the table in
road_vehicle_shapes.py. The delivery truck, the semi and the three buses are modelled in every grade in road_vehicle_trucks.py.
road_vehicle_parts.py has what they share and road_vehicle_kit.py the tools below that.

Each comes in three grades: "close" for the few within 28 m of the camera, "mid" to 75 m and
"far" for the rest, which must cost little because hundreds are in view: about 90 triangles for a car, 110 for the
delivery trucks and 150 to 210 for a bus or a semi's two halves, which are drawn apart so that it bends at the hitch.
The same file has the traffic lights and stop signs (street_signals.py).

Every vehicle has one material, road_vehicle, but the shade the sim lays under each. The vertex colours say
what each part is made of, and the sim (sim/src/traffic.js) gives each copy its paint and turns its wheels. Where the copies go is pipeline/road_traffic.py's business.

Run headless, from the repo root:
  /Applications/Blender.app/Contents/MacOS/Blender --background --python-exit-code 1 \\
     --python blender/build_road_vehicles.py -- [--out some.glb]
Writes assets/sf/road_vehicles.glb
"""
import argparse
import sys
from pathlib import Path

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import road_vehicle_kit as kit  # noqa: E402
from road_vehicle_kit import Area, Soup, curve  # noqa: E402
from road_vehicle_parts import FILL, Stack, flat, shade, wheel  # noqa: E402
from road_vehicle_shapes import CARS  # noqa: E402
from road_vehicle_trucks import TRUCKS  # noqa: E402
import road_vehicle_ready  # noqa: E402
import street_signals  # noqa: E402

OUT = Path(__file__).resolve().parent.parent / "assets" / "sf" / "road_vehicles.glb"
GRADES = ("close", "mid", "far")
FLAT_DEG = {"close": .6, "mid": 9.0, "far": 6.0}  # faces this flat to each other are merged


# ---------------------------------------------------------------- cars

def lower_body(c: dict) -> Stack:
    length, width, _ = c["size"]
    nose, tail, flank, shoulder = (curve(c[k]) for k in ("nose", "tail", "flank", "shoulder"))
    return Stack(nose=lambda h: length / 2 - nose(h), tail=lambda h: tail(h) - length / 2, half=lambda h: width / 2 * flank(h), ends=c["ends"],
                 low=flat(c["sill"]), high=shoulder, crown=.045)


def windows(c: dict) -> list:
    if c.get("van"):  # from the body to the roof, with the pillars at the corners
        return [Area("f", 0, 1, 0, 1, "glass"), Area("s", *c["pane"], 0, .6, "glass"), Area("r", 0, 1, 0, 1, "paint")]
    return [Area("f", 0, .93, .05, .90, "glass"), Area("s", .07, .93, .06, .88, "glass"), Area("r", 0, .88, .14, .88, "glass")]


def upper_body(c: dict, lower: Stack) -> Stack:
    """The roof and the windows: it stands a little way into the body, whose upper surface hides its foot."""
    _, width, height = c["size"]
    (f0, f1), (r0, r1), (w0, w1) = c["screen"], c["back"], c["house"]
    van, lift = c.get("van"), curve(c["roof"])
    crown, bulge, bow = (.09, .012, 0) if van else (.05, .018, .05)
    return Stack(
        nose=lambda g: f0 + (f1 - f0) * g + .05 * 4 * g * (1 - g), tail=lambda g: r0 + (r1 - r0) * g - bow * 4 * g * (1 - g),
        half=lambda g: width / 2 * (w0 + (w1 - w0) * g) + bulge * 4 * g * (1 - g), ends=((2.5, .34), (9.0, .12) if van else (3.0, .26)),
        low=lambda x, y: lower.top(x, y) - .02, high=lambda x: height - crown + lift(x), crown=crown, areas=windows(c), by_share=not van,
        over=(lambda x, share: "glass" if share < .85 and r1 + .1 < x < f1 - .1 else "paint") if c.get("electric") else None)


def lamps(soup: Soup, c: dict, lower: Stack) -> None:
    """The lamps, laid just off the body: cheaper than lines through all of it.
    The body's end is one flat patch from its middle to the corner line, so they lie on that patch."""
    for (inner, low, high), zone, sign, finish in ((c["lamp"], "f", 1, "beam"), (c["tails"], "r", -1, "tail")):
        edge = FILL["far"][zone][0]
        low_in, low_out, high_in, high_out = (np.array(lower.point(zone, u, h)) for h in (0, 1) for u in (0, edge))

        def on_patch(u: float, h: float) -> tuple:
            x, y, z = (1 - h) * (low_in + (low_out - low_in) * u) + h * (high_in + (high_out - high_in) * u)
            return x + sign * .02, y, z
        soup.both([on_patch(u, h) for u, h in ((inner, low), (.98, low), (.98, high), (inner, high))][::sign], finish)


def car(c: dict) -> list:
    """The parts of a car's far grade as objects, ready to join."""
    half, r = c["size"][1] / 2, c["wheel"]
    lower = lower_body(c)
    upper = upper_body(c, lower)
    s = Soup()
    lower.build(s, "far")
    body = s.to_object("body", solid=True)
    front, rear = upper.nose(0) - upper.ends[0][1] - .05, upper.tail(0) + upper.ends[1][1] + .05
    inside = half * c["house"][0] - .06
    kit.drop_faces(body, lambda p: rear < p.x < front and abs(p.y) < inside and p.z > lower.high(p.x) - .01)  # under the roof
    s = Soup()
    upper.build(s, "far")
    house = s.to_object("house", solid=True)
    kit.drop_faces(house, lambda p: p.z < lower.top(p.x, abs(p.y)) - .015)
    s = Soup()
    rim = "steel" if c.get("van") else "dark_rim" if c.get("electric") or c.get("clad") else "rim"
    for x in c["axles"]:
        wheel(s, x, half * .955, r, .22, "far", rim)
    if c.get("bed"):
        x0, x1, y = c["bed"]
        z = lower.high(x1) + lower.crown + .02
        s.face([(x1, -y, z), (x0, -y, z), (x0, y, z), (x1, y, z)], "plastic")
    lamps(s, c, lower)
    return [body, house, s.to_object("trim")]


# ---------------------------------------------------------------- the file

def export(path: Path) -> None:
    for name in ("road_vehicle", "street_signal"):
        mat = bpy.data.materials[name]
        mat.use_backface_culling = True
        if not mat.node_tree or not mat.node_tree.nodes:
            mat.use_nodes = True
        nodes, links = mat.node_tree.nodes, mat.node_tree.links
        bsdf = next(n for n in nodes if n.type == "BSDF_PRINCIPLED")
        colour = nodes.new("ShaderNodeVertexColor")
        colour.layer_name = "Color"
        links.new(colour.outputs["Color"], bsdf.inputs["Base Color"])
    shade_mat = bpy.data.materials["road_vehicle_shade"]
    shade_mat.use_backface_culling = True
    wanted = dict(filepath=str(path), export_format="GLB", export_yup=True, export_texcoords=False, export_normals=True, export_materials="EXPORT",
                  export_vertex_color="ACTIVE", export_extras=True, export_all_vertex_colors=False, export_cameras=False, export_lights=False, export_animations=False)
    known = bpy.ops.export_scene.gltf.get_rna_type().properties.keys()
    bpy.ops.export_scene.gltf(**{k: v for k, v in wanted.items() if k in known})


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    bpy.ops.wm.read_factory_settings(use_empty=True)
    for name in (*CARS, *TRUCKS):
        counts = []
        for grade in GRADES:
            if name in TRUCKS:
                parts, merged = TRUCKS[name](grade), FLAT_DEG[grade]
            elif grade == "far":
                parts, merged = car(CARS[name]), FLAT_DEG["far"]
            else:
                parts, merged = road_vehicle_ready.ready(name, grade), FLAT_DEG["close"]
            ob = kit.joined(f"{name}_{grade}", parts, merged)
            counts.append(len(ob.data.polygons))
        size = bpy.data.objects[f"{name}_close"].dimensions
        print(f"[road_vehicles] {name}: {' / '.join(map(str, counts))} triangles, {size.x:.2f} x {size.y:.2f} x {size.z:.2f} m with mirrors")
    for whole in [o for o in bpy.data.objects if o.name.startswith("ready_")]:
        bpy.data.objects.remove(whole)
    shade()
    street_signals.build()
    for unused in [m for m in bpy.data.materials if not m.name.startswith(("road_vehicle", "street_signal"))]:
        bpy.data.materials.remove(unused)
    new = args.out.with_suffix(".new.glb")  # written beside it first, so the sim never reads half a file
    export(new)
    new.replace(args.out)
    print(f"[road_vehicles] wrote {args.out} ({args.out.stat().st_size / 1e3:.0f} kB)")


main()
