"""Tools for measuring a station from the cab film and from photos, and for cutting textures.

Plain numpy (plus Pillow when it is installed), so it runs in system Python or inside Blender.
Used by blender/station_kit.py and the per-station scripts (build_station_<name>.py and
<name>_textures.py). What is here:

  FilmCamera   the cab camera of the film: lens, mount position, where it points.
  Film         the frames of one station pass, each with the camera's arclength.
  rectify, wall_crop   flatten a rectangle of a wall or floor out of a film frame.
  mosaic, plane_ratio  sample many frames onto one plane, to measure where a surface really is.
  homography, photo_plane   flatten a surface out of an ordinary photo from four known points.
  delight      turn a crop into a base-colour texture (keeps small detail, sets the colour).

Station frame used everywhere: s = arclength along the track in metres (assets/sf/centerline.json),
l = metres left of the track centre, u = metres above top of rail.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np

try:  # only needed to read and write images when Pillow is missing (inside Blender)
    import bpy
except ImportError:  # pragma: no cover
    bpy = None

ROOT = Path(__file__).resolve().parent.parent
FILM = ROOT / "footage" / "tunnel_vision_full_2160p.mkv"
FPS = 24


def log(*a: object) -> None:
    print("[station]", *a, flush=True)


@dataclass(frozen=True)
class FilmCamera:
    """Pinhole camera on the nose of the train, level, aimed along the track.

    Measured: fx 1022 px at 1920 wide from counting
    tunnel liner rings; mount 1.13 m left of track centre and 2.0 m above top of rail from
    fitting the rails; vanishing point at 49.5 % across, 49 % down (docs/footage-map.md).
    """
    fx: float = 1022.0
    cx: float = 950.0
    cy: float = 529.0
    left: float = 1.13
    up: float = 2.0
    width: int = 1920
    height: int = 1080

    def scaled(self, width: int) -> "FilmCamera":
        k = width / self.width
        return FilmCamera(self.fx * k, self.cx * k, self.cy * k, self.left, self.up, width, round(self.height * k))

    def project(self, cam_s: float, s: np.ndarray, l: np.ndarray, u: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Pixel x, y and distance ahead of station points seen from arclength cam_s."""
        z = np.asarray(s, np.float64) - cam_s
        zs = np.where(z > 0.05, z, np.inf)
        return self.cx - self.fx * (l - self.left) / zs, self.cy - self.fx * (u - self.up) / zs, z

    def hfov(self) -> float:
        return 2 * math.atan(self.width / 2 / self.fx)


# The film's route-map graphic, as fractions of the frame: never sample inside it.
GRAPHIC = (0.725, 0.61, 1.0, 1.0)  # x0, y0, x1, y1


def read_image(path: Path) -> np.ndarray:
    """Image as float32 [h, w, 3] in 0..1, top row first, values as stored."""
    try:
        from PIL import Image
        return np.asarray(Image.open(path).convert("RGB"), np.float32) / 255.0
    except ImportError:
        img = bpy.data.images.load(str(path), check_existing=False)
        w, h = img.size
        px = np.empty(w * h * 4, np.float32)
        img.pixels.foreach_get(px)
        bpy.data.images.remove(img)
        return px.reshape(h, w, 4)[::-1, :, :3]


def write_image(rgb: np.ndarray, path: Path, quality: int = 92) -> None:
    """Save float [h, w, 3 or 4] 0..1 (top row first) as PNG or JPEG by suffix."""
    path.parent.mkdir(parents=True, exist_ok=True)
    rgb = np.clip(rgb, 0, 1)
    try:
        from PIL import Image
        im = Image.fromarray((rgb * 255 + 0.5).astype(np.uint8))
        im.save(path, quality=quality) if path.suffix.lower() in (".jpg", ".jpeg") else im.save(path)
    except ImportError:
        h, w, c = rgb.shape
        img = bpy.data.images.new("station_tmp", w, h, alpha=c == 4)
        px = np.ones((h, w, 4), np.float32)
        px[..., :c] = rgb[::-1]
        img.pixels.foreach_set(px.ravel())
        img.filepath_raw = str(path)
        img.file_format = "JPEG" if path.suffix.lower() in (".jpg", ".jpeg") else "PNG"
        img.save()
        bpy.data.images.remove(img)


def bilinear(img: np.ndarray, x: np.ndarray, y: np.ndarray, film: bool = True,
             graphic: tuple[float, float, float, float] = GRAPHIC) -> tuple[np.ndarray, np.ndarray]:
    """Colour at pixel positions and whether each is inside the frame (and, for film frames,
    off the route-map graphic; graphic is its box as fractions, taller at the southern stations,
    where the route list above the train is longer)."""
    h, w = img.shape[:2]
    ok = (x >= 0) & (x < w - 1) & (y >= 0) & (y < h - 1)
    if film:
        ok &= ~((x > graphic[0] * w) & (y > graphic[1] * h))
    x0 = np.clip(np.floor(x), 0, w - 2).astype(np.int32)
    y0 = np.clip(np.floor(y), 0, h - 2).astype(np.int32)
    ax = np.clip(x - x0, 0, 1)[..., None].astype(np.float32)
    ay = np.clip(y - y0, 0, 1)[..., None].astype(np.float32)
    col = (img[y0, x0] * (1 - ax) + img[y0, x0 + 1] * ax) * (1 - ay) + (img[y0 + 1, x0] * (1 - ax) + img[y0 + 1, x0 + 1] * ax) * ay
    return col, ok


class Film:
    """Frames of one station pass, each with the camera's arclength.

    frame_dir holds every frame at 1920 wide (for mosaics); ref_dir is where single 4K frames
    are extracted to for texture crops (wall_crop)."""

    def __init__(self, frame_dir: Path, frames: np.ndarray, arclength: np.ndarray, cam: FilmCamera = FilmCamera(),
                 pattern: str = "{:06d}.jpg", ref_dir: Path | None = None) -> None:
        self.dir, self.frames, self.s, self.cam, self.pattern = Path(frame_dir), np.asarray(frames), np.asarray(arclength, float), cam, pattern
        self.ref_dir = Path(ref_dir) if ref_dir else self.dir
        self._cache: dict[int, np.ndarray] = {}

    @classmethod
    def from_travel(cls, frame_dir: Path, travel_json: Path, s_first: float, metres: float, **kw: object) -> "Film":
        """Per-frame travel in arbitrary units (pipeline/recon/station_ray_timing.py), scaled so the pass covers `metres`."""
        d = json.loads(Path(travel_json).read_text())
        t = np.array(d["travel"], float)
        return cls(frame_dir, np.array(d["frame"]), s_first + (t - t[0]) / (t[-1] - t[0]) * metres, **kw)

    @classmethod
    def from_alignment(cls, frame_dir: Path, first: int, last: int, **kw: object) -> "Film":
        """Frames first..last with the camera arclength of assets/sf/film_alignment.json, which
        covers the whole SF stretch (pinned at every platform entry and stop). For stations
        without a trial reconstruction; retimed() then corrects it on the door tiles."""
        a = json.loads((ROOT / "assets" / "sf" / "film_alignment.json").read_text())
        frames = np.arange(first, last + 1)
        return cls(frame_dir, frames, np.asarray(a["arclength_m"], float)[frames - a["first_frame"]], **kw)

    def retimed(self, marks: list[float], pitch: float, last_mark_s: float) -> "Film":
        """The same frames with arclength corrected so evenly spaced marks land evenly.

        marks: arclengths (in this film's current timing) of things known to repeat every
        `pitch` metres along the platform, in order. BART platforms carry a black tactile
        tile at every door of a ten-car train of legacy cars, 35 ft apart, so the tactile
        strip is a ruler. Timing between marks is stretched linearly; beyond the first and
        last mark the average stretch is used.
        """
        m = np.asarray(marks, float)
        true = last_mark_s - pitch * np.arange(len(m) - 1, -1, -1)
        k = (true[-1] - true[0]) / (m[-1] - m[0])
        xs = np.r_[m[0] - 1000, m, m[-1] + 1000]
        ys = np.r_[true[0] - 1000 * k, true, true[-1] + 1000 * k]
        return Film(self.dir, self.frames, np.interp(self.s, xs, ys), self.cam, self.pattern, self.ref_dir)

    def image(self, frame: int) -> np.ndarray:
        if frame not in self._cache:
            if len(self._cache) > 6:
                self._cache.pop(next(iter(self._cache)))
            self._cache[frame] = read_image(self.dir / self.pattern.format(frame))
        return self._cache[frame]

    def s_at(self, frame: int) -> float:
        return float(np.interp(frame, self.frames, self.s))

    def frame_before(self, s: np.ndarray, ahead: float) -> np.ndarray:
        """Index of the frame whose camera is nearest to `ahead` metres before each s."""
        want = np.asarray(s) - ahead
        speed_order = np.argsort(self.s, kind="stable")
        i = np.clip(np.searchsorted(self.s[speed_order], want), 1, len(self.s) - 1)
        lo, hi = speed_order[i - 1], speed_order[i]
        return np.where(np.abs(self.s[lo] - want) <= np.abs(self.s[hi] - want), lo, hi)

    def mosaic(self, plane: str, at: float, s0: float, s1: float, v0: float, v1: float, px_per_m: float,
               ahead: float) -> tuple[np.ndarray, np.ndarray]:
        """Film sampled onto a plane parallel to the track, as (rgb [h, w, 3], seen [h, w]).

        plane "wall": vertical plane at l = at; image x = s, image y = u from v1 (top) to v0.
        plane "floor" / "ceiling": horizontal plane at u = at; image y = l from v1 (top) to v0,
        so the picture reads like a plan seen from above with the train moving right.
        Each column of the picture is taken from the frame whose camera was `ahead` metres
        before it, which keeps the viewing angle (and so the blur and stretch) the same along
        the whole station.
        """
        w, h = max(1, round((s1 - s0) * px_per_m)), max(1, round((v1 - v0) * px_per_m))
        s = s0 + (np.arange(w) + 0.5) / px_per_m
        v = v1 - (np.arange(h) + 0.5) / px_per_m
        which = self.frame_before(s, ahead)
        out, seen = np.zeros((h, w, 3), np.float32), np.zeros((h, w), bool)
        cam = self.cam
        for i in np.unique(which):
            cols = np.nonzero(which == i)[0]
            img = self.image(int(self.frames[i]))
            c = cam if img.shape[1] == cam.width else cam.scaled(img.shape[1])
            ss, vv = np.meshgrid(s[cols], v)
            l, u = (np.full_like(ss, at), vv) if plane == "wall" else (vv, np.full_like(ss, at))
            x, y, z = c.project(self.s[i], ss, l, u)
            col, ok = bilinear(img, x, y)
            out[:, cols], seen[:, cols] = col, ok & (z > 0.3)
        return out, seen


def extract_frame(frame: int, out: Path, width: int | None = None) -> Path:
    """One film frame as JPEG via ffmpeg at low priority (frame n is at n / 24 s)."""
    import subprocess
    if out.exists():
        return out
    out.parent.mkdir(parents=True, exist_ok=True)
    scale = ["-vf", f"scale={width}:-2"] if width else []
    subprocess.run(["nice", "-n", "10", "ffmpeg", "-loglevel", "error", "-threads", "3", "-ss", f"{frame / FPS:.4f}",
                    "-i", str(FILM), "-frames:v", "1", *scale, "-q:v", "2", "-y", str(out)], check=True)
    return out


def rectify(img: np.ndarray, cam: FilmCamera, cam_s: float, corners_slu: np.ndarray, w: int, h: int,
            mask: bool = False, graphic: tuple[float, float, float, float] = GRAPHIC) -> np.ndarray | tuple[np.ndarray, np.ndarray]:
    """Flat crop of a planar rectangle seen in one frame.

    corners_slu: [[s, l, u]] for top-left, top-right, bottom-left of the rectangle as it
    should appear in the crop. Returns rgb [h, w, 3], and with mask=True also where the
    pixel was really in the frame and off the route-map graphic.
    """
    tl, tr, bl = (np.asarray(c, float) for c in corners_slu)
    a = (np.arange(w) + 0.5) / w
    b = (np.arange(h) + 0.5) / h
    p = tl[None, None] + a[None, :, None] * (tr - tl)[None, None] + b[:, None, None] * (bl - tl)[None, None]
    c = cam if img.shape[1] == cam.width else cam.scaled(img.shape[1])
    x, y, z = c.project(cam_s, p[..., 0], p[..., 1], p[..., 2])
    col, ok = bilinear(img, x, y, graphic=graphic)
    return (col, ok & (z > 0.3)) if mask else col


def wall_crop(film: "Film", frame: int, l: float, s: tuple[float, float], u: tuple[float, float], px: float,
              more_frames: tuple[int, ...] = (), size: tuple[int, int] | None = None,
              graphic: tuple[float, float, float, float] = GRAPHIC) -> np.ndarray:
    """A rectangle of a wall parallel to the track (at l), flattened out of a 4K film frame and laid
    out as the sweep's UVs expect it: s to the right, u up. Pixels that frame cannot see (off the
    edge, under the route map) are taken from more_frames, matched in exposure, and any left
    over get the mean colour. size (w, h) overrides px."""
    w, h = size or (round((s[1] - s[0]) * px), round((u[1] - u[0]) * px))
    out, have = np.zeros((h, w, 3), np.float32), np.zeros((h, w), bool)
    corners = np.array([[s[0], l, u[1]], [s[1], l, u[1]], [s[0], l, u[0]]])
    for f in (frame, *more_frames):
        img = read_image(extract_frame(f, film.ref_dir / f"{f:06d}.jpg"))
        col, ok = rectify(img, film.cam, film.s_at(f), corners, w, h, mask=True, graphic=graphic)
        both = ok & have
        if both.sum() > 100:
            col = col * (out[both].mean(0) / np.maximum(col[both].mean(0), 1e-3))
        fill = ok & ~have
        out[fill], have = col[fill], have | ok
    if not have.all():
        log(f"wall_crop at l={l}: {1 - have.mean():.1%} seen in no frame, filled with the mean")
        out[~have] = out[have].mean(0)
    return out


def homography(src: list, dst: list) -> np.ndarray:
    """3x3 matrix taking four or more points src (x, y) to dst (x, y), by direct linear transform."""
    rows = []
    for (x, y), (u, v) in zip(src, dst):
        rows += [[x, y, 1, 0, 0, 0, -u * x, -u * y, -u], [0, 0, 0, x, y, 1, -v * x, -v * y, -v]]
    h = np.linalg.svd(np.asarray(rows, float))[2][-1]
    return (h / np.abs(h).max()).reshape(3, 3)  # any scale will do; this one keeps the numbers small


def photo_plane(img: np.ndarray, plane_pts: list, image_pts: list, a: tuple[float, float], b: tuple[float, float],
                px: float) -> np.ndarray:
    """A flat surface out of a photo. plane_pts are four or more points of the surface in metres
    (a, b) and image_pts the same points in the photo, in pixels. Returns the surface from
    a[0]..a[1] (left to right) and b[1]..b[0] (top to bottom) at px pixels per metre."""
    H = homography(plane_pts, image_pts)
    w, h = round((a[1] - a[0]) * px), round((b[1] - b[0]) * px)
    aa, bb = np.meshgrid(a[0] + (np.arange(w) + 0.5) / px, b[1] - (np.arange(h) + 0.5) / px)
    q = np.einsum("ij,jk->ik", H, np.stack([aa.ravel(), bb.ravel(), np.ones(aa.size)]))  # not @: Accelerate BLAS raises false FP warnings
    col, ok = bilinear(img, (q[0] / q[2]).reshape(h, w), (q[1] / q[2]).reshape(h, w), film=False)
    if not ok.all():
        log(f"photo_plane: {1 - ok.mean():.1%} of the surface is outside the photo")
    return col


def box_blur(a: np.ndarray, r: int) -> np.ndarray:
    """Box blur of radius r pixels over the first two axes, edges clamped."""
    for axis in (0, 1):
        n = a.shape[axis]
        pad = [(0, 0)] * a.ndim
        pad[axis] = (r + 1, r)
        c = np.cumsum(np.pad(a, pad, mode="edge"), axis=axis)
        a = (np.take(c, np.arange(n) + 2 * r + 1, axis) - np.take(c, np.arange(n), axis)) / (2 * r + 1)
    return a


def delight(img: np.ndarray, r: int, albedo: tuple[float, float, float], clip: tuple[float, float] = (0.0, 9.0)) -> np.ndarray:
    """A film crop as a base-colour texture: divide out brightness that changes slowly across
    the surface (the station's own lighting and reflections, which the bake puts back), keep only
    the brightness detail smaller than about r pixels (stains, joints, domes) and colour it
    `albedo`. Hue is dropped: across one surface it varies with the lights and the film's grade.
    clip limits the detail (relative brightness), which removes glints and stray fittings."""
    lum = img.mean(2)
    low = lum
    for _ in range(3):  # three box blurs are close to a Gaussian
        low = box_blur(low, r)
    detail = np.clip(lum / np.maximum(low, 0.02), *clip)
    return np.clip(detail[..., None] / detail.mean() * np.asarray(albedo, np.float32), 0, 1)


def mosaic_shift(a: np.ndarray, b: np.ndarray, ok: np.ndarray, px_per_m: float, max_m: float) -> tuple[float, float]:
    """Metres by which picture b sits further along s than picture a, and the match score."""
    ga = np.gradient(a.mean(2), axis=1) * ok
    gb = np.gradient(b.mean(2), axis=1) * ok
    n = round(max_m * px_per_m)
    scores = []
    for k in range(-n, n + 1):
        x, y = (ga[:, : ga.shape[1] - k], gb[:, k:]) if k >= 0 else (ga[:, -k:], gb[:, : gb.shape[1] + k])
        scores.append(float((x * y).sum() / (math.sqrt(float((x * x).sum()) * float((y * y).sum())) + 1e-9)))
    i = int(np.argmax(scores))
    sub = 0.0
    if 0 < i < len(scores) - 1:
        l, c, r = scores[i - 1:i + 2]
        sub = 0.5 * (l - r) / (l - 2 * c + r + 1e-12)
    return (i - n + sub) / px_per_m, scores[i]


def plane_ratio(film: Film, plane: str, at: float, s0: float, s1: float, v0: float, v1: float,
                near: float = 6.0, far: float = 12.0, px_per_m: float = 40.0) -> tuple[float, float]:
    """Where a surface really is, from two mosaics of a guessed plane taken at two distances.

    If the surface is on the guessed plane the two pictures coincide. If it is nearer to or
    further from the camera they slide along s against each other. Returns (true offset of the
    surface in the plane's own axis, match score): l for a wall, u for a floor or ceiling.
    """
    a, oka = film.mosaic(plane, at, s0, s1, v0, v1, px_per_m, near)
    b, okb = film.mosaic(plane, at, s0, s1, v0, v1, px_per_m, far)
    shift, score = mosaic_shift(a, b, oka & okb, px_per_m, (far - near) * 0.6)
    k = 1 - shift / (far - near)  # (true - camera) / (guess - camera)
    cam = film.cam.left if plane == "wall" else film.cam.up
    return cam + k * (at - cam), score


def tileable(img: np.ndarray, border: float = 0.15) -> np.ndarray:
    """Make a photo crop wrap without a visible seam: the last `border` share of each axis is
    cross-faded over the start of that axis and cut off, so the right edge flows into the left
    and the bottom into the top. Used for stone, marble and concrete cut out of photos."""
    for axis in (1, 0):
        n = img.shape[axis]
        b = max(1, round(n * border))
        w = np.linspace(0.0, 1.0, b, dtype=np.float32)
        shape = [1] * img.ndim
        shape[axis] = b
        w = w.reshape(shape)
        head = np.take(img, np.arange(b), axis)
        tail = np.take(img, np.arange(n - b, n), axis)
        body = np.take(img, np.arange(b, n - b), axis)
        img = np.concatenate([tail * (1 - w) + head * w, body], axis)
    return img


def noise(h: int, w: int, cells: int, seed: int) -> np.ndarray:
    """Smooth tiling noise in 0..1: a coarse random grid, wrapped and smoothly interpolated."""
    rng = np.random.default_rng(seed)
    g = rng.random((cells, cells))
    ys, xs = np.arange(h) * cells / h, np.arange(w) * cells / w
    y0, x0 = ys.astype(int), xs.astype(int)
    fy, fx = (ys - y0)[:, None], (xs - x0)[None, :]
    fy, fx = fy * fy * (3 - 2 * fy), fx * fx * (3 - 2 * fx)
    a, b = g[y0][:, x0], g[y0][:, (x0 + 1) % cells]
    c, d = g[(y0 + 1) % cells][:, x0], g[(y0 + 1) % cells][:, (x0 + 1) % cells]
    return (a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy


def herringbone(brick: np.ndarray, joint: np.ndarray, w: float = 0.1016, px_per_m: int = 512, repeats: int = 4,
                spread: float = 0.09, seed: int = 7) -> np.ndarray:
    """A seamless tile of w x 2w bricks laid in 45 degree herringbone (BART's downtown platform
    floors), brick and joint colours given, each brick its own shade. In the pattern's own frame a
    herringbone is an L of one horizontal and one vertical brick repeated by (w, w) and (2w, -2w);
    turned 45 degrees those steps lie along the track, so it repeats every 2*sqrt(2)*w along both
    axes and the tile holds `repeats` of them."""
    from PIL import Image, ImageDraw
    period = 2 * 2 ** 0.5 * w
    size = round(repeats * period * px_per_m)
    k = size / (repeats * period)  # pixels per metre, exactly
    to255 = lambda c: tuple(int(np.clip(v, 0, 1) * 255) for v in c)
    img = Image.new("RGB", (size, size), to255(joint))
    draw = ImageDraw.Draw(img)
    shades = np.random.default_rng(seed).normal(1.0, spread, (2 * repeats, repeats, 2))
    turn = lambda p, q: ((p + q) / 2 ** 0.5, (q - p) / 2 ** 0.5)  # pattern frame -> track frame
    for a in range(-2, 2 * repeats + 3):
        for b in range(-2, repeats + 3):
            ox, oy = a * w + b * 2 * w, a * w - b * 2 * w
            for kind, (x0, y0, x1, y1) in enumerate(((0, 0, 2 * w, w), (0, w, w, 3 * w))):
                quad = [turn(ox + x, oy + y) for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
                fill = to255(np.asarray(brick) * shades[a % (2 * repeats), b % repeats, kind])
                for dx in (-size, 0, size):  # draw the wrapped copies so the tile is seamless
                    for dy in (-size, 0, size):
                        draw.polygon([(x * k + dx, y * k + dy) for x, y in quad], fill=fill, outline=to255(joint))
    return np.asarray(img, np.float32) / 255


def srgb_to_linear(c: np.ndarray) -> np.ndarray:
    """A colour measured in a photo (sRGB, 0..1) as the linear value Blender's base colour takes."""
    c = np.asarray(c, np.float64)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


if __name__ == "__main__":  # self-check of tileable: the result wraps continuously
    ramp = np.tile(np.linspace(0, 1, 100, dtype=np.float32)[None, :, None], (40, 1, 3))
    out = tileable(ramp, 0.2)
    assert out.shape == (40 - 8, 100 - 20, 3)
    assert abs(float(out[0, -1, 0]) - float(ramp[0, -21, 0])) < 1e-6  # right edge is untouched body
    assert abs(float(out[0, 0, 0]) - float(ramp[0, 80, 0])) < 1e-6  # left edge starts where the tail began
    # srgb_to_linear: the standard curve's fixed points and its mid grey
    assert np.allclose(srgb_to_linear([0.0, 1.0]), [0.0, 1.0]) and abs(float(srgb_to_linear(0.5)) - 0.214) < 1e-3
    # herringbone: the tile wraps, so its first and last columns are neighbours in the pattern
    tile = herringbone(np.array([0.6, 0.4, 0.3]), np.array([0.1, 0.1, 0.1]), px_per_m=128, repeats=2)
    assert tile.shape[0] == tile.shape[1] and np.abs(tile[:, 0] - tile[:, -1]).mean() < 0.2
    # from_alignment: frame n has the alignment's arclength for that frame
    a = json.loads((ROOT / "assets" / "sf" / "film_alignment.json").read_text())
    f = Film.from_alignment(ROOT, a["first_frame"] + 10, a["first_frame"] + 20)
    assert f.s_at(a["first_frame"] + 15) == a["arclength_m"][15]
    print("station_film self-check passed")
