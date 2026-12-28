"""El Cerrito Plaza and El Cerrito del Norte stations, the two aerial stations of one design north of
Berkeley, as seen from the cab, built in Blender.

What it makes for each: a side platform on each side of the two tracks, paved in salmon pavers behind
the strip, with a low concrete parapet at the back; along each platform the grey concrete beam on
square posts that carries the name boards and lamps; the stairs down to the hall. The roof over the
middle, its beams, brick floor and back wall are in blender/el_cerrito_roof.py.
Exported as assets/sf/stations/red_<key>.glb in chunks platforms_<key>_sNNNNN_sNNNNN and registered
in assets/sf/models.d/station_red_<key>.json (kind above_ground, route red): the platforms are in the
open, so the simulator's sky and sun light them (build_station_west_oakland.py explains the names).

How to run it, through the heavy slot like every Blender job, once per station:
  python3 blender/procedural_textures.py el_cerrito
  /usr/bin/time -l /Applications/Blender.app/Contents/MacOS/Blender --background \\
      --python blender/build_station_el_cerrito.py -- plaza          (or -- del_norte)
  python3 blender/build_station_el_cerrito.py        # self-check of both, plain Python

Station frame: s along assets/sf/centerline_red.json, l metres left of the Richmond-bound track, u
metres above its top of rail.

Facts, and where they come from:
  [WIKI]    Wikipedia, "El Cerrito Plaza station" and "El Cerrito del Norte station": aerial stations
            with two side platforms, opened 1973, the fare hall below.
  [SRC]     red_line_stations.py: the side platforms 4.6 m wide; centerline_red_other.json: the other
            track at l 4.7 through both stations; station_open.py: BART's 1.66 m edge and 1.07 m
            platform; build_station_west_oakland.py: the aerial deck (DECK, SOFFIT).
  [CABCAM]  BART's 2025 Cab Cam, Red Line from Millbrae to Richmond (yYVpPqd66FA), El Cerrito Plaza
            408 to 413 s and El Cerrito del Norte 425 to 430 s (data/stations/red_survey/el_cerrito_*):
            ours the platform on the right, the other across both tracks; salmon pavers, grey parapets
            about 1.1 m high; a grey concrete beam along each platform at about 4 m on square posts
            set near the parapet, white name boards hung from its track side, lamp heads on short arms
            over it (del Norte); the train passes under the canopy just before it stops, slatted pale
            ceiling, glass at the back, red LED boards.
  [LIDAR]   USGS 3DEP point cloud of 2017 to 2018 (public domain), heights over the rail in the station's
            frame: at both stations a flat canopy 91 m long over each platform, from the platform's own track
            centre to about 3.7 m beyond the parapet, its top 5.1 to 5.5 m up, with cross members 5.35 m
            apart and 1.2 m wide joining the two over the tracks; the beam's top at 4.0 to 4.6 m, right against the parapet.
  [ASSUMED] not visible in the frames; chosen to look right.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))

import el_cerrito_roof as Roof  # noqa: E402
import el_cerrito_signs as Signs  # noqa: E402
from station_spacing import spaced  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
CENTERLINE = ROOT / "assets" / "sf" / "centerline_red.json"
TEX = ROOT / "data" / "stations" / "el_cerrito" / "tex_proc"
STATIONS = {"plaza": "El Cerrito Plaza", "del_norte": "El Cerrito Del Norte"}  # the name in centerline_red.json, and on the boards

OTHER = 4.7  # [SRC] the other track
EDGE, PLAT = 1.66, 1.07  # [SRC]
WIDTH = 4.6  # [SRC] edge to parapet face
PARAPET_H, PANEL = 1.1, 3.0  # [CABCAM] the parapet's height, [ASSUMED] its panels
DECK, SOFFIT = -0.42, -2.3  # [SRC] the aerial's deck top and girder foot
BEAM_U, BEAM_DEEP, BEAM_W = 3.85, 0.45, 0.8  # [LIDAR] the beam's top and width
CONDUITS_U, CONDUIT_R, CONDUIT_OFF = (BEAM_U + BEAM_DEEP - 0.13, BEAM_U + BEAM_DEEP - 0.06), 0.025, 0.04  # del Norte
BEAM_IN, POST_EVERY, POST_W = 0.7, 10.7, 0.4  # [LIDAR] the beam's line in from the parapet; posts at every second cross member [ASSUMED]
CANOPY = {"El Cerrito Plaza": (35135.8, 35227.3), "El Cerrito Del Norte": (38098.0, 38189.3)}  # [LIDAR] s of its ends
CANOPY_OVER, CANOPY_OUT = 1.6, 8.3  # [LIDAR] its front over the track and its back, from the platform edge
SLAB_M = 5.35  # [PHOTO] the open floor's pattern: concrete slabs and a strip of small grey bricks, once in this length


def side(back_sign: int) -> SimpleNamespace:
    """One platform's l values: ours (back_sign -1, on the right) or the other one (+1)."""
    track = 0.0 if back_sign < 0 else OTHER
    edge = track + back_sign * EDGE
    back = edge + back_sign * WIDTH
    return SimpleNamespace(track=track, edge=edge, back=back, sgn=back_sign, tag="nb" if back_sign < 0 else "sb")


def plat(name: str) -> tuple[float, float]:
    data = json.loads(CENTERLINE.read_text())
    st = next(s for s in data["stations"] if s["name"] == name)
    return st["s_platform_start"], st["s_platform_end"]


def gap(name: str) -> tuple[float, float]:
    p0, p1 = plat(name)
    return p0 - 2.0, p1 + 2.0


def canopy_span(name: str) -> tuple[float, float]:
    return CANOPY[name]


HALLS = {"El Cerrito Plaza": "el_cerrito_plaza_hall", "El Cerrito Del Norte": "el_cerrito_del_norte_hall"}


def hall(name: str):
    """The module that builds the station's street level: its lobby, and the climbs up to the platforms."""
    import importlib
    return importlib.import_module(HALLS[name])


def wells(name: str, P: SimpleNamespace | None = None) -> list[tuple[float, float, int]]:
    """(s from, s to, down) of the openings in the bay behind the platform where the climbs come up from the lobby."""
    return hall(name).wells(P or side(-1))


def mouths(name: str) -> list[tuple[float, float]]:
    """The gaps in the parapet where the platform opens to each well."""
    import station_fittings as F
    return F.well_mouths(wells(name))


def lift_span(name: str) -> tuple[float, float]:
    """s of the lift in the bay behind each platform, over its shaft down to the lobby."""
    return hall(name).LIFT


def posts(a: float, b: float) -> list[float]:
    return spaced(a + 1.0, b, POST_EVERY)


def log(*a: object) -> None:
    print("[el_cerrito]", *a, flush=True)


# ================================================================ Blender

def materials(key: str):
    import station_kit as K
    m = K.material
    p = f"ec{key[0]}"  # material names per station, so two loaded stations keep their own
    return SimpleNamespace(
        floor=m(f"{p}_floor", (1, 1, 1), 0.75, tex=TEX / "floor.jpg"),
        # [CABCAM] it shines. The colour is in brick.jpg, for a picture takes no tint without tint=True
        brick=m(f"{p}_brick", (1, 1, 1), 0.30, tex=TEX / "brick.jpg"),
        strip=m(f"{p}_strip", (0.17, 0.16, 0.15), 0.7),
        parapet=m(f"{p}_parapet", (1, 1, 1), 0.85, tex=TEX / "parapet.jpg"),
        fascia=m(f"{p}_concrete", (1, 1, 1), 0.85, tex=TEX / "concrete.jpg"),
        edge=m(f"{p}_edge", (1, 1, 1), 0.85, tex=TEX / "edge.jpg"),
        column=m(f"{p}_column", (1, 1, 1), 0.85, tex=TEX / "concrete.jpg"),
        beam=m(f"{p}_beam", (1, 1, 1), 0.85, tex=TEX / "concrete.jpg"),
        yellow=m(f"{p}_tactile", (1, 1, 1), 0.7, tex=TEX / "tactile.jpg"),
        coping=m(f"{p}_coping", (1, 1, 1), 0.7, tex=TEX / "coping.jpg"),
        door=m(f"{p}_door_tile", (1, 1, 1), 0.6, tex=TEX / "door_tile.jpg"),
        deck=m(f"{p}_deck", (0.115, 0.098, 0.082), 0.6),  # [PHOTO] dark grey-brown metal
        fascia_paint=m(f"{p}_fascia", (0.62, 0.61, 0.58), 0.7),
        pole=m(f"{p}_pole", (0.45, 0.46, 0.46), 0.5, 0.5),
        glass=m(f"{p}_glass", (0.05, 0.068, 0.075), 0.08, alpha=0.3, double=True),
        mullion=m(f"{p}_mullion", (0.20, 0.20, 0.21), 0.5),
        lamp=m(f"{p}_lamp", (1.0, 0.97, 0.90), 0.5, emit=2.0),
        lamp_box=m(f"{p}_lamp_box", (0.62, 0.63, 0.62), 0.5),
        lamp_case=m(f"{p}_lamp_case", (0.16, 0.13, 0.10), 0.6),
        tube=m(f"{p}_tube", (1.0, 0.80, 0.48), 0.5, emit=2.0),
        round_tube=m(f"{p}_round_tube", (0.42, 0.31, 0.18), 0.45),  # [PHOTO] yellowed plastic, not lit by day
        frame=m(f"{p}_frame", (0.42, 0.43, 0.44), 0.5),
        sign=m(f"{p}_sign", (0.92, 0.92, 0.90), 0.5, emit=0.2),
        ink=m(f"{p}_ink", (0.02, 0.02, 0.03), 0.95),  # [CABCAM] near black; a bluer ink shone blue in the sun
        led=m(f"{p}_led", (1.0, 0.08, 0.03), 0.5, emit=0.35),  # [CABCAM] dark boxes with dim red text
        trim=m(f"{p}_trim", (0.03, 0.03, 0.03), 0.5),
        steel=m(f"{p}_steel", (0.55, 0.56, 0.57), 0.35, 0.8),
        # [CABCAM] Plaza 409 to 413 s: stainless steel, as bright as the parapet beside it; a mirror finish read white under the
        # sky and a dark plain one read as a concrete block, so brushed steel, half rough
        cabinet=m(f"{p}_cabinet", (0.46, 0.47, 0.48), 0.45, 0.7),
        label=m(f"{p}_label", (0.78, 0.78, 0.76), 0.6),  # [CABCAM] white notices high on the cabinet
        handrail=m(f"{p}_handrail", (0.50, 0.51, 0.52), 0.35, 0.8),
        stair=m(f"{p}_stair", (0.40, 0.39, 0.37), 0.8),
        dark=m(f"{p}_dark", (0.02, 0.02, 0.02), 0.95),
        bench=m(f"{p}_bench", (0.50, 0.49, 0.46), 0.85),
    )


def under_canopy(st, M, P: SimpleNamespace, name: str, beam_l: float) -> None:
    """The roofed middle: roof, back wall, stairs, columns, lamps and boards (blender/el_cerrito_roof.py)."""
    import station_kit as K
    import station_open as O
    span = c0, c1 = canopy_span(name)
    ours, tag, mid = P.sgn < 0, P.tag, (P.edge + P.back) / 2
    Roof.roof(st, M, tag, span, P.edge - P.sgn * CANOPY_OVER, P.edge + P.sgn * CANOPY_OUT)
    lift = lift_span(name)
    Roof.back_wall(st, M, tag, span, P.back, P.sgn, [lift, *((s0, s1) for s0, s1, _ in wells(name, P))])
    Roof.lamps(st, M, tag, span, mid)
    Roof.boards(st, M, tag, span, mid, P.sgn, mouths(name))
    if ours:
        Roof.cross_beams(st, M, c0, c1, (P.back - Roof.BAY, side(1).back + Roof.BAY))
    O.elevator(st, M, f"{tag}_elevator", lift, tuple(sorted((P.back + P.sgn * 0.6, P.back + P.sgn * (Roof.BAY - 0.6)))), Roof.BEAM_FOOT)
    for k, s in enumerate(posts(c0, c1)):
        K.box(st, f"{tag}_column_{k}", (s - POST_W / 2, s + POST_W / 2), (beam_l - POST_W / 2, beam_l + POST_W / 2), (PLAT, BEAM_U),
              M.column, (POST_W, 3.0), drop="z- z+")
    for k, s in enumerate(Roof.beams(c0, c1)):  # [PHOTO] a strip of grey bricks across the floor at every beam
        K.box(st, f"{tag}_strip_{k}", (s - 0.12, s + 0.12), tuple(sorted((P.edge + P.sgn * 0.85, P.back))), (PLAT, PLAT + 0.004), M.strip, drop="z- x- x+ y- y+")
    for k, s in enumerate(spaced(c0 + 6.3, c1 - 2.0, 2 * POST_EVERY)):  # [PHOTO] name boards along the column line, read from the train
        Signs.name_board(st, M, f"{tag}_lit_{k}", name, s, beam_l - P.sgn * BEAM_W / 2, BEAM_U, P.sgn, (c0 + c1) / 2)


def one_platform(st, M, P: SimpleNamespace, name: str) -> None:
    """Everything on one platform."""
    import station_kit as K
    import station_open as O
    p0, p1 = plat(name)
    c0, c1 = canopy_span(name)
    ours = P.sgn < 0
    tag = P.tag
    O.platform_slab(st, M, f"{tag}_platform", (p0, p1), P.edge, P.back, DECK, SOFFIT, stop=p1, reverse=not ours,
                    floor_tile=(SLAB_M, 3.8), bands=[(c0, c1)])
    for k, span in enumerate(((p0, c0), (c1, p1))):  # under the roof the floor goes on to the back wall
        O.parapet(st, M, f"{tag}_parapet_{k}", span, P.back, P.sgn, PARAPET_H, PANEL, 1000)  # [CABCAM] flat, without pilasters
    if ours and name == "El Cerrito Del Norte":
        Roof.window_wall(st, M, f"{tag}_window_wall", (c0 - 10.2, c0), P.back, P.sgn)
        # [PHOTO] 'Northbound train leaving El Cerrito del Norte station, March 2021' (data/reference/stations/el_cerrito_del_norte):
        # grey conduits run along the top of the concrete over the windows; how many and how thick are [ASSUMED]
        face = P.back - P.sgn * (BEAM_IN + BEAM_W / 2 + CONDUIT_OFF)  # off the beam's track side, over the name boards' hangers
        for k, u in enumerate(CONDUITS_U):  # from where the beam starts at the latest
            K.pipe(st, f"{tag}_conduit_{k}", [(st.x(max(c0 - 10.2, p0 + 3.0)), face, u), (st.x(c0), face, u)], CONDUIT_R, M.pole)
    for end, s in (("in", p0 + 0.1), ("out", p1 - 0.1)):
        O.end_gate(st, M, f"{tag}_gate_{end}", s, P.edge, P.back)
    beam_l = P.back - P.sgn * BEAM_IN
    under_canopy(st, M, P, name, beam_l)
    # the beam on posts all along the platform, with name boards and lamps over the open parts
    bl = (beam_l - BEAM_W / 2, beam_l + BEAM_W / 2)
    K.long_box(st, f"{tag}_beam", (p0 + 3.0, p1 - 3.0), bl, (BEAM_U, BEAM_U + BEAM_DEEP), M.beam, (3.0, 1.0))
    for part, (a, b) in (("south", (p0 + 3.0, c0)), ("north", (c1, p1 - 3.0))):
        for k, s in enumerate(posts(a, b)):
            K.box(st, f"{tag}_post_{part}_{k}", (s - POST_W / 2, s + POST_W / 2), (beam_l - POST_W / 2, beam_l + POST_W / 2),
                  (PLAT, BEAM_U), M.column, (POST_W, 3.0), drop="z- z+")
        over_beam(st, M, f"{tag}_{part}", name, (a, b), beam_l, P.sgn)
        for k, s in enumerate(spaced(a + 7.0, b - 2.0, 2 * POST_EVERY)):  # [CABCAM] boards hung from the beam's track side
            Signs.name_board(st, M, f"{tag}_name_{part}_{k}", name, s, beam_l - P.sgn * BEAM_W / 2, BEAM_U, P.sgn, (c0 + c1) / 2)
    # furniture [CABCAM]: a steel equipment cabinet against the parapet ahead of the stop, at both platforms
    O.cabinet(st, M, f"{tag}_cabinet", p1 - 30.0 if ours else p0 + 30.0, P.back, P.sgn)


def over_beam(st, M, tag: str, name: str, span: tuple[float, float], beam_l: float, sgn: int) -> None:
    """[PHOTO][CABCAM] the lamps of the open ends: long round tubes on the beam at Plaza, boxes on arms at del Norte."""
    import station_kit as K
    a, b = span
    top = BEAM_U + BEAM_DEEP
    if name == "El Cerrito Plaza":
        l = beam_l - sgn * (BEAM_W / 2 - 0.10)
        for k, s in enumerate(spaced(a + 0.3, b - 2.6, SLAB_M / 2)):
            K.pipe(st, f"{tag}_tube_{k}", [(st.x(s), l, top + 0.14), (st.x(s + 2.45), l, top + 0.14)], 0.13, M.round_tube)
        return
    for k, s in enumerate(spaced(a + 1.0, b, POST_EVERY / 2)):  # [CABCAM] 429 s: two for every post
        head = tuple(sorted((beam_l - sgn * 0.45, beam_l - sgn * 1.15)))
        K.box(st, f"{tag}_lamp_{k}_post", (s - 0.05, s + 0.05), (beam_l - 0.06, beam_l + 0.06), (top, top + 0.85), M.lamp_box, drop="z-")
        K.box(st, f"{tag}_lamp_{k}_arm", (s - 0.04, s + 0.04), tuple(sorted((beam_l, beam_l - sgn * 0.5))), (top + 0.75, top + 0.85), M.lamp_box)
        K.box(st, f"{tag}_lamp_{k}_head", (s - 0.24, s + 0.24), head, (top + 0.60, top + 0.92), M.lamp_box)
        K.box(st, f"{tag}_lamp_{k}_lens", (s - 0.20, s + 0.20), (head[0] + 0.04, head[1] - 0.04), (top + 0.585, top + 0.60), M.lamp, crisp=True, drop="z+")


def build(key: str):
    import station_kit as K
    import station_rooftop as R
    name = STATIONS[key]
    K.reset_datablocks(f"el_cerrito_{key}", name)
    a, b = gap(name)
    st = K.Station(f"el_cerrito_{key}", name, a, b, centerline=CENTERLINE)
    M = materials(key)
    for back_sign in (-1, 1):
        one_platform(st, M, side(back_sign), name)
    hall(name).build(st, M, [side(-1), side(1)])  # the lobby under the tracks and the climbs up from it
    R.bolder(st)
    log(f"{name}: modelled {len(st.coll.objects)} objects")
    return st


def export(key: str, chunks: list) -> dict:
    import station_details as D
    import station_kit as K
    import station_open as O
    name = STATIONS[key]
    glb_name = f"red_el_cerrito_{key}"
    for c in chunks:
        c.name = c.name.replace("station_", "platforms_", 1)
    live = ROOT / "assets" / "sf" / "stations" / f"{glb_name}.glb"
    glb = O.model_path(live)
    glb.parent.mkdir(parents=True, exist_ok=True)
    res = K.export_glb(chunks, glb, D.JPEG_QUALITY)
    a, b = gap(name)
    if glb != live:  # a trial build stays out of the game's model list
        log(f"trial build in {glb}: {json.dumps(res)}")
        return res
    (ROOT / "assets" / "sf" / "models.d" / f"station_{glb_name}.json").write_text(json.dumps(
        {"url": f"sf/stations/{glb_name}.glb", "kind": "above_ground", "route": "red", "name": name, "s0": round(a, 2), "s1": round(b, 2)}, indent=1) + "\n")
    assert res["triangles"] < 300_000 and res["mb"] < 20, res
    log(f"wrote {glb}: {json.dumps(res)}")
    return res


def run(argv: list[str]) -> None:
    import bpy
    import station_kit as K
    import station_open as O
    key = argv[argv.index("--") + 1]
    bpy.ops.wm.read_factory_settings(use_empty=True)
    st = build(key)
    a, b = gap(STATIONS[key])
    chunks = K.bake_chunks(st, O.chunks_of(a, b), ROOT / "data" / "stations" / f"el_cerrito_{key}" / "bake", bake=False, bend=True, merge=True)
    O.check_clear(st, chunks, 0.0)
    O.check_clear(st, chunks, OTHER)
    export(key, chunks)


def bay_ways(key: str, P: SimpleNamespace) -> list:
    """The ways out of one platform for the people: through a mouth in the parapet into the bay behind it, and
    there down the escalator or the stair, one file each: on a stair people keep right (sim/src/peopleFlow.js KEEP_RIGHT_M),
    and those coming up pass on the other half (two lanes ran into one beside the well's wall). They go out of sight in the well,
    at the stair's landing where it comes first. At del Norte the glass tower's stair goes down too, from the landing
    behind the door in the parapet (el_cerrito_del_norte_hall.door, tower_way), and it is seen whole through its glass:
    people walk it all the way down, over the landing (deep) to the street (foot), one file each way, as two abreast
    put a leg through its cheek at the landing. The tower's stair is built from STREET
    (el_cerrito_del_norte_hall.tower), so its steps are counted from there."""
    H = hall(STATIONS[key])
    out = [(w.top, sum(w.l) / 2, -w.d, "down", w.kind, None, H.D.to_landing(w, H.STREET)) for w in H.ways(P)]
    if key == "del_norte":
        tw = H.tower_way(P)
        deep, foot = H.D.to_landing(tw, H.STREET), H.D.PLAT - H.STREET
        out.append((tw.top, sum(tw.l) / 2, -tw.d, "down", tw.kind, None, deep, foot))
    return out


def people(key: str) -> None:
    """data/stations/el_cerrito_<key>/people.json for the people on both side platforms."""
    import station_open as O
    name = STATIONS[key]
    p0, p1 = plat(name)
    c0, c1 = canopy_span(name)
    obstacles, exits = [], []
    for P in (side(-1), side(1)):
        ours = P.sgn < 0
        exits += bay_ways(key, P)
        beam_l = P.back - P.sgn * BEAM_IN
        for a, b in ((p0 + 3.0, c0), (c0, c1), (c1, p1 - 3.0)):
            obstacles += [(s - POST_W / 2, s + POST_W / 2, beam_l - POST_W / 2, beam_l + POST_W / 2) for s in posts(a, b)]
        cab = p1 - 30.0 if ours else p0 + 30.0
        obstacles.append((cab - 0.6, cab + 0.6, P.back, P.back - P.sgn * 0.8))
    O.write_people(f"el_cerrito_{key}", name, "side", "both", side(-1).edge, far_edge=side(1).edge, obstacles=obstacles, exits=exits)


def check() -> None:
    """Plain Python: the pieces fit each platform and clear both tracks."""
    for key, name in STATIONS.items():
        p0, p1 = plat(name)
        c0, c1 = canopy_span(name)
        w = wells(name)
        assert p0 + POST_EVERY < c0 < w[0][0] and w[-1][1] < c1 < p1, (key, c0, c1, w)
        assert abs(side(1).edge - side(-1).edge) - abs(OTHER) > 3.0
        print(f"{name}: platform {p0:.1f} to {p1:.1f}, canopy {c0:.1f} to {c1:.1f}, wells {[(round(a), round(b)) for a, b, _ in w]}")
        people(key)
        assert all(min(abs(q - x) for x in Roof.beams(c0, c1)) < 0.01 for q in posts(c0, c1)), f"{name}: a column stands beside its beam"
    Roof.demo()
    print("build_station_el_cerrito self-check passed")


if __name__ == "__main__":
    try:
        import bpy  # noqa: F401
    except ImportError:
        check()
    else:
        run(sys.argv)
