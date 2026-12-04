"""A stamped snapshot: a frozen in-repo copy of another repository's code (say `code/slab_g4`), so a
paper runs from a fresh clone and its archive is complete.

    python -m studykit snapshot code/slab_g4 ../slab_g4 3cdaa6b
    python -m studykit snapshot code/gate ../gate-study fbd3555 -- pixi.toml step1_tools

empties the folder, extracts `git archive <commit> [paths]` of the source into it, and writes
`<folder>/.snapshot.json` with the source's GitHub URL (never a local path), the full commit hash,
the paths (if only some were copied) and a sha256 over the folder's files. The source is a local
checkout or a git URL, given on the command line only. `check(folder)` lists what is wrong: no
stamp, or files that no longer match it (a hand edit, a missing or an extra file). It does not
re-fetch the source: it proves the copy is what the stamp recorded. Folders: kit.toml `[snapshots] folders`.
"""
import hashlib
import io
import json
import re
import shutil
import subprocess
import tarfile
import tempfile
from pathlib import Path

from studykit import config

STAMP = ".snapshot.json"
ROOT = config.root()


def _git(repo, *args, text=True):
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=text).stdout


def _files(folder):
    """The folder's files; inside a git checkout, only those git does not ignore, so a build made
    inside the copy (ignored output) does not count as a change."""
    r = subprocess.run(["git", "-C", str(folder), "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                       capture_output=True, text=True)
    if r.returncode == 0:
        return [f for f in (folder / n for n in r.stdout.split("\0") if n) if f.is_file()]
    return [p for p in folder.rglob("*") if p.is_file()]


def digest(folder):
    """sha256 over the files under folder (not the stamp, git-ignored files, `__pycache__` or .pyc), in sorted order of
    relative POSIX path: each file adds its path and its bytes."""
    folder = Path(folder)
    h = hashlib.sha256()
    for f in sorted(_files(folder)):
        rel = f.relative_to(folder)
        if rel.as_posix() != STAMP and "__pycache__" not in rel.parts and f.suffix != ".pyc":
            h.update(rel.as_posix().encode() + b"\0" + f.read_bytes())
    return h.hexdigest()


def _origin(repo, given):
    """The source's public name: its origin as https://github.com/<owner>/<repo> if GitHub, else the
    URL as given; a local path (or no remote) becomes the folder's name."""
    try:
        url = _git(repo, "remote", "get-url", "origin").strip().removesuffix(".git")
    except subprocess.CalledProcessError:
        url = given
    m = re.match(r"(?:git@github\.com:|https://github\.com/)(.+)", url)
    if m:
        return f"https://github.com/{m.group(1)}"
    return url if re.match(r"\w+://|\w+@[\w.]+:", url) and not url.startswith("file:") else Path(url).name


def take(name_or_path, source, commit="HEAD", paths=(), root=ROOT):
    """Copy the source repository at commit (all of it, or only paths) into the folder and stamp it."""
    dest = Path(root) / name_or_path
    remote = bool(re.match(r"\w+://|\w+@[\w.]+:", str(source)))
    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp) / "clone" if remote else Path(source).expanduser()
        if remote:
            subprocess.run(["git", "clone", "-q", str(source), str(repo)], check=True)
        full = _git(repo, "rev-parse", "--verify", f"{commit}^{{commit}}").strip()
        tar = _git(repo, "archive", "--format=tar", full, *paths, text=False)
        shutil.rmtree(dest, ignore_errors=True)
        dest.mkdir(parents=True)
        tarfile.open(fileobj=io.BytesIO(tar)).extractall(dest, filter="data")
        stamp = {"source": _origin(repo, str(source)), "commit": full, **({"paths": list(paths)} if paths else {})}
    (dest / STAMP).write_text(json.dumps({**stamp, "sha256": digest(dest)}, indent=2) + "\n")
    print(f"copied {stamp['source']} @ {full[:10]}{' (' + ' '.join(paths) + ')' if paths else ''} into {name_or_path}")


def check(folder):
    """What is wrong with the snapshot in folder: [] when its files match its stamp."""
    stamp = Path(folder) / STAMP
    if not stamp.exists():
        return [f"{folder} has no {STAMP}: make the copy with `python -m studykit snapshot {folder} <source>`"]
    try:
        want = json.loads(stamp.read_text())["sha256"]
    except (ValueError, KeyError):
        return [f"{stamp} cannot be read: make the copy again with `python -m studykit snapshot {folder} <source>`"]
    if digest(folder) != want:
        return [f"the copy in {folder} no longer matches its stamp: it was edited by hand or files were added or "
                f"removed; rerun `python -m studykit snapshot {folder} ...` or revert the edit"]
    return []
