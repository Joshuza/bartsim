"""What sets one part of the line's streets apart from another. Each district is a file of its own,
blender/district_<name>.py, and may hold any of these; what it leaves out stays as house_fronts.py has it:

  PAINTS                    {kind: ((share, (r, g, b)), ...)}: the district's own paints by kind of building
  YARDS = True              small things only the lidar knows are shipping containers here, not sheds
  kind(row, ring, height)   the kind of a building house_fronts.kind_of would get wrong, or None to leave it
  extras(b)                 adds parts in the round to one building near the track, after its walls; b is a Building
                            (below). Called only for near buildings within 330 m whose kind is not "box".

  tools/lidar/.venv/bin/python blender/house_districts.py     runs the check
"""
from __future__ import annotations

import importlib
from dataclasses import dataclass
from pathlib import Path

import numpy as np

# (stretch, from s, to s, name): the first that fits. red_south counts down from Daly City to the airport.
WHERE = (("west_oakland", -1e9, 1e9, "west_oakland"), ("glen_park", -1e9, 1e9, "daly_city"), ("red_south", -4000.0, 1e9, "daly_city"),
         ("red_south", -1e9, -4000.0, "peninsula"), ("red_millbrae", -1e9, 1e9, "peninsula"),
         ("red_north", -1e9, 23000.0, "west_oakland"), ("red_north", 23000.0, 28500.0, "mlk_way"), ("red_north", 28500.0, 1e9, "berkeley"))


@dataclass
class Building:
    """One near building as a district sees it. Heights are metres above sea level; the outline runs
    counter-clockwise, so the outside of the wall from ring[k] to ring[k + 1] is on its right."""
    out: object          # house_fronts.Quads: out.add(corners, uv, rgb)
    row: dict            # the plan's entry: id, type (OpenStreetMap's building tag), storeys, front, d_track, ...
    ring: np.ndarray
    base: float          # the floor of the ground storey
    eave: float          # the top of the walls
    top: float           # the top of the roof
    flat: bool           # a flat roof with a parapet
    kind: str            # house_fronts.kind_of
    finish: str          # stucco, siding, ribs or block
    paint: tuple
    seed: int            # the same on every build
    site: object         # house_fronts.Site: level(p, q) (house_details.FAR to CLOSE), d_track, around (house_places.Around), i
    since: int = 0       # its own faces start here: out.co[since:]

    def walls(self, least: float = 2.2):  # noqa: ANN201
        """(number, start, end, level) of every wall this long that the track can see close up."""
        for k, (p, q) in enumerate(zip(self.ring, np.roll(self.ring, -1, axis=0))):
            if np.hypot(*(q - p)) >= least and self.site.around.hidden(self.site.i, p, q) < self.eave - 1.0:
                yield k, p, q, self.site.level(p, q)

    def street(self) -> int | None:
        """The number of the wall on the street, where the plan knows it."""
        return self.row.get("front")


def district(stretch: str, s0: float):  # noqa: ANN201
    """The district's module, or None where it has no file."""
    name = next((n for st, a, b, n in WHERE if st == stretch and a <= s0 < b), None)
    if name is None or not (Path(__file__).resolve().parent / f"district_{name}.py").exists():
        return None
    return importlib.import_module(f"district_{name}")


def check() -> None:
    assert [w[3] for w in WHERE if w[0] == "red_south" and w[1] <= -14500 < w[2]] == ["peninsula"]
    for name in {w[3] for w in WHERE}:
        if (Path(__file__).resolve().parent / f"district_{name}.py").exists():
            module = importlib.import_module(f"district_{name}")
            assert any(hasattr(module, part) for part in ("PAINTS", "kind", "extras")), f"district_{name}.py holds none of the parts"
    print("house_districts: ok")


if __name__ == "__main__":
    check()
