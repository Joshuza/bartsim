"""The coloured tile on the island's walls at 24th St Mission and 16th St Mission: what is where, tile by tile.

Every wall has a design of its own. They were read off the cab film with station_film.Film.mosaic, which lays the passing
wall out flat: [FILM] frames 33940 to 34514 (24th St) and 36865 to 37439 (16th St). People hid a few tiles; those are
filled in from what stands beside them [GUESS]. [CABCAM] the 2025 stop frames at 24th St show the same tiles sharply on the
two walls beside the stops, and give the colours.

The tile is 6 x 12 in, upright, with straight joints: ten courses from the walls' red foot to the ceiling. At 24th St a
yellow line runs along the walls and steps up and down, of the same tile laid flat, so half a course high. At 16th St bands
of colour stand on white, their edges stepping a tile to one side or back from course to course.

One picture a station holds all the walls (SHELVES, three rows of them); place() lays a wall's part of it on a mesh.
The drawing is in proc_24th_mission.paint_walls. Self-check, no Blender needed: python3 blender/mission_wall_art.py
"""
from __future__ import annotations

import numpy as np

COL, HALF = 0.1524, 0.1486  # metres: a tile's width, and half a course: the film's joints are 0.297 m apart
HALVES = 22  # half courses from the foot to over the ceiling
SHELVES = (("esc", "exit_s", "lift"), ("exit_n", "stair_a", "stair_b"), ("wall_0", "wall_1", "wall_2", "end", "lift_front"))
# tiles from the wall's south end to its north end; "end" is the face toward an arriving train (END_FACES)
WIDE = {"wall_0": 61, "wall_1": 58, "exit_s": 73, "esc": 86, "stair_a": 63, "stair_b": 63, "lift": 28, "exit_n": 65, "wall_2": 56, "end": 8, "lift_front": 16}
SHEET = (max(sum(WIDE[t] for t in row) for row in SHELVES), len(SHELVES) * HALVES)  # the picture, in tiles and half courses
SHEET_M = (SHEET[0] * COL, SHEET[1] * HALF)

# 24th St: (colour, first and last tile, from and to in half courses from the foot), later ones over earlier ones.
# L the yellow line, G gold, O brown, D slate, C cream
BLOCKS_24TH = {
    "wall_0": "L 0 6 12 13|L 8 19 12 13|L 17 19 8 13|L 17 21 8 9|L 22 27 8 9|G 35 40 6 12|O 38 48 6 13|O 41 47 4 6|O 44 47 2 4|O 46 47 0 2|"
              "G 48 50 9 13|L 30 50 8 9",
    "wall_1": "G 3 12 12 14|G 3 5 6 12|O 3 5 4 9|O 3 11 4 6|O 7 11 2 4|O 7 8 0 2|L 3 12 14 15|L 13 17 8 14|O 13 16 6 8|O 13 14 0 6|O 15 16 0 6|"
              "G 21 24 11 12|G 21 25 9 11|G 21 25 6 8|G 21 23 4 6|G 27 29 9 10|G 27 29 6 8|L 20 25 8 9|L 26 49 8 9|L 46 49 9 11|L 49 58 10 11",
    "exit_s": "G 7 11 16 18|G 9 11 10 14|L 3 6 14 15|L 7 15 14 15|L 12 15 8 14|G 12 15 4 8|O 16 19 9 15|D 19 21 13 15|O 18 21 9 13|O 21 37 12 20|"
              "G 21 26 15 17|O 25 36 11 12|O 15 19 4 8|O 26 31 8 10|O 24 27 4 8|G 23 25 2 4|D 33 35 8 10|G 35 36 8 10|G 38 46 11 15|D 40 41 11 13|"
              "D 39 41 8 10|D 41 42 6 8|G 46 52 12 15|G 44 45 15 18|G 47 49 15 18|O 46 52 6 12|O 47 52 4 6|D 45 47 4 6|D 47 50 2 4|O 50 52 2 4|"
              "L 42 46 6 14|O 54 61 6 11|O 55 58 2 6|O 56 57 0 2|O 60 61 0 6|L 12 22 8 9|L 23 36 10 11|L 22 26 8 10|L 39 46 10 11|L 42 52 6 7|L 54 66 6 7",
    "esc": "G 0 2 9 11|G 0 1 0 8|G 7 19 9 20|C 8 10 13 16|C 13 15 14 16|C 16 18 14 16|O 10 16 9 11|G 5 9 4 8|G 13 17 4 6|D 13 16 6 8|L 17 19 6 16|"
           "G 22 25 14 18|G 26 35 9 13|O 26 30 10 11|D 27 30 11 13|C 27 33 6 10|G 33 35 6 10|G 35 38 11 13|G 37 41 4 8|L 21 22 7 11|L 0 5 8 9|L 13 19 8 9|"
           "L 21 33 14 15|L 33 39 10 11|L 36 42 8 9",
    "stair_a": "G 1 4 11 14|O 2 5 11 12|G 0 8 6 10|O 5 9 8 10|D 7 9 6 8|G 1 4 4 6|O 5 8 2 6|L 5 9 11 15|L 8 9 0 12|G 12 15 13 15|G 14 18 6 10|"
               "D 12 14 6 8|G 11 21 4 6|G 19 20 2 4|G 18 20 13 18|D 17 18 8 11|L 18 21 5 12|O 23 28 0 6|G 28 31 7 9|G 28 30 2 6|O 31 32 2 6|"
               "L 0 9 10 11|L 5 9 12 13|L 12 21 12 13|L 27 35 6 7",
    "stair_b": "L 0 7 9 19|C 0 1 11 15|C 2 3 13 15|G 6 12 9 13|G 12 16 9 11|O 3 7 6 8|D 6 9 6 8|O 6 9 0 6|O 13 15 2 4|G 14 17 2 8|G 21 24 2 6|O 22 23 2 6|G 26 27 2 6|L 3 17 8 9",
    "lift": "D 0 4 12 14|G 4 7 12 14|G 0 3 10 12|D 3 6 10 12|L 6 10 10 16|G 10 16 11 15|G 10 20 11 13|G 15 16 15 18|L 0 10 17 18|O 12 22 8 10|D 22 25 8 10|"
            "O 17 19 4 8|O 22 24 6 8|D 24 26 6 8|O 21 22 4 6|L 6 25 10 11",
    "exit_n": "G 2 6 12 14|G 4 6 10 12|G 8 10 10 14|G 9 11 8 13|G 9 12 15 18|G 13 14 15 18|L 13 14 13 15|L 12 14 6 12|L 14 15 4 6|G 15 19 9 13|D 19 21 11 15|"
              "G 17 21 6 11|O 15 17 6 8|G 16 19 4 6|L 21 24 11 14|G 21 23 10 12|G 24 38 11 20|O 26 32 8 10|O 24 27 6 8|O 24 26 4 6|G 24 25 2 4|L 24 26 8 11|"
              "D 34 36 8 10|L 36 37 8 10|L 38 39 8 12|G 36 48 12 15|D 41 43 11 13|D 41 43 8 10|D 43 44 6 8|D 46 48 4 6|G 48 49 2 6|G 46 50 15 18|"
              "G 51 52 4 11|G 53 54 4 11|L 44 48 6 14|L 3 6 14 15|L 8 11 14 15|L 15 21 8 9|L 24 32 10 11|L 41 44 10 11|L 50 55 6 7|L 56 58 6 7",
    "wall_2": "G 25 26 4 8|G 27 28 6 11|O 32 33 11 13|O 31 34 9 11|G 30 34 4 8|G 35 36 4 8|G 36 37 6 13|O 40 42 4 13|O 41 52 11 14|O 47 52 6 13|O 43 51 4 6|"
              "O 42 44 2 4|O 46 51 2 4|O 48 50 0 2|G 54 56 9 13|L 0 1 12 13|L 3 5 12 13|L 8 17 12 13|L 16 19 8 13|L 16 28 8 9|L 30 52 8 9|L 54 56 8 9",
    "end": "O 2 4 0 2|L 2 4 2 13|L 6 8 8 11",  # [CABCAM] f0330 beside the north stop, then the one beside the south stop
    "lift_front": "C 0 16 0 22",  # not used: at 24th St the bands go round the corner
}

# 16th St: a course a line from the foot up, "colour to-tile" from the south. W white, O olive, L lime, S sky, B blue, T slate
BANDS_16TH = {
    "wall_0": ("S2 W14 T16 O21 W42 L45 O46 B49 S51 O53", "S2 W14 T16 O21 W43 L45 O46 B49 S52 O54", "S4 W14 T15 O21 W44 L46 O47 B49 S53 O55", "B2 S4 W15 O20 W43 L45 O47 B50 S54",
               "S4 W14 L16 O20 W45 L47 S48 B51 S53 O55", "B2 S4 W16 O21 W47 L49 S50 B53 S54", "W1 S3 W16 O18 W46 L48 S53", "L1 S3 W16 O19", "L2 S3 B5 W18 O21"),
    "wall_1": ("W2 B5 T8 O12 W39 O41 W47 S48 T52 O58", "L1 B3 S5 T8 O12 W39 O40 W47 S48 T52 O58", "L1 B3 S7 T9 O15 W39 O40 W47 S48 T52 O58", "W3 B5 S9 O16 W39 O40 W47 S48 T53 O58",
               "W4 B7 S9 O13 W38 O39 W45 S47 T52 O58", "W4 B7 S12 O14 W47 S48 T51 O58", "W4 B7 S12 L16 W47 S48 T52 L58", "W7 S13 O16 W47 T52", "W7 B10 S13 O16 W47 T52 L58"),
    "exit_s": ("W4 S7 O9 W14 O16 L18 B19 W22 T27 B29 O35 W47 O53 B57", "W4 S6 O8 W13 S15 O17 L18 B20 W23 T27 B29 O35 W47 O52 B56", "W3 S6 O9 W13 S15 O17 L19 B21 W22 T27 S30 O35 W46 S48 O53 B58",
               "W4 S7 O9 W15 S16 O19 B21 W24 T29 B30 O35 W47 O53 B57", "W5 S7 O10 W15 S18 O20 B21 L24 T29 S30 O35 W46 S47 L53 S54 B56 L59", "W5 S7 O9 W16 S18 O19 S21 L25 T30 S31 O37 W47 S48 L52 S54 B56 S57",
               "W4 S7 O9 W17 S18 L22 W23 L25 T30 S31 O38 W47 S48 W49 L54 S57", "W5 S7 O8 W17 S18 L23 W25 T29 O37 W47 S48 L52 S57 L59", "W6 S7 W18 S21 O26 T32 O36 W48 L53 S54 B56 S58"),
    "esc": ("W6 S7 O12 L14 B16 W17 O21 W24 O28 W33 S36 T38 O42", "W5 S7 O12 L14 B16 W17 O21 W25 O28 W33 B36 T38 O42", "W5 S7 O13 L15 B17 O21 W26 O29 W33 B37 T38 O42", "W6 S7 O15 B17 L22 W25 O28 W32 T36 O41",
            "W6 S7 O15 B18 L21 W24 O27 W33 T37 O40", "W7 S9 L15 W17 S18 L21 W26 O28 W34 T38 O42", "W7 S10 L15 W17 S18 L21 W25 O28 W34 T38 O43", "W9 S11 L18 S19 W27 O29 W35 T40", "W9 S11 L19 S20 L26 O29 W35 T40"),
    "stair_a": ("W5 O8 B12 S15 W24 B28 S29 O35", "W5 O8 B10 S15 W26 B28 S30 O35", "W5 O8 B10 S15 W28 S30 O35", "W3 S6 O9 S13 B15 W29 S30 O35", "W4 S6 L7 S10 B12 S15 W29 S30 O34", "W4 S7 L10 S15 W29 S30 O34",
                "W5 S7 L11 S15 W24 L25 T30", "W6 S7 W10 S15", "W6 B8 L12 B16"),
    "stair_b": ("W1 O5 B10 S12 W21 S22 O25 B27 O30", "W1 O5 B11 W21 S22 O26 T29", "W1 O5 B10 W21 S23 O26 L28", "W1 L5 B10 W22 S24 O26 T27 L28", "W1 L5 B10 S12", "W2 L7 S13", "W2 L7 S13", "W3 L8 S12", "W3 L8"),
    "lift": ("W7 B10 T12 O17 W19 B22", "W7 B11 S12 O17 W19 B22", "W6 B11 O17 W18 B21 S22 O25", "W6 B9 S10 O17 T19 S21 O25", "W7 B9 S12 O17 T21 O25", "W6 S11 O17 T19", "W6 S11 O16 T20", "W7 S10 O17 T19 O20", "W6 S11 O16 T19"),
    "exit_n": ("S2 O5 W6 B12 W24 O33 W41 O43 S45 T49 O52 L55 O65", "W1 O4 W6 B12 W24 O33 W40 O44 S45 T49 O52 L55 O65", "S1 O4 W6 B11 L13 W24 O33 W43 O45 S46 T49 O52 L56 O65", "S2 O5 W7 B10 L13 W26 O33 W42 O44 S47 T50 O52 L55 O65",
               "S2 O5 W7 B10 L13 W26 O35 W42 O44 S47 T49 L55 O65", "S2 O4 W7 B11 L15 W27 O35 W42 O45 S48 T50 L56 O65", "S1 O5 W7 S10 B13 L16 W27 O35 W43 O45 S47 T51 L55 O65", "S1 O4 W8 S10 B12 L16 W27 O38 W42 O45 S47 T50 L55 O65",
               "S3 O7 W9 B13 L18 W29 O37 W44 O47 S48 T51 O65"),
    "wall_2": ("S3 W17 T18 O22 W40 L42 O44 B47 S51 O53", "S3 W17 T18 O22 W41 L42 O44 B49 S51 O53", "S3 W16 T17 O23 W42 L44 O46 B49 S51 T52 O55", "S3 W17 T18 O22 W42 O47 B50 S51 T53 O55", "S3 W16 T17 O22 W43 O47 B51 S53 L55",
               "S4 W18 O23 W46 L48 B52 S54 O55", "S2 W17 O22 W44 L47 S52", "T3 W17 O22 W44 L47 B51", "T3 W19 O22"),
    # [CABCAM] f0354: the end beside the north stop, from the other track's side to ours
    "end": ("B2 S6", "L1 B5 S6", "L1 B6", "L2 B6", "W1 L3 B6", "W1 L3 B6", "W1 L3 B6", "W2 L3 B6", "W2 L3 B6"),
    # [PHOTO, December 2020] the elevator's door side: cream, a column of olive beside the steel frame and olive over the doors
    "lift_front": ("W2 O13 W16",),
}


def grid(design, wide: int) -> np.ndarray:
    """One wall's colours, a letter for every tile and half course, the first row at the foot."""
    if isinstance(design, str):
        out = np.full((HALVES, wide), "C")
        for part in design.split("|"):
            letter, *at = part.split()
            a, b, low, high = map(int, at)
            out[low:high, a:b] = letter
        return out
    out = np.full((HALVES, wide), "W")
    for course in range(HALVES // 2):
        at = 0
        for band in design[min(course, len(design) - 1)].split():  # the courses behind the ceiling's beams follow the last seen
            out[2 * course:2 * course + 2, at:int(band[1:])], at = band[0], int(band[1:])
    return out


def corner(tag: str) -> tuple[int, int]:
    """Where a wall's part of the picture starts: tiles from the left, half courses from the bottom."""
    row = next(k for k, tags in enumerate(SHELVES) if tag in tags)
    tags = SHELVES[row]
    return sum(WIDE[t] for t in tags[:tags.index(tag)]), row * HALVES


def sheet(designs: dict) -> np.ndarray:
    """The whole picture's letters, the first row at the bottom."""
    out = np.full((SHEET[1], SHEET[0]), "C" if isinstance(designs["wall_0"], str) else "W")
    for tag, wide in WIDE.items():
        x, y = corner(tag)
        out[y:y + HALVES, x:x + wide] = grid(designs[tag], wide)
    return out


def at(tag: str, along: float, up: float) -> tuple[float, float]:
    """Where in the picture (0 to 1) a point of a wall is: along from its south end, up from the top of its foot, in metres. A mesh must keep to
    its wall's part, which is what the self-check looks at: a corner moved here would stretch the tiles beside it."""
    x, y = corner(tag)
    return (x + along / COL) / SHEET[0], (y + up / HALF) / SHEET[1]


def place(obj, tag: str, x0: float, l0: float, foot_u: float, south_face: str | None = None, north_face: tuple[str, float] | None = None):
    """Lay a wall's design on a mesh that is still modelled straight (x along the track, y across, z up). x0: its south end,
    l0: its side toward our track. The faces across the platform take the tiles round the corner, or the "end" design."""
    mesh = obj.data
    uv = mesh.uv_layers["UVMap"].data
    for f in mesh.polygons:
        across = abs(f.normal.x) > max(abs(f.normal.y), abs(f.normal.z))
        for i in f.loop_indices:
            x, y, z = mesh.vertices[mesh.loops[i].vertex_index].co
            along, name = x - x0, tag
            if across and south_face and f.normal.x < 0:
                name, along = south_face, y - l0
            elif across and north_face and f.normal.x > 0:
                name, along = north_face[0], north_face[1] + y - l0
            elif across:
                along += (y - l0) * (1 if f.normal.x < 0 else -1)
            uv[i].uv = at(name, along, z - foot_u)
    return obj


if __name__ == "__main__":
    import mission_climbs as MC
    for name, designs, letters in (("24th St", BLOCKS_24TH, "CLGOD"), ("16th St", BANDS_16TH, "WOLSBT")):
        assert set(designs) == set(WIDE), name
        s = sheet(designs)
        assert set(s.ravel()) == set(letters), (name, set(s.ravel()))
        for tag, d in designs.items():
            edges = [int(p.split()[2]) for p in d.split("|")] if isinstance(d, str) else [int(b[1:]) for line in d for b in line.split()]
            assert max(edges) <= WIDE[tag], (name, tag, max(edges), WIDE[tag])
            if not isinstance(d, str):
                assert all(np.all(np.diff([int(b[1:]) for b in line.split()]) > 0) for line in d), (name, tag)
    for b in MC.BLOCKS:
        assert WIDE[b.tag] * COL > b.s1 - b.s0, (b.tag, "the picture is shorter than the wall")
        u0, u1 = at(b.tag, 0.0, 0.1), at(b.tag, b.s1 - b.s0, 3.1)
        assert 0 <= u0[0] < u1[0] <= 1 and 0 <= u0[1] < u1[1] <= 1, b.tag
    print("mission_wall_art: self-check passed;", SHEET, "tiles and half courses,", tuple(round(v, 2) for v in SHEET_M), "m")
