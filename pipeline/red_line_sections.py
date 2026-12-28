"""Add what we know of the Red Line's own tunnels to assets/sf/sections.json, the list the sound, the outside
view and the light read. Past West Oakland the film it is made from ends, and the sim falls back on the
centerline's plain "tunnel" and "at_grade". Run after pipeline/align_film.py, which writes the file anew:
  python3 pipeline/red_line_sections.py
Running it twice changes nothing.
"""
import json
from pathlib import Path

SECTIONS = Path(__file__).resolve().parent.parent / "assets" / "sf" / "sections.json"
STRETCH = "oakland"
# Metres along assets/sf/centerline_red.json, the ones of blender/oakland_wye.py. Between the two boxes the tunnel is round, which the sim takes for granted.
ROWS = [
    {"type": "box", "s0": 21437.5, "s1": 21723.0, "walkway_side": "left", "other_track": "separate bore",
     "notes": "Oakland's south mouth to the rings: flat walls and roof in the 2025 Cab Cam rides, wider where the track to Lake Merritt leaves (s 21661 to 21705)."},
    {"type": "box", "s0": 22004.0, "s1": 22069.1, "walkway_side": "left", "other_track": "separate bore",
     "notes": "The rings to 12th Street: flat walls and roof, wider where the track from Lake Merritt joins (s 22010 to 22048)."},
    # The Berkeley subway (blender/build_red_tunnels.py BERKELEY_BOXES): a box from the Adeline portal to Downtown
    # Berkeley and from about s 30690 to the Westbrae portal; between them the round bore, which the sim takes for granted.
    {"type": "box", "s0": 27474.0, "s1": 29838.2, "walkway_side": "left", "other_track": "separate bore",
     "notes": "Adeline portal to Downtown Berkeley: flat walls and roof in both 2025 Cab Cam rides, one box per track."},
    {"type": "box", "s0": 30690.0, "s1": 32401.0, "walkway_side": "left", "other_track": "separate bore",
     "notes": "North of Downtown Berkeley to the Westbrae portal: flat walls and roof in both rides, one box per track."},
    # The MacArthur box starts where 19th Street's model ends and stops at the mouth (blender/build_red_tunnels.py
    # LEVEL_BOXES). The cut ends under the edge of the street above it, measured in the USGS 3DEP lidar. The 55 m under
    # that street (s 23470 to 23525) stay open air, as every short bridge over the line does.
    {"type": "box", "s0": 22928.2, "s1": 23417.3, "walkway_side": "left", "other_track": "separate bore",
     "notes": "19th Street to the mouth by MacArthur: flat walls and roof in both 2025 Cab Cam rides, one box per track, the other track's one level lower by 19th Street."},
    {"type": "open_cut", "s0": 23417.3, "s1": 23470.0, "walkway_side": "left", "other_track": "left",
     "notes": "Straight concrete walls with a ledge on each side, open to the sky; a wall toward the next track up to about s 23450."},
]


def main() -> None:
    data = json.loads(SECTIONS.read_text())
    kept = [r for r in data["sections"] if r.get("stretch") != STRETCH]
    assert all(r["s1"] <= ROWS[0]["s0"] for r in kept), "the film's own sections reach into Oakland now"
    SECTIONS.write_text(json.dumps({**data, "sections": kept + [{**r, "stretch": STRETCH} for r in ROWS]}, indent=1))
    print(f"{len(ROWS)} sections past the film's end, {len(kept)} from the film")


if __name__ == "__main__":
    main()
