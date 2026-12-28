"""Where everything in the saloon of a Fleet of the Future car stands: its cross-section, the seats, the open
spaces, the map screens, the posters and the poles. Numbers only, no Blender objects.

Imported by the other fotf_saloon_*.py files. Frame: x = the car's left, y = toward the rear, z = up, metres.

[PLAN] BART's own floor plan of both cars, "Wheelchair-Bike_configuration_053119.jpg" on
       https://www.bart.gov/about/projects/cars/new-features (read 16 December 2026). Its doors are 250 pixels
       apart, 5.42 m, and the figures below were read off it with that scale. It shows
         at every doorway, on one side of it, a lime pair of seats with its back to the wall, under a map
           screen; seen from inside, that is the right of the doorway [PHOTO] commons_117345939, commons_187944673;
         on the other side of it a blue pair like it, or a bicycle space (outer doors), or a wheelchair space
           (middle door), with a poster on the wall;
         rows across the car between two doors, back to back, each facing the door it is nearest to, with one
           row only where it stands beside a bicycle space; three rows at each plain end, facing the door;
         a three-way pole at the outer doors, none at the middle one, which has straps on two bars instead.
       That makes 52 seats in an E car and 47 in a D car. BART gives an average of 50 for its 775 cars.
DIFFERENCE: our D car's cab reaches 0.8 m further back than on the plan, so two rows (4 seats) are left out there.
"""
from __future__ import annotations

from typing import NamedTuple

from fotf_layout import DOOR_HALF, FLOOR_Z, SHELL, half_width

# The slots of the saloon's material list (fotf_saloon.add_saloon_materials).
SLOTS = ["saloon_lit", "saloon_glow", "saloon_steel", "saloon_signs", "saloon_glow_led"]
LIT, GLOW, STEEL, SIGNS, LED = range(5)

PAIR_FROM_DOOR = 1.42  # the middle of a pair along the wall, from its doorway's middle [PLAN]
PAIR_HALF = 0.50  # half the length of such a pair
SINGLE_FROM_DOOR = 1.14  # the D car's one lime seat behind the cab [PLAN]
BACK_GAP = 0.145  # rows back to back: from the middle between them to the foot of each back
END_ROWS = (2.55, 3.32, 4.09)  # the rows at a plain end, from the last door's middle to the foot of their backs [PLAN]
CAB_ROWS = {1: (2.41,), -1: (1.87, 2.64)}  # behind the cab, on the car's left and right [PLAN]
SPACE_FROM_DOOR = 1.45  # the middle of a wheelchair or bicycle space [PLAN]
LOCKER_DEEP = 0.71  # at a plain end the lime wall stands this far in front of the end door, with lockers behind it [PLAN]
PASSAGE_HALF = 0.55  # half of the way between the lockers; [PLAN] has 0.59


def wall(z: float) -> float:
    """Half width of the lining at height z: 12 mm inside the body shell."""
    return half_width(z) - SHELL - 0.012


# The half cross-section of the saloon, (|x|, z, what the span from this point is), from the
# middle of the ceiling down to the floor. [PHOTO] by eye on commons_90399746 and
# commons_63270219, fitted to the body section of fotf_parts and the published 0.99 m floor.
# Ceiling, from the middle out: the flat panel, a thin line of light in its edge, the dark slotted
# channel above the rail, a grey panel, the wide LED panels, the soffit. [PHOTO] commons_117345939
# Wall foot: a steel kick panel over a grey duct. [PHOTO] commons_149504860
HEATER_X = wall(1.18) - 0.075
CEILING_Z = 3.03
LED_IN, LED_OUT = (0.75, 2.965), (1.08, 2.930)  # the wide LED panels' edges
PROFILE = ([(0.0, CEILING_Z, "ceiling"), (0.46, CEILING_Z, "led"), (0.485, 2.985, "grille"), (0.63, 2.960, "panel"),
            (*LED_IN, "led"), (*LED_OUT, "wall"), (1.24, 2.912, "wall"), (1.30, 2.890, "wall"), (1.33, 2.860, "wall")]
           + [(wall(z), z, "wall") for z in (2.82, 2.6, 2.4, 2.2, 1.95, 1.7, 1.45)]
           + [(wall(1.36), 1.36, "kick"), (wall(1.14), 1.14, "heater"), (HEATER_X, 1.12, "heater"), (HEATER_X, FLOOR_Z, "heater")])
RAIL_X, RAIL_Z = 0.43, 2.88  # [PHOTO] commons_63270219: the overhead rails hang from the ceiling's edge, inside the line of light


class Row(NamedTuple):
    """Two seats across the car beside the wall: the foot of their backs, which way they face (+1: the rear), their side."""
    back: float
    facing: int
    side: int


class Pair(NamedTuple):
    """Seats with their backs to the wall: their middle, their side, how many, and which way the doorway lies."""
    middle: float
    side: int
    colour: str
    seats: int
    to_door: int


class Plan(NamedTuple):
    rows: list[Row]
    pairs: list[Pair]
    wheelchair: list[tuple[float, int]]
    bike: list[tuple[float, int]]
    poles: list[tuple[float, int]]  # the poles from the backs of a row up to the rail: (y, side)

    def seats(self) -> int:
        return 2 * len(self.rows) + sum(p.seats for p in self.pairs)


def screen_end(side: int) -> int:
    """Which way along the car the map screen and the lime seats are from a doorway on this side (+1: the rear).
    The other way there is a poster."""
    return -side


def behind_cab(door: float, side: int) -> tuple[list[Row], list[Pair]]:
    """The seats between the D car's cab and its first door."""
    single = [Pair(door - SINGLE_FROM_DOOR, side, "seat_lime", 1, 1)] if screen_end(side) < 0 else []
    return [Row(door - back, 1, side) for back in CAB_ROWS[side]], single


def at_plain_end(door: float, end: int, side: int) -> tuple[list[Row], list[Pair]]:
    """The seats between the last door and a plain end; end -1: the front."""
    colour = "seat_lime" if screen_end(side) == end else "seat_blue"
    return [Row(door + end * back, -end, side) for back in END_ROWS], [Pair(door + end * PAIR_FROM_DOOR, side, colour, 2, -end)]


def plan(doors: tuple[float, ...], cab: bool) -> Plan:
    """Everything for doors at these centres, front to rear. cab: the front is the D car's cab, not a plain end."""
    out = Plan([], [], [], [], [])
    middle = doors[len(doors) // 2]
    for s in (1, -1):
        for rows, pairs in (behind_cab(doors[0], s) if cab else at_plain_end(doors[0], -1, s), at_plain_end(doors[-1], 1, s)):
            out.rows.extend(rows)
            out.pairs.extend(pairs)
            out.poles.extend((r.back - r.facing * 0.10, s) for r in rows[:-1])  # not the row against the end wall
        for a, b in zip(doors[:-1], doors[1:]):
            between = (a + b) / 2
            out.poles.append((between, s))
            for door, e in ((a, 1), (b, -1)):
                if screen_end(s) == e:
                    out.pairs.append(Pair(door + e * PAIR_FROM_DOOR, s, "seat_lime", 2, -e))
                elif door == middle:
                    out.wheelchair.append((door + e * SPACE_FROM_DOOR, s))
                else:
                    out.bike.append((door + e * SPACE_FROM_DOOR, s))
                    continue  # no row faces a bicycle space
                out.rows.append(Row(between - e * BACK_GAP, -e, s))
    return out


def sign_windows(doors: tuple[float, ...], windows: list) -> list[tuple[float, float]]:
    """The windows with the destination sign: between two doors, the one beside the outer door, on both sides of the car
    [PHOTO] commons_187944673, commons_83071333, commons_194890618, commons_67038466."""
    middle = doors[len(doors) // 2]
    out = []
    for a, b in zip(doors[:-1], doors[1:]):
        pair = [w for w in windows if a < w[0] < b]
        out.append(pair[-1] if a == middle else pair[0])
    return out


if __name__ == "__main__":  # python3 blender/fotf_saloon_plan.py: BART's seat numbers, and what must not touch
    from fotf_layout import DOOR_PITCH_D, DOOR_PITCH_E
    for pitch, has_cab, seats in ((DOOR_PITCH_E, False, 52), (DOOR_PITCH_D, True, 47 - 4)):
        centres = (-pitch, 0.0, pitch)
        car = plan(centres, has_cab)
        assert car.seats() == seats, f"{car.seats()} seats, not {seats}"
        assert len(car.wheelchair) == len(car.bike) == 2
        taken = [(*sorted((r.back - 0.145 * r.facing, r.back + 0.48 * r.facing)), r.side) for r in car.rows]
        taken += [(p.middle - PAIR_HALF * p.seats / 2, p.middle + PAIR_HALF * p.seats / 2, p.side) for p in car.pairs]
        taken += [(c - DOOR_HALF, c + DOOR_HALF, s) for c in centres for s in (1, -1)]
        for side in (1, -1):
            spans = sorted(t[:2] for t in taken if t[2] == side)
            for (_, end), (start, _) in zip(spans, spans[1:]):
                assert start > end - 0.03, f"two things in one place at {end:.2f} m"
    print("saloon plan ok")
