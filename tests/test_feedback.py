"""studykit.feedback: the permanent log of others' feedback on Overleaf."""
import json

import pytest

from studykit import feedback as F
from test_edits import study, sh, supervisor  # noqa: F401  (fixtures)

LOG = "report/feedback-paper.jsonl"


def lines(repo):
    return [json.loads(x) for x in (repo / LOG).read_text().splitlines()]


def test_other_authors_rewording_gives_one_entry(study):
    repo, _, _ = study
    supervisor(study, lambda t: t.replace("clear and thin", "clear and thick"))
    assert F.write("paper", "overleaf", repo) == 1
    (e,) = lines(repo)
    assert (e["source"], e["by"], e["file"], e["before"], e["after"], e["kind"], e["note"]) == (
        "overleaf-edit", "Sam Supervisor", "main.tex", "The crystal was clear and thin.",
        "The crystal was clear and thick.", "", "")
    assert len(e["commit"]) == 7 and e["paper"] == "paper"


def test_a_deleted_sentence_has_empty_after(study):
    repo, _, _ = study
    supervisor(study, lambda t: t.replace("Another paragraph stands alone here.\n", ""))
    F.write("paper", "overleaf", repo)
    assert [(e["before"], e["after"]) for e in lines(repo)] == [("Another paragraph stands alone here.", "")]


def test_the_owners_update_on_overleaf_is_logged(study):
    repo, _, _ = study
    supervisor(study, lambda t: t.replace("clear and thin", "clear and thick"), name="t", email="t@example.com")
    F.write("paper", "overleaf", repo)
    assert [e["by"] for e in lines(repo)] == ["t"]


def test_a_kit_push_is_not_logged(study):
    repo, _, _ = study
    assert F.write("paper", "overleaf", repo) == 0
    assert lines(repo) == []


def test_a_second_run_adds_nothing_and_hand_edits_survive(study):
    repo, _, _ = study
    supervisor(study, lambda t: t.replace("clear and thin", "clear and thick"))
    F.write("paper", "overleaf", repo)
    e = lines(repo)
    e[0]["kind"], e[0]["note"] = "wording", "plainer"
    (repo / LOG).write_text("".join(json.dumps(x) + "\n" for x in e))
    assert F.write("paper", "overleaf", repo) == 0
    assert lines(repo) == e


def test_add_appends_a_comment_and_refuses_an_unknown_source(study, monkeypatch):
    repo, _, _ = study
    args = ["paper", "--by", "Sam", "--on", "clear", "--text", "Say why.", "--date", "2026-01-02"]
    F.add(["--source", "comment", *args], root=repo)
    (e,) = lines(repo)
    assert (e["source"], e["date"], e["by"], e["commit"], e["file"], e["before"], e["after"]) == (
        "comment", "2026-01-02", "Sam", "", "", "clear", "Say why.")
    with pytest.raises(SystemExit, match="unknown source"):
        F.add(["--source", "praise", *args], root=repo)
    with pytest.raises(SystemExit):
        F.add(["--source", "comment", "paper", "--by", "Sam"], root=repo)
    assert len(lines(repo)) == 1


def test_a_malformed_line_raises(study):
    repo, _, _ = study
    (repo / "report").mkdir(exist_ok=True)
    (repo / LOG).write_text("not json\n")
    with pytest.raises(SystemExit, match="line 1"):
        F.write("paper", "overleaf", repo)


def test_missing_remote_branch_raises(study):
    repo, _, _ = study
    with pytest.raises(SystemExit, match="no branch"):
        F.write("paper", "nowhere", repo)


def test_pull_commits_the_log(study):
    from studykit import overleaf as O
    repo, _, _ = study
    supervisor(study, lambda t: t.replace("clear and thin", "clear and thick"))
    assert O.pull("paper", "overleaf", repo) == 0
    assert len(lines(repo)) == 1 and sh(repo, "status", "--porcelain") == ""
