"""The construction joints in the pictures of the concrete tunnels as even lines.

  tools/lidar/.venv/bin/python blender/even_joints.py [--from FOLDER] [--out FOLDER] [tunnel.glb ...]     without Blender

tunnel_materials.py draws a joint 12 mm wide every half tile, and a pixel of the picture is 15 mm: the bake met the joint in one
pixel and missed it in the next, so it came out as a row of dark dots. Here the joint keeps its darkness, spread evenly along its
line. New pictures go through even_joints() in tunnel_materials.save_image; the command does the same to finished tunnels.
Run it again and nothing changes: a joint that is even stays as it is. Then make the web copies.
"""
from __future__ import annotations

import argparse
import io
import re
import sys
from pathlib import Path

import numpy as np

SF = Path(__file__).resolve().parents[1] / "assets" / "sf"
HAS_JOINTS = re.compile(r"^(?!steel).*_skin_(v\d_(baseao|emitao)|normal)$")  # a bore of steel has none
REACH_PX = 6  # this far to each side of a joint the picture is made even: the dots, and the grain a JPEG leaves round them
SIDE_PX = 4  # the wall beside a joint is the mean of this many columns
ALONG_PX = 12.0  # how far along the joint the darkness is spread (standard deviation)
DOTTED = 2.0  # a joint is dotted when it changes this many times as much from row to row as the picture does


def joint_columns(width: int) -> list[int]:
    """The columns each joint lies between: a quarter and three quarters of the way along the tile."""
    return [width // 4, 3 * width // 4]


def roughness(picture: np.ndarray) -> tuple[float, float]:
    """How much the joints change from one row to the next, and how much the picture does."""
    change = np.abs(np.diff(picture.astype(float).mean(2), axis=0)).mean(0)
    return float(np.mean([change[c - 1:c + 1].mean() for c in joint_columns(picture.shape[1])])), float(np.median(change))


def along(columns: np.ndarray, spread: float) -> np.ndarray:
    """The columns blurred from row to row."""
    rows = np.arange(-int(3 * spread), int(3 * spread) + 1)
    bell = np.exp(-0.5 * (rows / spread) ** 2)
    padded = np.pad(columns, ((len(rows) // 2,) * 2, (0, 0), (0, 0)), mode="edge")
    return np.apply_along_axis(np.convolve, 0, padded, bell / bell.sum(), "valid")


def even_joints(picture: np.ndarray) -> np.ndarray:
    """A copy of the picture [rows, columns, 3] with its joints even along their length."""
    out = picture.astype(float)
    for c in joint_columns(picture.shape[1]):
        a, b = c - REACH_PX - 1, c + REACH_PX
        share = np.linspace(0, 1, b - a + 1)[None, :, None]
        left, right = (along(out[:, k:k + SIDE_PX].mean(1, keepdims=True), 1.5) for k in (a - SIDE_PX, b + 1))
        wall = left * (1 - share) + right * share  # the wall as it would run on without the joint
        out[:, a:b + 1] = wall + along(out[:, a:b + 1] - wall, ALONG_PX)
    return out.astype(picture.dtype) if np.issubdtype(picture.dtype, np.floating) else np.clip(np.round(out), 0, 255).astype(picture.dtype)


def patch(source: Path, out: Path) -> int:
    """Evens the joints in one finished tunnel's pictures; how many pictures changed."""
    sys.path[:0] = [str(SF.parents[1] / "pipeline")]
    from PIL import Image
    from PIL.JpegImagePlugin import get_sampling
    from station_ads import read_glb, replaced, write_glb
    tree, data = read_glb(source)
    fresh = {}
    for image in tree.get("images", []):
        if not HAS_JOINTS.match(image.get("name", "")):
            continue
        view = tree["bufferViews"][image["bufferView"]]
        old = Image.open(io.BytesIO(data[view.get("byteOffset", 0):][:view["byteLength"]]))
        picture = np.array(old.convert("RGB"))
        joints, wall = roughness(picture)
        if joints < DOTTED * wall:
            continue
        made = io.BytesIO()
        Image.fromarray(even_joints(picture)).save(made, "JPEG", qtables=old.quantization, subsampling=get_sampling(old), optimize=True)
        fresh[image["name"]] = made.getvalue()
    if fresh:
        names = {t.get("name") or tree["images"][t["source"]].get("name") for t in tree["textures"] if "source" in t}
        assert set(fresh) <= names, f"{source.name}: {set(fresh) - names} would stay dotted"
        tree, data, found = replaced(tree, data, fresh)
        assert found == set(fresh)
        out.parent.mkdir(parents=True, exist_ok=True)
        write_glb(out, tree, data)
    return len(fresh)


def main() -> None:
    ask = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ask.add_argument("files", nargs="*", help="names of tunnels, or all of them")
    ask.add_argument("--from", dest="source", type=Path, default=SF / "tunnels")
    ask.add_argument("--out", type=Path)
    args = ask.parse_args()
    for path in [args.source / f for f in args.files] or sorted(p for p in args.source.glob("*.glb") if not p.name.endswith(".web.glb")):
        if count := patch(path, (args.out or args.source) / path.name):
            print(f"{path.name}: {count} pictures")


if __name__ == "__main__":
    main()
