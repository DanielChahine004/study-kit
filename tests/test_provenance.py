"""studykit.provenance on small temporary projects. Expected values are written by hand; the sha256 of b"abc" is the
FIPS 180-2 test vector."""
import json
import os

import pytest

from studykit.provenance import file_sha256, made_by, stale, stamp

ABC = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"


def put(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(data if isinstance(data, str) else json.dumps(data))
    return path


# --- made_by ---------------------------------------------------------------------------------

def test_made_by_reads_the_command(tmp_path):
    assert made_by(put(tmp_path / "a.json", {"command": "tool.py --n 2"}), tmp_path) == "tool.py --n 2"


def test_made_by_reads_argv_and_writes_the_script_relative_to_the_root(tmp_path):
    script = str(tmp_path / "step1" / "run.py")
    p = put(tmp_path / "a.json", {"argv": [script, "--n", 3]})
    assert made_by(p, tmp_path) == "step1/run.py --n 3"


@pytest.mark.parametrize("text", ["[1]", "{}", "not json", '{"argv": []}', '{"command": 3}'])
def test_made_by_is_none_where_no_command_is_recorded(tmp_path, text):
    assert made_by(put(tmp_path / "a.json", text), tmp_path) is None
    assert made_by(tmp_path / "gone.json", tmp_path) is None


# --- file_sha256 -----------------------------------------------------------------------------

def test_sha256_of_a_file_and_of_a_folders_result(tmp_path):
    put(tmp_path / "f", "abc")
    put(tmp_path / "run" / "result.json", "abc")
    assert file_sha256(tmp_path / "f") == ABC
    assert file_sha256(tmp_path / "run") == ABC


def test_sha256_is_none_when_missing_or_over_the_limit(tmp_path):
    assert file_sha256(tmp_path / "gone") is None
    assert file_sha256(tmp_path) is None                   # a folder without result.json
    big = tmp_path / "big"
    with big.open("wb") as f:
        f.truncate(50 * 2**20)
    assert file_sha256(big) is not None
    with big.open("wb") as f:
        f.truncate(50 * 2**20 + 1)
    assert file_sha256(big) is None


# --- stamp -----------------------------------------------------------------------------------

def test_stamp_records_the_command_of_each_input_and_its_hash(tmp_path):
    a = put(tmp_path / "runs" / "a.json", "abc")
    b = put(tmp_path / "runs" / "b.json", {"command": "make_b"})
    s = stamp([a, b], tmp_path, "use.py")
    assert s["command"] == "use.py"
    assert s["inputs"] == {"runs/a.json": None, "runs/b.json": "make_b"}
    assert s["input_sha256"]["runs/a.json"] == ABC and set(s["input_sha256"]) == set(s["inputs"])


def test_stamp_records_an_input_reached_through_a_symlink_by_its_path_in_the_project(tmp_path):
    outside = put(tmp_path / "elsewhere" / "x.json", {"command": "make_x"}).parent
    root = tmp_path / "project"
    root.mkdir()
    os.symlink(outside, root / "data")
    assert stamp([root / "data" / "x.json"], root, "use.py")["inputs"] == {"data/x.json": "make_x"}


def test_stamp_refuses_an_input_outside_the_project(tmp_path):
    p = put(tmp_path / "x.json", {})
    (tmp_path / "project").mkdir()
    with pytest.raises(ValueError):
        stamp([p], tmp_path / "project", "use.py")


# --- stale -----------------------------------------------------------------------------------

def made(root, name, command, reads=(), **more):
    return put(root / name, {**stamp(reads, root, command), **more})


def why(root, p, cmd, **kw):
    return [w for _, w in stale([p], cmd, root, **kw)]


def test_an_output_of_the_same_command_is_current_whatever_the_spacing(tmp_path):
    assert why(tmp_path, made(tmp_path, "o.json", "t.py --n 1"), "t.py  --n 1") == []


def test_another_command_makes_it_stale(tmp_path):
    p = made(tmp_path, "o.json", "t.py --n 1")
    assert stale([p], "t.py --n 2", tmp_path) == [(p, "made by `t.py --n 1`")]


def test_missing_non_json_and_commandless_outputs_are_not_judged(tmp_path):
    old = put(tmp_path / "old.json", {"value": 1})
    rows = put(tmp_path / "rows.json", [1])
    tex = put(tmp_path / "t.tex", "x")
    assert stale([tmp_path / "gone.json", old, rows, tex], "t.py", tmp_path) == []


def test_a_broken_output_is_stale_and_says_so(tmp_path):
    (said,) = why(tmp_path, put(tmp_path / "o.json", '{"command": "t.py"'), "t.py")
    assert said.startswith("not readable JSON")


def test_an_input_remade_by_another_command_or_gone(tmp_path):
    a = made(tmp_path, "a.json", "make 1")
    p = made(tmp_path, "o.json", "t.py", [a])
    made(tmp_path, "a.json", "make 2")
    assert why(tmp_path, p, "t.py") == ["input a.json remade by `make 2`"]
    a.unlink()
    assert why(tmp_path, p, "t.py") == ["input a.json remade by `(gone)`"]


def test_an_input_remade_by_the_same_command_with_other_content(tmp_path):
    a = made(tmp_path, "a.json", "make", value=1)
    p = made(tmp_path, "o.json", "t.py", [a])
    assert why(tmp_path, p, "t.py") == []
    made(tmp_path, "a.json", "make", value=2)
    assert why(tmp_path, p, "t.py") == ["input a.json remade with the same command but other content"]


def test_an_input_recorded_without_a_command_and_remade_since(tmp_path):
    a = put(tmp_path / "a.json", {"value": 1})
    p = made(tmp_path, "o.json", "t.py", [a])
    made(tmp_path, "a.json", "make")
    assert why(tmp_path, p, "t.py") == ["input a.json remade by `make`"]


def test_an_output_filled_by_several_commands_is_current_for_each(tmp_path):
    p = made(tmp_path, "o.json", "t.py a", commands=["t.py a", "t.py b"])
    assert why(tmp_path, p, "t.py b") == []
    assert why(tmp_path, p, "t.py c") == ["made by `t.py a`"]


def test_a_study_may_accept_another_command_but_inputs_are_still_checked(tmp_path):
    a = made(tmp_path, "a.json", "make 1")
    p = made(tmp_path, "o.json", "cluster.py", [a])
    assert why(tmp_path, p, "t.py", accepts=lambda path, cmd: True) == []
    assert why(tmp_path, p, "t.py", accepts=lambda path, cmd: False) == ["made by `cluster.py`"]
    made(tmp_path, "a.json", "make 2")
    assert why(tmp_path, p, "t.py", accepts=lambda path, cmd: True) == ["input a.json remade by `make 2`"]


def test_a_studys_own_check_adds_its_reason(tmp_path):
    p = put(tmp_path / "o.json", {"n_basis": [1]})
    check = lambda path: None if json.loads(path.read_text())["n_basis"] == [2] else "basis (1,), expected (2,)"
    assert stale([p], "t.py", tmp_path, check=check) == [(p, "basis (1,), expected (2,)")]
    put(p, {"n_basis": [2]})
    assert stale([p], "t.py", tmp_path, check=check) == []
