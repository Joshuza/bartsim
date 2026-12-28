"""The switch machine beside the points where a side track joins a Red track in the open.

pipeline/red_corridor_tracks.py lists each switch of a corridor track as {"machine_own_s"}: where along the track's
own s the machine stands. build_track.py sets it on the side away from the track's own third rail (+1 left as the
track's s runs), since that rail's cover reaches 1.69 m from the centre.
build_track.py places these boxes there, in its own frame: x along the track, y across, z up from the top of rail.

Sizes are those of blender/oakland_wye.py switch_machine ([GUESS] there too): a case 1.4 m long, 0.5 m wide,
standing 0.32 m on the ballast, a lid, and two rods across to both rails between the ties. In the open it stands
on the ballast's shoulder, so its foot reaches down to the wye's -0.44 m, below the shoulder's slope.
"""

# along; metres from the track's centre to its near and far side. At the machine the side track lies a few cm off the
# Red track, whose collector shoes ride 1.45 to 1.55 m out at 0.15 m over the rail (contact rail 26 in from the gauge line,
# its top 6 in up): the case starts 1.85 m out, its lid 0.15 m up. South of MacArthur track_13 lies 4.1 m off with its
# cover reaching 2.40 m toward the main, so the far side stays at 2.35 m.
CASE_L, CASE_IN, CASE_OUT = 1.4, 1.85, 2.35
CASE_FOOT, CASE_HIGH, LID_T, LID_IN = -0.44, 0.32, 0.04, 0.03
ROD_HALF_W, ROD_AT, ROD_FAR = 0.02, 0.3, 0.84  # rods: half thickness, along from the middle, reach past the far rail
ROD_T, ROD_TOP = 0.04, 0.010


def machine_boxes(side: float, y, ballast_top: float, rail_seat: float) -> list[tuple[str, list[tuple[float, ...]], str]]:
    """(name, boxes (x0, x1, y0, y1, z0, z1), material) of one switch machine; y maps metres left to the object's y."""
    near, far = sorted((side * CASE_IN, side * CASE_OUT), key=abs)
    top = ballast_top + CASE_HIGH
    half = CASE_L / 2
    case = [(-half, half, y(near), y(far), CASE_FOOT, top)]
    lid = [(-half + LID_IN, half - LID_IN, y(near + side * LID_IN), y(far - side * LID_IN), top, top + LID_T)]
    # across to the rails' feet, their tops ROD_TOP over the ties': the side track lies 2 cm under the Red track it
    # joins (SINK_M in pipeline/red_corridor_tracks.py), so the tops stay 1 cm from both tracks' ties and clear of both
    # beds, where a nearer plane would flicker
    rods = [(x - ROD_HALF_W, x + ROD_HALF_W, y(near), y(-side * ROD_FAR), rail_seat + ROD_TOP - ROD_T, rail_seat + ROD_TOP)
            for x in (-ROD_AT, ROD_AT)]
    return [("machine_case", case, "fastener"), ("machine_lid", lid, "fiberglass"), ("machine_rods", rods, "steel_rust")]


if __name__ == "__main__":  # self check in plain Python: the case stands clear of the rails and the ties
    for s in (1.0, -1.0):
        boxes = machine_boxes(s, lambda v: v, -0.195, -0.165)
        (_, (case,), _), (_, (lid,), _), (_, rods, _) = boxes
        assert min(abs(case[2]), abs(case[3])) >= 1.41 + 0.2, "the case reaches the ties"
        assert case[4] < -0.195 < case[5] and lid[4] == case[5], "case and lid heights"
        assert all(abs(r[5] - (-0.165)) >= 0.0099 and abs(r[5] - 0.02 - (-0.165)) >= 0.0099 for r in rods), "rods within 1 cm of a tie top"
    print("track_switch ok")
