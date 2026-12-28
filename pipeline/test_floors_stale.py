"""floors_stale.py: a floor map is stale when its model has another size, or has changed since the map was read and
holds other bytes. A model rewritten with the same size used to slip through.
  python3 pipeline/test_floors_stale.py"""
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from floors_stale import changed, model_record  # noqa: E402


def main() -> None:
    with tempfile.TemporaryDirectory() as scratch:
        model = Path(scratch) / "station.glb"
        model.write_bytes(b"glTF" + b"a" * 60)
        record = model_record(model)
        assert record[:2] == ["station.glb", 64] and len(record[2]) == 40, record
        assert not changed(record, model), "the model the map was read from"
        time.sleep(0.02)
        model.write_bytes(b"glTF" + b"a" * 60)
        assert not changed(record, model), "written again with the same bytes"
        time.sleep(0.02)
        model.write_bytes(b"glTF" + b"b" * 60)
        assert changed(record, model), "the same size and other bytes: points moved"
        model.write_bytes(b"glTF" + b"b" * 61)
        assert changed(record, model), "another size"
        assert not changed(["station.glb", 65], model), "a record from before the hashes knows only the size"
        assert changed(["station.glb", 64], model), "and still sees another size"
        # a model not touched since its map was read is not hashed: --list stays quick (a wrong hash shows it was not read)
        now = model_record(model)
        assert not changed([*now[:2], "0" * 40, now[3] + 100], model), "hashed only when the model is newer than the record"
    print("ok")


if __name__ == "__main__":
    main()
