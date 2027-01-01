"""python -m studykit status     this repository's kit version against the newest release
python -m studykit rules      copy the installed kit's core rules to kit.toml's [rules] copy, and its shared
                              agent rules into the marked part of [rules] agent (if set)
python -m studykit rules --groups      the writing-rule groups (one kind of check each) and their ids
python -m studykit rules --group NAME  print one group (name or unique prefix) for a reviewer
python -m studykit bump       pin pixi.toml to the newest release (then pixi install; `pixi run
                              kit-update` does all three)
python -m studykit reflow [--check] [paths]   one line per prose paragraph, as Overleaf writes them (default:
                              every paper's sections/*.tex); --check changes nothing and exits 1 if a file would change
python -m studykit register [paper] [--out DIR]   the register report, DIR/register-<paper>.md (default report/):
                              hits of R1, R4, R5, R6, the lexical tics and history wording, for a reader to judge
python -m studykit move [REF]   move to the kit's tag or commit REF (default: the newest release): one
                              commit, checked, and no pixi.lock change once kit.toml names the kit (see move.py)
python -m studykit sync       before the tests. kit.toml names the kit: write the files the kit keeps in the
                              repository (activation, .gitignore, rules copy) and say when a release is out.
                              Still pinned in pixi.toml: move the pin to a newer release. Never fails, and
                              updates nothing offline, in CI, or with STUDYKIT_NO_UPDATE=1
python -m studykit overview check|build|confirm   a project's checked one-page overview (see overview.py)
python -m studykit overview value   traced result-file values: JSON slots on stdin, one answer per line
python -m studykit purpose <paper>   print a skeleton purpose plan for a paper (never writes a file)
python -m studykit references [--fetch|--refresh]   references.bib from report/references.txt (see references.py)
python -m studykit references --entry Key...   the store's entries, ready to paste into a hand-written .bib
python -m studykit references --from-store [--replace] | --adopt   the same from the paper store, for a repository with
                              [references] source = "store"; --adopt moves its keys to the store's (see storerefs.py)
python -m studykit claims [paper] [--submission]   count the claims by the state of the passage each rests on (verified,
                              unchecked, disputed, no PDF); --submission exits 1 and names each one not verified
python -m studykit edits [paper]   report/edits-<paper>.json: the sentences others edited on Overleaf (see edits.py)
python -m studykit review build|apply [paper]   the open Overleaf feedback as items for the paperstore Review tab, and carrying out its decisions (see review.py)
python -m studykit feedback [paper]   append others' Overleaf edits to report/feedback-<paper>.jsonl; `feedback comments` reads comments from Overleaf, `feedback add` logs one by hand (see feedback.py)
python -m studykit overleaf-login [--refresh]   sign in to Overleaf once in a private browser profile and write the session cookie
                              the comment reader uses; --refresh renews it without a window (see ollogin.py)
python -m studykit xref [paper]   write the cross-reference files between a paper and its supplement (see xref.py)
python -m studykit snapshot <folder> <source> [commit] [-- path ...]   stamped copy of another repo's
                              code (see snapshot.py)"""
import argparse
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

from studykit import REPO, __version__, config, edits, feedback, move, purpose, reflow, register, rules, snapshot, xref

CACHE = Path.home() / ".cache" / "study-kit" / "latest.json"


def latest(max_age=86400):
    """The newest release tag, from GitHub at most once a day; None when it cannot be reached."""
    try:
        c = json.loads(CACHE.read_text())
        if time.time() - c["at"] < max_age:
            return c["tag"]
    except Exception:
        pass
    try:
        out = subprocess.run(["git", "ls-remote", "--tags", "--refs", REPO + ".git"], capture_output=True,
                             text=True, timeout=3).stdout
    except Exception:
        return None
    tags = sorted(re.findall(r"refs/tags/v(\d+)\.(\d+)\.(\d+)", out), key=lambda v: tuple(map(int, v)))
    if not tags:
        return None
    tag = "v" + ".".join(tags[-1])
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    CACHE.write_text(json.dumps({"tag": tag, "at": time.time()}))
    return tag


def pinned_in_kit_toml():
    """True when kit.toml names the kit (studykit.fetch), not pixi.toml."""
    return "version" in config.load().get("kit", {})


def status_line():
    new = latest()
    mine = "v" + __version__
    if newer(new):
        how = f"pixi run python -m studykit move {new}" if pinned_in_kit_toml() else "pixi run kit-update"
        return f"study-kit {mine}; {new} is out: {how}"
    return f"study-kit {mine}" + ("" if new else " (could not check for a newer one)")


def copy_rules():
    cfg = config.load()
    dest = cfg["root"] / cfg["rules"]["copy"]
    dest.parent.mkdir(parents=True, exist_ok=True)
    core = rules.core()
    if not dest.exists() or dest.read_text() != core:
        dest.write_text(core)
        print(f"wrote {dest.relative_to(cfg['root'])} from study-kit v{__version__}")
    if cfg["rules"].get("agent"):
        f = cfg["root"] / cfg["rules"]["agent"]
        old = f.read_text() if f.exists() else ""
        text, notice = rules.place(old, __version__)
        if text != old:
            f.write_text(text)
            print(f"wrote the shared rules in {cfg['rules']['agent']} from study-kit v{__version__}")
        if notice:
            print(f"NOTICE {cfg['rules']['agent']}: {notice}")


def rules_cmd(args):
    """`rules`: copy the rules; `rules --groups`: the groups and their ids; `rules --group NAME`: one group,
    then the reviewer's output format."""
    if not args:
        return copy_rules()
    if args == ["--groups"]:
        for name, ids in rules.groups().items():
            print(f"{name}: {', '.join(ids)}")
        return
    if len(args) == 2 and args[0] == "--group":
        try:
            print(rules.group(args[1]) + "\n" + rules.sections()["Reviewer output"].rstrip("\n"))
        except ValueError as e:
            sys.exit(str(e))
        return
    sys.exit("usage: python -m studykit rules [--groups | --group NAME]")


def newer(tag):
    return bool(tag) and tuple(map(int, tag[1:].split("."))) > tuple(map(int, __version__.split(".")))


def bump(new=None):
    if pinned_in_kit_toml():
        sys.exit("kit.toml names the kit here: pixi run python -m studykit move [vX.Y.Z]")
    new = new or latest(max_age=0)
    if not new:
        sys.exit("could not reach GitHub for the newest study-kit release")
    p = config.root() / "pixi.toml"
    t = p.read_text()
    t2 = re.sub(r'(study-kit\s*=\s*\{[^}]*tag\s*=\s*")[^"]*(")', rf"\g<1>{new}\2", t)
    if t2 == t and new not in t:
        sys.exit("no study-kit pin with a tag in pixi.toml")
    p.write_text(t2)
    print(f"pixi.toml pins study-kit {new}")


def sync():
    """Run before the tests (the `test` task), so a study picks up kit fixes when it is worked on.
    The rules are copied by a fresh interpreter, which loads the newly installed kit. The pre-push checks
    are installed here too (studykit.prepush), so no one has to remember them."""
    if not (os.environ.get("CI") or os.environ.get("STUDYKIT_FRESH")):
        from . import prepush
        prepush.install()
    if os.environ.get("STUDYKIT_NO_UPDATE") or os.environ.get("CI"):
        return
    pinned = pinned_in_kit_toml()
    if pinned:
        wrote = move.write_files(config.root())
        copy_rules()
        if os.environ.get("STUDYKIT_MOVING"):
            return
        for f in wrote:
            print(f"study-kit: wrote {f}; commit it")
    new = latest(max_age=0)
    if not newer(new):
        return
    if pinned:           # moving makes a commit, so it is the user's command, not the tests'
        print(status_line())
        return
    try:
        bump(new)
        root = config.root()
        subprocess.run(["pixi", "install"], cwd=root, check=True)
        subprocess.run(["pixi", "run", "python", "-m", "studykit", "rules"], cwd=root, check=True)
    except (Exception, SystemExit) as e:
        print(f"study-kit: could not move to {new} ({e}); testing against v{__version__}")
        return
    print(f"study-kit updated v{__version__} -> {new}: commit pixi.toml, pixi.lock and the rules copy")


def no_arguments(cmd: str, run):
    """`run`, for a command that takes nothing: `--help` or any argument stops it before it acts."""
    def parsed():
        argparse.ArgumentParser(prog=f"python -m studykit {cmd}", allow_abbrev=False).parse_args(sys.argv[2:])
        run()
    return parsed


def references_cmd(args: list[str]) -> None:
    """`references`, refusing a flag it does not know."""
    flags = args[:args.index("--entry") + 1] if "--entry" in args else args   # --entry takes the keys after it
    bad = sorted(set(flags) - {"--fetch", "--refresh", "--from-store", "--replace", "--adopt", "--entry"})
    if bad:
        sys.exit(f"studykit references: unknown argument {bad}; --fetch, --refresh, --from-store [--replace], --adopt or --entry Key...")
    __import__("studykit.references", fromlist=["main"]).main(args)


def snapshot_cmd(args):
    paths = args[args.index("--") + 1:] if "--" in args else []
    args = args[:args.index("--")] if "--" in args else args
    if not 2 <= len(args) <= 3:
        sys.exit("usage: python -m studykit snapshot <folder> <source> [commit] [-- path ...]")
    snapshot.take(args[0], args[1], *args[2:], paths=paths)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    if cmd in ("-h", "--help", "help"):
        print(__doc__)
        sys.exit(0)
    commands = {"status": no_arguments("status", lambda: print(status_line())), "rules": lambda: rules_cmd(sys.argv[2:]),
     "bump": no_arguments("bump", bump), "sync": no_arguments("sync", sync),
     "reflow": lambda: reflow.main(sys.argv[2:]), "snapshot": lambda: snapshot_cmd(sys.argv[2:]),
     "overview": lambda: sys.exit(__import__("studykit.overview", fromlist=["main"]).main(sys.argv[2:])),
     "purpose": lambda: purpose.main(sys.argv[2:]), "register": lambda: register.main(sys.argv[2:]),
     "xref": lambda: xref.main(sys.argv[2:]),
     "references": lambda: references_cmd(sys.argv[2:]),
     "move": lambda: sys.exit(move.main(sys.argv[2:])),
     "feedback": lambda: sys.exit(feedback.main(sys.argv[2:])),
     "review": lambda: sys.exit(__import__("studykit.review", fromlist=["main"]).main(sys.argv[2:])),
     "overleaf-login": lambda: sys.exit(__import__("studykit.ollogin", fromlist=["main"]).main(sys.argv[2:])),
     "edits": lambda: sys.exit(edits.main(sys.argv[2:])),
     "claims": lambda: sys.exit(__import__("studykit.sources", fromlist=["claims_main"]).claims_main(sys.argv[2:])),
     "hooks": lambda: sys.exit(__import__("studykit.prepush", fromlist=["main"]).main(sys.argv[2:] or ["status"]))}
    if cmd not in commands:
        sys.exit(f"studykit: unknown command {cmd!r}; one of {', '.join(sorted(commands))} (`python -m studykit --help` describes them)")
    commands[cmd]()
