"""Measure the cab-view stills from scripts/lighting-sweep.mjs.

For each still: the mean brightness of the view through the windshield and of the whole frame,
and the share of pixels that are clipped (all three channels at 250 or more, so blown out to
white). Prints a table sorted by s and flags stills with more than CLIPPED_FLAG of the
windshield clipped, the places to look at first for over-bright lighting.

    python3 scripts/lighting-stats.py ../data/sim_screens/lighting/red_north [more dirs]

Reads <dir>/log.json and the PNG stills it lists; writes <dir>/stats.json.
"""
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

# The windshield in a 960 x 540 cab-view still, as a box (left, top, right, bottom): the part of
# the frame that shows the line ahead, measured on the stills (the cab's walls and console are
# outside it).
WINDSHIELD = (322, 0, 607, 440)
STILL = (960, 540)
CLIP_LEVEL = 250
CLIPPED_FLAG = 0.02


def measure(path: Path) -> dict:
    still = Image.open(path)
    if still.size != STILL:  # the box below would lie on the cab's walls
        sys.exit(f"{path} is {still.size[0]} x {still.size[1]}, not {STILL[0]} x {STILL[1]}")
    rgb = np.asarray(still.convert("RGB"), np.float32)
    luma = rgb @ np.array([0.2126, 0.7152, 0.0722], np.float32)
    clipped = (rgb >= CLIP_LEVEL).all(axis=2)
    x0, y0, x1, y1 = WINDSHIELD
    return {
        "mean": round(float(luma.mean()) / 255, 3),
        "windshield_mean": round(float(luma[y0:y1, x0:x1].mean()) / 255, 3),
        "clipped": round(float(clipped.mean()), 4),
        "windshield_clipped": round(float(clipped[y0:y1, x0:x1].mean()), 4),
    }


def main(dirs: list[str]) -> None:
    for d in map(Path, dirs):
        log = json.loads((d / "log.json").read_text())
        rows = [{"s": shot["s"], "file": shot["file"], **measure(d / shot["file"])} for shot in log["shots"]]
        (d / "stats.json").write_text(json.dumps(rows, indent=1))
        print(f"{log['line']} {log['direction']}: {len(rows)} stills, page errors: {len(log['errors'])}")
        for r in rows:
            flag = "  CLIPPED" if r["windshield_clipped"] > CLIPPED_FLAG else ""
            print(f"  s {r['s']:>7}  windshield {r['windshield_mean']:.3f}  clipped {r['windshield_clipped']:.3f}  frame {r['mean']:.3f}{flag}")


if __name__ == "__main__":
    if not sys.argv[1:] or sys.argv[1].startswith("-"):
        sys.exit("usage: python3 scripts/lighting-stats.py FOLDER [FOLDER ...]   (folders written by lighting-sweep.mjs)")
    main(sys.argv[1:])
