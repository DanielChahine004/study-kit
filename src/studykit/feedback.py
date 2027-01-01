r"""A permanent log of others' feedback on a paper's Overleaf project.

    python -m studykit feedback [paper]
    python -m studykit feedback comments [paper]    # comments, read from Overleaf (olcomments.py)
    python -m studykit feedback add <paper> --source comment|suggestion --by NAME --on "anchor text"
                                    --text "the comment or suggested text" [--date YYYY-MM-DD]

report/feedback-<paper>.jsonl, append-only, one JSON object per line:

    {"paper", "source", "date", "by", "commit", "file", "before", "after", "kind", "note"}

`source` "overleaf-edit": a commit made on Overleaf (no Repository-Commit trailer, and either an author
who is not own or a message starting "Update on Overleaf") changed a sentence of a .tex file; `before` is
the old sentences it descends from (joined by a space, "" for a new sentence), `after` the new sentence;
a whole old sentence deleted with no descendant has `after` "". Compared with the commit's first parent.
`kind` and `note` stay blank for later classification and are never rewritten. An entry already in the
file (same commit, file, before, after) is not added again. `pull` writes the file; `add` logs a comment
or tracked suggestion by hand (`commit` and `file` "").
"""
import argparse
import datetime
import json
import sys

from studykit import edits
from studykit.overleaf import PAPERS, ROOT, blob, git, remote

FILE = "report/feedback-{paper}.jsonl"
FIELDS = ["paper", "source", "date", "by", "commit", "file", "before", "after", "kind", "note"]
SOURCES = ("comment", "suggestion")


def logged(c, own):
    """True for a commit made on Overleaf: not a kit push, and either not own or the editor's own commit."""
    return not c["kit"] and (not edits.is_own(c, own) or c["subject"].startswith("Update on Overleaf"))


def commit_entries(paper, c, root):
    old_files = edits.tex_files(c["parents"][0], paper, root) if c["parents"] else {}
    new_files = edits.tex_files(c["hash"], paper, root)
    out = []
    for path in sorted(set(old_files) | set(new_files)):
        if old_files.get(path) == new_files.get(path):
            continue
        old = edits.FileState(blob(old_files[path], root).decode() if path in old_files else "")
        new = edits.FileState(blob(new_files[path], root).decode() if path in new_files else "")
        changed, links = edits.compare(old, new)
        used = set().union(*links) if links else set()
        for n in sorted(changed):
            out.append(make(paper, "overleaf-edit", c["date"], c["name"], c["hash"][:7], path,
                            " ".join(old.units[o][1] for o in sorted(links[n])), new.units[n][1]))
        for o in range(len(old.units)):
            if o not in used:
                out.append(make(paper, "overleaf-edit", c["date"], c["name"], c["hash"][:7], path,
                                old.units[o][1], ""))
    return out


def make(paper, source, date, by, commit, file, before, after):
    return dict(zip(FIELDS, [paper, source, date, by, commit, file, before, after, "", ""]))


def identity(e):
    return (e["commit"], e["file"], e["before"], e["after"])


def read(dest):
    """The log's entries; a line that is not a complete entry raises."""
    if not dest.exists():
        return []
    found = []
    for n, line in enumerate(dest.read_text(encoding="utf-8").splitlines(), 1):
        try:
            e = json.loads(line)
        except json.JSONDecodeError as x:
            raise SystemExit(f"{dest} line {n}: not JSON ({x})")
        if not isinstance(e, dict) or set(e) != set(FIELDS):
            raise SystemExit(f"{dest} line {n}: not an entry with exactly the fields {FIELDS}")
        found.append(e)
    return found


def append(dest, entries):
    """Add the entries not already in the file; return how many were added."""
    have = {identity(e) for e in read(dest)}
    new = []
    for e in entries:
        if identity(e) not in have:
            have.add(identity(e))
            new.append(e)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open("a", encoding="utf-8") as f:
        for e in new:
            f.write(json.dumps(e, ensure_ascii=False) + "\n")
    return len(new)


def write(paper, rem=None, root=ROOT):
    """Append the new Overleaf edits to report/feedback-<paper>.jsonl, and with `[overleaf] comments = true`
    in kit.toml the project's comments too (studykit.olcomments); return how many."""
    rem = rem or remote(paper)
    try:
        git("rev-parse", "--verify", "-q", f"{rem}/main^{{commit}}", root=root)
    except SystemExit:
        raise SystemExit(f"no branch {rem}/main in {root}: fetch the Overleaf remote first")
    own = edits.own_identities(root)
    entries = [e for c in edits.history(rem, root) if logged(c, own) for e in commit_entries(paper, c, root)]
    n = append(root / FILE.format(paper=paper), entries)
    from studykit import config
    ol = config.load(root).get("overleaf", {})
    if ol.get("comments") or ol.get("pending"):
        from studykit import olcomments
        if ol.get("comments"):
            n += olcomments.write(paper, root)
        if ol.get("pending"):
            olcomments.write_pending(paper, rem, root)
    return n


def add(args, root=ROOT):
    ap = argparse.ArgumentParser(prog="python -m studykit feedback add")
    ap.add_argument("paper")
    for f in ("source", "by", "on", "text"):
        ap.add_argument(f"--{f}", required=True)
    ap.add_argument("--date", default=datetime.date.today().isoformat())
    a = ap.parse_args(args)
    if a.source not in SOURCES:
        raise SystemExit(f"unknown source {a.source!r}: use one of {', '.join(SOURCES)}")
    for f in ("by", "on", "text", "date"):
        if not getattr(a, f).strip():
            raise SystemExit(f"--{f} is empty")
    n = append(root / FILE.format(paper=a.paper), [make(a.paper, a.source, a.date, a.by, "", "", a.on, a.text)])
    print(f"{a.paper}: {n} entry added to {FILE.format(paper=a.paper)}")
    return 0


def main(args):
    if args and args[0] == "add":
        return add(args[1:])
    if args and args[0] == "comments":
        from studykit import olcomments
        return olcomments.main(args[1:])
    ap = argparse.ArgumentParser(prog="python -m studykit feedback", allow_abbrev=False,
                                 epilog="also: `feedback add` and `feedback comments`, each with its own --help")
    ap.add_argument("paper", nargs="?")
    paper = ap.parse_args(args).paper or next(iter(PAPERS), "paper")
    n = write(paper)
    print(f"{paper}: {n} entr{'y' if n == 1 else 'ies'} added to {FILE.format(paper=paper)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
