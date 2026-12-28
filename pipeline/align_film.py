"""Align the cab film to the track, frame by frame, for the San Francisco stretch.

The camera rode the nose of the train, so every fixed point slides outward along a ray from the
vanishing point. With u = F / (pixels from the vanishing point), a point on a surface parallel
to the track sits at u = (distance ahead) / (distance from the camera's line of travel), so the
brightness profile along a ray, resampled evenly in u, simply shifts between consecutive
frames by travel / distance. Rays aimed at the trackbed see a surface at a fixed distance (the
camera height) everywhere on the line, so their shift is an odometer that works in bores, box
sections, open cut and stations alike. Its scale is set once, by counting liner rings (30 in,
0.762 m, J. D. Rogers, "Engineering Geology of the BART System, 1964-75") in the straight bore
between Powell St and Montgomery St.

Three things the film needed beyond that:
  hidden cuts   the film repeats one frame and jumps ahead (frame 38152, just after 16th St).
                Found as an exactly repeated frame while moving; tracking restarts there and the
                missing distance is whatever the centerline says is left.
  ring slips    above about 24 m/s the train passes more than one ring per frame and the tracker
                can settle a ring short. The blue milepost plates on the right wall, 32 m
                apart everywhere, act as a second ruler that catches this.
  curves        the right-wall rays read wrong on curves, so they are dropped there.

Stages:
  measure   stream the 960 px proxy once: ray profiles, a ring of colour samples, brightness
            (cached in data/alignment/measure.npz; the tracked shifts in shifts.npz)
  align     odometry pinned at the stations -> assets/sf/film_alignment.json, plus
            assets/sf/sections.json (the hand-read SECTIONS table below, turned into
            arclengths, with detected lights) and assets/sf/speed_profile.json
  sheets    contact sheets, one frame every 2 s -> data/alignment/sheets/
  check     self-check on the written files; prints the mismatch for every leg
Afterwards `align` and `all` run pipeline/align_film_extend.py, which appends the stretches past
Embarcadero (the Transbay Tube to West Oakland) to the three files when they have been measured.

    uv run --with numpy --with scipy --with pillow pipeline/align_film.py all
    uv run --with numpy --with scipy --with pillow pipeline/align_film.py check

`all` reuses the two caches; delete data/alignment/*.npz to measure again from the proxy
(about 4 minutes). The proxy is the film scaled to 960 px at 24 fps; one hop re-measured from
the 4K film at 1080p gave the same result. ffmpeg runs as `nice -n 10 ffmpeg -threads 3`.
Peak memory is about 0.5 GB.
"""
import json
import subprocess
import sys
import warnings
from pathlib import Path

import numpy as np
from scipy.ndimage import median_filter, uniform_filter1d
from scipy.signal import find_peaks

REPO = Path(__file__).resolve().parents[1]
PROXY = REPO / "data/footage_map/proxy_sf_960_24fps.mp4"
PROXY_FIRST_FRAME = 25920            # the proxy's frame 0 is film time 1080 s (docs/footage-map.md)
CENTERLINE = REPO / "assets/sf/centerline.json"
FOOTAGE_MAP = REPO / "docs/footage-map.json"
OUT = REPO / "data/alignment"
FPS = 24.0
W, H = 960, 540
FIRST, LAST = 26716, 46662           # Balboa Park platform entry to Embarcadero full stop
PAD = 240                            # frames measured either side, for filters

# Camera, measured in the Powell-Montgomery bore (pipeline/recon/tunnel_ring_speed.py)
VANISH = (0.495 * W, 0.49 * H)
F_U = 554.26 * W / 1920              # only defines the unit of u; kept from tunnel_ring_speed.py so numbers compare
RING_M = 0.762

U = np.arange(0.8, 3.2, 0.004)
DU = U[1] - U[0]
# Ray directions, degrees anticlockwise from "right" as seen in the frame.
RAYS = {"right": [0, 10, 20], "crown": [60, 90, 120], "left": [160, 170, 180], "ground": [240, 255, 270, 285, 300]}
RAY_DEG = [d for group in RAYS.values() for d in group]
SLIT_U = 1.1                          # ring of colour samples at this u, every 2 degrees
SLIT_DEG = np.arange(0, 360, 2)
MAX_LAG = 150                         # samples; 0.6 in u


def bilinear_plan(deg, u):
    """Indices and weights to sample the frame along rays `deg` at `u` (broadcast together)."""
    th = np.radians(np.asarray(deg, float))
    r = F_U / np.asarray(u, float)
    x, y = VANISH[0] + r * np.cos(th), VANISH[1] - r * np.sin(th)
    ok = (x >= 1) & (x <= W - 2) & (y >= 1) & (y <= H - 2)
    x0, y0 = np.clip(np.floor(x).astype(int), 0, W - 2), np.clip(np.floor(y).astype(int), 0, H - 2)
    return x0, y0, (x - x0).astype(np.float32), (y - y0).astype(np.float32), ok


def sample(img, plan):
    x0, y0, fx, fy, _ = plan
    a, b, c, d = img[y0, x0], img[y0, x0 + 1], img[y0 + 1, x0], img[y0 + 1, x0 + 1]
    if img.ndim == 3:
        fx, fy = fx[..., None], fy[..., None]
    return (a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy


def measure(proxy=PROXY, proxy_first=PROXY_FIRST_FRAME, first=FIRST - PAD, n=LAST - FIRST + 1 + 2 * PAD, path=OUT / "measure.npz"):
    """One pass over a proxy (film frame proxy_first is its frame 0), film frames first..first+n-1.
    Saves raw ray profiles (uint8), the colour ring and mean brightness. The defaults are the SF stretch."""
    path.parent.mkdir(parents=True, exist_ok=True)
    ray_plan = bilinear_plan(np.array(RAY_DEG)[:, None], U[None, :])
    slit_plan = bilinear_plan(SLIT_DEG, SLIT_U)
    cmd = ["nice", "-n", "10", "ffmpeg", "-threads", "3", "-v", "error", "-ss", f"{(first - proxy_first) / FPS:.5f}",
           "-i", str(proxy), "-frames:v", str(n), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    strips = np.zeros((n, len(RAY_DEG), len(U)), np.uint8)
    slit = np.zeros((n, len(SLIT_DEG), 3), np.uint8)
    luma = np.zeros(n, np.float32)
    with subprocess.Popen(cmd, stdout=subprocess.PIPE) as proc:
        for i in range(n):
            buf = proc.stdout.read(W * H * 3)
            if len(buf) < W * H * 3:
                raise SystemExit(f"proxy ended at frame {first + i}")
            rgb = np.frombuffer(buf, np.uint8).reshape(H, W, 3).astype(np.float32)
            grey = rgb.mean(axis=2)
            strips[i] = np.clip(sample(grey, ray_plan), 0, 255)
            slit[i] = np.clip(sample(rgb, slit_plan), 0, 255)
            luma[i] = grey.mean()
    np.savez(path, first_frame=first, strips=strips, slit=slit, luma=luma,
             ray_ok=ray_plan[4], slit_ok=slit_plan[4])
    print(f"measured {n} frames from film frame {first}")


def highpass(strips, ok):
    s = strips.astype(np.float32)
    s = s - uniform_filter1d(s, 150, axis=-1, mode="nearest")   # drop the lighting falloff
    s = np.where(ok, s, 0)
    return s / (s.std(axis=-1, keepdims=True) + 1e-6)


def pair_curves(s):
    """Cross-correlation of each frame with the next along u, lags -8..MAX_LAG samples. (pairs, lags)"""
    nfft = 1024
    f = np.fft.rfft(s, nfft, axis=-1)
    c = np.fft.irfft(f[:-1] * np.conj(f[1:]), nfft, axis=-1)  # c[lag] = sum a(u + lag) * b(u)
    return np.concatenate([c[:, -8:], c[:, : MAX_LAG + 1]], axis=1) / s.shape[-1]


def viterbi(emission, penalty, step):
    """Best path through (time, lag) that moves at most `step` lags per time step."""
    n, lags = emission.shape
    cum, back, cols = emission[0].copy(), np.zeros((n, lags), np.int8), np.arange(lags)
    for t in range(1, n):
        cands = np.full((2 * step + 1, lags), -1e9)
        for s in range(-step, step + 1):
            if s > 0:
                cands[s + step, s:] = cum[: lags - s]
            elif s < 0:
                cands[s + step, :s] = cum[-s:]
            else:
                cands[step] = cum
            cands[s + step] -= penalty * abs(s)
        k = cands.argmax(0)
        back[t], cum = k - step, cands[k, cols] + emission[t]
    path = np.zeros(n, int)
    path[-1] = cum.argmax()
    for t in range(n - 1, 0, -1):
        path[t - 1] = path[t] - back[t, path[t]]
    return path


BLOCK = 12  # frames; the lag may change by 2 samples per half second, about what a train can do


def track_ray(strips, ok):
    """Shift in u per frame pair for one ray, and the correlation at the tracked peak.

    The peak is followed through half-second blocks with a limit on how fast it may move, so it
    cannot hop to a neighbouring ring or fastener when the pattern repeats.
    """
    curves = pair_curves(highpass(strips, ok))
    n = len(curves) // BLOCK * BLOCK
    path = viterbi(curves[:n].reshape(-1, BLOCK, curves.shape[1]).mean(1), 0.01, 2)
    centre = np.interp(np.arange(len(curves)), (np.arange(len(path)) + 0.5) * BLOCK, path)
    smooth = uniform_filter1d(curves, 7, axis=0, mode="nearest")
    near = np.abs(np.arange(curves.shape[1])[None, :] - centre[:, None]) <= 3
    k = np.clip(np.where(near, smooth, -1e9).argmax(1), 1, curves.shape[1] - 2)
    i = np.arange(len(k))
    y0, y1, y2 = smooth[i, k - 1], smooth[i, k], smooth[i, k + 1]
    sub = np.clip(0.5 * (y0 - y2) / (y0 - 2 * y1 + y2 - 1e-9), -1, 1)
    return (k - 8 + sub) * DU, y1


def find_cuts(strips):
    """Hidden cuts in the film: a frame repeated exactly while the train is moving, then new footage.

    Returns pair indices t where frames t and t+1 are identical; the jump is between t+1 and t+2.
    """
    d = np.abs(np.diff(strips[:, :, ::4].astype(np.int16), axis=0)).mean(axis=(1, 2))
    return [int(t) for t in np.flatnonzero((d < 0.5) & (median_filter(d, 13) > 3))]


def shifts():
    """Per-ray shifts for the whole stretch, tracked separately either side of each cut. Cached until measured again."""
    cache = OUT / "shifts.npz"
    if cache.exists() and cache.stat().st_mtime >= (OUT / "measure.npz").stat().st_mtime:
        d = np.load(cache)
        return int(d["first_frame"]), d["shift"], d["score"], d["cuts"].tolist()
    m = np.load(OUT / "measure.npz")
    strips = m["strips"]
    cuts = find_cuts(strips)
    pairs = len(strips) - 1
    shift, score = np.zeros((pairs, len(RAY_DEG))), np.zeros((pairs, len(RAY_DEG)))
    edges = [0] + [e for t in cuts for e in (t, t + 2)] + [pairs]
    for a, b in zip(edges[::2], edges[1::2]):
        for j in range(len(RAY_DEG)):
            shift[a:b, j], score[a:b, j] = track_ray(strips[a : b + 1, j], m["ray_ok"][j])
    for t in cuts:
        shift[t + 1], score[t + 1] = np.nan, np.nan  # the jump itself carries no measurement
    np.savez(cache, first_frame=m["first_frame"], shift=shift, score=score, cuts=np.array(cuts, int))
    return int(m["first_frame"]), shift, score, cuts


# ---------- what the film shows, read from the contact sheets ----------
# (first film frame, type, walkway side, other track, note). A section runs to the next entry.
# Types: station_platform, box, bored_ring, bored_smooth (circular, cast concrete, no ring joints),
# open_cut, at_grade, portal_transition, crossover. Boundaries between stations are good to about
# 1 s of film; the frames come from data/alignment/sheets/ and docs/footage-map.md.
SECTIONS = [
    (26716, "station_platform", "left", "left", "Balboa Park. Open-cut station: first half under a concourse deck, second half open to the sky with a ribbed concrete retaining wall on the right. Platform on the left."),
    (27801, "box", "left", "left", "Rectangular box tunnel from the north end of the platform. Flat walls and ceiling, conduit on the ceiling, lights on the left wall."),
    (28290, "portal_transition", "left", "left", "Portal out of the box into daylight."),
    (28312, "open_cut", "none seen", "left", "Ballasted track with ties between concrete retaining walls with vegetation on top. Second track on the left. Overpass at about s 930."),
    (28530, "at_grade", "none seen", "left", "Opens out on the left (gravel strip, fence, freeway beyond); wall or railing continues on the right. Ballasted."),
    (28820, "open_cut", "none seen", "left", "Under an overpass, then retaining walls both sides down to the portal. Ballasted."),
    (29085, "portal_transition", "left", "left", "Portal into the tunnel toward Glen Park."),
    (29105, "box", "left", "not visible", "Dark box section behind the portal, a door and lights on the left wall, flat walls and a smooth lining up to a headwall with a circular opening at frame 29271 (0:20:19.6)."),
    (29271, "bored_ring", "left", "separate bore", "Circular bore to Glen Park, ring joints from the headwall on."),
    (29978, "station_platform", "left", "left", "Glen Park. Tall station box, panelled wall with advertising on the right, platform on the left."),
    (31073, "bored_smooth", "left", "separate bore", "Mined tunnel with a smooth cast-concrete lining, no ring joints. Track on ties at the station end. Fluorescent tube lights high on the left, blue milepost plates on the right."),
    (32268, "bored_ring", "left", "separate bore", "Lining changes to steel rings here (within about 30 m). Long curves. A heavier ring or bulkhead crosses the bore at about s 4120."),
    (33945, "station_platform", "left", "left", "24th St Mission. Platform on the left, tiled wall with lit panels on the right."),
    (35205, "box", "left", "left", "Box section from the platform end, steel portal frames with rounded corners and conduit, blue-white lighting."),
    (35300, "crossover", "left", "left", "Box with openings in the left wall: a connecting track joins from the left and a red signal stands between the tracks."),
    (35400, "box", "left", "left", "Flat-walled box, white painted walls, a close white wall on the left at about s 5100."),
    (35540, "portal_transition", "left", "separate bore", "Headwall with a circular opening: box to bore."),
    (35560, "bored_ring", "left", "separate bore", "Standard ring-lined bore, straight under Mission St."),
    (36870, "station_platform", "left", "left", "16th St Mission. Platform on the left, tiled wall with lit panels on the right."),
    (38046, "box", "left", "separate bore", "A few metres of box and a headwall with a circular opening. Graffiti on the walls."),
    (38120, "bored_ring", "left", "separate bore", "Ring-lined bore. The film has a hidden cut at frame 38152. Long right-hand curve from Mission St to Market St."),
    (39906, "station_platform", "left", "left", "Civic Center. Platform on the left, plain white wall on the right, coffered concrete ceiling."),
    (41038, "box", "left", "separate bore", "A few metres of box and a headwall with a circular opening, red-brown panel on the left."),
    (41090, "bored_ring", "left", "separate bore", "Standard ring-lined bore, straight under Market St."),
    (42008, "station_platform", "left", "left", "Powell St. Platform on the left, white wall with an orange band and advertising on the right."),
    (43214, "box", "left", "separate bore", "Ventilation structure at the platform end: louvred wall on the left, white wall on the right, then a headwall."),
    (43300, "bored_ring", "left", "separate bore", "Standard ring-lined bore, straight. The calibration section."),
    (44120, "box", "left", "separate bore", "Short box where the bore meets Montgomery St station."),
    (44150, "station_platform", "left", "left", "Montgomery St. Platform on the left, white wall with yellow advertising panels on the right."),
    (45361, "box", "left", "separate bore", "Ventilation structure at the platform end: louvres and wall-mounted light fittings on the left, white wall on the right."),
    (45460, "bored_ring", "left", "separate bore", "Standard ring-lined bore, straight."),
    (45850, "portal_transition", "left", "left", "Headwall: the bore ends and a box begins."),
    (45880, "box", "left", "left", "Double box with a row of columns or a centre wall with openings on the left; the other track is visible through it. Red light on the left at about s 10030."),
    (45970, "crossover", "left", "left", "A switch lies directly ahead with rails joining from the left track."),
    (46050, "box", "left", "left", "Box up to the Embarcadero platform."),
    (46088, "station_platform", "left", "left", "Embarcadero. Platform on the left, curved concrete wall on the right."),
]
# Things read off the sheets and the footage map, by film frame (the camera is roughly level with them).
LANDMARKS_READ = [
    (27250, "sign", "left", "Gate at the Balboa Park platform end with a DANGER ELECTRIC THIRD RAIL sign."),
    (28492, "overpass", "over", "Bridge over the open cut."),
    (28828, "overpass", "over", "Road bridge over the track."),
    (29116, "door", "left", "Door in the left wall of the box behind the portal."),
    (30480, "sign", "left", "Gate and DANGER sign at the Glen Park platform end; blue door on the platform beside it."),
    (33070, "bulkhead", "around", "Heavier ring or bulkhead crossing the bore."),
    (34440, "sign", "left", "Gate and DANGER sign at the 24th St platform end."),
    (35350, "signal", "left", "Red signal between the tracks at the crossover past 24th St."),
    (35350, "switch", "left", "Connecting track joins from the left."),
    (37380, "sign", "left", "Gate and sign at the 16th St platform end."),
    (40400, "sign", "left", "Gate at the Civic Center platform end."),
    (42520, "ventilation", "left", "Louvred ventilation structure at the Powell St platform end."),
    (44760, "ventilation", "left", "Louvred ventilation structure at the Montgomery St platform end, with wall light fittings."),
    (45936, "signal", "left", "Red light on the left before the Embarcadero switch."),
    (45996, "switch", "left", "Switch ahead, rails joining from the left track."),
    (46560, "sign", "left", "Gate at the Embarcadero platform end with a DANGER ELECTRIC 3RD RAIL DO NOT ENTER sign."),
]
RING_TYPES = ("bored_ring",)


def section_type_per_frame(first, n):
    starts = np.array([sec[0] for sec in SECTIONS])
    idx = np.clip(np.searchsorted(starts, np.arange(first, first + n), side="right") - 1, 0, len(SECTIONS) - 1)
    return np.array([sec[1] for sec in SECTIONS])[idx]


# ---------- odometry ----------

CAL_HOP = (43300, 44110)      # the straight standard bore between Powell St and Montgomery St
CAL_STEADY = (43969, 44112)   # constant 10.4 m/s there; used to read the ring period
ODO_RAYS = [0, 10, 20, 90, 255, 270, 300]
SIDE_RAYS = [0, 10, 20]       # right wall: wrong on curves (the nose swings and the view turns)
MIN_SCORE = 0.45
CURVE_PER_M = 1 / 1500        # centerline curvature above which side rays are dropped
ENTRY_LEAD_M = 2.0            # at "platform entry" the platform start is at the frame edge, about 2 m ahead
STOP_MARGIN_M = 0.0           # nose stops at the platform end; the film puts it within about 5 m
BOX_AHEAD_M = 6.9             # a right-wall light box crosses the colour ring this far ahead of the camera
LIGHT_AHEAD_M = 3.5           # same for the tube lights high on the left


def calibrate(first, shift, strips, ok):
    """Metres of travel per unit shift in u for each odometry ray, in the standard bore."""
    j0 = RAY_DEG.index(0)
    s = highpass(strips[CAL_STEADY[0] - first : CAL_STEADY[1] - first, j0], ok[j0])  # same u range as the shifts
    periods = []
    for k in (1, 2, 3, 4):  # the autocorrelation peaks at 1 to 4 rings; each gives the period
        lags = np.arange(int((0.121 * k - 0.012) / DU), int((0.121 * k + 0.012) / DU) + 1)
        auto = np.array([np.mean(s[:, l:] * s[:, : s.shape[1] - l]) for l in lags])
        i = int(np.clip(np.argmax(auto), 1, len(lags) - 2))
        periods.append((lags[i] + 0.5 * (auto[i - 1] - auto[i + 1]) / (auto[i - 1] - 2 * auto[i] + auto[i + 1])) * DU / k)
    period = float(np.median(periods))
    hop = slice(CAL_HOP[0] - first, CAL_HOP[1] - first)
    k0 = RING_M / period
    return {d: float(k0 * shift[hop, j0].sum() / shift[hop, RAY_DEG.index(d)].sum()) for d in ODO_RAYS}, period


def fuse(shift, score, k_ray, use_side, use_bore, cuts):
    """Travel per frame pair from the rays that are valid where the train is.

    use_side: False on curves. use_bore: False where the walls and crown are not the standard bore
    (stations, box sections, open cut, the smooth tunnel), so only the trackbed rays count.
    """
    est = {d: np.where(score[:, RAY_DEG.index(d)] >= MIN_SCORE, shift[:, RAY_DEG.index(d)] * k_ray[d], np.nan) for d in ODO_RAYS}
    with np.errstate(all="ignore"), warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        side_all = np.nanmedian([est[d] for d in SIDE_RAYS], axis=0)
        every = np.array([side_all, est[90], est[255], est[270], est[300]])
        cand = np.array([np.where(use_side & use_bore, side_all, np.nan), np.where(use_bore, est[90], np.nan), est[255], est[270], est[300]])
        # A ray that reads under half the fastest one has locked onto something that travels with
        # the camera (it happens to the trackbed rays in a blurred bore), so it is dropped.
        cand = np.where(cand >= 0.5 * np.nanmax(every, axis=0) - 0.02, cand, np.nan)
        every = np.where(every >= 0.5 * np.nanmax(every, axis=0) - 0.02, every, np.nan)
        travel = np.where(np.isfinite(np.nanmedian(cand, axis=0)), np.nanmedian(cand, axis=0), np.nanmedian(every, axis=0))
    good = np.isfinite(travel)
    travel = np.interp(np.arange(len(travel)), np.flatnonzero(good), travel[good])
    edges = [0] + [e for t in cuts for e in (t, t + 2)] + [len(travel)]
    for a, b in zip(edges[::2], edges[1::2]):   # smooth each side of a cut on its own
        travel[a:b] = uniform_filter1d(median_filter(travel[a:b], 9, mode="nearest"), 12, mode="nearest")
    for t in cuts:
        travel[t : t + 2] = 0.0                 # the repeated frame and the jump
    return travel


def blue_boxes(slit):
    """Pair indices where a blue milepost plate on the right wall crosses the colour ring."""
    c = slit[:, (SLIT_DEG >= 344) & (SLIT_DEG <= 358)].astype(np.float32)
    blue = (c[..., 2] - 0.5 * (c[..., 0] + c[..., 1])).max(1)
    return find_peaks(blue, height=45, distance=8, prominence=30)[0]


def tube_lights(slit):
    """Pair indices where a bright light high on the left wall crosses the colour ring."""
    c = slit[:, (SLIT_DEG >= 110) & (SLIT_DEG <= 150)].astype(np.float32).mean(2).max(1)
    return find_peaks(c, height=215, distance=5, prominence=60)[0]


SLIP_FRAMES = (24, 32)   # a ring slip needs about 24 to 32 m/s: boxes 1.0 to 1.34 s apart
SLIP_SPEED = 24.0        # and at least one ray reading that fast


def box_ruler(travel, boxes, kind, cuts, fastest):
    """Use the evenly spaced milepost plates (the "blue boxes" below) as a second ruler in the tunnels.

    Between two boxes the tracked distance is snapped to a whole number of box spacings when it
    is within 12 % of one. At speed the ring pattern repeats within one frame step and the
    tracker can settle a ring short; where the boxes pass 1.0 to 1.34 s apart, some ray reads
    24 m/s or more and the tracked distance is well short of one spacing, the interval is
    stretched to one spacing. In the smooth tunnel the wall rays are not calibrated, so every
    interval is stretched to the nearest whole number of spacings.
    fastest: the highest per-ray speed estimate, m/s, per pair.
    """
    travel = travel.copy()
    tunnel = np.isin(kind, RING_TYPES + ("bored_smooth",))
    spans = [(a, b) for a, b in zip(boxes, boxes[1:]) if tunnel[a:b].all() and not any(a <= t + 1 < b for t in cuts)]
    dist = np.array([travel[a:b].sum() for a, b in spans])
    spacing = float(np.median(dist[(dist > 25) & (dist < 40)]))
    slips = 0
    for (a, b), d in zip(spans, dist):
        k = max(1, round(d / spacing))
        if abs(k * spacing - d) < 0.12 * spacing or kind[a] == "bored_smooth":
            travel[a:b] *= k * spacing / d
        elif SLIP_FRAMES[0] <= b - a <= SLIP_FRAMES[1] and d < 0.8 * spacing and np.median(fastest[a:b]) >= SLIP_SPEED:
            travel[a:b] *= spacing / d
            slips += 1
    return travel, spacing, slips


def station_pins():
    """Film frames and centerline arclengths for the eight stations."""
    film = [s for s in json.loads(FOOTAGE_MAP.read_text())["stations"] if s["enter_s"] and FIRST - 5 <= round(s["enter_s"] * FPS) <= LAST]
    line = json.loads(CENTERLINE.read_text())["stations"]
    assert len(film) == len(line) == 8
    return [{"name": c["name"], "entry": round(f["enter_s"] * FPS), "stop": round(f["stop_s"] * FPS), "depart": round(f["depart_s"] * FPS),
             "s_entry": c["s_platform_start"] - ENTRY_LEAD_M, "s_stop": c["s_platform_end"] - STOP_MARGIN_M,
             "s_platform_start": c["s_platform_start"], "s_platform_end": c["s_platform_end"]} for f, c in zip(film, line)]


def curvature_at(s):
    pts = np.array(json.loads(CENTERLINE.read_text())["points"])
    heading = np.unwrap(np.arctan2(np.gradient(pts[:, 2]), np.gradient(pts[:, 1])))
    curv = np.abs(np.gradient(uniform_filter1d(heading, 15), pts[:, 0]))  # smoothed over 30 m
    return np.interp(s, pts[:, 0], curv)


def pin(travel, first, pins, cuts, ray0):
    """Arclength per frame: measured travel stretched to hit every station pin.

    A leg with a hidden cut is not stretched: the film distance stands either side of the cut and
    the cut takes up the rest. Returns arclength for FIRST..LAST and one record per leg.
    """
    jumps = [t + 1 for t in cuts]              # pair index of each jump
    frames = np.arange(FIRST, LAST + 1)
    cum = np.r_[0.0, np.cumsum(travel)][frames - first]
    s, legs, marks = np.zeros(len(frames)), [], []
    for a in pins:
        marks += [("entry", a["entry"], a["s_entry"], a["name"]), ("stop", a["stop"], a["s_stop"], a["name"]), ("depart", a["depart"], a["s_stop"], a["name"])]
    marks = [m for m in marks if m[1] <= LAST]
    for (ka, fa, sa, na), (kb, fb, sb, nb) in zip(marks, marks[1:]):
        i, j = fa - FIRST, fb - FIRST
        if ka == "stop":
            s[i : j + 1] = sa
            continue
        measured = float(cum[j] - cum[i])
        leg = {"from": f"{na} {ka}", "to": f"{nb} {kb}", "frames": [fa, fb], "centerline_m": round(sb - sa, 1), "film_m": round(measured, 1)}
        inside = [t for t in jumps if fa <= t + first < fb]
        if inside:
            t = inside[0]
            k = t + first + 1 - FIRST          # first frame of the new footage
            v1, v2 = ray0[t - 13 : t - 1].mean() * FPS, ray0[t + 1 : t + 13].mean() * FPS   # right-wall ray, unsmoothed
            accel = np.polyfit(np.arange(60) / FPS, ray0[t - 61 : t - 1] * FPS, 1)[0]
            guess = float((v2 ** 2 - v1 ** 2) / (2 * accel)) if accel > 0.3 else None
            s[i:k] = sa + (cum[i:k] - cum[i])
            s[k : j + 1] = sb - (cum[j] - cum[k : j + 1])
            leg.update({"cut_at_frame": int(t + first + 1), "speed_before_after_m_s": [round(float(v1), 1), round(float(v2), 1)],
                        "removed_by_cut_m": round(sb - sa - measured, 1), "removed_estimated_from_acceleration_m": guess and round(guess, 1),
                        "mismatch_percent": guess and round(100 * ((measured + guess) / (sb - sa) - 1), 1)})
        else:
            s[i : j + 1] = sa + (cum[i : j + 1] - cum[i]) * (sb - sa) / measured
            leg["mismatch_percent"] = round(100 * (measured / (sb - sa) - 1), 1)
        legs.append(leg)
    return s, legs


def align():
    first, shift, score, cuts = shifts()
    m = np.load(OUT / "measure.npz")
    k_ray, period = calibrate(first, shift, m["strips"], m["ray_ok"])
    pins = station_pins()
    kind = section_type_per_frame(first, len(shift))
    bore = np.isin(kind, RING_TYPES)
    boxes = blue_boxes(m["slit"])
    boxes = boxes[np.isin(kind[np.clip(boxes, 0, len(kind) - 1)], RING_TYPES + ("bored_smooth",)) & (boxes < len(kind))]
    straight = np.ones(len(shift), bool)
    with np.errstate(all="ignore"):
        per_ray = np.array([np.where(score[:, RAY_DEG.index(d)] >= MIN_SCORE, shift[:, RAY_DEG.index(d)] * k_ray[d], 0.0) for d in ODO_RAYS])
    fastest = uniform_filter1d(np.nan_to_num(per_ray).max(0), 12) * FPS
    for _ in range(2):  # the second pass knows where the curves are
        travel, spacing, slips = box_ruler(fuse(shift, score, k_ray, straight, bore, cuts), boxes, kind, cuts, fastest)
        s, legs = pin(travel, first, pins, cuts, shift[:, RAY_DEG.index(0)] * k_ray[0])
        straight = curvature_at(np.interp(np.arange(first, first + len(shift)), np.arange(FIRST, LAST + 1), s)) < CURVE_PER_M
    speed = np.r_[np.diff(s), 0.0] * FPS
    for t in cuts:                              # no speed across the jump
        k = t + first + 2 - FIRST               # first frame of the new footage
        speed[k - 2 : k] = speed[k]
    speed = uniform_filter1d(np.clip(speed, 0, None), 12, mode="nearest")
    return {"first": first, "s": s, "speed": speed, "legs": legs, "pins": pins, "k_ray": k_ray, "ring_period_u": period, "cuts": cuts,
            "boxes": boxes, "box_spacing_film_m": spacing, "ring_slips_fixed": slips, "kind": kind, "lights": tube_lights(m["slit"])}


def sheets(s, first=FIRST, proxy=PROXY, proxy_first=PROXY_FIRST_FRAME, out=OUT / "sheets"):
    """Contact sheets: one frame every 2 s, labelled with film frame, film time and arclength.
    s[i] is the arclength at film frame first + i; the defaults are the SF stretch."""
    from PIL import Image, ImageDraw

    out.mkdir(parents=True, exist_ok=True)
    tw, th, cols, rows, every = 320, 180, 6, 5, 48
    picks = list(range(first, first + len(s), every))
    cmd = ["nice", "-n", "10", "ffmpeg", "-threads", "3", "-v", "error", "-ss", f"{(first - proxy_first) / FPS:.5f}", "-i", str(proxy),
           "-frames:v", str(len(picks)), "-vf", f"select='not(mod(n\\,{every}))',scale={tw}:{th}", "-fps_mode", "passthrough",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    thumbs = np.frombuffer(subprocess.run(cmd, stdout=subprocess.PIPE, check=True).stdout, np.uint8).reshape(-1, th, tw, 3)
    assert len(thumbs) == len(picks), (len(thumbs), len(picks))
    for page in range(0, len(picks), cols * rows):
        sheet = Image.new("RGB", (cols * tw, rows * (th + 14)), "black")
        draw = ImageDraw.Draw(sheet)
        for k, f in enumerate(picks[page : page + cols * rows]):
            x, y = (k % cols) * tw, (k // cols) * (th + 14)
            sheet.paste(Image.fromarray(thumbs[page + k]), (x, y + 14))
            t = f / FPS
            draw.text((x + 3, y + 1), f"f{f}  {int(t // 60)}:{t % 60:04.1f}  s={s[f - first]:.0f} m", fill="white")
        sheet.save(out / f"sheet_{picks[page]:05d}.jpg", quality=85)
    print(f"wrote {len(list(out.glob('sheet_*.jpg')))} sheets to {out}")


ASSETS = REPO / "assets/sf"
MPH = 2.23694
SPEED_CODES_MPH = [18, 27, 36, 50, 70, 80]   # BART automatic train control speed commands
PLATEAU_S, PLATEAU_RANGE = 4.0, 1.2          # a plateau: speed stays within 1.2 m/s for 4 s or more


def write_alignment(r):
    doc = {
        "film": "footage/tunnel_vision_full_2160p.mkv", "fps": FPS, "first_frame": FIRST, "last_frame": LAST,
        "what": "arclength_m[i] and speed_m_s[i] are the camera's position on assets/sf/centerline.json and its speed at film frame first_frame + i",
        "camera": {"focal_px_at_1920_wide": 1022, "left_of_bore_centre_m": 0.82, "above_bore_centre_m": 0.39, "vanishing_point_fraction_of_frame": [0.495, 0.49]},
        "scale": {"liner_ring_m": RING_M, "ring_period_u": round(r["ring_period_u"], 4), "metres_per_unit_shift_by_ray_deg": {str(k): round(v, 3) for k, v in r["k_ray"].items()},
                  "blue_box_spacing_film_m": round(r["box_spacing_film_m"], 2), "ring_slips_fixed": r["ring_slips_fixed"]},
        "pins": r["pins"], "entry_lead_m": ENTRY_LEAD_M, "stop_margin_m": STOP_MARGIN_M,
        "hidden_cuts": [{"repeated_frame": t + r["first"] + 1, "new_footage_from_frame": t + r["first"] + 2} for t in r["cuts"]],
        "legs": r["legs"],
        "arclength_m": [round(float(v), 2) for v in r["s"]], "speed_m_s": [round(float(v), 2) for v in r["speed"]],
    }
    (ASSETS / "film_alignment.json").write_text(json.dumps(doc))


def spacing_of(s_marks):
    gaps = np.diff(np.sort(s_marks))
    gaps = gaps[(gaps > 3) & (gaps < 200)]
    return (round(float(np.median(gaps)), 1), len(s_marks)) if len(gaps) >= 3 else (None, len(s_marks))


def write_sections(r):
    s, first = r["s"], r["first"]
    at = lambda frame: float(s[int(np.clip(frame, FIRST, LAST)) - FIRST])
    pins = {p["entry"]: p for p in r["pins"]}
    box_f, light_f = r["boxes"] + first, r["lights"] + first
    box_f, light_f = box_f[(box_f >= FIRST) & (box_f <= LAST)], light_f[(light_f >= FIRST) & (light_f <= LAST)]
    box_s, light_s = s[box_f - FIRST] + BOX_AHEAD_M, s[light_f - FIRST] + LIGHT_AHEAD_M
    sections = []
    for (f0, kind, walkway, other, note), nxt in zip(SECTIONS, SECTIONS[1:] + [(LAST, None, None, None, None)]):
        s0, s1 = (pins[f0]["s_platform_start"], pins[f0]["s_platform_end"]) if f0 in pins else (at(f0), at(nxt[0]))
        if nxt[0] in pins:
            s1 = pins[nxt[0]]["s_platform_start"]
        sec = {"type": kind, "s0": round(s0, 1), "s1": round(s1, 1), "frames": [f0, nxt[0] if nxt[1] else LAST], "walkway_side": walkway, "other_track": other, "notes": note}
        if kind != "station_platform":
            inside = lambda marks: marks[(marks >= s0) & (marks < s1)]
            sec["blue_box_spacing_m"], sec["blue_boxes"] = spacing_of(inside(box_s))
            sec["left_wall_light_spacing_m"], sec["left_wall_lights"] = spacing_of(inside(light_s))
        sections.append(sec)
    by_type = {}
    for kind in sorted({sec["type"] for sec in sections} - {"station_platform"}):
        mine = [sec for sec in sections if sec["type"] == kind]
        gaps = lambda marks: np.concatenate([np.diff(marks[(marks >= sec["s0"]) & (marks < sec["s1"])]) for sec in mine] or [np.zeros(0)])
        med = lambda g: round(float(np.median(g[(g > 3) & (g < 200)])), 1) if ((g > 3) & (g < 200)).sum() >= 3 else None
        by_type[kind] = {"length_m": round(sum(sec["s1"] - sec["s0"] for sec in mine), 1), "blue_box_spacing_m": med(gaps(box_s)), "left_wall_light_spacing_m": med(gaps(light_s))}
    landmarks = [{"type": kind, "s": round(at(f), 1), "side": side, "frame": f, "source": "read from frames", "notes": note} for f, kind, side, note in LANDMARKS_READ]
    landmarks += [{"type": "milepost_plate", "s": round(float(v), 1), "side": "right", "height_above_rail_m": 1.7, "frame": int(f), "source": "detected"} for f, v in zip(box_f, box_s)
                  if r["kind"][f - first] != "station_platform"]
    landmarks += [{"type": "wall_light", "s": round(float(v), 1), "side": "left", "position": "high on the wall, about 10 to 11 o'clock", "frame": int(f), "source": "detected"} for f, v in zip(light_f, light_s)
                  if r["kind"][f - first] not in ("station_platform", "open_cut", "at_grade")]
    doc = {"direction": "Balboa Park -> Embarcadero, East Bay-bound track", "arclength": "metres along assets/sf/centerline.json",
           "types": {"bored_smooth": "circular or horseshoe mined tunnel with a smooth cast-concrete lining and no ring joints; added to the requested list because it is not ring-lined"},
           "sections": sections, "spacing_by_type": by_type,
           "landmark_notes": "Detected landmarks come from a ring of colour samples around the vanishing point: s is the camera arclength at that frame plus the distance ahead to the wall (6.9 m right wall, 3.5 m upper left, both for the standard bore). The blue marks are the milepost plates, but for a few by the platforms that are small blue tags or boxes; wall lights are any bright fitting high on the left and were not checked one by one.",
           "landmarks": sorted(landmarks, key=lambda m: m["s"])}
    (ASSETS / "sections.json").write_text(json.dumps(doc, indent=1))
    return doc


def write_speed_profile(r):
    limits = plateaus(r["s"], r["speed"], FIRST)
    grid = np.arange(np.ceil(r["s"][0] / 5) * 5, r["s"][-1], 5.0)
    moving = np.r_[True, np.diff(r["s"]) > 1e-6]
    curve = np.interp(grid, r["s"][moving], r["speed"][moving] * MPH)
    doc = {"what": "speeds the filmed train held, by arclength. Each entry is a stretch where the speed stayed within 1.2 m/s for 4 s or more, not a full speed-limit zone: the limit also covers the acceleration before and the braking after.",
           "codes_assumed_mph": SPEED_CODES_MPH,
           "code_rule": "a plateau is given the lowest code at or above it when it sits 0 to 5 mph under that code (the train regulates a little under the command); otherwise the measured speed is kept and matches_speed_code is false",
           "limits": limits, "curve": {"s_m": grid.tolist(), "mph": [round(float(x), 1) for x in curve]}}
    (ASSETS / "speed_profile.json").write_text(json.dumps(doc))
    return doc


def plateaus(s, speed, first_frame):
    """Stretches where the speed (m/s, per frame from film frame first_frame) held steady, as speed-limit records."""
    v = uniform_filter1d(speed, 48, mode="nearest")
    win = int(PLATEAU_S * FPS)
    lo, hi = np.lib.stride_tricks.sliding_window_view(v, win).min(1), np.lib.stride_tricks.sliding_window_view(v, win).max(1)
    flat = np.zeros(len(v), bool)
    for i in np.flatnonzero((hi - lo < PLATEAU_RANGE) & (lo > 8)):
        flat[i : i + win] = True
    limits, edges = [], np.flatnonzero(np.diff(np.r_[0, flat.astype(int), 0]))
    for a, b in zip(edges[::2], edges[1::2]):
        mph = float(np.median(v[a:b])) * MPH
        code = next((c for c in SPEED_CODES_MPH if c >= mph - 0.5), None)
        matched = code is not None and code - mph <= 5
        limits.append({"s0": round(float(s[a]), 1), "s1": round(float(s[b - 1]), 1), "mph": code if matched else round(mph), "source": "film",
                       "measured_mph": round(mph, 1), "matches_speed_code": bool(matched), "frames": [int(a + first_frame), int(b - 1 + first_frame)]})
    return limits


def check():
    """Self-check on the written files."""
    doc = json.loads((ASSETS / "film_alignment.json").read_text())
    s = np.array(doc["arclength_m"])  # pipeline/align_film_extend.py may have appended frames past LAST
    assert len(s) == doc["last_frame"] - FIRST + 1 == len(doc["speed_m_s"])
    assert (np.diff(s) >= -0.011).all(), "arclength goes backwards"
    for p in doc["pins"]:
        for key, target in (("entry", "s_entry"), ("stop", "s_stop"), ("depart", "s_stop")):
            if p[key] <= LAST:
                assert abs(s[p[key] - FIRST] - p[target]) < 0.02, (p["name"], key)
    line = json.loads(CENTERLINE.read_text())
    assert s[0] >= line["points"][0][0] and s[LAST - FIRST] <= line["points"][-1][0]
    secs = json.loads((ASSETS / "sections.json").read_text())["sections"]
    assert all(a["s1"] == b["s0"] for a, b in zip(secs, secs[1:])), "sections leave a gap"
    assert all(sec["s1"] > sec["s0"] for sec in secs)
    print("arclength is monotonic, all station pins are hit, sections are contiguous")
    print(f"{'leg':62s} {'centerline':>10s} {'film':>8s} {'mismatch':>9s}")
    for leg in doc["legs"]:
        extra = f"  cut at frame {leg['cut_at_frame']}: {leg['removed_by_cut_m']} m missing, {leg['removed_estimated_from_acceleration_m']} m expected from the acceleration" if "cut_at_frame" in leg else ""
        off = leg["mismatch_percent"]  # None where the odometer could not measure (align_film_extend.py)
        shown = "unknown" if off is None else f"{off:.1f}%"
        print(f"{leg['from'] + ' -> ' + leg['to']:62s} {leg['centerline_m']:10.1f} {leg['film_m']:8.1f} {shown:>9s}{extra}")
    for lim in json.loads((ASSETS / "speed_profile.json").read_text())["limits"]:
        print("plateau", lim)


if __name__ == "__main__":
    stage = sys.argv[1] if len(sys.argv) > 1 else "all"
    if stage not in ("measure", "align", "sheets", "all", "check"):
        sys.exit(f"unknown stage {stage!r}; use measure, align, sheets, all or check (see the header)")
    if stage == "measure" or (stage == "all" and not (OUT / "measure.npz").exists()):
        measure()
    if stage in ("align", "sheets", "all"):
        result = align()
        write_alignment(result)
        write_sections(result)
        write_speed_profile(result)
    if stage in ("sheets", "all"):
        sheets(result["s"])
    if stage in ("align", "sheets", "all", "check"):
        check()
    if stage in ("align", "sheets", "all"):
        # Writing the SF stretch drops what pipeline/align_film_extend.py appended, so add it back.
        import align_film_extend
        align_film_extend.extend_all()
