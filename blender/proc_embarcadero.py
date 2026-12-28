"""Procedural surfaces for this station: the Market Street recipe (proc_market_street.py) at the sizes of
build_station_embarcadero.py. Run `python3 blender/procedural_textures.py embarcadero`."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_station_embarcadero as B  # noqa: E402
import proc_market_street as MARKET  # noqa: E402

OUT = B.DATA / "tex_proc"


def images() -> dict[str, np.ndarray]:
    return MARKET.images("embarcadero", B)
