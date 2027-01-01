"""The shared check that report/sources-<paper>.json is the list of the present paper.

The writeup, its facts and the store here are invented."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from test_refs_store import ok, run, write

FACTS = """from studykit.sources import Facts

F = Facts()


@F
def numbers():
    with open("results/a.csv") as f:
        return {"edge": f.read().split()[-1]}
"""
MAIN = r"""\documentclass{article}
\title{Edge study}
\begin{document}
The edge is off by \fact{edge}\,mm.
It was seen before \citep{quell2001glow}.
\bibliography{references}
\end{document}
"""
BIB = "@article{quell2001glow,\n  title = {Glow},\n  doi = {10.9999/glow.1}\n}\n"
LIST = "report/sources-paper.json"


def commit(repo: Path, message: str) -> None:
    """Commit everything in the fixture."""
    for args in (["add", "-A"], ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", message]):
        subprocess.run(["git", *args], cwd=repo, check=True)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A committed writeup with one fact and one citation, and no source list yet."""
    write(tmp_path / "repo", {"kit.toml": '[papers.paper]\nfacts = "facts_mod"\n', "facts_mod.py": FACTS,
                              "results/a.csv": "edge\n0.21\n", "paper/main.tex": MAIN, "paper/references.bib": BIB,
                              ".gitignore": "__pycache__/\n", "report/.keep": ""})
    subprocess.run(["git", "init", "-q"], cwd=tmp_path / "repo", check=True)
    commit(tmp_path / "repo", "first")
    return tmp_path / "repo"


def refresh(repo: Path, **kw: Path | bool) -> None:
    """Write the paper's sources, without a store unless one is given."""
    ok(run(repo, "-m", "studykit.sources", "paper", **{"store": False, **kw}))


def check(repo: Path, **kw: Path | bool) -> subprocess.CompletedProcess:
    """The kit's source-list test, as a paper repository inherits it."""
    return run(repo, "-m", "pytest", "--pyargs", "studykit.testing", "-q", "-rs", "-p", "no:cacheprovider",
               "-k", "source_list", **{"store": False, **kw})


def edit(repo: Path, name: str, old: str, new: str) -> None:
    """Replace old, which must be there, in a fixture file."""
    text = (repo / name).read_text()
    assert old in text
    (repo / name).write_text(text.replace(old, new))


def fails(repo: Path, key: str) -> None:
    """The check fails, naming the command and the first differing key."""
    out = check(repo).stdout
    assert "1 failed" in out and "run step3_outputs/sources.py paper" in out and f"first difference: {key}" in out, out


def test_a_fresh_list_passes(repo: Path) -> None:
    refresh(repo)
    assert "1 passed" in ok(check(repo))


def test_a_sentence_added_to_the_paper_fails(repo: Path) -> None:
    refresh(repo)
    edit(repo, "paper/main.tex", "\\bibliography", "A further 3 runs agree.\n\\bibliography")
    fails(repo, "unsourced (0 stored, 1 now)")


def test_a_renamed_citation_key_fails(repo: Path) -> None:
    refresh(repo)
    edit(repo, "paper/main.tex", "quell2001glow", "Quell2001")
    edit(repo, "paper/references.bib", "quell2001glow", "Quell2001")
    fails(repo, "unclaimed[0].sentence")


def test_a_new_commit_of_fact_code_alone_passes(repo: Path) -> None:
    refresh(repo)
    before = json.loads((repo / LIST).read_text())["facts"]["edge"]["code"]["commit"]
    edit(repo, "facts_mod.py", "return {", "return {  # the last row\n        ")
    commit(repo, "a comment in the fact code")
    assert before and "1 passed" in ok(check(repo))


@pytest.mark.parametrize("written", [True, False])
def test_the_result_is_the_same_with_and_without_a_store(repo: Path, written: bool) -> None:
    """The store knows the paper's one work under another key, so the list's aliases depend on it."""
    store = repo.parent / "store"
    write(store, {"references.bib": BIB.replace("quell2001glow", "Quell2001")})
    refresh(repo, store=store if written else False)
    assert "1 passed" in ok(check(repo, store=store))
    assert "1 passed" in ok(check(repo))


def test_a_paper_with_no_list_is_skipped_and_none_is_written(repo: Path) -> None:
    out = ok(check(repo))
    assert "1 skipped" in out and LIST in out, out
    assert not (repo / LIST).exists()


def test_a_list_written_before_aliases_were_recorded_passes(repo: Path) -> None:
    refresh(repo)
    data = json.loads((repo / LIST).read_text())
    del data["aliases"]
    (repo / LIST).write_text(json.dumps(data))
    assert "1 passed" in ok(check(repo))


SHARED = """import functools

from studykit.sources import Facts

F = Facts()


@functools.cache
def rows():
    with open("results/a.csv") as f:
        return f.read().split()


@F
def numbers():
    return {"edge": rows()[-1]}
"""


def test_a_loader_two_papers_share_does_not_make_the_second_list_stale(repo: Path) -> None:
    """Each list is written by its own process, where the cached file is opened and so recorded."""
    write(repo, {"kit.toml": '[papers.paper]\nfacts = "facts_mod"\n[papers.second]\nfacts = "facts_two"\n',
                 "shared.py": SHARED, "facts_mod.py": "from shared import F\n", "facts_two.py": "from shared import F\n",
                 "second/main.tex": MAIN, "second/references.bib": BIB})
    commit(repo, "two papers")
    for p in ("paper", "second"):
        ok(run(repo, "-m", "studykit.sources", p, store=False))
    assert "2 passed" in ok(check(repo))


def test_compiling_an_import_is_not_reading_a_source(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A first run writes each imported module's bytecode through a temporary file beside it."""
    monkeypatch.delenv("PYTHONDONTWRITEBYTECODE", raising=False)
    monkeypatch.delenv("PYTHONPYCACHEPREFIX", raising=False)
    write(repo, {"helper.py": "UNIT = 1\n"})
    edit(repo, "facts_mod.py", "def numbers():\n", "def numbers():\n    import helper\n")
    refresh(repo)
    reads = json.loads((repo / LIST).read_text())["facts"]["edge"]["reads"]
    assert [r["path"] for r in reads] == ["results/a.csv"]


@pytest.mark.parametrize("written", [True, False])
def test_claim_states_do_not_make_the_list_stale(repo: Path, written: bool) -> None:
    """Only a paper store says whether a passage is verified, and verifying one changes no file of the writeup."""
    store = repo.parent / "store"
    note = {"id": "a1", "status": "unchecked", "text": "glow"}
    write(store, {"references.bib": BIB,
                  "annotations/quell2001glow.json": json.dumps({"paper": "quell2001glow", "annotations": [note]})})
    edit(repo, "paper/main.tex", "seen before", r"seen before\claim{quell2001glow/a1}")
    refresh(repo, store=store if written else False)
    assert "1 passed" in ok(check(repo, store=store))
    (store / "annotations/quell2001glow.json").write_text(
        json.dumps({"paper": "quell2001glow", "annotations": [{**note, "status": "verified"}]}))
    assert "1 passed" in ok(check(repo, store=store))
    assert "1 passed" in ok(check(repo))
