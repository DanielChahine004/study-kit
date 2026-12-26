"""studykit.overview: each refusal, both markers and confirm, on small projects in a temporary git repository.
Every expected value is written by hand; hashes are recomputed here from their documented definition."""
import base64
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
    assert ">Results saved 2026-03-04</p>" in page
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


# === the approved layout: elements ==============================================================

PNG = b"\x89PNG\r\n\x1a\n" + b"first picture"
SVG = b'<svg xmlns="http://www.w3.org/2000/svg" width="4" height="4"/>'
BAR_CSV = "arm,edge\npet,0.25\nplan,1.0\nbig,2.0\n"
LOOK = """[overview]
title = "Look"
lead = "A **lead** line."
not_shown = ["ion-count", "dose error", "edge error"]
colours = { pet = "#d55e00", plan = "#0072b2" }

[values]
pet = { file = "results/bar.csv", where = { arm = "pet" }, column = "edge", format = ".2f" }
plan = { file = "results/bar.csv", where = { arm = "plan" }, column = "edge", format = ".2f" }
big = { file = "results/bar.csv", where = { arm = "big" }, column = "edge", format = ".2f" }

[[section]]
id = "aim"
kind = "aim"
title = "The aim"
"""
BARS = """
[[section.body]]
type = "bars"
title = "Edge error"
unit = " mm"
format = ".1f"
items = [ { label = "Our model", value = "pet", colour = "pet" }, { label = "Plan", value = "plan", colour = "plan" } ]
"""
GROUPED = """
[[section.body]]
type = "bars"
head = true
measures = [ { title = "Edge", unit = " mm", format = ".2f", top = ["plan", "big"] }, { title = "Dose", unit = " %", format = ".1f" } ]
items = [ { label = "Our model", values = ["pet", "plan"], colour = "pet" } ]
"""
TABLE = """
[[section.body]]
type = "table"
head = ["Case", "Edge"]
rows = [ ["Our model", "{pet} mm"] ]
"""
PICTURE = """
[[section.body]]
type = "picture"
file = "figures/a.png"
caption = "A slice."
alt = "a head slice"
"""
FOLD = """
[[section.body]]
type = "fold"
summary = "More here"

[[section.body.body]]
type = "text"
style = "small"
text = "Inside is {big}."
"""
FLOW = """
[[section.body]]
type = "flow"
steps = [ { text = "**In:** a scan.", images = [ { file = "figures/b.svg", alt = "scan", label = "CT" } ] }, { text = "Match." }, { text = "Out." } ]
"""
ALL = BARS + GROUPED + TABLE + PICTURE + FOLD + FLOW


def look(tmp_path: Path, body: str = ALL, top: str = LOOK, files: dict[str, bytes] | None = None) -> Path:
    """A committed project whose aim section has the given elements."""
    repo = project(tmp_path, top + body, files={"results/bar.csv": BAR_CSV})
    for rel, data in {"figures/a.png": PNG, "figures/b.svg": SVG, **(files or {})}.items():
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).write_bytes(data)
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "figures")
    return repo


def built(repo: Path, *args: str) -> str:
    """The page `build` wrote."""
    r = run(repo, "build", *args)
    assert r.returncode == 0, r.stderr
    return (repo / "plan/overview.html").read_text()


def test_the_page_is_the_shell_with_no_script_or_web_load(tmp_path):
    page = built(look(tmp_path))
    assert page.startswith("<!doctype html>") and "color-scheme:light" in page
    assert "<header><h1>Look</h1>" in page and "A <b>lead</b> line." in page
    assert "<h2>1. The aim</h2>" in page
    assert "<script" not in page and 'src="http' not in page and "href=" not in page and "@import" not in page


def test_bars_are_in_true_proportion(tmp_path):
    page = built(look(tmp_path, BARS))
    assert "<h4>Edge error</h4>" in page
    assert 'width:25.0%;background:#d55e00' in page and 'width:100.0%;background:#0072b2' in page
    assert '<span class="v">0.2 mm</span>' in page and '<span class="v">1.0 mm</span>' in page


def test_bars_take_their_top_from_a_value(tmp_path):
    page = built(look(tmp_path, sub('unit = " mm"', 'unit = " mm"\ntop = "big"', BARS)))
    assert "width:12.5%" in page and "width:50.0%" in page


def test_grouped_bars_have_one_scale_per_measure(tmp_path):
    page = built(look(tmp_path, GROUPED))
    assert "<span>Edge</span>" in page and "<span>Dose</span>" in page
    assert "width:12.5%" in page and "width:100.0%" in page          # 0.25 of 2.0; 1.0 of 1.0
    assert '<span class="v">0.25 mm</span>' in page and '<span class="v">1.0 %</span>' in page


def test_table_fold_and_flow_are_rendered(tmp_path):
    page = built(look(tmp_path, TABLE + FOLD + FLOW))
    assert "<th>Case</th>" in page and "<td>0.25 mm</td>" in page
    assert "<details><summary>More here</summary>" in page and '<p class="s">Inside is 2.00.</p>' in page
    assert '<ol class="flow">' in page and '<li class="in">' in page and '<li class="st">' in page and '<li class="out">' in page
    assert '<li class="st">1. Match.</li>' in page                       # the tool numbers the middle steps
    assert "<b>In:</b> a scan." in page and "data:image/svg+xml;base64," + base64.b64encode(SVG).decode() in page


def test_a_picture_is_embedded_with_caption_and_alt(tmp_path):
    repo = look(tmp_path, PICTURE)
    page = built(repo)
    assert 'src="data:image/png;base64,' + base64.b64encode(PNG).decode() + '"' in page
    assert 'alt="a head slice"' in page and "A slice." in page
    assert "figures/a.png" not in page and "figures/a.png" in (repo / "plan/overview.sources.md").read_text()


def test_two_half_pictures_sit_side_by_side(tmp_path):
    half = sub('type = "picture"', 'type = "picture"\nhalf = true', PICTURE)
    page = built(look(tmp_path, half + half))
    assert page.count('<div class="pair">') == 1 and page.count("<b>A slice.</b>") == 2


@pytest.mark.parametrize("key", ["caption", "alt"])
def test_a_picture_without_caption_or_alt_is_refused(tmp_path, key):
    body = "\n".join(l for l in PICTURE.split("\n") if not l.startswith(key))
    lines = refused(look(tmp_path, body))
    assert any("section aim: " in l and repr(key) in l for l in lines), lines


def test_an_untracked_picture_is_refused_unless_a_tracked_script_produced_it(tmp_path):
    body = sub("figures/a.png", "figures/new.png", PICTURE)
    repo = look(tmp_path, body, files={"make.py": b"# makes the figure\n"})
    (repo / "figures/new.png").write_bytes(PNG)
    (line,) = refused(repo)
    assert "figures/new.png" in line and "not tracked by git" in line
    toml = repo / "plan/overview.toml"
    toml.write_text(toml.read_text() + 'produced_by = "make.py"\n')
    assert "data:image/png" in built(repo)
    toml.write_text(toml.read_text().replace("make.py", "gone.py"))
    (line,) = refused(repo)
    assert "gone.py" in line


def test_a_file_that_is_not_the_picture_it_says_is_refused(tmp_path):
    (line,) = refused(look(tmp_path, PICTURE, files={"figures/a.png": b"not a png"}))
    assert "figures/a.png" in line and "not a PNG" in line


def test_columns_folds_and_the_gap_note(tmp_path):
    more = """
[[section]]
id = "right"
title = "Second"
place = "right"
text = "Right."

[[section]]
id = "later"
title = "Later"
place = "fold"
note = "Kept from {big}."
text = "- one\\n- two"

[[section]]
id = "gap"
title = "Unshown heading"
place = "gap"
text = "**Biggest gap.**"
"""
    page = built(look(tmp_path, BARS + more))
    assert '<div class="grid">' in page and "<h2>2. Second</h2>" in page
    assert "<details><summary>Later" in page and '<ul class="n"><li>one</li><li>two</li></ul>' in page
    assert "Kept from 2.00." in page
    assert '<div class="gap">' in page and "<b>Biggest gap.</b>" in page and "Unshown heading" not in page
    assert page.index("Second") < page.index('class="gap"') < page.index("<summary>Later")


# --- typed numbers in every text-bearing field ---------------------------------------------------

@pytest.mark.parametrize("old,new,body", [
    ('title = "Edge error"', 'title = "Edge error 7"', BARS),
    ('label = "Our model"', 'label = "Our 7"', BARS),
    ('unit = " mm"', 'unit = " x7"', BARS),
    ('title = "Dose"', 'title = "Dose 7"', GROUPED),
    ('unit = " %"', 'unit = " 7"', GROUPED),
    ('label = "Our model"', 'label = "Our 7"', GROUPED),
    ('"Case"', '"Case 7"', TABLE),
    ('"{pet} mm"', '"7 mm"', TABLE),
    ('"A slice."', '"Slice 7."', PICTURE),
    ('"a head slice"', '"slice 7"', PICTURE),
    ('"More here"', '"7 more"', FOLD),
    ('"Inside is {big}."', '"Inside is 7."', FOLD),
    ('"Match."', '"Match 7."', FLOW),
    ('alt = "scan"', 'alt = "scan 7"', FLOW),
    ('label = "CT"', 'label = "CT 7"', FLOW),
])
def test_a_typed_number_in_an_element_is_refused(tmp_path, old, new, body):
    (line,) = refused(look(tmp_path, sub(old, new, body)))
    assert line.startswith("section aim: ") and "typed number" in line


@pytest.mark.parametrize("old,new,where", [
    ('"A **lead** line."', '"Lead 7."', "[overview] lead"),
    ('title = "The aim"\n', 'title = "The aim"\nnote = "As of 7 May."\n', "section aim"),
])
def test_a_typed_number_in_the_lead_or_note_is_refused(tmp_path, old, new, where):
    (line,) = refused(look(tmp_path, BARS, sub(old, new, LOOK)))
    assert line.startswith(where + ": ") and "typed number" in line


def test_a_format_cannot_type_digits(tmp_path):
    (line,) = refused(look(tmp_path, sub('format = ".1f"', 'format = "7>8.1f"', BARS)))
    assert "format" in line


@pytest.mark.parametrize("old,new,said", [
    ('colour = "plan"', 'colour = "other"', "no colour 'other'"),
    ('value = "plan"', 'value = "nope"', "no such entry"),
    ('unit = " mm"', 'unit = " mm"\ntop = "pet"', "above the top"),
])
def test_bad_bars_are_refused(tmp_path, old, new, said):
    lines = refused(look(tmp_path, sub(old, new, BARS)))
    assert any(said in l for l in lines), lines


@pytest.mark.parametrize("cell", ["-1", "word"])
def test_a_bar_needs_a_number_from_zero_up(tmp_path, cell):
    repo = look(tmp_path, BARS)
    (repo / "results/bar.csv").write_text(BAR_CSV.replace("pet,0.25", f"pet,{cell}"))
    toml = repo / "plan/overview.toml"
    toml.write_text(toml.read_text().replace('column = "edge", format = ".2f"', 'column = "edge"'))
    lines = refused(repo)
    assert any("section aim: " in l and "pet" in l and "bar" in l for l in lines), lines


# --- the hashes cover what elements show ---------------------------------------------------------

@pytest.mark.parametrize("body,pairs", [
    (BARS, [["plan", "1.0"], ["pet", "0.2"]]),
    (TABLE, [["pet", "0.25"]]),
    (FOLD, [["big", "2.00"]]),
])
def test_an_elements_values_enter_the_hash(tmp_path, body, pairs):
    repo = look(tmp_path, body)
    assert run(repo, "confirm", "aim").returncode == 0
    assert f'values_hash = "{hashed(sorted(pairs))}"' in (repo / "plan/overview.toml").read_text()
    assert "check the wording" not in run(repo, "check").stdout
    (repo / "results/bar.csv").write_text("arm,edge\npet,0.45\nplan,1.0\nbig,3.0\n")
    assert "its values changed" in run(repo, "check").stdout
    assert '<span class="check">' in built(repo)


def test_a_bar_top_and_a_picture_enter_the_hash(tmp_path):
    repo = look(tmp_path, sub('unit = " mm"', 'unit = " mm"\ntop = "big"', BARS) + PICTURE)
    assert run(repo, "confirm", "aim").returncode == 0
    (repo / "results/bar.csv").write_text(BAR_CSV.replace("big,2.0", "big,3.0"))
    assert "its values changed" in run(repo, "check").stdout
    (repo / "results/bar.csv").write_text(BAR_CSV)
    assert "check the wording" not in run(repo, "check").stdout
    (repo / "figures/a.png").write_bytes(PNG + b"changed")
    assert "its values changed" in run(repo, "check").stdout


def test_confirm_with_elements_keeps_every_other_byte(tmp_path):
    repo = look(tmp_path, FOLD)
    before = (repo / "plan/overview.toml").read_text()
    assert run(repo, "confirm", "aim").returncode == 0
    added = f'id = "aim"\nvalues_hash = "{hashed([["big", "2.00"]])}"\n'
    assert (repo / "plan/overview.toml").read_text() == sub('id = "aim"\n', added, before)


# --- terms ---------------------------------------------------------------------------------------

def test_a_listed_term_is_allowed_and_a_number_still_refused(tmp_path):
    body = '\n[[section.body]]\ntype = "text"\ntext = "A 3D image."\n'
    (line,) = refused(look(tmp_path, body))
    assert "typed number '3D'" in line
    top = sub('title = "Look"', 'title = "Look"\nterms = ["3D"]', LOOK)
    repo = tmp_path / "p"
    (repo / "plan/overview.toml").write_text(top + body)
    assert "A 3D image." in built(repo)
    for typed in ("3 mm", "13D", "3Dx", "3.3D"):
        (repo / "plan/overview.toml").write_text(top + body.replace("3D image", f"3D image of {typed}"))
        (line,) = refused(repo)
        assert "typed number" in line, typed


@pytest.mark.parametrize("term", ["3", "2.1", "3 mm", "5%", "10 MeV", "10MeV", "3mm", "mm 3", "about 2D 5", "word"])
def test_a_term_that_is_a_quantity_is_refused(tmp_path, term):
    top = sub('title = "Look"', f'title = "Look"\nterms = ["{term}"]', LOOK)
    (line,) = refused(look(tmp_path, BARS, top))
    assert "[overview] terms" in line


def test_names_with_digits_are_accepted_as_terms(tmp_path):
    top = sub('title = "Look"', 'title = "Look"\nterms = ["3D", "C-12", "H2O"]', LOOK)
    body = '\n[[section.body]]\ntype = "text"\ntext = "A 3D map of C-12 in H2O."\n'
    assert "A 3D map of C-12 in H2O." in built(look(tmp_path, body, top))


# --- the Objective's measures, beside the blocks that claim them ---------------------------------

def test_check_and_build_list_each_measure_with_its_blocks(tmp_path):
    repo = project(tmp_path)
    want = ["measure: lower edge error (mm): edge", "measure: lower dose error: dose",
            "measure: lower ion-count error: not shown yet"]
    for command in ("check", "build"):
        r = run(repo, command)
        assert r.returncode == 0, r.stderr
        assert [l for l in r.stdout.splitlines() if l.startswith("measure: ")] == want
    sources = (repo / "plan/overview.sources.md").read_text()
    assert all("- " + w.removeprefix("measure: ") in sources for w in want)
    assert "not shown yet" not in (repo / "plan/overview.html").read_text()


def test_a_measure_no_block_claims_is_listed_as_no_block(tmp_path):
    r = run(project(tmp_path, sub('not_shown = ["ion-count"]', "not_shown = []")), "check")
    assert r.returncode == 1
    assert "measure: lower ion-count error: NO BLOCK" in r.stdout.splitlines()


# --- forbidden text and data URIs ----------------------------------------------------------------

def test_data_uri_payloads_are_not_searched(tmp_path):
    data = PNG[:8] + b"x" + base64.b64decode("/" + "home/aa")
    assert "/" + "home/" in base64.b64encode(data).decode()
    repo = look(tmp_path, PICTURE, files={"figures/a.png": data})
    assert "/" + "home/" in built(repo, "--forbid", "iVBOR")
    (line, *_) = refused(repo, "--forbid", "A slic[e]")
    assert line.startswith("section aim: ") and "forbidden" in line


def test_a_data_uri_typed_in_text_is_still_searched(tmp_path):
    body = '\n[[section.body]]\ntype = "text"\ntext = "src=\\"data:image/png;base64,/' + 'home/"\n'
    top = sub('title = "Look"', 'title = "Look"\nterms = ["base64"]', LOOK)
    lines = refused(look(tmp_path, body, top))
    assert any("forbidden" in l for l in lines), lines


# --- values typed by hand ------------------------------------------------------------------------

def test_check_and_build_list_every_typed_value(tmp_path):
    toml = sub('old = { cite = "Author et al. 2022", value = "1.7" }',
               'old = { cite = "Author et al. 2022", value = "1.7" }\nspare = { cite = "A | B", value = "4" }')
    repo = project(tmp_path, toml)
    want = ["typed by hand: 2", "  old = 1.7 (Author et al. 2022)", "  spare = 4 (A | B)"]
    for command in ("check", "build"):
        r = run(repo, command)
        assert r.returncode == 0, r.stderr
        out = r.stdout.splitlines()
        start = out.index("typed by hand: 2")
        assert out[start:start + 3] == want
    sources = (repo / "plan/overview.sources.md").read_text()
    table = ("## Typed by hand: 2\n\n| name | value | cite |\n|---|---|---|\n"
             "| old | 1.7 | Author et al. 2022 |\n| spare | 4 | A \\| B |\n")
    assert table in sources and sources.index("## Typed by hand") == sources.index("## ")
    assert "Typed by hand" not in (repo / "plan/overview.html").read_text()


def test_the_typed_list_is_printed_when_the_build_is_refused(tmp_path):
    r = run(project(tmp_path, sub("Find the dose.", "Find the dose 9.")), "check")
    assert r.returncode == 1
    assert "typed by hand: 1" in r.stdout.splitlines() and "  old = 1.7 (Author et al. 2022)" in r.stdout.splitlines()


# --- a paper repository: facts feed bars and tables ----------------------------------------------

BAR_FACTS = r'''from studykit.sources import Facts

F = Facts()


@F
def numbers():
    open("results/a.csv").close()
    return {"edge error": r"$0.25$", "plan error": r"$1.0$"}
'''

PAPER_LOOK = """[overview]
title = "Edge study"
not_shown = ["ion-count", "dose error"]
colours = { pet = "#d55e00" }

[values]
edge = { fact = "edge error" }
plan = { fact = "plan error" }

[[section]]
id = "aim"
kind = "aim"
title = "The aim"
text = "Find the edge."

[[section]]
id = "edge"
kind = "measure"
measure = "edge error"
title = "Far edge"

[[section.body]]
type = "bars"
unit = " mm"
format = ".2f"
items = [ { label = "Model", value = "edge", colour = "pet" }, { label = "Plan", value = "plan", colour = "pet" } ]

[[section.body]]
type = "table"
head = ["Case", "Edge"]
rows = [ ["Model", "{edge} mm"], ["Plan", "{plan} mm"] ]
"""


def test_facts_feed_bars_and_a_table(tmp_path):
    page = built(paper(tmp_path, PAPER_LOOK, BAR_FACTS))
    assert "width:25.0%" in page and "width:100.0%" in page
    assert '<span class="v">0.25 mm</span>' in page and '<span class="v">1.00 mm</span>' in page
    assert "<td>0.25 mm</td>" in page and "<td>1.0 mm</td>" in page
    assert "Results saved 2026-03-04" in page


def test_a_renamed_fact_behind_bars_is_refused_by_name(tmp_path):
    (line,) = refused(paper(tmp_path, PAPER_LOOK, BAR_FACTS.replace('"plan error"', '"plan-only error"')))
    assert line.startswith("section edge: entry plan:") and "no fact named 'plan error'" in line
