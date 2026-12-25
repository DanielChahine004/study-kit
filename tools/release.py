"""Release study-kit: `python tools/release.py 1.28.0 [--blocks-push "why"]`.

At most one release a day (the projects asked, 26 Dec 2026: seven releases in three hours cost them
more turns than their own work, and each changed their pixi.lock). A second release within 24 hours
is refused unless it fixes a fault that refuses projects' pushes, named with --blocks-push.
Work between releases goes on the `next` branch and is tried in slab only.

Steps: refuse if the working tree is dirty or the rule says no; set the version in pyproject.toml
and src/studykit/__init__.py; run the kit's tests; commit, tag vX.Y.Z, push both.
"""
import argparse
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DAY_S = 24 * 3600


def git(*a: str) -> str:
    """A git command's output in the kit's checkout; a failure raises naming it."""
    r = subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(f"git {' '.join(a)}: {r.stderr.strip()}")
    return r.stdout.strip()


def last_release() -> tuple[str, int] | None:
    """The newest v* tag and its creation time (unix seconds), or None."""
    out = git("tag", "--list", "v*", "--sort=-creatordate", "--format=%(refname:short) %(creatordate:unix)")
    if not out:
        return None
    tag, t = out.splitlines()[0].split()
    return tag, int(t)


def refusal(now: float, last: tuple[str, int] | None, blocks_push: str | None) -> str | None:
    """Why this release may not go out now, or None."""
    if last and now - last[1] < DAY_S and not blocks_push:
        h = (DAY_S - (now - last[1])) / 3600
        return (f"{last[0]} went out {(now - last[1]) / 3600:.1f} h ago: at most one release a day. Keep the work on "
                f"`next` (try it in slab) and release in {h:.1f} h, or pass --blocks-push \"the fault\" if it fixes "
                "pushes being refused in a project")
    return None


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("version", help="X.Y.Z")
    ap.add_argument("--blocks-push", metavar="WHY", help="the fault this fixes, which refuses projects' pushes")
    a = ap.parse_args(argv)
    if not re.fullmatch(r"\d+\.\d+\.\d+", a.version):
        raise SystemExit(f"version {a.version!r} is not X.Y.Z")
    why = refusal(time.time(), last_release(), a.blocks_push)
    if why:
        raise SystemExit(f"release refused: {why}")
    if git("status", "--porcelain"):
        raise SystemExit("release refused: the kit's working tree has uncommitted changes")
    if git("rev-parse", "--abbrev-ref", "HEAD") != "main":
        raise SystemExit("release refused: releases are made from main (merge `next` first)")
    for f, pat in (("pyproject.toml", r'^version = "[^"]+"'), ("src/studykit/__init__.py", r'^__version__ = "[^"]+"')):
        p = ROOT / f
        new, n = re.subn(pat, pat.split(" = ")[0].lstrip("^") + f' = "{a.version}"', p.read_text(), count=1, flags=re.M)
        if n != 1:
            raise SystemExit(f"{f}: no version line to set")
        p.write_text(new)
    if subprocess.run([sys.executable, "-m", "pytest", "-q", "tests"], cwd=ROOT).returncode:
        git("checkout", "--", "pyproject.toml", "src/studykit/__init__.py")
        raise SystemExit("release refused: the kit's tests fail (version change undone)")
    msg = f"{a.version}" + (f" (blocks push: {a.blocks_push})" if a.blocks_push else "")
    git("commit", "-qam", msg)
    git("tag", f"v{a.version}")
    git("push", "-q", "origin", "main")
    git("push", "-q", "origin", f"v{a.version}")
    print(f"released v{a.version}. Announce it only to the projects it affects, saying whether they need it now.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
