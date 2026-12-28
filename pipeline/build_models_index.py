"""Merge assets/sf/models.d/*.json into assets/sf/models.json for the sim.

The browser cannot list a folder, so the asset scripts each drop one small JSON
file per model into models.d/ and this script writes the list the sim reads.
Track files come first (each is registered in models.d like any other model; the SF
track is in pieces of about 2 km, blender/build_track.py --pieces). Entries whose file is not on disk yet are left
out with a warning, so a half-written asset never breaks the sim. A damaged entry stops it, and the old list stays.

    python3 pipeline/build_models_index.py          # writes assets/sf/models.json
    python3 pipeline/build_models_index.py --check  # runs the self-check only
"""
import argparse
import json
import sys
from pathlib import Path

ASSETS = Path(__file__).resolve().parent.parent / "assets"
MODELS_D = ASSETS / "sf" / "models.d"
OUT = ASSETS / "sf" / "models.json"


def sort_key(entry):
    # Track first, then the rest by where they start on the line, then by url.
    return (entry.get("kind") != "track", entry.get("s0", -1.0), entry["url"])


def valid(entry, assets):
    """Return None when the entry is usable, else the reason it is not."""
    if not isinstance(entry, dict) or not isinstance(entry.get("url"), str):
        return "needs a string 'url'"
    if entry["url"].startswith("/") or ".." in entry["url"]:
        return "url must be relative to assets/ and stay inside it"
    if not entry["url"].endswith((".glb", ".gltf")):
        return "url must be a .glb or .gltf"
    if ("s0" in entry) != ("s1" in entry):
        return "give both s0 and s1, or neither"
    if "s0" in entry and not (isinstance(entry["s0"], (int, float)) and isinstance(entry["s1"], (int, float)) and entry["s0"] < entry["s1"]):
        return "s0 and s1 must be numbers with s0 < s1"
    if not (assets / entry["url"]).is_file():
        return f"{entry['url']} is not on disk yet"
    return None


def build(models_d, assets):
    entries = []
    for path in sorted(models_d.glob("*.json")):
        try:
            entry = json.loads(path.read_text())
        except json.JSONDecodeError as error:
            # Left out, its model would be gone from the game with only a warning
            sys.exit(f"{path.name} is damaged ({error}): the list stays as it was. Build that model again, then run this")
        reason = valid(entry, assets)
        if reason:
            print(f"skip {path.name}: {reason}", file=sys.stderr)
        else:
            entries.append(entry)
    return {"models": sorted(entries, key=sort_key)}


def check():
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        assets = Path(tmp)
        models_d = assets / "sf" / "models.d"
        models_d.mkdir(parents=True)
        for name in ("track.glb", "tunnel.glb", "stations/b.glb"):
            (assets / "sf" / name).parent.mkdir(parents=True, exist_ok=True)
            (assets / "sf" / name).write_bytes(b"")
        (models_d / "a.json").write_text(json.dumps({"url": "sf/stations/b.glb", "kind": "station", "s0": 900, "s1": 1000}))
        (models_d / "b.json").write_text(json.dumps({"url": "sf/tunnel.glb", "kind": "tunnel"}))
        (models_d / "c.json").write_text(json.dumps({"url": "sf/missing.glb"}))
        (models_d / "e.json").write_text(json.dumps({"url": "../secret.glb"}))
        (models_d / "f.json").write_text(json.dumps({"url": "sf/track.glb", "kind": "track", "s0": 0, "s1": 2000}))
        urls = [m["url"] for m in build(models_d, assets)["models"]]
        assert urls == ["sf/track.glb", "sf/tunnel.glb", "sf/stations/b.glb"], urls
        (models_d / "d.json").write_text("{not json")
        try:
            build(models_d, assets)
        except SystemExit as stopped:
            assert "d.json is damaged" in str(stopped), stopped
        else:
            raise AssertionError("a damaged entry was left out in silence")
    print("self-check passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="run the self-check only; write nothing")
    if parser.parse_args().check:
        check()
        sys.exit(0)
    index = build(MODELS_D, ASSETS)
    if not index["models"]:
        sys.exit(f"no usable model in {MODELS_D}: {OUT.name} left as it was")
    half = OUT.with_suffix(".tmp")  # written beside it and moved into place, so the sim never reads half a list
    half.write_text(json.dumps(index, indent=1) + "\n")
    half.replace(OUT)
    print(f"wrote {OUT} with {len(index['models'])} models: {', '.join(m['url'] for m in index['models'])}")
