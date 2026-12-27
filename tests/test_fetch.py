"""The kit fetched by tag or commit into a repository's .studykit cache (studykit.fetch)."""
import ast
import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

import kitremote
from studykit import fetch


@pytest.fixture
def study(tmp_path: Path, monkeypatch):
    """(repository root, first commit, second commit) with kit.toml pointing at a local bare kit."""
    monkeypatch.delenv("STUDYKIT_PATH", raising=False)
    url, first, second = kitremote.make(tmp_path)
    root = tmp_path / "study"
    root.mkdir()
    (root / "kit.toml").write_text(f'[kit]\nversion = "v9.0.0"\nurl = "{url}"\n')
    return root, first, second


def test_kit_ref_reads_kit_toml_and_refuses_other_names(study):
    root, first, _ = study
    assert fetch.kit_ref(root) == "v9.0.0"
    for bad in ("main", "v1.2", first[:12]):
        (root / "kit.toml").write_text(f'[kit]\nversion = "{bad}"\n')
        with pytest.raises(fetch.KitError, match="kit.toml"):
            fetch.kit_ref(root)
    (root / "kit.toml").write_text("")
    with pytest.raises(fetch.KitError, match=r"\[kit\] version"):
        fetch.kit_ref(root)


def test_fetch_by_tag_and_by_commit(study):
    root, first, second = study
    tag = fetch.kit_path(root, "v9.0.0")
    assert tag == root / ".studykit" / "v9.0.0" / "src" and (tag / "studykit" / "__init__.py").exists()
    assert "second release" not in (tag / "studykit" / "fetch.py").read_text()
    assert "second release" in (fetch.kit_path(root, second) / "studykit" / "fetch.py").read_text()
    shutil.rmtree(Path((root / "kit.toml").read_text().split('url = "file://')[1].split('"')[0]))
    assert fetch.kit_path(root, "v9.0.0") == tag          # cached: the remote is not asked again


def test_a_half_fetch_is_not_used(study, monkeypatch):
    root, first, _ = study
    real = fetch._git

    def dies_midway(args, cwd, deadline):
        if args[0] == "checkout":
            (Path(cwd) / "src" / "studykit").mkdir(parents=True)
            (Path(cwd) / "src" / "studykit" / "__init__.py").write_text("half")
            raise fetch.KitError("killed")
        return real(args, cwd, deadline)

    monkeypatch.setattr(fetch, "_git", dies_midway)
    with pytest.raises(fetch.KitError):
        fetch.kit_path(root, first)
    assert not (root / ".studykit" / first).exists()
    monkeypatch.setattr(fetch, "_git", real)
    assert "half" != (fetch.kit_path(root, first) / "studykit" / "__init__.py").read_text()


def test_a_failed_fetch_names_ref_url_and_gits_message(study):
    root, _, _ = study
    with pytest.raises(fetch.KitError) as e:
        fetch.kit_path(root, "v1.0.0")
    assert "v1.0.0" in str(e.value) and "kit.git" in str(e.value) and "couldn't find remote ref" in str(e.value)


def test_studykit_path_overrides_the_fetch(study, monkeypatch, tmp_path):
    root, _, _ = study
    dev = tmp_path / "kitwork" / "src"
    monkeypatch.setenv("STUDYKIT_PATH", str(dev))
    assert fetch.kit_path(root, "v1.0.0") == dev and not (root / ".studykit").exists()
    monkeypatch.setenv("STUDYKIT_PATH", str(tmp_path / "nowhere"))
    with pytest.raises(fetch.KitError, match="STUDYKIT_PATH"):
        fetch.kit_path(root, "v1.0.0")


def test_a_hanging_remote_fails_within_the_timeout(study, monkeypatch):
    root, _, _ = study
    with socket.socket() as s:                       # connects, then says nothing
        s.bind(("127.0.0.1", 0))
        s.listen()
        monkeypatch.setattr(fetch, "TIMEOUT_S", 2, raising=False)
        t = time.time()
        with pytest.raises(fetch.KitError, match="(?s)v9.0.0.*timed out"):
            fetch.kit_path(root, "v9.0.0", f"http://127.0.0.1:{s.getsockname()[1]}/kit.git")
        assert time.time() - t < 10
    assert list((root / ".studykit").glob(".fetching-*")) == []


def test_a_fetch_removes_old_leftovers_only(study):
    root, _, _ = study
    old, new = root / ".studykit" / ".fetching-old", root / ".studykit" / ".fetching-new"
    old.mkdir(parents=True)
    new.mkdir()
    os.utime(old, (time.time() - 3600,) * 2)
    fetch.kit_path(root, "v9.0.0")
    assert not old.exists() and new.exists()


@pytest.mark.parametrize("cached", [False, True])
def test_a_tag_that_is_not_the_recorded_commit_refuses(study, cached):
    root, first, second = study
    if cached:
        fetch.kit_path(root, "v9.0.0")
        assert (root / ".studykit" / "v9.0.0" / "commit").read_text().strip() == first
    with open(root / "kit.toml", "a") as f:
        f.write(f'commit = "{second}"\n')
    with pytest.raises(fetch.KitError, match=f"(?s){first}.*{second}|{second}.*{first}"):
        fetch.kit_path(root, "v9.0.0")
    assert cached or not (root / ".studykit" / "v9.0.0").exists()


def test_the_script_with_a_relative_root_exports_absolute_paths(study):
    root, _, _ = study
    r = activated(root, 'echo "$PYTHONPATH"', args=".")
    assert r.stdout.strip() == f"{root}/.studykit/v9.0.0/src", r.stderr


@pytest.mark.parametrize("fault", [
    "sys.modules['tomllib'] = None",                                   # Python before 3.11
    "import subprocess; subprocess.Popen = lambda *a, **k: sys.exit('boom')",    # not an Exception
])
def test_any_failure_still_exports_the_failing_stub(study, fault):
    root, _, _ = study
    (root / "tools").mkdir()
    shutil.copy(fetch.__file__, root / "tools" / "studykit_fetch.py")
    other = root / "other" / "studykit"                # another installed copy, which must not be reached
    other.mkdir(parents=True)
    (other / "__init__.py").write_text("")
    code = f"import sys, runpy; {fault}; sys.argv = ['f', {str(root)!r}]; runpy.run_path('tools/studykit_fetch.py', run_name='__main__')"
    out = subprocess.run([sys.executable, "-c", code], cwd=root, capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    r = subprocess.run(["bash", "-c", out.stdout + f"\n{sys.executable} -c 'import studykit'"], cwd=root,
                       env={"PATH": "/usr/bin:/bin", "PYTHONPATH": str(other.parent)}, capture_output=True, text=True)
    assert r.returncode != 0 and "ImportError: study-kit:" in r.stderr, r.stderr


def test_the_script_parses_on_an_old_python():
    ast.parse(Path(fetch.__file__).read_text(), feature_version=(3, 8))
    assert "from __future__ import annotations" in Path(fetch.__file__).read_text()


def test_twelve_fetches_at_once_all_succeed(study):
    root, _, _ = study
    shutil.copy(fetch.__file__, root / "fetch_copy.py")
    ps = [subprocess.Popen([sys.executable, "fetch_copy.py", str(root)], cwd=root, stdout=subprocess.PIPE, text=True)
          for _ in range(12)]
    outs = [p.communicate(timeout=60)[0] for p in ps]
    assert all(".studykit/v9.0.0/src" in o and "echo" not in o for o in outs), outs
    assert list((root / ".studykit").glob(".fetching-*")) == []


def activated(root: Path, then: str, args: str = "") -> subprocess.CompletedProcess:
    """Run `then` in a shell that evaluated the standalone script's output."""
    (root / "tools").mkdir(exist_ok=True)
    shutil.copy(fetch.__file__, root / "tools" / "studykit_fetch.py")
    cmd = f'eval "$({sys.executable} tools/studykit_fetch.py {args})"; {then}'
    env = {"PATH": "/usr/bin:/bin", "HOME": str(root)}
    return subprocess.run(["bash", "-c", cmd], cwd=root, env=env, capture_output=True, text=True)


def test_the_script_exports_the_kit_and_its_pytest_plugin(study):
    root, _, _ = study
    r = activated(root, f'echo "$PYTEST_PLUGINS|$PYTHONPATH"; {sys.executable} -c "import studykit; print(studykit.__file__)"')
    assert r.returncode == 0, r.stderr
    env, where = r.stdout.split()
    assert env == f"studykit.plugin|{root}/.studykit/v9.0.0/src"       # no trailing ':' (that is the cwd)
    assert where.startswith(f"{root}/.studykit/v9.0.0/src/")


def test_the_script_on_failure_makes_every_import_fail_with_the_cause(study):
    root, _, _ = study
    (root / "kit.toml").write_text((root / "kit.toml").read_text().replace("v9.0.0", "v1.0.0"))
    r = activated(root, f'{sys.executable} -c "import studykit"')
    assert r.returncode != 0
    assert r.stderr.count("v1.0.0") >= 2 and "couldn't find remote ref" in r.stderr.split("Traceback")[1]


def test_the_failing_stub_of_a_relative_root_holds_after_cd(study):
    root, _, _ = study
    (root / "kit.toml").write_text((root / "kit.toml").read_text().replace("v9.0.0", "v1.0.0"))
    r = activated(root, f'cd tools && {sys.executable} -c "import studykit"', args=".")
    assert r.returncode != 0 and "ImportError: study-kit:" in r.stderr, r.stderr
