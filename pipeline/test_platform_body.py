"""python3 pipeline/test_platform_body.py (or tools/lidar/.venv/bin/python): the floor's pictures stay put when its points are
trimmed; a body and core come out of a model cleanly with other pieces added after them."""
import json
import struct
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from platform_body import CORE, CORE_IMAGE, CORE_MATERIAL, CORE_NODE, NODE, Model, add_material, add_node, slid, strip  # noqa: E402


def test_a_trimmed_floor_keeps_its_picture() -> None:
    corners = np.array([[0.0, 0.0], [5.0, 0.0], [5.0, 3.0], [0.0, 3.0]])
    tris = np.array([[0, 1, 2], [0, 2, 3]])
    place = lambda p: np.c_[0.1 + 0.02 * p[:, 1], 0.7 - 0.05 * p[:, 0]]  # noqa: E731  turned and mirrored, as a lightmap packs it
    after = corners.copy()
    after[2] = [2.4, 3.0]
    move = np.array([False, False, True, False])
    assert np.allclose(slid(place(corners), tris, corners, after, move), place(after))
    assert np.allclose(slid(place(corners), tris, corners, corners, ~move & False), place(corners))



def box(shift: float) -> dict[str, np.ndarray]:
    points = np.array([[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0]], float) + [shift, 0, 0]
    return {"points": points, "normals": np.tile([0.0, 0, 1], (4, 1)), "uv": points[:, :2], "colours": np.ones((4, 3)),
            "tris": np.array([[0, 1, 2], [0, 2, 3]])}


def test_body_and_core_come_out_with_pieces_after_them() -> None:
    with tempfile.TemporaryDirectory() as scratch:
        path = Path(scratch) / "m.glb"
        text = json.dumps({"asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": []}], "nodes": [], "meshes": [],
                           "materials": [{"name": "stn_wall"}], "accessors": [], "bufferViews": [], "buffers": [{"byteLength": 0}]}).encode()
        text += b" " * (-len(text) % 4)
        path.write_bytes(b"glTF" + struct.pack("<II", 2, 28 + len(text)) + struct.pack("<I4s", len(text), b"JSON") + text + struct.pack("<I4s", 0, b"BIN\0"))
        m = Model(path)
        m.json["nodes"].append({"mesh": None})  # add_node places a piece like the model's first one: a stand-in, gone at once
        add_node(m, box(0), 0, None, 1, "wall")
        del m.json["nodes"][0]
        m.json["scenes"][0]["nodes"] = [0]
        add_node(m, box(2), add_material(m), None, 1, NODE)
        add_node(m, box(4), add_material(m, CORE, CORE_IMAGE, CORE_MATERIAL, 10497), None, 1, CORE_NODE)
        add_node(m, box(6), add_material(m, CORE, "late_picture", "stn_late"), None, 1, "late")  # a later script's piece, with a picture of its own
        path.write_bytes(m.file())
        m = Model(path)
        assert strip(m, (CORE_NODE,)) and [p.node for p in m.parts] == ["wall", NODE, "late"]
        assert strip(m) and not strip(m)
        path.write_bytes(m.file())
        m = Model(path)
        assert [(p.node, p.material) for p in m.parts] == [("wall", "stn_wall"), ("late", "stn_late")]
        assert np.allclose(m.world(m.parts[1]), box(6)["points"]) and m.json["scenes"][0]["nodes"] == [0, 1]
        late = m.json["materials"][1]["pbrMetallicRoughness"]["baseColorTexture"]["index"]
        assert len(m.json["textures"]) == 1 and m.json["images"][m.json["textures"][late]["source"]]["bufferView"] < len(m.blocks)


if __name__ == "__main__":
    test_a_trimmed_floor_keeps_its_picture()
    test_body_and_core_come_out_with_pieces_after_them()
    print("platform_body: the floor's picture stays put; body and core come out with pieces after them")
