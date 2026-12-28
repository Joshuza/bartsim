"""What every station builder does the same way: find its platform on the line, and write its finished model."""
from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MOST_TRIANGLES = 300_000


def platform_ends(centerline: Path, name: str) -> tuple[float, float]:
    """Where the station's platform begins and ends along a line."""
    st = next(s for s in json.loads(centerline.read_text())["stations"] if s["name"] == name)
    return st["s_platform_start"], st["s_platform_end"]


def write_station(chunks: list, key: str, name: str, span: tuple[float, float], log: Callable, *, open_air: bool, most_mb: float) -> dict:
    """Write a Red Line station's model and its entry in the game's list, from span[0] to span[1] along the line.
    An open air station's pieces are not named station_*, so they get no reflections of their own."""
    import station_details as D
    import station_kit as K
    import station_open as O
    if open_air:
        for c in chunks:
            c.name = c.name.replace("station_", "platforms_", 1)
    live = ROOT / "assets" / "sf" / "stations" / f"{key}.glb"
    glb = O.model_path(live)
    glb.parent.mkdir(parents=True, exist_ok=True)
    res = K.export_glb(chunks, glb, D.JPEG_QUALITY)
    if glb != live:  # a trial build stays out of the game's model list
        log(f"trial build in {glb}: {json.dumps(res)}")
        return res
    entry = {"url": f"sf/stations/{key}.glb", "kind": "above_ground" if open_air else "station", "route": "red", "name": name,
             "s0": round(span[0], 2), "s1": round(span[1], 2)}
    (ROOT / "assets" / "sf" / "models.d" / f"station_{key}.json").write_text(json.dumps(entry, indent=1) + "\n")
    assert res["triangles"] < MOST_TRIANGLES and res["mb"] < most_mb, res
    log(f"wrote {glb}: {json.dumps(res)}")
    return res
