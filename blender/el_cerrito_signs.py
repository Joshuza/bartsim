"""The name boards of El Cerrito Plaza and El Cerrito del Norte, and what their train boards say. The
boards hung across the platform are in open_signs.py.

[FILM]  Cab Cam southbound at 23.9 s (del Norte) and 41.8 s (Plaza): lit white boards against the beam's track side, half below
        it, with symbols and arrows at the end toward the stairs. The other platform shows the escalator, at Plaza ours does not.
[GUESS] The trains of platform 2, and the same boards at del Norte.
"""
from __future__ import annotations

import lit_boards

BELOW = 0.03  # [FILM] a name board's middle under the beam's lower edge
TRAINS = {-1: ("1", ("Richmond",)), 1: ("2", ("Berryessa, Millbrae",))}  # by the platform's side: its number and the lines of words
NO_ESCALATOR = {("El Cerrito Plaza", -1)}  # [FILM]


def name_board(st, M, name: str, station: str, s: float, face: float, beam: float, sgn: int, stairs: float) -> None:
    """One white board on the beam along a platform. face: l of the beam's track side; beam: its lower edge; sgn: +1 or -1, the l
    direction away from the track; stairs: s of the middle between the stairs."""
    lit_boards.board(st, M, name, station, s, face - sgn * lit_boards.CASE_HALF, beam - BELOW, to=1 if s < stairs else -1, down=True,
                     faces=(-sgn,), escalator=(station, sgn) not in NO_ESCALATOR)
