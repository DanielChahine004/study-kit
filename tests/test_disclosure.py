"""The AI-disclosure check: a paper's AI-tools paragraph names the model families the git history shows."""
import subprocess

import pytest

from studykit import disclosure


def make_repo(path, counts):
    """A git repository with one commit per entry: counts = {"Name": n}, each commit co-authored by Name."""
    def git(*a):
        subprocess.run(["git", "-c", "user.name=T", "-c", "user.email=t@example.org", *a], cwd=path, check=True, capture_output=True)
    git("init", "-q")
    for name, n in counts.items():
        for i in range(n):
            git("commit", "-q", "--allow-empty", "-m", f"work {name} {i}\n\nCo-Authored-By: {name} <noreply@example.org>")
    return path


def para(models):
    return f"\\paragraph{{Use of AI tools.}} The code was written with a large language model, {models} (Acme)."


def test_families_group_versions_and_leave_out_humans(tmp_path):
    make_repo(tmp_path, {"Zeta Alpha 1": 2, "Zeta Alpha 2": 1, "Pat Human": 4})
    fam, total = disclosure.families(tmp_path, humans=["Pat Human"])
    assert fam == {"Zeta Alpha": 3} and total == 3


def test_mainly_a_39_percent_model_fails(tmp_path):
    make_repo(tmp_path, {"Beta Gamma 4": 39, "Zeta Alpha 1": 30, "Zeta Alpha 2": 30, "Tiny Model 1": 1})
    fam, total = disclosure.families(tmp_path)
    bad = disclosure.problems(para("mainly Beta Gamma 4 and Zeta Alpha"), fam, total)
    assert any("mainly" in b and "Beta Gamma" in b for b in bad), bad


def test_naming_both_large_families_passes(tmp_path):
    make_repo(tmp_path, {"Beta Gamma 4": 39, "Zeta Alpha 1": 30, "Zeta Alpha 2": 30, "Tiny Model 1": 1})
    fam, total = disclosure.families(tmp_path)
    assert disclosure.problems(para("Beta Gamma 4 and Zeta Alpha 1 and 2"), fam, total) == []
    assert disclosure.problems(para("mainly Zeta Alpha 2, and Beta Gamma 4"), fam, total) == []   # 60% > 50%


def test_a_one_percent_family_need_not_be_named(tmp_path):
    make_repo(tmp_path, {"Beta Gamma 4": 50, "Zeta Alpha 1": 49, "Tiny Model 1": 1})
    fam, total = disclosure.families(tmp_path)
    assert disclosure.problems(para("Beta Gamma and Zeta Alpha"), fam, total) == []
    assert disclosure.problems(para("Beta Gamma"), fam, total)      # a 49% family left out fails


def test_a_largest_family_below_half_cannot_be_mainly(tmp_path):
    make_repo(tmp_path, {"Beta Gamma 4": 45, "Zeta Alpha 1": 35, "Tiny Model 1": 20})
    fam, total = disclosure.families(tmp_path)
    bad = disclosure.problems(para("mainly Beta Gamma, Zeta Alpha and Tiny Model"), fam, total)
    assert bad and "50%" in bad[0]


def test_no_paragraph_with_ai_coauthors_fails(tmp_path):
    make_repo(tmp_path, {"Beta Gamma 4": 3})
    tex = "\\section{Intro}\nNothing about tools here.\n\nAnother paragraph.\n"
    assert disclosure.disclosure_paragraph(tex) is None
    bad = disclosure.problems(None, *disclosure.families(tmp_path))
    assert bad and "no paragraph" in bad[0]


def test_the_paragraph_is_found_by_its_words():
    tex = "First.\n\nWe used an AI tool for the text.\n\nLast."
    assert disclosure.disclosure_paragraph(tex) == "We used an AI tool for the text."
    assert disclosure.disclosure_paragraph("a Large Language Model wrote it") is not None


def test_the_failure_lists_each_family_with_count_and_share(tmp_path):
    make_repo(tmp_path, {"Beta Gamma 4": 3, "Zeta Alpha 1": 1})
    bad = disclosure.problems(para("Beta Gamma"), *disclosure.families(tmp_path))
    msg = "\n".join(bad)
    assert "Beta Gamma: 3 commits (75%)" in msg and "Zeta Alpha: 1 commits (25%)" in msg


def test_a_shallow_clone_skips_with_its_reason(tmp_path):
    (tmp_path / "src").mkdir()
    src = make_repo(tmp_path / "src", {"Beta Gamma 4": 3})
    shallow = tmp_path / "shallow"
    subprocess.run(["git", "clone", "-q", "--depth", "1", f"file://{src}", str(shallow)], check=True, capture_output=True)
    assert "shallow" in disclosure.unreadable(shallow)
    assert disclosure.unreadable(src) is None


def test_no_git_skips_with_its_reason(tmp_path):
    assert "git" in disclosure.unreadable(tmp_path)
