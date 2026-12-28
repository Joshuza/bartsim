"""Make the textures of the above-ground model and write their credits.

Run after pipeline/plan_above_ground.py and pipeline/fetch_ortho.py, with the lidar environment:
  tools/lidar/.venv/bin/python pipeline/above_ground_textures.py

Reads  data/above_ground/plan.npz (to know each chunk's ground) and data/above_ground/ortho/. The
       surfaces themselves are drawn, by pipeline/drawn_nature.py (no photo textures ship).
Writes data/above_ground/tex/ortho_<chunk>.jpg  the ground under each 250 m chunk, painted from the map and the aerial
       data/above_ground/tex/{wall,plaster}.jpg  tiling surfaces
       data/above_ground/tex/ivy.png  ivy hanging over the wall tops, with a real cut-out edge
       data/above_ground/tex/textures.json  each texture's extent or tile size in metres
       data/above_ground/sources.csv  every data source of the above-ground model, with licence,
       and the same as assets/sf/above_ground.sources.csv for the simulator's credits panel
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter
from scipy import ndimage

import drawn_nature
from open_air_textures import as_leaf, pt, small_png

ROOT = Path(__file__).resolve().parent.parent
AG = ROOT / "data" / "above_ground"
SRC, TEX = AG / "tex" / "src", AG / "tex"
CHUNK_M = 250.0  # as the tunnel kit, so chunks line up
ORTHO_MAX_PX = 2048
# Linear colours of the film's pale, barely warm concrete and of the stucco behind the cut, as the
# photo textures these replaced had them (set by eye on data/above_ground/shots/above_ground_compare_sim.jpg).
WALL_COLOUR, PLASTER_COLOUR = (0.47, 0.455, 0.392), (0.40, 0.385, 0.355)
IVY_ALBEDO = (0.036, 0.056, 0.028)  # darker than the shrubs, as in the film
ORTHO_ALBEDO = 0.13  # median linear brightness of the far ground's picture (see as_albedo)
DETAIL_M = {"grass": 15.0, "paving": 30.0}  # one repeat of each close-up texture
DETAIL_STRENGTH = 0.7
WARM = (1.05, 1.0, 0.92)
Image.MAX_IMAGE_PIXELS = None

DATA = [
    ("lidar", "https://s3-us-west-2.amazonaws.com/usgs-lidar-public/CA_SanFrancisco_1_B23/ept.json",
     "USGS 3D Elevation Program, CA_SanFrancisco_B23 (2023 collection, published 2024)", "public domain",
     "terrain, wall heights, bridge decks, tree crowns, building heights"),
    ("elevation", "https://elevation.nationalmap.gov/arcgis/rest/services/3DEPElevation/ImageServer",
     "USGS 3D Elevation Program, 3DEPElevation image service (bare-earth DEM)", "public domain",
     "the far view's ground, 12 km around the open stretch (pipeline/fetch_far_terrain.py)"),
    ("orthoimagery", "https://imagery.nationalmap.gov/arcgis/rest/services/USGSNAIPPlus/ImageServer",
     "USGS, USDA FSA, The National Map: NAIP Plus orthoimagery", "public domain", "terrain, roof and tree crown colour"),
    ("openstreetmap", "https://www.openstreetmap.org/copyright", "OpenStreetMap contributors", "ODbL 1.0",
     "building footprints, the other track's position, bridge names, the I-280 carriageways, the far view's buildings"),
    ("street trees", "https://data.sf.gov/d/tkzw-k3nq", "San Francisco Public Works, Street Tree Inventory (DataSF)", "public domain (ODC PDDL 1.0)",
     "which lidar crowns are street trees, and their species (pipeline/fetch_street_trees.py)"),
    ("tree forms", "https://en.wikipedia.org/wiki/Hesperocyparis_macrocarpa", "Wikipedia contributors", "CC BY-SA 4.0",
     "Monterey cypress form: irregular, flat-topped crown in coastal wind; dense foliage sprays"),
    ("tree forms", "https://en.wikipedia.org/wiki/Pinus_radiata", "Wikipedia contributors", "CC BY-SA 4.0",
     "Monterey pine form: straight trunk, upward-pointing branches, rounded top, needles 8 to 15 cm in threes"),
    ("tree forms", "https://www.ctahr.hawaii.edu/gsp/doc/Forestry/Little_Skolmen_CFT/CFT_Eucalyptus_globulus.pdf",
     "Little and Skolmen, Common Forest Trees of Hawaii (USDA Forest Service)", "public domain",
     "blue gum form: tall straight trunk, narrow irregular crown, drooping foliage; smooth pale bark (Wikipedia, Eucalyptus globulus)"),
    ("tree forms", "https://en.wikipedia.org/wiki/Tristaniopsis_laurina", "Wikipedia contributors", "CC BY-SA 4.0",
     "the commonest street tree here (swamp myrtle): 4.6 to 9.1 m, multi-branched, compact crown"),
    ("sky", "https://polyhaven.com/a/autumn_field_puresky", "Poly Haven (Sergej Majboroda, sky edits Jarod Guest)", "CC0 1.0",
     "sky HDRI in the simulator (assets/sky/autumn_field_puresky_2k.hdr)"),
    ("sky", "https://polyhaven.com/a/kloofendal_48d_partly_cloudy_puresky", "Poly Haven (Greg Zaal, sky edits Jarod Guest)", "CC0 1.0",
     "sky HDRI in the simulator (assets/sky/kloofendal_48d_partly_cloudy_puresky_2k.hdr)"),
    ("film", "https://www.youtube.com/watch?v=3-Jrp6it9Ss", "Vincent Woo, Tunnel Vision: An Unauthorized BART Ride (2023)", "All rights reserved; watched and measured only, nothing cut from it",
     "where walls, ivy and overpasses are, checked against frames; the trackbed's colours and the I-280 exit sign's legend"),
]


def as_albedo(img: Image.Image) -> Image.Image:
    """An aerial photo already holds the day's light; as a surface colour lit again in the
    simulator it comes out far too bright. Scale it to the albedo of ordinary ground (about a
    eighth: asphalt and grass are about 0.1, concrete and roofs 0.2 to 0.3), in linear light."""
    lin = (np.asarray(img, np.float32) / 255) ** 2.2
    # The aerial survey has a blue haze: balance the colours so the grey things (roads, roofs,
    # concrete: the least saturated half of the pixels) come out grey on average.
    sat = lin.max(axis=2) - lin.min(axis=2)
    grey = lin[sat <= np.median(sat)].mean(axis=0)
    lin *= grey.mean() / np.maximum(grey, 1e-4)
    lin *= ORTHO_ALBEDO / max(float(np.median(lin.mean(axis=2))), 1e-3)
    return Image.fromarray((np.clip(lin, 0, 1) ** (1 / 2.2) * 255).astype(np.uint8))


def with_detail(crop: Image.Image, m_per_px: float, grass: Image.Image, paving: Image.Image) -> Image.Image:
    """The aerial photo is about 0.6 m per pixel, a blur from the cab and the chase camera. Lay a
    close-up texture's light and shade over it: grass and planted ground where the photo is green,
    paving elsewhere, each at its real size (DETAIL_M), softened to DETAIL_STRENGTH so the photo's
    colours stay. A slight warm shift takes out the survey's remaining blue haze (WARM)."""
    lin = (np.asarray(crop, np.float32) / 255) ** 2.2
    h, w = lin.shape[:2]
    rgb = lin.mean(axis=(0, 1))
    green = np.asarray(Image.fromarray(np.uint8(255 * np.clip((lin[..., 1] - lin[..., [0, 2]].max(axis=2)) / 0.02 + 0.5, 0, 1)))
                       .filter(ImageFilter.GaussianBlur(3)), np.float32)[..., None] / 255
    detail = []
    for img, size_m in ((grass, DETAIL_M["grass"]), (paving, DETAIL_M["paving"])):
        lum = ((np.asarray(img.convert("L"), np.float32) / 255) ** 2.2)
        tile_px = max(4, int(round(size_m / m_per_px)))
        lum = np.array(Image.fromarray(lum).resize((tile_px, tile_px), Image.BILINEAR), np.float32)
        lum /= lum.mean()
        reps = (h // tile_px + 1, w // tile_px + 1)
        detail.append(np.tile(lum, reps)[:h, :w, None])
    d = green * detail[0] + (1 - green) * detail[1]
    out = lin * d ** DETAIL_STRENGTH * np.array(WARM, np.float32) * float(rgb.mean() / max((rgb * np.array(WARM)).mean(), 1e-6))
    return Image.fromarray((np.clip(out, 0, 1) ** (1 / 2.2) * 255).astype(np.uint8))


def painted_ground(name: str, box: tuple[float, float, float, float], size: tuple[int, int]) -> Image.Image:
    """The ground of a box as the rest of the line's near ground is painted (open_air_ground.py): streets, sidewalks and car parks
    from the map, plants and bare earth where the aerial shows them. The aerial itself was a pale smear with cars and red roofs
    in it, and lamps stood along streets nobody could see."""
    import open_air_ground as og  # noqa: PLC0415  (it reads the whole line, which the drawn surfaces do not need)
    import red_line_ground as rg  # noqa: PLC0415

    line, path = rg.Line(), AG / "ortho" / f"naip_{name}"
    if not path.exists():
        rg.photo(line, box, 0.3, path)
    photo = Image.open(path).convert("RGB").resize(size, Image.LANCZOS)
    px_m = (box[2] - box[0]) / size[0]
    soft = np.asarray(photo.filter(ImageFilter.GaussianBlur(1.0)))
    kinds = og.classes(line, og.osm_ground(line, box, Path(name).stem), np.array(box), soft, None, og.mapped_areas(line))
    colours = og.paint(kinds, og.lot_paint(og.unblued(np.asarray(photo)), px_m), px_m, seed=int(abs(box[0])))
    return Image.fromarray((colours + 0.5).clip(0, 255).astype(np.uint8))


def ortho_chunks(info: dict) -> dict:
    """Paint each chunk's ground and record the picture's extent in metres."""
    plan = np.load(AG / "plan.npz")
    track = np.array(json.loads((ROOT / "assets" / "sf" / "centerline.json").read_text())["points"])
    ortho = Image.open(AG / "ortho" / "ortho.jpg")
    W, H = ortho.size
    sx, sy = W / (info["x1"] - info["x0"]), H / (info["y1"] - info["y0"])
    out = {}
    s = plan["s"]
    edges = np.arange(0.0, s[-1] + 1e-6, CHUNK_M)
    edges[-1] = s[-1] if s[-1] - edges[-1] < CHUNK_M / 4 else edges[-1]
    edges = np.unique(np.append(edges, s[-1]))
    for a, b in zip(edges, edges[1:]):
        rows = (s >= a - 2) & (s <= b + 2)
        px, py = (np.interp(s[rows], track[:, 0], track[:, k]) for k in (1, 2))
        tx = np.interp(s[rows] + 1, track[:, 0], track[:, 1]) - np.interp(s[rows] - 1, track[:, 0], track[:, 1])
        ty = np.interp(s[rows] + 1, track[:, 0], track[:, 2]) - np.interp(s[rows] - 1, track[:, 0], track[:, 2])
        norm = np.hypot(tx, ty)
        nx, ny = -ty / norm, tx / norm
        X = px[:, None] + plan["l"][rows] * nx[:, None]
        Y = py[:, None] + plan["l"][rows] * ny[:, None]
        x0, x1, y0, y1 = X.min() - 2, X.max() + 2, Y.min() - 2, Y.max() + 2
        box = (int((x0 - info["x0"]) * sx), int((info["y1"] - y1) * sy), int((x1 - info["x0"]) * sx), int((info["y1"] - y0) * sy))
        name = f"ortho_s{round(a):05d}_s{round(b):05d}.jpg"
        # the extent of the pixels actually cropped (integer pixel box)
        e = {"s0": float(a), "s1": float(b), "x0": info["x0"] + box[0] / sx, "x1": info["x0"] + box[2] / sx,
             "y1": info["y1"] - box[1] / sy, "y0": info["y1"] - box[3] / sy}
        scale = min(1.0, ORTHO_MAX_PX / max(box[2] - box[0], box[3] - box[1]))
        painted_ground(name, (e["x0"], e["y0"], e["x1"], e["y1"]), (int((box[2] - box[0]) * scale), int((box[3] - box[1]) * scale))).save(TEX / name, quality=88)
        out[name] = e
    return out


def road_squares() -> None:
    """I-280's road beside the cut, one square per lane count. The Cab Cam at 116.5 s shows
    its lanes at 0.16 in scene light (pipeline/grade_model.py), as light as the aerial photo's lanes
    against the streets' asphalt: concrete paving. The Red Line's asphalt (about 0.04) would render
    about a third as bright, so the squares take open_air_freeway's road with its concrete colour."""
    import open_air_freeway as fw  # noqa: PLC0415  (only this step needs it)

    for n in sorted({c["lanes"] for c in json.loads((AG / "plan.json").read_text()).get("freeway", [])}):
        pt.save(fw.road_texture(n, colour=fw.CONCRETE), TEX / f"freeway_road_{n}.jpg")


def write_sources(path: Path) -> None:
    with open(path, "w", newline="") as f:
        out = csv.writer(f)
        out.writerow(["kind", "file", "page_url", "file_url", "author", "licence", "use"])
        for kind, url, author, licence, use in DATA:
            out.writerow([kind, "", url, url, author, licence, use])


# [FILM] frames 28620, 28800, 28830 and 29016: the cut's walls are not clean. Rain off the coping
# leaves darker streaks of every length, the concrete is mottled in broad patches, and a dirty band
# runs along the top. GRIME_SIZE_M is the sheet's size (it repeats along the wall every 12 m and
# hangs from each wall's top, build_above_ground.py); the strengths are ASSUMED, matched by eye.
GRIME_SIZE_M = (12.0, 6.0)
GRIME_PX_PER_M = 256
GRIME_STREAKS = 110
GRIME_MOTTLE = 0.22  # broad patches up to this much darker or lighter
GRIME_STREAK_MAX = 0.42  # the darkest a streak gets, at the coping


def grimed_wall(wall: Image.Image) -> Image.Image:
    """The tiling concrete (3 m) laid out over a GRIME_SIZE_M sheet with streaks, mottling and a
    dirty top band over it, seamless along the wall. The top row is the wall's coping."""
    w, h = (round(m * GRIME_PX_PER_M) for m in GRIME_SIZE_M)
    tile = round(3.0 * GRIME_PX_PER_M)
    t = np.asarray(wall.resize((tile, tile), Image.LANCZOS), np.float32) / 255
    base = np.tile(t, (h // tile + 1, w // tile + 1, 1))[:h, :w] ** 2.2
    rng = np.random.default_rng(28800)
    mottle = sum(ndimage.gaussian_filter(rng.standard_normal((h, w)), size * GRIME_PX_PER_M, mode="wrap") * size for size in (0.3, 1.2))
    mottle *= GRIME_MOTTLE / max(1e-6, np.abs(mottle).max())
    dark = np.zeros((h, w), np.float32)
    y = np.arange(h)[:, None] / GRIME_PX_PER_M  # metres below the coping
    x = np.arange(w)[None, :] / GRIME_PX_PER_M
    for _ in range(GRIME_STREAKS):
        x0, width = rng.uniform(0, GRIME_SIZE_M[0]), rng.uniform(0.04, 0.4)
        length, strength = rng.uniform(0.3, 4.5), rng.uniform(0.3, 1.0) * GRIME_STREAK_MAX
        dx = (x - x0 + GRIME_SIZE_M[0] / 2) % GRIME_SIZE_M[0] - GRIME_SIZE_M[0] / 2  # wraps round the sheet's ends
        across = np.exp(-(dx / width) ** 2)
        down = np.clip(1 - y / length, 0, 1) ** 1.5
        dark = np.maximum(dark, strength * across * down)
    dark = ndimage.gaussian_filter(dark, (6, 2), mode="wrap")
    band = 0.12 * np.exp(-y / 0.12)  # the dirty strip under the coping
    out = base * ((1 - dark) * (1 - band) * (1 + mottle))[..., None]
    return Image.fromarray((np.clip(out, 0, 1) ** (1 / 2.2) * 255).astype(np.uint8))


def main() -> None:
    pt.save(drawn_nature.formed_wall(WALL_COLOUR), TEX / "wall.jpg", quality=88)
    grimed_wall(Image.open(TEX / "wall.jpg")).save(TEX / "wall_grime.jpg", quality=85)
    pt.save(drawn_nature.stucco(PLASTER_COLOUR), TEX / "plaster.jpg", quality=88)
    small_png(as_leaf(drawn_nature.ivy(), IVY_ALBEDO), TEX / "ivy.png")
    SRC.mkdir(parents=True, exist_ok=True)
    for kind in DETAIL_M:  # red_line_ground.py lays them over its aerial
        shade = np.repeat(drawn_nature.luminance_detail(kind)[..., None] * 0.2, 3, axis=2)
        pt.save(shade, SRC / f"detail_{kind}.png")
    road_squares()
    info = json.loads((AG / "ortho" / "ortho.json").read_text())
    textures = {"tiles_m": {"wall.jpg": [3.0, 3.0], "wall_grime.jpg": list(GRIME_SIZE_M), "plaster.jpg": [3.0, 3.0], "ivy.png": [6.0, 3.0]},
                "ortho": ortho_chunks(info)}
    (TEX / "textures.json").write_text(json.dumps(textures, indent=1))
    for path in (AG / "sources.csv", ROOT / "assets" / "sf" / "above_ground.sources.csv"):  # the second is for the credits panel
        write_sources(path)
    # Check: the ivy keeps a solid top and a ragged, partly transparent bottom edge.
    a = np.asarray(Image.open(TEX / "ivy.png").convert("RGBA"))[..., 3]  # small_png may store a palette
    assert a[:200].min() > 200 and 0.2 < (a[330:] > 0).mean() < 0.95, "ivy cut-out looks wrong"
    _, sat, val = (np.asarray(c) for c in Image.open(TEX / "ivy.png").convert("RGB").convert("HSV").split())
    assert ((sat < 70) & (val > 140)).mean() < 0.02, "ivy still has white glare speckle"
    print(f"wrote {len(textures['ortho'])} ortho crops and the tiling textures to {TEX}; credits in {AG / 'sources.csv'}")


if __name__ == "__main__":
    main()
