"""`python -m studykit overview value`: value slots on stdin, traced values on stdout. Expected values are written by
hand from the fixture files; blob ids are recomputed from git's documented definition."""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

from test_overview import SRC, git

CSV = ("case,edge,count,word,blank,bad,worse,pad\n"
       "dev,0.2084917,12,LYSO,,nan,-inf,\"  \"\n"
       "two,1.0,1,a,b,c,d,e\n"
       "two,2.0,2,a,b,c,d,e\n")
TSV = "case\tedge\ndev\t0.25\n"
LIST = [{"tag": "dev", "n": 7, "pet": {"sobp": 2.6011}, "nan": float("nan"), "none": None, "flag": True}]
NESTED = {"data": {"rows": [{"tag": "dev", "n": 9}]}}
FILES = {"results/a.csv": CSV, "results/t.tsv": TSV, "results/b.json": json.dumps(LIST),
         "results/c.json": json.dumps(NESTED)}


def commit(repo: Path, message: str = "data") -> None:
    """Commit everything in `repo`."""
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", message)


def project(tmp_path: Path) -> Path:
    """A committed project holding FILES and an empty kit.toml."""
    repo = tmp_path / "p"
    for rel, text in FILES.items():
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).write_text(text)
    (repo / "kit.toml").write_text("")
    git(repo, "init", "-q", "-b", "main")
    commit(repo)
    return repo


def slot(col: str = "edge", file: str = "results/a.csv", **more) -> dict:
    """A slot line's object; by default the dev row."""
    if not {"where", "tag"} & more.keys():
        more["where"] = "case:dev"
    return {"slot": "{x}", "file": file, "col": col, **{k: v for k, v in more.items() if v is not None}}


def call(repo: Path, *slots, env: dict | None = None) -> tuple[int, list[dict]]:
    """(exit status, output lines); a str slot is written as it is."""
    text = "".join((s if isinstance(s, str) else json.dumps(s)) + "\n" for s in slots)
    env = {**os.environ, "PYTHONPATH": SRC, "PYTHONDONTWRITEBYTECODE": "1", **(env or {})}
    r = subprocess.run([sys.executable, "-m", "studykit", "overview", "value"], cwd=repo, env=env, input=text,
                       capture_output=True, text=True)
    assert r.stderr == "" and r.returncode in (0, 1), r.stderr
    return r.returncode, [json.loads(line) for line in r.stdout.splitlines()]


def blob(path: Path) -> str:
    """The git blob id of the file's bytes."""
    data = path.read_bytes()
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def head(repo: Path) -> str:
    """The commit HEAD of `repo` names."""
    return subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, capture_output=True, text=True,
                          check=True).stdout.strip()


def refused(repo: Path, s) -> str:
    """The error of the one slot line `s`, which must be refused."""
    code, (out,) = call(repo, s)
    assert code == 1 and list(out) == ["error"] and "\n" not in out["error"], out
    return out["error"]


# --- resolved ----------------------------------------------------------------------------------

@pytest.mark.parametrize("asked, value, text, col, row", [
    (slot(fmt=".2f"), 0.2084917, "0.21", "edge", "case=dev"),
    (slot(), 0.2084917, "0.2084917", "edge", "case=dev"),
    (slot("count"), 12, "12", "count", "case=dev"),
    (slot(file="results/t.tsv", fmt=".1f"), 0.25, "0.2", "edge", "case=dev"),
    (slot("pet.sobp", "results/b.json", tag="dev", fmt=".1f"), 2.6011, "2.6", "pet.sobp", "tag=dev"),
    (slot("n", "results/b.json", where="tag:dev"), 7, "7", "n", "tag=dev"),
    (slot("n", "results/c.json", tag="dev", rows="data.rows"), 9, "9", "n", "tag=dev, rows=data.rows"),
], ids=["csv-fmt", "csv-own-text", "csv-int", "tsv", "json-tag", "json-where", "json-rows-key"])
def test_a_slot_resolves(tmp_path, asked, value, text, col, row):
    repo = project(tmp_path)
    code, (out,) = call(repo, asked)
    assert code == 0, out
    assert out == {"value": value, "text": text, "file": asked["file"], "commit": head(repo),
                   "blob": blob(repo / asked["file"]), "col": col, "row": row}
    assert type(out["value"]) is type(value)


def test_a_word_cell_without_fmt_resolves(tmp_path):
    code, (out,) = call(project(tmp_path), slot("word"))
    assert code == 0, out
    assert out["value"] == "LYSO" and out["text"] == "LYSO"


def test_a_word_cell_with_fmt_is_refused(tmp_path):
    assert "not a number" in refused(project(tmp_path), slot("word", fmt=".2f"))


# --- refused: the file -------------------------------------------------------------------------

def test_an_untracked_file_is_refused(tmp_path):
    repo = project(tmp_path)
    (repo / "results/new.csv").write_text(CSV)
    assert "not tracked" in refused(repo, slot(file="results/new.csv"))


@pytest.mark.parametrize("stage", [False, True], ids=["unstaged", "staged"])
def test_a_file_with_uncommitted_changes_is_refused(tmp_path, stage):
    repo = project(tmp_path)
    (repo / "results/a.csv").write_text(CSV.replace("0.2084917", "0.9"))
    if stage:
        git(repo, "add", "-A")
    assert "uncommitted" in refused(repo, slot())


def test_a_change_git_status_is_told_to_ignore_is_refused(tmp_path):
    repo = project(tmp_path)
    git(repo, "update-index", "--assume-unchanged", "results/a.csv")
    (repo / "results/a.csv").write_text(CSV.replace("0.2084917", "0.9"))
    assert "uncommitted" in refused(repo, slot())


@pytest.mark.parametrize("kind", ["relative", "absolute", "link"])
def test_a_path_outside_the_project_is_refused(tmp_path, kind):
    repo = project(tmp_path)
    (tmp_path / "out.csv").write_text(CSV)
    if kind == "link":
        (repo / "results/l.csv").symlink_to(tmp_path / "out.csv")
        commit(repo)
    file = {"relative": "../out.csv", "absolute": str(tmp_path / "out.csv"), "link": "results/l.csv"}[kind]
    assert "inside the project" in refused(repo, slot(file=file))


def test_a_link_reports_the_file_that_holds_the_numbers(tmp_path):
    repo = project(tmp_path)
    (repo / "results/l.csv").symlink_to("a.csv")
    commit(repo)
    code, (out,) = call(repo, slot(file="results/l.csv"))
    assert code == 0, out
    assert out["file"] == "results/a.csv" and out["blob"] == blob(repo / "results/a.csv")


def test_a_nested_repository_reports_its_own_commit(tmp_path):
    repo = project(tmp_path)
    inner = repo / "inner"
    inner.mkdir()
    (inner / "n.csv").write_text(TSV.replace("\t", ","))
    git(inner, "init", "-q", "-b", "main")
    commit(inner, "inner data")
    code, (out, outer) = call(repo, slot(file="inner/n.csv"), slot())
    assert code == 0, out
    assert out["commit"] == head(inner) != head(repo) == outer["commit"]
    assert out["file"] == "inner/n.csv" and out["blob"] == blob(inner / "n.csv")


# --- refused: the row, the cell, the format ----------------------------------------------------

def test_no_matching_row_is_refused(tmp_path):
    assert "matches no row" in refused(project(tmp_path), slot(where="case:absent"))


def test_several_matching_rows_are_refused(tmp_path):
    assert "matches 2 rows" in refused(project(tmp_path), slot(where="case:two"))


@pytest.mark.parametrize("col, file", [
    ("blank", "results/a.csv"), ("pad", "results/a.csv"), ("bad", "results/a.csv"), ("worse", "results/a.csv"),
    ("nan", "results/b.json"), ("none", "results/b.json"), ("flag", "results/b.json")])
@pytest.mark.parametrize("fmt", [None, ".2f"])
def test_a_cell_with_no_value_is_refused(tmp_path, col, file, fmt):
    selector = {"tag": "dev"} if file.endswith("json") else {}
    assert refused(project(tmp_path), slot(col, file, fmt=fmt, **selector))


def test_a_number_too_large_to_be_finite_is_refused(tmp_path):
    repo = project(tmp_path)
    (repo / "results/a.csv").write_text("case,edge\ndev,1e400\n")
    commit(repo)
    assert "no value" in refused(repo, slot())


@pytest.mark.parametrize("col, fmt", [("edge", "d"), ("edge", "08.2f"), ("edge", "x"), ("edge", "")])
def test_a_format_that_does_not_fit_is_refused(tmp_path, col, fmt):
    assert refused(project(tmp_path), {**slot(col), "fmt": fmt})


def test_a_json_float_without_fmt_is_refused(tmp_path):
    assert "needs fmt" in refused(project(tmp_path), slot("pet.sobp", "results/b.json", tag="dev"))


@pytest.mark.parametrize("asked, said", [
    ({**slot(), "column": "edge"}, "unknown key 'column'"),
    ({"slot": "{x}", "col": "edge", "where": "case:dev"}, "no 'file'"),
    ({"slot": "{x}", "file": "results/a.csv", "where": "case:dev"}, "no 'col'"),
    ({"file": "results/a.csv", "col": "edge"}, "no row selector"),
    ({"file": "results/a.csv", "col": "edge", "rows": "3"}, "no row selector"),
    (slot(where="case"), "COL:VALUE"),
    (slot(where="case:dev", tag="dev"), "not both"),
    ("not json", "not a JSON object"),
    ("[1]", "not a JSON object"),
    ("", "not a JSON object"),
])
def test_a_bad_slot_line_is_refused(tmp_path, asked, said):
    assert said in refused(project(tmp_path), asked)


# --- where on JSON cells, and the slot's own words ---------------------------------------------

def typed_cells(tmp_path: Path, rows: list) -> Path:
    """A project that also holds `rows` as results/w.json."""
    repo = project(tmp_path)
    (repo / "results/w.json").write_text(json.dumps(rows))
    commit(repo)
    return repo


@pytest.mark.parametrize("cell, where", [(200, "k:200"), (True, "k:true"), (False, "k:false"), (0.5, "k:0.5"),
                                         ("200", "k:200")],
                         ids=["int", "true", "false", "float", "string-as-before"])
def test_where_matches_a_json_cell_by_its_json_text(tmp_path, cell, where):
    repo = typed_cells(tmp_path, [{"k": cell, "n": 3}, {"k": "other", "n": 4}])
    code, (out,) = call(repo, slot("n", "results/w.json", where=where))
    assert code == 0, out
    assert out["value"] == 3


@pytest.mark.parametrize("cell, where", [(200, "k:200.0"), (True, "k:True"), (True, "k:1"), (1, "k:true")])
def test_where_with_another_json_text_matches_no_row(tmp_path, cell, where):
    repo = typed_cells(tmp_path, [{"k": cell, "n": 3}])
    assert "matches no row" in refused(repo, slot("n", "results/w.json", where=where))


@pytest.mark.parametrize("asked", [
    slot(fmt="08.2f"), slot(fmt="x"), slot(fmt="d"), slot("word", fmt=".2f"),
    slot("pet.sobp", "results/b.json", tag="dev"), slot("pet.sobp", "results/b.json", tag="dev", fmt="d"),
], ids=["width", "type", "int-of-text", "word", "float-without", "int-of-float"])
def test_an_error_calls_it_fmt(tmp_path, asked):
    said = refused(project(tmp_path), asked)
    assert "fmt" in said and "format" not in said, said


# --- the whole call ----------------------------------------------------------------------------

def test_order_is_kept_and_one_bad_line_exits_one(tmp_path):
    code, out = call(project(tmp_path), slot("count"), "junk", slot("word"), slot(where="case:absent"), slot(fmt=".2f"))
    assert code == 1
    assert [o.get("text", "error") for o in out] == ["12", "error", "LYSO", "error", "0.21"]


def test_git_is_called_per_file_not_per_slot_and_fifty_slots_are_quick(tmp_path):
    repo = project(tmp_path)
    shim, log = tmp_path / "bin", tmp_path / "git.log"
    shim.mkdir()
    (shim / "git").write_text(f'#!/bin/sh\necho "$@" >> "{log}"\nexec "{shutil.which("git")}" "$@"\n')
    (shim / "git").chmod(0o755)
    env = {"PATH": f"{shim}{os.pathsep}{os.environ['PATH']}"}
    assert call(repo, slot(), env=env)[0] == 0
    once = len(log.read_text().splitlines())
    log.write_text("")
    assert call(repo, *[slot()] * 50, env=env)[0] == 0
    assert len(log.read_text().splitlines()) == once > 0
    start = time.monotonic()
    code, out = call(repo, *[slot()] * 50)
    assert time.monotonic() - start < 2 and code == 0 and len(out) == 50
