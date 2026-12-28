"""Keeps the station advert pictures current.

A station is built and baked with the picture files in data/stations/<key>/, and those can be older than the drawing code.
So each install runs
`patch`, which puts freshly drawn pictures into the finished model, and sim/test-models/stationAds.test.js compares every live
model with the checksums `draw` writes.

  python3 pipeline/station_ads.py draw [part of a model name]     draws the pictures, the builders' files and the checksums
  python3 pipeline/station_ads.py patch MODEL FILE.glb            puts MODEL's pictures into FILE.glb, in place
"""
from __future__ import annotations

import hashlib
import importlib
import json
import os
import shutil
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DRAWN = ROOT / "data" / "stations" / "ads_drawn"  # <model>/<texture name>.jpg
SUMS = ROOT / "sim" / "test" / "fixtures" / "stationAds.json"
JPEG_QUALITY = 90
# the picture files the builders read, so that the baked light also comes from the current adverts
BUILDER_FOLDERS = {
    "16th_mission": "16th_mission/tex", "24th_mission": "24th_mission/tex", "balboa_park": "balboa_park/tex",
    "civic_center": "civic_center/tex", "embarcadero": "embarcadero/tex", "glen_park": "glen_park/tex",
    "montgomery": "montgomery/tex", "powell": "powell/tex", "red_12th_street_oakland_city_center": "red_12th/tex_proc",
    "red_19th_street_oakland": "red_19th/tex_proc", "red_macarthur": "macarthur/tex_proc",
    "red_downtown_berkeley": "downtown_berkeley/tex_proc", "west_oakland": "west_oakland/tex_station",
    "red_north_berkeley": "north_berkeley/tex_proc", "red_richmond": "richmond/tex_proc",
    "red_daly_city": "daly_city/tex_proc",
    "red_colma": "daly_city/tex_proc",  # Colma's cases show Daly City's boards
}


# ---- drawing
class Redirect:
    """station_film with write_image sending the picture to DRAWN/<model> under its own file name."""

    def __init__(self, model: str) -> None:
        self.model = model
        self.film = importlib.import_module("station_film")

    def __getattr__(self, name):
        return getattr(self.film, name)

    def write_image(self, rgb, path: Path, quality: int = JPEG_QUALITY) -> None:
        self.film.write_image(rgb, DRAWN / self.model / Path(path).name, quality)


def with_film(module: str, model: str, call: str, *args) -> None:
    """Runs a station's own drawing function with its picture writer pointed at DRAWN."""
    m = importlib.import_module(module)
    m.F = Redirect(model)
    getattr(m, call)(*args)


def linear(model: str, name: str, picture) -> None:
    importlib.import_module("procedural_textures").save(picture, DRAWN / model / f"{name}.jpg")


def oakland(model: str) -> None:
    import numpy as np
    import station_posters_drawn as ads
    build = importlib.import_module("proc_red_oakland").B
    pairs = np.vstack([ads.row(2 * k, 2, 1024, build.AD_PX) for k in range(build.AD_SLOTS)])
    linear(model, "ads", importlib.import_module("procedural_textures").linear(pairs * 255))


def berkeley(model: str) -> None:
    import numpy as np
    import station_posters_drawn as ads
    count = importlib.import_module("build_station_downtown_berkeley").POSTERS
    row = np.hstack([ads.poster(k + 5, 496, 380) for k in range(count)])
    linear(model, "posters", importlib.import_module("procedural_textures").linear(row * 255))


def airport(model: str) -> None:
    """The one case at SFO, which pipeline/sfo_enclosures.py leaves with a plain notice: an airline's advert, twice its size."""
    import station_posters_drawn as ads
    linear(model, "sfo_poster", importlib.import_module("procedural_textures").linear(ads.poster(8, 256, 416) * 255))


def mission(model: str) -> None:
    with_film("mission_textures", model, "posters", importlib.import_module(f"build_station_{model}").LAYOUT)


def returned(module: str, call: str, name: str):
    """A drawing job for a station whose function returns its picture."""
    return lambda model: linear(model, name, getattr(importlib.import_module(module), call)())


JOBS = {
    "16th_mission": mission,
    "24th_mission": mission,
    "balboa_park": lambda m: with_film("balboa_park_textures", m, "advert_texture"),
    **{key: (lambda m: with_film(f"{m}_textures", m, "advert_atlas")) for key in ("civic_center", "embarcadero", "glen_park", "montgomery", "powell")},
    "red_12th_street_oakland_city_center": oakland,
    "red_19th_street_oakland": oakland,
    "red_downtown_berkeley": berkeley,
    "red_macarthur": returned("proc_macarthur", "posters", "posters"),
    "west_oakland": returned("proc_west_oakland_station", "poster_sheet", "posters"),
    "red_north_berkeley": returned("proc_north_berkeley", "adverts", "ads"),
    "red_richmond": returned("proc_richmond", "advert", "advert"),
    "red_daly_city": returned("proc_daly_city", "boards", "boards"),
    "red_colma": returned("proc_daly_city", "boards", "boards"),
    "red_san_francisco_international_airport": airport,
}


def draw(want: str = "") -> None:
    sys.path.insert(0, str(ROOT / "blender"))
    sums = json.loads(SUMS.read_text()) if SUMS.exists() else {}
    for model, job in JOBS.items():
        if want not in model:
            continue
        job(model)
        pictures = sorted((DRAWN / model).glob("*.jpg"))
        if not pictures:
            raise SystemExit(f"{model}: nothing was drawn")
        sums[model] = {p.stem: hashlib.sha256(p.read_bytes()).hexdigest() for p in pictures}
        for p in pictures if model in BUILDER_FOLDERS else ():  # SFO's is added after the build
            shutil.copy(p, ROOT / "data" / "stations" / BUILDER_FOLDERS[model] / p.name)
        print(model, [p.name for p in pictures], flush=True)
    SUMS.write_text(json.dumps(sums, indent=1, sort_keys=True) + "\n")


# ---- the finished model
def read_glb(path: Path) -> tuple[dict, bytes]:
    raw = path.read_bytes()
    if raw[:4] != b"glTF":
        raise SystemExit(f"{path} is not a glb")
    size = struct.unpack_from("<I", raw, 12)[0]
    return json.loads(raw[20:20 + size]), raw[28 + size:]


def write_glb(path: Path, tree: dict, data: bytes) -> None:
    text = json.dumps(tree, separators=(",", ":"), ensure_ascii=False).encode()
    text += b" " * (-len(text) % 4)
    data += b"\0" * (-len(data) % 4)
    head = struct.pack("<4sII", b"glTF", 2, 28 + len(text) + len(data))
    new = path.with_name(path.name + ".new")
    new.write_bytes(head + struct.pack("<I4s", len(text), b"JSON") + text + struct.pack("<I4s", len(data), b"BIN\0") + data)
    os.replace(new, path)  # the game never reads half a file


def replaced(tree: dict, data: bytes, fresh: dict[str, bytes]) -> tuple[dict, bytes, set[str]]:
    """The model with the pictures named in fresh swapped; everything else keeps its bytes."""
    tree, swaps, found = json.loads(json.dumps(tree)), {}, set()
    for texture in tree.get("textures", []):
        image = tree["images"][texture["source"]] if "source" in texture else {}
        name = texture.get("name") or image.get("name")
        if name in fresh:
            swaps[image["bufferView"]] = fresh[name]
            image["mimeType"] = "image/jpeg"
            found.add(name)
    views, out = tree["bufferViews"], bytearray()
    for i in sorted(range(len(views)), key=lambda k: views[k].get("byteOffset", 0)):
        view = views[i]
        at = view.get("byteOffset", 0)
        part = swaps.get(i, data[at:at + view["byteLength"]])
        out += b"\0" * (-len(out) % 4)
        view["byteOffset"], view["byteLength"] = len(out), len(part)
        out += part
    tree["buffers"][0]["byteLength"] = len(out)
    return tree, bytes(out), found


def patch(model: str, path: Path) -> None:
    if model not in JOBS:
        print(f"{model}: no advert pictures")
        return
    fresh = {p.stem: p.read_bytes() for p in (DRAWN / model).glob("*.jpg")}
    if not fresh:
        raise SystemExit(f"{model}: run `draw` first")
    before = path.stat().st_size
    tree, data, found = replaced(*read_glb(path), fresh)
    if found != set(fresh):
        raise SystemExit(f"{model}: the model has no texture named {sorted(set(fresh) - found)}")
    write_glb(path, tree, data)
    print(f"{model}: {len(found)} advert picture(s) current, {before / 1e6:.2f} -> {path.stat().st_size / 1e6:.2f} MB")


if __name__ == "__main__":
    if sys.argv[1:2] == ["draw"] and len(sys.argv) <= 3:
        draw(*sys.argv[2:])
    elif sys.argv[1:2] == ["patch"] and len(sys.argv) == 4:
        patch(sys.argv[2], Path(sys.argv[3]))
    else:
        raise SystemExit(__doc__)
