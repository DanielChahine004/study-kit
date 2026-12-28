"""studykit.edits: which sentences of the paper someone else wrote on Overleaf."""
import json
import subprocess

import pytest

from studykit import edits as E
from studykit import overleaf as O
from studykit import wording

SOURCES = r"""\makeatletter
\newcommand\factdef[3]{}
\makeatother
\factdef{gain}{12}{gain}
"""
MAIN = r"""\documentclass{article}
\input{sources}
\begin{document}

The crystal was clear and thin. The gain is \fact{gain}\,\% here. The bound held \claim{Li2012/ab12}.

Another paragraph stands alone here.
\end{document}
"""
DRAFT = "\\def\\sourcesdraft{1}\n\\input{main}\n"


def sh(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def study(tmp_path, monkeypatch):
    """A study repository (author t) pushed to a bare repository standing in for Overleaf."""
    monkeypatch.setattr(O, "PAPERS", ["paper"])
    ol = tmp_path / "overleaf.git"
    sh(tmp_path, "init", "-q", "--bare", "-b", "main", str(ol))
    seed = tmp_path / "seed"
    sh(tmp_path, "clone", "-q", str(ol), str(seed))
    sh(seed, "config", "user.name", "t")
    sh(seed, "config", "user.email", "t@example.com")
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
    O.push("paper", "overleaf", repo, adopt=True)
    return repo, ol, tmp_path / "collab"


def supervisor(study, change, name="Sam Supervisor", email="sam@example.org"):
    repo, ol, collab = study
    if not collab.exists():
        sh(collab.parent, "clone", "-q", str(ol), str(collab))
    else:
        sh(collab, "pull", "-q")
    sh(collab, "config", "user.name", name)
    sh(collab, "config", "user.email", email)
    f = collab / "main.tex"
    f.write_text(change(f.read_text()))
    sh(collab, "commit", "-qam", "Update on Overleaf.")
    sh(collab, "push", "-q")
    sh(repo, "fetch", "-q", "overleaf")


def test_one_changed_word_marks_that_sentence_only(study):
    repo, _, _ = study
    supervisor(study, lambda t: t.replace("clear and thin", "clear and thick"))
    assert O.pull("paper", "overleaf", repo) == 0
    data = json.loads((repo / "report" / "edits-paper.json").read_text())
    assert [(e["by"], e["sentence"], e["intact"], e["file"], e["line"], e["tex"]) for e in data["edits"]] == [
        ("Sam Supervisor", "The crystal was clear and thick.", True, "paper/main.tex", 5,
         "The crystal was clear and thick.")]
    assert data["paper"] == "paper" and data["remote"] == "overleaf"
    assert data["head"] == sh(repo, "rev-parse", "--short=7", "overleaf/main")
    assert data["own"] == ["t", "t@example.com"]
    by = {a["name"]: a for a in data["authors"]}
    assert by["Sam Supervisor"]["own"] is False and by["Sam Supervisor"]["commits"] == 1
    assert by["t"]["own"] is True
    assert sh(repo, "status", "--porcelain") == "", "pull commits the edits file with the paper"


def test_a_later_own_change_to_the_sentence_makes_the_edit_not_intact(study):
    repo, _, _ = study
    supervisor(study, lambda t: t.replace("clear and thin", "clear and thick"))
    O.pull("paper", "overleaf", repo)
    f = repo / "paper" / "main.tex"
    f.write_text(f.read_text().replace("clear and thick", "clear and heavy"))
    sh(repo, "commit", "-qam", "Own rewording")
    data = E.write("paper", "overleaf", repo)
    assert [(e["sentence"], e["intact"], e["file"], e["line"], e["tex"]) for e in data["edits"]] == [
        ("The crystal was clear and thick.", False, None, None, None)]


def test_an_own_only_history_gives_no_edits(study):
    repo, _, _ = study
    data = E.write("paper", "overleaf", repo)
    assert data["edits"] == []
    assert [(a["name"], a["own"]) for a in data["authors"]] == [("t", True)]


def test_a_sentence_with_a_fact_matches_its_filled_in_form(study):
    repo, _, _ = study
    supervisor(study, lambda t: t.replace("12\\,\\% here", "12\\,\\% there"))
    assert O.pull("paper", "overleaf", repo) == 0
    (e,) = json.loads((repo / "report" / "edits-paper.json").read_text())["edits"]
    assert e["sentence"] == "The gain is 12\\,\\% there."
    assert e["intact"] is True and e["line"] == 5
    assert e["tex"] == "The gain is \\fact{gain}\\,\\% there."


def test_the_latest_other_author_wins_one_entry_per_sentence(study):
    repo, _, _ = study
    supervisor(study, lambda t: t.replace("clear and thin", "clear and thick"))
    supervisor(study, lambda t: t.replace("clear and thick", "clear and dense"), name="Pat Reviewer",
               email="pat@example.org")
    O.pull("paper", "overleaf", repo)
    (e,) = json.loads((repo / "report" / "edits-paper.json").read_text())["edits"]
    assert (e["by"], e["sentence"], e["intact"]) == ("Pat Reviewer", "The crystal was clear and dense.", True)


def test_a_deletion_marks_the_sentence_that_now_spans_the_gap(study):
    repo, _, _ = study
    supervisor(study, lambda t: t.replace("The crystal was clear and thin.", "The crystal was thin."))
    E.write("paper", "overleaf", repo)
    (e,) = json.loads((repo / "report" / "edits-paper.json").read_text())["edits"]
    assert e["sentence"] == "The crystal was thin." and e["intact"] is False   # not pulled: the repository still has the old wording


def test_kit_toml_names_the_own_identities(study):
    repo, _, _ = study
    supervisor(study, lambda t: t.replace("clear and thin", "clear and thick"))
    (repo / "kit.toml").write_text('[overleaf]\nown = ["sam@example.org", "t"]\n')
    data = E.write("paper", "overleaf", repo)
    assert data["edits"] == [] and data["own"] == ["sam@example.org", "t"]
    assert {a["name"]: a["own"] for a in data["authors"]} == {"Sam Supervisor": True, "t": True}


def test_a_commit_the_kit_pushed_is_own_whoever_the_author(study):
    repo, ol, collab = study
    sh(repo, "config", "user.name", "Other Name")
    sh(repo, "config", "user.email", "other@example.org")
    f = repo / "paper" / "main.tex"
    f.write_text(f.read_text().replace("clear and thin", "clear and thick"))
    sh(repo, "commit", "-qam", "Edit here")
    O.push("paper", "overleaf", repo)
    sh(repo, "config", "user.name", "t")
    sh(repo, "config", "user.email", "t@example.com")
    assert E.write("paper", "overleaf", repo)["edits"] == []


def test_no_overleaf_remote_is_an_error(study):
    repo, _, _ = study
    sh(repo, "remote", "remove", "overleaf")
    with pytest.raises(SystemExit, match="no remote overleaf"):
        E.write("paper", "overleaf", repo)


# --- push stops before rewording a sentence another person wrote ---------------------------

def reworded_study(study):
    """The supervisor changed 'thin' to 'thick'; pulled; then an own commit rewords that sentence."""
    repo, ol, _ = study
    supervisor(study, lambda t: t.replace("clear and thin", "clear and thick"))
    assert O.pull("paper", "overleaf", repo) == 0
    f = repo / "paper" / "main.tex"
    f.write_text(f.read_text().replace("clear and thick", "clear and heavy"))
    sh(repo, "commit", "-qam", "Own rewording")
    return repo, ol


def test_push_with_the_others_sentence_unchanged_goes_through(study, capsys):
    repo, ol, _ = study
    supervisor(study, lambda t: t.replace("clear and thin", "clear and thick"))
    O.pull("paper", "overleaf", repo)
    f = repo / "paper" / "main.tex"
    f.write_text(f.read_text().replace("Another paragraph", "A second paragraph"))
    sh(repo, "commit", "-qam", "Own edit elsewhere")
    assert O.push("paper", "overleaf", repo) == 0
    assert "A second paragraph" in sh(repo, "show", "overleaf/main:main.tex")


def test_push_that_rewords_the_others_sentence_is_refused(study, capsys):
    repo, ol = reworded_study(study)
    before = sh(ol, "rev-parse", "main")
    with pytest.raises(SystemExit) as stop:
        O.push("paper", "overleaf", repo)
    assert stop.value.code not in (0, None)
    msg = capsys.readouterr().out + str(stop.value.code)
    assert "Sam Supervisor" in msg and "The crystal was clear and thick." in msg
    assert "--changes-others" in msg
    assert "paper/main.tex:5" in msg, "the nearest current text"
    assert sh(ol, "rev-parse", "main") == before, "nothing sent"


def test_the_flag_sends_the_push_and_prints_the_count(study, capsys):
    repo, ol = reworded_study(study)
    assert O.push("paper", "overleaf", repo, changes_others=True) == 0
    assert "overrode 1 sentence(s) by others" in capsys.readouterr().out
    assert "clear and heavy" in sh(ol, "show", "main:main.tex")


def test_an_own_only_history_pushes_as_before(study, capsys):
    repo, ol, _ = study
    f = repo / "paper" / "main.tex"
    f.write_text(f.read_text().replace("clear and thin", "clear and heavy"))
    sh(repo, "commit", "-qam", "Own rewording")
    assert O.push("paper", "overleaf", repo) == 0
    assert "overrode" not in capsys.readouterr().out
    assert "clear and heavy" in sh(ol, "show", "main:main.tex")


def test_new_words_are_those_the_text_before_the_edit_lacked(study):
    """A word one edit brought in stays new after a later edit of the same sentence; a pulled copy of it
    does not make it the paper's own (the joined word is still reported)."""
    repo, _, _ = study
    supervisor(study, lambda t: t.replace("clear and thin", "clear andthin"))
    supervisor(study, lambda t: t.replace("clear andthin", "clear andthin and cold"), name="Pat Reviewer",
               email="pat@example.org")
    O.pull("paper", "overleaf", repo)
    (e,) = json.loads((repo / "report" / "edits-paper.json").read_text())["edits"]
    assert e["new_words"] == ["and", "andthin", "cold"]    # the first edit removed "and"; "clear" and "crystal" were there before
    own = (repo / "paper" / "main.tex").read_text()
    assert "andthin" in own
    assert [m for *_, m in wording.joined_words([e], own)] == ["'andthin' is not a word; it splits into 'and thin'"]
