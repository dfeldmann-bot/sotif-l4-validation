"""The comparison of two evidence folders must see a changed count and forgive the sixth digit."""
import importlib.util
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("compare_evidence", ROOT / "tools" / "compare_evidence.py")
tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)


def changed(tmp_path, old, new):
    for side, value in (("a", old), ("b", new)):
        (tmp_path / side / "R1.0").mkdir(parents=True)
        (tmp_path / side / "R1.0" / "x.json").write_text(json.dumps({"v": value}))
    return tool.compare(tmp_path / "a", tmp_path / "b")


def test_equal_folders():
    r = tool.compare(ROOT / "evidence", ROOT / "evidence")
    assert r["values"] > 10_000 and not r["small"] and not r["wrong"] and not r["hashes"]


def test_sixth_digit_is_small(tmp_path):
    r = changed(tmp_path, 94.0041, 94.0043)
    assert len(r["small"]) == 1 and not r["wrong"]


def test_what_counts_as_wrong(tmp_path):
    for i, (old, new) in enumerate([(1425, 1426), (0.5, 0.5001), ("reject", "accept"), (True, 1), (0.0, 1e-9), (1.0, None)]):
        assert len(changed(tmp_path / str(i), old, new)["wrong"]) == 1, (old, new)


def test_missing_file_and_empty_folder(tmp_path):
    (tmp_path / "R1.0").mkdir()
    assert tool.compare(ROOT / "evidence", tmp_path)["wrong"]
    assert tool.compare(tmp_path / "nothing", tmp_path)["wrong"]
