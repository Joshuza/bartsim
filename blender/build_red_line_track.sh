#!/bin/sh
# Build the Red Line's new track (south of Balboa Park and past West Oakland) with
# blender/build_track.py, in pieces of 1 km so the sim streams each one on its own.
# Balboa Park to West Oakland is already in assets/sf/track.glb and track_west_oakland.glb.
#
# Then the other track beside it (assets/sf/centerline_red_other.json from
# pipeline/red_line_open.py), whose pieces are given by the player's arclength beside them and
# turned into its own arclength here (it runs the other way). Its tunnels are left out by its
# rails_elsewhere, so each piece holds only the open track.
#
# Reads assets/sf/centerline_red.json (pipeline/build_red_line.py). Writes
# assets/sf/track_red_*.glb and one assets/sf/models.d/track_red_*.json per piece, then
# rebuilds assets/sf/models.json. Each Blender run reports its peak memory (/usr/bin/time -l).
#
#   sh blender/build_red_line_track.sh            every piece
#   sh blender/build_red_line_track.sh -10000     only the piece that starts at s -10000
#   sh blender/build_red_line_track.sh other20068 only the other track's piece beside s 20068 on
cd "$(dirname "$0")/.." || exit 1
set -o pipefail  # a failed build stops this script: without it only grep's result counted, and grep finds the word Traceback
# Pieces of 1 km (s, metres), SFO to Balboa Park's s 0 and the West Oakland route's end to Richmond.
PIECES="-15648:-15000 $(seq -15000 1000 -1000 | awk '{printf "%d:%d ", $1, $1 + 1000}')20068:21000 $(seq 21000 1000 40000 | awk '{printf "%d:%d ", $1, $1 + 1000}')41000:42282"  # 1 km pieces, so a start loads only what is near
for piece in $PIECES; do
  from=${piece%%:*}
  to=${piece##*:}
  [ -n "$1" ] && [ "$1" != "$from" ] && continue
  echo "track piece s $from to $to"
  /usr/bin/time -l /Applications/Blender.app/Contents/MacOS/Blender --background \
    --python-exit-code 1 --python blender/build_track.py -- --no-render --from "$from" --to "$to" \
    --name "track_red_s$from.glb" --prefix "track_red" --route red assets/sf/centerline_red.json 2>&1 \
    | grep -E "^\[track\] (check|  third|triangles)|Traceback|Error|maximum resident" || exit 1
done
# The other track, by the player's arclength, likewise in 1 km pieces. Downtown Oakland's (22000 to 24000) is
# 2 km: a 1 km cut there leaves a piece whose only open track is too short for build_track.py's checks.
OTHER_PIECES="-15648:-15000 $(seq -15000 1000 -1000 | awk '{printf "%d:%d ", $1, $1 + 1000}')20068:21000 21000:22000 22000:24000 $(seq 24000 1000 31000 | awk '{printf "%d:%d ", $1, $1 + 1000}')32000:32400 32400:33000 $(seq 33000 1000 40000 | awk '{printf "%d:%d ", $1, $1 + 1000}')41000:42034.45"  # 1 km pieces; past Richmond the other track runs on as corridor track 03
for piece in $OTHER_PIECES; do
  from=${piece%%:*}
  to=${piece##*:}
  [ -n "$1" ] && [ "$1" != "other$from" ] && continue
  own=$(uv run --with numpy python3 -c "
import json, numpy as np
p = np.array(json.load(open('assets/sf/centerline_red_other.json'))['points'])
print(*(round(float(np.interp(-x, -p[:, 4], p[:, 0])), 1) for x in ($to, $from)))")
  echo "other track piece s_main $from to $to (its own s $own)"
  /usr/bin/time -l /Applications/Blender.app/Contents/MacOS/Blender --background \
    --python-exit-code 1 --python blender/build_track.py -- --no-render --from "${own% *}" --to "${own#* }" \
    --name "track_red_other_s$from.glb" --prefix "track_red_other" --route red assets/sf/centerline_red_other.json 2>&1 \
    | grep -E "^\[track\] (check|  third|triangles)|Traceback|Error|maximum resident" || exit 1
done
python3 pipeline/build_models_index.py
