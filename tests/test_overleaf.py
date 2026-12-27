"""studykit.overleaf: the paper goes to Overleaf without the markup and comes back with it."""
import json
import subprocess

import pytest

from studykit import overleaf as O

SOURCES = r"""\makeatletter
\newcommand\factdef[3]{}
\makeatother
\factdef{gain}{12}{gain}
\factdef{depth error}{1.66}{depth-error}
"""
MAIN = r"""\documentclass{article}
\usepackage[round]{natbib}
\input{sources} % \fact and \claim
\begin{document}
The gain is \fact{gain}\,\% at $\ell = \fact{depth error}$\,mm \claim{Li2012/ab12, Li2012/cd34}.

The bound was measured before \citep{Li2012}
and it held \claim*{Li2012/ef56}.

A closing paragraph with no markup.
\end{document}
"""
DRAFT = "\\def\\sourcesdraft{1}\n\\input{main}\n"


def mk():
    return O.Markup(SOURCES, natbib=True)


def test_the_plain_text_is_what_the_journal_build_prints():
    plain, _ = mk().flatten(MAIN)
    assert "\\input{sources}" not in plain
    assert "The gain is 12\\,\\% at $\\ell = 1.66$\\,mm \\citep{Li2012}." in plain
    assert "and it held." in plain
    assert O.Markup(SOURCES, natbib=False).flatten("x \\claim{A/1}.")[0] == "x \\cite{A}."


@pytest.mark.parametrize("edit", [
    lambda t: t,
    lambda t: t.replace("A closing paragraph", "A final paragraph"),
    lambda t: t.replace("The bound was measured", "The bound was first measured"),
    lambda t: t + "An added sentence.\n",
])
def test_edits_away_from_the_markup_keep_it(edit):
    plain, spans = mk().flatten(MAIN)
    text, lost, gone = O.unflatten(plain, spans, edit(plain))
    assert text == edit(MAIN) and not lost and not gone


def test_a_changed_number_or_citation_is_held_back():
    plain, spans = mk().flatten(MAIN)
    _, lost, _ = O.unflatten(plain, spans, plain.replace("1.66", "1.70"))
    assert [w for w, _ in lost] == ["\\fact{depth error}"]
    _, lost, _ = O.unflatten(plain, spans, plain.replace("\\citep{Li2012}.", "\\citep{Li2012,Ma2009}."))
    assert [w for w, _ in lost] == ["\\claim{Li2012/ab12, Li2012/cd34}"]
    text, lost, _ = O.unflatten(plain, spans, plain.replace("it held.", "it held!"))
    assert [w for w, _ in lost] == [] and "it held \\claim*{Li2012/ef56}!" in text
    _, lost, _ = O.unflatten(plain, spans, plain.replace("it held.", "it stood."))
    assert [w for w, _ in lost] == ["\\claim*{Li2012/ef56}"]


def test_deleting_a_passage_takes_its_markup_with_it():
    plain, spans = mk().flatten(MAIN)
    para = plain.split("\n\n")[0].split("\n", 3)[-1]
    text, lost, gone = O.unflatten(plain, spans, plain.replace(para + "\n", ""))
    assert not lost and set(gone) == {"\\fact{gain}", "\\fact{depth error}", "\\claim{Li2012/ab12, Li2012/cd34}"}
    assert "\\fact{" not in text and "\\claim*{Li2012/ef56}" in text


# --- against git: a study repository and a bare repository standing in for Overleaf ----------

def sh(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def study(tmp_path, monkeypatch):
    # the module reads its papers from the kit.toml of the folder the tests were started in; the
    # temporary study below has one paper, "paper", wherever the suite runs
    monkeypatch.setattr(O, "PAPERS", ["paper"])
    ol = tmp_path / "overleaf.git"
    sh(tmp_path, "init", "-q", "--bare", "-b", "main", str(ol))
    seed = tmp_path / "seed"
    sh(tmp_path, "clone", "-q", str(ol), str(seed))
    for d in (seed,):
        sh(d, "config", "user.name", "t")
        sh(d, "config", "user.email", "t@example.com")
    (seed / "main.tex").write_text("blank\n")
    sh(seed, "add", ".")
    sh(seed, "commit", "-qm", "Overleaf's blank project")
    sh(seed, "push", "-q", "origin", "main")
    repo = tmp_path / "study"
    (repo / "paper").mkdir(parents=True)
    sh(repo, "init", "-q", "-b", "main")
    sh(repo, "config", "user.name", "t")
    sh(repo, "config", "user.email", "t@example.com")
    (repo / "paper" / "main.tex").write_text(MAIN)
    (repo / "paper" / "sources.tex").write_text(SOURCES)
    (repo / "paper" / "draft.tex").write_text(DRAFT)
    sh(repo, "add", ".")
    sh(repo, "commit", "-qm", "The paper")
    sh(repo, "remote", "add", "overleaf", str(ol))
    collab = tmp_path / "collab"
    return repo, ol, collab


def collaborator(study, change):
    repo, ol, collab = study
    if not collab.exists():
        sh(collab.parent, "clone", "-q", str(ol), str(collab))
        sh(collab, "config", "user.name", "c")
        sh(collab, "config", "user.email", "c@example.com")
    else:
        sh(collab, "pull", "-q")
    f = collab / "main.tex"
    f.write_text(change(f.read_text()))
    sh(collab, "commit", "-qam", "Overleaf edit")
    sh(collab, "push", "-q")


def test_push_then_pull_round_trip(study):
    repo, ol, collab = study
    with pytest.raises(SystemExit, match="--adopt"):
        O.push("paper", "overleaf", repo)
    O.push("paper", "overleaf", repo, adopt=True)
    there = sh(repo, "ls-tree", "-r", "--name-only", "overleaf/main")
    assert there.split() == ["main.tex"], "no sources.tex or draft.tex in Overleaf"
    plain = sh(repo, "show", "overleaf/main:main.tex")
    assert "\\fact" not in plain and "12\\,\\%" in plain

    collaborator(study, lambda t: t.replace("A closing paragraph", "A final paragraph"))
    with pytest.raises(SystemExit, match="pull them first"):
        O.push("paper", "overleaf", repo)
    # an edit made here meanwhile, in another paragraph
    f = repo / "paper" / "main.tex"
    f.write_text(f.read_text().replace("The bound was measured", "The bound was first measured"))
    sh(repo, "commit", "-qam", "Edit here")

    assert O.pull("paper", "overleaf", repo) == 0
    text = f.read_text()
    assert "A final paragraph" in text and "first measured" in text and "\\fact{gain}" in text
    assert json.loads((repo / O.SYNC).read_text())["paper"] == sh(repo, "rev-parse", "overleaf/main")
    assert sh(repo, "status", "--porcelain") == ""

    O.push("paper", "overleaf", repo)
    assert "first measured" in sh(repo, "show", "overleaf/main:main.tex")
    assert O.pull("paper", "overleaf", repo) == 0      # nothing new


def test_a_number_changed_in_overleaf_is_held_until_accepted(study):
    repo, ol, collab = study
    O.push("paper", "overleaf", repo, adopt=True)
    collaborator(study, lambda t: t.replace("1.66", "1.70"))
    before = (repo / "paper" / "main.tex").read_text()
    assert O.pull("paper", "overleaf", repo) == 1
    assert (repo / "paper" / "main.tex").read_text() == before, "nothing written"
    assert O.pull("paper", "overleaf", repo, accept=True) == 0
    text = (repo / "paper" / "main.tex").read_text()
    assert "\\ell = 1.70$" in text and "\\fact{gain}" in text


def test_init_wires_the_remote_and_makes_the_first_push(study):
    repo, ol, collab = study
    sh(repo, "remote", "remove", "overleaf")
    assert O.init("unused-id", "paper", url=str(ol), root=repo, rem="overleaf") == 0
    assert sh(repo, "remote", "get-url", "overleaf") == str(ol)
    assert sh(repo, "ls-tree", "-r", "--name-only", "overleaf/main").split() == ["main.tex"]
    assert "\\fact" not in sh(repo, "show", "overleaf/main:main.tex")


def test_init_refuses_a_project_with_no_branch(tmp_path, study):
    repo, ol, collab = study
    empty = tmp_path / "empty.git"
    sh(tmp_path, "init", "-q", "--bare", "-b", "main", str(empty))
    with pytest.raises(SystemExit, match="no branch"):
        O.init("x", "paper", url=str(empty), root=repo, rem="overleaf")


NOTES = ("% Final pass by an assistant, 2026-12-02\n" + MAIN.replace(
    "A closing paragraph with no markup.", "A closing paragraph with no markup. % checked by tools/check.py\n  % an outline note")
    + "See \\url{https://example.org/a%20b} for 5\\,\\% more.\n")


def with_notes(repo):
    (repo / "paper" / "main.tex").write_text(NOTES)
    (repo / "paper" / "references.bib").write_text("% Generated by step3_outputs/references.py -- do not edit.\n@article{Li2012,\n  url = {https://example.org/a%20b},\n}\n")
    sh(repo, "add", ".")
    sh(repo, "commit", "-qm", "study-kit v9 (tooling subject)")


def test_overleaf_gets_the_paper_alone(study):
    # the user, 26 Dec 2026: nothing on Overleaf names who last edited or the tooling, in the files or the history
    repo, ol, collab = study
    with_notes(repo)
    O.push("paper", "overleaf", repo, adopt=True)
    plain = sh(repo, "show", "overleaf/main:main.tex")
    bib = sh(repo, "show", "overleaf/main:references.bib")
    assert "assistant" not in plain and "check.py" not in plain and "outline" not in plain and "Generated" not in bib
    assert "no markup. %\n" in plain, "a comment after text leaves its bare %, so TeX joins the lines as before"
    assert "a%20b" in plain and "5\\,\\% more" in plain and "a%20b" in bib
    msg = sh(repo, "log", "-1", "--format=%B", "overleaf/main")
    assert "study-kit" not in msg and "tooling" not in msg and O.TRAILER in msg

    collaborator(study, lambda t: t.replace("The bound was measured", "The bound was first measured"))
    assert O.pull("paper", "overleaf", repo) == 0
    assert (repo / "paper" / "main.tex").read_text() == NOTES.replace("The bound was measured", "The bound was first measured")
    assert (repo / "paper" / "references.bib").read_text().startswith("% Generated")


def test_an_export_made_with_its_comments_still_pulls(study):
    repo, ol, collab = study
    with_notes(repo)
    head = sh(repo, "rev-parse", "HEAD")
    sh(repo, "fetch", "-q", "overleaf")
    old = sh(repo, "commit-tree", O.plain_tree(head, "paper", repo, comments=True), "-p", sh(repo, "rev-parse", "overleaf/main"),
             "-m", f"study-kit v9\n\n{O.TRAILER}: {head}")
    sh(repo, "push", "-q", "overleaf", f"{old}:refs/heads/main")
    assert "assistant" in sh(repo, "show", f"{old}:main.tex")
    collaborator(study, lambda t: t.replace("The bound was measured", "The bound was first measured"))
    assert O.pull("paper", "overleaf", repo) == 0
    assert (repo / "paper" / "main.tex").read_text() == NOTES.replace("The bound was measured", "The bound was first measured")
    O.push("paper", "overleaf", repo)
    assert "assistant" not in sh(repo, "show", "overleaf/main:main.tex")
