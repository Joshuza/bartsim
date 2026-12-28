"""Richmond's roof and what stands under it: the grid of orange beams, the white ceiling, the dark channels
along the slot of sky, the long shelters and the elevator's room. build_station_richmond.py
calls it and explains the frame (s, l, u) and the materials M.

  [LIDAR]  the roof's ends and height, the slot along its middle (richmond_hall.STRIP), the elevator's room.
  [PHOTO]  Wikimedia Commons, for reference only: "Platform of Richmond BART station 202511 01" (November
           2025, CC BY-SA 4.0), looking toward the buffer stops from the roof's south end. Its lines all meet
           in one point, so the beams run straight along and across the platform and only look like a fan.
           With a 26 mm phone lens the columns come out 10.7 m apart in two rows 6.2 m apart.
           "BART train at Richmond station" and "Under the canopy at Richmond station", April 2018, CC BY-SA 3.0.
  [CABCAM] 449 to 450 s: the red-brown floor, the dark roof edge, the pale room at the roof's north end.
  [ASSUMED] sizes read off the photos by eye, and where the shelters stand.
"""
from __future__ import annotations


COLUMN_FIRST, COLUMN_EVERY = 3.45, 10.7  # [PHOTO] from the roof's end to the first column, and from one to the next
BEAM_W, BEAM_DEEP = 0.26, 0.40  # [PHOTO] the orange beams
PURLIN_W, PURLIN_DEEP = 0.16, 0.20  # [PHOTO] a pale one halfway between two orange beams
CHANNEL_W, CHANNEL_DEEP = 0.30, 0.55  # [PHOTO] the dark channels on both sides of the slot
EDGE_BELOW = 0.35  # how far the dark roof edge hangs below the ceiling
LAMP_LONG = 2.4
TILED_BAYS = 1  # [PHOTO] the tiles end at the second column; dark red slabs from there on
SHELTERS = ((41849.0, 41868.0), (41901.0, 41917.0))  # [ASSUMED] s from and to, on the platform's middle
SHELTER_HALF, SHELTER_HIGH = 0.62, 2.45


def column_s(a: float, b: float) -> list[float]:
    """s of the columns and of the orange beams over them, under the roof from a to b."""
    return [a + COLUMN_FIRST + COLUMN_EVERY * k for k in range(int((b - a - COLUMN_FIRST) / COLUMN_EVERY) + 1)]


def tiles_end(a: float) -> float:
    return a + COLUMN_FIRST + COLUMN_EVERY * TILED_BAYS


def ceiling(st, M, s: tuple[float, float], halves, u: float) -> None:
    """White boards and white ribbed metal in turn, half a bay of each."""
    import station_kit as K
    a, b = s
    at = column_s(a, b)
    cuts = sorted({a, b, *(x for c in at for x in (c, c + COLUMN_EVERY / 2) if a < x < b)})
    for side, (l0, l1) in halves:
        for k, (x0, x1) in enumerate(zip(cuts, cuts[1:])):
            K.sweep(st, f"ceiling_{side}_{k}", [(l0, u), (l1, u)], x0, x1, M.ceiling_rib if k % 2 else M.ceiling, ((l0 + l1) / 2, u - 3.0), tile=(2.0, 2.0))


def beams(st, M, s: tuple[float, float], halves, columns: tuple[float, float], u: float) -> None:
    """The orange grid: across at every column, along over the columns, the slot and the roof's edge."""
    import station_kit as K
    a, b = s
    at = column_s(a, b)
    for (side, (l0, l1)), row in zip(halves, columns):
        outer, inner = (l0, l1) if side == "r" else (l1, l0)
        d = 1 if side == "r" else -1  # from the roof's edge toward the slot
        across = tuple(sorted((outer + d * 0.05, inner - d * 0.05)))  # inside the channel, or their ends show as orange patches on it
        for k, x in enumerate(at):
            K.box(st, f"beam_{side}_{k}", (x - BEAM_W / 2, x + BEAM_W / 2), across, (u - BEAM_DEEP, u), M.beam, drop="z+")
            if x + COLUMN_EVERY / 2 < b - 0.5:
                y = x + COLUMN_EVERY / 2
                K.box(st, f"purlin_{side}_{k}", (y - PURLIN_W / 2, y + PURLIN_W / 2), across, (u - PURLIN_DEEP, u), M.purlin, drop="z+")
        for name, l in (("edge", outer + d * 0.20), ("row", row), ("slot", inner - d * (CHANNEL_W + 0.12))):
            K.long_box(st, f"girder_{side}_{name}", (a + 0.1, b - 0.1), (l - BEAM_W / 2, l + BEAM_W / 2), (u - BEAM_DEEP + 0.02, u), M.beam, (2.0, 1.0), drop="z+")
        K.long_box(st, f"channel_{side}", (a, b), tuple(sorted((inner, inner - d * CHANNEL_W))), (u - CHANNEL_DEEP, u), M.edge_band, (2.0, 1.0), drop="z+")


def lamps(st, M, s: tuple[float, float], halves, columns: tuple[float, float], u: float) -> None:
    """White lamp boxes along the ceiling, one in each field between the beams."""
    import station_kit as K
    a, b = s
    middles = [x + COLUMN_EVERY * f for x in column_s(a, b) for f in (0.25, 0.75) if x + COLUMN_EVERY * f + LAMP_LONG / 2 < b - 0.4]
    for (side, (l0, l1)), row in zip(halves, columns):
        for j, l in enumerate(((l0 + row) / 2, (l1 + row) / 2)):
            for k, x in enumerate(middles):
                ends = (x - LAMP_LONG / 2, x + LAMP_LONG / 2)
                K.box(st, f"lamp_{side}_{j}_{k}", ends, (l - 0.15, l + 0.15), (u - 0.16, u), M.purlin, drop="z+")
                K.box(st, f"lamp_{side}_{j}_{k}_lens", ends, (l - 0.11, l + 0.11), (u - 0.175, u - 0.16), M.lamp, crisp=True, drop="z+")


def shelter(st, M, name: str, s: tuple[float, float], mid: float, floor: float) -> None:
    """[PHOTO] a long glass screen in a dark frame down the platform's middle, with a wooden bench on both sides and tall advert cases."""
    import advert_atlas as A
    import station_kit as K
    a, b = s
    top, n = floor + SHELTER_HIGH, round((b - a) / 3.0)
    pitch = (b - a) / n
    K.long_box(st, f"{name}_top", s, (mid - SHELTER_HALF, mid + SHELTER_HALF), (top, top + 0.10), M.edge_band, (2.0, 1.0))
    K.sweep(st, f"{name}_glass", [(mid, floor + 0.15), (mid, top)], a, b, M.glass, (mid + 1.0, floor + 1.0), crisp=True)
    for k in range(n + 1):
        x = a + pitch * k
        K.box(st, f"{name}_post_{k}", (x - 0.05, x + 0.05), (mid - 0.08, mid + 0.08), (floor, top), M.trim, drop="z- z+")
    for k in range(n):
        x0, x1 = a + pitch * k + 0.1, a + pitch * (k + 1) - 0.1
        if k % 3 == 1:  # an advert case stands in every third field
            K.box(st, f"{name}_case_{k}", (x0 + 0.5, x1 - 0.5), (mid - 0.14, mid + 0.14), (floor + 0.2, floor + 2.2), M.trim, drop="z-")
            for d in (-1, 1):  # one whole poster on each side, read from in front (a tiled box wrapped it)
                left, wide = (x1 - 0.6, -(x1 - x0 - 1.2)) if d > 0 else (x0 + 0.6, x1 - x0 - 1.2)
                K.picture(st, f"{name}_advert_{k}_{d}", (st.x(left), mid + d * 0.15, floor + 2.1), (wide, 0, 0), (0, 0, -1.75), M.advert,
                          uv=A.uv(int(a) + 2 * k + (d > 0), A.RICHMOND))  # a different poster in each
            continue
        for d in (-1, 1):
            K.box(st, f"{name}_seat_{k}_{d}", (x0, x1), tuple(sorted((mid + d * 0.10, mid + d * 0.58))), (floor + 0.39, floor + 0.46), M.bench, (2.0, 1.0))
            K.box(st, f"{name}_leg_{k}_{d}", ((x0 + x1) / 2 - 0.05, (x0 + x1) / 2 + 0.05), tuple(sorted((mid + d * 0.12, mid + d * 0.5))), (floor, floor + 0.39), M.trim, drop="z- z+")


VENT = (1.9, 3.0, 0.55, 1.15)  # [CABCAM red south 2.2 s] the louvred grille low on the side the cab sees: s back from the north end, u
VENT_SIDE = 1  # which long side, -1 for l0 or 1 for l1: the side towards the southbound track; the far side keeps its map case
PANEL = 1.2  # [CABCAM] the concrete panels' width; the upper ones over the sill joint are half as wide
SILL = 1.75  # [CABCAM] the joint under the upper panels and the north end's band of windows


def kiosk_details(st, M, name: str, s: tuple[float, float], l: tuple[float, float], top: float, floor: float) -> None:
    """[CABCAM red south 2.2 s] what the south room shows the cab, where the plain room had a blank dark window: dark joints
    between its concrete panels, a louvred vent low on the side the cab sees, and a band of dark windows across its north end."""
    import station_kit as K
    (a, b), (l0, l1) = s, l
    # whatever lies on the wall has no back face: it would lie in the back of what crosses it, the map case's frame over a joint
    # or a mullion over the band of windows, and flicker
    seam = lambda tag, x, y, u, back: K.box(st, f"{name}_seam_{tag}", x, y, u, M.edge_band, crisp=True, drop=back)  # noqa: E731
    for d, face in ((-1, l0), (1, l1)):
        out, back = tuple(sorted((face, face + d * 0.004))), "y+" if d < 0 else "y-"
        seam(f"sill_{d}", (a, b), out, (floor + SILL - 0.01, floor + SILL + 0.01), back)
        for k in range(1, int((b - a) / PANEL * 2)):
            x = a + k * PANEL / 2
            seam(f"{d}_{k}", (x - 0.008, x + 0.008), out, (floor + (0.15 if k % 2 == 0 else SILL), top), back)
        if d != VENT_SIDE:
            continue
        x0, x1, u0, u1 = b - VENT[1], b - VENT[0], floor + VENT[2], floor + VENT[3]
        K.box(st, f"{name}_vent_{d}", (x0, x1), tuple(sorted((face, face + d * 0.01))), (u0, u1), M.window, crisp=True, drop=back)
        for part, (v0, v1) in (("sill", (u0 - 0.04, u0)), ("head", (u1, u1 + 0.04))):
            K.box(st, f"{name}_vent_{part}_{d}", (x0 - 0.04, x1 + 0.04), tuple(sorted((face, face + d * 0.03))), (v0, v1), M.steel, crisp=True, drop=back)
        for j in range(int((u1 - u0) / 0.075)):  # louvres, the dark back between them
            u = u0 + 0.02 + j * 0.075
            K.box(st, f"{name}_louvre_{d}_{j}", (x0, x1), tuple(sorted((face + d * 0.01, face + d * 0.035))), (u, u + 0.035), M.cabinet, crisp=True)
    K.box(st, f"{name}_band", (b, b + 0.03), (l0 + 0.15, l1 - 0.15), (floor + SILL, top - 0.12), M.window, crisp=True, drop="x-")
    panes = 6
    for k in range(panes + 1):  # 1 cm past the band at the head and the sill, so that their ends do not share a plane
        y = l0 + 0.15 + k * (l1 - l0 - 0.30) / panes
        K.box(st, f"{name}_mullion_{k}", (b, b + 0.05), (y - 0.03, y + 0.03), (floor + SILL - 0.01, top - 0.11), M.steel, crisp=True, drop="x-")
    joints = int((l1 - l0) / PANEL)
    for k in range(1, joints + 1):
        y = l0 + k * (l1 - l0) / (joints + 1)
        seam(f"end_{k}", (b, b + 0.004), (y - 0.008, y + 0.008), (floor + 0.15, floor + SILL), "x-")


def room(st, M, name: str, s: tuple[float, float], l: tuple[float, float], top: float, floor: float, kiosk: bool = False) -> None:
    """[CABCAM] a pale room with a dark roof edge: a window and a map case on each long side, a steel door at its north end.
    kiosk: the south room as the Cab Cam shows it (kiosk_details), its door at the south end [ASSUMED: the film shows neither
    that end nor the far side]."""
    import station_doors as Doors
    import station_kit as K
    (a, b), (l0, l1) = s, l
    mid = (l0 + l1) / 2
    K.box(st, name, s, l, (floor, top), M.room, (3.0, 3.0), drop="z-")
    K.box(st, f"{name}_foot", (a - 0.01, b + 0.01), (l0 - 0.01, l1 + 0.01), (floor, floor + 0.15), M.edge_band, drop="z- z+")
    K.box(st, f"{name}_cap", (a - 0.15, b + 0.15), (l0 - 0.15, l1 + 0.15), (top, top + 0.22), M.edge_band, (2.0, 2.0))
    if kiosk:
        kiosk_details(st, M, name, s, l, top, floor)
    for d, face in ((-1, l0), (1, l1)):
        for part, (x0, x1), (u0, u1), mat in (("window", (a + 1.0, a + 2.8), (1.0, 2.2), M.window), ("map", (b - 3.0, b - 1.4), (0.75, 2.15), M.map)):
            if kiosk and (part == "window" or d == VENT_SIDE):  # the vent is where the plain room has its map case
                continue
            K.box(st, f"{name}_{part}_frame_{d}", (x0 - 0.07, x1 + 0.07), tuple(sorted((face, face + d * 0.04))), (floor + u0 - 0.07, floor + u1 + 0.07), M.steel)
            if part == "window":
                K.box(st, f"{name}_{part}_{d}", (x0, x1), tuple(sorted((face + d * 0.04, face + d * 0.05))), (floor + u0, floor + u1), mat, crisp=True)
                continue
            # the system map, whole and read from in front: picture() faces +l when it runs against s
            corner, across = ((st.x(x1), x1 - x0) if d > 0 else (st.x(x0), x0 - x1))
            K.picture(st, f"{name}_{part}_{d}", (corner, face + d * 0.05, floor + u1), (-across, 0, 0), (0, 0, -(u1 - u0)), mat)
    Doors.door(st, M, f"{name}_door", (a if kiosk else b, mid, floor), -1 if kiosk else 1, M.steel, Doors.PLAIN, across=True, wide=1.0, high=2.13)


def demo() -> None:
    """Plain Python: nine columns fit under the roof."""
    at = column_s(41830.7, 41923.2)
    assert len(at) == 9 and 41923.2 - at[-1] > 2.0, (len(at), at[-1])
    assert tiles_end(41830.7) in at
    print("richmond_canopy self-check passed")


if __name__ == "__main__":
    demo()
