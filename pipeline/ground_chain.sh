#!/bin/sh
# The near ground's data steps, all of them and in their order. Each step reads what the one before wrote, and the
# early ones make their files anew, so a step run alone undoes the later ones: without bed_hold.py, for one,
# the concrete bed beside I-280 at Daly City goes missing.
#
#   sh pipeline/ground_chain.sh            from the repo root
# It starts from the near tiles red_line_ground.py and san_bruno_ground.py made; drawn_bed_ground.py lowers them in place under
# the ties and beds the installed models draw, and runs again without moving anything more.
#
# When every step has passed it touches data/red_line/ground/chain.done. blender/build_red_ground.py refuses a near tile whose
# _mouth.npz or _streets.npz is newer than that, so a tile changed outside this script cannot be built.
# After it: pipeline/car_ground.py, which puts the road cars on the new ground in half a minute (road_traffic.py does
# so too, where the lanes or the parked cars change), then blender/build_red_ground.py and blender/build_open_air.py for the tiles that changed.
set -e
cd "$(dirname "$0")/.."
P=tools/lidar/.venv/bin/python
DONE=data/red_line/ground/chain.done
rm -f "$DONE"
for step in drawn_bed_ground deck_ground under_track_streets street_surfaces mouth_ground wall_ground deck_end_slopes bed_hold port_mouth_ground freight_cut underpass_ground street_markings verge_growth track_ground; do
  echo "== $(date +%T) $step"
  "$P" "pipeline/$step.py"
done
touch "$DONE"
echo "== $(date +%T) ground chain done"
