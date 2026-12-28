"""The cut walls' concrete with its joints and run-off stains: three panels side by side, each stained a little
differently so the repeat is three panels long, laid from the wall's top down (blender/build_open_air_walls.py maps it
so). Writes data/open_air/tex/wall_panel.jpg, and wall_panel_pale.jpg for the pale walls north of Colma.

Joint spacing: Caltrans Bridge Design Specifications, California Amendments (May 2022), Article 11.6.1.6, conventional
retaining walls: weakened plane joints at intervals not exceeding 24.0 ft, expansion joints not exceeding 96.0 ft
(https://dot.ca.gov/-/media/dot-media/programs/engineering/documents/caamendments/202205-section11-abutmentspiersandwalls-a11y.pdf).
BART's own Facilities Standards give no spacing we could find, so the cut walls take the Caltrans figure: a panel of 24 ft.
The picture's left and right edges fall on joints, so the joint lines stay the only seams.
  tools/lidar/.venv/bin/python pipeline/open_air_wall_panel.py"""
import sys
from pathlib import Path

import numpy as np

R = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(R / "blender"))
import procedural_textures as pt  # noqa: E402

PANEL_M, PANELS, DOWN_M = 24 * 0.3048, 3, 14.0  # Caltrans BDS 11.6.1.6 panel; three across; 14 m down from the top
WIDE_PX, HIGH_PX = 2048, 1024
WALL = (121, 121, 118)  # pipeline/open_air_walls.py, the same concrete
# The walls from Colma's north end to Balboa Park are far paler than the grey ones beside Colma station: in the Tunnel Vision film's
# overcast frames at s -4480, -4080, -3910 and -3510 they are 0.82 as bright as the sky, where WALL came to 0.42 in the game's
# cloudy weather. About 0.45 of the light back, as pale or painted concrete gives. ASSUMED: by eye and measure, no survey.
PALE = (179, 177, 172)
PALE_EVEN = 0.5  # its clouds and the grime under its coping at half strength: the film's walls are nearly even
GROOVE_M, GROOVE_DARK = 0.04, 0.5  # ASSUMED: the groove at the weakened plane, in shadow, drawn a little wider than its 3/4 in to read from the cab
TOP_BAND_M, TOP_DARK = 0.6, 0.3  # ASSUMED: grime washed off the coping, darkest just under it
RUN_M, RUN_DARK, NEAR_JOINT_M, RUN_W_PX = 1.2, 0.5, 0.35, 10  # ASSUMED: drips from the top, 0.4 to 2 m long, heaviest beside the joint, about 11 cm wide
PANEL_STAIN = (0.65, 1.0, 1.35)  # ASSUMED: how stained each of the three panels is, so neighbours differ
OUT = R / "data" / "open_air" / "tex" / "wall_panel.jpg"


def panel(colour: tuple[int, int, int] = WALL, uneven: float = 1.0) -> np.ndarray:
    px_m = WIDE_PX / (PANELS * PANEL_M)  # 93 per metre, drawn square and squeezed down the wall to HIGH_PX at the end
    base = pt.concrete((PANELS * PANEL_M, DOWN_M), px_m, pt.linear(colour), seed=1358, streaks=0.05)
    base = base.mean((0, 1)) + uneven * (base - base.mean((0, 1)))
    h, w = base.shape[:2]
    y, x = np.mgrid[0:h, 0:w] / px_m  # metres down from the top, metres along from the first joint
    joint = np.abs((x + PANEL_M / 2) % PANEL_M - PANEL_M / 2)  # metres to the nearest joint
    which = np.minimum((x[0] / PANEL_M).astype(int), PANELS - 1)
    rng = np.random.default_rng(1359)
    along = np.convolve(rng.random(w), np.ones(RUN_W_PX) / RUN_W_PX, "same")  # each column its own drip
    along = (along - along.min()) / np.ptp(along)
    strength = np.clip((along - 0.5) / 0.3, 0, 1) * (0.4 + 0.6 * np.exp(-joint[0] / NEAR_JOINT_M))
    length = RUN_M * (0.3 + 1.4 * np.convolve(rng.random(w), np.ones(9) / 9, "same"))
    stain = np.array(PANEL_STAIN)[which]
    runs = stain * strength * np.clip(1 - y / length, 0, 1) ** 1.5
    shade = 1 - uneven * stain * TOP_DARK * np.exp(-y / TOP_BAND_M) - uneven * RUN_DARK * runs
    shade = np.where(joint < GROOVE_M / 2, 1 - GROOVE_DARK, np.where(joint < GROOVE_M, shade * 1.06, shade))
    return base * np.clip(shade, 0.2, 1)[..., None]


if __name__ == "__main__":
    from PIL import Image
    for colour, uneven, out in ((WALL, 1.0, OUT), (PALE, PALE_EVEN, OUT.with_name("wall_panel_pale.jpg"))):
        pt.save(panel(colour, uneven), out)
        Image.open(out).resize((WIDE_PX, HIGH_PX), Image.LANCZOS).save(out, quality=90)  # the UVs stretch it back down the wall
        print(out, Image.open(out).size, f"{PANELS} panels of {PANEL_M:.2f} m")
