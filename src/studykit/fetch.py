"""The kit's source, fetched by the tag or commit kit.toml names into <repo>/.studykit (git-ignored),
so a new release changes no pixi.lock. Standard library only: `sync` copies this file to a repository
as tools/studykit_fetch.py, whose activation script evaluates what it prints.

    [kit]                                   # kit.toml
    version = "v1.28.0"                     # a release tag, or a 40-hex commit (to try `next`)
    url = "https://github.com/DanielChahine004/study-kit.git"     # the default

    python studykit_fetch.py [root]         # prints the shell `export` lines that make the kit importable
    STUDYKIT_PATH=<checkout>/src            # use this source instead of fetching (kit development)
"""
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

URL = "https://github.com/DanielChahine004/study-kit.git"
REF = re.compile(r"v\d+\.\d+\.\d+|[0-9a-f]{40}")
CACHE = ".studykit"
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
    return tomllib.loads(f.read_text()).get("kit", {})


def kit_ref(root: Path) -> str:
    """The tag or commit kit.toml pins."""
    v = table(root).get("version")
    if not v:
        raise KitError(f"{Path(root) / 'kit.toml'} has no [kit] version")
    return check_ref(v)


def _git(args: list[str], cwd: Path) -> None:
    """Run git in cwd; a failure raises git's message."""
    env = {k: v for k, v in os.environ.items() if k not in GIT_HOOK}
    env["GIT_TERMINAL_PROMPT"] = "0"
    try:
        r = subprocess.run(["git", *args], cwd=cwd, env=env, capture_output=True, text=True)
    except FileNotFoundError:
        raise KitError("no git on PATH") from None
    if r.returncode:
        raise KitError(r.stderr.strip())


def kit_path(root: Path, ref: str, url: str | None = None, override: bool = True) -> Path:
    """The kit's src folder for ref: STUDYKIT_PATH when set (unless override is False), else
    <root>/.studykit/<ref>/src, fetched first if missing. The fetch goes to a temporary folder that is
    renamed when complete, so a half fetch never looks like a whole one."""
    dev = os.environ.get("STUDYKIT_PATH") if override else None
    if dev:
        if not (Path(dev) / "studykit" / "__init__.py").is_file():
            raise KitError(f"STUDYKIT_PATH={dev} holds no studykit package")
        return Path(dev).resolve()
    check_ref(ref)
    root = Path(root).resolve()
    dest = root / CACHE / ref
    if (dest / "src").is_dir():
        return dest / "src"
    url = url or table(root).get("url", URL)
    dest.parent.mkdir(exist_ok=True)
    (dest.parent / ".gitignore").write_text("*\n")          # never shows as untracked, even before `sync`
    tmp = Path(tempfile.mkdtemp(prefix=".fetching-", dir=dest.parent))
    try:
        _git(["init", "-q"], tmp)
        _git(["fetch", "-q", "--depth", "1", url, ref if len(ref) == 40 else f"refs/tags/{ref}"], tmp)
        _git(["checkout", "-q", "FETCH_HEAD"], tmp)
        if not (tmp / "src" / "studykit" / "__init__.py").is_file():
            raise KitError("it holds no src/studykit")
        try:
            tmp.rename(dest)
        except OSError:
            if not (dest / "src").is_dir():       # else another process finished the same fetch first
                raise
    except (KitError, OSError) as e:
        raise KitError(f"could not fetch study-kit {ref} from {url}: {e}") from None
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return dest / "src"


def exports(root: Path) -> str:
    """The shell lines that put the kit on PYTHONPATH and load its pytest plugin. On failure they make
    every `import studykit` raise the cause, so no other installed copy is used in its place."""
    try:
        src, err = kit_path(root, "" if os.environ.get("STUDYKIT_PATH") else kit_ref(root)), None
    except Exception as e:
        err = f"study-kit: {e}"
        try:
            (Path(root) / CACHE).mkdir(exist_ok=True)
            (Path(root) / CACHE / ".gitignore").write_text("*\n")
            src = Path(root) / CACHE / ".failed"
            (src / "studykit").mkdir(parents=True, exist_ok=True)
        except OSError:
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
