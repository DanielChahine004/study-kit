"""A throwaway kit remote for the tests: this checkout's kit source in a bare repository."""
import shutil
import subprocess
from pathlib import Path

KIT = Path(__file__).resolve().parents[1]


def sh(*a: str, cwd: Path) -> str:
    """A command's output; a failure raises."""
    return subprocess.run(a, cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def commit_all(r: Path, msg: str) -> str:
    """Commit everything in r; return the commit."""
    sh("git", "add", "-A", cwd=r)
    sh("git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", msg, cwd=r)
    return sh("git", "rev-parse", "HEAD", cwd=r)


def publish(tmp: Path, name: str, edit) -> str:
    """Commit `edit` (of one file's text) on top of the remote's kit; return the commit."""
    w = tmp / "kitwork"
    f = w / name
    f.write_text(edit(f.read_text()))
    sha = commit_all(w, "next")
    sh("git", "push", "-q", "--force", "--tags", str(tmp / "kit.git"), "HEAD:main", cwd=w)
    return sha


def make(tmp: Path) -> tuple[str, str, str]:
    """(url, first commit, second commit): the first is tagged v9.0.0; the second changes fetch.py."""
    work, bare = tmp / "kitwork", tmp / "kit.git"
    shutil.copytree(KIT / "src", work / "src", ignore=shutil.ignore_patterns("__pycache__", "*.egg-info"))
    shutil.copy(KIT / "pyproject.toml", work / "pyproject.toml")
    sh("git", "init", "-q", "-b", "main", cwd=work)
    first = commit_all(work, "one")
    sh("git", "tag", "v9.0.0", cwd=work)
    with open(work / "src" / "studykit" / "fetch.py", "a") as f:
        f.write("# second release\n")
    second = commit_all(work, "two")
    sh("git", "clone", "-q", "--bare", str(work), str(bare), cwd=tmp)
    return f"file://{bare}", first, second
