"""Speed limits on the Red Line where OpenStreetMap's own are missing or too high: the 70 mph default, the
codes derived from BART's Cab Cam (DERIVED_MPH), OSM's maxspeed capped at 70 mph (way_kmh), and the rules that
lay them over OSM's rows (with_derived, merge_short). build_centerline.py imports these, and the other pipeline
scripts read them through it as bc.DERIVED_MPH and so on.
Run: python3 pipeline/red_line_speeds.py   (a self-check)"""

# Speed where OSM has no maxspeed. BART System Facts: "70 mph maximum". The
# contact rail spec (BART Facilities Standards R3.2.3, section 34 24 13, 2.01 C)
# requires collector speeds of 0 to 80 mph, so 80 is the capability, 70 the line speed.
DEFAULT_KMH = round(70 * 1.609344, 1)

# Speeds DERIVED from BART's 2025 Cab Cam where OSM has no maxspeed: the SFO wye and the Millbrae leg.
# Measured with align_cabcam's trackbed odometry, each leg scaled to the centerline distance between
# its stops, on "Red Line from Millbrae to Richmond" (yYVpPqd66FA, video s 0 to 58) and "Richmond to
# Millbrae" (75uZBphGvhE, video s 375 to 432). Held speeds are snapped to BART's fixed speed codes
# "0, 6, 18, 27, 36, 50 and 70 mph" (BART Sustainable Communities Operations Analysis, Arup 2013, p. 23).
# Both rides crawl about 6 mph over the last 100 m into SFO's stub and hold about 35 mph on the wye's
# aerial curves. No fan or BART speed map of the SFO wye was found. (s0, s1, mph) on forward s.
# The red 6 mph span ends 116 m short of the stop mark, measured from the old SFO stop (front at s -15576);
# with SFO's platform moved to s -15648 to -15435 (OSM and the Cab Cam) the mark is the bumper, so it ends at -15532.
# The rest of "red", San Francisco's subway (s 544 to 10831) and 19th St to Richmond (s 23417 to 42282),
# is fitted by pipeline/fit_cabcam_speeds.py from the Millbrae to Richmond ride: held
# stretches snapped up to the next code, the higher neighbour's code between them. The reverse line
# takes these beside it, as it takes the forward track's other limits, except where its own rides
# measured otherwise (build_reverse_lines.py OWN_MPH).
# 19th St Oakland to MacArthur (s 23417 to 25298) was fitted at 27 mph from this one ride, which took
# about 235 s. The Orange Line ride on the same track ("BART Cab Cam: Orange Line from Berryessa/North
# San José to Richmond", hwVf3bIWm2Q, video s 350 to 376) took about 185 s and held 31 to 37 mph by odometry, and
# ATO never runs above its code, so the code is 36 mph. GTFS gives the leg 180 s.
# GAMEPLAY rows (a fourth field, their source): the real approach into the airport station
# is too slow to be fun. Into SFO's stub both ways the real 6 and 18 mph codes give way to
# 36 mph until 200 m before the stop mark, then 18 mph, which ATO and a driver stop from comfortably.
# The real codes, for going back: red (-15648, -15532, 6), (-15532, -15300, 18), (-15300, -14650, 36);
# red_millbrae (-16820, -15996, 36), (-15996, -15836, 18), (-15836, -15640, 6).
# The second set (WYE_GAMEPLAY): the real 18 mph zones after MacArthur and after 19th St Oakland
# are long and no fun to drive. Through the Oakland
# Wye the slow code stays only on its tightest curve (radius 178 to 235 m), about 230 m; before and after it the train
# runs at 36, where no curve asks more than 1.1 m/s2 (36 mph by 19th Street already asks 1.3 to 1.7). That curve
# keeps the real 18 mph, as a self-described BART operator reports under automatic control
# (reddit.com/r/Bart/comments/1sneh5u/comment/oh452fv, 2026-04-19), and
# 230 m of it is short. The
# short 27 mph before Ashby lies on nearly straight track and becomes 36. The southbound way out of MacArthur is in
# build_reverse_lines.py OWN_MPH.
# The real codes, for going back: red (20780.11, 21130.98, 27) and (21130.98, 22004.05, 18), both OpenStreetMap's, and
# (27775.0, 28099.5, 27), fitted from the Cab Cam. BART's SCOA report (Arup 2013, p. 20) names the wye's 18 mph
# restriction, and the 2025 Red Line ride ran 15 to 20 mph through it.
# OpenStreetMap's own maxspeed tags win over the derived rows, and the gameplay rows win over both.
SFO_GAMEPLAY = "gameplay, faster than the real line on purpose"
WYE_GAMEPLAY = "gameplay, faster than the real line on purpose, at the wye"
DERIVED_MPH = {
    "red": [(-15648.0, -15425.0, 18, SFO_GAMEPLAY), (-15425.0, -14650.0, 36, SFO_GAMEPLAY), (-14650.0, -14216.8, 50),
            (544.29, 2341.6, 50), (2341.6, 3645.3, 70), (3645.3, 4117.9, 50), (4117.9, 5013.7, 70), (5013.7, 9746.9, 50),
            (9746.9, 10321.1, 36), (10321.1, 10831.31, 50),
            (20780.11, 21480.0, 36, WYE_GAMEPLAY), (21480.0, 21710.0, 18, WYE_GAMEPLAY), (21710.0, 22004.05, 36, WYE_GAMEPLAY),
            (23417.28, 25297.7, 36, "derived, Cab Cam: the Orange Line ride held 36 mph here"), (25297.7, 27775.0, 50),
            (27775.0, 28099.5, 36, WYE_GAMEPLAY), (28099.5, 28622.6, 50), (28622.6, 29173.6, 70), (29173.6, 30049.9, 50),
            (30049.9, 30897.6, 36), (30897.6, 31728.8, 50), (31728.8, 35266.7, 70), (35266.7, 35783.6, 50),
            (35783.6, 37206.0, 70), (37206.0, 37816.9, 50), (37816.9, 38229.1, 36), (38229.1, 40942.2, 70),
            (40942.2, 42282.0, 36)],  # through Richmond to the end of the tail track, which had the 70 default
    "red_millbrae": [(-18579.88, -18380.0, 18), (-18380.0, -18150.0, 27), (-18150.0, -16820.0, 50),
                     (-16820.0, -15870.0, 36, SFO_GAMEPLAY), (-15870.0, -15640.0, 18, SFO_GAMEPLAY)],
}


def with_derived(limits: list[dict], derived: list[tuple]) -> list[dict]:
    """Speed limit rows with DERIVED_MPH spans laid over the rows that only had the 70 mph default, and its
    gameplay spans over any row."""
    cuts = sorted({x for r in limits for x in (r["s0"], r["s1"])} | {x for d in derived for x in d[:2]})
    out = []
    for a, b in zip(cuts, cuts[1:]):
        m = 0.5 * (a + b)
        row = next((r for r in limits if r["s0"] <= m < r["s1"]), None)
        if row is None:
            continue
        hit = next((d for d in derived if d[0] <= m < d[1]), None)
        source = hit[3] if hit and len(hit) > 3 else "derived, Cab Cam"
        new = {**row, "kmh": round(hit[2] * 1.609344, 1), "source": source} if hit and (row["source"] == "default" or source.startswith("gameplay")) else row
        if out and out[-1]["kmh"] == new["kmh"] and out[-1]["source"] == new["source"] and out[-1]["s1"] == a:
            out[-1] = {**out[-1], "s1": b}
        else:
            out.append({**new, "s0": a, "s1": b})
    return out

MIN_SPAN_M = 50.0  # a speed span shorter than this is a mapping sliver, not a code a train could act on


def merge_short(limits: list[dict], min_m: float = MIN_SPAN_M) -> list[dict]:
    """Speed limit rows with every span shorter than min_m folded into its stricter neighbour.

    OSM splits ways at switches and bridge ends, and a 16 m way can carry its own maxspeed (or none,
    which reads as the 70 mph default) between two others (s 21131 and -5451
    on the Red Line). Taking the slower neighbour keeps the limit on the safe side."""
    out = [dict(r) for r in limits]
    while len(out) > 1:
        i = next((k for k, r in enumerate(out) if r["s1"] - r["s0"] < min_m), None)
        if i is None:
            break
        j = min((k for k in (i - 1, i + 1) if 0 <= k < len(out)), key=lambda k: out[k]["kmh"])
        out[j] = {**out[j], "s0": min(out[j]["s0"], out[i]["s0"]), "s1": max(out[j]["s1"], out[i]["s1"])}
        del out[i]
    return out


def way_kmh(tags: dict) -> float | None:
    """OSM's maxspeed in km/h, at most 70 mph. OSM tags the Transbay Tube 80 mph, its design speed, but "the
    maximum operating speed BART currently uses today is 70 mph" (Arup for BART, SCOA, 2013, p. 23), revenue
    trains ran near 80 only a few times in 2023 (BARTchives, 2026-01-23), and the film's train held 65 to 68 mph
    the whole way through the tube (assets/sf/speed_profile.json), a 70 mph code. The Cab Cam
    odometry gave 80, but it is unreliable above about 50 mph (docs/cabcam-findings.md)."""
    v = tags.get("maxspeed")
    if not v:
        return None
    try:
        num = float(v.split()[0])
    except ValueError:  # maxspeed=signals and the like: treat as untagged
        return None
    return min(round(num * 1.609344, 1) if "mph" in v else num, DEFAULT_KMH)


if __name__ == "__main__":
    rows = [{"s0": 0.0, "s1": 100.0, "kmh": 80.0, "source": "osm"}, {"s0": 100.0, "s1": 120.0, "kmh": DEFAULT_KMH, "source": "default"},
            {"s0": 120.0, "s1": 300.0, "kmh": 50.0, "source": "osm"}]
    assert merge_short(rows) == [rows[0], {**rows[2], "s0": 100.0}], "a 20 m span goes into its slower neighbour"
    default = {"s0": 0.0, "s1": 200.0, "kmh": DEFAULT_KMH, "source": "default"}
    assert with_derived([default], [(50.0, 100.0, 36)]) == [
        {**default, "s1": 50.0}, {"s0": 50.0, "s1": 100.0, "kmh": 57.9, "source": "derived, Cab Cam"}, {**default, "s0": 100.0}]
    osm = {"s0": 0.0, "s1": 100.0, "kmh": 29.0, "source": "osm"}
    assert with_derived([osm], [(0.0, 100.0, 36)]) == [osm], "a fitted code gives way to OSM's"
    assert with_derived([osm], [(50.0, 100.0, 36, WYE_GAMEPLAY)]) == [{**osm, "s1": 50.0}, {"s0": 50.0, "s1": 100.0, "kmh": 57.9, "source": WYE_GAMEPLAY}]
    assert way_kmh({"maxspeed": "80 mph"}) == DEFAULT_KMH == 112.7 and way_kmh({"maxspeed": "50 mph"}) == 80.5
    assert way_kmh({"maxspeed": "signals"}) is None and way_kmh({}) is None
    print("red_line_speeds: self-check passed")
