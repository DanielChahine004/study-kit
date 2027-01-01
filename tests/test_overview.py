"""studykit.overview: each refusal, both markers and confirm, on small projects in a temporary git repository.
Every expected value is written by hand; hashes are recomputed here from their documented definition."""
import base64
import hashlib
import html
import importlib.util
import json
import os
import re
import subprocess
import sys
import time
import tomllib
import zlib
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

# the visual every open section of the fixture needs
BOXES = '''

[[section.body]]
type = "flow"
row = true
steps = [{ text = "scan" }, { text = "fit" }, { text = "map" }]
'''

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
""" + BOXES + """

[[section]]
id = "dose"
kind = "measure"
measure = "dose error"
title = "Dose"   # trailing comment
text = 'The dose error is {dose} percent.'""" + BOXES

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


def hashed(repo: Path, section: str, pairs: list[list[str]]) -> str:
    """The values hash of a section, from its definition: its table without the hashes, and [name, text] pairs."""
    data = tomllib.loads((repo / "plan/overview.toml").read_text())
    (table,) = [s for s in data["section"] if s["id"] == section]
    written = {k: v for k, v in table.items() if not k.endswith("_hash")}
    return hashlib.sha256(json.dumps([written, sorted(pairs)], sort_keys=True).encode()).hexdigest()[:16]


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
    assert 'A study reports <span title="Author et al. 2022">1.7</span> percent.' in page
    assert "><span class=\"tool\">Results saved 2026-03-04</span></p>" in page
    assert "<script" not in page and "results/a.csv" not in page
    sources = (repo / "plan/overview.sources.md").read_text()
    assert "results/a.csv" in sources and "Author et al. 2022" in sources and "lower ion-count error" in sources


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
text = "Off by {edge}.\"""" + BOXES


def paper(tmp_path: Path, toml: str = PAPER_TOML, facts: str = FACTS) -> Path:
    """A fixture paper repository with a facts module."""
    return project(tmp_path, toml, files={"kit.toml": KIT, "facts_mod.py": facts})


def test_facts_are_taken_by_name_and_simple_latex_converted(tmp_path):
    repo = paper(tmp_path)
    r = run(repo, "build")
    assert r.returncode == 0, r.stderr
    page = (repo / "plan/overview.html").read_text()
    assert "Off by 0.21." in page and "Ions: 3 \u00d7 10\u2009mm." in page and "2026-03-04" in page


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
    assert r.returncode == 2 and "internal error: AssertionError: holds: edge not below plan" in r.stderr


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
    repo = project(tmp_path, sub("Find the dose.", f"Find the dose in {path}."))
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


# --- 7: a paper repository takes result files, but no typed citations --------------------------

FILE_EDGE = '{ file = "results/a.csv", where = { case = "dev" }, column = "edge", format = ".2f" }'


def test_v1_a_paper_repository_takes_a_result_file(tmp_path):
    repo = paper(tmp_path, sub('{ fact = "edge error" }', FILE_EDGE, PAPER_TOML))
    assert "Off by 0.21." in built(repo) and "results/a.csv" in (repo / "plan/overview.sources.md").read_text()


def test_v1_a_paper_repositorys_file_entry_is_checked_as_elsewhere(tmp_path):
    repo = paper(tmp_path, sub('{ fact = "edge error" }', FILE_EDGE.replace("a.csv", "new.csv"), PAPER_TOML))
    (repo / "results/new.csv").write_text(CSV)
    (line,) = refused(repo)
    assert "entry edge:" in line and "not tracked by git" in line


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
    added = f'id = "edge"\nvalues_hash = "{hashed(repo, "edge", [["edge", "0.21"]])}"\nobjective_hash = "{objective}"\n'
    assert f.read_bytes() == sub('id = "edge"\n', added).replace("\n", "\r\n").encode()


def test_confirm_replaces_an_old_hash_and_keeps_its_comment(tmp_path):
    repo = project(tmp_path, sub('title = "Far edge"\n', 'title = "Far edge"\nvalues_hash = "old"  # read on Monday\n'
                                 'objective_hash = \'old\'\n'))
    before = (repo / "plan/overview.toml").read_text()
    assert run(repo, "confirm", "edge").returncode == 0
    objective = hashlib.sha256(b"lower edge error (mm)").hexdigest()[:16]
    want = before.replace('values_hash = "old"', f'values_hash = "{hashed(repo, "edge", [["edge", "0.21"]])}"')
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

def png(tag: bytes = b"first picture") -> bytes:
    """A whole one-pixel grey PNG that carries `tag` in a text chunk."""
    def chunk(kind: bytes, data: bytes) -> bytes:
        return len(data).to_bytes(4, "big") + kind + data + zlib.crc32(kind + data).to_bytes(4, "big")
    head = (1).to_bytes(4, "big") * 2 + bytes([8, 0, 0, 0, 0])
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", head) + chunk(b"tEXt", b"n\0" + tag) + chunk(b"IDAT", zlib.compress(b"\0\0"))
            + chunk(b"IEND", b""))


PNG = png()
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
    assert page.startswith("<!doctype html>") and "color-scheme:light dark" in page
    assert "<header><h1>Look</h1>" in page and "A <b>lead</b> line." in page
    assert "<h2>1. The aim</h2>" in page
    assert "<script" not in page and 'src="http' not in page and "@import" not in page
    assert re.findall(r'href="([^"]*)"', page) == ["overview.sources.md"]     # the only link: a file beside the page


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
""" + BOXES + """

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
    toml.write_text(toml.read_text().replace('column = "edge", format = ".2f"', 'column = "edge", text = true'))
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
    assert f'values_hash = "{hashed(repo, "aim", pairs)}"' in (repo / "plan/overview.toml").read_text()
    assert "check the wording" not in run(repo, "check").stdout
    (repo / "results/bar.csv").write_text("arm,edge\npet,0.45\nplan,1.0\nbig,3.0\n")
    assert "its text or values changed" in run(repo, "check").stdout
    assert '<span class="check">' in built(repo)


def test_a_bar_top_and_a_picture_enter_the_hash(tmp_path):
    repo = look(tmp_path, sub('unit = " mm"', 'unit = " mm"\ntop = "big"', BARS) + PICTURE)
    assert run(repo, "confirm", "aim").returncode == 0
    (repo / "results/bar.csv").write_text(BAR_CSV.replace("big,2.0", "big,3.0"))
    assert "its text or values changed" in run(repo, "check").stdout
    (repo / "results/bar.csv").write_text(BAR_CSV)
    assert "check the wording" not in run(repo, "check").stdout
    (repo / "figures/a.png").write_bytes(png(b"changed"))
    assert "its text or values changed" in run(repo, "check").stdout


def test_confirm_with_elements_keeps_every_other_byte(tmp_path):
    repo = look(tmp_path, FOLD)
    before = (repo / "plan/overview.toml").read_text()
    assert run(repo, "confirm", "aim").returncode == 0
    added = f'id = "aim"\nvalues_hash = "{hashed(repo, "aim", [["big", "2.00"]])}"\n'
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


@pytest.mark.parametrize("term", ["3", "2.1", "3 mm", "5%", "10 MeV", "10MeV", "3mm", "mm 3", "about 2D 5", "word", "Geant4 11.5"])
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
    want = ['measure "lower edge error (mm)" is shown in section "edge"',
            'measure "lower dose error" is shown in section "dose"', "measure: lower ion-count error: not shown yet"]
    for command in ("check", "build"):
        r = run(repo, command)
        assert r.returncode == 0, r.stderr
        assert [l for l in r.stdout.splitlines() if l.startswith(("measure: ", 'measure "'))] == want
    sources = (repo / "plan/overview.sources.md").read_text()
    listed = ["lower edge error (mm): edge", "lower dose error: dose", "lower ion-count error: not shown yet"]
    assert all("- " + w in sources for w in listed)
    assert "not shown yet" not in (repo / "plan/overview.html").read_text()


def test_a_measure_no_block_claims_is_listed_as_no_block(tmp_path):
    r = run(project(tmp_path, sub('not_shown = ["ion-count"]', "not_shown = []")), "check")
    assert r.returncode == 1
    assert "measure: lower ion-count error: NO BLOCK" in r.stdout.splitlines()


# --- forbidden text and data URIs ----------------------------------------------------------------

def test_data_uri_payloads_are_not_searched(tmp_path):
    payload = base64.b64decode("/" + "home/aa")
    data = next(d for d in (png(b"x" * pad + payload) for pad in range(3)) if "/" + "home/" in base64.b64encode(d).decode())
    repo = look(tmp_path, PICTURE, files={"figures/a.png": data})
    assert "/" + "home/" in built(repo, "--forbid", "iVBOR")
    (line, *_) = refused(repo, "--forbid", "A slic[e]")
    assert line.startswith("section aim: ") and "forbidden" in line


def test_a_data_uri_typed_in_text_is_still_searched(tmp_path):
    body = '\n[[section.body]]\ntype = "text"\ntext = "src=\\"data:image/png;base{n},/' + 'home/"\n'
    top = sub('[values]\n', '[values]\nn = { cite = "a name", value = "64" }\n', LOOK)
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
    table = ("## Typed by hand: 2\n\n| name | value | kind | cite |\n|---|---|---|---|\n"
             "| old | 1.7 | cited (typed by hand) | Author et al. 2022 |\n| spare | 4 | cited (typed by hand) | A \\| B |\n")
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
items = [ { label = "Model", value = "edge", colour = "pet" }, { label = "Plan", value = "plan", colour = "pet" } ]

[[section.body]]
type = "table"
head = ["Case", "Edge"]
rows = [ ["Model", "{edge} mm"], ["Plan", "{plan} mm"] ]
"""


def test_facts_feed_bars_and_a_table(tmp_path):
    page = built(paper(tmp_path, PAPER_LOOK, BAR_FACTS))
    assert "width:25.0%" in page and "width:100.0%" in page
    assert '<span class="v">0.25 mm</span>' in page and '<span class="v">1.0 mm</span>' in page
    assert "<td>0.25 mm</td>" in page and "<td>1.0 mm</td>" in page
    assert "Results saved 2026-03-04" in page


def test_a_renamed_fact_behind_bars_is_refused_by_name(tmp_path):
    (line,) = refused(paper(tmp_path, PAPER_LOOK, BAR_FACTS.replace('"plan error"', '"plan-only error"')))
    assert line.startswith("section edge: entry plan:") and "no fact named 'plan error'" in line


# === the owner's review ==========================================================================

def rows(value: object) -> dict[str, str]:
    """results/b.json with `value` in the column the dose entry reads."""
    return {"results/b.json": json.dumps({"data": {"rows": [{"tag": "dev", "pet": {"sobp": value}}]}})}


# 1: a numeric string is formatted as a number

@pytest.mark.parametrize("cell,spec,said", [("0.2084", ".2", "0.21"), ("12345", ".3", "1.23e+04"), ("2.6", ".2f", "2.60")])
def test_r1_a_json_string_is_formatted_as_a_number(tmp_path, cell, spec, said):
    repo = project(tmp_path, sub('format = ".1f" }\nold', f'format = "{spec}" }}\nold'), files=rows(cell))
    assert f"The dose error is {said} percent." in built(repo)


def test_r1_a_word_with_a_format_is_refused(tmp_path):
    (line,) = refused(project(tmp_path, files=rows("low")))
    assert "entry dose:" in line and "not a number" in line


# 2: no blank, nan, inf or None, whatever the entry

@pytest.mark.parametrize("fact", ['""', '"  "', '"nan"', '"inf"', 'r"$-inf$"', '"None"', 'None'])
def test_r2_a_fact_without_a_value_is_refused(tmp_path, fact):
    lines = refused(paper(tmp_path, facts=FACTS.replace('r"$0.21$"', fact)))
    assert any("entry edge:" in l and "no value" in l for l in lines), lines


@pytest.mark.parametrize("cell", [" ", "NaN", "None"])
def test_r2_a_cell_without_a_value_is_refused(tmp_path, cell):
    repo = project(tmp_path, sub(', format = ".2f"', ""), files={"results/a.csv": f"case,edge\ndev,{cell}\n"})
    lines = refused(repo)
    assert any("entry edge:" in l and "no value" in l for l in lines), lines


# 3: a term is a name

@pytest.mark.parametrize("term", ["0.21-mm", "3-mm", "0.21millimetres", "7percent", "~3mm", "±0.21mm", "<3mm",
                                  "p0.05", "2x10", "n5", "5D"])
def test_r3_a_quantity_dressed_as_a_term_is_refused(tmp_path, term):
    top = sub('title = "Look"', f'title = "Look"\nterms = ["{term}"]', LOOK)
    (line,) = refused(look(tmp_path, BARS, top))
    assert "[overview] terms" in line


def test_r3_names_are_still_terms(tmp_path):
    names = ["3D", "C-12", "H2O", "Geant4", "F-18", "4D-CT", "CO2"]
    top = sub('title = "Look"', f'title = "Look"\nterms = {json.dumps(names)}', LOOK)
    body = f'\n[[section.body]]\ntype = "text"\ntext = "Names: {" ".join(names)}."\n'
    assert f"Names: {' '.join(names)}." in built(look(tmp_path, body, top))


# 4: cite is one number; dates have their own entry

OLD = 'old = { cite = "Author et al. 2022", value = "1.7" }'


@pytest.mark.parametrize("value", ["our own error of 0.21 mm, 95", "67, 194001", "1.7 to 2", "about 3", "26 Dec",
                                   "2026-12-26", "26 December 2026"])
def test_r4_a_cite_value_is_one_number(tmp_path, value):
    lines = refused(project(tmp_path, sub('value = "1.7"', f'value = "{value}"')))
    assert any("entry old:" in l and "one number" in l for l in lines), lines


@pytest.mark.parametrize("value", ["1.7", "-0.3 mm", "95 %", "1,234 MeV/u", "3 mm²", "2022"])
def test_r4_one_number_with_a_unit_is_cited_with_its_source_as_a_title(tmp_path, value):
    page = built(project(tmp_path, sub('value = "1.7"', f'value = "{value}"')))
    assert f'A study reports <span title="Author et al. 2022">{value}</span> percent.' in page


def test_r4_a_paper_repository_takes_no_cite(tmp_path):
    toml = sub('many = { fact = "count" }', 'many = { cite = "x", value = "3" }', PAPER_TOML)
    (line,) = refused(paper(tmp_path, toml))
    assert "entry many:" in line and "takes no cite" in line


@pytest.mark.parametrize("style,said", [("", "6 Dec 2026"), (', style = "day-month"', "6 Dec")])
def test_r4_a_date_entry(tmp_path, style, said):
    repo = project(tmp_path, sub(OLD, f'old = {{ date = "2026-12-06"{style} }}'))
    assert f"A study reports {said} percent." in built(repo)
    r = run(repo, "check")
    assert f"  old = {said} (date 2026-12-06)" in r.stdout.splitlines() and "typed by hand: 1" in r.stdout


@pytest.mark.parametrize("entry", ['date = "2026-02-30"', 'date = "26 Dec 2026"', 'date = "20261226"',
                                   'date = "2026-12-26", style = "month"'])
def test_r4_a_bad_date_is_refused(tmp_path, entry):
    lines = refused(project(tmp_path, sub(OLD, f"old = {{ {entry} }}")))
    assert any("entry old:" in l for l in lines), lines


# 5: symlinks

def test_r5_a_link_to_an_ignored_file_is_refused(tmp_path):
    repo = project(tmp_path, sub("results/a.csv", "results/l.csv"), files={".gitignore": "secret.csv\n"})
    (repo / "secret.csv").write_text(CSV)
    os.symlink("../secret.csv", repo / "results/l.csv")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "link")
    (line,) = refused(repo)
    assert "results/l.csv" in line and "not tracked by git" in line


def test_r5_a_link_to_a_tracked_file_shows_that_files_changes(tmp_path):
    repo = project(tmp_path, sub("results/a.csv", "results/l.csv"))
    os.symlink("a.csv", repo / "results/l.csv")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "link")
    (repo / "results/a.csv").write_text(CSV.replace("0.2084917", "0.3"))
    assert "uncommitted" in built(repo)


# 6: edited facts code

def test_r6_uncommitted_facts_code_is_flagged(tmp_path):
    repo = paper(tmp_path)
    (repo / "facts_mod.py").write_text(FACTS.replace("$0.21$", "$0.77$"))
    page = built(repo)
    assert "Off by 0.77." in page and "uncommitted changes" in page


# 7: absolute paths

@pytest.mark.parametrize("path", ["/Us" "ers/bob/x", "/tm" "p/x", "/ro" "ot/x", "/op" "t/x", "/scra" "tch/x",
                                  "D:" "\\\\data", "C:" "/Users/bob", "\\\\\\\\host\\\\share", "~bob" "/x",
                                  "file:" "///x", "(/va" "r/log)", "--out=/sr" "v/x"])
def test_r7_any_absolute_path_is_refused(tmp_path, path):
    lines = refused(project(tmp_path, sub("Find the dose.", f"Find the dose. See {path} there.")))
    assert any(l.startswith("section aim: ") and "forbidden" in l for l in lines), lines


def test_r7_ratios_and_web_addresses_are_not_paths(tmp_path):
    said = "Dose/range and/or a %/min rate, m/s, at https://example.org/a/b and example.org/c/d, not //x."
    assert said in built(project(tmp_path, sub("Find the dose.", said)))


def test_r7_a_path_inside_an_svg_is_refused(tmp_path):
    svg = b'<svg xmlns="http://www.w3.org/2000/svg"><!-- /ho' b'me/bob/x --></svg>'
    (line,) = refused(look(tmp_path, sub("a.png", "b.svg", PICTURE), files={"figures/b.svg": svg}))
    assert "forbidden" in line and "figures/b.svg" in line


def test_r7_a_plotting_librarys_svg_is_accepted(tmp_path):
    svg = (b'<?xml version="1.0"?><!DOCTYPE svg PUBLIC "-//W3C//DTD SVG 1.1//EN" "http://www.w3.org/Graphics/DTD/svg11.dtd">'
           b'<svg xmlns="http://www.w3.org/2000/svg"><!-- made (https://matplotlib.org/) --><g><path d="M 1 2 L 3 4" /></g></svg>')
    assert "data:image/svg+xml" in built(look(tmp_path, sub("a.png", "b.svg", PICTURE), files={"figures/b.svg": svg}))


# 8: the hash covers the wording's own placeholders

def test_r8_swapped_placeholders_are_marked(tmp_path):
    repo = project(tmp_path, sub('text = "The far edge is off by {edge} millimetres."',
                                 'text = "Edge {edge}, study {old}: lower."'))
    confirm_all(repo)
    f = repo / "plan/overview.toml"
    f.write_text(f.read_text().replace("Edge {edge}, study {old}", "Edge {old}, study {edge}"))
    r = run(repo, "check")
    assert "check the wording: section edge: its text or values changed" in r.stdout.splitlines(), r.stdout


# 9: produced_by is a script

@pytest.mark.parametrize("maker,mode,ok", [("make.py", 0o644, True), ("make.R", 0o644, True), ("maker", 0o755, True),
                                           ("notes.md", 0o644, False), ("maker", 0o644, False)])
def test_r9_produced_by_needs_a_script(tmp_path, maker, mode, ok):
    repo = look(tmp_path, sub("a.png", "new.png", PICTURE) + f'produced_by = "{maker}"\n', files={maker: b"x\n"})
    (repo / maker).chmod(mode)
    (repo / "figures/new.png").write_bytes(PNG)
    if ok:
        assert "data:image/png" in built(repo)
    else:
        (line,) = refused(repo)
        assert "not a script" in line


# 10: markup in any text is shown, never run; no file outside the project is read

X = '<script>x</script>"&'
ESC = "&lt;script&gt;x&lt;/script&gt;&quot;&amp;"
TX = X.replace('"', '\\"')
EVERY = [
    ('"Look"', LOOK), ('"A **lead** line."', LOOK), ('"The aim"', LOOK),
    ('"Edge error"', BARS), ('" mm"', BARS), ('"PET model"', BARS),
    ('"Edge"', GROUPED), ('"Case"', TABLE), ('"{pet} mm"', TABLE),
    ('"A slice."', PICTURE), ('"a head slice"', PICTURE),
    ('"More here"', FOLD), ('"Inside is {big}."', FOLD),
    ('"Match."', FLOW), ('"scan"', FLOW), ('"CT"', FLOW),
]


@pytest.mark.parametrize("old,where", EVERY, ids=[o for o, _ in EVERY])
def test_r10_markup_is_escaped_in_every_text(tmp_path, old, where):
    old = old.replace("PET model", "Our model")
    top, body = (sub(old, f'"{TX}"', LOOK), BARS) if where is LOOK else (LOOK, sub(old, f'"{TX}"', where))
    page = built(look(tmp_path, body, top))
    assert "<script" not in page and ESC in page


@pytest.mark.parametrize("extra", [
    f'note = "{TX}"\ntext = "Words."\n',
    'text = "- {a}"\n'.format(a=TX),
    'place = "fold"\ntext = "Words."\n',
    'place = "gap"\ntext = "{a}"\n'.format(a=TX),
])
def test_r10_markup_is_escaped_in_section_fields(tmp_path, extra):
    title = TX if 'place = "fold"' in extra else "Other"
    page = built(look(tmp_path, BARS + f'\n[[section]]\nid = "o"\ntitle = "{title}"\n{extra}' + BOXES))
    assert "<script" not in page and ESC in page


def test_r10_a_citation_is_escaped_in_its_title(tmp_path):
    page = built(project(tmp_path, sub('cite = "Author et al. 2022"', f'cite = "{TX}"')))
    assert "<script" not in page and f'<span title="{ESC}">1.7</span>' in page


@pytest.mark.parametrize("how", ["dotdot", "absolute", "link"])
@pytest.mark.parametrize("what", ["result", "picture", "script"])
def test_r10_nothing_outside_the_project_is_read(tmp_path, what, how):
    name, data = {"result": ("o.csv", CSV.encode()), "picture": ("o.png", PNG), "script": ("o.py", b"x\n")}[what]
    (tmp_path / name).write_bytes(data)
    rel = {"dotdot": f"../{name}", "absolute": str(tmp_path / name), "link": f"figures/link-{name}"}[how]
    body = {"result": BARS, "picture": sub("figures/a.png", rel, PICTURE),
            "script": sub("a.png", "new.png", PICTURE) + f'produced_by = "{rel}"\n'}[what]
    top = LOOK
    if what == "result":
        top = top.replace('results/bar.csv', rel, 1)
        (tmp_path / name).write_bytes(BAR_CSV.encode())
    repo = look(tmp_path, body, top)
    if how == "link":
        os.symlink(tmp_path / name, repo / rel)
        git(repo, "add", "-A")
    if what == "script":
        (repo / "figures/new.png").write_bytes(PNG)
    lines = refused(repo)
    assert any("inside the project" in l for l in lines), lines


# 11: run from inside the project

def test_r11_there_is_no_root_argument(tmp_path):
    repo = project(tmp_path)
    r = run(repo, "check", "--root", str(repo))
    assert r.returncode == 2 and "--root" in r.stderr


def test_r11_the_command_works_from_a_folder_inside(tmp_path):
    repo = paper(tmp_path)
    (repo / "results").mkdir(exist_ok=True)
    r = run(repo, "check", cwd=repo / "results")
    assert r.returncode == 0, r.stderr


def test_r11_a_second_project_in_one_process_is_refused(tmp_path):
    (tmp_path / "1").mkdir(), (tmp_path / "2").mkdir()
    a, b = paper(tmp_path / "1"), paper(tmp_path / "2")
    code = ("import sys\nfrom pathlib import Path\nfrom studykit import overview as o\n"
            "for p in sys.argv[1:]: o.resolve(Path(p))")
    r = subprocess.run([sys.executable, "-c", code, str(a), str(b)], cwd=a, capture_output=True, text=True,
                       env={**os.environ, "PYTHONPATH": SRC, "PYTHONDONTWRITEBYTECODE": "1"})
    assert r.returncode != 0 and "one project per process" in r.stderr


# smaller

@pytest.mark.parametrize("body", [
    '\n[[section.body]]\ntype = "text"\ntext = " "\n',
    '\n[[section.body]]\ntype = "table"\nhead = []\nrows = []\n',
    '\n[[section.body]]\ntype = "table"\nhead = ["a"]\nrows = []\n',
    '\n[[section.body]]\ntype = "flow"\nsteps = []\n',
    '\n[[section.body]]\ntype = "fold"\nsummary = "s"\nbody = []\n',
    'text = ""\n',
])
def test_r12_an_empty_element_is_refused(tmp_path, body):
    (line,) = refused(look(tmp_path, body))
    assert line.startswith("section aim: ") and "empty" in line


def test_r13_a_fact_takes_no_format(tmp_path):
    body = sub('unit = " mm"\n', 'unit = " mm"\nformat = ".4f"\n', PAPER_LOOK)
    lines = refused(paper(tmp_path, body, BAR_FACTS))
    assert any("shown as given" in l for l in lines), lines


# === the paper repository trial ==================================================================

# 2: a number quoted from the Objective

QUOTED = CLAUDE.replace("Done: never.", "Constraints: 7.3 % sensitivity, error under 10.8 mm, C-12 beams, 5% of dose.\nDone: never.")


def quoting(tmp_path: Path, text: str) -> Path:
    toml = sub(OLD, f'old = {{ objective = "{text}" }}')
    return project(tmp_path, toml, claude=QUOTED)


@pytest.mark.parametrize("text", ["7.3 %", "10.8 mm", "5%"])
def test_v2_a_number_quoted_from_the_objective(tmp_path, text):
    repo = quoting(tmp_path, text)
    assert f"A study reports {text} percent." in built(repo)
    sources = (repo / "plan/overview.sources.md").read_text()
    assert f"## From the Objective: 1\n\n- `old` = {text}\n" in sources and "## Typed by hand: 0\n" in sources
    assert "typed by hand: 0" in run(repo, "check").stdout


@pytest.mark.parametrize("text", ["0.8 mm", "0.8", "7.3", "10.8", "7.4 %", "3 %", "12", "5", "10", "7", "8 mm"])
def test_v2_a_number_not_in_the_objective_is_refused(tmp_path, text):
    lines = refused(quoting(tmp_path, text))
    assert any("entry old:" in l and "Objective" in l for l in lines), lines


@pytest.mark.parametrize("text", ["error under 10.8 mm", "7.3 %, 10.8 mm"])
def test_v2_only_a_number_with_a_unit_is_quoted(tmp_path, text):
    lines = refused(quoting(tmp_path, text))
    assert any("entry old:" in l and "one number" in l for l in lines), lines


def test_v2_a_paper_repository_quotes_the_objective(tmp_path):
    toml = sub('many = { fact = "count" }', 'many = { objective = "10.8 mm" }', PAPER_TOML)
    repo = project(tmp_path, toml, files={"kit.toml": KIT, "facts_mod.py": FACTS}, claude=QUOTED)
    assert "Ions: 10.8 mm." in built(repo)


def test_v2_changing_the_quoted_text_marks_the_block(tmp_path):
    repo = quoting(tmp_path, "7.3 %")
    confirm_all(repo)
    (repo / "CLAUDE.md").write_text(QUOTED.replace("7.3 %", "7.4 %"))
    f = repo / "plan/overview.toml"
    f.write_text(f.read_text().replace('objective = "7.3 %"', 'objective = "7.4 %"'))
    assert "check the wording: section aim: its text or values changed" in run(repo, "check").stdout.splitlines()


# 3: powers of ten in facts

POWERS = BAR_FACTS.replace('r"$0.25$"', r'r"$3 \times 10^{-5}$"').replace('r"$1.0$"', r'r"$1.2\times10^{-4}$"')


def test_v3_powers_of_ten_are_shown_with_sup_and_measured(tmp_path):
    body = sub('label = "Model"', 'label = "Model at {edge}"', PAPER_LOOK)
    repo = paper(tmp_path, body, POWERS)
    page = built(repo)
    edge, plan = "3 \u00d7 10<sup>\u22125</sup>", "1.2 \u00d7 10<sup>\u22124</sup>"
    assert f'<span class="v">{edge} mm</span>' in page and f'<span class="v">{plan} mm</span>' in page
    assert f"<td>{edge} mm</td>" in page and f'<span class="l">Model at {edge}</span>' in page
    assert "width:25.0%" in page and "width:100.0%" in page
    assert "3 \u00d7 10^\u22125" in (repo / "plan/overview.sources.md").read_text()


@pytest.mark.parametrize("latex,said", [(r"10^{-5}", "10<sup>\u22125</sup>"), (r"$10^{-5}$", "10<sup>\u22125</sup>"),
                                        (r"3 \times 10^{-5}", "3 \u00d7 10<sup>\u22125</sup>"),
                                        (r"$1.2\times10^{4}$", "1.2 \u00d7 10<sup>4</sup>")])
def test_v3_each_form_in_text(tmp_path, latex, said):
    assert f"Off by {said}." in built(paper(tmp_path, facts=FACTS.replace("$0.21$", latex)))


@pytest.mark.parametrize("latex", [r"2^{-5}", r"10^{a}", r"x^{2}", r"10^{-5} \pm 1", r"10_{5}"])
def test_v3_other_latex_still_raises(tmp_path, latex):
    (line,) = refused(paper(tmp_path, facts=FACTS.replace("$0.21$", latex)))
    assert "entry edge:" in line and "LaTeX" in line


# 4: a word from a file must be asked for

@pytest.mark.parametrize("cell", ["n/a", "-", "low"])
def test_v4_a_word_cell_needs_text_true(tmp_path, cell):
    toml = sub(', format = ".2f"', "")
    repo = project(tmp_path, toml, files={"results/a.csv": f"case,edge\ndev,{cell}\n"})
    (line,) = refused(repo)
    assert "entry edge:" in line and "text = true" in line
    (repo / "plan/overview.toml").write_text(sub('column = "edge" }', 'column = "edge", text = true }', toml))
    assert f"The far edge is off by {cell} millimetres." in built(repo)


def test_v4_a_number_in_a_text_cell_needs_no_text_key(tmp_path):
    assert "off by 0.2084917 millimetres" in built(project(tmp_path, sub(', format = ".2f"', "")))


# 5: units after a slash, and paths glued to a flag

@pytest.mark.parametrize("said", ["counts /s", "a rate /s.", "dose (/Gy)", "area /cm, say", "per /min, then", "x-ray/CT"])
def test_v5_a_unit_after_a_slash_is_no_path(tmp_path, said):
    top = sub('title = "Edge study"', 'title = "Edge study"\nterms = []')
    assert said in built(project(tmp_path, sub("Find the dose.", f"Find the dose {said}", top)))


@pytest.mark.parametrize("said", ["-I/us" "r/include", "-L/op" "t/x/lib", "-I/us" "r", "in /tm" "p", "in /va" "r.",
                                  "in /s" "/x", "-isystem/scra" "tch/inc"])
def test_v5_a_path_is_still_refused(tmp_path, said):
    lines = refused(project(tmp_path, sub("Find the dose.", f"Find the dose {said}")))
    assert any(l.startswith("section aim: ") and "forbidden" in l for l in lines), lines


# --- sources.md says what kind of source each value has ------------------------------------------

def test_v6_every_value_states_its_kind(tmp_path):
    toml = sub('many = { fact = "count" }', 'many = { objective = "10.8 mm" }\n'
               'row = { file = "results/a.csv", tag = "x", column = "edge", format = ".1f" }\n'
               'day = { date = "2026-12-26" }', PAPER_TOML)
    toml = sub('tag = "x", column', 'where = { case = "dev" }, column', toml)
    toml = sub('text = "Ions: {many}."', 'text = "Ions: {many}, then {row} on {day} here."', toml)
    repo = project(tmp_path, toml, files={"kit.toml": KIT, "facts_mod.py": FACTS}, claude=QUOTED)
    built(repo)
    lines = (repo / "plan/overview.sources.md").read_text().splitlines()
    for name, kind in (("edge", "paper fact"), ("many", "from the Objective"), ("row", "result-file row"), ("day", "date")):
        (line,) = [l for l in lines if l.startswith(f"- `{name}` = ") and "; " in l]
        assert line.split("; ")[1] == kind, line
    assert "| day | 26 Dec 2026 | date | date 2026-12-26 |" in lines


def test_v6_a_cited_value_is_said_to_be_typed(tmp_path):
    repo = project(tmp_path)
    built(repo)
    lines = (repo / "plan/overview.sources.md").read_text().splitlines()
    assert "- `old` = 1.7; cited (typed by hand); Author et al. 2022" in lines
    assert "| old | 1.7 | cited (typed by hand) | Author et al. 2022 |" in lines
    assert any(l.startswith("- `edge` = 0.21; result-file row; ") for l in lines)


# === the owner's second review ===================================================================

# 1: home, mount and user directories are caught anywhere outside a URL

@pytest.mark.parametrize("before", ["\u201c", "</", "//", "\u2014", "@", "+", "!", "\u2018", "x", "."])
@pytest.mark.parametrize("top", ["ho" "me", "mn" "t", "Us" "ers"])
def test_w1_a_home_path_is_caught_after_anything(tmp_path, before, top):
    lines = refused(project(tmp_path, sub("Find the dose.", f"Find the dose {before}/{top}/bob/x now.")))
    assert any(l.startswith("section aim: ") and "forbidden" in l for l in lines), lines


def test_w1_in_alt_text_and_inside_an_svg(tmp_path):
    path = "\u201c/ho" "me/bob/x\u201d"
    (line,) = refused(look(tmp_path, sub('"a head slice"', f'"see {path}"', PICTURE)))
    assert "forbidden" in line
    svg = f"<svg><!-- {path} --></svg>".encode()
    repo = tmp_path / "p"
    (repo / "figures/b.svg").write_bytes(svg)
    git(repo, "add", "-A")
    (repo / "plan/overview.toml").write_text(LOOK + sub("a.png", "b.svg", PICTURE))
    (line,) = refused(repo)
    assert "forbidden" in line and "figures/b.svg" in line


def test_w1_a_web_address_may_hold_these_names(tmp_path):
    said = "See https://example.org/ho" "me/page and http://example.org/a/Us" "ers/x."
    assert said in built(project(tmp_path, sub("Find the dose.", said)))


# 2: a date cannot make a number

RANGE = ('old = { range = ["a", "b"] }\na = { date = "%s" }\nb = { date = "%s" }')


def test_w2_there_is_no_day_style(tmp_path):
    lines = refused(project(tmp_path, sub(OLD, 'old = { date = "2026-01-07", style = "day" }')))
    assert any("entry old:" in l and "style" in l for l in lines), lines


@pytest.mark.parametrize("a,b,said", [("2026-12-22", "2026-12-26", "22 to 26 Dec 2026"),
                                      ("2026-11-27", "2026-12-03", "27 Nov to 3 Dec 2026"),
                                      ("2025-12-27", "2026-01-03", "27 Dec 2025 to 3 Jan 2026")])
def test_w2_a_range_is_built_from_two_date_entries(tmp_path, a, b, said):
    repo = project(tmp_path, sub(OLD, RANGE % (a, b)))
    assert f"A study reports {said} percent." in built(repo)
    assert f"- `old` = {said}; date; date range {a} to {b}" in (repo / "plan/overview.sources.md").read_text()


@pytest.mark.parametrize("entry", ['range = ["a", "a2"]', 'range = ["b", "a"]', 'range = ["a"]', 'range = ["a", "edge"]',
                                   'range = ["a", "old"]'])
def test_w2_a_bad_range_is_refused(tmp_path, entry):
    values = f'old = {{ {entry} }}\na = {{ date = "2026-12-01" }}\nb = {{ date = "2026-12-02" }}'
    lines = refused(project(tmp_path, sub(OLD, values)))
    assert any("entry old:" in l for l in lines), lines


@pytest.mark.parametrize("text", ["{day}.{n}", "{n}.{day}", "{day},{n}", "{n},{day}", "{day}{n}", "{n}{day}", "{day}{day}",
                                  "{day}.{day}", "3.{day}", "{day}.5", "{day},5", "{day}**.**{n}", "{n}.**{day}**"])
def test_w2_a_date_joined_to_a_number_is_refused(tmp_path, text):
    values = OLD + '\nday = { date = "2026-01-07", style = "day-month" }\nn = { cite = "x", value = "21" }'
    toml = sub("Find the dose.", f"Error {text} now.", sub(OLD, values))
    lines = refused(project(tmp_path, toml))
    assert any(l.startswith("section aim: ") and "date" in l for l in lines), lines


@pytest.mark.parametrize("said", ["As of {day}.", "Run on {day}, the rest later.", "Seen ({day}) here.",
                                  "Up to {day}. {n} runs.", "Only {n}, {day} and later."])
def test_w2_punctuation_after_or_before_a_date_is_accepted(tmp_path, said):
    values = OLD + '\nday = { date = "2026-01-07" }\nn = { cite = "x", value = "21" }'
    page = built(project(tmp_path, sub("Find the dose.", said, sub(OLD, values))))
    assert said.split("{day}")[0].split("{n}")[-1] + "7 Jan 2026" + said.split("{day}")[1].split("{n}")[0] in page


def test_w2_a_date_among_words_is_accepted(tmp_path):
    values = OLD + '\nday = { date = "2026-01-07" }'
    page = built(project(tmp_path, sub("Find the dose.", "As of {day}; seen ({day}) here.", sub(OLD, values))))
    assert "As of 7 Jan 2026; seen (7 Jan 2026) here." in page


# 3: the quote is the whole quantity

SECTION = ("Constraints: 7.3 % sens, 10.8 mm, speed 7 m/s, 60 Gy/min, C-12, range 3\u20135 mm, 3 \u00d7 10^4 ions, 1/20 of x, "
           "at 14:30, on 2026-11-26, 10 000 runs, v11.5, ~8 mm, <9 mm, 16 beams, 25 cm.\n- 40 % of dose\nDone: never.")


def objective(tmp_path: Path, text: str) -> Path:
    toml = sub(OLD, f'old = {{ objective = "{text}" }}')
    return project(tmp_path, toml, claude=CLAUDE.replace("Done: never.", SECTION))


@pytest.mark.parametrize("text", ["7 m", "60 Gy", "10", "000", "000 runs", "3", "5 mm", "20", "1", "14", "30", "2026", "11",
                                  "26", "9 mm", "8 mm", "7.3", "4", "12", "25"])
def test_w3_a_fragment_is_refused(tmp_path, text):
    lines = refused(objective(tmp_path, text))
    assert any("entry old:" in l and "Objective" in l for l in lines), lines


@pytest.mark.parametrize("text", ["7.3 %", "10.8 mm", "~8 mm", "<9 mm", "16 beams", "25 cm", "40 %"])
def test_w3_a_whole_quantity_is_quoted(tmp_path, text):
    assert html.escape(text) in built(objective(tmp_path, text))


# 4: an uncommitted or outside Objective

def test_w4_an_uncommitted_objective_is_flagged_where_quoted(tmp_path):
    repo = objective(tmp_path, "10.8 mm")
    assert "uncommitted" not in built(repo)
    f = repo / "CLAUDE.md"
    f.write_text(f.read_text().replace("Done: never.\n", "Done: not yet.\n"))
    page = built(repo)
    assert page.count("(uncommitted changes)") == 1
    assert page.index("The aim") < page.index("(uncommitted changes)") < page.index("Far edge")


@pytest.mark.parametrize("how", ["dotdot", "absolute", "link"])
def test_w4_an_objective_outside_the_project_is_refused(tmp_path, how):
    (tmp_path / "o.md").write_text(CLAUDE)
    repo = project(tmp_path)
    if how == "link":
        os.symlink(tmp_path / "o.md", repo / "o.md")
    name = {"dotdot": "../o.md", "absolute": str(tmp_path / "o.md"), "link": "o.md"}[how]
    r = run(repo, "check", "--claude", name)
    assert r.returncode == 1 and "inside the project" in r.stderr, r.stdout + r.stderr


# 5: accepted terms are shown

def test_w5_every_accepted_term_is_listed(tmp_path):
    top = sub('title = "Edge study"', 'title = "Edge study"\nterms = ["3D", "Error-21"]')
    repo = project(tmp_path, sub("Find the dose.", "Find the 3D dose.", top))
    for command in ("check", "build"):
        out = run(repo, command).stdout.splitlines()
        assert "  term: 3D" in out and "  term: Error-21" in out
    sources = (repo / "plan/overview.sources.md").read_text()
    typed = sources[sources.index("## Typed by hand"):sources.index("## From the Objective")]
    assert "- term `3D`" in typed and "- term `Error-21`" in typed


# 6: a cited value is shown as typed

@pytest.mark.parametrize("new,old", [('pet = { cite = "x", value = "0.2" }', 'pet = { file = "results/bar.csv", where = { arm = "pet" }, column = "edge", format = ".2f" }')])
def test_w6_a_cited_value_takes_no_format(tmp_path, new, old):
    lines = refused(look(tmp_path, BARS, sub(old, new, LOOK)))
    assert any("entry pet" in l and "shown as typed" in l for l in lines), lines
    repo = tmp_path / "p"
    (repo / "plan/overview.toml").write_text(sub(old, new, LOOK) + sub('format = ".1f"\n', "", BARS))
    assert '<span title="x">0.2</span> mm' in built(repo)


def test_w6_nor_does_a_quoted_one(tmp_path):
    top = sub('pet = { file = "results/bar.csv", where = { arm = "pet" }, column = "edge", format = ".2f" }',
              'pet = { objective = "1" }', LOOK)
    repo = look(tmp_path, BARS, top)
    (repo / "CLAUDE.md").write_text(CLAUDE.replace("Done: never.", "Done: 1 day."))
    (repo / "plan/overview.toml").write_text(sub('"1" }', '"1 day" }', top) + BARS)
    lines = refused(repo)
    assert any("entry pet" in l for l in lines), lines


# 7: control characters in any value

@pytest.mark.parametrize("fact", ['"\\x05<b>x"', '"\\x02a\\x04 onx=\\"\\x03"', '"\\x02 1\\x03"'])
def test_w7_a_fact_with_control_characters_is_refused(tmp_path, fact):
    lines = refused(paper(tmp_path, facts=FACTS.replace('r"$0.21$"', fact)))
    assert any("entry edge:" in l and "control character" in l for l in lines), lines


def test_w7_a_cell_with_control_characters_is_refused(tmp_path):
    toml = sub(', format = ".2f"', ", text = true")
    repo = project(tmp_path, toml, files={"results/a.csv": "case,edge\ndev,\x05<b>x\n"})
    lines = refused(repo)
    assert any("entry edge:" in l and "control character" in l for l in lines), lines


# smaller: a cited number is written plainly

@pytest.mark.parametrize("value", ["3 to", "1,23", "1,5", "\u0663 mm", "3 of"])
def test_w8_a_cite_is_one_plain_number(tmp_path, value):
    lines = refused(project(tmp_path, sub('value = "1.7"', f'value = "{value}"')))
    assert any("entry old:" in l and "one number" in l for l in lines), lines


# --- build 7: the word cap -----------------------------------------------------------------------

def words(repo: Path, *args: str) -> dict[str, int]:
    """The counts `check` prints: "visible words: N of CAP", then "  SECTION: n" lines."""
    out = run(repo, "check", *args).stdout.splitlines()
    at = next(i for i, line in enumerate(out) if line.startswith("visible words: "))
    found = {"total": int(out[at].split()[2])}
    for line in out[at + 1:]:
        if not line.startswith("  "):
            break
        name, _, n = line.strip().rpartition(": ")
        found[name] = int(n)
    return found


def test_words_counts_what_shows_before_a_tap(tmp_path):
    body = '''text = 'The dose error is {dose} percent.'

[[section.body]]
type = "fold"
summary = "Show the long part"

[[section.body.body]]
type = "text"
text = "hidden words here never counted"

[[section.body.body]]
type = "fold"
summary = "inner summary unseen"
body = [{ type = "text", text = "also hidden" }]
'''
    body = 'note = "Development runs"\n' + body
    counts = words(project(tmp_path, sub("text = 'The dose error is {dose} percent.'", body)))
    # "3. Dose" (2), the note (2), "The dose error is 2.6 percent." (6), "Show the long part" (4)
    # The row of boxes shows "scan", "1. fit", "map" (4). Not counted: the
    # tool's own "results saved 2026-03-04" and its "check the wording" badge
    assert counts["dose"] == 18, counts
    assert counts["total"] == sum(n for k, n in counts.items() if k != "total"), counts


def test_words_over_the_cap_are_refused_and_folded_ones_are_not(tmp_path):
    many = "word " * 560
    toml = sub("Find the dose.", many)
    r = run(project(tmp_path / "a", toml), "check") if (tmp_path / "a").mkdir() is None else None
    assert r.returncode == 1 and "of 550" in r.stdout, r.stdout + r.stderr
    assert any("550" in l and "visible words" in l for l in r.stderr.splitlines()), r.stderr
    folded = sub('kind = "aim"', 'kind = "aim"\nplace = "fold"', toml)
    (tmp_path / "b").mkdir()
    repo = project(tmp_path / "b", folded)
    assert run(repo, "check").returncode == 0
    assert words(repo)["aim"] < 10


@pytest.mark.parametrize("cap, said", [(20, "visible words"), (900, "may only lower")])
def test_words_kit_toml_may_only_lower_the_cap(tmp_path, cap, said):
    repo = project(tmp_path, files={"kit.toml": f"[overview]\nword_cap = {cap}\n"})
    lines = refused(repo)
    assert any(said in l for l in lines), lines


# --- build 7: the model as a row of boxes ----------------------------------------------------------

def row_flow(*labels: str) -> str:
    """A [[section.body]] flow in a row, one box per label."""
    boxes = ", ".join(f"{{ text = {json.dumps(t)} }}" for t in labels)
    return f'\n\n[[section.body]]\ntype = "flow"\nrow = true\nsteps = [{boxes}]\n'


DOSE = "text = 'The dose error is {dose} percent.'"


def test_row_flow_draws_boxes_in_a_row_and_escapes_them(tmp_path):
    page = built(project(tmp_path, sub(DOSE, DOSE + row_flow("PET <in>", "fit the {dose} model", "dose <map>"))))
    assert '<ol class="flow row">' in page
    assert "fit the 2.6 model" in page and "PET &lt;in&gt;" in page and "dose &lt;map&gt;" in page


@pytest.mark.parametrize("labels, said", [(("a", "b"), "not 2"), (tuple("abcdefg"), "not 7"),
                                          (("a", "one two three four five six seven eight nine", "c"), "9 words")])
def test_row_flow_keeps_its_boxes_few_and_short(tmp_path, labels, said):
    lines = refused(project(tmp_path, sub(DOSE, DOSE + row_flow(*labels))))
    assert any(l.startswith("section dose: ") and said in l for l in lines), lines


def test_row_flow_takes_one_picture_a_box(tmp_path):
    image = '{ file = "f.svg", alt = "a picture" }'
    body = row_flow("a", "b", "c").replace('{ text = "a" }', f'{{ text = "a", images = [{image}, {image}] }}')
    lines = refused(project(tmp_path, sub(DOSE, DOSE + body), {"f.svg": "<svg/>"}))
    assert any("one picture" in l for l in lines), lines


# --- build 7: a visible section needs a visual -----------------------------------------------------

BARE = sub(DOSE + BOXES, DOSE)          # the dose section with words only


def body(element: str) -> str:
    return sub(DOSE + BOXES, DOSE + "\n\n" + element)


@pytest.mark.parametrize("element", [
    "",
    '[[section.body]]\ntype = "flow"\nsteps = [{ text = "a" }, { text = "b" }]\n',
    '[[section.body]]\ntype = "table"\nhead = ["a"]\nrows = [["b"]]\n',
    '[[section.body]]\ntype = "bars"\nhead = true\nmeasures = [{ title = "a" }]\nitems = []\n',
    '[[section.body]]\ntype = "fold"\nsummary = "more"\n'
    'body = [{ type = "flow", row = true, steps = [{ text = "a" }, { text = "b" }, { text = "c" }] }]\n'])
def test_visual_a_visible_section_without_one_is_refused(tmp_path, element):
    lines = refused(project(tmp_path, body(element)))
    assert any(l.startswith("section dose: no picture, chart or drawing outside folds (") and l.endswith(" words)")
               for l in lines), lines


def test_visual_a_flow_with_a_picture_counts(tmp_path):
    element = ('[[section.body]]\ntype = "flow"\nsteps = [{ text = "a", images = [{ file = "f.svg", alt = "x" }] }, '
               '{ text = "b" }]\n')
    r = run(project(tmp_path, body(element), {"f.svg": "<svg/>"}), "check")
    assert r.returncode == 0, r.stderr


def test_visual_a_folded_section_needs_none(tmp_path):
    toml = sub('title = "Dose"', 'place = "fold"\ntitle = "Dose"', BARE)
    assert run(project(tmp_path, toml), "check").returncode == 0


@pytest.mark.parametrize("count, code", [(39, 0), (40, 1)])
def test_visual_a_short_gap_note_needs_none(tmp_path, count, code):
    toml = sub('title = "Dose"', 'place = "gap"\ntitle = "Dose"', BARE)      # a gap shows no title
    toml = sub("The dose error is {dose} percent.", "word " * count, toml)
    r = run(project(tmp_path, toml), "check")
    assert r.returncode == code, r.stdout + r.stderr
    assert f"  dose: {count}\n" in r.stdout


# --- build 7: pictures drawn at build time ---------------------------------------------------------

FIG = '''import json, sys
from pathlib import Path
Path("../ran.txt").write_text(sys.argv[1])      # outside the repository
n = json.load(open("results/d.json"))["n"]
Path(sys.argv[1]).write_text(f'<svg xmlns="http://www.w3.org/2000/svg" width="{n}" height="4"/>')
'''
DRAWN = ('[[section.body]]\ntype = "picture"\ndraw = "scripts/fig.py"\ndata = ["results/d.json"]\nformat = "svg"\n'
         'caption = "A map"\nalt = "a map"\n')


def drawing(tmp_path: Path, script: str = FIG, element: str = DRAWN, **files: str) -> Path:
    return project(tmp_path, body(element), {"scripts/fig.py": script, "results/d.json": '{"n": 7}', **files})


def embedded(page: str) -> str:
    """The first embedded SVG of a page, decoded."""
    return base64.b64decode(page.split("data:image/svg+xml;base64,")[1].split('"')[0]).decode()


def test_draw_build_runs_the_script_and_check_does_not(tmp_path):
    repo = drawing(tmp_path)
    assert run(repo, "check").returncode == 0
    assert not (repo.parent / "ran.txt").exists()
    assert 'width="7"' in embedded(built(repo))
    out = Path((repo.parent / "ran.txt").read_text())
    assert out.suffix == ".svg" and not out.parent.exists() and repo not in out.parents
    said = (repo / "plan/overview.sources.md").read_text()
    assert "drawn by `scripts/fig.py` from `results/d.json`" in said and "not checked" in said
    (repo.parent / "ran.txt").unlink()
    assert run(repo, "check", "--draw").returncode == 0 and (repo.parent / "ran.txt").exists()


def test_draw_makes_a_png_by_default(tmp_path):
    script = f'import sys\nopen(sys.argv[1], "wb").write({PNG!r})\n'
    page = built(drawing(tmp_path, script, DRAWN.replace('format = "svg"\n', "")))
    assert "data:image/png;base64," in page


def test_draw_the_picture_enters_the_hash(tmp_path):
    repo = drawing(tmp_path)
    r = run(repo, "confirm", "dose")
    assert r.returncode == 0, r.stderr
    assert "section dose" not in run(repo, "check", "--draw").stdout.split("check the wording")[-1]
    assert "section dose: has a drawn picture: check --draw compares it" in run(repo, "check").stdout
    (repo / "results/d.json").write_text('{"n": 9}')
    git(repo, "commit", "-qam", "new data", date="2026-05-06T12:00:00")
    assert "section dose: its text or values changed" in run(repo, "check", "--draw").stdout


@pytest.mark.parametrize("changed", ["scripts/fig.py", "results/d.json"])
def test_draw_an_uncommitted_script_or_data_file_is_said(tmp_path, changed):
    repo = drawing(tmp_path)
    (repo / changed).write_text((repo / changed).read_text() + "\n")
    assert "(uncommitted changes)" in built(repo)


@pytest.mark.parametrize("script, said", [
    ('import sys\nsys.exit("no such column")\n', "no such column"),
    ('pass\n', "wrote no picture"),
    ('import sys\nopen(sys.argv[1], "w").write("plain words")\n', "not a PNG, SVG or AVIF"),
    ('import sys\nopen(sys.argv[1], "w").write("<svg><text>/srv/data/x</text></svg>")\n', "forbidden")])
def test_draw_a_failing_script_fails_the_build(tmp_path, script, said):
    r = run(drawing(tmp_path, script), "build")
    assert r.returncode == 1 and said in r.stderr and "Traceback (most recent call last)" not in r.stderr.split(said)[0], r.stderr


def test_draw_a_script_that_hangs_is_stopped(tmp_path, monkeypatch):
    from studykit import overview
    repo = drawing(tmp_path, "import time\ntime.sleep(30)\n")
    monkeypatch.setattr(overview, "DRAW_TIMEOUT", 1)
    with pytest.raises(overview.OverviewError, match="more than 1 s"):
        overview.resolve(repo, draw=True)


@pytest.mark.parametrize("old, new, said", [
    ('draw = "scripts/fig.py"', 'draw = "scripts/new.py"', "not tracked"),
    ('draw = "scripts/fig.py"', 'draw = "../fig.py"', "inside the project"),
    ('draw = "scripts/fig.py"', 'draw = "results/d.json"', "is not a .py"),
    ('data = ["results/d.json"]', 'data = ["results/new.json"]', "not tracked"),
    ('data = ["results/d.json"]', 'data = []', "'data'"),
    ('data = ["results/d.json"]\n', '', "'data'"),
    ('format = "svg"', 'format = "pdf"', "png, svg or avif"),
    ('draw = "scripts/fig.py"', 'file = "f.svg"\ndraw = "scripts/fig.py"', "either 'file' or 'draw'")])
def test_draw_check_validates_without_running(tmp_path, old, new, said):
    repo = drawing(tmp_path, element=sub(old, new, DRAWN), **{"f.svg": "<svg/>"})
    for rel in ("scripts/new.py", "results/new.json"):
        (repo / rel).write_text(FIG)
    lines = refused(repo)
    assert any(l.startswith("section dose: ") and said in l for l in lines), lines
    assert not (repo.parent / "ran.txt").exists()


# --- build 7: compare -------------------------------------------------------------------------------

PAIRS = '''a = { cite = "x", value = "1" }
b = { cite = "x", value = "4" }
c = { cite = "x", value = "2" }
mm = { cite = "x", value = "3 mm" }
cm = { cite = "x", value = "5 cm" }
low = { cite = "x", value = "-1" }
day = { date = "2026-01-07", style = "day-month" }
'''
COMPARE = ('[[section.body]]\ntype = "compare"\ntitle = "Errors"\nseries = ["ours", "theirs"]\nbetter = "lower"\n'
           'items = [{ label = "Edge", value = "a", against = "b", target = "c" }]\n')


def compared(tmp_path: Path, element: str = COMPARE, values: str = PAIRS, claude: str = CLAUDE) -> Path:
    return project(tmp_path, sub(OLD, OLD + "\n" + values, body(element)), claude=claude)


def widths(page: str) -> list[str]:
    return re.findall(r'<i style="width:([\d.]+)%', page)


def test_compare_draws_both_on_one_scale_with_a_tick_at_the_target(tmp_path):
    page = built(compared(tmp_path))
    assert widths(page) == ["25.0", "100.0"]               # 1 and 4 of 4
    assert 'style="left:50.0%"' in page                    # the target 2 of 4
    assert '<div class="tl lower">' in page and ">1</span></span>" in page and ">4</span></span>" in page


def test_compare_states_the_unit_once_in_the_row(tmp_path):
    element = sub('value = "a", against = "b", target = "c"', 'value = "mm", against = "b", unit = "mm"', COMPARE)
    page = built(compared(tmp_path, element))
    assert "(mm)" in page and "3 mm" not in page and page.count("mm)") == 1
    assert widths(page) == ["75.0", "100.0"]


@pytest.mark.parametrize("old, new, said", [
    ('value = "a"', 'value = 1', "'value' must be a str"),
    ('value = "a"', 'value = "1.5"', "no such entry"),
    ('value = "a"', 'value = "day"', "not a number"),
    ('value = "a"', 'value = "low"', "from zero up"),
    ('value = "a", against = "b"', 'value = "mm", against = "cm"', "different units"),
    ('better = "lower"', 'better = "less"', "lower or higher"),
    ('series = ["ours", "theirs"]', 'series = ["ours"]', "two names"),
    ('label = "Edge"', 'label = "Edge of 2 mm"', "typed number"),
    ('items = [{ label = "Edge", value = "a", against = "b", target = "c" }]', 'items = []', "no items")])
def test_compare_refusals(tmp_path, old, new, said):
    lines = refused(compared(tmp_path, sub(old, new, COMPARE)))
    assert any(l.startswith("section dose: ") and said in l for l in lines), lines


def test_compare_escapes_every_string(tmp_path):
    claude = sub("Done: never.", "Constraints: error < 5.\nDone: never.", CLAUDE)
    values = 'a = { cite = "<cite>", value = "1" }\nb = { cite = "x", value = "4" }\nc = { objective = "< 5" }'
    element = ('[[section.body]]\ntype = "compare"\ntitle = "<ttl>"\nseries = ["<ours>", "<theirs>"]\n'
               'items = [{ label = "<label>", value = "a", against = "b", target = "c", unit = "<unit>" }]\n')
    page = built(compared(tmp_path, element, values, claude))
    for word in ("ttl", "ours", "theirs", "label", "cite", "unit"):
        assert f"&lt;{word}&gt;" in page and f"<{word}>" not in page
    assert "&lt; 5" in page and ">< 5" not in page


def test_compare_values_are_in_the_hash(tmp_path):
    repo = compared(tmp_path)
    assert run(repo, "confirm", "dose").returncode == 0
    plan = repo / "plan/overview.toml"
    plan.write_text(sub('b = { cite = "x", value = "4" }', 'b = { cite = "x", value = "8" }', plan.read_text()))
    assert "section dose: its text or values changed" in run(repo, "check").stdout


def test_compare_scales_each_row_by_itself(tmp_path):
    element = sub('target = "c" }', 'target = "c" }, { label = "Dose", value = "mm", against = "c", unit = "mm" }', COMPARE)
    page = built(compared(tmp_path, element))
    assert widths(page) == ["25.0", "100.0", "100.0", "66.7"]          # 1, 4 of 4; 3 mm, 2 of 3
    assert page.count("(mm)") == 1


def test_compare_rows_may_hold_different_units(tmp_path):
    element = sub('target = "c" }', 'target = "c", unit = "cm" }, { label = "Dose", value = "mm", against = "b", unit = "mm" }',
                  COMPARE)
    page = built(compared(tmp_path, element))
    assert "(cm)" in page and "(mm)" in page


def test_a_half_picture_caption_is_escaped(tmp_path):
    element = ('[[section.body]]\ntype = "picture"\nfile = "f.svg"\nhalf = true\ncaption = "<cap>"\nalt = "x"\n')
    assert "<b>&lt;cap&gt;</b>" in built(project(tmp_path, body(element), {"f.svg": "<svg/>"}))


# --- build 7: grid ------------------------------------------------------------------------------------

def grid(extra: str = 'scale = "sequential"\n', file: str = "results/m.json") -> str:
    return f'[[section.body]]\ntype = "grid"\nfile = "{file}"\nalt = "a map"\n{extra}'


def mapped(tmp_path: Path, element: str, data: str = "[[1, 2, 3], [4, 5, 9]]", name: str = "results/m.json") -> Path:
    return project(tmp_path, body(element), {name: data})


def fills(page: str) -> list[str]:
    return re.findall(r'<rect [^>]*fill="(#[0-9a-f]{6})"', page)


def test_grid_draws_a_sequential_map_with_its_ends_and_unit(tmp_path):
    page = built(mapped(tmp_path, grid('scale = "sequential"\nunit = "mm"\ntitle = "Depth"\n')))
    assert len(fills(page)) == 6 and fills(page)[0] == "#440154" and fills(page)[-1] == "#fde725"
    assert re.search(r'<span>1</span>.*<span>9</span> <span>mm</span>', page)
    assert 'aria-label="a map"' in page and "<text" not in page


def test_grid_diverging_is_centred_on_zero(tmp_path):
    page = built(mapped(tmp_path, grid('scale = "diverging"\n'), "[[-1, 0], [2, 4]]"))
    assert fills(page)[1] == "#f7f7f7" and fills(page)[3] == "#b2182b"          # 0 and +4 of +-4
    assert re.search(r"<span>-4</span>.*<span>4</span>", page)


def test_grid_prints_cells_that_are_not_counted_as_words(tmp_path):
    repo = mapped(tmp_path, grid('scale = "sequential"\ncells = true\nformat = ".1f"\n'))
    page = built(repo)
    assert page.count("<text") == 6 and ">9.0</text>" in page
    (tmp_path / "b").mkdir()
    assert words(repo)["dose"] == words(mapped(tmp_path / "b", grid('scale = "sequential"\nformat = ".1f"\n')))["dose"]


def test_grid_reads_rows_and_columns_from_a_row_file(tmp_path):
    data = "y,x,v\nb,q,1\nb,p,2\na,p,4\na,q,3\n"
    element = grid('scale = "sequential"\nrow = "y"\ncolumn = "x"\nvalue = "v"\ncells = true\n', "results/m.csv")
    page = built(mapped(tmp_path, element, data, "results/m.csv"))
    assert re.findall(r">(\d)</text>", page) == ["1", "2", "3", "4"]      # rows b, a and columns q, p, as first seen


def test_grid_reads_an_array_at_a_key(tmp_path):
    page = built(mapped(tmp_path, grid('scale = "sequential"\nkey = "a.b"\n'), '{"a": {"b": [[1, 2]]}}'))
    assert len(fills(page)) == 2


@pytest.mark.parametrize("data, extra, said", [
    ("[[1, 2], [3]]", "", "ragged"),
    ("[]", "", "2-D"),
    ("[1, 2]", "", "2-D"),
    ('[[1, "2"]]', "", "not a number"),
    ("[[1, true]]", "", "not a number"),
    ("[[1, NaN]]", "", "not a number"),
    (json.dumps([[0] * 4097]), "", "4097 cells"),
    (json.dumps([[0] * 101]), "cells = true\n", "101 cells"),
    ("[[1.5, 2]]", "", "needs a format"),
    ("[[1, 2]]", 'format = "08d"\n', "format"),
    ("[[1, 2]]", 'row = "y"\n', "'column'"),
    ("[[1, 2]]", 'colour = "red"\n', "unknown key")])
def test_grid_refusals(tmp_path, data, extra, said):
    lines = refused(mapped(tmp_path, grid('scale = "sequential"\n' + extra), data))
    assert any(l.startswith("section dose: ") and said in l for l in lines), lines


@pytest.mark.parametrize("data, said", [("y,x,v\na,p,1\nb,q,2\n", "ragged"), ("y,x,v\na,p,1\na,p,2\n", "twice"),
                                        ("y,x,v\na,p,n/a\n", "not a number"), ("y,x\na,p\n", "no column 'v'")])
def test_grid_row_file_refusals(tmp_path, data, said):
    element = grid('scale = "sequential"\nrow = "y"\ncolumn = "x"\nvalue = "v"\n', "results/m.csv")
    lines = refused(mapped(tmp_path, element, data, "results/m.csv"))
    assert any(said in l for l in lines), lines


@pytest.mark.parametrize("extra, said", [("", "'scale'"), ('scale = "rainbow"\n', "sequential or diverging")])
def test_grid_needs_a_scale(tmp_path, extra, said):
    lines = refused(mapped(tmp_path, grid(extra)))
    assert any(said in l for l in lines), lines


def test_grid_values_are_in_the_hash_and_the_date(tmp_path):
    repo = mapped(tmp_path, grid())
    assert run(repo, "confirm", "dose").returncode == 0
    assert "results/m.json" in (built(repo) and (repo / "plan/overview.sources.md").read_text())
    (repo / "results/m.json").write_text("[[1, 2, 3], [4, 5, 8]]")
    assert "(uncommitted changes)" in built(repo)
    assert "section dose: its text or values changed" in run(repo, "check").stdout


def test_grid_escapes_every_string():
    from studykit.overview import Cell, Grid
    from studykit.overview_page import render_grid
    out = render_grid(Grid("<ttl>", "<unit>", "<alt>", "<across>", "<down>", "sequential", "<low>", "<high>",
                           ((Cell(0.0, "<cell>"),),), ("<x0>", "<x1>"), ("<y0>", "<y1>")))
    for word in ("ttl", "unit", "alt", "across", "down", "low", "high", "cell", "x0", "x1", "y0", "y1"):
        assert f"&lt;{word}&gt;" in out and f"<{word}>" not in out, word


# --- build 7: compare on a log axis -------------------------------------------------------------------

DECADES = 'a = { cite = "<cite>", value = "1" }\nb = { cite = "x", value = "1000" }\nc = { cite = "x", value = "10" }\nz = { cite = "x", value = "0" }'
LOG = ('[[section.body]]\ntype = "compare"\naxis = "log"\nseries = ["<ours>", "theirs"]\n'
       'items = [{ label = "<label>", value = "a", against = "b", target = "c", unit = "<unit>" }]\n')


def test_log_axis_places_dots_by_decade_and_escapes(tmp_path):
    page = built(compared(tmp_path, LOG, DECADES))
    assert re.findall(r'<circle cx="([\d.]+)"', page) == ["10.0", "290.0"]        # 1 and 1000 on 1 to 1000
    assert '<line class="at" x1="103.3"' in page                                  # the target, one decade of three up
    assert page.count("<text") == 4 and '>10<tspan baseline-shift="super" font-size="7">3</tspan></text>' in page
    for word in ("ours", "label", "unit", "cite"):
        assert f"&lt;{word}&gt;" in page and f"<{word}>" not in page, word
    assert 'class="t"' not in page                                                # dots, no bars


@pytest.mark.parametrize("old, new, said", [('value = "a"', 'value = "z"', "above zero"),
                                            ('axis = "log"', 'axis = "cubic"', "linear or log")])
def test_log_axis_refusals(tmp_path, old, new, said):
    lines = refused(compared(tmp_path, sub(old, new, LOG), DECADES))
    assert any(l.startswith("section dose: ") and said in l for l in lines), lines


def test_log_axis_zero_is_fine_on_a_linear_one(tmp_path):
    element = sub('axis = "log"\n', "", sub('value = "a"', 'value = "z"', LOG))
    assert built(compared(tmp_path, element, DECADES))


def test_grid_prints_no_negative_zero(tmp_path):
    page = built(mapped(tmp_path, grid('scale = "diverging"\ncells = true\nformat = ".1f"\n'), "[[-0.001, 2]]"))
    assert ">0.0</text>" in page and "-0.0<" not in page


# --- build 8: compare units and legends ----------------------------------------------------------------

def from_csv(name: str, fmt: str) -> str:
    return f'{name} = {{ file = "results/v.csv", where = {{ k = "{name}" }}, column = "v", format = "{fmt}" }}\n'


def two_rows(tmp_path: Path, values: str, data: str, element: str) -> Path:
    return project(tmp_path, sub(OLD, OLD + "\n" + values, body(element)), {"results/v.csv": "k,v\n" + data})


ONE_ROW = sub(', target = "c"', "", COMPARE)


def test_compare_a_percent_format_scales_by_a_hundred(tmp_path):
    values = from_csv("a", ".1%") + 'b = { cite = "x", value = "30 %" }\n'
    page = built(two_rows(tmp_path, values, "a,0.21\n", ONE_ROW))
    assert widths(page) == ["70.0", "100.0"]                         # 21 % and 30 % on one scale
    assert page.count("(%)") == 1 and ">21.0</span></span>" not in page and ">21.0</span>" in page


@pytest.mark.parametrize("values, data", [
    (from_csv("a", ".2f") + 'b = { cite = "x", value = "1.7 cm" }\n', "a,0.21\n"),
    (from_csv("a", ".0%") + from_csv("b", ".0f"), "a,0.21\nb,30\n")])
def test_compare_a_unit_is_not_lent_to_a_value_without_one(tmp_path, values, data):
    lines = refused(two_rows(tmp_path, values, data, ONE_ROW))
    assert any("set unit" in l for l in lines), lines


def test_compare_two_blocks_with_the_same_series_print_one_legend(tmp_path):
    block = sub('title = "Errors"\n', "", ONE_ROW)
    assert built(compared(tmp_path, block + "\n" + block)).count('<div class="key">') == 1


def test_compare_blocks_with_other_series_keep_their_legends(tmp_path):
    other = sub('["ours", "theirs"]', '["ours", "plan"]', ONE_ROW)
    assert built(compared(tmp_path, ONE_ROW + "\n" + other)).count('<div class="key">') == 2


# --- build 8: grid axes ---------------------------------------------------------------------------------

ROWFILE = 'scale = "sequential"\nrow = "r"\ncolumn = "c"\nvalue = "v"\ncells = true\nxlabel = "across"\nylabel = "down"\n'


def csv_map(tmp_path: Path, data: str) -> Path:
    return mapped(tmp_path, grid(ROWFILE, "results/m.csv"), "r,c,v\n" + data, "results/m.csv")


def test_grid_sorts_numeric_keys_and_prints_both_axes_ends(tmp_path):
    page = built(csv_map(tmp_path, "10,30,1\n10,10,2\n10,20,3\n5,30,4\n5,20,6\n5,10,5\n"))
    assert re.findall(r">(\d)</text>", page) == ["5", "6", "4", "2", "3", "1"]        # rows 5, 10; columns 10, 20, 30
    assert "down <span>5 &#8211; 10</span> &#8595;" in page and "across <span>10 &#8211; 30</span> &#8594;" in page


def test_grid_keeps_text_keys_in_file_order_and_escapes_the_ends(tmp_path):
    page = built(csv_map(tmp_path, "zed,<p>,1\nzed,q,2\nant,<p>,3\nant,q,4\n"))
    assert re.findall(r">(\d)</text>", page) == ["1", "2", "3", "4"]
    assert "zed &#8211; ant" in page and "&lt;p&gt; &#8211; q" in page


@pytest.mark.parametrize("data, said", [("1,p,1\ntop,p,2\n", "all numbers or all text"),
                                        ("1,p,1\n1.0,p,2\n", "twice")])
def test_grid_key_refusals(tmp_path, data, said):
    lines = refused(csv_map(tmp_path, data))
    assert any(said in l for l in lines), lines


@pytest.mark.parametrize("data", ["[[0.0, 0.0]]", "[[0.01, -0.02]]"])
def test_grid_legend_has_no_negative_zero(tmp_path, data):
    page = built(mapped(tmp_path, grid('scale = "diverging"\nformat = ".1f"\n'), data))
    assert "<span>-0.0</span>" not in page and "<span>0.0</span>" in page


# --- build 8: pictures are whole, hold nothing active, and their words count ---------------------------------

SVG_NS = 'xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink"'
TRACKED = '[[section.body]]\ntype = "picture"\nfile = "f.svg"\ncaption = "A map"\nalt = "a map"\n'


def with_svg(tmp_path: Path, inside: str) -> Path:
    return project(tmp_path, body(TRACKED), {"f.svg": f"<svg {SVG_NS}>{inside}</svg>"})


@pytest.mark.parametrize("data, said", [
    (png()[:8], "cut short"), (png()[:-6], "cut short"), (png() + b"tail", "after IEND"),
    (png()[:-5] + b"\0" + png()[-4:], "CRC"), (png()[:33] + png()[-12:], "no image data")])
def test_picture_a_broken_png_is_refused(tmp_path, data, said):
    lines = refused(look(tmp_path, PICTURE, files={"figures/a.png": data}))
    assert any("figures/a.png" in l and said in l for l in lines), lines


@pytest.mark.parametrize("text", ['<svg><g><path d="M0', "Error: no <svg made", "<html><svg/></html>",
                                  '<!DOCTYPE svg [<!ENTITY a "b">]><svg>&a;</svg>',
                                  '<?xml-stylesheet href="https://e.example/a.css"?><svg/>'])
def test_picture_a_broken_or_foreign_svg_is_refused(tmp_path, text):
    lines = refused(project(tmp_path, body(TRACKED), {"f.svg": text}))
    assert any("f.svg" in l for l in lines), lines


@pytest.mark.parametrize("inside", [
    "<script>alert(1)</script>", '<g onload="alert(1)"/>', '<image href="https://e.example/x.png"/>',
    '<use xlink:href="https://e.example/x.svg#a"/>', '<image xlink:href="data:image/svg+xml;base64,PHN2Zy8+"/>',
    '<foreignObject><iframe src="https://e.example"/></foreignObject>', '<a href="https://e.example"><g/></a>',
    "<style>@import url(https://e.example/a.css);</style>", "<style>g{fill:url(https://e.example/a)}</style>",
    r"<style>g{fill:\75rl(https://e.example/a)}</style>", '<g style="fill: URL( \'https://e.example/a\' )"/>',
    '<rect fill="url(https://e.example/a#b)"/>', '<set attributeName="href" to="https://e.example"/>',
    '<animate attributeName="x"/>', '<metadata><g/></metadata>', '<g xmlns="http://www.w3.org/1999/xhtml"/>'])
def test_picture_an_svg_with_anything_active_or_remote_is_refused(tmp_path, inside):
    lines = refused(with_svg(tmp_path, inside))
    assert any("f.svg" in l and "not allowed" in l for l in lines), lines


@pytest.mark.parametrize("inside", ["<text>/ho<tspan>me/bob/x</tspan></text>", "<desc>file%3A%2F%2F%2Fhome%2Fbob</desc>",
                                    '<g id="%2Fsrv%2Fdata%2Fx"/>', "<text>/s<tspan>rv/data/x</tspan></text>"])
def test_picture_a_path_split_or_url_encoded_is_found(tmp_path, inside):
    lines = refused(with_svg(tmp_path, inside))
    assert any("forbidden" in l for l in lines), lines


def matplotlib_svg(tmp_path: Path) -> str:
    """A figure with most of what matplotlib writes; a saved sample of its elements where it is not installed."""
    if importlib.util.find_spec("matplotlib") is None:
        return (f'<svg {SVG_NS} width="4pt" height="4pt" viewBox="0 0 4 4" version="1.1"><metadata/>'
                '<defs><style type="text/css">*{stroke-linejoin: round}</style><path id="m" d="M 0 0" style="stroke: #000"/>'
                '<clipPath id="c"><rect x="0" y="0" width="1" height="1"/></clipPath></defs>'
                '<g clip-path="url(#c)"><use xlink:href="#m" x="1" y="1"/></g></svg>')
    script = tmp_path / "make.py"
    script.write_text('import sys\nimport matplotlib\nmatplotlib.use("Agg")\nimport matplotlib.pyplot as plt\n'
                      'import numpy as np\nx = np.arange(1, 9)\nfig, axs = plt.subplots(2, 3)\n'
                      'a = axs[0, 0]; a.plot(x, x, "o--", label="a"); a.legend(); a.set_xlabel("x (mm)")\n'
                      'im = axs[0, 1].imshow(np.outer(x, x)); fig.colorbar(im, ax=axs[0, 1])\n'
                      'axs[0, 2].scatter(x, x, c=x); axs[0, 2].set_yscale("log")\n'
                      'axs[1, 0].bar(x, x, hatch="//"); axs[1, 1].contourf(np.outer(x, x))\n'
                      'axs[1, 2].pcolormesh(np.outer(x, x), shading="gouraud"); axs[1, 2].annotate("$a^2$", (1, 1), (3, 3), '
                      'arrowprops={"arrowstyle": "->"})\nfor kind in ("path", "none"):\n'
                      '    plt.rcParams["svg.fonttype"] = kind\n    fig.savefig(f"{sys.argv[1]}/{kind}.svg")\n')
    subprocess.run([sys.executable, str(script), str(tmp_path)], check=True, capture_output=True)
    return (tmp_path / "none.svg").read_text() + "\0" + (tmp_path / "path.svg").read_text()


def test_picture_a_matplotlib_svg_is_accepted(tmp_path):
    for n, figure in enumerate(matplotlib_svg(tmp_path).split("\0")):
        (tmp_path / str(n)).mkdir()
        r = run(project(tmp_path / str(n), body(TRACKED), {"f.svg": figure}), "check")
        assert r.returncode == 0, r.stderr


@pytest.mark.parametrize("name", ["f.svg", "figures/a.png"])
def test_picture_over_two_megabytes_is_refused(tmp_path, name):
    if name == "f.svg":
        lines = refused(with_svg(tmp_path, " " * 2_000_000))
    else:
        lines = refused(look(tmp_path, PICTURE, files={name: png(b"x" * 2_000_000)}))
    assert any("bytes, more than 2,000,000" in l for l in lines), lines


@pytest.mark.parametrize("text, n", [
    ("carbon-ion", 1), ("far-edge", 1), ("state-of-the-art", 4), ("a-b-c", 3), ("word,word", 2), ("word_word", 2),
    ("a,b_c-d", 3), ("1,000", 1), ("C-12", 1), ("Geant4-truth", 1), ("e.g.", 1), ("it's", 1)])
def test_words_joined_words_are_told_apart(text, n):
    from studykit.overview import count_words
    assert count_words(text) == n


@pytest.mark.parametrize("join", [",", "_", "-"])
def test_words_two_thousand_joined_words_are_over_the_cap(tmp_path, join):
    r = run(project(tmp_path, sub("Find the dose.", join.join(["word"] * 2000))), "check")
    assert r.returncode == 1 and "more than 550" in r.stderr, r.stdout + r.stderr


def test_words_inside_a_picture_count(tmp_path):
    (tmp_path / "a").mkdir(), (tmp_path / "b").mkdir(), (tmp_path / "c").mkdir()
    none = words(with_svg(tmp_path / "a", "<g/>"))["dose"]
    some = words(with_svg(tmp_path / "b", "<text>one two <tspan>three</tspan></text><text>four</text>"))["dose"]
    assert some == none + 4
    script = f"import sys\nopen(sys.argv[1],'w').write('<svg {SVG_NS}><text>' + 'word ' * 2000 + '</text></svg>')\n".replace(
        SVG_NS, SVG_NS.replace('"', "\\\""))
    r = run(drawing(tmp_path / "c", script), "build")
    assert r.returncode == 1 and "more than 550" in r.stderr, r.stderr


@pytest.mark.parametrize("label, code", [("five six seven", 0), ("five six seven eight nine", 1)])
def test_row_flow_counts_its_picture_label_in_the_eight_words(tmp_path, label, code):
    element = row_flow("a", "b", "c").replace('{ text = "a" }', '{ text = "one two three four", images = '
                                              f'[{{ file = "f.svg", alt = "x", label = "{label}" }}] }}')
    r = run(project(tmp_path, body(element.strip()), {"f.svg": f"<svg {SVG_NS}/>"}), "check")
    assert r.returncode == code, r.stdout + r.stderr


# --- build 8: gap notes together, a drawing script held in, named refusals ----------------------------------

def gaps(*counts: int) -> str:
    return "".join(f'\n[[section]]\nid = "g{n}"\ntitle = "N"\nplace = "gap"\ntext = "{"word " * count}"\n'
                   for n, count in zip("abcdefghijkl", counts))


@pytest.mark.parametrize("counts, code", [((20, 19), 0), ((20, 20), 1), ((39,) * 12, 1)])
def test_visual_the_gap_notes_of_a_page_share_one_allowance(tmp_path, counts, code):
    r = run(project(tmp_path, TOML + gaps(*counts)), "check")
    assert r.returncode == code, r.stdout + r.stderr
    if code:
        assert f"{sum(counts)} words in the page's gap notes" in r.stderr, r.stderr


OUT_SVG = f"open(sys.argv[1], 'w').write('<svg/>')\n"


@pytest.mark.parametrize("act, named", [
    ("open('results/a.csv', 'w').write('case,edge\\ndev,9.9\\n')", "results/a.csv"),
    ("open('new.txt', 'w').write('x')", "new.txt"),
    ("import os; os.remove('results/a.csv')", "results/a.csv")])
def test_draw_a_script_that_changes_the_repository_fails_naming_it(tmp_path, act, named):
    r = run(drawing(tmp_path, f"import sys\n{act}\n{OUT_SVG}"), "build")
    assert r.returncode == 1 and "changed" in r.stderr and named in r.stderr, r.stderr


def test_draw_a_change_to_an_already_modified_file_is_seen(tmp_path):
    repo = drawing(tmp_path, f"import sys\nopen('results/a.csv', 'a').write('x,1\\n')\n{OUT_SVG}")
    (repo / "results/a.csv").write_text(CSV + "y,2\n")
    r = run(repo, "build")
    assert r.returncode == 1 and "results/a.csv" in r.stderr, r.stderr


@pytest.mark.parametrize("act, said", [
    ("os.symlink(os.path.abspath('results/d.json'), sys.argv[1])", "not a plain file"),
    ("os.mkdir(sys.argv[1])", "not a plain file"),
    ("os.mkfifo(sys.argv[1])", "not a plain file")])
def test_draw_the_output_must_be_a_plain_file(tmp_path, act, said):
    r = run(drawing(tmp_path, f"import os, sys\n{act}\n"), "build")
    assert r.returncode == 1 and said in r.stderr, r.stderr


@pytest.mark.parametrize("then", ["time.sleep(30)", OUT_SVG])
def test_draw_no_process_of_the_script_is_left(tmp_path, monkeypatch, then):
    from studykit import overview
    note = tmp_path / "pid"
    script = ("import subprocess, sys, time\n"
              "p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\n"
              f"open({str(note)!r}, 'w').write(str(p.pid))\n{then}\n")
    repo = drawing(tmp_path, script)
    monkeypatch.setattr(overview, "DRAW_TIMEOUT", 3)
    try:
        overview.run_drawing(repo, "scripts/fig.py", "svg")
    except overview.OverviewError as e:
        assert "more than 3 s" in str(e)
    stat = Path(f"/proc/{note.read_text()}/stat")
    for _ in range(50):
        if not stat.exists() or stat.read_text().rpartition(")")[2].split()[0] == "Z":
            break
        time.sleep(0.1)
    else:
        raise AssertionError("the grandchild still runs")


BIG = "9" * 400


@pytest.mark.parametrize("fmt", ["d", ".1f"])
def test_a_huge_integer_in_an_entry_is_a_named_refusal(tmp_path, fmt):
    data = '{"data":{"rows":[{"tag":"dev","pet":{"sobp":%s}}]}}' % BIG
    lines = refused(project(tmp_path, sub('format = ".1f" }\nold', f'format = "{fmt}" }}\nold'), {"results/b.json": data}))
    assert any("entry dose" in l and "too large" in l for l in lines), lines


@pytest.mark.parametrize("data, said", [(f"[[1, {BIG}]]", "too large"), ("[[-1e308, 1e308]]", "too wide")])
@pytest.mark.parametrize("scale", ["sequential", "diverging"])
def test_a_huge_grid_value_is_a_named_refusal(tmp_path, data, said, scale):
    lines = refused(mapped(tmp_path, grid(f'scale = "{scale}"\nformat = ".1f"\n'), data))
    assert any(said in l for l in lines), lines


def test_compare_colours_that_are_not_names_are_refused(tmp_path):
    lines = refused(compared(tmp_path, ONE_ROW + 'colours = [["a"], ["b"]]\n'))
    assert any("two keys" in l for l in lines), lines


def test_an_unexpected_error_is_one_line_with_exit_two(tmp_path, monkeypatch, capsys):
    from studykit import overview

    def boom(*a, **k):
        raise RuntimeError("first\nsecond")

    monkeypatch.setattr(overview, "resolve", boom)
    monkeypatch.chdir(project(tmp_path))
    assert overview.main(["check"]) == 2
    assert capsys.readouterr().err == "internal error: RuntimeError: first second\n"


# --- build 8: one call per script for named pictures --------------------------------------------------------

NAMED = '''import sys
from pathlib import Path
with open("../calls.txt", "a") as log:
    log.write(" ".join(a.partition("=")[0] for a in sys.argv[1:-1] + [sys.argv[-1]]) + chr(10))
def draw(out, width):
    Path(out).write_text(f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="4"/>')
if sys.argv[1] != "--pictures":
    draw(sys.argv[1], 9)
else:
    for pair in sys.argv[2:]:
        name, _, out = pair.partition("=")
        assert out.endswith(".svg")
        if name != "lost":
            draw(out, {"left": 3, "right": 5}[name])
'''


def named(name: str, data: str) -> str:
    return (f'[[section.body]]\ntype = "picture"\ndraw = "scripts/fig.py"\nname = "{name}"\ndata = ["{data}"]\n'
            'format = "svg"\ncaption = "A map"\nalt = "a map"\n')


def two_named(tmp_path: Path, first: str = "left", second: str = "right", extra: str = "") -> Path:
    """The edge and dose sections each with a named picture of one script."""
    toml = sub('by {edge} millimetres."\n', 'by {edge} millimetres."\n\n' + named(first, "results/d.json") + "\n",
               body(named(second, "results/e.json") + extra))
    return project(tmp_path / "in", toml, {"scripts/fig.py": NAMED, "results/d.json": "{}", "results/e.json": "{}"})


def calls(repo: Path) -> list[str]:
    return (repo.parent / "calls.txt").read_text().splitlines()


def widths_drawn(page: str) -> list[str]:
    return [re.search(r'width="(\d+)"', base64.b64decode(x).decode()).group(1)
            for x in re.findall(r"data:image/svg\+xml;base64,([^\"]+)", page)]


@pytest.fixture
def folder(tmp_path):
    (tmp_path / "in").mkdir()
    return tmp_path


def test_draw_named_pictures_of_a_script_are_one_call(folder):
    repo = two_named(folder)
    assert widths_drawn(built(repo)) == ["3", "5"]
    assert calls(repo) == ["--pictures left right"]
    said = (repo / "plan/overview.sources.md").read_text()
    assert "drawn by `scripts/fig.py` (left) from `results/d.json`" in said
    assert "drawn by `scripts/fig.py` (right) from `results/e.json`" in said


def test_draw_a_picture_without_a_name_keeps_its_own_call(folder):
    unnamed = "\n" + sub('name = "right"\n', "", named("right", "results/e.json"))
    repo = two_named(folder, extra=unnamed)
    assert widths_drawn(built(repo)) == ["3", "5", "9"]
    assert sorted(calls(repo))[0] == "--pictures left right" and len(calls(repo)) == 2


def test_draw_one_calls_data_is_checked_together(folder):
    repo = two_named(folder)
    (repo / "results/e.json").write_text("{ }")
    assert built(repo).count("(uncommitted changes)") == 2


@pytest.mark.parametrize("first, second, said", [("left", "lost", "for lost"), ("left", "left", "twice"),
                                                 ("a b", "right", "name"), ("-x", "right", "name")])
def test_draw_name_refusals(folder, first, second, said):
    r = run(two_named(folder, first, second), "build")
    assert r.returncode == 1 and said in r.stderr, r.stderr


@pytest.mark.parametrize("spelt", ["plan/overview.toml", "./plan/overview.toml"])
def test_draw_the_page_s_own_toml_as_data_marks_nothing_uncommitted(tmp_path, spelt):
    repo = drawing(tmp_path, element=sub('["results/d.json"]', f'["results/d.json", "{spelt}"]', DRAWN))
    plan = repo / "plan/overview.toml"
    plan.write_text(sub("Edge study", "Edge study again", plan.read_text()))
    assert "(uncommitted changes)" not in built(repo)
    (repo / "results/d.json").write_text('{"n": 9}')
    assert "(uncommitted changes)" in built(repo)


def test_draw_a_script_that_writes_the_toml_still_fails(tmp_path):
    script = f"import sys\nopen('plan/overview.toml', 'a').write('# x\\n')\n{OUT_SVG}"
    element = sub('["results/d.json"]', '["results/d.json", "plan/overview.toml"]', DRAWN)
    r = run(drawing(tmp_path, script, element), "build")
    assert r.returncode == 1 and "changed" in r.stderr and "plan/overview.toml" in r.stderr, r.stderr


# --- build 9: fixes from the first try-it round -----------------------------------------------------

def test_tryit_a_dated_section_names_its_source_files_and_the_page_the_full_list(tmp_path):
    repo = project(tmp_path)
    page = built(repo)
    edge, dose = (page.split(t + "</h2>")[1].split("</section>")[0] for t in ("Far edge", "Dose"))
    assert '<span class="tool">From a.csv</span>' in edge and "b.json" not in edge
    assert '<span class="tool">From b.json</span>' in dose
    assert "Full list of sources" in page.split("</section>")[-1]


def test_tryit_a_map_names_its_source_on_the_page_and_in_the_sources_file(tmp_path):
    repo = mapped(tmp_path, grid())
    assert '<span class="tool">From b.json, m.json</span>' in built(repo)
    text = (repo / "plan/overview.sources.md").read_text()
    assert "results/m.json" in text.split("## dose")[1]


def test_tryit_a_source_line_is_not_counted(tmp_path):
    # the dose section: heading number and "Dose" (2), "The dose error is 2.6 percent." (6), boxes "scan", "1. fit",
    # "map" (4); the source line is the tool's
    assert words(project(tmp_path))["dose"] == 2 + 6 + 4


def test_tryit_a_measure_row_with_no_target_says_so(tmp_path):
    element = sub(', target = "c"', "", COMPARE)
    page = built(compared(tmp_path, element))
    assert page.count('<span class="tool">no target set</span>') == 1


def test_tryit_grouped_measure_bars_say_which_column_has_no_target(tmp_path):
    values = 'goal = { cite = "x", value = "4" }\ng = { cite = "x", value = "1" }\n'
    chart = ('[[section.body]]\ntype = "bars"\nmeasures = [{ title = "A", target = "goal" }, { title = "B" }]\n'
             'items = [{ label = "Ours", values = ["g", "g"], colour = "pet" }]\n')
    toml = sub(OLD, OLD + "\n" + values, body(chart))
    toml = sub('not_shown = ["ion-count"]', 'not_shown = ["ion-count"]\ncolours = { pet = "red" }', toml)
    page = built(project(tmp_path, toml))
    assert page.count('<span class="tool">no target set</span>') == 1
    assert page.count('<span class="tool">target</span>') == 1


def test_tryit_a_measure_chart_with_no_target_says_so(tmp_path):
    page = built(paper(tmp_path, PAPER_LOOK, BAR_FACTS))
    assert page.count('<span class="tool">no target set</span>') == 1


def test_tryit_the_unconfirmed_badge_is_reworded(tmp_path):
    page = built(project(tmp_path))
    assert page.count('<span class="check">Wording not yet confirmed by the project\'s owner</span>') == 3
    assert "check the wording" not in page


def test_tryit_a_grid_shows_its_alt_as_a_caption_once(tmp_path):
    page = built(mapped(tmp_path, grid()))
    assert '<p class="s">a map</p>' in page
    (tmp_path / "two").mkdir()
    twice = sub('title = "Dose"', 'title = "A map"', body(grid()))
    page = built(project(tmp_path / "two", twice, {"results/m.json": "[[1, 2]]"}))
    assert '<p class="s">a map</p>' not in page and "A map</h2>" in page


EXAMPLE_CLAUDE = """## Objective
Objective: predict the far edge within 1 mm.
Measures: far edge error.
"""


def test_tryit_the_printed_example_passes_check(tmp_path):
    out = run(tmp_path, "example")
    assert out.returncode == 0, out.stderr
    assert "#" in out.stdout and 'type = "compare"' in out.stdout and 'type = "flow"' in out.stdout
    repo = project(tmp_path, out.stdout, {"results/edge.csv": "case,edge_mm\nmodel,0.6\nplan,2.4\n"},
                   claude=EXAMPLE_CLAUDE)
    r = run(repo, "check")
    assert r.returncode == 0, r.stderr
    assert 'measure "far edge error" is shown in section "edge"' in r.stdout.splitlines()


def test_tryit_a_missing_plan_names_the_starter(tmp_path):
    repo = project(tmp_path)
    (repo / "plan/overview.toml").unlink()
    (line,) = refused(repo)
    assert "python -m studykit overview example" in line


def test_tryit_help_says_each_command_and_the_files(tmp_path):
    r = run(tmp_path, "--help")
    assert r.returncode == 0
    lines = r.stdout.splitlines()
    for name in ("check", "build", "confirm SECTION", "example"):
        assert any(l.strip().startswith(name + " ") for l in lines), (name, r.stdout)
    for said in ("plan/overview.toml", "plan/overview.html", "plan/overview.sources.md", "--claude", "## Objective"):
        assert said in r.stdout


@pytest.mark.parametrize("old, new, allowed", [
    ('column = "edge"', 'column = "edge", minus = "x"', "file, column, where, tag, rows, format, text"),
    ('title = "Far edge"', 'title = "Far edge"\ncolor = "x"',
     "id, title, kind, measure, values_hash, objective_hash, place, note, text, body")])
def test_tryit_an_unknown_key_lists_the_allowed_ones(tmp_path, old, new, allowed):
    lines = refused(project(tmp_path, sub(old, new)))
    assert any("unknown key" in l and f"(allowed here: {allowed})" in l for l in lines), lines


@pytest.mark.parametrize("new", ['edge = { minus = ["dose", "old"] }',
                                 'edge = { minus = "a" }\nedge_two = { minus = "b" }'])
def test_tryit_arithmetic_is_said_once_not_to_exist(tmp_path, new):
    old = next(l for l in TOML.splitlines() if l.startswith("edge = "))
    lines = refused(project(tmp_path, sub(old, new)))
    said = "the tool does no arithmetic: save a derived number to a tracked results file"
    assert "\n".join(lines).count(said) == 1, lines


def test_tryit_bars_take_a_target_from_the_objective(tmp_path):
    values = 'goal = { objective = "2 mm" }\n'
    element = sub('format = ".1f"\n', 'format = ".1f"\ntarget = "goal"\n', BARS)
    repo = look(tmp_path, element, sub("[values]\n", "[values]\n" + values, LOOK))
    (repo / "CLAUDE.md").write_text(sub("Done: never.", "Constraints: error 2 mm.\nDone: never.", CLAUDE))
    page = built(repo)
    # pet 0.25 and plan 1.0 against the 2 mm target, the longest quantity
    assert widths(page) == ["12.5", "50.0"]
    assert page.count('<b style="left:100.0%"></b>') == 2
    assert '<span class="tool">target</span> 2 mm' in page


def test_tryit_grouped_bars_take_a_target_per_measure(tmp_path):
    values = 'goal = { cite = "x", value = "4 mm" }\n'
    element = sub('top = ["plan", "big"] }', 'target = "goal" }', GROUPED)
    page = built(look(tmp_path, element, sub("[values]\n", "[values]\n" + values, LOOK)))
    assert widths(page)[0] == "6.2" and '<b style="left:100.0%"></b>' in page        # 0.25 of 4
    assert '<span class="tool">target</span> <span title="x">4</span> mm' in page
    assert "no target set" not in page                               # only a measure's charts say so


@pytest.mark.parametrize("old, new, said", [
    ('unit = " mm"', 'unit = " cm"\ntarget = "goal"', "different units"),
    ('unit = " mm"', 'unit = " mm"\ntop = "pet"\ntarget = "goal"', "above the top")])
def test_tryit_bad_bar_targets_are_refused(tmp_path, old, new, said):
    values = 'goal = { cite = "x", value = "2 mm" }\n'
    lines = refused(look(tmp_path, sub(old, new, BARS), sub("[values]\n", "[values]\n" + values, LOOK)))
    assert any(said in l for l in lines), lines


ONE = sub('series = ["ours", "theirs"]', 'series = ["ours"]', sub(', against = "b"', "", COMPARE))


def test_tryit_compare_one_series_against_its_target(tmp_path):
    page = built(compared(tmp_path, ONE))
    assert widths(page) == ["50.0"] and 'style="left:100.0%"' in page        # 1 of the target 2
    assert "theirs" not in page


def test_tryit_compare_one_series_on_a_log_axis(tmp_path):
    page = built(compared(tmp_path, ONE + 'axis = "log"\n'))
    assert page.count("<circle") == 1


@pytest.mark.parametrize("old, new, said", [
    (', target = "c"', "", "needs a 'target'"),
    ('series = ["ours"]', 'series = ["ours", "theirs"]', "no 'against'")])
def test_tryit_compare_without_against_refusals(tmp_path, old, new, said):
    lines = refused(compared(tmp_path, sub(old, new, ONE)))
    assert any(said in l for l in lines), lines


def test_tryit_a_bar_given_a_quantity_says_how_to_write_it(tmp_path):
    values = 'goal = { cite = "x", value = "1 mm" }\n'
    element = sub('value = "plan"', 'value = "goal"', BARS)
    lines = refused(look(tmp_path, element, sub("[values]\n", "[values]\n" + values, LOOK)))
    assert any("a bar needs a number from zero up" in l and 'target = "goal"' in l
               and '{objective = "1 mm"}' in l for l in lines), lines


def test_tryit_a_quote_that_is_not_whole_says_how_to_write_it(tmp_path):
    (line,) = [l for l in refused(quoting(tmp_path, "0.9 mm")) if "whole quantity" in l]
    assert '{objective = "1 mm"}' in line and "with its unit" in line


def test_tryit_a_shown_measure_reads_as_a_sentence(tmp_path):
    repo = project(tmp_path, sub('id = "dose"', 'id = "errors"'))
    out = run(repo, "check").stdout.splitlines()
    assert 'measure "lower dose error" is shown in section "errors"' in out, out
    assert "measure: lower ion-count error: not shown yet" in out


# --- build 9, second try-it round -----------------------------------------------------------------

@pytest.mark.parametrize("old, new, field, said", [
    ('label = "Edge"', 'label = "100 MeV"', "label", "label '100 MeV': typed number '100'"),
    ('title = "Errors"', 'title = "Errors 7"', "title", "title 'Errors 7': typed number '7'"),
    ('series = ["ours", "theirs"]', 'series = ["ours 7", "theirs"]', "series name", "series name 'ours 7': typed number '7'")])
def test_tryit_a_typed_number_names_its_field(tmp_path, old, new, field, said):
    (line,) = refused(compared(tmp_path, sub(old, new, COMPARE)))
    assert line == f"section dose: {said}: add a [values] entry and write {{name}} in the {field}"


def test_tryit_a_typed_number_in_a_section_title_names_the_title(tmp_path):
    (line,) = refused(project(tmp_path, sub('"Far edge"', '"Far edge 1"')))
    assert line == ("section edge: title 'Far edge 1': typed number '1': add a [values] entry and write {name} "
                    "in the title")


def test_tryit_a_typed_number_in_the_page_title_offers_no_placeholder(tmp_path):
    (line,) = refused(project(tmp_path, sub('"Edge study"', '"Edge study 2"')))
    assert line.startswith("[overview] title: typed number '2': ") and "{name}" not in line
    assert "takes no placeholder" in line


def test_tryit_the_full_list_is_a_link_beside_the_page(tmp_path):
    repo = project(tmp_path)
    page = built(repo)
    (href,) = re.findall(r'Full list of sources: <a href="([^"]*)">', page)
    assert href == "overview.sources.md" and (repo / "plan" / href).is_file()
    assert words(repo)["dose"] == 2 + 6 + 4


def test_tryit_help_and_confirm_name_the_projects_owner(tmp_path):
    (line,) = [l for l in run(tmp_path, "--help").stdout.splitlines() if l.strip().startswith("confirm SECTION ")]
    assert "the project's owner" in line
    r = run(project(tmp_path), "confirm", "edge")
    assert r.returncode == 0 and "the project's owner" in r.stdout, r.stdout + r.stderr


def test_tryit_log_axis_labels_are_the_size_of_the_row_values(tmp_path):
    page = built(compared(tmp_path, LOG, DECADES))
    row = float(re.search(r"\.cr\{[^}]*font-size:([\d.]+)px", page).group(1))
    width = float(re.search(r"\.lx\{[^}]*max-width:([\d.]+)px", page).group(1))     # the drawing's own width is 300
    label = float(re.search(r"\.lx text\{font-size:([\d.]+)px", page).group(1))
    assert abs(label * width / 300 - row) < 0.1


def test_tryit_log_axis_over_many_decades_keeps_its_labels_apart(tmp_path):
    values = 'a = { cite = "x", value = "1" }\nb = { cite = "x", value = "100000000" }\nc = { cite = "x", value = "10" }\n'
    page = built(compared(tmp_path, LOG, values))
    assert page.count("<text") <= 7          # eight decades: a label of 10^n needs a seventh of the axis


def test_tryit_the_example_row_is_labelled_as_an_error(tmp_path):
    assert 'label = "Far edge error"' in run(tmp_path, "example").stdout


def test_a_module_this_python_lacks_is_named_with_the_way_out(monkeypatch, capsys):
    # a project's drawing script imported numpy under a python without it: "internal error: ModuleNotFoundError"
    def lacks(argv):
        raise ModuleNotFoundError("No module named 'numpy'", name="numpy")
    from studykit import overview
    monkeypatch.setattr(overview, "command", lacks)
    assert overview.main(["check"]) == 2
    err = capsys.readouterr().err
    assert "internal error" not in err and "numpy" in err and "project's environment" in err, err


# --- a fold after a flow; a plan folder with its own repository -------------------------------

def test_a_fold_after_a_flow_is_built(tmp_path):
    fold = '\n[[section.body]]\ntype = "fold"\nsummary = "more"\nbody = [{ type = "text", text = "Hidden **words**." }]\n'
    repo = project(tmp_path, TOML.replace(BOXES, BOXES + fold, 1))
    r = run(repo, "build")
    assert r.returncode == 0, r.stderr
    assert "<summary>more</summary><p>Hidden <b>words</b>.</p></details>" in (repo / "plan/overview.html").read_text()


def nested(tmp_path: Path) -> Path:
    """A project whose plan/ folder is its own repository, which the outer one ignores; the dose is cited from it."""
    repo = project(tmp_path, sub("results/b.json", "plan/b.json"), files={"plan/b.json": json.dumps(ROWS)})
    git(repo, "rm", "-rq", "--cached", "plan")
    (repo / ".gitignore").write_text("plan/\n")
    git(repo, "add", ".gitignore")
    git(repo, "commit", "-qm", "plan has its own repository")
    git(repo / "plan", "init", "-q", "-b", "main")
    git(repo / "plan", "add", "-A")
    git(repo / "plan", "commit", "-qm", "plan", date="2026-05-06T12:00:00")
    return repo


def test_files_of_both_repositories_are_cited_and_dated_each_by_its_own(tmp_path):
    repo = nested(tmp_path)
    r = run(repo, "build")
    assert r.returncode == 0, r.stderr
    page = (repo / "plan/overview.html").read_text()
    assert "The far edge is off by 0.21 millimetres." in page and "The dose error is 2.6 percent." in page
    assert "Results saved 2026-03-04<" in page and "Results saved 2026-05-06<" in page
    assert "uncommitted" not in page


@pytest.mark.parametrize("name, said", [("plan/new.json", "not tracked by git"), ("plan/gone.json", "is missing")])
def test_an_untracked_or_missing_file_of_the_nested_repository_is_refused(tmp_path, name, said):
    repo = nested(tmp_path)
    (repo / "plan/new.json").write_text(json.dumps(ROWS))
    toml = repo / "plan/overview.toml"
    toml.write_text(toml.read_text().replace("plan/b.json", name))
    (line,) = refused(repo)
    assert name in line and said in line


def test_a_drawing_script_may_not_change_the_nested_repository(tmp_path):
    repo = nested(tmp_path)
    (repo / "draw.py").write_text("open('plan/b.json', 'a').write(' ')\n")
    git(repo, "add", "draw.py")
    git(repo, "commit", "-qm", "script")
    toml = repo / "plan/overview.toml"
    toml.write_text(toml.read_text() + '\n[[section.body]]\ntype = "picture"\ndraw = "draw.py"\n'
                    'data = ["plan/b.json"]\ncaption = "c"\nalt = "a"\n')
    r = run(repo, "build")
    assert r.returncode == 1 and "changed files of the repository" in r.stderr and "plan/b.json" in r.stderr, r.stderr


# --- AVIF pictures ---------------------------------------------------------------------------------

def box(kind: bytes, data: bytes = b"") -> bytes:
    """An ISO base media box with a 32-bit size."""
    return (8 + len(data)).to_bytes(4, "big") + kind + data


def ftyp(major: bytes, *compatible: bytes) -> bytes:
    return box(b"ftyp", major + bytes(4) + b"".join(compatible))


META, MDAT = box(b"meta", bytes(4)), box(b"mdat", b"pixels")
AVIF = ftyp(b"avif", b"mif1") + META + MDAT
AVIF_PICTURE = PICTURE.replace("a.png", "c.avif")


def wide(kind: bytes, data: bytes, size: int | None = None) -> bytes:
    """A box whose size is the 64-bit field after its type."""
    return (1).to_bytes(4, "big") + kind + (16 + len(data) if size is None else size).to_bytes(8, "big") + data


@pytest.mark.parametrize("raw", [
    AVIF,
    ftyp(b"avis") + META + MDAT,
    ftyp(b"mif1", b"miaf", b"avif") + META + MDAT,
    ftyp(b"avif") + META + wide(b"mdat", b"pixels"),
    ftyp(b"avif") + META + bytes(4) + b"mdat" + b"to the end"], ids=["avif", "avis", "compatible", "wide", "to-end"])
def test_a_whole_avif_is_embedded(tmp_path, raw):
    page = built(look(tmp_path, AVIF_PICTURE, files={"figures/c.avif": raw}))
    assert 'src="data:image/avif;base64,' + base64.b64encode(raw).decode() + '"' in page


@pytest.mark.parametrize("raw, said", [
    (ftyp(b"heic", b"mif1") + META + MDAT, "no avif or avis brand"),
    (AVIF[:-1], "box 'mdat' runs past the end"),
    (AVIF + b"junk", "4 bytes after the last box"),
    (AVIF + b"trailing garbage", "runs past the end"),
    (PNG, "does not start with an ftyp box"),
    (ftyp(b"avif") + MDAT, "no meta box"),
    (AVIF + (4).to_bytes(4, "big") + b"free", "smaller than its header"),
    (AVIF + wide(b"free", b"", 8), "smaller than its header"),
    (AVIF + (1).to_bytes(4, "big") + b"free", "cut short in its 64-bit size"),
    (box(b"ftyp", b"avif") + META, "ftyp box too short")],
    ids=["brand", "truncated", "tail", "garbage", "png", "no-meta", "small", "small-wide", "cut-wide", "short-ftyp"])
def test_a_broken_avif_is_refused_with_its_cause(tmp_path, raw, said):
    (line,) = refused(look(tmp_path, AVIF_PICTURE, files={"figures/c.avif": raw}))
    assert "figures/c.avif is not a whole AVIF file" in line and said in line


def test_an_avif_inside_an_svg_is_accepted_like_a_png(tmp_path):
    inner = "data:image/avif;base64," + base64.b64encode(AVIF).decode()
    svg = f'<svg xmlns="http://www.w3.org/2000/svg"><image href="{inner}"/></svg>'.encode()
    assert "data:image/svg+xml" in built(look(tmp_path, sub("a.png", "b.svg", PICTURE), files={"figures/b.svg": svg}))


def test_draw_makes_an_avif(tmp_path):
    script = f"import sys\nfrom pathlib import Path\nPath(sys.argv[1]).write_bytes({AVIF!r})\n"
    page = built(drawing(tmp_path, script, sub('format = "svg"', 'format = "avif"', DRAWN)))
    assert "data:image/avif;base64," + base64.b64encode(AVIF).decode() in page


def test_bytecode_written_while_a_fact_runs_is_no_source(tmp_path):
    """A fresh checkout: the fact's first import writes __pycache__/helper.cpython-*.pyc.N."""
    facts = FACTS.replace("def numbers():\n", "def numbers():\n    import helper\n    Path(__file__).with_name('used.txt').read_text()\n")
    facts = "from pathlib import Path\n" + facts
    repo = project(tmp_path, PAPER_TOML, files={"kit.toml": KIT, "facts_mod.py": facts, "helper.py": "X = 1\n",
                                                "used.txt": "x\n", ".gitignore": "__pycache__/\n"})
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONDONTWRITEBYTECODE", "PYTHONPYCACHEPREFIX")}
    r = subprocess.run([sys.executable, "-m", "studykit", "overview", "build"], cwd=repo, capture_output=True, text=True,
                       env={**env, "PYTHONPATH": SRC})
    assert r.returncode == 0, r.stderr
    assert list(repo.glob("__pycache__/helper.*.pyc")), "the import wrote no bytecode, so nothing was tried"
    page = (repo / "plan/overview.html").read_text()
    sources = (repo / "plan/overview.sources.md").read_text()
    assert "used.txt" in page
    assert ".pyc" not in page and "__pycache__" not in sources


def test_an_avif_data_uri_payload_is_not_searched(tmp_path):
    """The base64 of a picture may spell a home path; that is no text of the page."""
    data = next(d for d in (ftyp(b"avif") + META + box(b"mdat", b"x" * pad + base64.b64decode("AA/home/")) for pad in range(3))
                if "/" + "home/" in base64.b64encode(d).decode())
    assert "data:image/avif" in built(look(tmp_path, AVIF_PICTURE, files={"figures/c.avif": data}))
