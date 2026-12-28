"""`python -m studykit move REF` and the pre-push checks on a repository that names the kit in kit.toml.
pixi is a stand-in: `lock` writes the dependency tables of pixi.toml to pixi.lock, `install` makes the folders."""
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

import kitremote
from kitremote import commit_all, sh
from studykit import move, prepush

FAKE_PIXI = f"""#!{sys.executable}
import sys, tomllib
from pathlib import Path
a = sys.argv[1:]
m = Path(a[a.index("--manifest-path") + 1])
if a[0] == "lock":
    t = tomllib.loads(m.read_text())
    (m.parent / "pixi.lock").write_text(repr((t.get("dependencies"), t.get("pypi-dependencies"))) + "\\n")
elif a[0] == "install":
    (m.parent / ".pixi" / "envs" / (a[a.index("-e") + 1] if "-e" in a else "default") / "bin").mkdir(parents=True, exist_ok=True)
else:
    sys.exit("fake pixi: " + a[0])
"""
SEE = f"{sys.executable} -c 'import studykit; print(studykit.__file__)'"
PIXI = f"""[workspace]
name = "t"

[activation.env]
A = "1"

[dependencies]
numpy = "<2"

[pypi-dependencies]
study-kit = {{ git = "https://example.invalid/study-kit.git", tag = "v1.27.1", extras = ["review"] }}
other = "*"

[tasks]
kit-update = "python -m studykit bump && pixi install && pixi run python -m studykit rules"
test = "{SEE} && test -f ok.txt"
"""


@pytest.fixture
def study(tmp_path: Path, monkeypatch):
    """(repository, first kit commit, second kit commit): a study still pinning the kit in pixi.toml."""
    for v in ("STUDYKIT_PATH", "STUDYKIT_NO_UPDATE", "CI"):
        monkeypatch.delenv(v, raising=False)
    url, first, second = kitremote.make(tmp_path)
    fake = tmp_path / "bin"
    fake.mkdir()
    (fake / "pixi").write_text(FAKE_PIXI)
    (fake / "pixi").chmod(0o755)
    monkeypatch.setenv("PATH", f"{fake}:/usr/bin:/bin")
    for k in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{k}_NAME", "t")
        monkeypatch.setenv(f"GIT_{k}_EMAIL", "t@t")
    r = tmp_path / "r"
    r.mkdir()
    sh("git", "init", "-q", "-b", "main", cwd=r)
    (r / "pixi.toml").write_text(PIXI)
    (r / "pixi.lock").write_text("old lock\n")
    (r / "kit.toml").write_text(f'[prepush]\nchecks = ["test"]\n\n[kit]\nurl = "{url}"\n')
    (r / "ok.txt").write_text("good\n")
    (r / "notes.txt").write_text("notes\n")
    (r / ".gitignore").write_text(".pixi/\n")
    commit_all(r, "study")
    (r / ".pixi" / "envs" / "default" / "bin").mkdir(parents=True)
    monkeypatch.chdir(r)
    return r, first, second


def head(r: Path) -> str:
    return sh("git", "rev-parse", "HEAD", cwd=r)


def test_the_first_move_takes_the_kit_out_of_the_lock(study, capsys):
    r, first, _ = study
    base = head(r)
    (r / "notes.txt").write_text("unfinished\n")                      # dirty, and not part of the move
    (r / "draft.txt").write_text("untracked\n")
    assert move.move(first, r) == 0
    assert sh("git", "log", "--format=%s", f"{base}..HEAD", cwd=r) == f"study-kit {first}"
    m = tomllib.loads((r / "pixi.toml").read_text())
    assert set(m["pypi-dependencies"]) == {"other", "matplotlib", "pytest", "pyspellchecker", "pymupdf"}
    assert m["pypi-dependencies"]["matplotlib"] == ">=3.8" and m["pypi-dependencies"]["pymupdf"] == ">=1.24"
    assert m["activation"] == {"scripts": ["tools/studykit_activate.sh"], "env": {"A": "1"}}
    assert m["tasks"]["kit-update"] == "python -m studykit move"
    assert tomllib.loads((r / "kit.toml").read_text())["kit"]["version"] == first
    assert (r / "pixi.lock").read_text() != "old lock\n"
    assert ".studykit/" in (r / ".gitignore").read_text().splitlines()
    assert (r / "tools" / "studykit_fetch.py").exists() and (r / "tools" / "studykit_activate.sh").exists()
    assert (r / "report" / "writing-rules.md").exists()
    assert sh("git", "status", "--porcelain", cwd=r).split("\n") == ["M notes.txt", "?? draft.txt"]
    assert (r / "notes.txt").read_text() == "unfinished\n"
    assert len(sh("git", "worktree", "list", cwd=r).splitlines()) == 1
    assert sh("git", "branch", "--format=%(refname:short)", cwd=r) == "main"
    assert prepush.passed(prepush.logs_dir(r) / f"{head(r)}.log")     # the later push only finds the pass


def test_the_second_move_touches_kit_toml_and_synced_files_only(study):
    r, first, second = study
    assert move.move(first, r) == 0
    lock = (r / "pixi.lock").read_bytes()
    base = head(r)
    assert move.move(second, r) == 0
    assert sh("git", "diff", "--name-only", base, "HEAD", cwd=r).split() == ["kit.toml", "tools/studykit_fetch.py"]
    assert (r / "pixi.lock").read_bytes() == lock
    log = (prepush.logs_dir(r) / f"{head(r)}.log").read_text()
    assert f".studykit/{second}/src/studykit" in log


@pytest.mark.parametrize("name", ["kit.toml", ".gitignore"])
def test_a_dirty_file_that_the_move_writes_refuses(study, name):
    r, first, _ = study
    base = head(r)
    with open(r / name, "a") as f:
        f.write("# mine\n")
    with pytest.raises(SystemExit, match=f"(?s)uncommitted changes.*{name}"):
        move.move(first, r)
    assert head(r) == base and sh("git", "branch", "--format=%(refname:short)", cwd=r) == "main"


@pytest.mark.parametrize("name", ["pixi.toml", "pixi.lock"])
def test_a_migration_refuses_a_dirty_pixi_file_before_any_work(study, name):
    r, first, _ = study
    base = head(r)
    with open(r / name, "a") as f:
        f.write("# mine\n")
    with pytest.raises(SystemExit, match=f"(?s)uncommitted changes.*{name}"):
        move.move(first, r)
    assert head(r) == base and sh("git", "branch", "--format=%(refname:short)", cwd=r) == "main"
    assert not list(prepush.logs_dir(r).glob("*.log"))


def test_a_file_dirtied_during_the_checks_stops_the_merge_and_says_so(study):
    r, first, _ = study
    (r / "pixi.toml").write_text(PIXI.replace("test -f ok.txt", f"echo '# mine' >> {r}/pixi.toml"))
    base = commit_all(r, "a check during which pixi.toml is edited")
    with pytest.raises(SystemExit, match="git refused the merge"):
        move.move(first, r)
    assert head(r) == base and (r / "pixi.toml").read_text().endswith("# mine\n")


def test_a_failing_check_moves_nothing(study):
    r, first, _ = study
    sh("git", "rm", "-q", "ok.txt", cwd=r)
    base = commit_all(r, "no ok")
    with pytest.raises(SystemExit, match="refused"):
        move.move(first, r)
    assert head(r) == base and sh("git", "status", "--porcelain", cwd=r) == ""
    assert len(sh("git", "worktree", "list", cwd=r).splitlines()) == 1
    assert sh("git", "branch", "--format=%(refname:short)", cwd=r) == "main"


def test_a_branch_that_moved_on_keeps_the_move_on_its_own_branch(study, capsys):
    r, first, _ = study
    (r / "pixi.toml").write_text(PIXI.replace("test -f ok.txt", f"git -C {r} commit -q --allow-empty -m meanwhile"))
    commit_all(r, "a check during which main moves")
    assert move.move(first, r) != 0
    assert f"git merge study-kit-{first}" in capsys.readouterr().out
    assert sh("git", "log", "-1", "--format=%s", cwd=r) == "meanwhile"
    assert sh("git", "log", "-1", "--format=%s", f"study-kit-{first}", cwd=r) == f"study-kit {first}"


def test_pre_push_uses_the_clones_ref(study, tmp_path, monkeypatch):
    r, first, second = study
    assert move.move(first, r) == 0
    text = (r / "kit.toml").read_text()
    (r / "kit.toml").write_text(text.replace(first, second))
    sha = commit_all(r, "kit two")
    (r / "kit.toml").write_text(text)                                  # the checkout names the first
    monkeypatch.setenv("PYTHONPATH", str(r / ".studykit" / first / "src"))     # as activation leaves it
    assert prepush.run_checks(str(r), sha, str(tmp_path / "c.log")) == 0, (tmp_path / "c.log").read_text()
    assert f"{r}/.studykit/{second}/src/studykit" in (tmp_path / "c.log").read_text()


def test_sync_says_nothing_when_the_kits_files_are_current(study):
    # slab's first `pixi run test` after the move printed "wrote report/writing-rules.md" with nothing to write
    r, first, _ = study
    assert move.move(first, r) == 0
    rules = r / "report" / "writing-rules.md"
    before = rules.stat().st_mtime_ns
    env = {**prepush.clean_env(), "PYTHONPATH": str(r / ".studykit" / first / "src"), "STUDYKIT_MOVING": "1"}
    out = subprocess.run([sys.executable, "-m", "studykit", "sync"], cwd=r, env={**env, "STUDYKIT_FRESH": "1"},
                         capture_output=True, text=True, check=True).stdout
    assert out == "" and rules.stat().st_mtime_ns == before


def test_a_rerun_with_the_branch_still_there_says_what_to_do(study):
    r, first, _ = study
    (r / "pixi.toml").write_text(PIXI.replace("test -f ok.txt", f"git -C {r} commit -q --allow-empty -m meanwhile"))
    commit_all(r, "x")
    assert move.move(first, r) != 0
    kept = sh("git", "rev-parse", f"study-kit-{first}", cwd=r)
    with pytest.raises(SystemExit, match=f"merge or delete branch study-kit-{first}"):
        move.move(first, r)
    assert sh("git", "rev-parse", f"study-kit-{first}", cwd=r) == kept


def test_a_repository_without_a_lock_is_refused(study):
    r, first, _ = study
    sh("git", "rm", "-q", "pixi.lock", cwd=r)
    commit_all(r, "no lock")
    with pytest.raises(SystemExit, match="no pixi.lock"):
        move.move(first, r)


def needs_more(t: str) -> str:
    """The kit's pyproject with a new dependency, a raised bound and a new one in the review extra."""
    t = t.replace('"matplotlib>=3.8"', '"matplotlib>=3.9"').replace('"pyspellchecker"]', '"pyspellchecker", "brandnewdep>=2"]')
    return t.replace('review = ["pymupdf>=1.24"]', 'review = ["pymupdf>=1.25"]')


def test_a_later_move_adds_and_raises_the_kits_dependencies(study, tmp_path, capsys):
    r, first, _ = study
    assert move.move(first, r) == 0
    lock = (r / "pixi.lock").read_text()
    third = kitremote.publish(tmp_path, "pyproject.toml", needs_more)
    capsys.readouterr()
    assert move.move(third, r) == 0
    deps = tomllib.loads((r / "pixi.toml").read_text())["pypi-dependencies"]
    assert (deps["brandnewdep"], deps["matplotlib"], deps["pymupdf"]) == (">=2", ">=3.9", ">=1.25")
    assert (r / "pixi.lock").read_text() != lock
    out = capsys.readouterr().out
    assert "brandnewdep" in out and "matplotlib" in out and "pixi.lock" in out


def test_a_dependency_change_refuses_a_dirty_pixi_toml(study, tmp_path):
    r, first, _ = study
    assert move.move(first, r) == 0
    third = kitremote.publish(tmp_path, "pyproject.toml", needs_more)
    with open(r / "pixi.toml", "a") as f:
        f.write("# mine\n")
    with pytest.raises(SystemExit, match="(?s)uncommitted changes.*pixi.toml"):
        move.move(third, r)


@pytest.mark.parametrize("old, new", [
    ('"*"', '">=3.9"'), ('">=3.8,<4"', '">=3.9,<4"'), ('"<4"', '">=3.9,<4"'),
    ('">=3.10"', '">=3.10"'), ('"3.9.*"', '"3.9.*"'), ('"==3.9.1"', '"==3.9.1"'),
])
def test_a_lower_bound_is_raised_and_nothing_else(old, new):
    text = f'[dependencies]\nmatplotlib = {old}\n\n[activation]\nscripts = ["{move.ACTIVATE}"]\n'
    out, _ = move.updated_pixi(text, '[project]\ndependencies = ["matplotlib>=3.9"]\n')
    assert tomllib.loads(out)["dependencies"]["matplotlib"] == new.strip('"')
    assert (out == text) == (old == new)


def test_a_bound_that_cannot_be_raised_safely_refuses():
    with pytest.raises(SystemExit, match="matplotlib"):
        move.updated_pixi('[dependencies]\nmatplotlib = "3.8.*"\n', '[project]\ndependencies = ["matplotlib>=3.9"]\n')


def test_a_move_to_a_tag_records_its_commit_and_another_commit_refuses(study):
    r, first, second = study
    assert move.move("v9.0.0", r) == 0      # the kit at v9.0.0 is the first commit
    kit = tomllib.loads((r / "kit.toml").read_text())["kit"]
    assert (kit["version"], kit["commit"]) == ("v9.0.0", first)
    assert move.move(second, r) == 0        # a commit ref needs no second line
    assert "commit" not in tomllib.loads((r / "kit.toml").read_text())["kit"]


FEATURED = """[workspace]
name = "f"
channels = ["conda-forge"]
platforms = ["linux-64"]

[feature.base.dependencies]
python = "3.12.*"
numpy = ">=1.26"

[feature.g4.pypi-dependencies]
study-kit = { git = "https://example.org/study-kit.git", tag = "v1.27.1" }

[feature.g4.tasks]
test = "pytest -q"

[environments]
default = { features = ["base", "g4"], no-default-feature = true }
"""
PYPROJECT = '[project]\nname = "study-kit"\ndependencies = ["numpy>=1.26", "pypdf>=4"]\n'


def test_a_pin_in_a_feature_migrates_inside_that_feature():
    # fast_qmd, 27 Dec 2026: its environments leave the default feature out, so the pin sits in a feature and
    # 1.28.0's move refused it; top-level tables would reach none of its environments
    import tomllib
    text, notes = move.updated_pixi(move.migrated_pixi(FEATURED), PYPROJECT)
    m = tomllib.loads(text)
    g4 = m["feature"]["g4"]
    assert "study-kit" not in g4["pypi-dependencies"] and g4["pypi-dependencies"]["pypdf"] == ">=4"
    assert g4["activation"]["scripts"] == [move.ACTIVATE]
    assert "activation" not in m and "pypi-dependencies" not in m and "numpy" not in g4["pypi-dependencies"], text
    assert not move.pinned_in_pixi(text) and notes == ["added pypdf>=4"]
    # a later move finds the kit's part by its activation script
    later, notes = move.updated_pixi(text, PYPROJECT.replace('"pypdf>=4"', '"pypdf>=4", "tomli-w"'))
    assert tomllib.loads(later)["feature"]["g4"]["pypi-dependencies"]["tomli-w"] == "*" and notes == ["added tomli-w"]


def test_a_pin_in_two_places_is_refused():
    two = FEATURED + '\n[feature.cuda.pypi-dependencies]\nstudy-kit = { git = "https://example.org/study-kit.git", tag = "v1.27.1" }\n'
    with pytest.raises(SystemExit, match="2 places"):
        move.migrated_pixi(two)
