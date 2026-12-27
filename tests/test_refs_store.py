r"""kit.toml `[references] source = "store"`: a writeup's references come from the paper store.

The store and papers here are invented. Expected bibliographies are typed from the renderer's
documented format (studykit.references), not taken from its output."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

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


def run(root: Path, *args: str, store: Path | None = None) -> subprocess.CompletedProcess:
    """Python on the kit's source in the fixture repository."""
    env = {**os.environ, "PYTHONPATH": str(SRC), "PAPERSTORE": str(store or root.parent / "store")}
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
    out = ok(inherited(repo, store=repo / "nowhere"))
    assert "not checked against the paper store" in out


# --- --adopt --------------------------------------------------------------------------

def test_adopt_takes_the_stores_keys_where_the_doi_matches(repo):
    (repo / "kit.toml").write_text("[papers.paper]\n")
    body(repo, r"\citep{quell2001glow, marlo2003other} and \claim*{Quell2001/a1,Marlo2003/a2}; "
               r"\cite{nemo2010} \textbf{quell2001glow}")
    listed = ("# the list\nquell2001glow 10.9999/GLOW.1  # kept note\nmarlo2003other 10.9999/unrelated.9\n"
              "nemo2010 10.9999/absent.3\n")
    write(repo, {"report/references.txt": listed,
                 "paper/references.bib": "@article{quell2001glow,\n  doi = {10.9999/glow.1}\n}\n",
                 "step3_outputs/tables.py": 'CITE = r"\\cite{quell2001glow}"\n'})
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
    out = ok(refs(repo, "--adopt"))
    assert "quell2001glow -> Quell2001" in out
    assert "marlo2003other ->" not in out and "nemo2010 ->" not in out
    assert "step3_outputs/tables.py" in out      # a key left in a file adopt does not rewrite
    assert (repo / "paper/sections/body.tex").read_text() == (
        r"\citep{Quell2001, marlo2003other} and \claim*{Quell2001/a1,Marlo2003/a2}; "
        r"\cite{nemo2010} \textbf{quell2001glow}" + "\n")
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
    assert "not checked against the paper store" in ok(keys_test(repo, store=repo / "nowhere"))
