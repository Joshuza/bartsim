"""The three advert posters in the old train cars, from the stations' campaigns (blender/station_posters_drawn.py).

  tools/lidar/.venv/bin/python pipeline/car_ads.py draw          draws them for blender/legacy_saloon_signs.py, which has no Pillow
  tools/lidar/.venv/bin/python pipeline/car_ads.py patch FOLDER  puts them on the printed sheet of the three cars in FOLDER,
                                                                 and leaves the geometry and the other pictures as they are
  python3 pipeline/car_ads.py sums                               writes the checksums sim/test-models/stationAds.test.js compares
"""
from __future__ import annotations

import hashlib
import io
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "blender"), str(ROOT / "pipeline")]
from station_ads import read_glb, replaced, write_glb  # noqa: E402

POSTERS = ROOT / "data" / "train" / "legacy" / "tex" / "legacy_posters.npy"
SHEET = "legacy_signs"
CARS = tuple(f"legacy_{c}_car.glb" for c in "abc")
# where each poster is on the sheet (SIGN_BOXES in legacy_saloon_parts.py, which only Blender can import), and which advert it is
SLOTS = {"poster_a": ((1248, 0, 1628, 500), 0), "poster_b": ((1636, 0, 2016, 500), 7), "poster_c": ((1248, 508, 1628, 1008), 13)}
SUMS = ROOT / "sim" / "test" / "fixtures" / "otherAds.json"
SIGN_MODELS = ("sf/open_air/freeway_signs_red_north.glb", "sf/open_air/freeway_signs_red_south.glb")


def draw() -> None:
    import numpy as np
    from station_posters_drawn import poster
    np.save(POSTERS, np.stack([poster(ad, x1 - x0, y1 - y0) for (x0, y0, x1, y1), ad in SLOTS.values()]).astype(np.float32))
    print(f"wrote {POSTERS}")


def picture(tree: dict, data: bytes, name: str) -> bytes:
    texture = next(t for t in tree["textures"] if (t.get("name") or tree["images"][t["source"]].get("name")) == name)
    view = tree["bufferViews"][tree["images"][texture["source"]]["bufferView"]]
    return data[view.get("byteOffset", 0):][:view["byteLength"]]


def patch(folder: Path) -> None:
    import numpy as np
    from PIL import Image
    from PIL.JpegImagePlugin import get_sampling
    posters = np.load(POSTERS)
    for car in CARS:
        tree, data = read_glb(folder / car)
        old = Image.open(io.BytesIO(picture(tree, data, SHEET)))
        sheet = old.convert("RGB")
        for (box, _), art in zip(SLOTS.values(), posters):
            sheet.paste(Image.fromarray((art * 255).round().astype(np.uint8)), box[:2])
        out = io.BytesIO()
        sheet.save(out, "JPEG", qtables=old.quantization, subsampling=get_sampling(old), optimize=True)  # as it was, so the rest hardly changes
        tree, data, found = replaced(tree, data, {SHEET: out.getvalue()})
        assert found == {SHEET}, f"{car} has no {SHEET}"
        write_glb(folder / car, tree, data)
        print(car, len(out.getvalue()), "byte sheet")


def sums() -> None:
    models = {**{f"train/{car}": SHEET for car in CARS}, **{m: "freeway_signs" for m in SIGN_MODELS}}
    SUMS.write_text(json.dumps({m: {name: hashlib.sha256(picture(*read_glb(ROOT / "assets" / m), name)).hexdigest()} for m, name in models.items()}, indent=1) + "\n")
    print(f"wrote {SUMS}")


if __name__ == "__main__":
    if sys.argv[1:] == ["draw"]:
        draw()
    elif len(sys.argv) == 3 and sys.argv[1] == "patch":
        patch(Path(sys.argv[2]))
    elif sys.argv[1:] == ["sums"]:
        sums()
    else:
        raise SystemExit(__doc__)
