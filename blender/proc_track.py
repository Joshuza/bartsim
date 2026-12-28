"""Procedural texture for the subway trackbed: the direct fixation slab and plinths that
build_track.py lays in the tunnels and stations (its "concrete" material). The drawing
tools are in procedural_textures.py; run `python3 blender/procedural_textures.py track`.

[FILM] what the bore frames show: a dirty grey-brown slab, about as bright as the walkway and
darker than the lining beside it, with black oil and water stains and pale grit. Medians (sRGB) in
data/tunnel_kit/ref/t1278.jpg (Vincent Woo's film, 1278 s): bed between the rails (64, 56, 53) to
(88, 75, 69), walkway top (72, 60, 58), lower wall (105, 94, 100); t1565.jpg bed (58, 53, 59) against
the wall (59, 55, 63). The Cab Cam trackbed at 24th St is (76, 69, 63) (proc_24th_mission.CC).

The slab is not baked: in a tunnel only the headlight and the faint fill light reach it, and the
outside view's fill is 25 times the cab view's (sim/src/config.js LOOK). So it glows a little
(build_track.py SUBWAY_GLOW) to read in the cab view, and its albedo is moderate so the outside
view's fill does not wash it out. Both were fitted through the sim at s 4700 so the bed matches the
walkway beside it in both views, as the film shows (docs/station-modelling.md, "Procedural
surfaces"). Tried live on flat colours (sRGB medians, bed against walkway):

    albedo  glow   cab view           outside view
    0.52    0      (29, 29, 29)       (114, 116, 118)   the old flat slab; walkway (50, 41, 33) and (106, 99, 102)
    0.06    1-3    (58..139, ...)     (79..152, ...)    glow alone: right in one view, wrong in the other
    0.15    0.4    (58, 48, 46)       (89, 77, 73)
    0.30    0.15   (54, 44, 42)       (109, 96, 92)     chosen
    built, 0.28 and 0.15 with the texture: (56, 41, 37) and (114, 90, 83), too red, so 0.25 and a greyer hue

That box sat partly on the dark strip beside the rail. Measured again row by row between the rails
against the walkway at the same rows (outside view), and in scene light (pipeline/grade_model.py
inverse), the built 0.25 and 0.15 read 1.9 times the walkway outside and 1.03 times it in the cab:
the outside view's fill lights the slab by its albedo, while the baked lining beside it has an
albedo of 0.11 (steel) to 0.18 (concrete), its base texture times the section tint. Scaled live
on the built texture (bed over walkway in luminance):

    albedo  glow   cab view   outside view
    0.25    0.15   1.03       1.90
    0.12    0.45   1.18       1.24
    0.10    0.55   1.19       1.15
    0.085   0.66   1.19       1.06    chosen then; the film's bed reads 1.0 to 1.2 times its walkway

The floor is browner and a little darker, 0.070, fitted to the stops of the Cab Cam film (notes at OLD_SUBWAY).
"""
from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import procedural_textures as P  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "tunnel_kit" / "tex" / "track"
ALBEDO = 0.070  # mean linear luminance of the texture, fitted (see the module notes)
# [CABCAM] yYVpPqd66FA, the floor between the rails at the stops: Ashby 361.9 s (135, 130, 103), Downtown
# Berkeley 378.5 s (104, 106, 97), North Berkeley 390.4 s (95, 96, 79), the bore at 370 s (105, 100, 79):
# smooth grey concrete, half as bright again as San Francisco's bed and almost without stains
# A little bluer than the film's boxes, because the headlight takes blue out: in the cab (104, 104, 92) read
# (128, 119, 81), too olive, and (100, 103, 108) read (117, 116, 113), slate blue from outside.
# One drawing for the whole subway. At nine stops of the same film the floor was measured beside the yellow
# platform strip of the same frame (linear light, so the exposure drops out): San Francisco 0.09 to 0.11 of the strip, 12th St
# 0.16, 19th St 0.20, Downtown Berkeley 0.20, North Berkeley 0.18, Ashby 0.33. Everywhere it is brown-grey and greasy, with
# dark seams beside the rails' raised strips and a thin line down the middle; only Berkeley's line is stained ochre. Photos of
# Downtown Berkeley balanced to daylight show it browner still, about a quarter as bright as the white name plates.
PX_M = 256  # the texel density of 24th St's trackbed
TILE_M = 4.0  # the picture lies across the track, its middle on the track's, and repeats every 4 m along it (build_track.py)
RAIL_M, PLINTH_HALF_M = 0.872, 0.35  # build_track.py RAIL_X (5 ft 6 in gauge and half a rail head), PLINTH_W / 2
RUST, GRIME, OCHRE = (82, 66, 54), (62, 56, 49), (122, 103, 74)
LUMA = (0.2126, 0.7152, 0.0722)


@dataclass(frozen=True)
class Look:
    """How one part of the subway's floor looks. line: the colour of the line down the middle and its brightness beside the
    bed's; stains: how strongly oil and water show."""
    seed: int
    colour: tuple[int, int, int]
    albedo: float
    line: tuple[int, int, int]
    line_bright: float
    stains: float


OLD_SUBWAY = Look(155, (72, 67, 61), ALBEDO, GRIME, 0.45, 0.50)  # San Francisco, the tube and Oakland
BERKELEY = Look(944, (107, 103, 94), 0.095, OCHRE, 1.15, 0.40)


def bed(look: Look) -> np.ndarray:
    """Smooth cast concrete under years of dirt. Across the picture lie the line down the middle, brown brake dust and rust
    along both rails, dirt in the corners of the raised strips, and the darker troughs outside them."""
    n = round(TILE_M * PX_M)
    img = P.concrete((TILE_M, TILE_M), PX_M, P.albedo(look.colour, look.albedo), look.seed, patch=0.05, holes=60, grain=0.05)
    x = np.abs((np.arange(n) + 0.5) / PX_M - TILE_M / 2)[None, :]  # metres from the middle of the track
    wander = 0.003 * P.noise(n, n, (0.5 * PX_M, 2 * PX_M), look.seed + 1)  # no line is ruled

    def streaks(step: int, along: float = 0.7, across: float = 0.02) -> np.ndarray:
        """Unit noise drawn out along the track (metres): water and wheels carry the dirt that way."""
        long = P.noise(n, n, (along * PX_M, across * PX_M), look.seed + step)
        short = P.noise(n, n, (along / 4 * PX_M, across / 2 * PX_M), look.seed + step + 20)
        return 0.8 * long + 0.6 * short

    def uneven(step: int, least: float, along: float = 0.7, across: float = 0.02) -> np.ndarray:
        """Between least and 1, in streaks along the track."""
        return least + (1 - least) * np.clip(0.5 + 0.35 * streaks(step, along, across), 0, 1)

    def band(at: float, half: float) -> np.ndarray:
        return np.exp(-(((x + wander - at) / half) ** 2))

    def stain(img: np.ndarray, colour: tuple, bright: float, cover: np.ndarray) -> np.ndarray:
        """bright: beside the bed's own level."""
        return img * (1 - cover[..., None]) + P.albedo(colour, bright * look.albedo) * cover[..., None]

    trough = np.clip((x - RAIL_M - PLINTH_HALF_M) / 0.12, 0, 1)
    img = stain(img, RUST, 0.50, 0.50 * band(RAIL_M, 0.17) * uneven(2, 0.6))
    img = stain(img, GRIME, 0.40, 0.70 * trough * uneven(3, 0.7, across=0.05))
    img = stain(img, GRIME, 0.25, 0.80 * band(RAIL_M - PLINTH_HALF_M - 0.015, 0.018))
    img = stain(img, GRIME, 0.45, 0.25 * band(0.0, 0.12) * uneven(4, 0.4))  # the damp beside the line
    img = stain(img, look.line, 0.8 * look.line_bright, 0.22 * band(0.0, 0.05) * uneven(8, 0.0, 0.4, 0.012))  # and where it ran over
    broken = np.clip(0.7 + 0.7 * P.noise(n, n, (0.12 * PX_M, 0.5 * PX_M), look.seed + 5), 0, 1)  # gaps a hand or two long
    img = stain(img, look.line, look.line_bright, 0.75 * band(0.0, 0.011) * broken)
    # oil and water drawn out into thin faint streaks, and scattered pale grit
    oil = np.clip(streaks(6, 0.9, 0.028) + 0.3, 0, 2.3) / 2.3
    grit = np.clip(P.noise(n, n, (0.004 * PX_M,) * 2, look.seed + 7) - 2.2, 0, 1)
    img = stain(img, GRIME, 0.35, 0.55 * look.stains * oil) * (1 + 0.5 * grit)[..., None]
    middle = img[:, np.abs(x[0]) < RAIL_M - PLINTH_HALF_M]
    return img * look.albedo / float((middle @ LUMA).mean())  # the level was fitted between the rails


# The same floor in the stations that bring their own (station_details.trackbed). Their light is baked, so each wants its own
# level: the mean, in thousandths, that its old floor had when its light was fitted. 54 to 56 San Francisco, 110 Balboa Park,
# 115 19th St, 166 12th St. Glen Park takes 56.
STATION_LEVELS = (54, 56, 110, 115, 166)


def images() -> dict[str, np.ndarray]:
    plain = bed(OLD_SUBWAY)
    mean = float((plain @ LUMA).mean())
    stations = {f"trackbed_station_{n:03d}": plain * n / 1000 / mean for n in STATION_LEVELS}
    return {"trackbed": plain, "trackbed_berkeley": bed(BERKELEY), **stations}
