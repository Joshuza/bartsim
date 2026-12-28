"""The published vertical profile of the Transbay Tube, and the places along it, as data for
pipeline/build_centerline.py (--route west-oakland). Open data has no rail elevations under the
bay, so these come from engineering publications. No network access; nothing to run on its own
except the self-check:  python3 pipeline/transbay_profile.py

Sources
  [NTSB]   National Transportation Safety Board, Railroad Accident Report RAR-79-05 (the 1979
           Transbay Tube fire), Appendix B "Transbay Tube door and damper locations": BART
           mileposts of the Oakland portal (2.67), the Oakland ventilation structure (3.34) and
           the San Francisco ventilation structure (6.99). Public domain.
           https://www.ntsb.gov/investigations/AccidentReports/Reports/RAR7905.pdf
  [ROGERS] J. D. Rogers and R. B. Peck, "Engineering Geology of the BART System", figure 3
           (lower), the tube's general profile as designed in 1965 (horizontal 1 in = 1000 ft,
           vertical 1 in = 50 ft, datum mean sea level). Points read off the scan to about 3 ft.
           The text: grades limited to 3 percent, top of rail at -85 ft at the San Francisco
           ventilation structure, the tube up to 135 ft below the water.
           http://sonic.net/~mly/www.geolith.com/bart/figure3.html
  [EA]     BART Seismic Retrofit Environmental Assessment (2005): the aerial transition structure
           carries the tracks 22 ft above ground from the Oakland portal.
           https://www.bart.gov/sites/default/files/docs/BART_EQS_EA.pdf
"""
FT = 0.3048
MILE = 1609.344

# [NTSB] mileposts (miles, increasing toward San Francisco).
MP_PORTAL, MP_OAKLAND_VENT, MP_SF_VENT = 2.67, 3.34, 6.99

# [ROGERS] (feet east of the San Francisco ventilation structure on the drawing, top of rail in
# feet above the drawing's mean sea level). The drawing puts the two ventilation structures
# 19,950 ft apart and the mileposts 19,270 ft, so distances are scaled onto the mileposts.
DRAWING_VENT_TO_VENT_FT = 19950.0
TOP_OF_RAIL_FT = [
    (0.0, -86.0),       # SF ventilation structure (text: -85 ft); -1.28 % eastbound
    (1950.0, -111.0),   # grade changes to -0.3 %
    (7850.0, -128.0),   # deepest point, the bottom of the tube about -135 ft
    (10550.0, -75.0),   # crest after +2.0 %, over the Yerba Buena bedrock rise
    (12350.0, -93.0),   # sag after -1.0 %
    (17450.0, -78.0),   # end of +0.3 %, start of +3.0 %
    (19150.0, -27.0),   # top of the 3 % ramp
    (19950.0, -24.0),   # Oakland ventilation structure
]
# The drawing's datum is the mean sea level of its day, the 1929 datum (NGVD 29). In San Francisco
# NAVD 88 heights are about 0.8 m higher than NGVD 29 heights for the same point (NOAA VERTCON),
# ASSUMED the same across the bay. The centerline is in NAVD 88 metres.
NGVD29_TO_NAVD88_M = 0.8

AERIAL_RAIL_ABOVE_GROUND_M = 22 * FT  # [EA] the aerial transition structure; ASSUMED for the whole West Oakland aerial
MAX_GRADE = 0.04  # ASSUMED BART main-line limit where the published profile and the frozen SF stretch disagree ([ROGERS]: 3 % in the tube)


def s_of_milepost(mp: float, s_portal: float) -> float:
    """Arclength of a milepost, measured from the Oakland portal (mileposts grow westward, s eastward)."""
    return s_portal - (mp - MP_PORTAL) * MILE


def tube_points(s_portal: float) -> list[tuple[float, float, str]]:
    """(s, top of rail NAVD 88 m, source) for the immersed tube, given the portal's arclength."""
    s_sf, s_oak = s_of_milepost(MP_SF_VENT, s_portal), s_of_milepost(MP_OAKLAND_VENT, s_portal)
    scale = (s_oak - s_sf) / (DRAWING_VENT_TO_VENT_FT * FT)
    return [(s_sf + x * FT * scale, z * FT + NGVD29_TO_NAVD88_M, f"Rogers fig. 3, {x:.0f} ft from the SF ventilation structure")
            for x, z in TOP_OF_RAIL_FT]


def places(s_portal: float) -> dict[str, float]:
    return {"sf_ventilation_structure": s_of_milepost(MP_SF_VENT, s_portal),
            "oakland_ventilation_structure": s_of_milepost(MP_OAKLAND_VENT, s_portal), "oakland_portal": s_portal}


if __name__ == "__main__":
    pts = tube_points(17757.2)
    grades = [(b[1] - a[1]) / (b[0] - a[0]) for a, b in zip(pts, pts[1:])]
    assert abs(pts[-1][0] - pts[0][0] - 3.65 * MILE) < 1, "vents are 3.65 mi apart on the mileposts"
    # Rogers: 3 percent at most; fitting the drawing onto the mileposts shortens it by 3.4 percent, and points are read to about 3 ft
    assert max(abs(g) for g in grades) <= 0.03 * 1.04, f"the grades stay within Rogers' 3 percent: {grades}"
    assert min(p[1] for p in pts) > -135 * FT, "nowhere below the tube's published deepest bottom"
    print("tube profile:", [(round(s), round(u, 1)) for s, u, _ in pts], "grades %:", [round(100 * g, 2) for g in grades])
