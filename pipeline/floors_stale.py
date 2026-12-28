"""Reads the floor map again for every station whose model has changed since (sim/test-models/peopleFloor.test.js checks the same).

A model has changed when its size is not the one recorded, or when it is newer than the record and its bytes hash to something
else: a trim or a moved point keeps the size. Only a model touched since its map was read is hashed, so --list stays quick.

  nice -n 15 python3 pipeline/floors_stale.py [--list]

One run does all of them; the install lock is held a station at a time. It stops before its time limit, so run it again if it says so.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MOST_S = 780  # seconds: a run stops itself before 900


def sha1(path: Path) -> str:
    return hashlib.sha1(path.read_bytes()).hexdigest()


def model_record(path: Path) -> list:
    """What a floor map keeps of the model it was read from: file name, size, content hash, and when (seconds) it was read."""
    return [path.name, path.stat().st_size, sha1(path), round(time.time(), 3)]


def changed(record: list, path: Path) -> bool:
    """Whether a model is not the one its floor map was read from: another size, or touched since and other bytes."""
    _, size, *known = record
    st = path.stat()
    if st.st_size != size:
        return True
    if len(known) < 2:
        return False  # a record from before the hashes knows only the size
    digest, read_at = known
    return st.st_ctime > read_at and sha1(path) != digest


def stale() -> list[str]:
    floors = json.loads((ROOT / "assets/people/floors.json").read_text())
    return list(dict.fromkeys(name for part in ("stations", "own") for name, s in floors[part].items()
                              if changed(s["model"], ROOT / "assets/sf/stations" / s["model"][0])))


if __name__ == "__main__":
    start, names = time.time(), stale()
    print(len(names), "to read:", names, flush=True)
    for name in names if "--list" not in sys.argv else ():
        if time.time() - start > MOST_S:
            raise SystemExit(f"out of time, run again: {stale()}")
        subprocess.run(["lockf", "-k", "-t", "300", "data/.install.lock", sys.executable, "pipeline/people_floors.py", name], cwd=ROOT, check=True)
        print(f"{time.time() - start:.0f} s", flush=True)
