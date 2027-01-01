r"""The count of claims that rest on a passage no one verified: `python -m studykit claims`.

The store and paper here are invented. Every expected state and count is typed from the fixture."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[1] / "src"

STORE_BIB = r"""@article{Quell2001,
  title = {Glow of Invented Crystals},
  author = {Quell, Ada},
  date = {2001},
  file = {pdfs/Quell2001.pdf}
}
@article{Marlo2003,
  title = {A Second Invented Study},
  author = {Marlo, Ben},
  date = {2003},
  nopdf = {invented: not yet obtained}
}
@book{Osk1990,
  title = {An Invented Handbook},
  author = {Osk, Carla},
  date = {1990}
}
"""

# Key: {annotation id: status}; None leaves the status field out
NOTES = {"Quell2001": {"v1": "verified", "u1": "unchecked", "u2": None, "d1": "disputed"},
         "Marlo2003": {"m1": "unchecked", "md": "disputed"},
         "Osk1990": {"b1": "verified"}}


def repo(tmp: Path, claims: str, notes: dict = NOTES, section: str = "sections/01.tex") -> tuple[Path, Path]:
    """(repository, store): one writeup `paper` whose text is `claims`."""
    root, store = tmp / "repo", tmp / "store"
    (root / "paper" / "sections").mkdir(parents=True)
    (root / "report").mkdir()
    (root / "kit.toml").write_text("[papers.paper]\n")
    (root / "paper" / "main.tex").write_text("\\title{Invented}\n\\input{%s}\n" % section.removesuffix(".tex"))
    (root / "paper" / section).parent.mkdir(exist_ok=True)
    (root / "paper" / section).write_text(claims)
    (root / "paper" / "references.bib").write_text(STORE_BIB)
    (store / "annotations").mkdir(parents=True)
    (store / "references.bib").write_text(STORE_BIB)
    for key, ids in notes.items():
        anns = [{"id": i, "kind": "quote", "page": 1, "quote": {"exact": "invented"},
                 **({"status": s} if s else {})} for i, s in ids.items()]
        (store / "annotations" / f"{key}.json").write_text(json.dumps({"paper": key, "annotations": anns}))
    return root, store


def run(root: Path, store: Path | None, *args: str, module: tuple = ("studykit",)) -> subprocess.CompletedProcess:
    env = {k: v for k, v in os.environ.items() if k not in ("PAPERSTORE", "PYTEST_PLUGINS", "PYTEST_ADDOPTS")}
    env["PYTHONPATH"] = str(SRC)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    if store is not None:
        env["PAPERSTORE"] = str(store)
    return subprocess.run([sys.executable, "-m", *module, *args], cwd=root, env=env, capture_output=True, text=True)


ALL = ("One \\claim{Quell2001/v1}.\n\nTwo \\claim{Quell2001/u1,Quell2001/u2}.\n\n"
       "Three \\claim{Quell2001/d1}.\n\nFour \\claim{Marlo2003/m1}.\n\nFive \\claim{Osk1990/b1}.\n\n"
       "Six \\claim{Marlo2003/md}.\n\nAgain \\claim{Quell2001/u1}.\n")


def test_count_line_gives_every_state(tmp_path):
    r = run(*repo(tmp_path, ALL), "claims", "paper")
    assert r.returncode == 0, r.stderr
    # 8 uses: v1 verified; u1, u2, u1 unchecked; d1, md disputed (over no PDF); m1, b1 no PDF
    assert r.stdout.strip() == "paper: claims: 8, verified 1, unchecked 3, disputed 2, no PDF 2 (7 distinct passages)"


def test_submission_refuses_and_names_each_claim(tmp_path):
    r = run(*repo(tmp_path, ALL), "claims", "paper", "--submission")
    assert r.returncode == 1, r.stdout + r.stderr
    for key, i in (("Quell2001", "u1"), ("Quell2001", "u2")):
        assert f"{key}/{i} unchecked" in r.stdout
        assert f"paperstore set {key} {i} --status verified" in r.stdout
    assert "Quell2001/d1 disputed" in r.stdout and "Marlo2003/md disputed" in r.stdout
    assert "Marlo2003/m1 no PDF" in r.stdout and "Osk1990/b1 no PDF" in r.stdout
    assert "Quell2001/v1" not in r.stdout
    assert "paperstore set Quell2001 d1" not in r.stdout and "paperstore set Marlo2003 m1" not in r.stdout
    u1 = next(l for l in r.stdout.splitlines() if "Quell2001/u1" in l)
    assert "paper/sections/01.tex:3" in u1 and "paper/sections/01.tex:13" in u1


def test_submission_passes_when_every_claim_is_verified(tmp_path):
    r = run(*repo(tmp_path, "One \\claim{Quell2001/v1}.\n"), "claims", "paper", "--submission")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "claims: 1, verified 1, unchecked 0, disputed 0, no PDF 0" in r.stdout


def test_a_claim_the_store_lacks_is_counted_and_refused(tmp_path):
    root, store = repo(tmp_path, "One \\claim{Quell2001/v1,Quell2001/nope}.\n")
    r = run(root, store, "claims", "paper", "--submission")
    assert r.returncode == 1
    assert "claims: 2, verified 1, unchecked 0, disputed 0, no PDF 0, not in the store 1" in r.stdout
    assert "Quell2001/nope not in the store" in r.stdout


def test_an_unknown_status_is_an_error(tmp_path):
    root, store = repo(tmp_path, "One \\claim{Quell2001/x}.\n", {"Quell2001": {"x": "checked"}})
    r = run(root, store, "claims", "paper")
    assert r.returncode != 0 and "'checked'" in r.stderr and "Quell2001/x" in r.stderr


def test_without_a_store_the_count_says_so_and_submission_refuses(tmp_path):
    root, _ = repo(tmp_path, "One \\claim{Quell2001/v1}.\n")
    r = run(root, None, "claims", "paper")
    assert r.returncode == 0, r.stderr
    assert "claims: 1, states not known: no paper store at" in r.stdout and "verified" not in r.stdout
    r = run(root, None, "claims", "paper", "--submission")
    assert r.returncode == 1 and "no paper store at" in r.stdout


def test_a_claim_in_a_file_the_count_does_not_read_refuses_submission(tmp_path):
    root, store = repo(tmp_path, "One \\claim{Quell2001/u1}.\n", section="extra/a.tex")
    r = run(root, store, "claims", "paper", "--submission")
    assert r.returncode == 1 and "paper/extra/a.tex" in r.stdout and "not counted" in r.stdout


@pytest.mark.parametrize("args", [("nosuchpaper",), ("paper", "--submision")])
def test_a_wrong_argument_is_refused(tmp_path, args):
    r = run(*repo(tmp_path, "One \\claim{Quell2001/v1}.\n"), "claims", *args)
    assert r.returncode != 0 and args[-1] in r.stderr


def test_source_list_records_each_claims_state(tmp_path):
    root, store = repo(tmp_path, ALL)
    assert run(root, store, "paper", module=("studykit.sources",)).returncode == 0
    data = json.loads((root / "report" / "sources-paper.json").read_text())
    assert data["claim_states"] == {"Marlo2003/m1": "no_pdf", "Marlo2003/md": "disputed", "Osk1990/b1": "no_pdf",
                                    "Quell2001/d1": "disputed", "Quell2001/u1": "unchecked",
                                    "Quell2001/u2": "unchecked", "Quell2001/v1": "verified"}
    assert list(data["claim_states"]) == sorted(data["claim_states"])
    assert "claims: 8, verified 1" in (root / "report" / "sources-paper.md").read_text()


def test_source_list_without_a_store_holds_no_states(tmp_path):
    root, _ = repo(tmp_path, ALL)
    r = run(root, None, "paper", module=("studykit.sources",))
    assert "states not known" in r.stdout
    assert json.loads((root / "report" / "sources-paper.json").read_text())["claim_states"] is None


def test_a_test_run_prints_the_count_and_still_passes(tmp_path):
    root, store = repo(tmp_path, ALL)
    (root / "test_nothing.py").write_text("def test_nothing():\n    pass\n")
    r = run(root, store, "-q", "-p", "studykit.plugin", "-p", "no:cacheprovider", "test_nothing.py", module=("pytest",))
    assert r.returncode == 0, r.stdout
    assert "paper: claims: 8, verified 1, unchecked 3, disputed 2, no PDF 2" in r.stdout
