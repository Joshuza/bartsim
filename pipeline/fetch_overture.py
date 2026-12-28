"""Roads, railways and land use within 5 km of the Red Line, for the far world (pipeline/far_world_*.py).

From Overture Maps, release 2026-11-18.0, https://docs.overturemaps.org (free, no account). The licence is the Open
Database License 1.0, credit "Overture Maps Foundation and OpenStreetMap contributors". Only the rows in the box come down.

Run:    uv run --no-project --with duckdb python pipeline/fetch_overture.py
Writes: data/far_world/map/<name>.parquet, each with id, its own columns and wkb, the shape in longitude and latitude.
        A file that is there already is kept: delete it to fetch it again.
"""
from __future__ import annotations

import time
from pathlib import Path

import duckdb

RELEASE = "2026-11-18.0"
OUT = Path(__file__).resolve().parent.parent / "data" / "far_world" / "map"
WEST, SOUTH, EAST, NORTH = -122.5301, 37.5526, -122.2072, 37.9866  # the track from Millbrae to Richmond and 5.2 km round it

# A main road where going one of the two ways is forbidden to everyone, always.
ONE_WAY = """len(list_filter(access_restrictions, lambda a: a.access_type = 'denied' and a.when.heading is not null
             and a.when.mode is null and a.when.using is null)) > 0 as one_way"""
TABLES = {  # file: (theme, type, columns)
    "roads": ("transportation", "segment", f"subtype, class, road_flags, level_rules, {ONE_WAY}"),
    "land_use": ("base", "land_use", "subtype, class"),
    "land": ("base", "land", "subtype, class"),
    "infrastructure": ("base", "infrastructure", "subtype, class"),
}


def connect() -> duckdb.DuckDBPyConnection:
    db = duckdb.connect()
    db.execute("install spatial; load spatial; install httpfs; load httpfs")
    db.execute("set s3_region='us-west-2'; set memory_limit='2GB'; set threads=4")
    return db


def fetch(db: duckdb.DuckDBPyConnection, name: str) -> None:
    theme, kind, columns = TABLES[name]
    path, part = OUT / f"{name}.parquet", OUT / f"{name}.part"
    if path.exists():
        print(f"{name}: there already")
        return
    start = time.time()
    db.execute(f"""copy (select id, {columns}, st_aswkb(geometry) as wkb
        from read_parquet('s3://overturemaps-us-west-2/release/{RELEASE}/theme={theme}/type={kind}/*', hive_partitioning=1)
        where bbox.xmin < {EAST} and bbox.xmax > {WEST} and bbox.ymin < {NORTH} and bbox.ymax > {SOUTH})
        to '{part}' (format parquet)""")
    part.rename(path)  # only a whole file gets the name
    rows = db.execute(f"select count(*) from '{path}'").fetchone()[0]
    print(f"{name}: {rows} rows, {path.stat().st_size / 1e6:.1f} MB, {time.time() - start:.0f} s", flush=True)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    db = connect()
    for name in TABLES:
        fetch(db, name)


if __name__ == "__main__":
    main()
