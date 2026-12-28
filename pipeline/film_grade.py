#!/usr/bin/env python3
"""Measure the colour grade of Vincent Woo's film and save it as a 3D lookup table.

The film is graded teal and orange. The sim's textures are kept at true colour,
and the sim applies this table to the whole rendered frame (sim/src/grade.js), so
every station and tunnel gets the film's look in the same way.

How it is measured:

1. Film frames: two frames per San Francisco station while the platform slides
   past (platform entry + 190 and + 440 frames, from assets/sf/film_alignment.json).
   The bottom-right corner carries the film's route-map graphic and is never used.
2. Ungraded references: openly licensed photos of the same platforms from
   Wikimedia Commons (REFERENCES below, credited in assets/grade/refs/refs.json).
3. Surfaces: the same kinds of surface are picked out in every image by rank
   within that image, not by colour, so the grade cannot move them: dark trackway,
   shadowed and mid-grey concrete, white wall panels, light fixtures (neutral ones),
   and the safety-yellow edge strip, warm floors and cool signs (coloured ones).
   Their mean colours, photo against film, are the measurement.
   Photos and film show the same platforms under the same warm station light: the
   photos' concrete and white walls read blue over green 0.965. That cast is taken
   out of both before fitting, so the table carries only what the film's camera and
   grade did. Fitted with it left in, the table turned a true grey yellow (grey 180
   to blue over green 0.945, where Cab Cam's walls read 0.976), and the sim's
   textures are true colour, so every grey station read beige.
4. Per-channel tone curves: for R, G and B separately, a monotone spline (PCHIP)
   through the neutral surfaces' photo -> film values. It is smooth and never folds
   back, so it cannot posterise or invert, and its slope is kept between SLOPE_MIN
   and SLOPE_MAX so it never flattens into a clip. This carries the tone and the
   tint by brightness (teal shadows, warm highlights).
5. Cross-channel term: a 3x3 matrix whose rows sum to 1 (greys pass unchanged),
   held close to identity, fitted so the coloured surfaces land on the film's.
   This carries the saturation and hue change. Colours it pushes out of range are
   desaturated back into range rather than clipped.

Output: assets/grade/film.cube (33^3, input and output in display sRGB, which is
what the sim's grade pass sees) and assets/grade/film_grade.json (the numbers).

    python3 pipeline/film_grade.py            # fetch missing photos, measure, write the table
    python3 pipeline/film_grade.py --no-fetch # use the photos already in assets/grade/refs/
"""
import argparse
import json
import re
import ssl
import subprocess
import tempfile
import time
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.interpolate import PchipInterpolator

ROOT = Path(__file__).resolve().parent.parent
FILM = ROOT / "footage/tunnel_vision_full_2160p.mkv"
ALIGNMENT = ROOT / "assets/sf/film_alignment.json"
REFS_DIR = ROOT / "assets/grade/refs"
OUT_CUBE = ROOT / "assets/grade/film.cube"
OUT_REPORT = ROOT / "assets/grade/film_grade.json"

LUT_SIZE = 33
LUMA = np.array([0.2126, 0.7152, 0.0722])  # Rec. 709 luma weights
FILM_FPS = 24
PLATFORM_FRAME_OFFSETS = (190, 440)  # frames after platform entry; the platform fills the view
WORK_WIDTH = 640  # colour statistics need no more than this
NEUTRAL_FRACTION = 0.4  # the least saturated 40% of an image's pixels count as neutral surfaces
SLOPE_MIN, SLOPE_MAX = 0.35, 2.5  # the curve never goes flat (clips) or steep (bands)
MATRIX_RIDGE = 0.02  # how hard the cross-channel matrix is held to identity


def route_map_mask(height: int, width: int) -> np.ndarray:
    """True where a film pixel may be used: everything but the route-map graphic at the bottom right."""
    keep = np.ones((height, width), bool)
    keep[int(height * 0.40):, int(width * 0.65):] = False
    return keep


# Ungraded references: Commons photos of Market Street and Mission Street platforms.
# Only public domain, CC0, CC BY and CC BY-SA files. "BART platform at Embarcadero
# station, April 2016" (CC0) was looked at and left out: it is itself colour graded.
REFERENCES = [
    "BART 16th Street Mission platform January 2026.jpg",
    "Platform at 16th Street Mission station, September 2017.JPG",
    "24th Street Mission Station 2976 14.JPG",
    "24th Street Mission Station 2973 11.JPG",
    "BART platform at Embarcadero station, October 2017.JPG",
    "BART platform at Montgomery station, November 2017.jpg",
    "Montgomery BART station platform 1.JPG",
    "BART platform at Powell Street station, September 2017.JPG",
    "Powell St. Station BART platform 1.JPG",
    "Civic Center UN Plaza BART 2022.jpg",
    "New trains at 24th Street Mission station, February 2019.jpg",
    "Embarcadero BART station platform 1.JPG",
]
COMMONS_DELAY_S = 2  # Commons answers 429 to fast repeated requests
OPEN_LICENSES = re.compile(r"^(CC0|Public domain|CC BY(-SA)? [234]\.0)$")


def fetch_references() -> None:
    """Download any missing reference photo (1600 px thumbnails) with its author and licence."""
    REFS_DIR.mkdir(parents=True, exist_ok=True)
    credits_path = REFS_DIR / "refs.json"
    credits = json.loads(credits_path.read_text()) if credits_path.exists() else []
    have = {c["title"] for c in credits}
    context = _ssl_context()
    for title in REFERENCES:
        if "File:" + title in have:
            continue
        time.sleep(COMMONS_DELAY_S)
        query = urllib.parse.urlencode({
            "action": "query", "format": "json", "titles": "File:" + title,
            "prop": "imageinfo", "iiprop": "url|extmetadata", "iiurlwidth": 1600,
        })
        info = _get_json(f"https://commons.wikimedia.org/w/api.php?{query}", context)
        page = next(iter(info["query"]["pages"].values()))
        image = page["imageinfo"][0]
        meta = image["extmetadata"]
        licence = meta["LicenseShortName"]["value"]
        if not OPEN_LICENSES.match(licence):
            print(f"skipped {title}: licence {licence}")
            continue
        data = _get(image["thumburl"], context)
        if data[:3] != b"\xff\xd8\xff":  # downloads are untrusted: accept JPEG data only
            print(f"skipped {title}: not a JPEG")
            continue
        name = f"ref{len(credits):02d}.jpg"
        (REFS_DIR / name).write_bytes(data)
        author = re.sub(r"<[^>]+>", "", meta.get("Artist", {}).get("value", "")).strip()
        credits.append({"file": name, "title": "File:" + title, "url": image["descriptionurl"], "author": author, "license": licence})
        print(f"fetched {name}: {title} by {author}, {licence}")
    credits_path.write_text(json.dumps(credits, indent=1) + "\n")


def _ssl_context() -> ssl.SSLContext:
    try:
        import certifi  # python.org builds on macOS ship without system certificates
        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        return ssl.create_default_context()


def _get(url: str, context: ssl.SSLContext) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "film-grade-research/1.0 (personal non-commercial use)"})
    with urllib.request.urlopen(request, timeout=60, context=context) as response:
        return response.read()


def _get_json(url: str, context: ssl.SSLContext) -> dict:
    return json.loads(_get(url, context))


def film_frames(workdir: Path) -> list[np.ndarray]:
    """Platform frames from the film, as float RGB in 0..1, route-map corner set to NaN."""
    pins = json.loads(ALIGNMENT.read_text())["pins"]
    frames = []
    for pin in pins:
        for offset in PLATFORM_FRAME_OFFSETS:
            frame = pin["entry"] + offset
            path = workdir / f"film_{frame}.png"
            subprocess.run(
                ["nice", "-n", "10", "ffmpeg", "-loglevel", "error", "-threads", "3", "-ss", f"{frame / FILM_FPS:.4f}",
                 "-i", str(FILM), "-frames:v", "1", "-vf", f"scale={WORK_WIDTH}:-2", "-y", str(path)],
                check=True,
            )
            rgb = np.asarray(Image.open(path).convert("RGB"), np.float32) / 255
            rgb[~route_map_mask(*rgb.shape[:2])] = np.nan
            frames.append(rgb)
    return frames


def reference_photos() -> list[np.ndarray]:
    credits = json.loads((REFS_DIR / "refs.json").read_text())
    photos = []
    for credit in credits:
        image = Image.open(REFS_DIR / credit["file"]).convert("RGB")
        image.thumbnail((WORK_WIDTH, WORK_WIDTH))
        photos.append(np.asarray(image, np.float32) / 255)
    return photos


def usable_pixels(image: np.ndarray) -> np.ndarray:
    """The image's pixels as rows of RGB, without the masked (NaN) ones."""
    pixels = image.reshape(-1, 3)
    return pixels[~np.isnan(pixels).any(axis=1)]


NEUTRAL_SURFACES = ("trackway", "shadow", "concrete", "white", "lights")


def surface_means(images: list[np.ndarray]) -> dict[str, np.ndarray]:
    """Mean colour of each kind of surface, averaged over the images (each image counts once).

    Picked out by rank within each image, so a graded and an ungraded picture of the
    same scene pick out the same things:
      trackway  the darkest 10% of the image
      shadow    neutral pixels between 15% and 35% in brightness (concrete in shade)
      concrete  neutral pixels between 35% and 65%
      white     neutral pixels between 75% and 97% (wall panels)
      lights    the brightest 1% (fixtures)
      yellow    strongly saturated yellow (the platform edge strip)
      warm      the most saturated quarter where red leads (terracotta and wood floors)
      cool      the most saturated quarter where blue leads (signs, train livery)
    "Neutral" means saturation (chroma over the brightest channel) in the lowest 40%,
    so dark pixels are judged by the same standard as bright ones.
    """
    found = {name: [] for name in (*NEUTRAL_SURFACES, "yellow", "warm", "cool")}
    for image in images:
        pixels = usable_pixels(image)
        luma = pixels @ LUMA
        chroma = pixels.max(axis=1) - pixels.min(axis=1)
        saturation = chroma / np.maximum(pixels.max(axis=1), 1e-3)
        r, g, b = pixels.T
        neutral = saturation <= np.quantile(saturation, NEUTRAL_FRACTION)
        colourful = saturation >= np.quantile(saturation, 0.75)
        yellow_hue = (r > b + 0.25) & (g > b + 0.2) & (np.abs(r - g) < 0.25)
        rank = lambda p: np.quantile(luma, p)  # noqa: E731
        picks = {
            "trackway": luma <= rank(0.10),
            "shadow": neutral & (luma >= rank(0.15)) & (luma < rank(0.35)),
            "concrete": neutral & (luma >= rank(0.35)) & (luma < rank(0.65)),
            "white": neutral & (luma >= rank(0.75)) & (luma < rank(0.97)),
            "lights": luma >= rank(0.99),
            "yellow": yellow_hue & (saturation >= np.quantile(saturation, 0.9)),
            "warm": colourful & ~yellow_hue & (r > g) & (g > b),
            "cool": colourful & (b > r),
        }
        for name, pick in picks.items():
            if pick.sum() >= 50:  # too few pixels is noise, not a surface
                found[name].append(pixels[pick].mean(axis=0))
    return {name: np.mean(means, axis=0) for name, means in found.items() if means}


def light_cast(photos: list[np.ndarray]) -> np.ndarray:
    """The station light's tint in the photos: each channel over the brightness, on concrete and white walls."""
    surfaces = surface_means(photos)
    return np.mean([surfaces[n] / (surfaces[n] @ LUMA) for n in ("concrete", "white")], axis=0)


def tone_curve(photo: np.ndarray, film: np.ndarray) -> PchipInterpolator:
    """A smooth, rising curve for one channel through the neutral surfaces' (photo, film) values."""
    order = np.argsort(photo)
    x, y = photo[order], film[order]
    # Keep every step rising and within the slope limits: a slope near 0 is a clip, a large one bands.
    for i in range(1, len(x)):
        x[i] = max(x[i], x[i - 1] + 0.02)
        y[i] = y[i - 1] + np.clip((y[i] - y[i - 1]) / (x[i] - x[i - 1]), SLOPE_MIN, SLOPE_MAX) * (x[i] - x[i - 1])
    # Extend to 0 and 1 along the end slopes, so the curve covers the whole input range.
    low_slope = (y[1] - y[0]) / (x[1] - x[0])
    high_slope = (y[-1] - y[-2]) / (x[-1] - x[-2])
    x = np.concatenate([[0.0], x, [1.0]])
    y = np.concatenate([[y[0] - x[1] * low_slope], y, [y[-1] + (1 - x[-2]) * high_slope]])
    # Fit inside 0..1 by squeezing toward the middle, not by clamping (clamping would clip).
    if y[0] < 0 or y[-1] > 1:
        mid = np.interp(0.5, x, y)
        squeeze = min(1.0, mid / (mid - y[0]) if y[0] < 0 else 1.0, (1 - mid) / (y[-1] - mid) if y[-1] > 1 else 1.0)
        y = mid + (y - mid) * squeeze
    return PchipInterpolator(x, y)


def cross_channel_matrix(curved: dict[str, np.ndarray], film: dict[str, np.ndarray]) -> np.ndarray:
    """A 3x3 matrix M with film ≈ M · curved over all surfaces, held close to identity.

    Every row of M sums to 1, so a neutral grey passes through unchanged and M only
    changes colour (saturation and hue), never the tone the curves already set.
    Written as M = I + D, each row of D is (d0, d1, -d0 - d1); ridge least squares
    on (d0, d1) keeps the correction mild.
    """
    names = [n for n in curved if n in film]
    c = np.array([curved[n] for n in names])  # surfaces x RGB
    f = np.array([film[n] for n in names])
    basis = np.stack([c[:, 0] - c[:, 2], c[:, 1] - c[:, 2]], axis=1)  # D_row · c = d0 (c0 - c2) + d1 (c1 - c2)
    matrix = np.eye(3)
    for row in range(3):
        d = np.linalg.solve(basis.T @ basis + MATRIX_RIDGE * np.eye(2), basis.T @ (f[:, row] - c[:, row]))
        matrix[row] += [d[0], d[1], -d[0] - d[1]]
    return matrix


def fit_into_gamut(rgb: np.ndarray) -> np.ndarray:
    """Pull colours the matrix pushed past 0..1 toward their own grey, just far enough.

    Clamping each channel would flatten the most saturated colours into one; this
    keeps their brightness and hue and gives up only the excess saturation.
    """
    luma = np.clip(rgb @ LUMA, 0, 1)[:, None]
    excess = rgb - luma
    with np.errstate(divide="ignore", invalid="ignore"):
        room = np.where(excess > 0, (1 - luma) / excess, np.where(excess < 0, -luma / excess, np.inf))
    return luma + excess * np.clip(room.min(axis=1, keepdims=True), 0, 1)


def apply_grade(rgb: np.ndarray, curves: list[PchipInterpolator], matrix: np.ndarray) -> np.ndarray:
    """The grade on any array of RGB values in 0..1 (last axis is the channel)."""
    curved = np.stack([curves[c](rgb[..., c]) for c in range(3)], axis=-1)
    flat = np.einsum("ij,nj->ni", matrix, curved.reshape(-1, 3))
    return fit_into_gamut(flat).reshape(rgb.shape)


def write_cube(path: Path, curves: list[PchipInterpolator], matrix: np.ndarray) -> None:
    """Write the .cube table: red varies fastest, as the format requires."""
    axis = np.linspace(0, 1, LUT_SIZE)
    b, g, r = np.meshgrid(axis, axis, axis, indexing="ij")
    table = apply_grade(np.stack([r, g, b], axis=-1).reshape(-1, 3), curves, matrix)
    lines = [
        "# Colour grade of Tunnel Vision (Vincent Woo), measured by pipeline/film_grade.py",
        'TITLE "bartsim film grade"',
        f"LUT_3D_SIZE {LUT_SIZE}",
        "DOMAIN_MIN 0 0 0",
        "DOMAIN_MAX 1 1 1",
    ]
    lines += [f"{v[0]:.6f} {v[1]:.6f} {v[2]:.6f}" for v in table]
    path.write_text("\n".join(lines) + "\n")


def self_check(curves: list[PchipInterpolator], matrix: np.ndarray) -> None:
    """The grade must be rising on every channel, stay inside 0..1, and leave greys grey-ish."""
    x = np.linspace(0, 1, 1024)
    for channel, curve in zip("RGB", curves):
        y = curve(x)
        assert np.all(np.diff(y) > 0), f"{channel} curve is not rising everywhere"
        assert y.min() >= 0 and y.max() <= 1, f"{channel} curve leaves 0..1"
    assert np.allclose(matrix.sum(axis=1), 1), "matrix rows must sum to 1"
    assert np.abs(matrix - np.eye(3)).max() < 0.6, "cross-channel term is no longer a mild correction"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--no-fetch", action="store_true", help="do not download missing reference photos")
    args = parser.parse_args()
    if not args.no_fetch:
        fetch_references()

    with tempfile.TemporaryDirectory() as workdir:
        film = film_frames(Path(workdir))
    photos = reference_photos()

    cast = light_cast(photos)
    film = [np.clip(f / cast, 0, 1) for f in film]
    photos = [np.clip(p / cast, 0, 1) for p in photos]
    film_surfaces = surface_means(film)
    photo_surfaces = surface_means(photos)
    neutral = [n for n in NEUTRAL_SURFACES if n in film_surfaces and n in photo_surfaces]
    curves = [
        tone_curve(np.array([photo_surfaces[n][c] for n in neutral]), np.array([film_surfaces[n][c] for n in neutral]))
        for c in range(3)
    ]
    curved_photos = [np.stack([curves[c](p[..., c]) for c in range(3)], axis=-1) for p in photos]
    matrix = cross_channel_matrix(surface_means(curved_photos), film_surfaces)
    self_check(curves, matrix)
    graded_surfaces = surface_means([apply_grade(p, curves, matrix) for p in photos])

    OUT_CUBE.parent.mkdir(parents=True, exist_ok=True)
    write_cube(OUT_CUBE, curves, matrix)

    to_255 = lambda v: [round(float(x) * 255, 1) for x in v]  # noqa: E731
    report = {
        "what": "colour grade of the film, ungraded photo colour -> film colour, display sRGB; see pipeline/film_grade.py",
        "film_frames": len(film),
        "reference_photos": len(photos),
        "light_cast": [round(float(v), 4) for v in cast],
        "tone_curves": {
            ch: {"in": [round(float(v), 3) for v in curves[i].x], "out": [round(float(v), 4) for v in curves[i](curves[i].x)]}
            for i, ch in enumerate("RGB")
        },
        "cross_channel_matrix": [[round(float(v), 4) for v in row] for row in matrix],
        "surfaces_0_255": {
            name: {"photo": to_255(photo_surfaces[name]), "photo_graded": to_255(graded_surfaces[name]), "film": to_255(film_surfaces[name])}
            for name in film_surfaces if name in photo_surfaces and name in graded_surfaces
        },
    }
    OUT_REPORT.write_text(json.dumps(report, indent=1) + "\n")
    print(f"wrote {OUT_CUBE} and {OUT_REPORT}")
    for name, row in report["surfaces_0_255"].items():
        print(f"{name:9s} photo {row['photo']}  graded {row['photo_graded']}  film {row['film']}")
    print("matrix", report["cross_channel_matrix"])


if __name__ == "__main__":
    main()
