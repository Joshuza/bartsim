"""Does every station door stand on its floor, with nothing of an older door left under it?

    tools/lidar/.venv/bin/python pipeline/door_feet.py            every door in station_doors.json, on the live models
    tools/lidar/.venv/bin/python pipeline/door_feet.py DIR        the same on the models in DIR, those it has
    tools/lidar/.venv/bin/python pipeline/door_feet.py --test     checks itself

New doors were once hung in finished models whose platforms had since been lowered by 8 cm: they hung in the air over the foot
of the door they replaced. One line a door: its foot over the floor, in mm, and what else is there. `step_mm` in the list is a
plinth the door is meant to stand on. One model is in memory at a time, 0.23 GB at most."""
import json, sys
from pathlib import Path
import numpy as np
from light_floor_words import load, view

ROOT = Path(__file__).resolve().parents[1]
LIST = Path(__file__).with_name("station_doors.json")
HANGS = 0.030    # a leaf ends 12 mm over the floor, and a platform's slope is up to 1 cm over a door's width
OLD_TOP = 0.012  # an old foot ends within this of the new door's planned foot
OLD_HIGH = 0.020 # and is higher than this, so that a strip on the floor does not count
OFF_WALL = (-0.5, 0.17)  # a leaf may be set into the wall; hardware stands up to this far out


def touching(tris, reach=1.6):
    """Which triangles reach into the box round a door's foot, big floor ones with every corner outside it too."""
    return ((tris.min(1) < (reach, 2.6, reach)) & (tris.max(1) > (-reach, -.6, -reach))).all(1)


def nearby(raw, gltf, start, foot, reach=1.6):
    got = []
    for mesh in gltf["meshes"]:
        for prim in mesh["primitives"]:
            a = gltf["accessors"][prim["attributes"]["POSITION"]]
            if any(a["min"][k] > foot[k] + reach or a["max"][k] < foot[k] - reach for k in range(3)):
                continue
            points = view(raw, gltf, start, prim["attributes"]["POSITION"])
            tris = points[view(raw, gltf, start, prim["indices"]).reshape(-1, 3)].astype(float) - foot
            got.append(tris[touching(tris, reach)])
    return np.concatenate(got) if got else np.empty((0, 3, 3))


def heights(tris, x, z):
    """How high each triangle over or under a spot lies there."""
    a, b, c = (tris[:, k][:, [0, 2]] - (x, z) for k in range(3))
    cross = lambda p, q: p[:, 0] * q[:, 1] - p[:, 1] * q[:, 0]
    parts = np.stack((cross(b, c), cross(c, a), cross(a, b)), 1)
    whole = parts.sum(1)
    over = np.abs(whole) > 1e-9
    parts, tall = parts[over] / whole[over, None], tris[over, :, 1]
    return (parts * tall).sum(1)[(parts >= 0).all(1)]


def look(tris, door):
    """(foot over the floor in metres, or None where no door stands; an old foot is left?)"""
    out = np.array((door["out"][0], 0, door["out"][1]))
    side = np.array((-out[2], 0, out[0]))
    spots = [heights(tris, *(out * o + side * x)[[0, 2]]) for o in (.3, .5, .8) for x in (-.3, 0, .3)]
    spots = [h[(h > -.5) & (h < .15)] for h in spots]
    floor = np.median([h.max() for h in spots if len(h)] or [np.nan])
    normal = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    facing = normal @ out > .9 * np.linalg.norm(normal, axis=1) + 1e-12
    off, along, up = tris @ out, np.abs(tris @ side), tris[..., 1]
    here = facing & (along < door["wide"] / 2 + .065).all(1) & (off > OFF_WALL[0]).all(1) & (off < OFF_WALL[1]).all(1)
    # a leaf may be cut into bands (Montgomery): a low face counts when the leaf faces in its plane reach high enough
    leaf = here & (up.max(1) < door["high"] + .12)
    low = np.flatnonzero(leaf & (up.min(1) > -.2) & (up.min(1) < .2))
    plane = off.mean(1)
    reach = np.array([up[leaf & (np.abs(plane - plane[i]) < .01)].max() for i in low])
    tall = np.zeros(len(tris), bool)
    tall[low] = reach > .45 * door["high"]
    old = here & (off.max(1) > .004) & (up.max(1) < OLD_TOP) & (np.ptp(up, axis=1) > OLD_HIGH) & (up.min(1) > floor - .03)
    if not tall.any() or np.isnan(floor):
        return None, bool(old.any())
    return float(up[tall].min() - floor), bool(old.any())


def check():
    quad = lambda x, h, o: np.array([[[x[0], h[0], o], [x[1], h[0], o], [x[1], h[1], o]], [[x[0], h[0], o], [x[1], h[1], o], [x[0], h[1], o]]], float)
    ground = np.array([[[-3, -.08, -3], [3, -.08, 3], [3, -.08, -3]], [[-3, -.08, -3], [-3, -.08, 3], [3, -.08, 3]]], float)
    assert touching(ground).all() and not touching(ground + (9, 0, 0)).any()
    door = dict(out=(0, 1), wide=1.0, high=2.1)
    hung = np.concatenate((ground, quad((-.5, .5), (0, 2.1), .03), quad((-.52, .52), (-.08, .004), .04)))
    foot, old = look(hung, door)
    assert abs(foot - .08) < 1e-6 and old
    stands = np.concatenate((ground, quad((-.5, .5), (-.08, 2.1), .03), quad((-.4, .4), (-.04, .2), .035)))
    foot, old = look(stands, door)
    assert abs(foot) < 1e-6 and not old
    assert look(ground, door) == (None, False)
    banded = np.concatenate((ground, quad((-.5, .5), (-.04, .3), .03), quad((-.5, .5), (.3, 1.2), .03), quad((-.5, .5), (1.2, 2.1), .03)))
    foot, _ = look(banded, door)
    assert foot is not None and abs(foot - .04) < 1e-6, "a leaf cut into bands was not seen"
    print("door_feet: check passed")


def main():
    if sys.argv[1:] == ["--test"]:
        return check()
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "assets/sf/stations"
    for model, doors in json.loads(LIST.read_text()).items():
        if not (folder / model).exists():
            continue
        loaded = load(folder / model)
        for door in doors:
            foot, old = look(nearby(*loaded, np.array(door["foot"])), door)
            said = "no door here" if foot is None else f"{1000 * foot - door.get('step_mm', 0):.0f} mm over its floor"
            fault = foot is None or abs(foot - door.get("step_mm", 0) / 1000) > HANGS or old
            print(f"{model} {door['name']}: {said}{', an old foot is left' if old else ''}{', FAULT' if fault else ''}", flush=True)
        del loaded


if __name__ == "__main__":
    main()
