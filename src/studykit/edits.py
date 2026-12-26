r"""Which sentences of a paper someone else wrote on Overleaf.

    python -m studykit edits [paper]

reads the paper's Overleaf branch as last fetched (`<remote>/main`) and writes
report/edits-<paper>.json for the paperstore viewer; `pull` writes the same file at its end.

    {"paper", "remote", "head": "<short commit read>",
     "own": [identities counted as the repository's own],
     "authors": [{"name", "own", "commits", "last"}],
     "edits": [{"by", "date", "commit", "sentence", "intact", "file", "line", "tex", "new_words"}]}

An edit is one sentence that a commit by a non-own author added or changed. Words are the
whitespace-separated tokens; the sentence holds a word the commit inserted or replaced, or
spans the gap where it deleted words. Sentences are split as sources.py splits them (paragraph,
SENTENCE_END); a paragraph of preamble, table or float code gives one sentence per line.
One entry per sentence: a later commit by a non-own author that changes the sentence replaces
the entry; a change by an own author leaves it. `intact` is true when the sentence as the
author left it still stands in the paper's current text, word for word (whitespace, LaTeX
commands, citations and the filled-in values of \fact aside); then `file`, `line` and `tex`
(the repository's marked-up sentence) say where, otherwise they are null. `new_words` are the sentence's
words that no .tex file held before the edit (studykit.wording does not count them as the paper's own).

Own authors: kit.toml `[overleaf] own = ["name or email", ...]`; unset, `git config user.name` and
`user.email`. A commit whose message has the Repository-Commit trailer (what `push` writes) is
own whoever its author is.
"""
import difflib
import json
import re
import subprocess
import sys
from pathlib import Path

from studykit import config
from studykit.overleaf import LEFT_OUT, NATBIB, PAPERS, ROOT, TRAILER, Markup, P, blob, files, git, markup_at, remote
from studykit.sources import sentence_units
from studykit.wording import words_of

FILE = "report/edits-{paper}.json"
CITES = re.compile(r"\\(?:cite[a-zA-Z]*|ref|eqref|label|autoref|cref)\*?(?:\[[^\]]*\])*\{[^}]*\}")


def key(s):
    """A sentence reduced to its words: LaTeX commands and citations dropped, whitespace and
    punctuation ignored."""
    t = re.sub(r"\\[A-Za-z]+\*?", " ", CITES.sub(" ", s))
    return tuple(re.findall(r"[^\W_]+", t)) or (s.strip(),)


def own_identities(root):
    own = config.load(root).get("overleaf", {}).get("own")
    if own is None:
        own = [v for v in (_config(root, "user.name"), _config(root, "user.email")) if v]
        if not own:
            raise SystemExit("no own authors: set `own` under [overleaf] in kit.toml or git config user.name/user.email")
    return list(own)


def _config(root, name):
    r = subprocess.run(["git", "config", name], cwd=root, capture_output=True, text=True)
    return r.stdout.strip()


class Entry:
    def __init__(self, by, date, commit, sentence, order, path):
        self.by, self.date, self.commit, self.sentence = by, date, commit, sentence
        self.order, self.path, self.key, self.superseded = order, path, key(sentence), False
        self.new_words = set()


class FileState:
    """A file's sentences, their words in order, and the entry (or None) each sentence carries."""

    def __init__(self, text, entries=None):
        self.units = sentence_units(text)
        self.words, self.sent_of = [], []
        for i, (_, s) in enumerate(self.units):
            w = s.split()
            self.words += w
            self.sent_of += [i] * len(w)
        self.keys = [key(s) for _, s in self.units]
        self.entry_of = entries or [None] * len(self.units)


def word_ops(A, B):
    """Opcodes between word lists, the common start and end set aside before the matching."""
    pre = 0
    while pre < min(len(A), len(B)) and A[pre] == B[pre]:
        pre += 1
    suf = 0
    while suf < min(len(A), len(B)) - pre and A[-1 - suf] == B[-1 - suf]:
        suf += 1
    ops = [("equal", 0, pre, 0, pre)] if pre else []
    for t, i1, i2, j1, j2 in difflib.SequenceMatcher(None, A[pre:len(A) - suf], B[pre:len(B) - suf],
                                                      autojunk=False).get_opcodes():
        ops.append((t, i1 + pre, i2 + pre, j1 + pre, j2 + pre))
    if suf:
        ops.append(("equal", len(A) - suf, len(A), len(B) - suf, len(B)))
    return ops


def compare(old, new):
    """(changed new sentences, for each new sentence the old sentences it descends from)."""
    changed, links = set(), [set() for _ in new.units]
    for tag, i1, i2, j1, j2 in word_ops(old.words, new.words):
        if tag == "equal":
            for k in range(i2 - i1):
                links[new.sent_of[j1 + k]].add(old.sent_of[i1 + k])
        elif tag in ("replace", "insert"):
            src = set(old.sent_of[i1:i2])
            for j in range(j1, j2):
                changed.add(new.sent_of[j])
                links[new.sent_of[j]] |= src
        else:   # delete: the sentence that now spans the gap, or the one whose start or end was cut
            sp = new.sent_of[j1 - 1] if j1 > 0 else None
            sn = new.sent_of[j1] if j1 < len(new.words) else None
            if sp is not None and sp == sn:
                changed.add(sp)
                continue
            first, last = old.sent_of[i1], old.sent_of[i2 - 1]
            if sp is not None and i1 > 0 and old.sent_of[i1 - 1] == first:
                changed.add(sp)
            if sn is not None and i2 < len(old.words) and old.sent_of[i2] == last:
                changed.add(sn)
    return changed, links


def tex_files(commit, paper, root):
    """{path in the project: blob} of the commit's .tex files; a tree that holds the paper under
    its folder name (the whole study was once pushed) is read from that folder."""
    found = {}
    for e in git("ls-tree", "-r", "-z", commit, root=root).decode().split("\0"):
        if e:
            meta, path = e.split("\t", 1)
            if path.endswith(".tex"):
                found[path] = meta.split()[2]
    prefix = P(paper) + "/"
    if any(p.startswith(prefix) for p in found):
        found = {p[len(prefix):]: s for p, s in found.items() if p.startswith(prefix)}
    return {p: s for p, s in found.items() if p not in LEFT_OUT}


def history(rem, root):
    ref = f"{rem}/main"
    fmt = "%H%x00%P%x00%an%x00%ae%x00%ad%x00%B%x01"
    log = git("log", "--reverse", "--topo-order", "--date=short", f"--format={fmt}", ref, root=root).decode()
    commits = []
    for chunk in log.split("\x01"):
        if chunk.strip():
            h, parents, name, email, date, body = chunk.lstrip("\n").split("\x00", 5)
            commits.append({"hash": h, "parents": parents.split(), "name": name, "email": email,
                            "date": date, "subject": body.strip().split("\n", 1)[0], "kit": re.search(rf"^{TRAILER}: [0-9a-f]{{40}}\s*$", body, re.M) is not None})
    return commits


def is_own(c, own):
    low = {o.lower() for o in own}
    return c["kit"] or c["name"].lower() in low or c["email"].lower() in low


def find_edits(paper, rem, root, own):
    """(commits, entries): the history, and every entry not replaced by a later one."""
    commits = history(rem, root)
    states, entries = {}, []     # commit -> (blobs, files); {path: FileState}
    words = {}                   # blob -> the words of its prose

    def held(sha):
        if sha not in words:
            words[sha] = words_of(blob(sha, root).decode())
        return words[sha]
    for c in commits:
        c["own"] = is_own(c, own)
        layout = tex_files(c["hash"], paper, root)
        if c["parents"]:
            pblobs, pfiles = states[c["parents"][0]]
        else:
            pblobs, pfiles = {}, {}
        others = [states[p][1] for p in c["parents"][1:]]
        before = None            # the words of every parent's .tex files, read when an entry needs them
        files = {}
        for path, sha in layout.items():
            if pblobs.get(path) == sha:
                files[path] = pfiles[path]
                continue
            old = pfiles.get(path) or FileState("")
            new = FileState(blob(sha, root).decode())
            changed, links = compare(old, new)
            of = []
            for n in range(len(new.units)):
                cands = {old.entry_of[o] for o in links[n] if old.entry_of[o]}
                found = None
                if n in changed and others:
                    found = next((f.entry_of[k] for f in (o.get(path) for o in others) if f
                                  for k in range(len(f.units)) if f.keys[k] == new.keys[n] and f.entry_of[k]), None)
                if n in changed and (found or not c["own"]):
                    e = found or Entry(c["name"], c["date"], c["hash"][:7], new.units[n][1], len(entries), path)
                    if not found:
                        if before is None:
                            before = set().union(*(held(s) for p in c["parents"] for s in states[p][0].values()))
                        here = words_of(e.sentence)
                        # a word an earlier edit of this sentence brought in is still not the paper's own
                        e.new_words = (here - before) | (here & set().union(*(x.new_words for x in cands)))
                        entries.append(e)
                    for x in cands:
                        x.superseded = True
                    of.append(e)
                else:
                    of.append(max(cands, key=lambda x: x.order) if cands else None)
            new.entry_of = of
            files[path] = new
        states[c["hash"]] = (layout, files)
    return commits, [e for e in entries if not e.superseded]


def current_sentences(paper, root):
    """{key: [(file, line, marked sentence)]} of the paper as it stands in the working tree."""
    d = root / P(paper)
    if not d.is_dir():
        raise SystemExit(f"no folder {P(paper)}/ in {root}")
    sources = d / "sources.tex"
    main = d / "main.tex"
    mk = Markup(sources.read_text() if sources.exists() else "", bool(NATBIB.search(main.read_text())) if main.exists() else False)
    found = {}
    for f in sorted(d.rglob("*.tex")):
        rel = f.relative_to(d).as_posix()
        if rel in LEFT_OUT:
            continue
        for line, s in sentence_units(f.read_text()):
            found.setdefault(key(mk.flatten(s)[0]), []).append((rel, line, s))
    return found


def sentences_of(texts, mk):
    """{key: [(file, line, marked sentence)]} of {file: text}, each sentence as the journal build prints it."""
    found = {}
    for rel, text in sorted(texts.items()):
        for line, s in sentence_units(text):
            found.setdefault(key(mk.flatten(s)[0]), []).append((rel, line, s))
    return found


def reworded(paper, rem, root, rev="HEAD"):
    """The edits by others that stand on the Overleaf branch as last fetched and that the paper at `rev`
    (what a push would send) no longer holds word for word: [(entry, nearest sentence at rev or None)].
    Reads the same history as `build` and matches with the same `key` as `intact`."""
    own = own_identities(root)
    _, entries = find_edits(paper, rem, root, own)
    tip = sentences_of({p: blob(sha, root).decode() for p, sha in tex_files(f"{rem}/main", paper, root).items()},
                       Markup("", False))
    mk = markup_at(rev, paper, root)
    head = sentences_of({p: blob(sha, root).decode() for p, (_, sha) in files(f"{rev}:{P(paper)}", root).items()
                         if p.endswith(".tex") and p not in LEFT_OUT}, mk)
    flat = [(k, h) for k, hs in head.items() for h in hs]

    def nearest(e):
        best = max(flat, key=lambda kh: difflib.SequenceMatcher(None, kh[0], e.key).ratio(), default=None)
        if best and difflib.SequenceMatcher(None, best[0], e.key).ratio() >= 0.5:
            return best[1]
        return None
    return [(e, nearest(e)) for e in entries if e.key in tip and e.key not in head]


def build(paper, rem, root):
    try:
        git("remote", "get-url", rem, root=root)
    except SystemExit:
        raise SystemExit(f"no remote {rem} in {root}: `python -m studykit.overleaf init <project-id> {paper}` adds it")
    own = own_identities(root)
    commits, entries = find_edits(paper, rem, root, own)
    now = current_sentences(paper, root)
    authors = {}
    for c in commits:
        if c["kit"]:
            continue
        a = authors.setdefault((c["email"] or c["name"]).lower(), {"commits": 0, "own": False})
        a.update(name=c["name"], last=c["date"], own=a["own"] or c["own"])
        a["commits"] += 1
    out = []
    for e in sorted(entries, key=lambda e: (e.date, e.commit, e.order)):
        there = now.get(e.key, [])
        hit = next((h for h in there if h[0] == e.path), there[0] if there else None)
        out.append({"by": e.by, "date": e.date, "commit": e.commit, "sentence": e.sentence,
                    "intact": hit is not None,
                    "file": f"{P(paper)}/{hit[0]}" if hit else None, "line": hit[1] if hit else None,
                    "tex": hit[2] if hit else None, "new_words": sorted(e.new_words)})
    return {"paper": paper, "remote": rem,
            "head": git("rev-parse", "--short=7", f"{rem}/main", root=root).decode().strip(),
            "own": own,
            "authors": [{"name": a["name"], "own": a["own"], "commits": a["commits"], "last": a["last"]}
                        for a in sorted(authors.values(), key=lambda a: (-a["commits"], a["name"]))],
            "edits": out}


def write(paper, rem=None, root=ROOT):
    """Write report/edits-<paper>.json from the Overleaf branch as last fetched; return its data."""
    data = build(paper, rem or remote(paper), root)
    dest = root / FILE.format(paper=paper)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return data


def main(args):
    paper = next((a for a in args if not a.startswith("-")), next(iter(PAPERS), "paper"))
    data = write(paper)
    n = len(data["edits"])
    print(f"{paper}: {n} sentence(s) edited by others on {data['remote']}, "
          f"{sum(e['intact'] for e in data['edits'])} intact; wrote {FILE.format(paper=paper)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
