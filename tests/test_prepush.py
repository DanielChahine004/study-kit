"""The pre-push checks (studykit.prepush) on a throwaway repository and a bare scratch remote."""
import io
import subprocess
from pathlib import Path

import pytest

from studykit import prepush

PIXI = """[workspace]
name = "t"
[tasks]
test = "test -f ok.txt && grep -q good ok.txt"
outputs = { depends-on = ["test"] }
[feature.paper.tasks]
paper1-draft = "mkdir -p build/paper1-draft && cp ok.txt build/paper1-draft/draft.pdf"
[environments]
paper = ["paper"]
"""
KIT = """[prepush]
checks = ["outputs", "paper1-draft"]
drafts = ["paper1"]
"""


def sh(*a: str, cwd: Path) -> str:
    """A command's output; a failure raises."""
    return subprocess.run(a, cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def repo(tmp_path: Path, monkeypatch) -> Path:
    """A study repository with two passing checks, pushed to a bare scratch remote."""
    r = tmp_path / "r"
    r.mkdir()
    sh("git", "init", "-q", "-b", "main", cwd=r)
    (r / "pixi.toml").write_text(PIXI)
    (r / "pixi.lock").write_text("lock\n")
    (r / "kit.toml").write_text(KIT)
    (r / "ok.txt").write_text("good\n")
    (r / ".gitignore").write_text(".pixi/\n")
    for env in ("default", "paper"):
        (r / ".pixi" / "envs" / env / "bin").mkdir(parents=True)
    sh("git", "add", "-A", cwd=r)
    sh("git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "one", cwd=r)
    remote = tmp_path / "remote.git"
    sh("git", "init", "-q", "--bare", "-b", "main", str(remote), cwd=tmp_path)
    sh("git", "remote", "add", "origin", str(remote), cwd=r)
    sh("git", "push", "-q", "--no-verify", "origin", "main", cwd=r)
    sh("git", "fetch", "-q", "origin", cwd=r)
    monkeypatch.chdir(r)
    return r


def commit(r: Path, name: str, text: str, msg: str) -> str:
    """Write one file, commit it, return the commit."""
    (r / name).parent.mkdir(parents=True, exist_ok=True)
    (r / name).write_text(text)
    sh("git", "add", "-A", cwd=r)
    sh("git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", msg, cwd=r)
    return sh("git", "rev-parse", "HEAD", cwd=r)


def push_line(r: Path, sha: str) -> io.StringIO:
    """The stdin line git gives the hook for a push of sha to main."""
    old = sh("git", "rev-parse", "origin/main", cwd=r)
    return io.StringIO(f"refs/heads/main {sha} refs/heads/main {old}\n")


def test_install_needs_prepush_and_leaves_a_foreign_hook(repo):
    assert prepush.install(repo, quiet=True)
    h = repo / ".git" / "hooks" / "pre-push"
    assert prepush.MARK in h.read_text() and h.stat().st_mode & 0o111
    h.write_text("#!/bin/sh\necho mine\n")
    assert not prepush.install(repo, quiet=True) and "mine" in h.read_text()
    h.unlink()
    (repo / "kit.toml").write_text("")
    assert not prepush.install(repo, quiet=True) and not h.exists()


def test_tasks_take_the_environment_of_their_feature(repo):
    t = prepush.tasks(repo)
    assert t["test"][1] == "default" and t["paper1-draft"][1] == "paper"
    # LuMOS's push of 26 Dec 2026: a task with only depends-on raised KeyError 'cmd' and refused every push
    assert t["outputs"] == (None, "default", ["test"])
    assert prepush.expand(["outputs", "paper1-draft", "test"], t) == ["test", "paper1-draft"]


def test_a_failing_check_refuses_and_a_clean_commit_passes(repo, tmp_path):
    bad = commit(repo, "ok.txt", "wrong\n", "a wrong number")
    with pytest.raises(SystemExit, match="refused"):
        prepush.hook(["origin", str(tmp_path / "remote.git")], push_line(repo, bad))
    assert "test failed" in (repo / ".git" / "studykit-prepush" / f"{bad}.log").read_text()
    good = commit(repo, "ok.txt", "good\n", "fixed")
    assert prepush.run_checks(str(repo), good, str(tmp_path / "g.log")) == 0
    assert (tmp_path / "g" / "paper1" / "draft.pdf").exists()


def test_the_pushed_commit_is_checked_not_the_working_tree(repo, tmp_path):
    bad = commit(repo, "ok.txt", "wrong\n", "a wrong number")
    (repo / "ok.txt").write_text("good\n")           # fixed on disk only, not committed
    assert prepush.run_checks(str(repo), bad, str(tmp_path / "b.log")) != 0


def test_the_clone_keeps_the_origin_url(repo, tmp_path):
    # the slab push of 26 Dec 2026: sources.tex builds a link from origin, which was the local path in the clone
    (repo / "pixi.toml").write_text(PIXI.replace('test = "test -f ok.txt && grep -q good ok.txt"',
                                                 f'test = "test $(git remote get-url origin) = {tmp_path}/remote.git"'))
    sha = commit(repo, "ok.txt", "good\n\n\n", "z")
    assert prepush.run_checks(str(repo), sha, str(tmp_path / "o.log")) == 0, (tmp_path / "o.log").read_text()


def test_a_lock_that_differs_from_the_environment_refuses(repo, tmp_path):
    sha = commit(repo, "pixi.lock", "new lock\n", "deps")
    (repo / "pixi.lock").write_text("lock\n")
    assert prepush.run_checks(str(repo), sha, str(tmp_path / "l.log")) == 1
    assert "pixi.lock" in (tmp_path / "l.log").read_text()


def test_a_missing_environment_fails_loudly(repo, tmp_path):
    sha = commit(repo, "ok.txt", "good\n\n", "x")
    (repo / ".pixi" / "envs" / "paper" / "bin").rmdir()
    # slab's move to 1.28.0 (27 Dec 2026): the cause went to the runner's output only, after the tests had run,
    # so the log the refusal points to named no cause
    assert prepush.run_checks(str(repo), sha, str(tmp_path / "m.log")) == 1
    log = (tmp_path / "m.log").read_text()
    assert "pixi install -e paper" in log and "== " not in log, log


def test_a_notes_only_push_runs_nothing(repo, tmp_path, capsys):
    sha = commit(repo, "plan/notes.md", "x\n", "notes")
    prepush.hook(["origin", str(tmp_path / "remote.git")], push_line(repo, sha))
    assert "no checks" in capsys.readouterr().out
    assert not (repo / ".git" / "studykit-prepush" / f"{sha}.log").exists()


def test_publish_waits_for_main_then_pushes_the_drafts(repo, tmp_path, monkeypatch):
    remote = tmp_path / "remote.git"
    sha = commit(repo, "ok.txt", "good\n\n", "y")
    assert prepush.run_checks(str(repo), sha, str(tmp_path / "p.log")) == 0
    monkeypatch.setattr(prepush, "WAIT_S", 0)
    assert prepush.publish(str(remote), sha, str(tmp_path / "p2"), str(tmp_path / "d.log")) == 1   # main is not there yet
    assert "never" in (tmp_path / "d.log").read_text()
    sh("git", "push", "-q", "--no-verify", "origin", "main", cwd=repo)
    assert prepush.publish(str(remote), sha, str(tmp_path / "p"), str(tmp_path / "d.log")) == 0
    assert sh("git", "log", "-1", "--format=%s", "drafts", cwd=remote) == f"Draft of {sha[:7]}"
    assert "paper1/draft.pdf" in sh("git", "ls-tree", "-r", "--name-only", "drafts", cwd=remote)


def test_the_hook_refuses_loudly_without_pixi(repo, tmp_path):
    prepush.install(repo, quiet=True)
    env = {"PATH": "/usr/bin:/bin", "HOME": str(tmp_path / "nohome")}
    r = subprocess.run([str(repo / ".git" / "hooks" / "pre-push"), "origin", "x"], cwd=repo, env=env,
                       input="", capture_output=True, text=True)
    assert r.returncode == 1 and "no pixi" in r.stderr


def test_precheck_records_a_pass_that_the_push_reuses(repo, tmp_path, capsys, monkeypatch):
    # Fast QMD, 26 Dec 2026: a check waiting minutes in the job queue during the push lost GitHub's SSH connection
    line = lambda sha: io.StringIO(f"refs/heads/topic {sha} refs/heads/topic {'0' * 40}\n")
    bad = commit(repo, "ok.txt", "wrong\n", "a wrong number")
    with pytest.raises(SystemExit, match="refused"):
        prepush.precheck(repo)
    with pytest.raises(SystemExit, match="refused"):          # a failed check leaves no pass: the push checks again
        prepush.hook(["origin", str(tmp_path / "remote.git")], line(bad))
    good = commit(repo, "ok.txt", "good\nmore\n", "fixed")
    assert prepush.precheck(repo) == 0
    monkeypatch.setattr(prepush, "check_commit", lambda *a: pytest.fail("a commit that passed was checked again"))
    prepush.hook(["origin", str(tmp_path / "remote.git")], line(good))
    assert "already passed" in capsys.readouterr().out
    log = repo / ".git" / "studykit-prepush" / f"{good}.log"
    log.write_text(log.read_text().replace("all checks passed", ""))      # a partial log is no pass
    assert not prepush.passed(log)


def test_a_push_from_a_linked_worktree_leaves_it_alone(repo, tmp_path, monkeypatch):
    # Fast QMD, 26 Dec 2026: git's GIT_DIR for the hook made the clone's checkout detach the pushing worktree
    wt = tmp_path / "wt"
    sh("git", "worktree", "add", "-q", "-b", "topic", str(wt), cwd=repo)
    for env in ("default", "paper"):
        (wt / ".pixi" / "envs" / env / "bin").mkdir(parents=True)
    sha = commit(wt, "ok.txt", "good\nmore\n", "on topic")
    monkeypatch.setenv("GIT_DIR", sh("git", "rev-parse", "--absolute-git-dir", cwd=wt))
    monkeypatch.chdir(wt)
    prepush.hook(["origin", str(tmp_path / "remote.git")], io.StringIO(f"refs/heads/topic {sha} refs/heads/topic {'0' * 40}\n"))
    monkeypatch.delenv("GIT_DIR", raising=False)
    assert sh("git", "symbolic-ref", "HEAD", cwd=wt) == "refs/heads/topic"
    assert sh("git", "rev-parse", "HEAD", cwd=wt) == sha and sh("git", "status", "--porcelain", cwd=wt) == ""


def test_a_move_out_of_the_code_into_notes_is_checked(repo):
    # Fast QMD, 26 Dec 2026: without --no-renames a move src/x -> plan/x listed only plan/x, so it was skipped
    base = sh("git", "rev-parse", "HEAD", cwd=repo)
    commit(repo, "src/x.py", "x = 1\n" * 20, "code")
    base = sh("git", "rev-parse", "HEAD", cwd=repo)
    (repo / "plan").mkdir(exist_ok=True)
    sh("git", "mv", "src/x.py", "plan/x.py", cwd=repo)
    sh("git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "move", cwd=repo)
    files = prepush.changed(base, sh("git", "rev-parse", "HEAD", cwd=repo), repo)
    assert "src/x.py" in files and not prepush.only_skipped(files, prepush.SKIP)


def test_install_outside_a_git_checkout_is_no_error(repo, tmp_path, monkeypatch):
    src = tmp_path / "download"
    src.mkdir()
    for f in ("pixi.toml", "kit.toml"):
        (src / f).write_text((repo / f).read_text())
    monkeypatch.chdir(src)
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    assert prepush.main(["install"]) == 0


def test_a_paper_only_export_commit_is_not_checked(repo, tmp_path, capsys):
    # LuMOS, 26 Dec 2026: overleaf-push sends a commit holding only the paper; the hook ran the study's
    # tests on it, found none (pytest exit 5) and refused the push to Overleaf
    blob = subprocess.run(["git", "hash-object", "-w", "--stdin"], cwd=repo, input="paper\n", capture_output=True, text=True, check=True).stdout.strip()
    tree = subprocess.run(["git", "mktree"], cwd=repo, input=f"100644 blob {blob}\tmain.tex\n", capture_output=True, text=True, check=True).stdout.strip()
    sha = sh("git", "-c", "user.name=t", "-c", "user.email=t@t", "commit-tree", tree, "-m", "export", cwd=repo)
    assert prepush.hook(["overleaf", "https://git.overleaf.com/x"], io.StringIO(f"{sha} {sha} refs/heads/master {'0' * 40}\n")) == 0
    assert "no kit.toml" in capsys.readouterr().out
    assert not (repo / ".git" / "studykit-prepush" / f"{sha}.log").exists()
