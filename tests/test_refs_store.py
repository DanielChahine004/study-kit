r"""kit.toml `[references] source = "store"`: a writeup's references come from the paper store.

The store and papers here are invented. Expected bibliographies are typed from the renderer's
documented format (studykit.references), not taken from its output."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from studykit import fresh, prepush

SRC = Path(__file__).resolve().parents[1] / "src"

STORE_BIB = r"""@article{Quell2001,
  title = {Glow of {{Invented}} Crystals},
  author = {Quell, Ada and family=Berg, given=Otto, prefix=van der, useprefix=true},
  date = {2001},
  journaltitle = {Journal of Made-Up Results},
  volume = {7},
  number = {2},
  pages = {10--19},
  publisher = {Nobody Press},
  issn = {0000-0000},
  doi = {10.9999/glow.1},
  url = {https://doi.org/10.9999/glow.1},
  file = {pdfs/Quell2001.pdf}
}

@article{Marlo2003,
  title = {A Second Invented Study},
  author = {Marlo, Ben},
  date = {2003},
  journaltitle = {Journal of Made-Up Results},
  volume = {9},
  pages = {100--101},
  doi = {10.9999/second.2},
  nopdf = {invented}
}

@book{Osk1990,
  title = {An Invented Handbook},
  author = {Osk, Carla},
  date = {1990},
  publisher = {Nobody \& Sons},
  location = {Nowhere},
  isbn = {000-0},
  note = {checked against its ISBN}
}
"""


def _record(title: str, authors: list, year: int, **more: str) -> dict:
    """An invented CSL-JSON record."""
    return {"type": "journal-article", "title": title, "container-title": "Journal of Made-Up Results",
            "issued": {"date-parts": [[year]]}, "author": [{"family": f, "given": g} for f, g in authors], **more}


RECORDS = {
    # the registry lacks the second author's prefix and the page range: the store's entry supplies both
    "10.9999/glow.1": _record("Glow of Invented Crystals", [("Quell", "Ada"), ("Berg", "Otto")], 2001, volume="7", issue="2"),
    "10.9999/second.2": _record("A Second Invented Study", [("Marlo", "Ben")], 2003, volume="9", page="100-101"),
}

QUELL = r"""@article{Quell2001,
  journal = {Journal of Made-Up Results},
  author = {Quell, Ada and van der Berg, Otto},
  title = {{Glow of Invented Crystals}},
  year = {2001},
  volume = {7},
  number = {2},
  doi = {10.9999/glow.1},
  pages = {10--19}
}
"""
MARLO = r"""@article{Marlo2003,
  journal = {Journal of Made-Up Results},
  author = {Marlo, Ben},
  title = {{A Second Invented Study}},
  year = {2003},
  volume = {9},
  pages = {100--101},
  doi = {10.9999/second.2}
}
"""
OSK = r"""@book{Osk1990,
  author = {Osk, Carla},
  title = {{An Invented Handbook}},
  publisher = {Nobody \& Sons},
  address = {Nowhere},
  isbn = {000-0},
  year = {1990}
}
"""
MAIN = r"""\documentclass{article}
\newcommand*{\doi}[1]{\href{https://doi.org/#1}{#1}}
\begin{document}
\input{sections/body}
\bibliographystyle{plainnat}
\bibliography{references}
\end{document}
"""
TOML = """[papers.paper]

[references]
source = "store"
"""


def write(root: Path, files: dict[str, str]) -> None:
    """Write each named file under root."""
    for name, text in files.items():
        f = root / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A writeup citing all three entries, opted in, with the store beside it."""
    write(tmp_path / "store", {"references.bib": STORE_BIB, "records.json": json.dumps(RECORDS)})
    write(tmp_path / "repo", {
        "kit.toml": TOML,
        "paper/main.tex": MAIN,
        "paper/sections/body.tex": r"Known \citep{Quell2001,Osk1990}. Measured \claim{Marlo2003/a1}." + "\n% \\cite{Gone1999}\n",
    })
    return tmp_path / "repo"


def run(root: Path, *args: str, store: Path | bool | None = None) -> subprocess.CompletedProcess:
    """Python on the kit's source in the fixture repository; store=False leaves PAPERSTORE unset."""
    env = {**os.environ, "PYTHONPATH": str(SRC), "PAPERSTORE": str(store or root.parent / "store")}
    if store is False:
        del env["PAPERSTORE"]
    return subprocess.run([sys.executable, *args], cwd=root, env=env, capture_output=True, text=True)


def refs(root: Path, *args: str, **kw: Path) -> subprocess.CompletedProcess:
    """`python -m studykit references`."""
    return run(root, "-m", "studykit", "references", *args, **kw)


def ok(r: subprocess.CompletedProcess) -> str:
    """The output of a command that must succeed."""
    assert r.returncode == 0, r.stdout + r.stderr
    return r.stdout


def inherited(root: Path, **kw: Path) -> subprocess.CompletedProcess:
    """The kit's own reference tests, as a paper repository inherits them."""
    return run(root, "-m", "pytest", "--pyargs", "studykit.testing", "-q", "-rs", "-p", "no:cacheprovider", "-k",
               "reference_list or bibliograph or citation or every_doi or every_entry or key_matches or overrides", **kw)


def body(root: Path, text: str) -> None:
    """Set what the writeup says."""
    (root / "paper/sections/body.tex").write_text(text + "\n")


def bib(root: Path, paper: str = "paper") -> str:
    """A writeup's references.bib."""
    return (root / paper / "references.bib").read_text()


# --- --from-store ---------------------------------------------------------------------

def test_from_store_renders_the_cited_entries(repo):
    ok(refs(repo, "--from-store"))
    header, rest = bib(repo).split("\n\n", 1)
    assert header.startswith("% Generated") and "--from-store" in header
    assert rest == "\n".join([MARLO, OSK, QUELL])
    listed = (repo / "report/references.txt").read_text().splitlines()
    assert listed[0].startswith("# Generated") and len([l for l in listed if not l.startswith("#")]) == 3
    cache = (repo / "report/references.json").read_text()
    assert "Generated" in cache.splitlines()[0]
    assert {k for k in json.loads(cache) if k.startswith("10.")} == set(RECORDS)


def test_a_clone_without_the_store_renders_the_same(repo):
    ok(refs(repo, "--from-store"))
    want = bib(repo)
    (repo / "paper/references.bib").unlink()
    ok(refs(repo, store=repo / "nowhere"))
    assert bib(repo) == want


def test_a_key_the_store_holds_under_another_name_fails(repo):
    body(repo, r"\cite{quell2001glow}")
    write(repo, {"report/references.txt": "quell2001glow 10.9999/GLOW.1\n"})
    r = refs(repo, "--from-store")
    assert r.returncode != 0
    assert "quell2001glow" in r.stderr and "Quell2001" in r.stderr and "references --adopt" in r.stderr
    assert (repo / "report/references.txt").read_text() == "quell2001glow 10.9999/GLOW.1\n"


def test_a_cited_key_missing_from_the_store_fails(repo):
    body(repo, r"\cite{Quell2001,Nemo2010}")
    write(repo, {"report/references.txt": "Nemo2010 10.9999/absent.3\n"})
    r = refs(repo, "--from-store")
    assert r.returncode != 0
    assert "Nemo2010" in r.stderr and "paperstore add 10.9999/absent.3" in r.stderr
    assert not (repo / "paper/references.bib").exists()


def test_from_store_needs_the_opt_in_and_the_store(repo):
    r = refs(repo, "--from-store", store=repo / "nowhere")
    assert r.returncode != 0 and "PAPERSTORE" in r.stderr
    (repo / "kit.toml").write_text("[papers.paper]\n")
    r = refs(repo, "--from-store")
    assert r.returncode != 0 and 'source = "store"' in r.stderr
    (repo / "kit.toml").write_text('[papers.paper]\n[references]\nsource = "shop"\n')
    r = refs(repo, "--from-store")
    assert r.returncode != 0 and "shop" in r.stderr


def test_registry_flags_are_refused_in_store_mode(repo):
    r = refs(repo, "--fetch")
    assert r.returncode != 0 and "--from-store" in r.stderr
    r = refs(repo, "--fromstore")
    assert r.returncode != 0 and "--fromstore" in r.stderr


def test_each_writeup_gets_its_own_cited_entries(repo):
    (repo / "kit.toml").write_text('[papers.paper]\n[papers.second]\n[references]\nsource = "store"\n')
    write(repo, {"second/main.tex": MAIN, "second/sections/body.tex": r"\cite{Marlo2003}" + "\n"})
    body(repo, r"\cite{Quell2001}")
    ok(refs(repo, "--from-store"))
    assert bib(repo).split("\n\n", 1)[1] == QUELL
    assert bib(repo, "second").split("\n\n", 1)[1] == MARLO
    ok(inherited(repo))


# --- the inherited tests --------------------------------------------------------------

def test_the_inherited_tests_pass_on_a_generated_list(repo):
    ok(refs(repo, "--from-store"))
    out = ok(inherited(repo))
    assert "passed" in out


def test_a_list_entry_that_differs_from_the_store_fails(repo):
    ok(refs(repo, "--from-store"))
    store = repo.parent / "store/references.bib"
    store.write_text(store.read_text().replace("pages = {10--19}", "pages = {10--18}"))
    r = inherited(repo)
    assert r.returncode != 0
    assert "test_reference_list_is_the_stores" in r.stdout and "Quell2001" in r.stdout and "--from-store" in r.stdout


@pytest.mark.parametrize("listed,cites,says", [
    ("quell2001glow 10.9999/glow.1\n", r"\cite{quell2001glow}", "Quell2001"),
    ("Nemo2010 10.9999/absent.3\n", r"\cite{Nemo2010}", "paperstore add 10.9999/absent.3"),
])
def test_the_store_test_names_other_keys_and_missing_works(repo, listed, cites, says):
    body(repo, cites)
    write(repo, {"report/references.txt": listed, "paper/references.bib": ""})
    r = inherited(repo)
    assert r.returncode != 0
    failed = r.stdout.split("short test summary")[0]
    assert "test_reference_list_is_the_stores" in r.stdout and says in failed


def test_without_the_store_the_store_test_skips_with_a_note(repo):
    ok(refs(repo, "--from-store"))
    out = ok(inherited(repo, store=False))
    assert "not checked against the paper store" in out


# --- --adopt --------------------------------------------------------------------------

def still_to_do(r: subprocess.CompletedProcess) -> str:
    """The output of an adopt that wrote its renames and then named what is left."""
    assert r.returncode == 1 and "the renames were written; still to do" in r.stderr, r.stdout + r.stderr
    return r.stdout


def test_adopt_takes_the_stores_keys_where_the_doi_matches(repo):
    (repo / "kit.toml").write_text("[papers.paper]\n")
    body(repo, r"\citep{quell2001glow, marlo2003other} and \claim*{Quell2001/a1,Marlo2003/a2}; "
               r"\cite{nemo2010}")
    listed = ("# the list\nquell2001glow 10.9999/GLOW.1  # kept note\nmarlo2003other 10.9999/unrelated.9\n"
              "nemo2010 10.9999/absent.3\n")
    write(repo, {"report/references.txt": listed,
                 "paper/references.bib": "@article{quell2001glow,\n  doi = {10.9999/glow.1}\n}\n",
                 "step3_outputs/tables.py": 'CITE = r"\\cite{quell2001glow}"\n'})
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
    out = still_to_do(refs(repo, "--adopt"))
    assert "quell2001glow -> Quell2001" in out
    assert "marlo2003other ->" not in out and "nemo2010 ->" not in out
    assert "step3_outputs/tables.py" in out      # a key left in a file adopt does not rewrite
    assert (repo / "paper/sections/body.tex").read_text() == (
        r"\citep{Quell2001, marlo2003other} and \claim*{Quell2001/a1,Marlo2003/a2}; "
        r"\cite{nemo2010}" + "\n")
    assert (repo / "report/references.txt").read_text() == listed.replace("quell2001glow", "Quell2001")
    assert (repo / "paper/references.bib").read_text().startswith("@article{Quell2001,")


def test_adopt_refuses_a_rename_onto_a_key_in_use(repo):
    listed = "quell2001glow 10.9999/glow.1\nQuell2001 10.9999/other.4\n"
    write(repo, {"report/references.txt": listed})
    r = refs(repo, "--adopt")
    assert r.returncode != 0 and "Quell2001" in r.stderr
    assert (repo / "report/references.txt").read_text() == listed


def test_adopt_covers_every_writeup_with_a_hand_written_bibliography(repo: Path) -> None:
    (repo / "kit.toml").write_text("[papers.paper]\n[papers.second]\n")
    hand = "@article{quell2001glow,\n  doi = {10.9999/glow.1}\n}\n"
    write(repo, {"second/main.tex": MAIN, "second/sections/body.tex": r"\cite{quell2001glow}" + "\n",
                 "second/references.bib": hand, "paper/references.bib": hand})
    body(repo, r"\cite{quell2001glow}")
    assert "quell2001glow -> Quell2001" in ok(refs(repo, "--adopt"))
    for paper in ("paper", "second"):
        assert (repo / paper / "sections/body.tex").read_text() == r"\cite{Quell2001}" + "\n"
        assert bib(repo, paper).startswith("@article{Quell2001,")


# --- source = "keys": a hand-written bibliography whose keys are the store's ----------------

KEYS_TOML = '[papers.paper]\n\n[references]\nsource = "keys"\n'
HAND = "@article{Quell2001,\n  title = {Glow},\n  doi = {10.9999/glow.1}\n}\n"


def keys_test(root: Path, **kw: Path) -> subprocess.CompletedProcess:
    return run(root, "-m", "pytest", "--pyargs", "studykit.testing", "-q", "-rs", "-p", "no:cacheprovider", "-k", "cited_works_are_the_stores", **kw)


@pytest.mark.parametrize("cites,hand,says", [
    # a paper that named a work by its own key: 27 references of one real paper, found 28 Dec 2026
    (r"\cite{quell2001glow}", HAND.replace("Quell2001", "quell2001glow"), "the store holds 10.9999/glow.1 as Quell2001"),
    (r"\cite{Nemo2010}", "@article{Nemo2010,\n  doi = {10.9999/absent.3}\n}\n", "paperstore add 10.9999/absent.3"),
    (r"\cite{Quell2001}", HAND.replace("glow.1", "other.9"), "DOI 10.9999/other.9, the store 10.9999/glow.1"),
])
def test_with_source_keys_each_cited_key_is_the_stores(repo, cites, hand, says):
    write(repo, {"kit.toml": KEYS_TOML, "paper/references.bib": hand})
    body(repo, cites)
    r = keys_test(repo)
    assert r.returncode != 0 and says in r.stdout.split("short test summary")[0], r.stdout + r.stderr


def test_with_source_keys_a_hand_written_bibliography_passes_and_stays(repo):
    write(repo, {"kit.toml": KEYS_TOML, "paper/references.bib": HAND})
    body(repo, r"\cite{Quell2001}")
    out = ok(keys_test(repo))
    assert "1 passed" in out and bib(repo) == HAND
    assert "not checked against the paper store" in ok(keys_test(repo, store=False))


# --- a review's inputs (28 Dec 2026): each passed wrongly before --------------------------

NEMO = "@article{Nemo2010,\n  doi = {10.9999/absent.3}\n}\n"
UNSEEN = {
    "Citep": r"\Citep{Nemo2010}", "space-brace": r"\citep {Nemo2010}", "space-opt": r"\citep [p.~3]{Nemo2010}",
    "newline-opt": "\\citep[see][p.~3]\n{Nemo2010}", "textcite": r"\textcite{Nemo2010}",
    "url-percent": r"\url{http://x.y/a%20b} and \cite{Nemo2010}", "verb": r"\verb|%| and \cite{Nemo2010}",
    "macro": r"\newcommand{\nk}{Nemo2010}\cite{\nk}", "opt-bracket": r"\citep[{[a]}]{Nemo2010}",
    "citet-opt": r"\citet*[see][p. 3]{Nemo2010}", "citeauthor": r"\citeauthor{Nemo2010}", "nocite": r"\nocite{Nemo2010}",
    "claimstar-only": r"\claim*{Nemo2010/a1}", "claim-space": r"\claim {Nemo2010/a1}",
    "input-nobrace": r"\input extra", "subfile": r"\subfile{extra}",
}


@pytest.mark.parametrize("name", UNSEEN)
def test_every_citation_form_is_seen(repo: Path, name: str) -> None:
    write(repo, {"paper/extra.tex": "\\cite{Nemo2010}\n", "paper/references.bib": HAND + NEMO})
    body(repo, r"\cite{Quell2001} " + UNSEEN[name])
    says = "body.tex:1" if name == "macro" else "Nemo2010"
    r = refs(repo, "--from-store")
    assert r.returncode != 0 and says in r.stderr, r.stdout + r.stderr
    write(repo, {"kit.toml": KEYS_TOML})
    r = keys_test(repo)
    assert r.returncode != 0 and says in r.stdout, r.stdout


def keys_fail(root: Path, says: str) -> None:
    """The "keys" test fails and says why."""
    r = keys_test(root)
    assert r.returncode != 0 and says in r.stdout.split("short test summary")[0], r.stdout + r.stderr


@pytest.mark.parametrize("hand,says", [
    ("@article{Quell2001, title={Glow}, doi={10.9999/other.9}}\n", "10.9999/other.9"),
    ("@article{Quell2001,\n  title = {Glow},\n  doi = {10.9999/other.9}}\n", "10.9999/other.9"),
    ("@article{ Quell2001,\n  doi = {10.9999/other.9}\n}\n", "10.9999/other.9"),
    ("@article {Quell2001,\n  doi = {10.9999/other.9}\n}\n", "10.9999/other.9"),
    ("  @article{Quell2001,\n    doi = {10.9999/other.9}\n  }\n", "10.9999/other.9"),
    (HAND.replace("glow.1", "other.9") + HAND, "twice"),
])
def test_keys_reads_every_bib_layout(repo: Path, hand: str, says: str) -> None:
    write(repo, {"kit.toml": KEYS_TOML, "paper/references.bib": hand})
    body(repo, r"\cite{Quell2001}")
    keys_fail(repo, says)


def test_keys_takes_a_doi_written_as_a_url(repo: Path) -> None:
    write(repo, {"kit.toml": KEYS_TOML, "paper/references.bib": HAND.replace("10.9999", "https://doi.org/10.9999")})
    body(repo, r"\cite{Quell2001}")
    assert "1 passed" in ok(keys_test(repo))


@pytest.mark.parametrize("cite,hand,says", [
    ("Quell2001", "@article{Quell2001,\n  title = {Other}\n}\n", "this repository gives no DOI"),
    ("Osk1990", "@book{Osk1990,\n  doi = {10.9999/other.9}\n}\n", "the store's entry has no DOI"),
])
def test_keys_reports_a_doi_missing_on_one_side(repo: Path, cite: str, hand: str, says: str) -> None:
    write(repo, {"kit.toml": KEYS_TOML, "paper/references.bib": hand})
    body(repo, rf"\cite{{{cite}}}")
    keys_fail(repo, says)


def test_keys_passes_a_work_with_no_doi_on_both_sides(repo: Path) -> None:
    write(repo, {"kit.toml": KEYS_TOML,
                 "paper/references.bib": "@book{Osk1990,\n  title = {An {Invented} handbook.},\n  year = 1990\n}\n"})
    body(repo, r"\cite{Osk1990}")
    assert "1 passed" in ok(keys_test(repo))


OLD = "@article{quell2001glow,\n  doi = {10.9999/glow.1}\n}\n"
OTHER = "@article{marlo03,\n  doi = {10.9999/second.2}\n}\n"


def adopting(repo: Path, text: str, files: dict[str, str] | None = None, toml: str = "[papers.paper]\n"):
    """A hand-written writeup under git, adopted."""
    write(repo, {"kit.toml": toml, "paper/references.bib": OLD + OTHER, "paper/sections/body.tex": text + "\n",
                 **(files or {})})
    subprocess.run("git init -q && git add -A", shell=True, cwd=repo, check=True)
    return refs(repo, "--adopt")


def contents(root: Path) -> dict[str, bytes]:
    return {str(f.relative_to(root)): f.read_bytes() for f in root.rglob("*") if f.is_file() and ".git" not in f.parts}


@pytest.mark.parametrize("text,want", [
    ("\\citep{marlo03,%\nquell2001glow}", "\\citep{Marlo2003,%\nQuell2001}"),
    ("\\citep{marlo03, % second\n  quell2001glow}", "\\citep{Marlo2003, % second\n  Quell2001}"),
    ("% \\citep{todo\n\\citep{quell2001glow} x", "% \\citep{todo\n\\citep{Quell2001} x"),
    (r"\Citep{quell2001glow}", r"\Citep{Quell2001}"),
    (r"\citep [p.~3]{quell2001glow}", r"\citep [p.~3]{Quell2001}"),
])
def test_adopt_rewrites_every_citation_form(repo: Path, text: str, want: str) -> None:
    ok(adopting(repo, text))
    assert (repo / "paper/sections/body.tex").read_text() == want + "\n"


def test_adopt_rewrites_a_shared_input_and_a_crossref(repo: Path) -> None:
    still_to_do(adopting(repo, r"\input{../shared/x}", {
        "shared/x.tex": "\\cite{quell2001glow}\n",
        "paper/references.bib": OLD + "@inproceedings{Zed,\n  crossref = {quell2001glow}\n}\n"}))
    assert (repo / "shared/x.tex").read_text() == "\\cite{Quell2001}\n"
    assert "crossref = {Quell2001}" in bib(repo)


@pytest.mark.parametrize("text", [r"\newcommand{\mc}[1]{\cite{#1}}\mc{quell2001glow}",
                                  r"\newcommand{\nk}{quell2001glow}\cite{quell2001glow}\cite{\nk}",
                                  r"\let\mc\cite \mc{quell2001glow}"])
def test_adopt_writes_nothing_where_a_cite_cannot_be_read(repo: Path, text: str) -> None:
    r = adopting(repo, text)
    before = {"paper/references.bib": (OLD + OTHER).encode(), "paper/sections/body.tex": (text + "\n").encode()}
    assert r.returncode != 0 and "body.tex:1" in r.stderr, r.stdout + r.stderr
    assert {k: contents(repo)[k] for k in before} == before


@pytest.mark.parametrize("files", [
    {"paper/references.bib": OLD + "@article{Quell2001,\n  title = {Different work}\n}\n"},
    {"paper/references.bib": OLD,
     "report/references.txt": "quell2001glow 10.9999/glow.1\nQuell2001 - type=book title=Other year=2001\n"},
])
def test_adopt_never_merges_into_a_key_with_no_doi(repo: Path, files: dict[str, str]) -> None:
    r = adopting(repo, r"\cite{quell2001glow}", files)
    assert r.returncode != 0 and "Quell2001" in r.stderr, r.stdout + r.stderr
    assert {k: contents(repo)[k].decode() for k in files} == files


def test_adopt_allows_another_writeup_to_cite_the_stores_key_already(repo: Path) -> None:
    ok(adopting(repo, r"\cite{quell2001glow}", {"second/main.tex": MAIN, "second/sections/body.tex": "\\cite{Quell2001}\n",
                                                 "second/references.bib": HAND}, toml="[papers.paper]\n[papers.second]\n"))
    assert (repo / "paper/sections/body.tex").read_text() == "\\cite{Quell2001}\n"
    assert bib(repo, "second") == HAND


@pytest.mark.parametrize("entry", [OLD.replace("10.9999", "https://doi.org/10.9999"),
                                   "@article{quell2001glow, doi={10.9999/glow.1}}\n"])
def test_adopt_matches_a_doi_url_and_a_one_line_entry(repo: Path, entry: str) -> None:
    assert "quell2001glow -> Quell2001" in ok(adopting(repo, r"\cite{quell2001glow}", {"paper/references.bib": entry}))


def test_adopt_names_the_cited_keys_with_no_known_doi(repo: Path) -> None:
    out = still_to_do(adopting(repo, r"\cite{quell2001glow,nodoi99}", {"paper/references.bib": OLD + "@misc{nodoi99,\n  title={t}\n}\n"}))
    assert "no DOI" in out and "nodoi99" in out.split("no DOI")[1]


def test_adopt_keeps_each_files_line_endings(repo: Path) -> None:
    write(repo, {"kit.toml": "[papers.paper]\n"})
    (repo / "paper/sections/body.tex").write_bytes(b"a\r\n\\cite{quell2001glow}\r\nb\r")
    (repo / "paper/references.bib").write_bytes(OLD.replace("\n", "\r\n").encode())
    ok(refs(repo, "--adopt"))
    assert (repo / "paper/sections/body.tex").read_bytes() == b"a\r\n\\cite{Quell2001}\r\nb\r"
    assert (repo / "paper/references.bib").read_bytes() == OLD.replace("quell2001glow", "Quell2001").replace("\n", "\r\n").encode()


def test_nocite_all_names_the_mode_in_use(repo: Path) -> None:
    write(repo, {"kit.toml": KEYS_TOML, "paper/references.bib": HAND})
    body(repo, r"\nocite{*}")
    keys_fail(repo, 'source = "keys", cite each key')


# --- a second review's inputs (28 Dec 2026): the .bib is the gate, the build the witness ------

SHARED = {"second/main.tex": MAIN.replace("{references}", "{../paper/references}"),
          "second/sections/body.tex": "\\cite{quell2001glow}\n"}
TWO = "[papers.paper]\n[papers.second]\n"


def refused(repo: Path, r: subprocess.CompletedProcess, before: dict[str, bytes], says: str) -> None:
    """adopt exited 1 with a message, not a traceback, and wrote nothing."""
    assert r.returncode == 1 and says in r.stderr and "Traceback" not in r.stderr, r.stdout + r.stderr
    assert contents(repo) == before


def prepared(repo: Path, text: str, files: dict[str, str] | None = None, toml: str = "[papers.paper]\n") -> dict[str, bytes]:
    """The writeup of `adopting`, written and staged but not yet adopted."""
    write(repo, {"kit.toml": toml, "paper/references.bib": OLD + OTHER, "paper/sections/body.tex": text + "\n",
                 **(files or {})})
    subprocess.run("git init -q && git add -A", shell=True, cwd=repo, check=True)
    return contents(repo)


# 1: a file that cannot be written left a half-renamed repository, and the rerun printed success
def test_adopt_writes_nothing_if_one_file_cannot_be_written(repo: Path) -> None:
    before = prepared(repo, r"\cite{quell2001glow}", SHARED, TWO)
    (repo / "second/sections/body.tex").chmod(0o444)
    refused(repo, refs(repo, "--adopt"), before, "second/sections/body.tex")


def test_adopt_restores_the_files_if_a_write_fails_midway(repo: Path) -> None:
    before = prepared(repo, r"\cite{quell2001glow}", SHARED, TWO)
    fail = ("import os, sys\nfrom studykit import storerefs\nreal, n = os.replace, []\n"
            "def replace(a, b):\n    n.append(b)\n    if len(n) == 2:\n        raise OSError(28, 'no space left')\n"
            "    real(a, b)\nos.replace = replace\nstorerefs.adopt()\n")
    refused(repo, run(repo, "-c", fail), before, "no space left")


def test_adopt_on_a_half_done_repository_does_not_report_success(repo: Path) -> None:
    prepared(repo, r"\cite{Quell2001}", {**SHARED, "paper/references.bib": HAND}, TWO)
    r = refs(repo, "--adopt")
    assert r.returncode == 1 and "quell2001glow" in r.stderr and "still to do" in r.stderr, r.stdout + r.stderr


# 2: a .bib outside the repository was read by LaTeX and not by the kit
def test_a_bib_outside_the_repository_fails(repo: Path) -> None:
    (repo.parent / "lib.bib").write_text(OLD)
    before = prepared(repo, r"\cite{quell2001glow}", {"paper/main.tex": MAIN.replace("{references}", "{../../lib}"),
                                                      "paper/references.bib": ""})
    refused(repo, refs(repo, "--adopt"), before, "paper/main.tex:6")
    write(repo, {"kit.toml": KEYS_TOML})
    keys_fail(repo, "outside the repository")


def test_a_named_bib_that_is_not_there_fails(repo: Path) -> None:
    write(repo, {"kit.toml": KEYS_TOML, "paper/references.bib": HAND,
                 "paper/main.tex": MAIN.replace("{references}", "{references,gone}")})
    body(repo, r"\cite{Quell2001}")
    keys_fail(repo, "paper/main.tex:6")


# 3: adopt left an old key under a command the scanner does not read, and exited 0
@pytest.mark.parametrize("text,files,where", [
    (r"\textcquote{quell2001glow}{x} \cite{quell2001glow}", {}, "body.tex:1"),
    (r"\bibentry{quell2001glow}", {}, "body.tex:1"),
    (r"\blockcquote{quell2001glow}{x}", {}, "body.tex:1"),
    (r"x", {"paper/references.bib": OLD + "@article{Marlo2003,\n  doi = {10.9999/second.2},\n  related = {quell2001glow}\n}\n"},
     "references.bib:6"),
])
def test_adopt_refuses_an_old_key_anywhere(repo: Path, text: str, files: dict[str, str], where: str) -> None:
    before = prepared(repo, text, files)
    refused(repo, refs(repo, "--adopt"), before, where)


def test_adopt_takes_no_notice_of_comments_labels_and_longer_keys(repo: Path) -> None:
    prepared(repo, "% \\bibentry{quell2001glow}\n\\label{quell2001glow}\\ref{quell2001glow} quell2001glow-b "
                   "xquell2001glow \\cite{quell2001glow}")
    assert "quell2001glow -> Quell2001" in ok(refs(repo, "--adopt"))


# 4: a citation through a command the scanner does not know passed both checks
def test_keys_holds_every_bib_entry_not_only_the_cited(repo: Path) -> None:
    write(repo, {"kit.toml": KEYS_TOML, "paper/references.bib": HAND + NEMO})
    body(repo, r"\cite{Quell2001} \textcquote{Nemo2010}{x}")
    keys_fail(repo, "Nemo2010")


def fake_tex(repo: Path, aux: str) -> None:
    """A tectonic that "builds" by writing this .aux and an empty log, so no TeX install is needed."""
    f = repo / ".pixi/envs/paper/bin/tectonic"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(f"#!{sys.executable}\nimport sys, pathlib\nout = pathlib.Path(sys.argv[sys.argv.index('--outdir') + 1])\n"
                 f"(out / 'main.log').write_text('')\n"
                 f"if '--keep-intermediates' in sys.argv:\n    (out / 'main.aux').write_text({aux!r})\n")
    f.chmod(0o755)


@pytest.mark.parametrize("aux", ["\\citation{Quell2001,Marlo2003}\n", "\\abx@aux@cite{0}{Marlo2003}\n",
                                 "\\abx@aux@cite{Marlo2003}\n"])
def test_a_key_the_build_cites_and_the_scanner_missed_fails(repo: Path, aux: str) -> None:
    write(repo, {"kit.toml": KEYS_TOML, "paper/references.bib": HAND})
    body(repo, r"\cite{Quell2001}")
    fake_tex(repo, "\\citation{Quell2001}\n\\citation{REVTEX42Control}\n" + aux)
    r = run(repo, "-m", "pytest", "--pyargs", "studykit.testing", "-q", "-p", "no:cacheprovider", "-k", "build_cites")
    assert r.returncode != 0 and "Marlo2003: cited through a command or file the scanner does not read" in r.stdout, r.stdout


# 5: a volume number or a \newcites title was reported as a key
@pytest.mark.parametrize("text", [r"\volcite{2}{Quell2001}", r"\pvolcite[a]{2}[5]{Quell2001}",
                                  r"\volcites{2}{Quell2001}{3}[4]{Quell2001}", r"\newcites{sup}{Supplementary}\citesup{Quell2001}"])
def test_the_key_of_a_volcite_is_read_and_no_number_is(repo: Path, text: str) -> None:
    write(repo, {"kit.toml": KEYS_TOML, "paper/references.bib": HAND})
    body(repo, text)
    assert "1 passed" in ok(keys_test(repo))


# 6: a quoted, missing or packaged file hid its citations
@pytest.mark.parametrize("text,says", [(r'\input{"extra"}', "Nemo2010"), (r'\input "extra"', "Nemo2010"),
                                       (r'\input{"my file"}', "Nemo2010"), (r"\input{nofile}", "body.tex:1"),
                                       (r"\include{nofile}", "body.tex:1"), (r"\usepackage{mine}", "Nemo2010")])
def test_quoted_missing_and_packaged_files(repo: Path, text: str, says: str) -> None:
    write(repo, {"kit.toml": KEYS_TOML, "paper/references.bib": HAND, "paper/extra.tex": "\\cite{Nemo2010}\n",
                 "paper/my file.tex": "\\cite{Nemo2010}\n",
                 "paper/mine.sty": "\\newcommand{\\a}[1]{\\cite{#1}}\\newcommand{\\n}{\\cite{Nemo2010}}\n"})
    body(repo, r"\input{glyphtounicode} " + text)
    keys_fail(repo, says)


# 7: a file that is not UTF-8 gave a traceback
def test_a_file_that_is_not_utf8_is_named(repo: Path) -> None:
    before = prepared(repo, "x")
    (repo / "paper/sections/body.tex").write_bytes("caf\xe9 \\cite{quell2001glow}\n".encode("latin1"))
    before["paper/sections/body.tex"] = (repo / "paper/sections/body.tex").read_bytes()
    refused(repo, refs(repo, "--adopt"), before, "body.tex is not UTF-8")


# 8: a chain or swap was refused as "still cites", naming no way out
@pytest.mark.parametrize("first,second", [("10.9999/second.2", "10.9999/glow.1")])
@pytest.mark.parametrize("keys", [("Quell2001", "marlo03"), ("Quell2001", "Marlo2003")])
def test_adopt_says_why_a_chain_is_refused(repo: Path, keys: tuple[str, str], first: str, second: str) -> None:
    hand = "".join(f"@article{{{k},\n  doi = {{{d}}}\n}}\n" for k, d in zip(keys, (first, second)))
    before = prepared(repo, rf"\cite{{{keys[0]},{keys[1]}}}", {"paper/references.bib": hand})
    refused(repo, refs(repo, "--adopt"), before, "would exchange names")


def test_a_claim_on_the_stores_key_is_not_reported_as_having_no_doi(repo: Path) -> None:
    """A real paper's claims name the store's keys while its .bib has its own: one line per work, the rename."""
    write(repo, {"kit.toml": KEYS_TOML, "paper/references.bib": OLD})
    body(repo, r"\cite{quell2001glow} \claim*{Quell2001/a1}")
    r = keys_test(repo)
    assert "as Quell2001" in r.stdout and "gives no DOI" not in r.stdout, r.stdout


# --- a third review's inputs (28 Dec 2026), from real tectonic builds -----------------------

TYPED = ("\\begin{thebibliography}{9}\n\\bibitem{Quell2001} WRONG WORK.\n\\bibitem{Nemo2010} UNHELD WORK.\n"
         "\\end{thebibliography}\n")


@pytest.mark.parametrize("files,says", [
    ({"paper/main.tex": MAIN.replace("\\bibliography{references}", TYPED)}, "paper/main.tex:6"),
    ({"paper/main.tex": MAIN.replace("\\bibliography{references}", "\\input{main.bbl}"), "paper/main.bbl": TYPED},
     "paper/main.bbl:1"),
    ({"paper/sections/body.tex": "\\cite{Quell2001}\n\\bibitem [Zed(1999)]{Quell2001} x\n"}, "body.tex:2"),
])
def test_a_typed_bibliography_fails(repo: Path, files: dict[str, str], says: str) -> None:
    write(repo, {"kit.toml": KEYS_TOML, "paper/references.bib": HAND,
                 "paper/sections/body.tex": "\\cite{Quell2001}\n", **files})
    keys_fail(repo, says)
    keys_fail(repo, "typed bibliography")


def test_a_class_that_defines_bibitem_is_no_typed_bibliography(repo: Path) -> None:
    write(repo, {"kit.toml": KEYS_TOML, "paper/references.bib": HAND, "paper/sections/body.tex": "\\cite{Quell2001}\n",
                 "paper/mine.sty": "\\let\\old\\bibitem\n\\renewcommand{\\bibitem}[1]{\\old{#1}}\n"
                                   "\\renewenvironment{thebibliography}[1]{}{}\n"})
    body(repo, r"\usepackage{mine}\cite{Quell2001}")
    assert "1 passed" in ok(keys_test(repo))


def build_test(repo: Path, aux: str) -> subprocess.CompletedProcess:
    """The build witness on a faked build that wrote this .aux."""
    write(repo, {"kit.toml": KEYS_TOML, "paper/references.bib": HAND})
    body(repo, r"\cite{Quell2001}")
    fake_tex(repo, aux)
    return run(repo, "-m", "pytest", "--pyargs", "studykit.testing", "-q", "-p", "no:cacheprovider", "-k", "build_cites")


@pytest.mark.parametrize("aux,says", [
    ("\\citation{Quell2001}\n\\bibdata{other}\n", "other.bib"),
    ("\\citation{Quell2001}\n\\bibdata{references,../lib}\n", "lib.bib"),
    ("\\citation{Quell2001}\n\\bibcite{Quell2001}{1}\n", "from no .bib file"),
    ("\\citation{Quell2001,Osk1990}\n\\bibdata{references}\n", "Osk1990: cited, but no .bib entry"),
])
def test_the_build_reads_only_the_checked_bibliography(repo: Path, aux: str, says: str) -> None:
    r = build_test(repo, aux)
    assert r.returncode != 0 and says in r.stdout, r.stdout


@pytest.mark.parametrize("aux", [
    "\\citation{Quell2001}\n\\bibdata{references}\n\\bibcite{Quell2001}{1}\n",
    "\\citation{REVTEX42Control}\n\\citation{Quell2001}\n\\bibdata{mainNotes,references}\n",
    "\\bibdata{main-blx,references}\n\\citation{biblatex-control}\n\\citation{Quell2001}\n",
])
def test_the_control_files_of_a_class_are_no_bibliography(repo: Path, aux: str) -> None:
    assert "1 passed" in ok(build_test(repo, aux))


# the lines tectonic wrote on 28 Dec 2026 for an unknown key: natbib, natbib's \nocite, revtex, biblatex
# (backend=bibtex), the plain kernel, and a natbib line broken at TeX's 79 columns
@pytest.mark.parametrize("log", [
    "Package natbib Warning: Citation `Nope1' on page 1 undefined on input line 1.\n",
    "Package natbib Warning: Citation `Nope3' undefined on input line 1.\n",
    "Package natbib Warning: There were undefined citations.\n",
    "LaTeX Warning: Citation 'Nope1' on page 1 undefined on input line 1.\n",
    "LaTeX Warning: Citation `Nope1' on page 1 undefined on input line 1.\n",
    "LaTeX Warning: There were undefined references.\n",
    "Package natbib Warning: Citation `AVeryLongInventedKeyOfAWork2001' on page 1 un\ndefined on input line 1.\n",
])
def test_an_undefined_citation_fails_the_build(repo: Path, log: str) -> None:
    r = run(repo, "-c", f"from studykit import testing; testing._clean_log('paper', {log!r})")
    assert r.returncode != 0 and "AssertionError" in r.stderr and "undefined" in r.stderr, r.stderr


def test_keys_fails_a_cited_key_with_no_entry(repo: Path) -> None:
    write(repo, {"kit.toml": KEYS_TOML, "paper/references.bib": HAND})
    body(repo, r"\cite{Quell2001,Osk1990}")
    keys_fail(repo, "Osk1990: cited, but no .bib entry")


def test_adopt_with_nocite_all_does_not_report_success(repo: Path) -> None:
    r = adopting(repo, r"\cite{quell2001glow}\nocite{*}")
    assert r.returncode == 1 and "cite each key" in r.stderr and "renames were written" in r.stderr, r.stdout + r.stderr


def test_adopt_says_the_build_check_was_not_run(repo: Path) -> None:
    out = ok(adopting(repo, r"\usepackage{mine}\cite{quell2001glow}\mc{Osk1990}", {
        "paper/references.bib": OLD + "@book{Osk1990,\n  title={An Invented Handbook},\n  year={1990}\n}\n",
        "paper/mine.sty": "\\newcommand{\\mc}[1]{\\citep{#1}}\n"}))
    said = [l for l in out.splitlines() if "build check was not run" in l]
    assert len(said) == 1 and "pytest --pyargs studykit.testing" in said[0], out


INTERRUPT = """import os, signal
from studykit import references
real, n = os.replace, []
def replace(a, b):
    n.append(b)
    if len(n) == {at}:
        {does}
    real(a, b)
os.replace = replace
references.main(["--adopt"])
"""


@pytest.mark.parametrize("does,code", [("raise KeyboardInterrupt", 130), ("os.kill(os.getpid(), signal.SIGTERM)", 143),
                                       ("raise SystemExit('stopped')", 1)])
@pytest.mark.parametrize("at", [1, 2, 3])
def test_an_interrupted_adopt_puts_the_files_back(repo: Path, at: int, does: str, code: int) -> None:
    before = prepared(repo, r"\cite{quell2001glow}", SHARED, TWO)
    r = run(repo, "-c", INTERRUPT.format(at=at, does=does))
    assert r.returncode == code and "Traceback" not in r.stderr and len(r.stderr.strip().splitlines()) == 1, r.stderr
    assert contents(repo) == before


def test_adopt_refuses_after_one_that_was_killed(repo: Path) -> None:
    before = prepared(repo, r"\cite{quell2001glow}")
    (repo / "paper/sections/.adopt-k3f9").write_text("half")
    r = refs(repo, "--adopt")
    before["paper/sections/.adopt-k3f9"] = b"half"
    refused(repo, r, before, "an earlier adopt was killed while writing")
    assert ".adopt-k3f9" in r.stderr and "git checkout" in r.stderr


def test_adopt_takes_no_prose_for_a_key(repo: Path) -> None:
    text = ("We ran PyTorch, in PyTorch.\\cite{PyTorch}\n\\section{Using PyTorch}\\caption{PyTorch timings}\n"
            "\\begin{verbatim}\n{PyTorch}\n\\end{verbatim}\n\\verb|{PyTorch}|")
    lib = "@article{PyTorch,\n  title = {{PyTorch: a library}},\n  note = {PyTorch},\n  doi = {10.9999/glow.1}\n}\n"
    out = ok(adopting(repo, text, {"paper/references.bib": lib}))
    assert "PyTorch -> Quell2001" in out
    assert (repo / "paper/sections/body.tex").read_text() == text.replace("\\cite{PyTorch}", "\\cite{Quell2001}") + "\n"


@pytest.mark.parametrize("field", ["xdata", "related", "entryset", "ids"])
def test_adopt_refuses_an_old_key_in_a_key_field(repo: Path, field: str) -> None:
    before = prepared(repo, "x", {"paper/references.bib": OLD + "@misc{Zed,\n  %s = {a, quell2001glow}\n}\n" % field})
    refused(repo, refs(repo, "--adopt"), before, "references.bib:5")


BOOK = "@book{Osk1990,\n  title = {%s},\n  year = {%s}%s\n}\n"


@pytest.mark.parametrize("entry,says", [
    (BOOK % ("Entirely different", 1990, ""), ["Entirely different", "An Invented Handbook"]),
    (BOOK % ("An Invented Handbook", 1999, ""), ["1999", "1990"]),
    (BOOK % ("An Invented Handbook", 1990, ",\n  url = {https://doi.org/10.1/zed}"), ["gives DOI 10.1/zed"]),
])
def test_a_work_with_no_doi_is_matched_on_title_and_year(repo: Path, entry: str, says: list[str]) -> None:
    write(repo, {"kit.toml": KEYS_TOML, "paper/references.bib": entry})
    body(repo, r"\cite{Osk1990}")
    for s in says:
        keys_fail(repo, s)


def test_a_doi_url_in_the_store_is_the_works_doi(repo: Path) -> None:
    (repo.parent / "store/references.bib").write_text(STORE_BIB.replace("  doi = {10.9999/glow.1},\n", ""))
    write(repo, {"kit.toml": KEYS_TOML, "paper/references.bib": HAND})
    body(repo, r"\cite{Quell2001}")
    assert "1 passed" in ok(keys_test(repo))


@pytest.mark.parametrize("hand,says", [
    ("@article{Quell2001,\n  doi = {10.1/zed},\n  doi = {10.9999/glow.1}\n}\n",
     ["paper/references.bib:1", "Quell2001", "doi twice"]),
    (HAND + "@ article{Osk1990,\n  doi = {10.1/zed}\n}\n", ["Osk1990"]),
])
def test_a_bib_is_read_as_bibtex_reads_it(repo: Path, hand: str, says: list[str]) -> None:
    write(repo, {"kit.toml": KEYS_TOML, "paper/references.bib": hand})
    body(repo, r"\cite{Quell2001}")
    for s in says:
        keys_fail(repo, s)


@pytest.mark.parametrize("env", ["filecontents", "filecontents*"])
def test_a_source_that_writes_its_bib_fails(repo: Path, env: str) -> None:
    write(repo, {"kit.toml": KEYS_TOML, "paper/references.bib": HAND,
                 "paper/main.tex": f"\\begin{{{env}}}[overwrite]{{references.bib}}\n\\end{{{env}}}\n" + MAIN})
    body(repo, r"\cite{Quell2001}")
    keys_fail(repo, "paper/main.tex:1")


def test_a_merged_reference_star_is_no_part_of_the_key(repo: Path) -> None:
    text = r"\cite{quell2001glow,*marlo03}"
    ok(adopting(repo, text))
    assert (repo / "paper/sections/body.tex").read_text() == "\\cite{Quell2001,*Marlo2003}\n"
    write(repo, {"kit.toml": KEYS_TOML})
    assert "1 passed" in ok(keys_test(repo))
    fake_tex(repo, "\\citation{Quell2001}\n\\citation{*Marlo2003}\n\\bibdata{mainNotes,references}\n")
    assert "1 passed" in ok(run(repo, "-m", "pytest", "--pyargs", "studykit.testing", "-q", "-p", "no:cacheprovider",
                                "-k", "build_cites"))


def test_the_ieee_control_entry_is_no_work(repo: Path) -> None:
    lib = '@IEEEtranBSTCTL{BSTcontrol,\n  CTLuse_forced_etal = "yes"\n}\n' + HAND
    write(repo, {"kit.toml": KEYS_TOML, "paper/references.bib": lib})
    body(repo, r"\bstctlcite{BSTcontrol}\cite{Quell2001}")
    assert "1 passed" in ok(keys_test(repo))
    fake_tex(repo, "\\citation{BSTcontrol}\n\\citation{Quell2001}\n\\bibdata{references}\n")
    assert "1 passed" in ok(run(repo, "-m", "pytest", "--pyargs", "studykit.testing", "-q", "-p", "no:cacheprovider",
                                "-k", "build_cites"))


def _spoil(name: str, data: bytes):
    """Writes bytes at a path relative to the repository."""
    def f(repo: Path) -> None:
        (repo / name).parent.mkdir(parents=True, exist_ok=True)
        (repo / name).write_bytes(data)
    return f


UNREADABLE = {
    "list-no-doi": (_spoil("report/references.txt", b"quell2001glow\n"), "report/references.txt:1"),
    "list-latin": (_spoil("report/references.txt", b"quell2001glow 10.9999/glow.1 # caf\xe9\n"), "report/references.txt"),
    "no-main": (lambda repo: (repo / "paper/main.tex").unlink(), "main.tex"),
    "store-bib": (_spoil("../store/references.bib", b"@article{A,\n title={x}\n junk\n}\n"), "store/references.bib:1"),
    "store-records": (_spoil("../store/records.json", b"{"), "store/records.json:1"),
    "brace": (_spoil("paper/references.bib", b"\n@article{quell2001glow,\n  title = {{A},\n  doi = {10.9999/glow.1}\n}\n"),
              "paper/references.bib:2"),
    "quote": (_spoil("paper/references.bib", b'@article{quell2001glow,\n  title = "A,\n  doi = {10.9999/glow.1}\n}\n'),
              "paper/references.bib:1"),
    "cut-off": (_spoil("paper/references.bib", b"@article{quell2001glow,\n  title ="), "paper/references.bib:1"),
}


@pytest.mark.parametrize("name", UNREADABLE)
def test_an_input_that_cannot_be_read_is_named_in_one_line(repo: Path, name: str) -> None:
    spoil, says = UNREADABLE[name]
    prepared(repo, r"\cite{quell2001glow}")
    spoil(repo)
    before = contents(repo)
    r = refs(repo, "--adopt")
    refused(repo, r, before, says)
    assert len(r.stderr.strip().splitlines()) == 1 and "the store's references.bib: a brace" not in r.stderr, r.stderr
    write(repo, {"kit.toml": KEYS_TOML})
    r = keys_test(repo)
    assert r.returncode != 0 and says in r.stdout and "Traceback (most recent" not in r.stdout, r.stdout


def test_a_file_name_that_is_not_utf8_is_no_crash(repo: Path) -> None:
    prepared(repo, r"\cite{quell2001glow}")
    Path(os.fsdecode(os.fsencode(repo) + b"/caf\xe9.tex")).write_text("\\cite{quell2001glow}\n")
    r = refs(repo, "--adopt")
    assert "Traceback" not in r.stderr and r.returncode == 1 and ".tex:1" in r.stderr, r.stdout + r.stderr


def test_adopt_without_git_searches_every_file_and_says_so(repo: Path) -> None:
    prepared(repo, r"\cite{quell2001glow}")
    env = {"PATH": "/nonexistent", "PYTHONPATH": str(SRC), "PAPERSTORE": str(repo.parent / "store")}
    r = subprocess.run([sys.executable, "-m", "studykit", "references", "--adopt"], cwd=repo, env=env,
                       capture_output=True, text=True)
    assert r.returncode == 0 and "git is not on PATH" in r.stdout and "Traceback" not in r.stderr, r.stdout + r.stderr


@pytest.mark.parametrize("claim", [r"\claim*{Marlo2003/a1}", r"\claim{Marlo2003/a1}"])
def test_adopt_never_repoints_a_claim_that_names_a_store_key(repo: Path, claim: str) -> None:
    before = prepared(repo, "\\cite{Marlo2003}\n" + claim,
                      {"paper/references.bib": OLD.replace("quell2001glow", "Marlo2003")})
    refused(repo, refs(repo, "--adopt"), before, "body.tex:2")


# --- a fourth review: the kit used on real papers as an author would (28 Dec 2026) ----------

SPEC_TASK = ("[workspace]\nname = \"t\"\n[tasks]\n"
             f"test = \"PYTHONPATH={SRC} {sys.executable} -m pytest --pyargs studykit.testing -q -rs "
             "-p no:cacheprovider -k cited_works\"\n")
NOT_CHECKED = "citations not checked against the paper store: none found; set PAPERSTORE"


def pushed(tmp_path: Path, monkeypatch, cite: str, toml: str = KEYS_TOML, task: str = SPEC_TASK) -> tuple[Path, str]:
    """A committed paper repository with a pre-push check, and the commit; no store beside it."""
    monkeypatch.delenv("PAPERSTORE", raising=False)
    r = tmp_path / "work" / "repo"
    hand = HAND + "@article{Nemo2010,\n  doi = {10.9999/absent.3}\n}\n"
    write(r, {"kit.toml": toml + "\n[prepush]\nchecks = [\"test\"]\n", "pixi.toml": task, "pixi.lock": "lock\n",
              "paper/main.tex": MAIN, "paper/sections/body.tex": cite + "\n", "paper/references.bib": hand,
              ".gitignore": ".pixi/\n"})
    (r / ".pixi/envs/default/bin").mkdir(parents=True)
    subprocess.run("git init -q && git add -A && git -c user.name=t -c user.email=t@t commit -qm one",
                   shell=True, cwd=r, check=True)
    return r, subprocess.run(["git", "rev-parse", "HEAD"], cwd=r, capture_output=True, text=True).stdout.strip()


def fixture_store(at: Path) -> None:
    """The invented store at a folder."""
    write(at, {"references.bib": STORE_BIB, "records.json": json.dumps(RECORDS)})


def checks(r: Path, sha: str) -> tuple[int, str]:
    """The push's checks: exit code and log."""
    log = r.parent / "push.log"
    return prepush.run_checks(str(r), sha, str(log)), log.read_text()


@pytest.mark.parametrize("where", ["sibling", "env", "relative"])
def test_a_push_checks_the_citations_against_the_pushing_checkouts_store(tmp_path, monkeypatch, where) -> None:
    r, sha = pushed(tmp_path, monkeypatch, r"\cite{Nemo2010}")
    fixture_store(r.parent / ("thesis-papers" if where == "sibling" else "elsewhere"))
    if where != "sibling":
        monkeypatch.setenv("PAPERSTORE", str(r.parent / "elsewhere") if where == "env" else "../elsewhere")
    monkeypatch.chdir(r)
    code, log = checks(r, sha)
    assert code != 0 and "paperstore add 10.9999/absent.3" in log and NOT_CHECKED not in log, log


def test_a_push_of_right_keys_passes_with_the_store(tmp_path, monkeypatch) -> None:
    r, sha = pushed(tmp_path, monkeypatch, r"\cite{Quell2001}")
    write(r, {"paper/references.bib": HAND})
    subprocess.run("git -c user.name=t -c user.email=t@t commit -qam two", shell=True, cwd=r, check=True)
    sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=r, capture_output=True, text=True).stdout.strip()
    fixture_store(r.parent / "thesis-papers")
    code, log = checks(r, sha)
    assert code == 0 and "1 passed" in log and NOT_CHECKED not in log, log


def test_a_push_without_a_store_goes_on_and_says_so(tmp_path, monkeypatch) -> None:
    r, sha = pushed(tmp_path, monkeypatch, r"\cite{Nemo2010}")
    code, log = checks(r, sha)
    assert code == 0 and log.count(NOT_CHECKED) == 1, log


def test_a_push_with_a_wrong_paperstore_is_refused(tmp_path, monkeypatch) -> None:
    r, sha = pushed(tmp_path, monkeypatch, r"\cite{Quell2001}")
    (tmp_path / "empty").mkdir()
    monkeypatch.setenv("PAPERSTORE", str(tmp_path / "empty"))
    code, log = checks(r, sha)
    assert code != 0 and str(tmp_path / "empty") in log, log


def test_a_push_of_a_list_mode_repository_gets_no_store(tmp_path, monkeypatch) -> None:
    r, sha = pushed(tmp_path, monkeypatch, "x", toml="[papers.paper]\n",
                    task="[workspace]\nname = \"t\"\n[tasks]\ntest = 'test -z \"$PAPERSTORE\"'\n")
    fixture_store(r.parent / "thesis-papers")
    monkeypatch.setenv("PAPERSTORE", str(r.parent / "thesis-papers"))
    code, log = checks(r, sha)
    assert code == 0 and NOT_CHECKED not in log, log


@pytest.mark.parametrize("toml,store,want", [(KEYS_TOML, True, "thesis-papers"), (KEYS_TOML, False, NOT_CHECKED),
                                             ("[papers.paper]\n", True, "[]")])
def test_a_fresh_clone_gets_the_store_only_in_a_store_mode(tmp_path, monkeypatch, toml, store, want) -> None:
    r, _ = pushed(tmp_path, monkeypatch, "x", toml=toml)
    if store:
        fixture_store(r.parent / "thesis-papers")
    code, out = fresh.run(r, 'echo "[$PAPERSTORE]"')
    assert code == 0 and want in out, out


@pytest.mark.parametrize("test", ["cited_works_are_the_stores", "reference_list_is_the_stores"])
def test_a_paperstore_that_holds_no_store_fails(repo: Path, test: str) -> None:
    ok(refs(repo, "--from-store"))
    r = run(repo, "-m", "pytest", "--pyargs", "studykit.testing", "-q", "-p", "no:cacheprovider", "-k", test,
            store=repo / "nowhere")
    assert r.returncode != 0 and str(repo / "nowhere") in r.stdout, r.stdout


@pytest.mark.parametrize("entry,says", [
    ("@article{Quell2001,\n  title = {Glow},\n  date = {2001},\n  doi = {10.9999/glow.1}\n}\n", "date and no year"),
    ("@article{Quell2001,\n  title = {Glow},\n  journaltitle = {J},\n  year = {2001},\n  doi = {10.9999/glow.1}\n}\n",
     "journaltitle and no journal"),
])
def test_a_pasted_store_entry_that_prints_short_fails(repo: Path, entry: str, says: str) -> None:
    write(repo, {"kit.toml": KEYS_TOML, "paper/references.bib": entry})
    body(repo, r"\cite{Quell2001}")
    for s in (says, "Quell2001", "paper/references.bib"):
        keys_fail(repo, s)


def test_entry_prints_the_stores_entry_ready_to_paste(repo: Path) -> None:
    assert ok(refs(repo, "--entry", "Quell2001", "Osk1990")) == QUELL + "\n" + OSK
    r = refs(repo, "--entry", "Nemo2010")
    assert r.returncode == 1 and "Nemo2010" in r.stderr and "Traceback" not in r.stderr, r.stderr


def test_the_missing_entry_message_names_the_command(repo: Path) -> None:
    write(repo, {"kit.toml": KEYS_TOML, "paper/references.bib": HAND})
    body(repo, r"\cite{Quell2001,Osk1990}")
    keys_fail(repo, "no .bib entry of paper has it: python -m studykit references --entry Osk1990")


def software(repo: Path, entry: str, kind: str = "software") -> str:
    """The bibliography --from-store renders for one invented tool."""
    (repo.parent / "store/references.bib").write_text("@software{Marlo2020,\n  author = {Marlo, Ben},\n"
                                                      f"  title = {{A Tool}},\n  date = {{2020}},\n  {entry}\n}}\n")
    record = _record("A Tool", [("Marlo", "Ben")], 2020)
    record.update(type=kind, **({"publisher": "Nobody"} if "nopublisher" not in entry else {}))
    del record["container-title"]
    (repo.parent / "store/records.json").write_text(json.dumps({"10.9999/tool.4": record}))
    body(repo, r"\cite{Marlo2020}")
    ok(refs(repo, "--from-store"))
    return bib(repo)


@pytest.mark.parametrize("entry,says,lacks", [
    ("version = {1.2},\n  doi = {10.9999/tool.4}", ["howpublished = {Nobody, version 1.2}", "version = {1.2}"], []),
    ("doi = {10.9999/tool.4}", ["howpublished = {Nobody}"], ["version"]),
    ("note = {nopublisher},\n  doi = {10.9999/tool.4}", [], ["version", "howpublished"]),
    ("version = {1.2}", ["howpublished = {version 1.2}"], []),
])
def test_software_prints_its_version_and_no_empty_label(repo: Path, entry, says, lacks) -> None:
    text = software(repo, entry).split("\n\n", 1)[1]                  # the entries, not the header
    assert all(s in text for s in says) and not any(s in text for s in lacks), text


def test_a_version_override_reaches_a_hand_listed_tool(repo: Path) -> None:
    (repo / "kit.toml").write_text("[papers.paper]\n")
    record = {"type": "software", "title": "A Tool", "publisher": "Nobody", "issued": {"date-parts": [[2020]]},
              "author": [{"family": "Marlo", "given": "Ben"}]}
    write(repo, {"report/references.txt": "Marlo2020 10.9999/tool.4 version=2.0\n",
                 "report/references.json": json.dumps({"10.9999/tool.4": record})})
    ok(refs(repo))
    assert "howpublished = {Nobody, version 2.0}" in bib(repo)


HAND_LIST = "# keep this remark\nQuell2001 10.9999/glow.1  # checked by hand\nMarlo2003 10.9999/second.2\nOsk1990 - type=book year=1990\n"
HAND_BIB = ("% my own remark\n" + QUELL.replace("Glow of Invented Crystals", "Glow of invented crystals")
            .replace("van der Berg", "van der Bérg") + MARLO + OSK)


def test_from_store_writes_nothing_over_hand_corrections(repo: Path) -> None:
    write(repo, {"report/references.txt": HAND_LIST, "paper/references.bib": HAND_BIB})
    r = refs(repo, "--from-store")
    said = r.stdout + r.stderr
    assert r.returncode == 1 and "Traceback" not in said, said
    for s in ("Quell2001 title: {Glow of invented crystals} -> {Glow of Invented Crystals}", "Bérg", "keep this remark",
              "checked by hand", "my own remark", 'source = "keys"', "--replace", "nothing written"):
        assert s in said, (s, said)
    assert "Marlo2003 title" not in said
    assert bib(repo) == HAND_BIB and (repo / "report/references.txt").read_text() == HAND_LIST
    assert not (repo / "report/references.json").exists()
    assert "1 entry" in said
    ok(refs(repo, "--from-store", "--replace"))
    assert "Glow of Invented Crystals" in bib(repo)


def test_a_regeneration_counts_the_entries_that_changed(repo: Path) -> None:
    ok(refs(repo, "--from-store"))
    assert "text changed in 0 entries" in ok(refs(repo, "--from-store"))
    store = repo.parent / "store/references.bib"
    store.write_text(store.read_text().replace("pages = {10--19}", "pages = {10--18}"))
    assert "text changed in 1 entry" in ok(refs(repo, "--from-store"))


DRAFT = "\\cite{quell2001glow}\\claim*{Quell2001/a1}\n% \\cite{quell2001glow}\n"


def test_adopt_renames_in_every_tracked_source(repo: Path) -> None:
    prepared(repo, "x", {"plan/draft.tex": DRAFT, "tools/mine.sty": "\\newcommand{\\n}{\\citep{quell2001glow}}\n"})
    ok(refs(repo, "--adopt"))
    assert (repo / "plan/draft.tex").read_text() == DRAFT.replace("\\cite{quell2001glow}\\", "\\cite{Quell2001}\\")
    assert (repo / "tools/mine.sty").read_text() == "\\newcommand{\\n}{\\citep{Quell2001}}\n"


def test_adopt_leaves_an_untracked_source_and_says_the_remedy(repo: Path) -> None:
    before = prepared(repo, "x")
    write(repo, {"notes/draft.tex": "\n\\cite{quell2001glow}\n"})
    before["notes/draft.tex"] = b"\n\\cite{quell2001glow}\n"
    r = refs(repo, "--adopt")
    refused(repo, r, before, "notes/draft.tex:2: quell2001glow -> Quell2001")
    assert r.stderr.strip().splitlines()[-1].startswith("Write the new key"), r.stderr


def test_adopt_lists_what_it_cannot_rewrite_with_the_new_key(repo: Path) -> None:
    before = prepared(repo, r"\textcquote{quell2001glow}{x}")
    r = refs(repo, "--adopt")
    refused(repo, r, before, "paper/sections/body.tex:1: quell2001glow -> Quell2001")
    assert r.stderr.strip().splitlines()[-1].startswith("Write the new key"), r.stderr
