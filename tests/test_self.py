"""The kit's own checks: its rules ship, its figure style saves a clean figure and refuses a covered one."""
import json
import subprocess

import pytest

from studykit import fresh, reflow, rules, snapshot
from studykit.figures import legends_clear, plt, save
from studykit.testing import machine_paths


def test_rules_ship_with_the_kit():
    assert rules.core().startswith("# Writing rules")


def test_a_clean_figure_saves(tmp_path):
    fig, ax = plt.subplots(figsize=(3, 2))
    ax.plot([0, 1], [0, 0.1], label="low")
    ax.set_ylim(0, 1)
    ax.legend(loc="upper right")
    save(fig, tmp_path / "f.pdf")
    assert (tmp_path / "f.pdf").read_bytes().startswith(b"%PDF")


def test_a_legend_over_the_data_is_refused():
    fig, ax = plt.subplots(figsize=(3, 2))
    ax.plot([0, 1], [0, 1], label="diagonal")
    ax.legend(loc="center")
    with pytest.raises(AssertionError, match="legend covers"):
        legends_clear(fig)


def test_a_legend_past_the_top_is_refused():
    """The reflector figure of the optics paper: a figure legend anchored above the panels, cropped in the PDF."""
    from studykit.figures import lettering_inside
    fig, axs = plt.subplots(1, 2, figsize=(6.2, 1.9))
    for ax in axs:
        ax.plot([0, 1], [0, 1], label="a long series label")
    fig.legend(*axs[0].get_legend_handles_labels(), loc="upper center", bbox_to_anchor=(0.5, 1.08))
    fig.tight_layout()
    with pytest.raises(AssertionError, match="cropped"):
        lettering_inside(fig)


# --- reflow ----------------------------------------------------------------------------------

def test_reflow_joins_prose_lines_and_leaves_floats_alone():
    src = "First line of a\nparagraph that wraps.\n\n\\begin{equation}\na =\nb\n\\end{equation}\n\\section{Next}\nMore\ntext.\n"
    assert reflow.reflow(src) == ("First line of a paragraph that wraps.\n\n\\begin{equation}\na =\nb\n\\end{equation}\n"
                                  "\\section{Next}\nMore text.\n")


def test_reflow_defaults_to_every_papers_sections(tmp_path):
    for d in ("one", "two/x"):
        (tmp_path / d / "sections").mkdir(parents=True)
    (tmp_path / "kit.toml").write_text('[papers.one]\n[papers.two]\ndir = "two/x"\n')
    (tmp_path / "one/sections/a.tex").write_text("a\nb\n")
    (tmp_path / "two/x/sections/b.tex").write_text("c\nd\n")
    from studykit import config
    paths = reflow.default_paths(config.load(tmp_path))
    assert [p.relative_to(tmp_path).as_posix() for p in paths] == ["one/sections/a.tex", "two/x/sections/b.tex"]
    reflow.main(paths)
    assert (tmp_path / "one/sections/a.tex").read_text() == "a b\n" and (tmp_path / "two/x/sections/b.tex").read_text() == "c d\n"


# --- fresh clone -----------------------------------------------------------------------------

def repo_with(tmp_path, files):
    repo = tmp_path / "r"
    repo.mkdir()
    for name, text in files.items():
        (repo / name).write_text(text)
    for args in (["init", "-q", "-b", "main"], ["config", "user.name", "t"], ["config", "user.email", "t@example.com"],
                 ["add", "."], ["commit", "-qm", "c"]):
        subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)
    return repo


def test_fresh_run_passes_and_fails_with_the_commands_status(tmp_path):
    repo = repo_with(tmp_path, {"a.txt": "x"})
    code, out = fresh.run(repo, "cat a.txt")
    assert (code, out) == (0, "x")
    code, out = fresh.run(repo, "echo oops >&2; exit 3")
    assert code == 3 and "oops" in out


def test_fresh_run_sees_only_the_commit_and_an_empty_home(tmp_path, monkeypatch):
    repo = repo_with(tmp_path, {"a.txt": "x"})
    (repo / "uncommitted.txt").write_text("y")
    monkeypatch.setenv("PAPERSTORE", "/somewhere")
    code, out = fresh.run(repo, "ls; echo HOME=$(ls -A $HOME | wc -l); echo STORE=${PAPERSTORE-unset} "
                                "NOUPDATE=$STUDYKIT_NO_UPDATE FRESH=$STUDYKIT_FRESH; pwd")
    assert code == 0
    assert "a.txt" in out and "uncommitted.txt" not in out
    assert "HOME=0" in out and "STORE=unset NOUPDATE=1 FRESH=1" in out and out.strip().endswith("/repo")


# --- machine paths ---------------------------------------------------------------------------

def test_machine_paths_are_flagged_unless_excluded_or_allowed(tmp_path):
    repo = repo_with(tmp_path, {"a.py": "p = '/home/someone/x'\n", "b.py": "fine = 1\n", "c.lock": "/Users/me/x\n",
                                "d.json": "{\"p\": \"C:\\\\Users\\\\me\"}\n", "e.sh": "cd ~/opt/tool\n",
                                "bin.dat": "\0/home/someone/x\n"})
    hits = machine_paths(repo, exclude=["*.lock"])
    assert sorted(h.split(":")[0] for h in hits) == ["a.py", "d.json", "e.sh"]
    assert hits[0].startswith("a.py:1:")
    assert machine_paths(repo, allow=["*.py", "*.json"], exclude=["*.lock", "*.sh"]) == []


def test_fresh_clone_keeps_the_origin_url_and_reports_a_failed_clone(tmp_path):
    repo = repo_with(tmp_path, {"a.txt": "x"})
    subprocess.run(["git", "remote", "add", "origin", "https://github.com/x/y.git"], cwd=repo, check=True)
    assert fresh.run(repo, "git remote get-url origin") == (0, "https://github.com/x/y.git\n")
    code, out = fresh.run(tmp_path / "nowhere", "true")
    assert code != 0 and "git clone failed" in out


def test_fresh_run_times_out(tmp_path):
    code, out = fresh.run(repo_with(tmp_path, {"a.txt": "x"}), "sleep 5", timeout=1)
    assert code != 0 and "timed out" in out


def test_more_machine_path_forms_and_a_git_failure(tmp_path):
    repo = repo_with(tmp_path, {"a.py": "C:/Users/me/x\n", "b.py": "/c/Users/me/x\n", "c.py": "~/Code/proj\n",
                                "d.py": "see ./a/Users/ok\n"})
    assert sorted(h.split(":")[0] for h in machine_paths(repo)) == ["a.py", "b.py", "c.py"]
    plain = tmp_path / "plain"
    plain.mkdir()
    with pytest.raises(subprocess.CalledProcessError):
        machine_paths(plain)


# --- snapshots -------------------------------------------------------------------------------

def commit_all(repo, files):
    for name, text in files.items():
        (repo / name).parent.mkdir(parents=True, exist_ok=True)
        (repo / name).write_text(text)
    for args in (["add", "."], ["commit", "-qm", "c"]):
        subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)
    return subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, check=True, capture_output=True, text=True).stdout.strip()


def test_snapshot_is_stamped_and_checked(tmp_path):
    repo = repo_with(tmp_path, {"a.py": "1\n"})
    full = commit_all(repo, {"src/b.py": "2\n"})
    dest = tmp_path / "paper"
    snapshot.take("code/x", repo, "HEAD", root=dest)
    folder = dest / "code/x"
    stamp = json.loads((folder / ".snapshot.json").read_text())
    assert stamp["commit"] == full and len(full) == 40 and "paths" not in stamp
    assert stamp["source"] == "r" and "/" not in json.dumps(stamp).replace(stamp["sha256"], "")
    assert snapshot.check(folder) == []
    (folder / "__pycache__").mkdir()
    (folder / "__pycache__/x.pyc").write_bytes(b"junk")
    assert snapshot.check(folder) == []
    (folder / "a.py").write_text("edited\n")
    assert "no longer matches its stamp" in snapshot.check(folder)[0]
    (folder / "a.py").write_text("1\n")
    (folder / "extra.py").write_text("x")
    assert snapshot.check(folder) != []
    (folder / "extra.py").unlink()
    (folder / "src/b.py").unlink()
    assert snapshot.check(folder) != []
    assert ".snapshot.json" in snapshot.check(tmp_path)[0]


def test_snapshot_paths_and_a_newer_commit(tmp_path):
    repo = repo_with(tmp_path, {"a.py": "1\n"})
    commit_all(repo, {"src/b.py": "2\n", "docs/c.md": "3\n"})
    snapshot.take("c", repo, paths=["src"], root=tmp_path)
    assert sorted(p.name for p in (tmp_path / "c").iterdir()) == [".snapshot.json", "src"]
    assert json.loads((tmp_path / "c/.snapshot.json").read_text())["paths"] == ["src"]
    commit_all(repo, {"a.py": "new\n"})
    subprocess.run(["git", "rm", "-q", "a.py"], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-qm", "rm"], cwd=repo, check=True)
    snapshot.take("c", repo, "HEAD~1", root=tmp_path)
    assert (tmp_path / "c/a.py").read_text() == "new\n" and (tmp_path / "c/src/b.py").exists()
    snapshot.take("c", repo, root=tmp_path)
    assert not (tmp_path / "c/a.py").exists() and (tmp_path / "c/src/b.py").exists() and snapshot.check(tmp_path / "c") == []


def test_snapshot_from_a_url_stores_the_github_name(tmp_path):
    repo = repo_with(tmp_path, {"a.py": "1\n"})
    subprocess.run(["git", "remote", "add", "origin", "git@github.com:me/thing.git"], cwd=repo, check=True)
    snapshot.take("c", repo, root=tmp_path)
    assert json.loads((tmp_path / "c/.snapshot.json").read_text())["source"] == "https://github.com/me/thing"
    snapshot.take("d", f"file://{repo}", root=tmp_path)
    assert (tmp_path / "d/a.py").exists() and json.loads((tmp_path / "d/.snapshot.json").read_text())["source"] == "r"
