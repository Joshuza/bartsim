"""SFO's stair and lift enclosures as in the photos: brushed steel with joints, dark glass, a poster and lift signs.

    tools/lidar/.venv/bin/python pipeline/sfo_enclosures.py IN.glb OUT.glb

Run it on the model after a bake of blender/build_station_sfo.py. It changes materials and texture coordinates and no shape.
The white panels by the lift doors and the glass had a light of their own and read as lamps. Looked at, not copied:
Pi.1415926535, Commons, September 2019, CC BY-SA 3.0, and BART Cab Cam yYVpPqd66FA at 28.7 s. The three pictures are drawn
here; the real poster's words are not known, so its lines are bars.
"""
import io
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "pipeline"), str(ROOT / "data/stations/signs_1215")]

STEEL = {"color": [0.48, 0.494, 0.509, 1], "metal": 0.65, "rough": 0.3}  # times the picture's 0.7 this is as bright as the plain grey before
GLASS = {"color": [0.008, 0.034, 0.042, 1], "rough": 0.07}
HALL_LIGHT = 0.42  # the share of its colours a notice shows by the hall's lamps: it has no baked light of its own
SHEET_PX = 512  # one tile of the steel, 2.4 m wide: two sheets
BOX = 12  # triangles in a box


def steel_sheets() -> Image.Image:
    """Two 1.2 m sheets side by side, brushed upright, with a dark joint and a lit edge between them."""
    r, n = np.random.default_rng(1996), SHEET_PX
    smooth = lambda a, k: sum(np.roll(a, i, -1) for i in range(-k, k + 1)) / (2 * k + 1)  # noqa: E731
    across = 222 + smooth(r.normal(0, 1, n), 1) * 7 + smooth(r.normal(0, 1, n), 30) * 60 - 9 * (np.arange(n) >= n // 2)
    a = np.repeat(across[None], n, 0) + smooth(r.normal(0, 1, (n, n)).T, 20).T * 8
    for x in (0, n // 2):
        a[:, x:x + 2], a[:, x + 2] = 95, 248
    a[:2] = 95
    return Image.fromarray(np.clip(np.stack([a * 0.985, a, a], -1), 0, 255).astype("u1"))


def drawing(size: tuple[int, int], ground: tuple[int, int, int], draw) -> Image.Image:
    """Drawn four times as large and made small, for smooth edges. draw gets the canvas and a function that scales its numbers."""
    k = 4
    im = Image.new("RGB", (size[0] * k, size[1] * k), ground)
    draw(ImageDraw.Draw(im), lambda *v: [x * k for x in v])
    return im.resize(size, Image.LANCZOS)


def poster(d: ImageDraw.ImageDraw, q) -> None:
    """A white notice with a red heading, blocks of lines under it and a framed box."""
    red, dark, grey = (196, 32, 38), (60, 60, 66), (120, 120, 126)
    d.rectangle(q(8, 8, 120, 34), fill=red)
    d.rectangle(q(16, 16, 84, 20), fill=(245, 235, 235))
    d.rectangle(q(16, 24, 64, 27), fill=(240, 210, 210))
    for row, wide in enumerate((92, 104, 98, 60, 0, 104, 88, 100, 72, 0, 96, 104, 50)):
        heads = row in (0, 5, 10)
        if wide:
            d.rectangle(q(12, 44 + 9 * row, 12 + wide, 44 + 9 * row + (4 if heads else 2)), fill=dark if heads else grey)
    d.rectangle(q(12, 166, 56, 196), outline=red, width=8)
    for y, x in ((170, 116), (179, 108)):
        d.rectangle(q(66, y, x, y + 3), fill=grey)
    d.rectangle(q(66, 188, 112, 194), fill=red)


def lift_sign(d: ImageDraw.ImageDraw, q) -> None:
    """White on blue: a lift's two doors, up and down."""
    white = (238, 242, 248)
    d.rectangle(q(4, 4, 124, 114), outline=white, width=8)
    d.rounded_rectangle(q(16, 20, 60, 78), 24, outline=white, width=16)
    d.line(q(38, 24, 38, 74), fill=white, width=12)
    d.polygon(q(82, 22, 72, 40, 92, 40), fill=white)
    d.polygon(q(82, 76, 72, 58, 92, 58), fill=white)
    d.rectangle(q(16, 90, 108, 94), fill=white)
    d.rectangle(q(16, 100, 84, 103), fill=white)


def add_picture(model, name: str, im: Image.Image, kind: str) -> int:
    data = io.BytesIO()
    im.save(data, kind, quality=88)
    g = model.g
    g["images"].append({"name": name, "mimeType": f"image/{kind.lower()}", "bufferView": model.view(data.getvalue())})
    g.setdefault("samplers", []).append({"magFilter": 9729, "minFilter": 9987, "wrapS": 10497, "wrapT": 10497})
    g["textures"].append({"source": len(g["images"]) - 1, "sampler": len(g["samplers"]) - 1})
    return len(g["textures"]) - 1


def onto_faces(uv: np.ndarray, at: np.ndarray, faces: np.ndarray) -> np.ndarray:
    """The whole picture on each box, read from the terminal's side: there the left of the track is on the left."""
    out, done = uv.copy(), set()
    for f in range(0, len(faces), BOX):
        v = np.unique(faces[f:f + BOX])
        assert not done & set(v.tolist()), "two boxes share corners"
        done |= set(v.tolist())
        low, high = at[v].min(0), at[v].max(0)
        out[v] = np.stack([(high[1] - at[v, 1]) / (high[1] - low[1]), (high[2] - at[v, 2]) / (high[2] - low[2])], 1)
    return out


def main(source: Path, target: Path) -> None:
    from check_floor_mats import in_world
    from gltf_patch import Patch
    from people_benches import line_points, to_track
    model = Patch(source)
    assert not any(i.get("name") == "sfo_steel_sheets" for i in model.g["images"]), "this model has them already"
    line = line_points("centerline_red")
    line = line[line[:, 0] < -15300]
    sheets = add_picture(model, "sfo_steel_sheets", steel_sheets(), "JPEG")
    notices = {"stn_sfo_sign": add_picture(model, "sfo_poster", drawing((128, 208), (236, 236, 232), poster), "PNG"),
               "stn_sfo_call_sign": add_picture(model, "sfo_lift_sign", drawing((128, 118), (14, 74, 150), lift_sign), "PNG")}
    changed = set()
    for i, (turn, move) in in_world(model.g).items():
        for part in model.g["meshes"][model.g["nodes"][i]["mesh"]]["primitives"]:
            m = model.g["materials"][part["material"]]
            name, look = m["name"], m["pbrMetallicRoughness"]
            if name.startswith("stn_sfo_steel.") and "-15673" not in name:  # that stretch holds the fare gates and posts
                look.update(baseColorFactor=STEEL["color"], metallicFactor=STEEL["metal"], roughnessFactor=STEEL["rough"], baseColorTexture={"index": sheets})
            elif name == "stn_sfo_pane":
                look.update(baseColorFactor=GLASS["color"], roughnessFactor=GLASS["rough"])
                m.pop("emissiveFactor", None)
            elif name in notices:
                look.update(baseColorFactor=[1, 1, 1, 1], baseColorTexture={"index": notices[name]})
                m.update(emissiveFactor=[HALL_LIGHT] * 3, emissiveTexture={"index": notices[name]})
                at = to_track(model.array(part["attributes"]["POSITION"]).astype(float) @ turn.T + move, line)
                uv = onto_faces(model.array(part["attributes"]["TEXCOORD_0"]), at, model.array(part["indices"]).reshape(-1, 3))
                part["attributes"]["TEXCOORD_0"] = model.accessor(uv.astype("<f4"))
            else:
                continue
            changed.add(name)
    assert {"stn_sfo_pane", *notices} <= changed and len(changed) >= 6, changed
    model.write(target)
    print("changed", sorted(changed), target.stat().st_size)


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
