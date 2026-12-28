"""Where a builder may write: live only when asked. Used by build_open_air_freeway.py and build_open_air_walls.py."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def out_folder(args: list[str], live: Path) -> Path:
    """Where the model goes: the live folder only when --install says so, or a trial's own folder. A run
    without either option writes nothing, so that a trial cannot land on the live models."""
    if ("--install" in args) == ("--out" in args):
        raise SystemExit("nothing written: pass --install for the live models, or --out FOLDER for a trial")
    if "--install" in args:
        return live
    given = args[args.index("--out") + 1:][:1]
    if not given or given[0].startswith("--"):
        raise SystemExit("nothing written: --out needs a folder")
    folder = Path(given[0]).resolve()
    if folder.is_relative_to((ROOT / "assets").resolve()):
        raise SystemExit(f"nothing written: {folder} is live, and a trial may not go there")
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def check() -> None:
    live = ROOT / "assets" / "sf" / "open_air"
    assert out_folder(["--install"], live) == live
    for wrong in ([], ["--out"], ["--out", "--stretch"], ["--install", "--out", "/tmp/x"], ["--out", str(live)]):
        try:
            out_folder(wrong, live)
        except SystemExit:
            continue
        raise AssertionError(f"{wrong} should have been refused")


if __name__ == "__main__":
    check()
    print("checks pass")
