"""Extend the film alignment past Embarcadero: through the Transbay Tube to West Oakland.

pipeline/align_film.py aligns the San Francisco stretch and calibrates its odometer by counting
liner rings. The Transbay Tube has no rings to count (it is a steel shell lined with cast
concrete), so this stretch uses only the trackbed rays of that same odometer, which see the
trackbed at the camera height everywhere and keep the San Francisco calibration. The measured
travel is pinned at the Embarcadero departure and at the West Oakland stop, and two checks are
reported: the mismatch over the whole hop, and the film's distance between the two tube
ventilation structures against the published length of the tube. The ventilation structures and
the Oakland portal are pinned too (their arclengths from the NTSB mileposts, see
pipeline/transbay_profile.py), so the tube's own scale error stays inside the tube.

Reads   data/footage_map/proxy_east_960_24fps.mp4   the film from 1960 s to 2400 s at 960 px, made by
            ffmpeg -ss 1960 -i footage/tunnel_vision_full_2160p.mkv -t 440 -an
                   -vf scale=960:540:flags=area -r 24 -c:v libx264 -crf 18 data/footage_map/proxy_east_960_24fps.mp4
        assets/sf/centerline_west_oakland.json      (pipeline/build_centerline.py --route west-oakland)
        assets/sf/film_alignment.json               for the San Francisco calibration and the Embarcadero pin
Writes  appends to assets/sf/film_alignment.json, sections.json and speed_profile.json; every
        appended record carries "stretch": "west-oakland", so a rerun replaces it instead of
        adding it twice. Caches data/alignment/east/measure.npz; sheets in data/alignment/east/sheets/.

    uv run --with numpy --with scipy --with pillow pipeline/align_film_extend.py [measure|align|sheets|all|check]

align_film.py's own `align` and `all` call extend_all() at the end, so its output keeps this stretch.
"""
import json
import sys
from pathlib import Path

import numpy as np
from scipy.ndimage import uniform_filter1d

sys.path.insert(0, str(Path(__file__).resolve().parent))
import align_film as af  # noqa: E402
import transbay_profile as tube  # noqa: E402

STRETCH = "west-oakland"
PROXY = af.REPO / "data/footage_map/proxy_east_960_24fps.mp4"
PROXY_FIRST_FRAME = 47040                  # 1960 s
CENTERLINE = af.REPO / "assets/sf/centerline_west_oakland.json"
OUT = af.OUT / "east"
START_STATION, END_STATION = "Embarcadero", "West Oakland"
END_COARSE = {"enter": 55896, "stop": 56370, "depart": 57066}   # docs/footage-map.json, to about 0.5 to 2 s
FIRST, LAST = 47350, 57066 + 48            # Embarcadero departure to just past the West Oakland departure
PAD = af.PAD
STOPPED_STRIP_DIFF = 1.2                   # mean grey change between frames below this: the train stands still


# What the film shows, read from data/alignment/east/sheets/ and the clean excerpt
# (footage/transbay_tube_zoom_background.mp4, film frame = excerpt frame + 48138).
# (first film frame, type, walkway side, other track, note). A section runs to the next entry.
# transbay_tube: the immersed tube's train bore, steel shell with a cast concrete lining, smooth;
# ventilation_structure: the concrete buildings at each end of the tube; aerial: elevated guideway.
# The first field is a film frame (int), or an arclength (float) where the film cannot place the
# boundary but OpenStreetMap can (the aerial track, the platform).
SECTIONS = [
    (47350, "box", "left", "left", "The Embarcadero platform end: the station box and a headwall into the bore."),
    (47430, "bored_ring", "left", "separate bore", "Steel ring-lined bore from Embarcadero toward the bay, as in the San Francisco bores."),
    (48040, "ventilation_structure", "left", "left", "San Francisco ventilation structure: a brightly lit room where the bore meets the tube."),
    (48110, "transbay_tube", "left", "behind the gallery wall", "Transbay Tube train bore: smooth concrete lining, a cable tray on the crown, two pipes high on the right, lights high on the left, yellow exit signs at the gallery doors on the left, blue milepost plates on the right."),
    (52282, "transbay_tube", "left", "behind the gallery wall", "Yellow-lit stretch of the tube, a ring frame across the bore ahead (frames 52282 to 52546)."),
    (52546, "transbay_tube", "left", "behind the gallery wall", "Darker lining for a few seconds, then the tube as before."),
    (52920, "ventilation_structure", "left", "left", "Oakland ventilation structure: the lit transition from the tube into the box."),
    (52975, "box", "left", "left", "Cut-and-cover box under the Port of Oakland to the portal: flat walls, conduit trays on the ceiling, lights along the ceiling edges."),
    (53805, "at_grade", "none seen", "left", "The Oakland portal into daylight, then a slab trackway between low curbs and fences, rising onto the aerial structure."),
    (17906.0, "aerial", "none seen", "left", "Aerial structure to West Oakland in low evening sun: concrete deck and parapets, light poles, houses and warehouses below."),
    (19548.7, "station_platform", "right", "left", "West Oakland: aerial side platform on the right under teal canopies; the other platform beyond the other track."),
]
LANDMARKS_READ = [
    (48070, "ventilation", "around", "San Francisco ventilation structure, a lit room with doors on the left."),
    (52945, "ventilation", "around", "Oakland ventilation structure, the lit transition into the box."),
    (53805, "portal", "ahead", "Oakland portal: the box ends and the track comes out into daylight."),
    (55366, "train", "left", "A train passes on the left track (about 38:27 in the film)."),
]


def stopped(strips):
    """Per frame pair: True where consecutive frames are the same picture (the train stands)."""
    d = np.abs(np.diff(strips[:, :, ::4].astype(np.int16), axis=0)).mean(axis=(1, 2))
    return uniform_filter1d(d, 9) < STOPPED_STRIP_DIFF


def refine_stop(still, first, coarse_stop, coarse_depart):
    """The first standing frame and the first moving frame at the end station, near the coarse times."""
    i0, i1 = coarse_stop - 72 - first, coarse_depart + 72 - first
    standing = np.flatnonzero(still[i0:i1]) + i0
    assert len(standing) > 24, "no standing frames near the West Oakland stop"
    return int(standing[0] + first + 1), int(standing[-1] + first + 1)


def station(line, name):
    return next(st for st in line["stations"] if st["name"].startswith(name))


def odometry():
    """Travel per frame pair (m), the stopped mask and hidden cuts, for film frames from the cache's first frame."""
    m = np.load(OUT / "measure.npz")
    strips = m["strips"]
    cuts = af.find_cuts(strips)
    shift, score = np.zeros((len(strips) - 1, len(af.RAY_DEG))), np.zeros((len(strips) - 1, len(af.RAY_DEG)))
    edges = [0] + [e for t in cuts for e in (t, t + 2)] + [len(strips) - 1]
    for a, b in zip(edges[::2], edges[1::2]):
        for j in range(len(af.RAY_DEG)):
            shift[a:b, j], score[a:b, j] = af.track_ray(strips[a:b + 1, j], m["ray_ok"][j])
    scale = json.loads((af.ASSETS / "film_alignment.json").read_text())["scale"]["metres_per_unit_shift_by_ray_deg"]
    k_ray = {int(k): v for k, v in scale.items()}
    # No wall or crown rays: the tube's walls are not at the San Francisco bore's distance.
    travel = af.fuse(shift, score, k_ray, False, False, cuts)
    return int(m["first_frame"]), travel, stopped(strips), cuts, m["slit"]


# Places the camera passes that have a known arclength, read from the film by eye (sheets in
# data/alignment/east/sheets/) and checked on the brightness of the frames: (film frame, place in
# pipeline/transbay_profile.places). The San Francisco ventilation structure is the brightly lit
# room between the steel ring bore and the tube (frames 48040 to 48110); the Oakland one the lit
# transition from the tube into the box (frames 52920 to 52975), which the NTSB mileposts put
# 0.67 mi before the portal, as the film's box is long; the portal is where the picture turns to daylight.
PINS_READ = [(48085, "sf_ventilation_structure"), (52945, "oakland_ventilation_structure"), (53805, "oakland_portal")]
# In sunshine on the aerial track the trackbed rays lock onto the train's own shadow, which moves
# with the camera, and the other rays see sky: the odometer reads near zero. From the portal to
# the first frame under the West Oakland canopy, where the rays agree again, the position is a
# cubic in time that matches the measured speed at both ends; from there to the stop it is the
# measured travel counted back from the stop.
STATION_ODOMETRY_FROM = 55940
SPEED_WINDOW = 48  # frames either side used for the end speeds


def hermite(t: np.ndarray, d: float, v0: float, v1: float, T: float) -> np.ndarray:
    """Distance at times t from 0 to T: d covered, speed v0 at the start and v1 at the end."""
    a = (3 * d - (2 * v0 + v1) * T) / T ** 2
    b = ((v0 + v1) * T - 2 * d) / T ** 3
    return v0 * t + a * t ** 2 + b * t ** 3


def align():
    first, travel, still, cuts, slit = odometry()
    line = json.loads(CENTERLINE.read_text())
    a, b = station(line, START_STATION), station(line, END_STATION)
    stop, depart = refine_stop(still, first, END_COARSE["stop"], END_COARSE["depart"])
    travel = np.where(still, 0.0, travel)
    cum = np.r_[0.0, np.cumsum(travel)]
    at = lambda frame: float(cum[frame - first])
    s_portal = next(g["s1"] for g in line["segments"] if g["kind"] == "tunnel" and g["s1"] > a["s_platform_end"])
    where = tube.places(s_portal)
    s_stop = b["s_platform_end"] - af.STOP_MARGIN_M
    f_ok = STATION_ODOMETRY_FROM
    s_ok = s_stop - (at(stop) - at(f_ok))
    pins = [(FIRST, a["s_platform_end"] - af.STOP_MARGIN_M, f"{START_STATION} depart")]
    pins += [(f, where[place], place.replace("_", " ")) for f, place in PINS_READ]
    frames = np.arange(FIRST, LAST + 1)
    c = cum[frames - first]
    s, legs = np.zeros(len(frames)), []
    for (fa, sa, na), (fb, sb, nb) in zip(pins, pins[1:]):  # measured travel stretched between each pair of pins
        inside = (frames >= fa) & (frames <= fb)
        s[inside] = sa + (c[inside] - at(fa)) * (sb - sa) / (at(fb) - at(fa))
        legs.append({"from": na, "to": nb, "frames": [fa, fb], "centerline_m": round(sb - sa, 1), "film_m": round(at(fb) - at(fa), 1),
                     "mismatch_percent": round(100 * ((at(fb) - at(fa)) / (sb - sa) - 1), 1), "stretch": STRETCH,
                     "method": "trackbed rays only, San Francisco calibration; no ring count in the tube"})
    fp, sp = pins[-1][0], pins[-1][1]
    v0 = (at(fp) - at(fp - SPEED_WINDOW)) / SPEED_WINDOW * af.FPS
    v1 = (at(f_ok + SPEED_WINDOW) - at(f_ok)) / SPEED_WINDOW * af.FPS
    span = (frames > fp) & (frames < f_ok)
    s[span] = sp + hermite((frames[span] - fp) / af.FPS, s_ok - sp, v0, v1, (f_ok - fp) / af.FPS)
    legs.append({"from": pins[-1][2], "to": "under the West Oakland canopy", "frames": [fp, f_ok], "centerline_m": round(s_ok - sp, 1),
                 "film_m": round(at(f_ok) - at(fp), 1), "mismatch_percent": None, "stretch": STRETCH,
                 "method": f"not measured (the odometer fails in sunshine); a cubic in time from {v0:.1f} m/s to {v1:.1f} m/s"})
    tail = frames >= f_ok
    s[tail] = s_stop - (at(stop) - c[tail])
    s[frames >= stop] = s_stop
    legs.append({"from": "under the West Oakland canopy", "to": f"{END_STATION} stop", "frames": [f_ok, stop], "centerline_m": round(s_stop - s_ok, 1),
                 "film_m": round(at(stop) - at(f_ok), 1), "mismatch_percent": 0.0, "stretch": STRETCH,
                 "method": "measured travel counted back from the stop"})
    speed = uniform_filter1d(np.clip(np.r_[np.diff(s), 0.0] * af.FPS, 0, None), 12, mode="nearest")
    entry_s = b["s_platform_start"] - af.ENTRY_LEAD_M
    entry_frame = int(frames[np.searchsorted(s, entry_s)])
    pin = {"name": b["name"], "entry": entry_frame, "stop": stop, "depart": depart, "s_entry": entry_s, "s_stop": s_stop,
           "s_platform_start": b["s_platform_start"], "s_platform_end": b["s_platform_end"], "stretch": STRETCH,
           "entry_frame_footage_map": END_COARSE["enter"], "entry_precision_s": 2.0,
           "places": [{"frame": f, "s": round(v, 1), "place": n} for f, v, n in pins[1:]]}
    whole = {"from": pins[0][2], "to": f"{END_STATION} stop", "frames": [FIRST, stop], "centerline_m": round(s_stop - pins[0][1], 1),
             "film_m": round(at(stop) - at(FIRST), 1), "stretch": STRETCH, "whole_hop": True,
             "note": "the film distance is short mainly because the odometer reads near zero on the sunny aerial track"}
    whole["mismatch_percent"] = round(100 * (whole["film_m"] / whole["centerline_m"] - 1), 1)
    if cuts:
        whole["hidden_cuts_at_frames"] = [int(t + first + 1) for t in cuts]
    return {"first": first, "s": s, "speed": speed, "legs": legs + [whole], "pin": pin, "cuts": cuts, "slit": slit}


def tube_check(r):
    """The film's distance between the two ventilation structures against the published one (the mileposts)."""
    leg = next(leg for leg in r["legs"] if leg["from"] == "sf ventilation structure")
    return {**leg, "published_source": "NTSB RAR-79-05 appendix B: SF ventilation structure milepost 6.99, Oakland 3.34 (3.65 mi)"}


def sections_and_landmarks(r):
    s = r["s"]
    at = lambda frame: float(s[int(np.clip(frame, FIRST, LAST)) - FIRST])
    frame_of = lambda v: int(v) if isinstance(v, int) else int(FIRST + np.searchsorted(s, v))  # noqa: E731
    s_of = lambda v: at(v) if isinstance(v, int) else float(v)  # noqa: E731
    rows = []
    for (f0, kind, walkway, other, note), nxt in zip(SECTIONS, SECTIONS[1:] + [(r["pin"]["s_platform_end"], None, None, None, None)]):
        rows.append({"type": kind, "s0": round(s_of(f0), 1), "s1": round(s_of(nxt[0]), 1), "frames": [frame_of(f0), frame_of(nxt[0])],
                     "walkway_side": walkway, "other_track": other, "notes": note, "stretch": STRETCH})
    for a, b in zip(rows, rows[1:]):  # contiguous, as in the San Francisco stretch
        b["s0"] = a["s1"]
    off = r["first"]
    boxes = af.blue_boxes(r["slit"]) + off
    lights = af.tube_lights(r["slit"]) + off
    kind_at = lambda frame: next((row["type"] for row in reversed(rows) if row["frames"][0] <= frame), None)
    marks = [{"type": kind, "s": round(at(f), 1), "side": side, "frame": f, "source": "read from frames", "notes": note, "stretch": STRETCH}
             for f, kind, side, note in LANDMARKS_READ]
    marks += [{"type": "milepost_plate", "s": round(at(f) + af.BOX_AHEAD_M, 1), "side": "right", "frame": int(f), "source": "detected", "stretch": STRETCH}
              for f in boxes if FIRST <= f <= LAST and kind_at(f) in ("bored_ring", "transbay_tube", "box")]
    marks += [{"type": "wall_light", "s": round(at(f) + af.LIGHT_AHEAD_M, 1), "side": "left", "frame": int(f), "source": "detected", "stretch": STRETCH}
              for f in lights if FIRST <= f <= LAST and kind_at(f) in ("bored_ring", "transbay_tube", "box")]
    return rows, marks


def write(r):
    """Append this stretch to the three files, replacing an earlier copy of it."""
    path = af.ASSETS / "film_alignment.json"
    doc = json.loads(path.read_text())
    keep = af.LAST - af.FIRST + 1
    sf_end = doc["arclength_m"][keep - 1]
    gap = FIRST - af.LAST - 1                     # standing at Embarcadero between the SF stop and the departure
    doc["arclength_m"] = doc["arclength_m"][:keep] + [sf_end] * gap + [round(float(v), 2) for v in r["s"]]
    doc["speed_m_s"] = doc["speed_m_s"][:keep] + [0.0] * gap + [round(float(v), 2) for v in r["speed"]]
    doc["last_frame"] = LAST
    doc["pins"] = [p for p in doc["pins"] if p.get("stretch") != STRETCH] + [r["pin"]]
    doc["legs"] = [leg for leg in doc["legs"] if leg.get("stretch") != STRETCH] + r["legs"]
    doc["extensions"] = {**doc.get("extensions", {}), STRETCH: {
        "centerline": "assets/sf/centerline_west_oakland.json", "frames": [FIRST, LAST], "proxy": str(PROXY.relative_to(af.REPO)),
        "method": "trackbed rays only, with the San Francisco ring calibration; pinned at the Embarcadero departure and the West Oakland stop",
        "tube_check": tube_check(r)}}
    doc["what"] = ("arclength_m[i] and speed_m_s[i] are the camera's position and speed at film frame first_frame + i, on "
                   "assets/sf/centerline.json up to Embarcadero and on assets/sf/centerline_west_oakland.json after it (the two agree up to s 10642)")
    path.write_text(json.dumps(doc))

    path = af.ASSETS / "sections.json"
    sec = json.loads(path.read_text())
    rows, marks = sections_and_landmarks(r)
    sec["sections"] = [x for x in sec["sections"] if x.get("stretch") != STRETCH] + rows
    sec["landmarks"] = sorted([x for x in sec["landmarks"] if x.get("stretch") != STRETCH] + marks, key=lambda m: m["s"])
    sec["types"] = {**sec.get("types", {}),
                    "transbay_tube": "the Transbay Tube's train bore: a steel shell lined with cast concrete, smooth, no ring joints (built by blender/build_transbay_tube.py)",
                    "ventilation_structure": "the concrete ventilation buildings at each end of the Transbay Tube",
                    "aerial": "elevated guideway in open air"}
    path.write_text(json.dumps(sec, indent=1))

    path = af.ASSETS / "speed_profile.json"
    prof = json.loads(path.read_text())
    guessed = next(leg["frames"] for leg in r["legs"] if leg["mismatch_percent"] is None and not leg.get("whole_hop"))
    # A plateau on the stretch the odometer could not measure would only describe the cubic, so it is left out.
    limits = [dict(x, stretch=STRETCH) for x in af.plateaus(r["s"], r["speed"], FIRST)
              if x["frames"][1] < guessed[0] or x["frames"][0] > guessed[1]]
    prof["limits"] = [x for x in prof["limits"] if x.get("stretch") != STRETCH] + limits
    curve = prof["curve"]
    keep = [i for i, v in enumerate(curve["s_m"]) if v <= sf_end]
    grid = np.arange(np.ceil(sf_end / 5) * 5 + 5, r["s"][-1], 5.0)
    moving = np.r_[True, np.diff(r["s"]) > 1e-6]
    mph = np.interp(grid, r["s"][moving], r["speed"][moving] * af.MPH)
    prof["curve"] = {"s_m": [curve["s_m"][i] for i in keep] + grid.tolist(),
                     "mph": [curve["mph"][i] for i in keep] + [round(float(x), 1) for x in mph]}
    path.write_text(json.dumps(prof))
    return limits


def check():
    doc = json.loads((af.ASSETS / "film_alignment.json").read_text())
    s = np.array(doc["arclength_m"])
    assert len(s) == doc["last_frame"] - af.FIRST + 1 == len(doc["speed_m_s"])
    assert (np.diff(s) >= -0.011).all(), "arclength goes backwards"
    pin = next(p for p in doc["pins"] if p.get("stretch") == STRETCH)
    assert abs(s[pin["stop"] - af.FIRST] - pin["s_stop"]) < 0.02, "West Oakland stop pin missed"
    assert abs(s[FIRST - af.FIRST] - s[af.LAST - af.FIRST]) < 0.02, "the train moved while standing at Embarcadero"
    secs = json.loads((af.ASSETS / "sections.json").read_text())["sections"]
    assert all(a["s1"] == b["s0"] for a, b in zip(secs, secs[1:])), "sections leave a gap"
    for leg in (leg for leg in doc["legs"] if leg.get("stretch") == STRETCH):
        print(f"{leg['from']:30s} -> {leg['to']:30s} centerline {leg['centerline_m']:8.1f} m, film {leg['film_m']:8.1f} m, "
              f"mismatch {leg['mismatch_percent']} %  {leg.get('method', '')}")
    for place in pin["places"]:
        assert abs(s[place["frame"] - af.FIRST] - place["s"]) < 0.06, f"{place['place']} pin missed"  # place s is rounded to 0.1 m
    print(f"West Oakland stop at frame {pin['stop']}, departure {pin['depart']}; platform entry at frame {pin['entry']} "
          f"(docs/footage-map.md: {pin['entry_frame_footage_map']}, good to about 2 s)")
    print("tube check:", doc["extensions"][STRETCH]["tube_check"])


def measure():
    af.measure(proxy=PROXY, proxy_first=PROXY_FIRST_FRAME, first=FIRST - PAD, n=LAST - FIRST + 1 + 2 * PAD, path=OUT / "measure.npz")


def extend_all():
    """Align and append this stretch if it has been measured (called by align_film.py too)."""
    if not (OUT / "measure.npz").exists():
        print(f"{STRETCH}: not measured yet ({OUT / 'measure.npz'}), run pipeline/align_film_extend.py measure")
        return None
    r = align()
    for lim in write(r):
        print("plateau", lim)
    check()
    return r


if __name__ == "__main__":
    stage = sys.argv[1] if len(sys.argv) > 1 else "all"
    if stage == "measure" or (stage == "all" and not (OUT / "measure.npz").exists()):
        measure()
    if stage not in ("measure", "align", "sheets", "all", "check"):
        sys.exit("stages: measure, align, sheets, all, check")
    if stage == "check":
        check()
    result = extend_all() if stage in ("align", "sheets", "all") else None
    if stage in ("sheets", "all") and result is not None:
        af.sheets(result["s"], first=FIRST, proxy=PROXY, proxy_first=PROXY_FIRST_FRAME, out=OUT / "sheets")
