"""studykit.overview: each refusal, both markers and confirm, on small projects in a temporary git repository.
Every expected value is written by hand; hashes are recomputed here from their documented definition."""
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import studykit

SRC = str(Path(studykit.__file__).resolve().parents[1])

CLAUDE = """# Project

## Objective
Objective: a model.
Measures: lower edge error (mm); lower dose error; lower ion-count error.
Done: never.

## Other
Measures: not this one; nor this.
"""

TOML = """# comment kept: values_hash = "not this"
[overview]
title = "Edge study"
not_shown = ["ion-count"]

[values]
edge = { file = "results/a.csv", where = { case = "dev" }, column = "edge", format = ".2f" }
dose = { file = "results/b.json", rows = "data.rows", tag = "dev", column = "pet.sobp", format = ".1f" }
old = { cite = "Author et al. 2022", value = "1.7" }

[[section]]
id = "aim"
kind = "aim"
title = "The aim"
text = \"\"\"
Find the dose. A study reports {old} percent.
[[section]]
values_hash = stays as prose
\"\"\"

[[section]]
id = "edge"
kind = "measure"
measure = "edge error"
title = "Far edge"
text = "The far edge is off by {edge} millimetres."

[[section]]
id = "dose"
kind = "measure"
measure = "dose error"
title = "Dose"   # trailing comment
text = 'The dose error is {dose} percent.'
"""

CSV = "case,edge\ndev,0.2084917\nsealed,0.5\n"
ROWS = {"data": {"rows": [{"tag": "dev", "pet": {"sobp": 2.6011}}, {"tag": "sealed", "pet": {"sobp": 9.0}}]}}


def git(repo: Path, *args: str, date: str = "2026-03-04T12:00:00") -> None:
    """Run git in the fixture with a fixed date and author."""
    env = {**os.environ, "GIT_AUTHOR_DATE": date, "GIT_COMMITTER_DATE": date}
    subprocess.run(["git", "-c", "user.name=T", "-c", "user.email=t@example.org", "-c", "commit.gpgsign=false", *args],
                   cwd=repo, env=env, check=True, capture_output=True)


def project(tmp_path: Path, toml: str = TOML, files: dict[str, str] | None = None, claude: str = CLAUDE) -> Path:
    """A committed fixture project."""
    repo = tmp_path / "p"
    repo.mkdir()
    all_files = {"CLAUDE.md": claude, "plan/overview.toml": toml, "results/a.csv": CSV, "results/b.json": json.dumps(ROWS),
                 **(files or {})}
    for rel, text in all_files.items():
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).write_text(text)
    git(repo, "init", "-q", "-b", "main")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "data")
    return repo


def run(repo: Path, *args: str, cwd: Path | None = None) -> subprocess.CompletedProcess:
    """`python -m studykit overview ARGS`, in the fixture unless cwd says otherwise."""
    env = {**os.environ, "PYTHONPATH": SRC, "PYTHONDONTWRITEBYTECODE": "1"}
    return subprocess.run([sys.executable, "-m", "studykit", "overview", *args], cwd=cwd or repo, env=env,
                          capture_output=True, text=True)


def refused(repo: Path, *args: str) -> list[str]:
    """The refusal lines of `check`; fails if it was not refused."""
    r = run(repo, "check", *args)
    assert r.returncode == 1, r.stdout + r.stderr
    assert "Traceback" not in r.stderr, r.stderr
    return r.stderr.strip().splitlines()


def sub(old: str, new: str, text: str = TOML) -> str:
    """`text` with `old`, which it must hold, replaced."""
    assert old in text, old
    return text.replace(old, new)


def hashed(pairs: list[list[str]]) -> str:
    """The values hash of [name, text] pairs, from its definition."""
    return hashlib.sha256(json.dumps(pairs).encode()).hexdigest()[:16]


def confirm_all(repo: Path) -> None:
    """Confirm every section of the fixture."""
    for s in ("aim", "edge", "dose"):
        r = run(repo, "confirm", s)
        assert r.returncode == 0, r.stderr


# --- the good case ---------------------------------------------------------------------------

def test_build_fills_values_dates_and_writes_sources_apart(tmp_path):
    repo = project(tmp_path)
    r = run(repo, "build")
    assert r.returncode == 0, r.stderr
    page = (repo / "plan/overview.html").read_text()
    assert "The far edge is off by 0.21 millimetres." in page
    assert "The dose error is 2.6 percent." in page
    assert "A study reports 1.7 percent." in page
    assert "2026-03-04" in page
    assert "<script" not in page and "results/a.csv" not in page and "Author et al." not in page
    sources = (repo / "plan/overview.sources.md").read_text()
    assert "results/a.csv" in sources and "Author et al. 2022" in sources and "lower ion-count error" in sources


def test_root_argument_works_from_elsewhere(tmp_path):
    repo = project(tmp_path)
    r = run(repo, "check", "--root", str(repo), cwd=tmp_path)
    assert r.returncode == 0, r.stderr


# --- 1: a number typed in prose --------------------------------------------------------------

@pytest.mark.parametrize("typed", ["about 3 mm", "in mm²", "in 3D", "since 2022"])
def test_a_typed_number_is_refused(tmp_path, typed):
    repo = project(tmp_path, sub("Find the dose.", f"Find the dose {typed}."))
    (line,) = refused(repo)
    assert line.startswith("section aim: ") and "typed number" in line


def test_a_typed_number_in_a_title_is_refused(tmp_path):
    (line,) = refused(project(tmp_path, sub('"Edge study"', '"Edge study 2"')))
    assert "title" in line and "typed number" in line


def test_a_placeholder_in_the_page_title_is_refused(tmp_path):
    (line,) = refused(project(tmp_path, sub('"Edge study"', '"Edge {edge}"')))
    assert "[overview] title" in line and "no placeholders" in line


def test_every_problem_is_listed_and_nothing_is_written(tmp_path):
    repo = project(tmp_path, sub('"Far edge"', '"Far edge 1"', sub('column = "edge"', 'column = "nope"')))
    r = run(repo, "build")
    assert r.returncode == 1
    assert len(r.stderr.strip().splitlines()) == 2
    assert not (repo / "plan/overview.html").exists()


# --- 2: result files ---------------------------------------------------------------------------

def test_a_missing_result_file_is_refused(tmp_path):
    (line,) = refused(project(tmp_path, sub("results/a.csv", "results/gone.csv")))
    assert "section edge: entry edge:" in line and "results/gone.csv" in line and "missing" in line


def test_an_untracked_result_file_is_refused(tmp_path):
    repo = project(tmp_path, sub("results/a.csv", "results/new.csv"))
    (repo / "results/new.csv").write_text(CSV)
    (line,) = refused(repo)
    assert "entry edge:" in line and "not tracked by git" in line


# --- 3: rows and columns -----------------------------------------------------------------------

def test_no_matching_row_is_refused(tmp_path):
    (line,) = refused(project(tmp_path, sub('case = "dev"', 'case = "absent"')))
    assert "entry edge:" in line and "matches no row" in line


def test_two_matching_rows_are_refused(tmp_path):
    (line,) = refused(project(tmp_path, files={"results/a.csv": "case,edge\ndev,1\ndev,2\n"}))
    assert "entry edge:" in line and "matches 2 rows" in line


def test_a_missing_column_is_refused(tmp_path):
    (line,) = refused(project(tmp_path, sub('column = "pet.sobp"', 'column = "pet.tail"')))
    assert "section dose: entry dose:" in line and "no column 'pet.tail'" in line


def test_a_missing_selector_column_is_named(tmp_path):
    (line,) = refused(project(tmp_path, sub('case = "dev"', 'cas = "dev"')))
    assert "no column 'cas'" in line


# --- 4: facts ----------------------------------------------------------------------------------

KIT = '[papers.paper1]\nfacts = "facts_mod"\n'
FACTS = r'''from studykit.sources import Facts

F = Facts()


@F
def numbers():
    open("results/a.csv").close()
    return {"edge error": r"$0.21$", "count": r"$3 \times 10$\,mm", "bad": r"\frac{1}{2}"}
'''

PAPER_TOML = """[overview]
title = "Edge study"
not_shown = ["ion-count", "dose error"]

[values]
edge = { fact = "edge error" }
many = { fact = "count" }

[[section]]
id = "aim"
kind = "aim"
title = "The aim"
text = "Ions: {many}."

[[section]]
id = "edge"
kind = "measure"
measure = "edge error"
title = "Far edge"
text = "Off by {edge}."
"""


def paper(tmp_path: Path, toml: str = PAPER_TOML, facts: str = FACTS) -> Path:
    """A fixture paper repository with a facts module."""
    return project(tmp_path, toml, files={"kit.toml": KIT, "facts_mod.py": facts})


def test_facts_are_taken_by_name_and_simple_latex_converted(tmp_path):
    repo = paper(tmp_path)
    r = run(repo, "build")
    assert r.returncode == 0, r.stderr
    page = (repo / "plan/overview.html").read_text()
    assert "Off by 0.21." in page and "Ions: 3 \u00d7 10\u2009mm." in page and "2026-03-04" in page
    r = run(repo, "check", "--root", str(repo), cwd=tmp_path)
    assert r.returncode == 0, r.stderr


def test_an_unknown_fact_is_refused_by_name(tmp_path):
    (line,) = refused(paper(tmp_path, sub('"edge error" }', '"edge eror" }', PAPER_TOML)))
    assert "section edge: entry edge:" in line and "'edge eror'" in line


def test_latex_that_is_not_simple_is_refused(tmp_path):
    (line,) = refused(paper(tmp_path, sub('fact = "count"', 'fact = "bad"', PAPER_TOML)))
    assert "entry many:" in line and "LaTeX" in line


def test_a_raising_holds_guard_is_not_caught(tmp_path):
    repo = paper(tmp_path, facts=FACTS.replace('    open(', '    raise AssertionError("holds: edge not below plan")\n    open('))
    r = run(repo, "check")
    assert r.returncode != 0
    assert "Traceback" in r.stderr and "AssertionError: holds: edge not below plan" in r.stderr


# --- 5: measures -------------------------------------------------------------------------------

def test_a_measure_neither_explained_nor_listed_is_refused(tmp_path):
    (line,) = refused(project(tmp_path, sub('not_shown = ["ion-count"]', "not_shown = []")))
    assert "lower ion-count error" in line and "neither" in line


def test_a_block_naming_no_measure_is_refused(tmp_path):
    lines = refused(project(tmp_path, sub('measure = "dose error"', 'measure = "speed"')))
    assert any(l.startswith("section dose: ") and "'speed'" in l and "no measure" in l for l in lines)


def test_a_name_matching_two_measures_is_refused(tmp_path):
    lines = refused(project(tmp_path, sub('measure = "dose error"', 'measure = "lower"')))
    assert any("section dose: " in l and "3 measures" in l for l in lines)


def test_the_measures_file_can_be_named(tmp_path):
    repo = project(tmp_path, claude="nothing", files={"other.md": CLAUDE})
    assert any("Objective" in l for l in refused(repo))
    r = run(repo, "check", "--claude", "other.md")
    assert r.returncode == 0, r.stderr


def test_an_aim_is_required(tmp_path):
    (line,) = refused(project(tmp_path, sub('kind = "aim"', 'kind = "free"')))
    assert "aim" in line


# --- 6: forbidden text -------------------------------------------------------------------------

@pytest.mark.parametrize("path", ["/" + "home/x", "/" + "mnt/c", "C:" + "\\\\data", "~" + "/x"])
def test_an_absolute_path_is_refused(tmp_path, path):
    repo = project(tmp_path, sub('value = "1.7"', f'value = "see {path}"'))
    lines = refused(repo)
    assert any(l.startswith("section aim: ") and "forbidden" in l for l in lines), lines


def test_an_absolute_path_in_a_source_line_is_refused(tmp_path):
    lines = refused(project(tmp_path, sub("Author et al. 2022", "/" + "home/x/paper.pdf")))
    assert any("overview.sources.md" in l and "forbidden" in l for l in lines), lines


def test_forbid_argument(tmp_path):
    repo = project(tmp_path)
    (line,) = refused(repo, "--forbid", "nothing-here", "far ed[g]e")
    assert line.startswith("section edge: ") and "far ed[g]e" in line


def test_forbid_from_kit_toml(tmp_path):
    repo = project(tmp_path, files={"kit.toml": '[overview]\nforbid = ["Find the"]\n'})
    (line,) = refused(repo)
    assert line.startswith("section aim: ") and "Find the" in line


# --- 7: a paper repository takes facts and citations only --------------------------------------

def test_a_result_file_in_a_paper_repository_is_refused(tmp_path):
    toml = sub('{ fact = "edge error" }', '{ file = "results/a.csv", tag = "dev", column = "edge" }', PAPER_TOML)
    (line,) = refused(paper(tmp_path, toml))
    assert "section edge: entry edge:" in line and "fact" in line and "result file" in line


# --- markers and confirm -----------------------------------------------------------------------

def test_unconfirmed_blocks_are_marked_and_confirm_clears_them(tmp_path):
    repo = project(tmp_path)
    r = run(repo, "check")
    assert r.returncode == 0 and r.stdout.count("check the wording") == 3, r.stdout
    confirm_all(repo)
    r = run(repo, "check")
    assert r.returncode == 0 and "check the wording" not in r.stdout, r.stdout


def test_a_changed_value_marks_only_its_block(tmp_path):
    repo = project(tmp_path)
    confirm_all(repo)
    (repo / "results/a.csv").write_text("case,edge\ndev,0.31\n")
    r = run(repo, "build")
    assert r.returncode == 0, r.stderr
    assert r.stdout.count("check the wording") == 1 and "section edge" in r.stdout and "values" in r.stdout
    page = (repo / "plan/overview.html").read_text()
    assert page.count('class="check"') == 1
    assert "uncommitted" in page


def test_a_changed_measure_line_marks_its_block(tmp_path):
    repo = project(tmp_path)
    confirm_all(repo)
    (repo / "CLAUDE.md").write_text(CLAUDE.replace("lower edge error (mm)", "lower edge error (cm)"))
    r = run(repo, "check")
    assert r.returncode == 0 and r.stdout.count("check the wording") == 1, r.stdout
    assert "section edge" in r.stdout and "Objective" in r.stdout


def test_confirm_edits_only_that_sections_hash_lines(tmp_path):
    repo = project(tmp_path)
    f = repo / "plan/overview.toml"
    f.write_bytes(TOML.replace("\n", "\r\n").encode())
    assert run(repo, "confirm", "edge").returncode == 0
    objective = hashlib.sha256(b"lower edge error (mm)").hexdigest()[:16]
    added = f'id = "edge"\nvalues_hash = "{hashed([["edge", "0.21"]])}"\nobjective_hash = "{objective}"\n'
    assert f.read_bytes() == sub('id = "edge"\n', added).replace("\n", "\r\n").encode()


def test_confirm_replaces_an_old_hash_and_keeps_its_comment(tmp_path):
    repo = project(tmp_path, sub('title = "Far edge"\n', 'title = "Far edge"\nvalues_hash = "old"  # read on Monday\n'
                                 'objective_hash = \'old\'\n'))
    before = (repo / "plan/overview.toml").read_text()
    assert run(repo, "confirm", "edge").returncode == 0
    objective = hashlib.sha256(b"lower edge error (mm)").hexdigest()[:16]
    want = before.replace('values_hash = "old"', f'values_hash = "{hashed([["edge", "0.21"]])}"')
    want = want.replace("objective_hash = 'old'", f'objective_hash = "{objective}"')
    assert (repo / "plan/overview.toml").read_text() == want


def test_confirm_refuses_an_unknown_section_and_a_broken_project(tmp_path):
    repo = project(tmp_path)
    r = run(repo, "confirm", "nope")
    assert r.returncode == 1 and "no section 'nope'" in r.stderr
    (repo / "results/a.csv").unlink()
    r = run(repo, "confirm", "edge")
    assert r.returncode == 1 and (repo / "plan/overview.toml").read_text() == TOML
