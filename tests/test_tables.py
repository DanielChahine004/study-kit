"""studykit.tables: numbers as a manuscript prints them and result files as data. Expected values written by hand."""
import json

import pytest

from studykit.tables import load, num


@pytest.mark.parametrize("args, said", [
    ((1.005e1,), "10.05"), ((2,), "2.00"), ((-0.5, 1), "-0.5"), ((-0.001,), "0.00"), ((-0.001, 3), "-0.001"),
    ((-0.0, 0), "0"), ((None,), "--"), ((float("nan"),), "nan")])
def test_num(args, said):
    assert num(*args) == said


def test_num_takes_the_mark_for_no_result():
    assert num(None, dash="n/a") == "n/a"


def test_load_is_none_for_a_missing_file(tmp_path):
    assert load(tmp_path / "gone.json") is None


def test_load_reads_utf8_and_gives_the_rows_of_a_stamped_record(tmp_path):
    p = tmp_path / "a.json"
    p.write_bytes(json.dumps({"command": "t.py", "inputs": {}, "rows": [{"name": "μ"}]}, ensure_ascii=False).encode())
    assert load(p) == [{"name": "μ"}]


@pytest.mark.parametrize("data", [[1, 2], {"command": "t.py", "value": 1}, {"note": "n", "rows": [1]}])
def test_load_keeps_everything_else_whole(tmp_path, data):
    p = tmp_path / "a.json"
    p.write_text(json.dumps(data))
    assert load(p) == data


def test_load_fails_on_a_broken_file(tmp_path):
    p = tmp_path / "a.json"
    p.write_text("{")
    with pytest.raises(ValueError):
        load(p)
