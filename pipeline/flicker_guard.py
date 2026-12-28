"""No shipped model may get more surfaces that lie in one another than it has today.

Runs pipeline/check_flicker.py over every model the game loads (assets/**/*.glb; the .web.glb copies are
the optimizer's and are left out, since check_flicker already allows for their rounding). sim/fixtures/flicker.json
holds each model's area today: it may only come down. A model that is not listed may have at most NEW_M2.
Models with no report when the fixture was written are listed as unmeasured: their first measurement sets their
number (run --write again), since models are rebuilt often and the cache is never complete at once.
Each model is checked once per content: data/cache/flicker/<sha1>.txt keeps check_flicker's report, so a run
after a few installs checks only the changed files. The first run over the whole line takes hours: never run
two at once. Each model is checked in a process of its own that stops at
check_flicker.LIMIT_GB (4 GB) of memory or MOST_S seconds; a model that does is left in <sha1>.over and named, not tried again.

  python pipeline/flicker_guard.py                  check, exit 1 when a model got worse
  python pipeline/flicker_guard.py --cached --write set the fixture to the cached areas (after a fix, or a reviewed new model)
  python pipeline/flicker_guard.py --list N         print the N models with the most area, with their worst pairs
  python pipeline/flicker_guard.py --cached         check only the models whose report is in the cache: quick, for npm test
  python pipeline/flicker_guard.py --new 20   fill the cache with 20 models
  python pipeline/flicker_guard.py --test           checks itself
Needs the Python with numpy and shapely (tools/lidar/.venv).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import check_flicker  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
FIXTURE = ROOT / "sim/fixtures/flicker.json"
CACHE = ROOT / "data/cache/flicker"
SEEN = CACHE / "seen.json"  # each model's size, time and sha1, so a run reads only the files that changed
NEW_M2 = 0.05  # a model not in the fixture: about one hand-sized decal, so a real overlap fails at once
SLACK_M2 = 0.01  # a rebuild moves a few triangles; less than this is no change
MOST_PAIRS = 20
KILL_GB = check_flicker.LIMIT_GB + 0.5  # a backstop: the child stops itself at LIMIT_GB
MOST_S = 600  # a model that takes longer (water.glb ran 20+ min at 48 MB) holds up the others: stopped like one past the memory limit


def models(root: Path) -> list[Path]:
    return sorted(p for p in (root / "assets").rglob("*.glb") if not p.name.endswith(".web.glb"))


def sha1(path: Path) -> str:
    h = hashlib.sha1()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 22), b""):
            h.update(block)
    return h.hexdigest()


def digest(path: Path, seen: dict) -> str:
    """sha1() of a model, read from seen (path: [size, mtime, sha1], kept in the cache) while the file's size and time are the same."""
    st = path.stat()
    key = [st.st_size, st.st_mtime_ns]
    if seen.get(str(path), [None])[:2] != key:
        seen[str(path)] = [*key, sha1(path)]
    return seen[str(path)][2]


def checked(path: Path, seen: dict | None = None, cached_only: bool = False) -> tuple[float, str] | None:
    """check_flicker's total area for a model and its report, from the cache when the content was seen before.
    With cached_only a model not in the cache gives None and is not checked."""
    CACHE.mkdir(parents=True, exist_ok=True)
    kept = CACHE / f"{digest(path, {} if seen is None else seen)}.txt"
    if kept.exists():
        text = kept.read_text()
    elif cached_only:
        return None
    elif (CACHE / f"{kept.stem}.over").exists():
        return None  # stopped at the memory limit before; listed by main(), not tried again
    else:
        code, text, err = in_child(path)
        if code == check_flicker.OVER_LIMIT_EXIT:
            (CACHE / f"{kept.stem}.over").write_text(f"{path}\n{text}{err}")
            return None
        if code:  # a model that cannot be read is reported and fails the check, it does not stop the run
            return float("nan"), f"{path.stem}: COULD NOT BE READ: {err.strip().splitlines()[-1:] or code}\n"
        kept.write_text(text)
    return area_of(text), text


def in_child(path: Path) -> tuple[int, str, str]:
    """check_flicker on one model in a process of its own, so its memory goes back when it ends. It stops itself
    past check_flicker.LIMIT_GB; should one step overshoot, it is killed at KILL_GB, and after MOST_S seconds. (exit code, report, errors)"""
    child = subprocess.Popen([sys.executable, str(Path(check_flicker.__file__)), "--most", str(MOST_PAIRS), str(path)],
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    peak, start = 0, time.monotonic()
    while True:
        try:
            out, err = child.communicate(timeout=0.5)
            print(f"{path.name}: about {peak / 1e6:.0f} MB at most", file=sys.stderr, flush=True)
            return child.returncode, out, err
        except subprocess.TimeoutExpired:
            rss = subprocess.run(["ps", "-o", "rss=", "-p", str(child.pid)], capture_output=True, text=True).stdout.strip()
            peak = max(peak, int(rss or 0) * 1024)
            if rss and int(rss) * 1024 > KILL_GB * 1e9:
                child.kill()
                out, err = child.communicate()
                return check_flicker.OVER_LIMIT_EXIT, out, err + f"killed at {int(rss) * 1024 / 1e9:.1f} GB\n"
            if time.monotonic() - start > MOST_S:
                child.kill()
                out, err = child.communicate()
                return check_flicker.OVER_LIMIT_EXIT, out, err + f"stopped after {MOST_S} s\n"


def area_of(text: str) -> float:
    found = re.search(r": ([\d.]+) m2 in \d+ pairs", text)
    return float(found.group(1)) if found else float("nan")


def worse(today: dict[str, float], most: dict[str, float], unmeasured: frozenset = frozenset()) -> list[str]:
    """Models over their allowance, as lines to print. A model that had no report when the fixture was written has no
    allowance yet: its first measurement sets it (--write), as models are rebuilt often."""
    out = []
    for name, area in sorted(today.items()):
        if name in unmeasured:
            continue
        allowed = most.get(name, NEW_M2)
        if not area <= allowed + SLACK_M2:  # NaN (unreadable) fails too
            out.append(f"{name}: {area:.2f} m2 (allowed {allowed:.2f})")
    return out


def test() -> None:
    assert area_of("x: 1.44 m2 in 15 pairs of materials\n  0.6 m2 a with b") == 1.44
    assert worse({"a.glb": 1.0}, {"a.glb": 1.0}) == []
    assert worse({"a.glb": 1.0}, {"a.glb": 1.0 - SLACK_M2 / 2}) == [], "a rebuild's small change passes"
    assert worse({"a.glb": 1.5}, {"a.glb": 1.0}), "more area fails"
    assert worse({"n.glb": 0.04}, {}) == [], "a new model with almost nothing passes"
    assert worse({"n.glb": 0.5}, {}), "a new model with a real overlap fails"
    assert worse({"a.glb": float("nan")}, {"a.glb": 9.0}), "an unreadable model fails"
    assert worse({"u.glb": 9.0}, {}, frozenset({"u.glb"})) == [], "a model not measured when the fixture was written passes"
    print("ok")


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--write", action="store_true")
    p.add_argument("--list", type=int, default=0)
    p.add_argument("--test", action="store_true")
    p.add_argument("--cached", action="store_true")
    p.add_argument("--new", type=int, default=0, help="check at most this many models not in the cache, then only cached ones")
    o = p.parse_args()
    if o.test:
        test()
        return 0
    seen = json.loads(SEEN.read_text()) if SEEN.exists() else {}
    today, reports, unchecked, over, fresh, missing = {}, {}, 0, [], 0, []
    for path in models(ROOT):
        name = str(path.relative_to(ROOT / "assets"))
        new = not (CACHE / f"{digest(path, seen)}.txt").exists()
        found = checked(path, seen, o.cached or 0 < o.new <= fresh)
        fresh += new and found is not None
        if found is None:
            unchecked += 1
            missing.append(name)
            if (CACHE / f"{digest(path, seen)}.over").exists():
                over.append(name)
            continue
        today[name], reports[name] = found
    part = SEEN.with_name(f"seen.{os.getpid()}.part")  # written whole, then swapped in: runs from npm test overlap
    part.write_text(json.dumps(seen))
    part.replace(SEEN)
    if unchecked:
        print(f"{unchecked} models have no report in the cache yet and were not checked: " + ", ".join(missing[:20]))
    if over:
        print(f"{len(over)} of them stopped at the memory limit of {check_flicker.LIMIT_GB} GB: " + ", ".join(over))
    if o.list:
        for name in sorted(today, key=lambda n: -(today[n] if today[n] == today[n] else 1e9))[:o.list]:
            print(f"== {name}\n{reports[name]}")
    if o.write:
        FIXTURE.write_text(json.dumps({
            "note": "area in m2 of surfaces lying in one another in each shipped model (pipeline/flicker_guard.py). "
                    f"A number may only come down; a model not listed may have at most {NEW_M2} m2",
            "most": {n: round(a, 2) for n, a in sorted(today.items()) if a > NEW_M2 or a != a},
            "unmeasured": sorted(missing),
        }, indent=1) + "\n")
        print(f"wrote {FIXTURE.relative_to(ROOT)}: {len(today)} models, {sum(a for a in today.values() if a == a):.0f} m2")
        return 0
    fixture = json.loads(FIXTURE.read_text()) if FIXTURE.exists() else {}
    most, unmeasured = fixture.get("most", {}), frozenset(fixture.get("unmeasured", []))
    bad = worse(today, most, unmeasured)
    first = [n for n in sorted(unmeasured & today.keys()) if today[n] > NEW_M2]
    if first:
        print(f"{len(first)} models measured since the fixture was written, with more than {NEW_M2} m2: run --write to hold them there")
    print(f"{len(today)} models, {sum(a for a in today.values() if a == a):.0f} m2 in all, {len(bad)} over their allowance")
    for line in bad:
        print("  " + line)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
