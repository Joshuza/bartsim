"""Builds refuse stale inputs. A build reads a plan or a mesh (.npz, .json) that a pipeline script
made from the centerlines; when the script or the track it was made along has changed since, the
build would ship an old shape without a word.

Each output carries a stamp beside it, <output>.stamp (JSON): the hash of the script that made it (with
the modules in HELPERS) and
the hash of the centerline points in the s range it depends on (the Red Line, its other track by
s_main and the Millbrae leg). A change to the track elsewhere leaves it fresh. Newer stamps
also hold the kinds of track in that range (tunnel, cut, bridge) and the code without its comments, with more
helper modules (MORE_HELPERS). Older stamps lack these two and are checked by the script and the points alone.

  pipeline side:  stamp(path, script, s0, s1)  after writing an output
  build side:     require_fresh(inputs, script, "pipeline/red_line_ground.py --part north")
  python3 blender/fresh.py        checks every build's inputs and prints what to regenerate
  python3 blender/fresh.py --bootstrap   first stamps the outputs made before stamps that are provably current
"""
from __future__ import annotations

import functools
import hashlib
import io
import json
import tokenize
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
SF = ROOT / "assets" / "sf"
PIPE = ROOT / "pipeline"
DATA = ROOT / "data"


@functools.cache
def _lines() -> tuple[np.ndarray, ...]:
    """(s, points) of the three Red centerlines, s in the Red Line's own numbering."""
    red = np.array(json.loads((SF / "centerline_red.json").read_text())["points"], float)
    other = np.array(json.loads((SF / "centerline_red_other.json").read_text())["points"], float)
    leg = np.array(json.loads((SF / "centerline_red_millbrae.json").read_text())["points"], float)
    return (red[:, 0], red), (other[:, 4], other), (leg[:, 0], leg)


def line_hash(s0: float, s1: float) -> str:
    h = hashlib.sha256()
    for s, pts in _lines():
        h.update(np.round(pts[(s >= s0) & (s <= s1)], 3).tobytes())
    return h.hexdigest()[:16]


def kinds_hash(s0: float, s1: float) -> str:
    """The kinds of track from s0 to s1 on the three centerlines: a moved tunnel mouth moves no point."""
    h = hashlib.sha256()
    for name in ("centerline_red", "centerline_red_other", "centerline_red_millbrae"):
        for seg in json.loads((SF / f"{name}.json").read_text())["segments"]:
            if seg["s1"] > s0 and seg["s0"] < s1:
                h.update(f"{name} {seg['kind']} {max(seg['s0'], s0):.1f} {min(seg['s1'], s1):.1f};".encode())
    return h.hexdigest()[:16]


# The modules that shape a script's output beside the script itself: a change in one makes it stale too.
HELPERS = {"red_line_ground.py": ("blender/ground_under.py",), "open_air_plan.py": ("pipeline/open_air_roofs.py", "pipeline/open_air_crowns.py"),
           "open_air_freeway.py": ("pipeline/street_bridges.py", "pipeline/road_profile.py", "pipeline/lidar_shelf.py")}


# The same for the code hash of the newer stamps, on top of HELPERS (which the older stamps were made with).
MORE_HELPERS = {"open_air_plan.py": ("pipeline/open_air_data.py", "pipeline/open_air_textures.py", "pipeline/street_surfaces.py", "pipeline/no_tree_areas.py",
                                     "pipeline/build_centerline.py", "pipeline/red_line_ground.py"),
                "open_air_freeway.py": ("pipeline/open_air_data.py", "pipeline/open_air_ground.py", "pipeline/street_surfaces.py"),
                "open_air_walls.py": ("pipeline/open_air_data.py", "pipeline/lidar_shelf.py"),
                "open_air_rail.py": ("pipeline/open_air_data.py", "pipeline/road_profile.py", "pipeline/lidar_shelf.py", "pipeline/drawn_surface.py")}


def bare_code(source: str) -> str:
    """The source without comments, docstrings and blank lines. Cut out of the text by position, because Blender's
    Python and the system's print the same syntax tree differently."""
    lines = source.splitlines()
    cuts, before = [], tokenize.NEWLINE
    tokens = [t for t in tokenize.generate_tokens(io.StringIO(source).readline) if t.type != tokenize.NL]
    for t, after in zip(tokens, tokens[1:]):
        if t.type == tokenize.COMMENT:
            cuts.append(t)
            continue
        if t.type == tokenize.STRING and before in (tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT) and after.type in (tokenize.NEWLINE, tokenize.COMMENT):
            cuts.append(t)
        before = t.type
    for t in reversed(cuts):
        (row0, col0), (row1, col1) = t.start, t.end
        lines[row0 - 1:row1] = [lines[row0 - 1][:col0] + lines[row1 - 1][col1:]]
    return "\n".join(line.rstrip() for line in lines if line.strip())


def code_hash(script: Path) -> str:
    h = hashlib.sha256(bare_code(script.read_text()).encode())
    for helper in HELPERS.get(script.name, ()) + MORE_HELPERS.get(script.name, ()):
        h.update(bare_code((ROOT / helper).read_text()).encode())
    return h.hexdigest()[:16]


def script_hash(script: Path) -> str:
    h = hashlib.sha256(script.read_bytes())
    for helper in HELPERS.get(script.name, ()):
        h.update((ROOT / helper).read_bytes())
    return h.hexdigest()[:16]


def _sidecar(path: Path) -> Path:
    return path.with_name(path.name + ".stamp")  # not *.json: globs like plan_s*.json must not pick it up


@functools.cache
def loaded_hash(script: Path) -> tuple[str, str]:
    """The script's two hashes (script_hash, code_hash) as first asked for in this run: generators ask at import, so an edit made while
    they run does not end up in their stamps."""
    return script_hash(script), code_hash(script)


def stamp(path: Path, script: Path, s0: float, s1: float) -> None:
    """Record what path was made from: the script (as loaded, see loaded_hash) and the track from s0 to s1."""
    whole, code = loaded_hash(script)
    _sidecar(path).write_text(json.dumps({"script": script.name, "script_hash": whole, "code_hash": code, "kinds_hash": kinds_hash(s0, s1),
                                          "s0": round(float(s0), 2), "s1": round(float(s1), 2), "line_hash": line_hash(s0, s1)}))


def why_stale(path: Path, script: Path) -> str | None:
    """None when path is fresh, else the reason."""
    side = _sidecar(path)
    if not path.exists():
        return "missing"
    if not side.exists():
        return "no stamp"
    rec = json.loads(side.read_text())
    changed = rec["code_hash"] != code_hash(script) if "code_hash" in rec else rec["script_hash"] != script_hash(script)
    if changed:
        return f"{script.name} or a script it uses changed"
    if "kinds_hash" in rec and rec["kinds_hash"] != kinds_hash(rec["s0"], rec["s1"]):
        return f"the kind of track (tunnel, cut, bridge) from s {rec['s0']:.0f} to {rec['s1']:.0f} changed"
    if rec["line_hash"] != line_hash(rec["s0"], rec["s1"]):
        return f"the track from s {rec['s0']:.0f} to {rec['s1']:.0f} changed"
    return None


def require_fresh(inputs: list[Path], script: Path, regenerate: str) -> None:
    old = [(p, r) for p in inputs if (r := why_stale(p, script))]
    if old:
        message = f"{len(old)} inputs are stale (first: {old[0][0].relative_to(ROOT)}, {old[0][1]}): regenerate {regenerate}"
        print(message, flush=True)  # Blender exits quietly on SystemExit, so the log would not say why
        raise SystemExit(message)


def ground_inputs(part: str) -> list[Path]:
    """The red ground part's meshes, from data/red_line/ground/tiles.json."""
    ground = DATA / "red_line" / "ground"
    tiles = json.loads((ground / "tiles.json").read_text())["tiles"]
    return [ground / f"{t['name']}.npz" for t in tiles if (t.get("part") or t["name"][4:]) == part]


# Track changes made before stamps existed, for bootstrap(): (s0, s1, when). Southbound at MacArthur moved to the outer track and two
# underpasses lowered. The times are a little late, to be safe.
KNOWN_CHANGES = [(24610.0, 25576.0, "2026-12-06T03:30"), (25508.0, 26044.0, "2026-12-06T06:52"), (38878.0, 39476.0, "2026-12-06T06:52")]
# The last edit to each script that changed what it writes, before stamps existed. The edits after these
# only added the stamp() calls; the plan's last ones are TUNNEL_ROOF_M, storeys_of and SHRUB_MIN_H.
LAST_OUTPUT_EDIT = {"red_line_ground.py": "2026-12-06T07:02:58", "open_air_plan.py": "2026-12-06T07:55:04",
                    "open_air_freeway.py": "2026-12-06T05:27:56", "open_air_walls.py": "2026-12-05T21:18:45",
                    "open_air_rail.py": "2026-12-06T05:32:39"}
MARGINS = {"red_line_ground.py": 300.0, "open_air_plan.py": 600.0, "open_air_freeway.py": 600.0}


def bootstrap(path: Path, script: Path, s0: float, s1: float) -> bool:
    """Stamp an output made before stamps existed, but only when it is provably current: written after
    its script last changed what it writes (LAST_OUTPUT_EDIT), and with no known track change in its
    range since. Marked as such."""
    import datetime as dt
    if not path.exists() or _sidecar(path).exists():
        return False
    made = path.stat().st_mtime
    if made <= dt.datetime.fromisoformat(LAST_OUTPUT_EDIT[script.name]).timestamp():
        return False
    for a, b, when in KNOWN_CHANGES:
        if a <= s1 and b >= s0 and made <= dt.datetime.fromisoformat(when).timestamp():
            return False
    stamp(path, script, s0, s1)
    rec = json.loads(_sidecar(path).read_text())
    _sidecar(path).write_text(json.dumps({**rec, "bootstrap": "made before stamps; newer than its script and every known track change in range"}))
    return True


def bootstrap_all() -> list[Path]:
    """bootstrap() over every output the builds read, with each one's own s range."""
    done = []
    ground = DATA / "red_line" / "ground"
    for t in json.loads((ground / "tiles.json").read_text())["tiles"]:
        m = MARGINS["red_line_ground.py"] if t["name"].startswith("near") else 0.0
        if bootstrap(ground / f"{t['name']}.npz", PIPE / "red_line_ground.py", t["s0"] - m, t["s1"] + m):
            done.append(ground / f"{t['name']}.npz")
    for d in sorted(p for p in (DATA / "open_air").iterdir() if p.is_dir()):
        for f in sorted(d.glob("plan_s*.json")):
            plan = json.loads(f.read_text())
            if bootstrap(f, PIPE / "open_air_plan.py", plan["s0"] - MARGINS["open_air_plan.py"], plan["s1"] + MARGINS["open_air_plan.py"]):
                done.append(f)
        for name, script in (("walls.json", "open_air_walls.py"), ("freeway.json", "open_air_freeway.py"), ("rail.json", "open_air_rail.py")):
            f = d / name
            if not f.exists():
                continue
            rows = json.loads(f.read_text())
            items = rows.get("walls") or rows.get("carriageways") or rows.get("tracks") or []
            ss = [v for it in items for v in (it.get("s0"), it.get("s1")) if v is not None]
            lo, hi = (rows["s0"], rows["s1"]) if "s0" in rows else (min(ss), max(ss)) if ss else (0.0, 0.0)
            m = MARGINS.get(script, 0.0)
            if bootstrap(f, PIPE / script, lo - m, hi + m):
                done.append(f)
    return done


def report() -> list[str]:
    """Every regeneration the builds would ask for."""
    out = []
    for part in ("south", "millbrae", "west_oakland", "north"):
        if any(why_stale(p, PIPE / "red_line_ground.py") for p in ground_inputs(part)):
            out.append(f"pipeline/red_line_ground.py --part {part}")
    for d in sorted(p for p in (DATA / "open_air").iterdir() if p.is_dir()):
        for name, script, flag in (("plan_s*.json", "open_air_plan.py", True), ("freeway.json", "open_air_freeway.py", True),
                                   ("walls.json", "open_air_walls.py", True), ("rail.json", "open_air_rail.py", False)):
            files = sorted(d.glob(name))
            if files and any(why_stale(p, PIPE / script) for p in files):
                out.append(f"pipeline/{script} --stretch {d.name}" if flag else f"pipeline/{script}")
    return out


def old_stamps() -> dict[str, int]:
    """How many plans of each stretch still have an older stamp, which does not follow MORE_HELPERS: planned again they may come out
    otherwise, with nothing said before."""
    old = [p.parent.name for p in (DATA / "open_air").glob("*/plan_s*.json.stamp") if "code_hash" not in json.loads(p.read_text())]
    return {name: old.count(name) for name in sorted(set(old))}


if __name__ == "__main__":
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:  # the check itself: a stamp goes stale with its script
        script, made = Path(tmp) / "gen.py", Path(tmp) / "made.npz"
        script.write_text("a = 1")
        made.write_text("x")
        assert why_stale(made, script) == "no stamp"
        stamp(made, script, 1000.0, 1500.0)
        assert why_stale(made, script) is None
        script.write_text("a = 2")
        assert why_stale(made, script) == "gen.py or a script it uses changed"
        script.write_text('"""Words."""\n\na = 1  # a comment\n')
        assert why_stale(made, script) is None, "a comment asks for no rebuild"
        old = {k: v for k, v in json.loads(_sidecar(made).read_text()).items() if k not in ("code_hash", "kinds_hash")}
        _sidecar(made).write_text(json.dumps(old))
        assert why_stale(made, script) == "gen.py or a script it uses changed", "an older stamp goes by the whole file"
        script.write_text("a = 1")
        assert why_stale(made, script) is None
        _sidecar(made).write_text(json.dumps({**old, "kinds_hash": "another"}))
        assert why_stale(made, script).startswith("the kind of track")
        assert {"pipeline/build_centerline.py", "pipeline/red_line_ground.py"} <= set(MORE_HELPERS["open_air_plan.py"])
        assert all((ROOT / h).exists() for hs in (*HELPERS.values(), *MORE_HELPERS.values()) for h in hs), "a helper was renamed"
        assert bare_code('def f():\n    """Doc\n    more"""\n    return "#x"  # y\n') == 'def f():\n    return "#x"'
    import sys
    if "--bootstrap" in sys.argv:
        for f in bootstrap_all():
            print("stamped", f.relative_to(ROOT))
    for line in report():
        print(line)
    if old := old_stamps():
        print("plans with an older stamp, which may come out otherwise when planned again (then build their models too):",
              ", ".join(f"{name} {n}" for name, n in old.items()))
