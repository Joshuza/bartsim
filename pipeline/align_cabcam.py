"""Align BART's 2025 Cab Cam videos to the San Francisco track and measure how today's trains move.

BART published twelve "Cab Cam" cab-view videos in September to November 2025 (catalogue in
docs/cabcam.md). Their reuse terms are not stated, so they are only watched and measured: the
downloads and every frame stay in data/cabcam/ (gitignored), and nothing from them goes into
assets, textures, sound or the sim. This script writes numbers measured from them, nothing else.

It uses the two Yellow line videos, which ride the San Francisco stretch in both directions:
  east  "Yellow Line from SFO Airport to Antioch" (2KqdAlQvj1A), Balboa Park to West Oakland,
        on assets/sf/centerline_west_oakland.json (the direction of Vincent Woo's film)
  west  "Yellow Line from Antioch to SFO Airport" (A0pzxLuFbIs), Embarcadero to Balboa Park,
        on assets/sf/centerline_other.json (the other track, which the film never rode)

The videos are 10x time-lapses (findings in docs/cabcam-findings.md): one video second is ten
real seconds. Checked three ways against the film's real-time ride: leg times give 9.4 to 10.4,
dwells come out at 22 to 31 s, and braking from 30 mph to the stop takes the same 16 s.

Method, the same idea as pipeline/align_film.py: the camera looks down the track, so a point on
the trackbed at distance D ahead appears at y = f h / D below the vanishing point. Each frame's
trackbed strip between the rails is averaged row by row and resampled on w = 1 / (y - y_vp),
which is proportional to D, so the strip simply shifts along w as the train moves. The shift
between consecutive frames is found by cross-correlation and followed with align_film's Viterbi
tracker. One scale per video turns shift into metres; it comes from the centerline distance
between stops. Stops are frames that do not change, and platform entries are the jump in
brightness as the camera leaves the tunnel for the lit station.

Stages:
  measure  decode each video's San Francisco window once (low priority, about 120 MB):
           160 px grey frames for stops, trackbed profiles at 960 px -> data/cabcam/align/*.npz
  align    stops, entries, odometry, station pins -> assets/sf/cabcam_alignment.json
           (prints each departure's seconds to 10..50 mph and each arrival's seconds from 40..10 mph)
  check    self-check on the written file

    uv run --with numpy --with scipy python3 pipeline/align_cabcam.py all

The videos must first be downloaded to data/cabcam/video/ as described in docs/cabcam.md.
"""
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
from scipy.ndimage import median_filter, uniform_filter1d

from align_film import viterbi

REPO = Path(__file__).resolve().parents[1]
VIDEO_DIR = REPO / "data/cabcam/video"
CACHE = REPO / "data/cabcam/align"
OUT = REPO / "assets/sf/cabcam_alignment.json"
FPS = 30000 / 1001
TIMELAPSE = 10.0             # real seconds per video second (see the header)
MPH = 0.44704

# Vanishing point (px in the 1920x1080 frame), fitted to the rails in stopped frames.
RIDES = {
    "east": {"video": "2KqdAlQvj1A", "title": "BART Cab Cam: Yellow Line from SFO Airport to Antioch",
             "window_s": (100.0, 245.0), "vanishing_point": (950, 563),
             "centerline": "assets/sf/centerline_west_oakland.json"},
    "west": {"video": "A0pzxLuFbIs", "title": "BART Cab Cam: Yellow Line from Antioch to SFO Airport",
             "window_s": (414.0, 516.0), "vanishing_point": (955, 541),
             "centerline": "assets/sf/centerline_other.json"},
}
SMALL_W, SMALL_H = 160, 90
STOP_DIFF = 1.2              # mean grey-level change per frame below which the view stands still
STOP_MIN_FRAMES = 12
CAPTION_TOP_PX = 880         # BART's station-name caption covers the bottom middle from here down
ENTRY_LEAD_M = 2.0           # the platform start is about this far ahead when it enters the frame
# Where the camera stands at a stop: 17 to 21 m short of the end of the platform's yellow strip,
# read from the stopped frames of both rides (strip end 40 to 64 px below the vanishing point, the
# camera 1.0 to 1.2 m above the platform, focal length about 950 px; docs/cabcam-findings.md).
# The odometry from the platform entry gives 27 to 31 m; it is reported as a cross-check only,
# because the brightness jump it starts from comes a few metres after the true platform start.
STOP_SHORT_M = 20.0
PROFILE_W, PROFILE_H, NW, MAX_LAG = 960, 540, 700, 200
MAX_WEAK_SHARE = 0.4         # legs with more weak matches than this do not set the scale


def decode(video, t0, t1, w, h):
    """Yield grey frames (h, w) of a video between t0 and t1 seconds, streamed from ffmpeg."""
    cmd = ["nice", "-n", "10", "ffmpeg", "-nostdin", "-v", "error", "-threads", "2", "-ss", f"{t0:.3f}",
           "-t", f"{t1 - t0:.3f}", "-i", str(video), "-an", "-vf", f"scale={w}:{h}", "-pix_fmt", "gray",
           "-f", "rawvideo", "-"]
    with subprocess.Popen(cmd, stdout=subprocess.PIPE) as proc:
        while len(buf := proc.stdout.read(w * h)) == w * h:
            yield np.frombuffer(buf, np.uint8).reshape(h, w).astype(np.float32)
    if proc.returncode:
        sys.exit(f"ffmpeg failed with code {proc.returncode} on {video}")


def measure(name):
    """One pass per resolution over a ride's window: small frames, and trackbed profiles on w."""
    ride = RIDES[name]
    video = VIDEO_DIR / f"{ride['video']}_1080p.mp4"
    if not video.exists():
        sys.exit(f"{video} is missing; docs/cabcam.md says how to download it")
    t0, t1 = ride["window_s"]
    small = np.array([f.astype(np.uint8) for f in decode(video, t0, t1, SMALL_W, SMALL_H)])  # uint8 as it streams: a quarter of the memory
    vx, vy = ride["vanishing_point"][0] / 2, ride["vanishing_point"][1] / 2
    dy0, dy1 = 18, int(min(172, (CAPTION_TOP_PX - 5 - 2 * vy) / 2))   # rows below the VP, above the caption
    rows = np.arange(int(np.ceil(vy + dy0)), int(vy + dy1) + 1)
    wgrid = np.linspace(1 / dy1, 1 / dy0, NW)
    inv_dy = (1 / (rows - vy))[::-1]
    profiles = []
    for img in decode(video, t0, t1, PROFILE_W, PROFILE_H):
        # Average the trackbed between the rails (they sit at about 0.37 of the row's depth).
        vals = [img[y, int(vx - 0.42 * (y - vy)) : int(vx + 0.42 * (y - vy)) + 1].mean() for y in rows]
        profiles.append(np.interp(wgrid, inv_dy, np.array(vals)[::-1]))
    CACHE.mkdir(parents=True, exist_ok=True)
    np.savez(CACHE / f"{name}.npz", t0=t0, small=small, profiles=np.array(profiles, np.float32), wgrid=wgrid)
    print(f"measured {name}: {len(small)} frames from video second {t0}")


def find_stops(small):
    """(stop, depart) frame indices: runs where the picture, outside the caption and logo, stands still."""
    keep = np.ones((SMALL_H, SMALL_W), bool)
    keep[int(SMALL_H * 0.78) : int(SMALL_H * 0.92), int(SMALL_W * 0.3) : int(SMALL_W * 0.7)] = False
    keep[int(SMALL_H * 0.75) :, int(SMALL_W * 0.8) :] = False
    still = np.abs(np.diff(small.astype(np.float32), axis=0))[:, keep].mean(1) < STOP_DIFF
    edges = np.flatnonzero(np.diff(np.r_[0, still.astype(int), 0]))
    return [(a, b) for a, b in zip(edges[::2], edges[1::2]) if b - a >= STOP_MIN_FRAMES]


def find_entry(small, stop):
    """Platform entry: the biggest brightness jump on the left of the frame in the 5 s before a stop."""
    left = small[:, 20:70, :50].reshape(len(small), -1).mean(1)
    a = max(0, stop - 150)
    return a + int(np.argmax(np.diff(left[a:stop]))) + 1


def track_shifts(profiles, wgrid):
    """Trackbed shift along w per frame pair (frame t+1 sees the trackbed nearer), and where it was weak."""
    s = profiles - uniform_filter1d(profiles, 61, axis=1, mode="nearest")
    s = s - uniform_filter1d(s, 9, axis=0, mode="nearest")   # drop what travels with the camera
    s = s / (s.std(axis=1, keepdims=True) + 1e-6)
    m = s.shape[1]
    curves = np.stack([(s[1:, : m - lag] * s[:-1, lag:]).mean(1) for lag in range(MAX_LAG + 1)], axis=1)
    curves = uniform_filter1d(curves, 3, axis=0, mode="nearest")
    path = viterbi(curves, 0.004, 6)
    i, k = np.arange(len(path)), np.clip(path, 1, MAX_LAG - 1)
    y0, y1, y2 = curves[i, k - 1], curves[i, k], curves[i, k + 1]
    sub = np.clip(0.5 * (y0 - y2) / (y0 - 2 * y1 + y2 - 1e-9), -1, 1)
    shift = np.where(path > 0, k + sub, 0.0) * (wgrid[1] - wgrid[0])
    # Weak or collapsed matches (the blur at speed hides the trackbed) are filled from neighbours.
    bad = (y1 < 0.35) | (shift < 0.35 * median_filter(shift, 15, mode="nearest"))
    shift[bad] = np.interp(np.flatnonzero(bad), np.flatnonzero(~bad), shift[~bad])
    return shift, bad


def speed_crossings(speed, start, end, levels, rising):
    """Real seconds from `start` (rising) or to `end` (falling) at which speed passes each level."""
    out = []
    for mph in levels:
        idx = np.flatnonzero(speed[start:end] >= mph * MPH)
        if not len(idx):
            out.append(None)
        else:
            frames = idx[0] if rising else end - start - idx[-1]
            out.append(round(float(frames / FPS * TIMELAPSE), 1))
    return out


def align(name):
    ride = RIDES[name]
    d = np.load(CACHE / f"{name}.npz")
    t0, small = float(d["t0"]), d["small"]
    shift, weak = track_shifts(d["profiles"], d["wgrid"])
    line = json.loads((REPO / ride["centerline"]).read_text())
    stations = sorted(line["stations"], key=lambda s: s["s_platform_end"])
    stops = find_stops(small)
    if len(stops) != len(stations):
        sys.exit(f"{name}: found {len(stops)} stops for {len(stations)} stations; check the window")
    for a, b in stops:
        shift[a:b] = 0.0                     # frames a..b stand still; b is the last still frame
    cum = np.r_[0.0, np.cumsum(shift)]       # cum[f]: summed shift up to frame f
    # Scale: centerline distance between successive stops over the summed shift, from the legs
    # where the tracker held (in long dark bores at speed it loses the blurred trackbed).
    legs = list(zip(stations, stations[1:], stops, stops[1:]))
    leg_scale = [(s2["s_platform_end"] - s1["s_platform_end"]) / (cum[a2] - cum[b1]) for s1, s2, (_, b1), (a2, _) in legs]
    leg_weak = [float(weak[b1:a2].mean()) for _, _, (_, b1), (a2, _) in legs]
    scale = float(np.median([x for x, w in zip(leg_scale, leg_weak) if w < MAX_WEAK_SHARE]))
    # Where the front stops: travelled from the platform entry, measured where the entry is clean.
    short = []
    for st, (a, _) in zip(stations, stops):
        travelled = scale * (cum[a] - cum[find_entry(small, a)])
        length = st["s_platform_end"] - st["s_platform_start"]
        if 0.7 * length < travelled + ENTRY_LEAD_M < length:   # otherwise the brightness jump was not the entry
            short.append((st["name"], round(length - ENTRY_LEAD_M - travelled, 1)))
    stop_short = float(np.median([m for _, m in short]))
    s_stop = [st["s_platform_end"] - STOP_SHORT_M for st in stations]
    # Arclength: pinned at every stop, odometry rescaled to fit each leg exactly.
    f = np.arange(len(small))
    s = s_stop[0] - scale * (cum[stops[0][0]] - cum)
    for i, ((_, b), (a2, _)) in enumerate(zip(stops, stops[1:])):
        leg = (f >= b) & (f <= a2)
        s[leg] = s_stop[i] + (s_stop[i + 1] - s_stop[i]) * (cum[f[leg]] - cum[b]) / (cum[a2] - cum[b])
    after = f >= stops[-1][1]
    s[after] = s_stop[-1] + scale * (cum[f[after]] - cum[stops[-1][1]])
    for (a, b), at in zip(stops, s_stop):
        s[a : b + 1] = at
    speed = scale * np.r_[shift, 0.0] * FPS / TIMELAPSE
    speed = uniform_filter1d(median_filter(speed, 7, mode="nearest"), 5, mode="nearest")
    for a, b in stops:
        speed[a : b + 1] = 0.0
    clean_entry = dict(short)
    pins, perf = [], []
    for i, (st, (a, b)) in enumerate(zip(stations, stops)):
        e = find_entry(small, a)
        entry = round(t0 + e / FPS, 2) if st["name"] in clean_entry else None   # None: not found from brightness
        pins.append({"name": st["name"], "entry_video_s": entry, "stop_video_s": round(t0 + a / FPS, 2),
                     "depart_video_s": round(t0 + b / FPS, 2), "dwell_real_s": round((b - a) / FPS * TIMELAPSE, 1),
                     "s_stop": round(s_stop[i], 1), "s_platform_end": st["s_platform_end"]})
        prev_depart = stops[i - 1][1] if i else 0
        next_stop = stops[i + 1][0] if i + 1 < len(stops) else len(speed)
        perf.append({"station": st["name"],
                     "departure_s_to_10_20_30_40_50_mph": speed_crossings(speed, b, next_stop, (10, 20, 30, 40, 50), True),
                     "arrival_s_from_40_30_20_10_mph_to_stop": speed_crossings(speed, prev_depart, a, (40, 30, 20, 10), False)})
    return {"video": ride["video"], "title": ride["title"], "url": f"https://www.youtube.com/watch?v={ride['video']}",
            "centerline": ride["centerline"], "first_video_s": t0, "fps": round(FPS, 4),
            "metres_per_unit_shift": round(scale, 1), "leg_scales": [round(x, 1) for x in leg_scale],
            "leg_weak_share": [round(x, 2) for x in leg_weak],
            "stop_short_of_platform_end_m": STOP_SHORT_M,
            "stop_short_from_odometry_m": round(stop_short, 1), "stop_short_from_odometry_by_station_m": dict(short),
            "pins": pins, "performance": perf,
            "arclength_m": [round(float(x), 1) for x in s], "speed_m_s": [round(float(x), 2) for x in speed]}


def write(results):
    doc = {
        "what": ("arclength_m[i] and speed_m_s[i] are the camera's position on the ride's centerline and its real "
                 "speed at video second first_video_s + i / fps. Real time is 10 x video time."),
        "source": "BART Cab Cam series (2025), watched and measured only; see docs/cabcam.md and docs/cabcam-findings.md",
        "timelapse_real_s_per_video_s": TIMELAPSE,
        "method": "pipeline/align_cabcam.py: trackbed odometry, scale from stop-to-stop centerline distance, pinned at stops",
        "rides": results,
    }
    OUT.write_text(json.dumps(doc))
    print(f"wrote {OUT}")


def check():
    doc = json.loads(OUT.read_text())
    for name, r in doc["rides"].items():
        s = np.array(r["arclength_m"])
        assert len(s) == len(r["speed_m_s"])
        assert (np.diff(s) >= -0.05).all(), f"{name}: arclength goes backwards"
        assert all(0.5 < x / r["metres_per_unit_shift"] < 2.0 for x in r["leg_scales"]), f"{name}: a leg's scale is far off"
        for p in r["pins"]:
            i = round((p["stop_video_s"] - r["first_video_s"]) * r["fps"])
            assert abs(s[i] - p["s_stop"]) < 0.5, (name, p["name"])
            assert 18 <= p["dwell_real_s"] <= 90, (name, p["name"], p["dwell_real_s"])
        print(f"{name}: {len(r['pins'])} stops pinned, scale {r['metres_per_unit_shift']} (legs {r['leg_scales']}), "
              f"camera stops {r['stop_short_of_platform_end_m']} m short of the platform end "
              f"(odometry says {r['stop_short_from_odometry_m']} m)")
        for p in r["performance"]:
            print(f"  {p['station']:26s} up {p['departure_s_to_10_20_30_40_50_mph']}  down {p['arrival_s_from_40_30_20_10_mph_to_stop']}")


if __name__ == "__main__":
    stage = sys.argv[1] if len(sys.argv) > 1 else "all"
    if stage not in ("measure", "align", "check", "all"):
        sys.exit(f"unknown stage {stage!r}; use measure, align, check or all")
    for ride_name in RIDES:
        if stage == "measure" or (stage == "all" and not (CACHE / f"{ride_name}.npz").exists()):
            measure(ride_name)
    if stage in ("align", "all"):
        write({ride_name: align(ride_name) for ride_name in RIDES})
    if stage in ("align", "check", "all"):
        check()
