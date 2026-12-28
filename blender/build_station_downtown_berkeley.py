"""Downtown Berkeley station, the island in its underground box as seen from the cab, built and baked
in Blender.

What it makes: the box from 20 m before to 20 m past the platform (STATION_BOX_M, where the tunnels
take over); its walls of brick set back over a concrete sill, between broad cast ribs that curve up
into the faceted vault over each track, with a lamp over each brick panel and the name plates on the
ribs; the island with its polished tan terrazzo, the sloped cream coffers with every other row lit, the brick wall
across its south end, the elevator shaft, the piers with their benches and the round drum, all of brick
(downtown_berkeley_fittings.py), the boards; the rounded openings in its ceiling with
the stairs and the escalator up to the concourse (downtown_berkeley_climbs.py); and the headwalls round the two tunnel mouths. Baked with
Cycles lamps as 12th Street (build_station_red_oakland.py) and exported as
assets/sf/stations/red_downtown_berkeley.glb in chunks station_downtown_berkeley_sNNNNN_sNNNNN,
registered in assets/sf/models.d/station_red_downtown_berkeley.json (kind station, route red).

How to run it, through the heavy slot like every Blender job:
  python3 blender/procedural_textures.py downtown_berkeley
  /usr/bin/time -l /Applications/Blender.app/Contents/MacOS/Blender --background \\
      --python blender/build_station_downtown_berkeley.py [-- --no-bake]
  python3 blender/build_station_downtown_berkeley.py        # self-check, plain Python

Station frame: s along assets/sf/centerline_red.json, l metres left of the Richmond-bound track, u
metres above its top of rail.

Facts, and where they come from:
  [WIKI]    Wikipedia, "Downtown Berkeley station": underground under Shattuck Avenue; one island
            platform between two tracks, a mezzanine over it.
  [OSM]     OpenStreetMap (data/osm/north_east_bart.json, the cached box of build_red_line.py): the
            platform 1 and 2 ways (654069771, 654069772) from s 29858 to 30071. They put the tracks
            7.5 m apart, too close for the island the photos show (a stair with a walkway each side);
            the other track stays where centerline_red_other.json lays it (red_line_stations.py's
            8.5 m island, ASSUMED).
  [CABCAM]  BART's 2025 Cab Cam, Red Line from Millbrae to Richmond (yYVpPqd66FA), 374.5 to 377.5 s
            (data/stations/red_survey/downtown_berkeley). The stopped frame at 376.8 s, read with the
            platform edge and the camera 2.75 m over the rail: rib faces 2.4 m right of the track and
            2.0 m long every 4.8 m, the sill 0.45 m and the brick's top 3.9 m over the rail with the
            brick 0.8 m further back, a pale vault of flat panels with fine joints, conduits along it,
            two-line name plates on the ribs, the stair's foot 6.5 m ahead on the left rising back
            toward the cab, square brick piers with a concrete bench on their long sides.
  [PHOTO]   Commons, Category:Downtown Berkeley station: "Downtown Berkeley BART station platform
            January 2026 1.jpg", "Platforms of Downtown Berkeley Station (July 2026).jpg" (the cream
            coffers, every other one lit along one side; the stair's brick sides and bronze rails),
            "BART Yellow Line train at Downtown Berkeley, January 2026" (a rib from the side: upright
            to about 3 m, then a quarter curve out to the vault; posters on the brick),
            "Richmond-bound train at Downtown Berkeley station, November 2025.jpg" (the stair in the
            island's middle under a green Exit board, small black "BERKELEY" boards over each edge),
            "Elevator on platform at Downtown Berkeley station, December 2020.jpg" (the brick shaft),
            "Bench at Downtown Berkeley station, December 2020.jpg" (slab benches on brick piers).
  [VISIT]   17 photos taken on a visit, not published: see downtown_berkeley_fittings.py. They
            set the floor's, the brick's and the concrete's colours, the south end, the piers, the coffers and the signs.
  [FIT]     data/stations/signs_1215/solve_all.py: the visit's photos IMG_4238, 4239, 4241 and 4242 and the Cab Cam frame in one
            calculation.
  [SRC]     station_open.py: BART's 1.66 m edge and 1.07 m platform; tunnel_common.py: the tunnel box
            (BOX_LEFT, BOX_RIGHT, BOX_TOP) the headwalls open onto.
  [ASSUMED] not visible in the frames or photos; chosen to look right.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import downtown_berkeley_climbs as W  # noqa: E402
import downtown_berkeley_fittings as Fit  # noqa: E402
import downtown_berkeley_signs as Signs  # noqa: E402
import way_boards as Way  # noqa: E402
from station_spacing import spaced  # noqa: E402
from station_files import platform_ends, write_station  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
CENTERLINE = ROOT / "assets" / "sf" / "centerline_red.json"
OTHER_LINE = ROOT / "assets" / "sf" / "centerline_red_other.json"
NAME, KEY, GLB_NAME = "Downtown Berkeley", "downtown_berkeley", "red_downtown_berkeley"
TEX = ROOT / "data" / "stations" / KEY / "tex_proc"

EDGE, PLAT = 1.66, 1.07  # [SRC]
BOX_M = 20.0  # [SRC] tunnel_common.STATION_BOX_M
BOX_LEFT, BOX_RIGHT, BOX_TOP = 2.75, -2.25, 4.45  # [SRC] tunnel_common: the tunnel box round a track
DECK = -0.45  # the trackbed, just under the track model's slab (-0.42)
# The track wall's sizes come from one fit of four of the visit's photos and the Cab Cam frame at 376.5 s, whose rails give
# the scale. The raw fit is good to about 5 percent; where a round number of feet lay inside that, it was taken.
WALL_OUT = 2.0  # [FIT] the ribs' upright faces and the sill's lip, from each track's middle
BRICK_OUT = 2.52  # [FIT] the brick behind them
SILL_LIP, SILL_U, BRICK_TOP = 0.65, 0.85, 3.50  # [FIT] the sill slopes up from its lip to the brick; the brick's top with its lamp
VAULT = ((1.57, 4.08), (0.85, 4.50), (-0.3, 4.56))  # [CABCAM] the vault's folds between the brick's top and the island's ceiling, metres out from the track's middle and over the rail: flat over the train, and under the concourse's floor
VAULT_TOP = VAULT[-1][1]
RIB_EVERY, RIB_W = 5.40, 2.13  # [FIT] the ribs' spacing and the length of each along the track; the brick between is 3.27 m
FIRST_RIB = 4.15  # [FIT] from the platform's end to the first rib with a name plate, the same on both walls; every second one has a plate
RIB_BEND_U, RIB_REACH = 2.90, 1.45  # [CABCAM] where the rib starts to curve, and how near the track it meets the vault
PLATE_TOP = 2.65  # [FIT] the name plates' upper edge over the rail
CEILING = W.CEILING  # the coffered ceiling over the island
COFFER_M = (1.2, 1.6)  # [PHOTO] each coffer along and across, every other row along the track lit
COFFER_DEEP = 0.28  # [CABCAM] shallow enough that the lit rows show from the cab, [ASSUMED]
FLOOR_M = 2.4  # [VISIT] four floor squares to a texture, their joints 1.2 m apart
LAMP_EVERY = 4.8  # bake lamps along the platform, one for every two lit coffer rows
WHITE_U = CEILING - 0.40  # [FIT] the middle of the lit station boards
PLATFORM_U = CEILING - 0.48  # [FIT] the middle of the platform boards
LED_U = PLAT + 2.45  # the middle of the LED boards: 2.2 m of headroom under them
POSTERS = 6  # drawings side by side in posters.jpg (proc_downtown_berkeley.py)
WHITE = (1.0, 0.96, 0.90)  # fluorescent, as build_station_red_oakland.py
COFFER_W, WALL_W = 170.0, 30.0  # [ASSUMED] as 12th Street's troffer lamps, scaled to the spacing; [VISIT] the strips over the brick are weak


def plat() -> tuple[float, float]:
    return platform_ends(CENTERLINE, NAME)


def gap() -> tuple[float, float]:
    p0, p1 = plat()
    return p0 - BOX_M, p1 + BOX_M


def southbound_l() -> float:
    import station_open as O
    p0, p1 = plat()
    return O.other_track_l(CENTERLINE, OTHER_LINE, (p0 + p1) / 2)


def layout() -> SimpleNamespace:
    sb = southbound_l()
    right, left = EDGE, sb - EDGE
    return SimpleNamespace(sb=sb, right=right, left=left, mid=(right + left) / 2, wall_r=-BRICK_OUT, wall_l=sb + BRICK_OUT)


def elevator_s() -> tuple[float, float]:
    return W.ELEVATOR  # [PLAN] toward the north end, [PHOTO] a brick shaft with its door along the platform


def vault(track: float, sgn: int, edge: float) -> list[tuple[float, float]]:
    """The (l, u) folds of the ceiling over the track at `track`, from the brick's top to the island's
    ceiling at `edge`. sgn: +1 where the wall is on the track's low-l side."""
    return [(track - sgn * BRICK_OUT, BRICK_TOP + 0.05), *[(track - sgn * d, u) for d, u in VAULT], (edge, CEILING)]


def mouth_corners(track: float, sgn: int, edge: float, hole: tuple[float, float]) -> list[list[tuple[float, float]]]:
    """(l, u) outlines of the parts of a tunnel opening that lie outside the station's own section: above the vault toward
    the wall and toward the island, and under the sill."""
    line = sorted([*vault(track, sgn, edge), (edge + sgn * 5.0, CEILING)])
    crossings = [a[0] + (b[0] - a[0]) * (BOX_TOP - a[1]) / (b[1] - a[1]) for a, b in zip(line, line[1:]) if (a[1] - BOX_TOP) * (b[1] - BOX_TOP) < 0]
    out = []
    for start, side in zip(crossings, sorted(hole), strict=True):
        along = sorted([p for p in line if min(start, side) < p[0] < max(start, side)], reverse=side < start)
        out.append([(start, BOX_TOP), *along, (side, float(np.interp(side, *zip(*line)))), (side, BOX_TOP)])
    lip, wall = track - sgn * WALL_OUT, hole[0] if sgn > 0 else hole[1]
    behind = float(np.interp(abs(wall - track), (WALL_OUT, BRICK_OUT), (SILL_LIP, SILL_U)))
    return [*out, [(lip, DECK), (lip, SILL_LIP), (wall, behind), (wall, DECK)]]


def rib_outline(track: float, sgn: int) -> list[tuple[float, float]]:
    """A rib seen along the track: upright from the trackbed, a quarter curve out to the vault, and back
    along the vault to the brick."""
    out = [(WALL_OUT, DECK)]
    top = float(np.interp(RIB_REACH, [d for d, _ in VAULT[1::-1]], [u for _, u in VAULT[1::-1]]))
    for k in range(13):
        t = math.pi / 2 * k / 12
        out.append((RIB_REACH + (WALL_OUT - RIB_REACH) * math.cos(t), RIB_BEND_U + (top - RIB_BEND_U) * math.sin(t)))
    out += [VAULT[0], (BRICK_OUT, BRICK_TOP + 0.05), (BRICK_OUT, DECK)]
    return [(track - sgn * d, u) for d, u in out]


def openings() -> list[tuple[float, float]]:
    """The brick panels between the ribs, as (s0, s1)."""
    south = [s for s, _ in ribs()]
    return [(s + RIB_W, n) for s, n in zip(south, south[1:])]


def ribs() -> list[tuple[float, bool]]:
    """(south edge, whether it carries a name plate) of every rib, the same on both walls."""
    a, b = gap()
    first = plat()[0] + FIRST_RIB
    count = range(math.ceil((a - first) / RIB_EVERY), math.floor((b - RIB_W - first) / RIB_EVERY) + 1)
    return [(first + RIB_EVERY * k, k >= 0 and k % 2 == 0) for k in count]


def log(*a: object) -> None:
    print("[downtown_berkeley]", *a, flush=True)


# ================================================================ Blender

def materials():
    import station_kit as K
    m = K.material
    return SimpleNamespace(
        floor=m("db_floor", (1, 1, 1), 0.06, tex=TEX / "floor.jpg", ior=1.6),  # [PHOTO] polished terrazzo: the lamps mirror in long streaks
        coping=m("db_coping", (1, 1, 1), 0.6, tex=TEX / "coping.jpg"),
        yellow=m("db_tactile", (1, 1, 1), 0.7, tex=TEX / "tactile.jpg"),
        door=m("db_door_tile", (1, 1, 1), 0.6, tex=TEX / "door_tile.jpg"),
        edge=m("db_edge", (1, 1, 1), 0.85, tex=TEX / "edge.jpg"),
        fascia=m("db_concrete", (1, 1, 1), 0.9, tex=TEX / "concrete.jpg"),
        parapet=m("db_parapet", (1, 1, 1), 0.9, tex=TEX / "concrete.jpg"),
        brick=m("db_brick", (1, 1, 1), 0.85, tex=TEX / "brick.jpg"),
        vault=m("db_vault", (1, 1, 1), 0.85, tex=TEX / "vault.jpg"),
        cast=m("db_cast", (1, 1, 1), 0.85, tex=TEX / "cast.jpg"),
        coffer=m("db_coffer", (0.74, 0.78, 0.86), 0.8),  # [PHOTO] cream painted coffers
        coffer_lit=m("db_coffer_lit", (1, 1, 1), 0.8, tex=TEX / "coffer_lit.jpg", emit=0.9),  # [VISIT]
        tray=m("db_tray", (0.30, 0.24, 0.155), 0.8),  # [VISIT] the lamps that are out
        louvre=m("db_louvre", (0.055, 0.052, 0.05), 0.6),  # [VISIT] the dark steel louvres at the piers' heads
        plinth=m("db_plinth", (1, 1, 1), 0.8, tex=TEX / "plinth.jpg"),  # [VISIT] tan stone
        arch=m("db_arch", (1, 1, 1), 0.85, tex=TEX / "arch.jpg"),  # [VISIT] the concourse's mottled grey arches
        panel=m("db_panel", (0.72, 0.72, 0.70), 0.5),  # [VISIT] its white wall panels
        band=m("db_band", (1, 1, 1), 0.85, tex=TEX / "band.jpg"),  # [VISIT] the tan concrete round the openings
        pipe=m("db_pipe", (0.10, 0.085, 0.07), 0.7),  # [VISIT] dirty pipe along the vault
        patch=m("db_patch", (0.42, 0.125, 0.06), 0.6),  # [VISIT] orange paint on doors and on the south wall
        red=m("db_red", (0.45, 0.02, 0.015), 0.5),  # [VISIT] alarms and the call box
        white=m("db_white", (0.65, 0.65, 0.62), 0.5),
        cream=m("db_cream", (0.75, 0.58, 0.28), 0.6, emit=0.25),  # [VISIT] the underside of the LED boards
        boards=m("db_boards", (1, 1, 1), 0.4, tex=TEX / "signs.jpg", emit=0.9),  # [VISIT] lit from inside
        prints=m("db_prints", (1, 1, 1), 0.6, tex=TEX / "signs.jpg"),  # [VISIT] the same drawings, lit by the station
        slats=m("db_slats", (1, 1, 1), 0.7, tex=TEX / "slats.jpg"),  # [PHOTO] the concourse's ceiling
        hall=m("db_hall", (0.62, 0.57, 0.45), 0.8),  # [PHOTO] its cream ribs and walls
        ads=m("db_posters", (1, 1, 1), 0.3, tex=TEX / "posters.jpg", emit=0.35),  # [DRAWN]
        bronze=m("db_bronze", (0.17, 0.13, 0.09), 0.45),  # [VISIT] brown painted rails
        ceiling=m("db_ceiling", (1, 1, 1), 0.8, tex=TEX / "ceiling.jpg"),
        bed=m("db_bed", (0.05, 0.045, 0.04), 0.95),
        glass=m("db_glass", (0.55, 0.65, 0.70), 0.08, alpha=0.3, double=True),
        mullion=m("db_mullion", (0.03, 0.03, 0.035), 0.5),
        lamp=m("db_lamp", (1.0, 0.97, 0.90), 0.5, emit=1.4),  # more blooms into a white haze far down the hall
        plate=m("db_plate", (0.72, 0.73, 0.72), 0.5),  # [CABCAM] painted, lit only by the station
        ink=m("db_ink", (0.07, 0.075, 0.08), 0.5),
        plate_ink=m("db_plate_ink", (0.055, 0.053, 0.055), 0.5),  # [VISIT]
        sign_dark=m("db_sign_dark", (0.02, 0.02, 0.025), 0.5),
        ink_light=m("db_ink_light", (0.90, 0.92, 0.90), 0.5, emit=1.0),
        way_green_paint=(0.0, 0.12, 0.065),  # [PHOTO] the green Exit boards as before; way_boards' usual green came out 17/208/85 here
        way_glow=1 / 0.9,  # their old light: way_boards lights the green at 0.9 times this
        led=m("db_led", (1.0, 0.08, 0.03), 0.5, emit=2.0),
        trim=m("db_trim", (0.03, 0.03, 0.03), 0.5),
        steel=m("db_steel", (0.55, 0.56, 0.57), 0.35, 0.8),
        handrail=m("db_handrail", (0.55, 0.56, 0.57), 0.3, 0.9),
        stair=m("db_stair", (1, 1, 1), 0.7, tex=TEX / "plinth.jpg"),  # [VISIT] tan stone
        edge_plate=m("db_edge_plate", (0.15, 0.15, 0.155), 0.45),  # [VISIT] IMG_4241 and 4250: grey metal
        dark=m("db_dark", (0.02, 0.02, 0.02), 0.95),
        bench=m("db_bench", (1, 1, 1), 0.75, tex=TEX / "bench.jpg"),  # [VISIT] grey-brown concrete
    )


def face_outward(solid) -> None:
    """Turn a closed solid's faces outward. K.prism can give the northbound ribs inside out,
    and the cab then looks through them at their unlit insides."""
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(solid.data)
    if bm.calc_volume(signed=True) < 0:
        bmesh.ops.reverse_faces(bm, faces=bm.faces)
        bm.to_mesh(solid.data)
    assert bm.calc_volume(signed=True) > 0, solid.name
    bm.free()


def box_shell(st, M, L) -> None:
    """Bed, the brick walls with their ribs, the vault over each track, and the headwalls."""
    import station_kit as K
    a, b = gap()
    K.sweep(st, "bed", [(L.wall_l, DECK), (L.wall_r, DECK)], a, b, M.bed, (5.0, 3.0), tile=(3.0, 3.0))
    for side, track, edge, sgn in (("r", 0.0, L.right - 0.3, 1), ("l", L.sb, L.left + 0.3, -1)):
        brick, face, look = track - sgn * BRICK_OUT, track - sgn * WALL_OUT, (track + sgn * 1.0, 2.0)
        K.sweep(st, f"sill_{side}", [(face, DECK), (face, SILL_LIP), (brick, SILL_U)], a, b, M.cast, (track, 3.0), tile=(3.0, 3.0))
        K.sweep(st, f"wall_{side}", [(brick, SILL_U), (brick, BRICK_TOP)], a, b, M.brick, look, tile=Fit.BRICK_TILE)
        K.sweep(st, f"wall_top_{side}", [(brick + sgn * 0.015, BRICK_TOP - 0.02), (brick + sgn * 0.015, BRICK_TOP + 0.08)], a, b, M.pipe, look, crisp=True)  # shuts the slit up to the vault
        K.sweep(st, f"vault_{side}", vault(track, sgn, edge), a, b, M.vault, (track, 1.0), tile=(RIB_EVERY / 3, RIB_EVERY / 3))
        rib = K.prism(st, f"rib_{side}", rib_outline(track, sgn), (ribs()[0][0], ribs()[0][0] + RIB_W), M.cast, drop_top=False, tile=(3.0, 3.0))
        face_outward(rib)
        K.array(rib, len(ribs()), RIB_EVERY)
        Fit.over_track(st, M, side, track, sgn, (a, b), RIB_EVERY / 3, lambda d: float(np.interp(d, [x for x, _ in VAULT[::-1]], [u for _, u in VAULT[::-1]])))
        for k, (s0, s1) in enumerate(openings()):
            if not lit_bay(s0, side):
                continue
            K.box(st, f"wall_lamp_{side}_{k}", (s0 + 0.1, s1 - 0.1), tuple(sorted((brick + sgn * 0.02, brick + sgn * 0.09))), (BRICK_TOP - 0.05, BRICK_TOP), M.lamp, crisp=True)  # [VISIT] a thin line of light
            if k % 3 == 1:
                poster(st, M, f"poster_{side}_{k}", (s0 + s1) / 2, brick + sgn * 0.05, sgn, k)
        for k, (s, plated) in enumerate(ribs()):
            if plated:
                name_plate(st, M, f"plate_{side}_{k}", s + RIB_W / 2, face, sgn)
    for end, s, t in (("in", a, 0.3), ("out", b, -0.3)):  # headwalls: everything but the two tunnel boxes
        x = tuple(sorted((s, s + t)))
        holes = [(0.0 + BOX_RIGHT, 0.0 + BOX_LEFT), (L.sb - BOX_LEFT, L.sb - BOX_RIGHT)]
        edges = [L.wall_r, *[v for h in holes for v in h], L.wall_l]
        for k, (l0, l1) in enumerate(zip(edges[::2], edges[1::2])):
            K.box(st, f"headwall_{end}_{k}", x, (l0, l1), (DECK, VAULT_TOP + 0.3), M.fascia, (3.0, 3.0))
        K.box(st, f"headwall_{end}_top", x, (L.wall_r, L.wall_l), (BOX_TOP, VAULT_TOP + 0.3), M.fascia, (3.0, 3.0))
        for side, track, edge, sgn in (("r", 0.0, L.right - 0.3, 1), ("l", L.sb, L.left + 0.3, -1)):  # and the openings' corners above the vault and the ceiling and under the sill
            for k, corner in enumerate(mouth_corners(track, sgn, edge, holes[side == "l"])):
                K.prism(st, f"headwall_{end}_corner_{side}_{k}", corner, x, M.fascia, drop_top=False, tile=(3.0, 3.0))


def lit_bay(s0: float, side: str) -> bool:
    """[VISIT] past the south wall the brick has no lamps, names or posters: the trackways run into the dark. By the
    southbound track the first two bays north of it are dark too (IMG_4240, 4241)."""
    return s0 > plat()[0] + (10.0 if side == "l" else -RIB_W)


def name_plate(st, M, name: str, s: float, l: float, facing: int) -> None:
    """[VISIT] the name in two lines of dark grey on a thin white plate screwed to a rib's face (wall_names.py). Every size
    is measured on the plate of IMG_4250, flattened, and checked on five more."""
    import wall_names
    wall_names.plate(st, "downtown_berkeley", name, s, l, PLATE_TOP, facing, M)


def poster(st, M, name: str, s: float, l: float, facing: int, k: int) -> None:
    """[FIT] a framed poster on the brick, 1.59 m wide and 1.23 m tall."""
    import station_kit as K
    slot = k // 3 % POSTERS
    K.box(st, f"{name}_frame", (s - 0.795, s + 0.795), (l - 0.03, l + 0.03), (1.79, 3.02), M.trim)
    K.picture(st, name, (st.x(s + facing * 0.765), l + facing * 0.035, 2.99), (-facing * 1.53, 0, 0), (0, 0, -1.17), M.ads,
              uv=(slot / POSTERS, 0.0, (slot + 1) / POSTERS, 1.0))


def ceiling(st, M, L) -> None:
    """[PHOTO] the coffered ceiling over the island, north of the south wall: dark concrete beams across and along, cream
    coffers between them, every other row along the track lit."""
    import station_kit as K
    (a, b), p0 = gap(), plat()[0]
    l0, l1 = L.right - 0.3, L.left + 0.3
    for k, l in enumerate((l0, l1)):  # the edge beams along the island, down to the ceiling line
        K.long_box(st, f"edge_beam_{k}", (a + 0.05, b - 0.05), (l - 0.15, l + 0.15), (CEILING - 0.1, CEILING + COFFER_DEEP), M.ceiling, (2.0, 1.0))
    across = int((l1 - l0) / COFFER_M[1])
    for j in range(1, across):
        l = l0 + (l1 - l0) * j / across
        K.long_box(st, f"long_beam_{j}", (p0, b), (l - 0.06, l + 0.06), (CEILING, CEILING + COFFER_DEEP), M.ceiling, (2.0, 1.0))
    count = int((b - p0) / COFFER_M[0])
    pitch = (b - p0) / count
    beam = K.box(st, "cross_beam", (p0 - 0.05, p0 + 0.05), (l0, l1), (CEILING, CEILING + COFFER_DEEP), M.ceiling, (1.0, 1.0))
    K.array(beam, count + 1, pitch)
    rows = [(p0 + pitch * k + 0.05, p0 + pitch * (k + 1) - 0.05) for k in range(count)]
    edges = [l0 + (l1 - l0) * j / across for j in range(across + 1)]
    Fit.coffers(st, M, rows, [(c + (0.15 if j == 0 else 0.06), d - (0.15 if j == across - 1 else 0.06)) for j, (c, d) in enumerate(zip(edges, edges[1:]))], COFFER_DEEP)
    Fit.on_the_beams(st, M, (p0 + 0.2, b), l0, l1)


def island(st, M, L) -> None:
    import station_kit as K
    import station_open as O
    p0, p1 = plat()
    under = PLAT - O.SLAB
    O.platform_slab(st, M, "island_r", (p0, p1), L.right, L.mid, under, None, stop=p1, floor_tile=(FLOOR_M, FLOOR_M))
    O.platform_slab(st, M, "island_l", (p0, p1), L.left, L.mid, under, None, stop=p1, reverse=True, floor_tile=(FLOOR_M, FLOOR_M))
    for k, edge in enumerate((L.right, L.left)):
        O.slab_overhang(st, f"island_{k}", (p0, p1), edge, L.mid, DECK, M.bed, M.fascia)
    Fit.south_end(st, M, gap()[0] + 0.3, p0, L.right, L.left)
    Fit.north_end(st, M, p1, gap()[1] - 0.3, L.right, L.left)
    Fit.boarding_plates(st, M, (p0, p1), L.right, L.left)
    for k, o in enumerate(W.CLIMBS):  # [PHOTO] hung before the opening, read by someone walking to the climb
        exit_board(st, M, f"exit_{k}", exit_s(o), L, -o.round_end, ("escalator", "stairs") if o.kind == "escalator" else STAIR_SQUARES)
    e0, e1 = elevator_s()
    K.box(st, "elevator", (e0, e1), (L.mid - 1.5, L.mid + 1.5), (PLAT, CEILING), M.brick, Fit.BRICK_TILE, drop="z-")
    K.box(st, "elevator_door", (e0 - 0.03, e0 + 0.01), (L.mid - 0.55, L.mid + 0.55), (PLAT, PLAT + 2.13), M.steel, drop="z-")
    for k, s in enumerate(Fit.piers(p0)):
        Fit.pier(st, M, f"pier_{k}", s, L.mid, fitted=k == 1)
    Fit.drum(st, M, Fit.drum_s(), L.mid)
    under = sorted(vault(0.0, 1, L.right - 0.3))
    for s, number, l in led_boards(L):
        Signs.led_board(st, M, f"led_{number}_{s:.0f}", number, s, l, LED_U, CEILING)
    for slot, l in platform_boards(L).items():
        for s in PLATFORM_BOARDS:
            Signs.platform_board(st, M, f"platform_{slot}_{s:.0f}", slot, p0 + s, l, PLATFORM_U, CEILING)
    Signs.edge_plates(st, M, (p0, p1), (L.right, L.left), CEILING, lambda d: float(np.interp(EDGE - d, [x for x, _ in under], [u for _, u in under])))
    for s in white_boards():  # beside the stairs by the middle of the island, one more arrow
        Signs.station_board(st, M, f"station_board_{s:.0f}", s, L.mid, WHITE_U, CEILING, stairs=s > p0 + 30.0)
    s = elevator_s()[0] - 4.0  # [PHOTO] before the elevator's door
    row = Way.Row(Way.GREEN, "Elevator", ("elevator", "wheelchair"), "up")
    Way.board(st, M, "elevator_board", {-1: (row,), 1: (row._replace(arrow=None),)}, s, L.mid + EXIT_L, GREEN_TOP - GREEN_HALF,
              hang=lambda _s, _l: CEILING, **GREEN_SIZE)  # Beside the name boards' line like the Exit boards, not behind one


GREEN_TOP = CEILING - 0.24  # [PHOTO] the green boards' tops, where their rods end
GREEN_HALF = Way.ROW / 2 + Way.CASE_RIM  # half a one-row way_boards board's height with its case
GREEN_SIZE = dict(wide=Way.SHORT, row=Way.ROW)  # [PHOTO] IMG_4244: about 7 times as long as high, the squares 0.83 and the capitals 0.5 of
# its height, the last third empty green; way_boards' 66 in board with its 8.5 in row is that
EXIT_OUT = 0.6  # [PHOTO] an Exit board hangs this far past the round end of its climb's opening
STAIR_SQUARES = ("stairs", "exit")  # [PHOTO] IMG_4244, the board before a stair: after the arrow the stairs, then the figure leaving by a door


def exit_s(o) -> float:
    """Where the Exit board of a climb hangs: past the opening's round end, where someone walks up to the climb's foot."""
    return (o.s[1] + EXIT_OUT) if o.round_end > 0 else (o.s[0] - EXIT_OUT)


def exit_board(st, M, name: str, s: float, L, toward: int, squares: tuple[str, ...]) -> None:
    """[PHOTO] IMG_4244: a lit green board hung across the island on two rods. From its left end the arrow, the climb's symbols
    on white squares, then "Exit" in a thin white box (way_boards). toward: +1 or -1 of s, where the climb is; the
    face read on the way there has the arrow, the other face none. It hangs beside the line of the white name boards, not
    under it: in the photo its left end starts where the name board ends."""
    row = Way.Row(Way.GREEN, "Exit", squares, "up", "left", boxed=True)  # [PHOTO] IMG_4244: read from the left end
    Way.board(st, M, name, {-toward: (row,), toward: (row._replace(arrow=None),)}, s, L.mid + EXIT_L, GREEN_TOP - GREEN_HALF,
              hang=lambda _s, _l: CEILING, **GREEN_SIZE)


EXIT_L = -Way.SHORT / 2  # [PHOTO] IMG_4244: the Exit board's middle from the island's, its end under the name boards' line


def bake_lights(st, L) -> None:
    """Real lamps for the Cycles bake only: an area lamp over each row of coffers and a strip along
    the top of each wall, every LAMP_EVERY."""
    import station_kit as K
    b = gap()[1]
    for s in spaced(plat()[0] + 1.2, b, LAMP_EVERY):
        K.bake_lamp(st, f"L_coffers_{s:.0f}", "AREA", (st.x(s), L.mid, CEILING - 0.02), COFFER_W, WHITE,
                    shape="RECTANGLE", size=2.0, size_y=L.left - L.right)
    for name, w, sgn in (("r", L.wall_r, 1), ("l", L.wall_l, -1)):
        for s0, s1 in filter(lambda o: lit_bay(o[0], name), openings()):  # noqa: B023  used at once
            K.bake_lamp(st, f"L_wall_{s0:.0f}_{name}", "POINT", (st.x((s0 + s1) / 2), w + sgn * 0.3, BRICK_TOP - 0.2), WALL_W, WHITE, shadow_soft_size=0.1)


def build():
    import station_kit as K
    K.reset_datablocks(KEY, NAME)
    a, b = gap()
    st = K.Station(KEY, NAME, a, b, centerline=CENTERLINE)
    M = materials()
    L = layout()
    box_shell(st, M, L)
    ceiling(st, M, L)
    W.build(st, M, L.mid, COFFER_DEEP)
    island(st, M, L)
    bake_lights(st, L)
    log(f"modelled {len(st.coll.objects)} objects; island {L.right:.2f} to {L.left:.2f}")
    return st


def export(chunks: list) -> dict:
    return write_station(chunks, GLB_NAME, NAME, gap(), log, open_air=False, most_mb=40)


SIGNS_OVER_TRACK = 3.8  # [VISIT] IMG_4241: the BERKELEY boards hang over the track, their lower edge 3.87 m above the rail; a car is 3.2 m high


def run(argv: list[str]) -> None:
    import bpy
    import station_kit as K
    import station_open as O
    bpy.ops.wm.read_factory_settings(use_empty=True)
    st = build()
    a, b = gap()
    chunks = K.bake_chunks(st, O.chunks_of(a, b), ROOT / "data" / "stations" / KEY / "bake", bake="--no-bake" not in argv,
                           size=2048, samples=64, blur=2, bend=True, merge=True, light_only=True, min_used=0.27)  # the doors' small parts pack less tightly
    L = layout()
    for l in (0.0, L.sb):
        O.check_clear(st, chunks, l, up=SIGNS_OVER_TRACK)
    export(chunks)
    K.check_built(O.model_path(ROOT / "assets" / "sf" / "stations" / f"{GLB_NAME}.glb"))


PLATFORM_BOARDS = (17.9, 61.4, 98.1, 182.1)  # metres from the south wall: [VISIT] IMG_4236 the first, just past the second pier; the others past other piers [GUESS]


def led_boards(L) -> list[tuple[float, int, float]]:
    """(s, track number, l of its middle): [CABCAM] two LED boards over each edge, the last one just ahead of where trains stop."""
    p0, p1 = plat()
    near = {1: L.right + 0.6 + Signs.LED_WIDE / 2, 2: L.left - 0.6 - Signs.LED_WIDE / 2}
    return [(s, 1, near[1]) for s in (p1 - 130.0, p1 - 55.0)] + [(s, 2, near[2]) for s in (p0 + 55.0, p0 + 130.0)]


def platform_boards(L) -> dict[str, tuple[float, float]]:
    """From where to where each platform board reaches across: [VISIT] IMG_4236, they begin just inside the edge beam."""
    return {"richmond": (L.right + 0.05, L.right + 0.05 + Signs.PLATFORM_LONG["richmond"]),
            "south": (L.left - 0.05 - Signs.PLATFORM_LONG["south"], L.left - 0.05)}


def white_boards() -> list[float]:
    """[VISIT] IMG_4240, 4236 and 4248: over the island's middle, the first between the south wall and the first pier, the others
    just north of a pier where the ceiling goes on far enough before the next stair."""
    p0, half = plat()[0], Signs.WHITE_LONG / 2 + 0.035
    blocked = [o.s for o in W.OPENINGS] + [(elevator_s()[0] - 4.2, elevator_s()[1])]
    boards = [(exit_s(o) - Way.CASE_HALF - 0.1, exit_s(o) + Way.CASE_HALF + 0.1) for o in W.CLIMBS]  # Clear of the Exit boards
    out = [p0 + 3.0]
    for _, b in Fit.piers(p0)[1:]:
        s = b + 0.7 + half
        if any(s + half >= c and s - half <= d for c, d in blocked):
            continue
        while any(s + half >= c and s - half <= d for c, d in boards) and s - half > b + 0.3:
            s -= 0.1  # slide toward the pier, at most to 30 cm from it
        if all(s + half < c or s - half > d for c, d in boards):
            out.append(s)
    return out


def people() -> None:
    """data/stations/downtown_berkeley/people.json for the people on the island."""
    import station_open as O
    L = layout()
    wide = {"stair": W.STAIR_W / 2, "escalator": W.ESC_W / 2}
    obstacles = [(o.foot, o.top, L.mid - wide[o.kind], L.mid + wide[o.kind]) for o in W.CLIMBS] + [(*elevator_s(), L.mid - 1.5, L.mid + 1.5)]
    obstacles += [(a - 0.1, b + 0.1, L.mid - 1.2, L.mid + 1.2) for a, b in Fit.piers(plat()[0])]  # each pier with its two benches
    obstacles += [(Fit.drum_s() - Fit.DRUM_R, Fit.drum_s() + Fit.DRUM_R, L.mid - Fit.DRUM_R, L.mid + Fit.DRUM_R), (plat()[0], plat()[0] + 0.4, L.right, L.left)]
    landing = W.HALF_RISERS * 7 * 0.0254
    exits = [(o.foot, L.mid, o.d, "up", o.kind, *((None, landing) if o.kind == "stair" else ())) for o in W.CLIMBS]
    O.write_people(KEY, NAME, "island", "left", L.right, centre=L.mid, obstacles=obstacles, exits=exits)


def check() -> None:
    """Plain Python: the layout fits the platform and clears the tracks."""
    p0, p1 = plat()
    L = layout()
    assert 7.5 < L.left - L.right < 9.0, (L.right, L.left)
    W.self_check()
    assert all(p0 < min(x) < max(x) < p1 for x in [*[o.s for o in W.OPENINGS], elevator_s()])
    Fit.self_check()
    assert L.wall_r < BOX_RIGHT and L.wall_l > L.sb + BOX_LEFT - 0.5
    outline = [(l, u) for l, u in rib_outline(0.0, 1) if 0.3 < u < 4.0]
    assert max(l for l, u in outline if u < 3.4) < -1.9 and max(l for l, _ in outline) < -1.65, outline  # a car 3.2 m wide and high passes the ribs
    assert LED_U - 0.25 >= PLAT + 2.2 - 1e-9, CEILING
    assert all(y[0] - x[0] > RIB_W + 3.0 for x, y in zip(ribs(), ribs()[1:])) and sum(p for _, p in ribs()) > 15, ribs()  # the brick is wider than the ribs
    assert min(u for _, u in vault(0.0, 1, L.right - 0.3)[1:]) > 4.0 and VAULT_TOP < W.FLOOR_U - 0.05, "the vault meets the train or the concourse"
    across = [(plat()[0] + s, *l) for l in platform_boards(L).values() for s in PLATFORM_BOARDS]
    across += [(s, l - Signs.LED_WIDE / 2, l + Signs.LED_WIDE / 2) for s, _, l in led_boards(L)]
    for s in white_boards():  # no sign runs through another
        for x, l0, l1 in across:
            assert abs(s - x) > Signs.WHITE_LONG / 2 + 0.2 or l0 > L.mid + 0.3 or l1 < L.mid - 0.3, (s, x)
    assert all(abs(x - y) > 3.0 or b < c or d < a for i, (x, a, b) in enumerate(across) for y, c, d in across[:i]), across
    assert WHITE_U - Signs.WHITE_HALF >= PLAT + 2.2, WHITE_U
    import station_kit as K
    glb = ROOT / "assets" / "sf" / "stations" / f"{GLB_NAME}.glb"
    if glb.exists():  # the built model, every vertex (station_ground.check_built)
        K.check_built(glb)
    print(f"platform {p0:.1f} to {p1:.1f}; island {L.right:.2f} to {L.left:.2f}; southbound at l {L.sb:.2f}; climbs {[(o.kind, round(o.foot, 1), o.d) for o in W.CLIMBS]}; piers {[round(s) for s, _ in Fit.piers(p0)]}")
    people()
    print("build_station_downtown_berkeley self-check passed")


if __name__ == "__main__":
    try:
        import bpy  # noqa: F401
    except ImportError:
        check()
    else:
        run(sys.argv)
