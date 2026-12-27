"""The kit's source, fetched by the tag or commit kit.toml names into <repo>/.studykit (git-ignored),
so a new release changes no pixi.lock. Standard library only: `sync` copies this file to a repository
as tools/studykit_fetch.py, whose activation script evaluates what it prints.

    [kit]                                   # kit.toml
    version = "v1.28.0"                     # a release tag, or a 40-hex commit (to try `next`)
    commit = "<40-hex>"                     # written by `move` for a tag: a tag that has moved is refused
    url = "https://github.com/DanielChahine004/study-kit.git"     # the default

    python studykit_fetch.py [root]         # prints the shell `export` lines that make the kit importable
    STUDYKIT_PATH=<checkout>/src            # use this source instead of fetching (kit development)
"""
from __future__ import annotations

import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

try:
    import tomllib
except ImportError:             # Python before 3.11: exports() must still run, to export the failing stub
    tomllib = None

URL = "https://github.com/DanielChahine004/study-kit.git"
REF = re.compile(r"v\d+\.\d+\.\d+|[0-9a-f]{40}")
CACHE = ".studykit"
RECORD = "commit"           # beside <cache>/<ref>/src: the commit it holds
TIMEOUT_S = 60              # for one whole fetch
STALE_S = 600               # a temporary fetch folder older than this was left by a killed fetch
# set by git for its hooks: left in, the fetch's git commands would act on the repository running the hook
GIT_HOOK = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR", "GIT_OBJECT_DIRECTORY",
            "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_PREFIX", "GIT_NAMESPACE", "GIT_SHALLOW_FILE")


class KitError(Exception):
    """The kit named by kit.toml cannot be had."""


def check_ref(ref: str) -> str:
    """ref itself when it is a release tag or a 40-hex commit; else raise."""
    if not REF.fullmatch(ref):
        raise KitError(f"kit.toml [kit] version {ref!r} is neither a tag vX.Y.Z nor a 40-hex commit")
    return ref


def table(root: Path) -> dict:
    """kit.toml's [kit] table ({} when there is none)."""
    f = Path(root) / "kit.toml"
    if not f.is_file():
        raise KitError(f"no kit.toml in {root}")
    if tomllib is None:
        raise KitError(f"Python 3.11 or newer is needed to read kit.toml; this is {sys.version.split()[0]}")
    return tomllib.loads(f.read_text()).get("kit", {})


def kit_ref(root: Path) -> str:
    """The tag or commit kit.toml pins."""
    v = table(root).get("version")
    if not v:
        raise KitError(f"{Path(root) / 'kit.toml'} has no [kit] version")
    return check_ref(v)


def _git(args: list[str], cwd: Path, deadline: float) -> str:
    """git's output, run in cwd and killed (with its helpers) at deadline; a failure raises git's message."""
    env = {k: v for k, v in os.environ.items() if k not in GIT_HOOK}
    env["GIT_TERMINAL_PROMPT"] = "0"
    slow = ["-c", "http.lowSpeedLimit=1000", "-c", "http.lowSpeedTime=20"]
    try:
        # its own process group: git's remote helper holds the pipes, so it must be killed too
        p = subprocess.Popen(["git", *slow, *args], cwd=cwd, env=env, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, text=True, start_new_session=True)
    except FileNotFoundError:
        raise KitError("no git on PATH") from None
    try:
        out, err = p.communicate(timeout=max(deadline - time.monotonic(), 0.1))
    except BaseException as e:
        os.killpg(p.pid, signal.SIGKILL)
        p.communicate()
        if isinstance(e, subprocess.TimeoutExpired):
            raise KitError(f"git {args[0]} timed out (the whole fetch has {TIMEOUT_S} s)") from None
        raise
    if p.returncode:
        raise KitError(err.strip())
    return out.strip()


def remove_stale(cache: Path) -> None:
    """Remove the temporary folders that killed fetches left in cache."""
    for d in cache.glob(".fetching-*"):
        try:
            if time.time() - d.stat().st_mtime > STALE_S:
                shutil.rmtree(d, ignore_errors=True)
        except FileNotFoundError:           # another process removed or renamed it
            pass


def check_commit(ref: str, got: str, want: str | None, where: str) -> None:
    """Raise when kit.toml records a commit for ref and got is another one."""
    if want and got != want:
        raise KitError(f"study-kit {ref} {where} is commit {got}, but kit.toml records commit {want}")


def kit_commit(src: Path) -> str:
    """The commit of a fetched kit (kit_path's result, not a STUDYKIT_PATH one)."""
    return (src.parent / RECORD).read_text().strip()


def kit_path(root: Path, ref: str, url: str | None = None, override: bool = True, commit: str | None = None) -> Path:
    """The kit's src folder for ref: STUDYKIT_PATH when set (unless override is False), else
    <root>/.studykit/<ref>/src, fetched first if missing. The fetch goes to a temporary folder that is
    renamed when complete, so a half fetch never looks like a whole one. commit: the one ref must be
    ("" for any; None for what root's kit.toml records for this ref)."""
    dev = os.environ.get("STUDYKIT_PATH") if override else None
    if dev:
        if not (Path(dev) / "studykit" / "__init__.py").is_file():
            raise KitError(f"STUDYKIT_PATH={dev} holds no studykit package")
        return Path(dev).resolve()
    check_ref(ref)
    root = Path(root).resolve()
    if commit is None:
        t = table(root) if (root / "kit.toml").is_file() else {}
        commit = t.get("commit") if t.get("version") == ref else None
    dest = root / CACHE / ref
    if (dest / "src").is_dir() and (dest / RECORD).is_file():
        check_commit(ref, kit_commit(dest / "src"), commit, f"in {dest}")
        return dest / "src"
    url = url or table(root).get("url", URL)
    dest.parent.mkdir(exist_ok=True)
    (dest.parent / ".gitignore").write_text("*\n")          # never shows as untracked, even before `sync`
    remove_stale(dest.parent)
    if dest.exists() and not (dest / RECORD).is_file():     # a cache with no recorded commit: fetch it again
        shutil.rmtree(dest)
    tmp = Path(tempfile.mkdtemp(prefix=".fetching-", dir=dest.parent))
    deadline = time.monotonic() + TIMEOUT_S
    try:
        _git(["init", "-q"], tmp, deadline)
        _git(["fetch", "-q", "--depth", "1", url, ref if len(ref) == 40 else f"refs/tags/{ref}"], tmp, deadline)
        _git(["checkout", "-q", "FETCH_HEAD"], tmp, deadline)
        got = _git(["rev-parse", "HEAD"], tmp, deadline)
        check_commit(ref, got, commit, f"at {url}")
        if not (tmp / "src" / "studykit" / "__init__.py").is_file():
            raise KitError("it holds no src/studykit")
        (tmp / RECORD).write_text(got + "\n")
        try:
            tmp.rename(dest)
        except OSError:
            if not (dest / RECORD).is_file():     # else another process finished the same fetch first
                raise
    except (KitError, OSError) as e:
        raise KitError(f"could not fetch study-kit {ref} from {url}: {e}") from None
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return dest / "src"


def exports(root: Path) -> str:
    """The shell lines that put the kit on PYTHONPATH and load its pytest plugin. On any failure they
    make every `import studykit` raise the cause, so no other installed copy is used in its place."""
    err = None
    try:
        root = Path(root).resolve()
        src = kit_path(root, "" if os.environ.get("STUDYKIT_PATH") else kit_ref(root))
    except BaseException as e:
        err = f"study-kit: {e or type(e).__name__}"
        try:
            src = Path(os.path.abspath(root)) / CACHE / ".failed"
            (src / "studykit").mkdir(parents=True, exist_ok=True)
            (src.parent / ".gitignore").write_text("*\n")
            (src / "studykit" / "__init__.py").write_text(f"raise ImportError({err!r})\n")
        except BaseException:
            src = Path(tempfile.mkdtemp(prefix="studykit-failed-"))
            (src / "studykit").mkdir()
            (src / "studykit" / "__init__.py").write_text(f"raise ImportError({err!r})\n")
    lines = [f"echo {shlex.quote(err)} >&2"] if err else []
    lines += [f'export PYTHONPATH={shlex.quote(str(src))}"${{PYTHONPATH:+:$PYTHONPATH}}"',
              "export PYTEST_PLUGINS=studykit.plugin"]
    return "\n".join(lines)


if __name__ == "__main__":
    print(exports(Path(sys.argv[1] if len(sys.argv) > 1 else
                       os.environ.get("PIXI_PROJECT_ROOT") or Path(__file__).resolve().parents[1])))
