#!/bin/sh
# Lay the other lines' tracks beside the Red Line in the open: one build_track.py run per
# centerline that pipeline/red_corridor_tracks.py wrote to data/red_line/corridor/. Each is
# registered by the Red Line's arclength beside it (its points carry s_main), so the sim streams it
# near there. Each Blender run reports its peak memory.
#
#   python3 pipeline/red_corridor_tracks.py && sh blender/build_corridor_tracks.sh
cd "$(dirname "$0")/.." || exit 1
set -o pipefail  # a failed build stops this script: without it only grep's result counted, and grep finds the word Traceback
rm -f assets/sf/models.d/track_red_corridor_*.json assets/sf/track_red_corridor_*.glb
for f in data/red_line/corridor/track_*.json; do
  n=$(basename "$f" .json | sed 's/track_//')
  len=$(python3 -c "import json; print(json.load(open('$f'))['points'][-1][0])")
  echo "corridor track $n ($len m)"
  /usr/bin/time -l /Applications/Blender.app/Contents/MacOS/Blender --background \
    --python-exit-code 1 --python blender/build_track.py -- --no-render --from 0 --to "$len" \
    --name "track_red_corridor_$n.glb" --prefix "track_red_c$n" --route red "$f" 2>&1 \
    | grep -E "^\[track\] (check|  third|triangles)|Traceback|Error|maximum resident" || exit 1
done
python3 pipeline/build_models_index.py
