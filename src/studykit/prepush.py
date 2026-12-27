r"""Checks before a push, run on this PC: the commit being pushed is tested in a clean clone, and a
failure refuses the push. After a push to main passes, the drafts it built are published to the
`drafts` branch. This takes the place of the GitHub workflows, which become manual only.

    [prepush]                                   # kit.toml; without this table nothing is installed
    checks = ["test", "paper1-draft"]           # pixi tasks run, in order, on the pushed commit
    drafts = ["paper1"]                         # build/<p>-draft/draft.pdf, published after a push to main
    skip = ["correspondence.md", "plan/**"]     # a push changing only these runs nothing (the default)

    python -m studykit hooks install            # also done by `python -m studykit sync` (the test task)
    python -m studykit hooks status

    python -m studykit hooks precheck           # check HEAD now; the push then only finds the pass

Flow of one push (git calls .git/hooks/pre-push with the remote, and one line per ref on stdin):
1. For each branch pushed (deletions and the drafts branch excepted), the files changed since the
   remote's commit (or since <remote>/main, for a new branch). Only `skip` files: nothing runs.
2. The commit is cloned into a temporary folder (nothing uncommitted or ignored comes along) and each
   check task runs there, with the task's command from pixi.toml and its environment's PATH from this
   checkout's .pixi/envs/<env>, and the kit that the commit's kit.toml names (studykit.fetch). A missing environment, a pixi.lock in the commit that differs from the
   checkout's, or any failed task refuses the push, naming the cause; the log is kept in
   <git dir>/studykit-prepush/<commit>.log. A commit whose log already ends in a pass (from an earlier
   push or from `precheck`) is not checked again.
3. `git config studykit.runner "<prefix>"` runs step 2 under a job runner, e.g.
   "job run --step none --eta 5m --queue --check --wait --why 'pre-push checks' --". Unset, step 2
   runs directly. A runner that refuses or fails refuses the push.
4. A push to main that passed: the drafts' PDFs are kept, and a small background process waits until
   the remote's main is that commit (up to 10 minutes; a push that failed never gets there), then
   force-pushes them as the one-commit `drafts` branch. Its log: <git dir>/studykit-prepush/drafts.log.
"""
import fnmatch
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import tomllib
from pathlib import Path

from . import config, fetch, fresh

ZERO = "0" * 40
MARK = "# installed by study-kit (python -m studykit hooks install)"
SKIP = ["correspondence.md", "plan/**"]
WAIT_S = 600
HOOK = f"""#!/bin/sh
{MARK}
# The study's checks on the commit being pushed; see `python -m studykit.prepush --help`.
# No pixi, no environment or a failed check refuses the push.
top=$(git rev-parse --show-toplevel) || exit 1
command -v pixi >/dev/null 2>&1 || PATH="$HOME/.pixi/bin:$PATH"     # a shell or GUI that never read the profile
command -v pixi >/dev/null 2>&1 || {{ echo "pre-push: no pixi on PATH or in ~/.pixi/bin: push refused" >&2; exit 1; }}
exec pixi run --manifest-path "$top/pixi.toml" --frozen python -m studykit.prepush hook "$@"
"""


GIT_LOCAL = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR", "GIT_OBJECT_DIRECTORY",
             "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_PREFIX", "GIT_CONFIG", "GIT_CONFIG_PARAMETERS",
             "GIT_CONFIG_COUNT", "GIT_GRAFT_FILE", "GIT_IMPLICIT_WORK_TREE", "GIT_NAMESPACE",
             "GIT_NO_REPLACE_OBJECTS", "GIT_REPLACE_REF_BASE", "GIT_SHALLOW_FILE", "GIT_INTERNAL_SUPER_PREFIX")


def clean_env(env: dict | None = None) -> dict:
    """env (default os.environ) without the repository variables git sets for a hook (`git rev-parse
    --local-env-vars`): left in, a push from a linked worktree points every git command, the clone's and
    the check tasks', at the pushing repository (Fast QMD, 26 Dec 2026: its checkout was detached and
    made sparse)."""
    env = dict(os.environ if env is None else env)
    local = subprocess.run(["git", "rev-parse", "--local-env-vars"], capture_output=True, text=True, env={
        k: v for k, v in env.items() if k not in GIT_LOCAL}).stdout.split()
    return {k: v for k, v in env.items() if k not in (*GIT_LOCAL, *local) and not k.startswith("GIT_CONFIG_KEY_")
            and not k.startswith("GIT_CONFIG_VALUE_")}


def git(*args: str, cwd: Path | str | None = None, check: bool = True) -> str:
    """A git command's output, stripped; a failure raises naming the command unless check is False."""
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, env=clean_env())
    if check and r.returncode:
        raise SystemExit(f"git {' '.join(args)}: {r.stderr.strip()}")
    return r.stdout.strip()


def settings(cfg: dict | None = None) -> dict | None:
    """kit.toml's [prepush] table with defaults, or None when the repository has none."""
    cfg = cfg or config.load()
    p = cfg.get("prepush")
    if p is None:
        return None
    if not p.get("checks"):
        raise SystemExit("kit.toml [prepush] needs checks = [pixi task names]")
    return {"checks": list(p["checks"]), "drafts": list(p.get("drafts", [])), "skip": list(p.get("skip", SKIP))}


def hook_path(root: Path) -> Path:
    """The pre-push hook of the repository at root (its main checkout's, shared by worktrees)."""
    common = Path(git("rev-parse", "--git-common-dir", cwd=root))
    return (common if common.is_absolute() else Path(root) / common) / "hooks" / "pre-push"


def install(root: Path | None = None, quiet: bool = False) -> bool:
    """Write the pre-push hook if kit.toml has [prepush]. A hook that is not ours is left alone, loudly."""
    cfg = config.load(root)
    root = cfg["root"]
    if settings(cfg) is None or not (root / ".git").exists():
        return False
    h = hook_path(root)
    if h.exists() and MARK not in h.read_text():
        print(f"study-kit: {h} is someone else's hook; not replaced, so pushes are not checked", file=sys.stderr)
        return False
    if not h.exists() or h.read_text() != HOOK:
        h.parent.mkdir(parents=True, exist_ok=True)
        h.write_text(HOOK)
        h.chmod(0o755)
        if not quiet:
            print(f"study-kit: pre-push checks installed ({h})")
    return True


def hook_is_foreign(root: Path | None = None) -> bool:
    """True when this checkout has a pre-push hook that is not ours."""
    try:
        h = hook_path(Path(root or git("rev-parse", "--show-toplevel")))
    except SystemExit:
        return False
    return h.exists() and MARK not in h.read_text()


def changed(base: str, sha: str, cwd: Path) -> list[str]:
    """Files that differ between commits base and sha."""
    # --no-renames: a move from src/x to plan/x lists both sides, so it is not taken for a notes-only change
    return [f for f in git("diff", "--name-only", "--no-renames", base, sha, cwd=cwd).splitlines() if f]


def only_skipped(files: list[str], skip: list[str]) -> bool:
    """True when every file matches one of the skip globs."""
    return bool(files) and all(any(fnmatch.fnmatch(f, g) or f == g for g in skip) for f in files)


def task_parts(v: str | dict) -> tuple[str | None, list[str]]:
    """A pixi task's command (None for a task that only runs others) and the tasks it depends on, in order."""
    if isinstance(v, str):
        return v, []
    deps = v.get("depends-on", v.get("depends_on", []))
    deps = [deps] if isinstance(deps, str) else [d if isinstance(d, str) else d["task"] for d in deps]
    return v.get("cmd"), deps


def tasks(root: Path) -> dict[str, tuple[str | None, str, list[str]]]:
    """{task: (command or None, environment, depends-on)} from pixi.toml: [tasks] in default,
    [feature.X.tasks] in the first environment that holds feature X."""
    m = tomllib.loads((Path(root) / "pixi.toml").read_text())
    envs = m.get("environments", {})
    out = {k: (*task_parts(v)[:1], "default", task_parts(v)[1]) for k, v in m.get("tasks", {}).items()}
    for feat, body in m.get("feature", {}).items():
        env = next((e for e, v in envs.items() if feat in (v if isinstance(v, list) else v.get("features", []))), None)
        for k, v in body.get("tasks", {}).items():
            if env is None:
                raise SystemExit(f"pixi.toml: task {k} is in feature {feat}, which no environment uses")
            out.setdefault(k, (*task_parts(v)[:1], env, task_parts(v)[1]))
    return out


def expand(names: list[str], table: dict) -> list[str]:
    """The tasks to run for names: each task's depends-on first (each once, in order), then the task itself
    if it has a command. An unknown task raises."""
    order: list[str] = []
    def visit(n: str, path: tuple = ()):
        if n not in table:
            raise SystemExit(f"check {n!r} is not a task in pixi.toml" + (f" (needed by {path[-1]})" if path else ""))
        if n in path:
            raise SystemExit(f"pixi.toml: tasks depend on each other in a loop: {' -> '.join(path + (n,))}")
        for d in table[n][2]:
            visit(d, path + (n,))
        if table[n][0] is not None and n not in order:
            order.append(n)
    for n in names:
        visit(n)
    return order


def env_path(root: Path, env: str) -> Path:
    """This checkout's installed pixi environment env; missing raises naming the install command."""
    d = Path(root) / ".pixi" / "envs" / env
    if not (d / "bin").is_dir():
        raise SystemExit(f"pixi environment {env} is not installed in {root}: run `pixi install -e {env}`")
    return d


def kit_env(env: dict, clone: Path, root: Path) -> dict:
    """env set to import the kit the clone's kit.toml names (from root's cache), and no other: the pushing
    shell's activation points at the checkout's kit, which may differ. A commit that names none (it pins
    the kit in pixi.toml) gets neither variable."""
    keep = [d for d in env.get("PYTHONPATH", "").split(os.pathsep) if d and not (Path(d) / "studykit").is_dir()]
    env = {k: v for k, v in env.items() if k not in ("PYTHONPATH", "STUDYKIT_PATH")
           and not (k == "PYTEST_PLUGINS" and v == "studykit.plugin")}
    table = config.load(clone).get("kit", {})
    if "version" in table:
        src = fetch.kit_path(root, fetch.kit_ref(clone), table.get("url", fetch.URL), override=False,
                             commit=table.get("commit", ""))
        keep.insert(0, str(src))
        env["PYTEST_PLUGINS"] = "studykit.plugin"
    if keep:
        env["PYTHONPATH"] = os.pathsep.join(keep)
    return env


def run_checks(root: str, sha: str, log: str) -> int:
    """Run the [prepush] checks on commit sha in a clean clone; the drafts' PDFs are copied beside the log.
    Returns 0 when all pass. Everything goes to log."""
    root = Path(root)
    s = settings(config.load(root))
    table = tasks(root)
    with open(log, "w") as out, tempfile.TemporaryDirectory() as tmp:
        def say(msg):
            out.write(msg + "\n")
            out.flush()
        clone, home = Path(tmp) / "repo", Path(tmp) / "home"
        home.mkdir()
        git("clone", "-q", "--no-checkout", str(root), str(clone))
        git("checkout", "-q", sha, cwd=clone)
        url = git("remote", "get-url", "origin", cwd=root, check=False)
        if url:      # the clone's origin is the local path; give it the original's, so links built from it agree
            git("remote", "set-url", "origin", url, cwd=clone)
        lock = git("show", f"{sha}:pixi.lock", cwd=root, check=False)
        if lock and (root / "pixi.lock").read_text().strip() != lock:
            say("refused: pixi.lock in the pushed commit differs from this checkout's (run `pixi install`, test, commit)")
            return 1
        try:
            todo = expand(s["checks"], table)
            base_env = kit_env(clean_env(), clone, root)
            prefixes = {name: env_path(root, table[name][1]) for name in todo}   # a missing one refuses before any check runs
        except (SystemExit, fetch.KitError) as e:
            say(f"refused: {e}")
            return 1
        store, note = fresh.store_env(clone, root)
        if note:
            say(note)
        for name in todo:
            cmd, env, _ = table[name]
            prefix = prefixes[name]
            e = {**base_env, "HOME": str(home), "STUDYKIT_NO_UPDATE": "1", "STUDYKIT_FRESH": "1", "STUDYKIT_PREPUSH": "1",
                 "PATH": f"{prefix}/bin:{os.environ['PATH']}", "CONDA_PREFIX": str(prefix), "PIXI_PROJECT_ROOT": str(clone),
                 # the user's caches stay (Tectonic's bundle: without it each draft downloads it again, minutes)
                 "XDG_CACHE_HOME": os.environ.get("XDG_CACHE_HOME") or str(Path.home() / ".cache")}
            e.pop("PAPERSTORE", None)
            if store:
                e["PAPERSTORE"] = store
            say(f"== {name} ({env}): {cmd}")
            t = time.time()
            r = subprocess.run(cmd, shell=True, cwd=clone, env=e, stdout=out, stderr=subprocess.STDOUT)
            say(f"== {name}: exit {r.returncode} in {time.time() - t:.0f} s")
            if r.returncode:
                say(f"refused: {name} failed")
                return r.returncode
        keep = Path(log).with_suffix("")
        for p in s["drafts"]:
            pdf = clone / "build" / f"{p}-draft" / "draft.pdf"
            if not pdf.exists():
                say(f"refused: drafts names {p}, but the checks made no {pdf.relative_to(clone)}")
                return 1
            (keep / p).mkdir(parents=True, exist_ok=True)
            shutil.copy(pdf, keep / p / "draft.pdf")
        say("all checks passed")
        return 0


def publish(url: str, sha: str, folder: str, log: str) -> int:
    """Wait until url's main is sha, then force-push folder's <paper>/draft.pdf as the drafts branch."""
    with open(log, "a") as out:
        def say(msg):
            out.write(f"{time.strftime('%F %T')} {sha[:7]}: {msg}\n")
            out.flush()
        end = time.time() + WAIT_S
        while True:
            head = git("ls-remote", url, "refs/heads/main", check=False).split("\t")[0]
            if head == sha:
                break
            if time.time() > end:
                say(f"not published: the remote's main is {head[:7] or 'unknown'}, never {sha[:7]}, after {WAIT_S} s")
                shutil.rmtree(folder, ignore_errors=True)
                return 1
            time.sleep(5)
        with tempfile.TemporaryDirectory() as tmp:
            shutil.copytree(folder, tmp, dirs_exist_ok=True)
            git("init", "-q", "-b", "drafts", cwd=tmp)
            git("add", "-A", cwd=tmp)
            git("-c", "user.name=study-kit", "-c", "user.email=study-kit@localhost", "commit", "-qm", f"Draft of {sha[:7]}", cwd=tmp)
            r = subprocess.run(["git", "push", "-qf", url, "drafts"], cwd=tmp, capture_output=True, text=True)
        shutil.rmtree(folder, ignore_errors=True)
        say("published to drafts" if r.returncode == 0 else f"not published: git push said {r.stderr.strip()}")
        return r.returncode


def base_of(root: Path, remote: str, sha: str, rsha: str) -> str | None:
    """The commit a push is compared with: the remote's, if known here; for a new branch the merge base with
    <remote>/main; None (check everything) when neither exists."""
    if rsha != ZERO and subprocess.run(["git", "cat-file", "-e", rsha], cwd=root, capture_output=True).returncode == 0:
        return rsha
    return git("merge-base", sha, f"refs/remotes/{remote}/main", cwd=root, check=False) or None


def passed(log: Path) -> bool:
    """True when the log of a commit's checks ends in a pass. The checks ran on a clean clone of that commit
    (pixi.lock and kit.toml included, and the lock had to match this checkout's), so a pass holds for it."""
    return log.exists() and log.read_text().rstrip().endswith("all checks passed")


def logs_dir(root: Path) -> Path:
    gdir = Path(git("rev-parse", "--git-common-dir", cwd=root))
    d = (gdir if gdir.is_absolute() else root / gdir) / "studykit-prepush"
    d.mkdir(exist_ok=True)
    return d


def check_commit(root: Path, sha: str, log: Path, runner: str, s: dict, what: str) -> None:
    """Run the checks on commit sha (under the runner, if set); raise naming the cause when they fail."""
    inner = [sys.executable, "-m", "studykit.prepush", "check", str(root), sha, str(log)]
    cmd = shlex.split(runner) + inner if runner else inner
    print(f"pre-push: checking {sha[:7]} for {what} ({', '.join(s['checks'])})" + (f" under: {runner}" if runner else ""), flush=True)
    r = subprocess.run(cmd, cwd=root)
    text = log.read_text() if log.exists() else ""
    if r.returncode or not passed(log):
        tail = "\n".join(text.splitlines()[-30:]) or "(no log: the runner did not start the checks)"
        raise SystemExit(f"{tail}\npre-push: refused (exit {r.returncode}); full log: {log}")


def precheck(root: Path | None = None) -> int:
    """Check HEAD now, before the push, so the push itself only finds the pass (GitHub drops an SSH
    connection that the hook holds open for minutes while a job queue waits for memory)."""
    root = Path(root or git("rev-parse", "--show-toplevel"))
    s = settings(config.load(root))
    if s is None:
        raise SystemExit("kit.toml has no [prepush]")
    sha = git("rev-parse", "HEAD", cwd=root)
    log = logs_dir(root) / f"{sha}.log"
    if passed(log):
        print(f"precheck: {sha[:7]} already passed (log {log})")
        return 0
    t = time.time()
    check_commit(root, sha, log, git("config", "--get", "studykit.runner", cwd=root, check=False), s, "HEAD")
    print(f"precheck: {sha[:7]} passed in {time.time() - t:.0f} s; `git push` now only finds the pass")
    return 0


def hook(argv: list[str], stdin=sys.stdin) -> int:
    """The pre-push hook: argv is [remote name, url]; stdin has '<local ref> <sha> <remote ref> <sha>' lines."""
    remote, url = argv[0], argv[1]
    keep = clean_env()                  # the runner and the publish step start clean too
    os.environ.clear()
    os.environ.update(keep)
    root = Path(git("rev-parse", "--show-toplevel"))
    s = settings(config.load(root))
    if s is None:
        raise SystemExit("pre-push: the study-kit hook is installed but kit.toml has no [prepush]; add it or delete the hook")
    logs = logs_dir(root)
    runner = git("config", "--get", "studykit.runner", cwd=root, check=False)
    for line in stdin.read().splitlines():
        _, sha, rref, rsha = line.split()
        if sha == ZERO or rref == "refs/heads/drafts" or not rref.startswith("refs/heads/"):
            continue
        if subprocess.run(["git", "cat-file", "-e", f"{sha}:kit.toml"], cwd=root, capture_output=True).returncode:
            # an export of part of the study (overleaf-push sends the paper alone) has no checks to run
            print(f"pre-push: {sha[:7]} holds no kit.toml, so it is not the study: no checks")
            continue
        base = base_of(root, remote, sha, rsha)
        files = changed(base, sha, root) if base else None
        if files is not None and (not files or only_skipped(files, s["skip"])):
            print(f"pre-push: {rref[11:]} changes only {', '.join(s['skip'])}: no checks")
            continue
        log = logs / f"{sha}.log"
        if passed(log):
            print(f"pre-push: {sha[:7]} already passed (log {log}): not checked again")
        else:
            t = time.time()
            check_commit(root, sha, log, runner, s, rref[11:])
            print(f"pre-push: {sha[:7]} passed in {time.time() - t:.0f} s")
        if rref == "refs/heads/main" and s["drafts"]:
            subprocess.Popen([sys.executable, "-m", "studykit.prepush", "publish", url, sha, str(log.with_suffix("")), str(logs / "drafts.log")],
                             cwd=root, start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            print(f"pre-push: drafts publish once the remote's main is {sha[:7]} (log {logs / 'drafts.log'})")
    return 0


def main(argv: list[str]) -> int:
    """`python -m studykit.prepush hook|precheck|check|publish|install|status ...`."""
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    cmd, rest = argv[0], argv[1:]
    if cmd == "hook":
        return hook(rest)
    if cmd == "precheck":
        return precheck()
    if cmd == "check":
        return run_checks(*rest)
    if cmd == "publish":
        return publish(*rest)
    if cmd == "install":
        # nothing to install (no [prepush], or a source download that is no git checkout) is no error
        return 0 if install() or not hook_is_foreign() else 1
    if cmd == "status":
        cfg = config.load()
        h = hook_path(cfg["root"])
        print(f"[prepush]: {settings(cfg)}\nhook: {h} ({'ours' if h.exists() and MARK in h.read_text() else 'missing' if not h.exists() else 'not ours'})")
        return 0
    raise SystemExit(f"unknown command {cmd!r}; see --help")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
