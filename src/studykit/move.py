"""`python -m studykit move [REF]`: move a repository to the kit's tag or commit REF in one commit.

The commit is made in a temporary worktree at HEAD (branch study-kit-REF): kit.toml's [kit] version, then
the new kit's `sync` (tools/studykit_fetch.py, tools/studykit_activate.sh, .gitignore, the rules copy).
A repository that still pins the kit in pixi.toml is migrated in the same commit: the pin is dropped,
the kit's own dependencies are added, pixi.toml activates the kit, and pixi.lock is renewed.
The pre-push checks (kit.toml [prepush]) run on the commit; on a pass the checkout's branch is
fast-forwarded to it, leaving every other file, dirty or not, as it is.
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

from . import config, fetch, prepush

ACTIVATE = "tools/studykit_activate.sh"
FETCH = "tools/studykit_fetch.py"
ACTIVATE_TEXT = """# written by study-kit (python -m studykit sync): puts the kit kit.toml names on PYTHONPATH
eval "$("$CONDA_PREFIX/bin/python" "$PIXI_PROJECT_ROOT/tools/studykit_fetch.py")"
"""


def write_files(root: Path) -> list[str]:
    """Write the activation files and the .gitignore line this kit needs; the names of those changed."""
    root, changed = Path(root), []
    ignore = root / ".gitignore"
    old = ignore.read_text() if ignore.exists() else ""
    want = {FETCH: Path(fetch.__file__).read_text(), ACTIVATE: ACTIVATE_TEXT}
    if ".studykit/" not in old.splitlines():
        want[".gitignore"] = old + ("\n" if old and not old.endswith("\n") else "") + ".studykit/\n"
    for name, text in want.items():
        f = root / name
        if not f.exists() or f.read_text() != text:
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(text)
            changed.append(name)
    return changed


def written(root: Path) -> list[str]:
    """The files a move writes without migrating: kit.toml and what `sync` writes."""
    rules = config.load(root)["rules"]
    return ["kit.toml", FETCH, ACTIVATE, ".gitignore", rules["copy"]] + ([rules["agent"]] if rules.get("agent") else [])


def set_version(text: str, ref: str) -> str:
    """kit.toml's text with [kit] version = ref, everything else as it was."""
    line = f'version = "{ref}"'
    m = re.search(r"(?m)^\[kit\][ \t]*(#.*)?\n", text)
    if not m:
        out = text + ("\n" if text and not text.endswith("\n") else "") + f"\n[kit]\n{line}\n"
    else:
        rest = text[m.end():]
        end = re.search(r"(?m)^\[", rest)
        body, after = (rest[:end.start()], rest[end.start():]) if end else (rest, "")
        body, n = re.subn(r"(?m)^version[ \t]*=.*$", line, body)
        out = text[:m.end()] + (body if n else f"{line}\n{body}") + after
    if tomllib.loads(out).get("kit", {}).get("version") != ref:
        raise SystemExit("kit.toml: could not set [kit] version; set it by hand")
    return out


def pinned_in_pixi(root: Path) -> bool:
    """True when pixi.toml still installs the kit from pypi-dependencies."""
    m = tomllib.loads((root / "pixi.toml").read_text())
    tables = [m, *m.get("feature", {}).values()]
    return any("study-kit" in t.get("pypi-dependencies", {}) for t in tables)


def norm(name: str) -> str:
    """A package name as the index compares it."""
    return re.sub(r"[-_.]+", "-", name).lower()


def migrated_pixi(text: str, pyproject: str) -> str:
    """pixi.toml's text without the kit's pin, with the kit's own dependencies that are missing (read
    from the fetched kit's pyproject.toml, with the extras the pin asked for) and its activation script."""
    m = tomllib.loads(text)
    pin = m.get("pypi-dependencies", {}).get("study-kit")
    if pin is None:
        raise SystemExit("pixi.toml pins study-kit in a feature; move it to [pypi-dependencies] first")
    project = tomllib.loads(pyproject)["project"]
    needs = list(project.get("dependencies", []))
    for extra in pin.get("extras", []) if isinstance(pin, dict) else []:
        needs += project["optional-dependencies"][extra]
    have = {norm(n) for t in ("dependencies", "pypi-dependencies") for n in m.get(t, {})}
    add = []
    for need in needs:
        name, spec = re.fullmatch(r"\s*([A-Za-z0-9._-]+)\s*(.*?)\s*", need).groups()
        if norm(name) not in have:
            add.append(f'{name} = "{spec or "*"}"\n')
    text, n = re.subn(r"(?m)^study-kit[ \t]*=.*\n?", "", text)
    if n != 1:
        raise SystemExit("pixi.toml: the study-kit pin is not one `study-kit = ...` line; remove it by hand")
    head = re.search(r"(?m)^\[pypi-dependencies\][ \t]*(#.*)?\n", text)
    if add:
        if not head:
            raise SystemExit("pixi.toml: no [pypi-dependencies] header to add the kit's dependencies under")
        text = text[:head.end()] + "".join(add) + text[head.end():]
    scripts = m.get("activation", {}).get("scripts")
    if scripts is None:
        block = f'scripts = ["{ACTIVATE}"]\n'
        at = re.search(r"(?m)^\[activation\][ \t]*(#.*)?\n", text)
        if at:
            text = text[:at.end()] + block + text[at.end():]
        else:
            sub = re.search(r"(?m)^\[activation\.", text)
            i = sub.start() if sub else len(text)
            text = text[:i] + ("" if sub else "\n") + f"[activation]\n{block}\n" + text[i:]
    elif ACTIVATE not in scripts:
        raise SystemExit(f'pixi.toml already has activation scripts; add "{ACTIVATE}" to them by hand')
    # the old update task edits the pin that is gone
    text = re.sub(r"(?m)^kit-update[ \t]*=.*studykit bump.*$", 'kit-update = "python -m studykit move"', text)
    out = tomllib.loads(text)
    if "study-kit" in out.get("pypi-dependencies", {}) or ACTIVATE not in out["activation"]["scripts"]:
        raise SystemExit("pixi.toml: the migration did not take; migrate it by hand")
    return text


def run(cmd: list[str], cwd: Path, env: dict) -> None:
    """Run cmd; a failure raises naming it."""
    r = subprocess.run(cmd, cwd=cwd, env=env)
    if r.returncode:
        raise SystemExit(f"study-kit move: `{' '.join(cmd)}` failed (exit {r.returncode}) in {cwd}")


def pixi() -> str:
    """The pixi executable."""
    found = shutil.which("pixi") or shutil.which("pixi", path=str(Path.home() / ".pixi" / "bin"))
    if not found:
        raise SystemExit("study-kit move: no pixi on PATH or in ~/.pixi/bin")
    return found


def move(ref: str, root: Path | None = None) -> int:
    """Move the repository at root (default: here) to the kit's ref; 0 when the commit passed its checks
    (merged, or left on branch study-kit-REF with the merge command printed)."""
    root = Path(root or prepush.git("rev-parse", "--show-toplevel")).resolve()
    if not (root / "kit.toml").exists() or not (root / "pixi.toml").exists():
        raise SystemExit(f"study-kit move: no kit.toml and pixi.toml in {root}")
    dirty = prepush.git("status", "--porcelain", "--", *written(root), cwd=root)
    if dirty:
        raise SystemExit(f"study-kit move: uncommitted changes in files the move writes; commit them first:\n{dirty}")
    try:
        kit = fetch.kit_path(root, ref, override=False)
    except fetch.KitError as e:
        raise SystemExit(f"study-kit move: {e}")
    if not (kit / "studykit" / "move.py").is_file():
        raise SystemExit(f"study-kit move: {ref} is older than `move` (kit.toml cannot name it)")
    base = prepush.git("rev-parse", "HEAD", cwd=root)
    on = prepush.git("symbolic-ref", "-q", "HEAD", cwd=root, check=False)
    branch = f"study-kit-{ref}"
    tmp = Path(tempfile.mkdtemp(prefix="studykit-move-"))
    work = tmp / "repo"
    env = {**prepush.clean_env(), "PYTHONPATH": str(kit), "STUDYKIT_MOVING": "1"}
    for k in ("STUDYKIT_PATH", "STUDYKIT_NO_UPDATE", "STUDYKIT_FRESH", "CI", "PIXI_PROJECT_MANIFEST", "PYTEST_PLUGINS"):
        env.pop(k, None)
    keep = False                         # the branch outlives the command only when the user is to merge it
    try:
        prepush.git("worktree", "add", "-q", "-b", branch, str(work), base, cwd=root)
        try:
            migrate = pinned_in_pixi(work)
            if migrate:
                pyproject = (kit.parent / "pyproject.toml").read_text()
                (work / "pixi.toml").write_text(migrated_pixi((work / "pixi.toml").read_text(), pyproject))
            (work / "kit.toml").write_text(set_version((work / "kit.toml").read_text(), ref))
            # shared with the checkout, so the kit is fetched once
            (work / ".studykit").symlink_to(root / ".studykit")
            if migrate:
                run([pixi(), "lock", "--manifest-path", str(work / "pixi.toml")], work, env)
            run([sys.executable, "-m", "studykit", "sync"], work, env)
            files = written(work) + (["pixi.toml", "pixi.lock"] if migrate else [])
            prepush.git("add", "--", *[f for f in files if (work / f).exists()], cwd=work)
            if not prepush.git("diff", "--cached", "--name-only", cwd=work):
                raise SystemExit(f"study-kit move: already at {ref}; nothing to commit")
            prepush.git("commit", "-q", "-m", f"study-kit {ref}", cwd=work)
            sha = prepush.git("rev-parse", "HEAD", cwd=work)
            lock_changed = "pixi.lock" in prepush.changed(base, sha, work)
            check(root, work, sha, lock_changed, env)
            if (prepush.git("rev-parse", "HEAD", cwd=root) != base
                    or prepush.git("symbolic-ref", "-q", "HEAD", cwd=root, check=False) != on):
                keep = True
                print(f"study-kit: the checkout moved on during the checks; merge with: git merge {branch}")
                return 0
            r = subprocess.run(["git", "merge", "-q", "--ff-only", branch], cwd=root, capture_output=True,
                               text=True, env=prepush.clean_env())
            if r.returncode:
                keep = True
                raise SystemExit(f"study-kit move: git refused the merge; {sha[:7]} is on branch {branch}. Commit or "
                                 f"stash the file it names, then: git merge {branch}\n{r.stderr.strip()}")
        finally:
            for link in (work / ".studykit", work / ".pixi" / "envs"):
                if link.is_symlink():
                    link.unlink()
            prepush.git("worktree", "remove", "--force", str(work), cwd=root)
            if not keep:
                prepush.git("branch", "-q", "-D", branch, cwd=root)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    if lock_changed:
        print("study-kit: pixi.lock changed: installing it in this checkout")
        install(root, root, env)
    print(f"study-kit: moved to {ref}, commit {sha[:7]}")
    return 0


def environments(root: Path) -> list[str]:
    """The pixi environments the pre-push checks run in."""
    s = prepush.settings(config.load(root))
    table = prepush.tasks(root)
    return sorted({table[t][1] for t in prepush.expand(s["checks"], table)}) if s else []


def install(manifest_root: Path, checks_root: Path, env: dict) -> None:
    """`pixi install` in manifest_root: the default environment and those the checks use."""
    for e in sorted({"default", *environments(checks_root)}):
        run([pixi(), "install", "-e", e, "--manifest-path", str(manifest_root / "pixi.toml")], manifest_root, env)


def check(root: Path, work: Path, sha: str, lock_changed: bool, env: dict) -> None:
    """Run the pre-push checks on the move's commit. The same lock: with the checkout's environments.
    A new lock: with environments installed in the temporary worktree, so a failed move leaves the
    checkout's as they were."""
    if prepush.settings(config.load(work)) is None:
        print("study-kit: kit.toml has no [prepush]: the commit is not checked")
        return
    if lock_changed:
        print("study-kit: pixi.lock changed: installing it to check the commit")
        install(work, work, env)
    else:
        if (root / "pixi.lock").read_text() != (work / "pixi.lock").read_text():
            raise SystemExit("study-kit move: this checkout's pixi.lock differs from HEAD's: commit it first")
        (work / ".pixi").mkdir(exist_ok=True)
        (work / ".pixi" / "envs").symlink_to(root / ".pixi" / "envs")
    # the new kit checks itself
    if subprocess.run([sys.executable, "-m", "studykit.prepush", "precheck"], cwd=work, env=env).returncode:
        raise SystemExit("study-kit move: the checks refused the commit (above); nothing moved")


def main(argv: list[str]) -> int:
    """`python -m studykit move [REF]`."""
    if len(argv) > 1 or (argv and argv[0].startswith("-")):
        print(__doc__)
        return 0 if argv[0] in ("-h", "--help") else 2
    if argv:
        return move(argv[0])
    from .__main__ import latest
    new = latest(max_age=0)
    if not new:
        raise SystemExit("could not reach GitHub for the newest study-kit release")
    return move(new)
