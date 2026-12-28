"""Cut the textures and colours for West Oakland (blender/build_west_oakland.py) out of openly
licensed photos of the station, listed with author and licence in data/stations/west_oakland/sources.csv.

    uv run --with pillow --with numpy pipeline/west_oakland_textures.py

Reads  data/stations/west_oakland/photos/*.jpg
Writes data/stations/west_oakland/tex/<name>.jpg (crops made seamless left to right and top to
       bottom by mirroring a soft band at the edges) and tex/textures.json: for every texture its
       photo, crop box and size on the ground in metres, and the colours sampled for painted parts.
The crop boxes were chosen by eye on the photos; each names what it shows.
"""
import json
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "stations" / "west_oakland"
PHOTOS, TEX = DATA / "photos", DATA / "tex"
SIZE = 512

# name: (photo, crop box x0, y0, x1, y1 in the 1920 px wide photo, metres the texture covers (along, across), what)
CROPS = {
    "board_formed_concrete": ("commons_west_oakland_exterior_2_brokensphere.jpg", (1100, 300, 1500, 440), (3.0, 1.0),
                              "the station's board-formed concrete fascia: parapets, deck edges, pier caps"),
    "platform_concrete": ("commons_west_oakland_platform_brokensphere.jpg", (1250, 950, 1650, 1070), (2.0, 1.0),
                          "the platform's concrete surface, overcast"),
    "trackway_slab": ("../photos_tube/commons_train_exiting_transbay_tube_oakland_2018.jpg", (610, 1180, 790, 1420), (1.2, 2.0),
                      "the aerial trackway's concrete slab between the rails, rust-stained"),
    "column_concrete": ("commons_west_oakland_exterior_2_brokensphere.jpg", (1268, 500, 1318, 780), (1.0, 3.0),
                        "a smooth cast concrete column under the station"),
}
# Painted parts: the mean colour of a patch (sRGB 0..1).
COLOURS = {
    "canopy_teal": ("commons_train_at_west_oakland_2018_12.jpg", (140, 488, 700, 520), "the canopy's teal fascia, in sun"),
    "pole_teal": ("commons_train_at_west_oakland_2018_12.jpg", (262, 200, 292, 460), "the light poles"),
    "tactile_yellow": ("commons_train_at_west_oakland_2018_12.jpg", (700, 960, 790, 1060), "the yellow tactile edge strip"),
    "brick_red": ("commons_train_at_west_oakland_2018_12.jpg", (500, 1010, 700, 1026), "the red brick band on the platform"),
    "canopy_underside": ("commons_platforms_west_oakland_2017_12.jpg", (1000, 60, 1300, 200), "the slatted underside of the canopy"),
}


def seamless(img: np.ndarray, band: int = 48) -> np.ndarray:
    """Blend each edge into its mirror so the crop tiles without a visible seam."""
    out = img.astype(np.float32)
    ramp = np.linspace(0, 1, band)[None, :, None]
    for axis in (1, 0):
        out = np.swapaxes(out, 0, 1) if axis == 0 else out
        left, right = out[:, :band].copy(), out[:, -band:].copy()
        out[:, :band] = left * ramp + right * (1 - ramp)
        out[:, -band:] = right * ramp[:, ::-1] + left * (1 - ramp[:, ::-1])
        out = np.swapaxes(out, 0, 1) if axis == 0 else out
    return np.clip(out, 0, 255).astype(np.uint8)


def main() -> None:
    TEX.mkdir(parents=True, exist_ok=True)
    listed = (DATA / "sources.csv").read_text()
    manifest = {"textures": {}, "colours": {}}
    for name, (photo, box, metres, what) in CROPS.items():
        assert Path(photo).name in listed, f"{photo} is not in sources.csv"
        crop = Image.open(PHOTOS / photo).convert("RGB").crop(box).resize((SIZE, SIZE), Image.LANCZOS)
        Image.fromarray(seamless(np.asarray(crop))).save(TEX / f"{name}.jpg", quality=90)
        manifest["textures"][name] = {"file": f"{name}.jpg", "photo": str((PHOTOS / photo).resolve().relative_to(DATA)), "crop": box, "metres": metres, "what": what}
    for name, (photo, box, what) in COLOURS.items():
        assert Path(photo).name in listed, f"{photo} is not in sources.csv"
        rgb = np.asarray(Image.open(PHOTOS / photo).convert("RGB").crop(box), np.float32).reshape(-1, 3).mean(0) / 255
        manifest["colours"][name] = {"srgb": [round(float(c), 3) for c in rgb], "photo": str((PHOTOS / photo).resolve().relative_to(DATA)), "crop": box, "what": what}
    (TEX / "textures.json").write_text(json.dumps(manifest, indent=1))
    assert all((TEX / t["file"]).stat().st_size > 10_000 for t in manifest["textures"].values()), "a crop came out empty"
    print(json.dumps(manifest["colours"], indent=1))


if __name__ == "__main__":
    main()
