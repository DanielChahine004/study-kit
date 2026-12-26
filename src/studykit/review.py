r"""Review queue: the open Overleaf feedback on a paper, one item at a time, decided on a phone page.

    python -m studykit review build [paper] [--pdf PATH] [--out DIR]
    python -m studykit review apply [paper] [--dry-run] [--changes-others]

Flow:
1. `build` reads the live project (open comments and pending tracked changes, with the Overleaf cookie of
   studykit.olcomments), the drafts in report/review-<paper>.json and the built PDF (default
   build/<paper>-draft/draft.pdf, the draft the paperstore viewer shows, which must be newer than every
   .tex file of the paper). It writes DIR (default
   build/review-<paper>/): index.html, items.json and one picture per page that holds an item; the same
   items go to report/review-items-<paper>.json, which the paperstore viewer's Review tab reads (each
   item's "quote" holds the PDF's words at its boxes, so a viewer of another build of the PDF can check
   them before marking). The Review tab writes the taps to report/review-decisions-<paper>.json itself.
   Items: one per sentence holding pending tracked changes (id "s-<first change id>") and one per open
   comment thread (id "c-<thread id>"), each placed on its PDF page with the sentence's boxes.
2. DIR is published as a page with a database (collection `decisions`, one document per item id:
   {"action": "approve" | "decline" | "comment", "note": text}). The page shows the whole page fitted to
   the screen, the change and three buttons.
3. The decisions are copied from that database to report/review-decisions-<paper>.json ({id: {...}}).
4. `apply` carries out each decision not yet marked done. It takes the drafts from
   report/review-items-<paper>.json (what the decisions were made on). It pulls, reads the project, makes
   the local replacements and commits them, accepts tracked changes, pushes (`--changes-others` passes that
   flag to the push; without it the push stops on a sentence others wrote), posts replies, resolves.
   - tracked change, approve: accepted. edit with `after`: accepted, and our sentence becomes `after`.
     decline: Overleaf has no address that rejects one, so the old wording goes back into our copy.
   - comment, approve: the draft is carried out. kind "fix": `old` is replaced by `new` in our copy (with
     "applied" set, nothing is replaced, and `new` must be there); kind "reply": nothing changes in the
     copy. Then `reply`, if any, is posted and the thread resolved unless the draft says "resolve": false.
     edit: the same, with the decision's `after` for `new` and its `reply` for the draft's. A decision
     "reply": "" resolves without a reply. kind "structural": left to do by hand, unless the item says
     "done_locally": then reply and resolve.
   - decline: nothing changes. comment, or no decision: left. An item with "local": true has no thread.
   A decision is marked done once its Overleaf steps succeed, so a rerun continues after a failure.
   `--dry-run` prints the plan from the items file and our copy: no network, no file changes.

Drafts (report/review-<paper>.json), written by the author or an agent before `build`:
    {"c-<thread id>": {"kind": "fix", "old": "...", "new": "...", "reply": "...", "resolve": true},
     "c-<thread id>": {"kind": "structural", "plan": ["step", ...]},
     "c-<thread id>": {"kind": "reply", "reply": "...", "resolve": false}}
A comment without a draft is shown with its text only; approving it does nothing but log.

Overleaf addresses (internal, as its editor used them on 17 Dec 2026; a changed address stops with an error):
    GET  /project/<id>                                  the page; its ol-csrfToken meta tag
    POST /project/<id>/doc/<doc>/changes/accept         {"change_ids": [...]}
    POST /project/<id>/thread/<thread>/messages         {"content": text}
    POST /project/<id>/doc/<doc>/thread/<thread>/resolve

Needs pymupdf (study-kit's `review` extra).
"""
import datetime
import difflib
import json
import re
import shutil
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal, get_args

from studykit import edits, olcomments, overleaf
from studykit.config import paper_dir
from studykit.overleaf import PAPERS, ROOT, blob, git, remote

DRAFTS = "report/review-{paper}.json"
DECISIONS = "report/review-decisions-{paper}.json"
ITEMS = "report/review-items-{paper}.json"      # written by build, read by the paperstore viewer's Review tab
LOG = "report/review-log-{paper}.jsonl"
PAGE = Path(__file__).with_name("review_page.html")
CONTEXT = 10        # words kept on each side of a change in the change box


# ---------------------------------------------------------------- reading the project

def sentence_span(text, p):
    """(start, end) of the sentence of text holding offset p (olcomments.sentence_at's rule)."""
    p = max(0, min(p, len(text)))
    a = text.rfind("\n", 0, p) + 1
    b = text.find("\n", p)
    b = len(text) if b < 0 else b
    cuts = [a] + [m.end() for m in olcomments.SENTENCE_END.finditer(text, a, b)] + [b + 1]
    for lo, hi in zip(cuts, cuts[1:]):
        if lo <= p < hi:
            hi = min(hi, b)
            while lo < hi and text[lo].isspace():
                lo += 1
            while hi > lo and text[hi - 1].isspace():
                hi -= 1
            return lo, hi
    return a, b


def read_project(paper, root=ROOT, get=None):
    """(pid, threads, ranges, users, docs {doc id: text}, files {doc id: path}) of the live project.
    A document with comments or changes that matches no .tex file of the remote's tip raises: pull first."""
    h = None if get else olcomments.cookie()
    get = get or (lambda p, raw=False: olcomments.fetch(p, h, raw=raw))
    pid = olcomments.project_id(paper, root)
    threads, ranges = get(f"/project/{pid}/threads"), get(f"/project/{pid}/ranges")
    users = get(f"/project/{pid}/changes/users")
    if not isinstance(threads, dict) or not isinstance(ranges, list) or not isinstance(users, list):
        raise SystemExit("Overleaf: threads, ranges or changes/users has an unexpected shape (the addresses may have changed)")
    ids = [d["id"] for d in ranges if (d.get("ranges") or {}).get("changes") or (d.get("ranges") or {}).get("comments")]
    docs = {i: get(f"/Project/{pid}/doc/{i}/download", raw=True) for i in ids}
    tip = {f: blob(b, root).decode() for f, b in edits.tex_files(f"{remote(paper)}/main", paper, root).items()} if ids else {}
    by_text = {t.rstrip("\n"): f for f, t in tip.items()}
    files = {}
    for i, t in docs.items():
        if t.rstrip("\n") not in by_text:
            raise SystemExit(f"Overleaf document {i} matches no .tex file of the remote's tip: pull first, then rerun")
        files[i] = by_text[t.rstrip("\n")]
    return pid, threads, ranges, users, docs, files


def _trim(segs):
    """segs: [(kind, text)] with kind '' | 'ins' | 'del'; plain text far from any change becomes '…'.
    Returns [[kind, text]] for the page to draw (text is never markup)."""
    out = []
    for n, (k, t) in enumerate(segs):
        if not t:
            continue
        if not k:
            w = t.split(" ")
            first, last = n == 0, n == len(segs) - 1
            if len(w) > 2 * CONTEXT + 1:
                if first and not last:
                    t = "… " + " ".join(w[-CONTEXT:])
                elif last and not first:
                    t = " ".join(w[:CONTEXT]) + " …"
                elif not first:
                    t = " ".join(w[:CONTEXT]) + " … " + " ".join(w[-CONTEXT:])
        out.append([k, t])
    return out


def word_diff(old, new, trim=True):
    """The change from old to new as trimmed segments (see _trim)."""
    a, b = re.split(r"(\s+)", old), re.split(r"(\s+)", new)
    segs = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op == "equal":
            segs.append(("", "".join(a[i1:i2])))
        else:
            if i2 > i1:
                segs.append(("del", "".join(a[i1:i2])))
            if j2 > j1:
                segs.append(("ins", "".join(b[j1:j2])))
    return _trim(segs) if trim else [[k, t] for k, t in segs if t]


def _after_line(text, p, n=600):
    """The n characters after the end of the line holding offset p (the text that follows a commented-out line)."""
    e = text.find("\n", p)
    return "" if e < 0 else text[e + 1:e + 1 + n]


def section_of(text, p):
    """The title of the last \\section or \\subsection before offset p, '' if none."""
    t = ""
    for m in re.finditer(r"\\(?:sub)*section\*?\{([^}]*)\}", text[:p]):
        t = m.group(1)
    return t


def suggestion_items(ranges, users, docs, files):
    """One item per sentence holding pending tracked changes."""
    who = {u.get("id"): olcomments._name(u) for u in users if isinstance(u, dict)}
    items = []
    for d in ranges:
        changes = (d.get("ranges") or {}).get("changes", [])
        if not changes:
            continue
        text = docs[d["id"]]
        groups = {}
        for ch in changes:
            op = ch["op"]
            if "i" not in op and "d" not in op:
                raise SystemExit(f"Overleaf: a tracked change with neither insert nor delete: {op}")
            groups.setdefault(sentence_span(text, op["p"]), []).append(ch)
        for (lo, hi), chs in sorted(groups.items()):
            chs.sort(key=lambda c: (c["op"]["p"], "i" in c["op"]))
            # widen the span to hold every insertion whole
            hi = max([hi] + [c["op"]["p"] + len(c["op"].get("i", "")) for c in chs])
            after, before, segs, at = text[lo:hi], [], [], lo
            for c in chs:
                op = c["op"]
                p = op["p"]
                if p > at:
                    before.append(text[at:p]); segs.append(("", text[at:p])); at = p
                if "i" in op:
                    segs.append(("ins", op["i"])); at = p + len(op["i"])
                else:
                    before.append(op["d"]); segs.append(("del", op["d"]))
            before.append(text[at:hi]); segs.append(("", text[at:hi]))
            meta = [c.get("metadata", {}) for c in chs]
            ins = [c["op"]["i"] for c in chs if "i" in c["op"]]
            dels = [c["op"]["d"] for c in chs if "d" in c["op"]]
            name = who.get(meta[0].get("user_id"), "")
            if after.lstrip().startswith("%") and not "".join(before).lstrip().startswith("%"):
                title = "Comments out this text (it leaves the PDF)"
            elif len(chs) == 1:
                title = f"Inserts “{ins[0].strip()}”" if ins else f"Deletes “{dels[0].strip()}”"
            else:
                title = f"{len(chs)} changes in one sentence"
            items.append({"id": f"s-{chs[0]['id']}", "kind": "suggestion", "doc": d["id"], "file": files[d["id"]],
                          "change_ids": [c["id"] for c in chs], "by": name,
                          "date": max(olcomments._date(m.get("ts")) for m in meta),
                          "title": title, "section": section_of(text, lo),
                          "after": after, "before": "".join(before), "change": _trim(segs),
                          "full": [[k, t] for k, t in segs if t],
                          "locate": after, "near_text": _after_line(text, hi)})
    return items


def comment_items(threads, ranges, docs, files):
    """One item per open comment thread whose anchor is still in a document."""
    items = []
    for d in ranges:
        text = docs.get(d["id"])
        for c in (d.get("ranges") or {}).get("comments", []):
            t = threads.get(c["op"].get("t"))
            if not t or t.get("resolved") or not t.get("messages"):
                continue
            p, anchor = c["op"]["p"], c["op"]["c"]
            lo, hi = sentence_span(text, p)
            first = t["messages"][0]
            items.append({"id": f"c-{c['op']['t']}", "kind": "comment", "doc": d["id"], "thread": c["op"]["t"],
                          "file": files[d["id"]], "by": olcomments._name(first.get("user")),
                          "date": olcomments._date(first.get("timestamp")),
                          "title": first.get("content", "").strip(),
                          "messages": [{"by": olcomments._name(m.get("user")), "text": m.get("content", "")} for m in t["messages"]],
                          "section": section_of(text, p), "anchor": anchor,
                          "locate": anchor if len(anchor.split()) >= 4 else text[lo:max(hi, p + len(anchor))],
                          "near_text": _after_line(text, max(hi, p + len(anchor)))})
    return items


# words for our own writing rules, checks and tools, which a reviewer on Overleaf never sees
INSIDE_TALK = re.compile(r"\b(?:(?:our|the) (?:style|writing) (?:rules?|guide)|style rules?|writing rules?|study-?kit|"
                         r"paper ?store|linter|lint|the (?:kit|checks?)|correspondence\.md|claude|agent)\b", re.I)


def with_drafts(items, drafts):
    """Each comment item gains its draft (a fix also its change); drafts naming no open item raise."""
    ids = {it["id"] for it in items}
    stray = [k for k in drafts if k not in ids]
    if stray:
        raise SystemExit(f"drafts name items that are not open on Overleaf (resolved or deleted?): {stray}")
    for it in items:
        d = drafts.get(it["id"])
        if not d:
            continue
        if it["kind"] != "comment":
            raise SystemExit(f"{it['id']}: drafts are for comments only")
        if d.get("kind") not in ("fix", "structural", "reply"):
            raise SystemExit(f"{it['id']}: draft kind must be fix, structural or reply, not {d.get('kind')!r}")
        inside = INSIDE_TALK.search(d.get("reply", ""))
        if inside:      # the reviewer sees only Overleaf: a reply answers the point, never our own process
            raise SystemExit(f"{it['id']}: the reply mentions our own process ({inside.group(0)!r}); answer the point only")
        if d["kind"] == "fix":
            if not d.get("old") or "new" not in d:
                raise SystemExit(f"{it['id']}: a fix needs old and new")
            d = dict(d, change=word_diff(d["old"], d["new"]), full=word_diff(d["old"], d["new"], trim=False))
        it["draft"] = d
    return items


# ---------------------------------------------------------------- placing items in the PDF

def plain_words(tex):
    """The words a reader sees for a piece of LaTeX, lower case, punctuation stripped (for matching)."""
    s = re.sub(r"(?<!\\)%[^\n]*", " ", tex)
    s = re.sub(r"\\(?:cite[pt]?|citep|citet|ref|eqref|label|studyfig|includegraphics)\*?(?:\[[^\]]*\])*\{[^}]*\}", " ", s)
    s = re.sub(r"\$[^$]*\$", " ", s)
    s = re.sub(r"\\begin\{[^}]*\}(?:\[[^\]]*\])?|\\end\{[^}]*\}", " ", s)
    s = re.sub(r"\\[a-zA-Z]+\*?(?:\[[^\]]*\])?", " ", s)
    s = s.replace("~", " ").replace("--", "")
    return [w for w in (re.sub(r"[^\w]", "", x).lower() for x in s.split()) if w]


def pdf_words(doc):
    """[(page index, rect, word)] of every word of the PDF, words normalised as plain_words; a word the PDF
    hyphenates across a line end is joined."""
    out = []
    for i, page in enumerate(doc):
        for x0, y0, x1, y1, w, *_ in page.get_text("words", sort=True):
            n = re.sub(r"[^\w]", "", w).lower()
            if out and out[-1][3] and out[-1][0] == i:
                pi, pr, pw, _ = out[-1]
                out[-1] = (pi, pr, pw + n, False)
                out.append((i, (x0, y0, x1, y1), "", False))     # the tail keeps its box for highlighting
                continue
            if n:
                out.append((i, (x0, y0, x1, y1), n, w.endswith("-") and len(w) > 1))
    return [(i, r, w) for i, r, w, _ in out]


def locate(words, target, n=3):
    """(page index, [boxes], [words]) of the run of PDF words matching target words, by voting on n-gram offsets;
    None if fewer than two n-grams agree."""
    idx = {}
    seq = [w for _, _, w in words]
    for k in range(len(seq) - n + 1):
        if all(seq[k:k + n]):
            idx.setdefault(tuple(seq[k:k + n]), []).append(k)
    votes = {}
    for j in range(len(target) - n + 1):
        for k in idx.get(tuple(target[j:j + n]), []):
            votes[k - j] = votes.get(k - j, 0) + 1
    if not votes:
        return None
    off, v = max(votes.items(), key=lambda kv: kv[1])
    if v < 2 and len(target) > n:
        return None
    # every matched n-gram near the best alignment (citations shift the alignment along a sentence)
    slack = len(target) + 40
    hit = set()
    for j in range(len(target) - n + 1):
        for k in idx.get(tuple(target[j:j + n]), []):
            if abs((k - j) - off) <= slack:
                hit.update(range(k, k + n))
    lo, hi = min(hit), max(hit)
    page = words[lo][0]
    return page, [words[k][1] for k in range(lo, hi + 1) if words[k][0] == page], [words[k][2] for k in range(lo, hi + 1) if words[k][0] == page]


def merge_lines(boxes):
    """Word boxes joined into one box per line."""
    lines = []
    for x0, y0, x1, y1 in sorted(boxes, key=lambda b: (round(b[1]), b[0])):
        if lines and abs(lines[-1][1] - y0) < 2 and x0 - lines[-1][2] < 20:
            l = lines[-1]
            lines[-1] = [l[0], min(l[1], y0), max(l[2], x1), max(l[3], y1)]
        else:
            lines.append([x0, y0, x1, y1])
    return lines


def place(items, pdf, out):
    """Each item gains page (1-based) and boxes (fractions of the page); pages holding items are rendered
    into out as page-<n>.jpg. Returns the ids that could not be placed (shown without a page)."""
    import pymupdf
    doc = pymupdf.open(pdf)
    words = pdf_words(doc)
    lost, pages = [], set()
    for it in items:
        hit, it["near"] = locate(words, plain_words(it["locate"])), False
        if not hit:      # not in the PDF (commented out, or no words): the page of the text that follows
            after = locate(words, plain_words(it.pop("near_text", "")))
            if after:      # mark the top of the first line that follows: the text sits just before it
                first = min(merge_lines(after[1]), key=lambda b: (b[1], b[0]))
                hit, it["near"] = (after[0], [(first[0], first[1] - 3, first[2], first[1] - 1)], after[2]), True
        if not hit:
            lost.append(it["id"])
            it["page"], it["boxes"], it["quote"] = None, [], ""
            continue
        page, boxes, said = hit
        r = doc[page].rect
        it["page"] = page + 1
        it["quote"] = " ".join(said)      # the PDF's words at the boxes: a viewer of another build checks them before marking
        it["boxes"] = [[round((x0 - 1) / r.width, 4), round((y0 - 1) / r.height, 4),
                        round((x1 + 1) / r.width, 4), round((y1 + 1) / r.height, 4)] for x0, y0, x1, y1 in merge_lines(boxes)]
        pages.add(page)
    for p in pages:
        doc[p].get_pixmap(dpi=150).pil_save(out / f"page-{p + 1}.jpg", quality=70)
    return lost


# ---------------------------------------------------------------- build

def build(paper, pdf=None, out=None, root=ROOT, get=None):
    root = Path(root)
    # the draft is the PDF the paperstore viewer shows (published to the drafts branch), so items are placed on it
    pdf = Path(pdf or root / "build" / f"{paper}-draft" / "draft.pdf")
    if not pdf.exists():
        raise SystemExit(f"{pdf}: no PDF; build the draft first (pixi run {paper}-draft), or name a PDF with --pdf")
    newest = max(f.stat().st_mtime for f in (root / paper_dir(paper)).rglob("*.tex"))
    if pdf.stat().st_mtime < newest:
        raise SystemExit(f"{pdf} is older than the paper's .tex files; rebuild it first")
    out = Path(out or root / "build" / f"review-{paper}")
    pid, threads, ranges, users, docs, files = read_project(paper, root, get)
    df = root / DRAFTS.format(paper=paper)
    drafts = json.loads(df.read_text()) if df.exists() else {}
    items = with_drafts(comment_items(threads, ranges, docs, files) + suggestion_items(ranges, users, docs, files), drafts)
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    lost = place(items, pdf, out)
    items.sort(key=lambda it: (it["page"] or 10 ** 6, it["boxes"][0][1] if it["boxes"] else 0))
    for it in items:
        for k in ("locate", "after", "before", "near_text"):
            it.pop(k, None)
    payload = json.dumps({"paper": paper, "built": datetime.date.today().isoformat(), "items": items}, ensure_ascii=False, indent=1)
    (out / "items.json").write_text(payload, encoding="utf-8")
    # the paperstore viewer's Review tab reads the items from the study repo; it writes the user's taps to DECISIONS
    (root / ITEMS.format(paper=paper)).write_text(payload + "\n", encoding="utf-8")
    shutil.copy(PAGE, out / "index.html")
    n_s = sum(it["kind"] == "suggestion" for it in items)
    print(f"{paper}: {len(items)} items ({n_s} sentences with suggestions, {len(items) - n_s} comments, "
          f"{sum('draft' in it for it in items)} drafted) in {out}")
    if lost:
        print(f"  not placed in the PDF (shown without a page): {lost}")
    return items


# ---------------------------------------------------------------- apply

def csrf(pid, head, opener=urllib.request.urlopen):
    page = olcomments.fetch(f"/project/{pid}", head, opener, raw=True)
    m = re.search(r'name="ol-csrfToken" content="([^"]+)"', page)
    if not m:
        raise SystemExit("Overleaf: no ol-csrfToken on the project page (the page may have changed)")
    return m.group(1)


def post(path, body, head, token, opener=urllib.request.urlopen):
    req = urllib.request.Request(olcomments.SITE + path, data=json.dumps(body).encode(), method="POST",
                                 headers={"Cookie": head, "Content-Type": "application/json", "Accept": "application/json",
                                          "X-Csrf-Token": token, "User-Agent": "study-kit"})
    try:
        with opener(req, timeout=30) as r:
            if r.status not in (200, 201, 204):
                raise SystemExit(f"Overleaf POST {path}: HTTP {r.status}")
    except urllib.error.HTTPError as e:
        raise SystemExit(f"Overleaf POST {path}: HTTP {e.code}")


def replace_once(path, old, new):
    t = path.read_text(encoding="utf-8")
    n = t.count(old)
    if n != 1:
        raise SystemExit(f"{path}: the text to replace occurs {n} times, not once: {old[:80]!r}")
    path.write_text(t.replace(old, new), encoding="utf-8")


Step = Literal["accept", "replace", "reply", "resolve", "local only", "left", "mismatch"]
CLAIM = re.compile(r"[ \t]*(?:\n[ \t]*)?\\claim\*?\{[^{}]*\}")


@dataclass
class Planned:
    """What `apply` does for one item; the dry run prints it and the real run executes it."""
    id: str
    kind: str
    action: str
    steps: list[Step] = field(default_factory=list)
    why: str = ""                                   # the reason of "left" or "mismatch"
    edit: tuple[str, str, str] | None = None        # (file, old, new) of "replace"
    reply: str | None = None                        # the text of "reply"
    item: dict | None = None
    done: bool = False                              # mark the decision done once carried out

    def line(self):
        said = {"reply": f'reply "{(self.reply or "")[:60]}"'.replace("\n", " "),
                "left": f"left: {self.why}", "mismatch": f"mismatch: {self.why}"}
        steps = " + ".join(said.get(s, s) for s in self.steps) or "text only, goes with the push"
        return f"{self.id}  {self.kind}  {self.action}  {steps}"


def holds(text, part):
    """Whether text holds part, claim marks ignored in both."""
    return CLAIM.sub("", part) in CLAIM.sub("", text)


def sides(it):
    """(after, before) of a suggestion item: its own fields (live), else rebuilt from `full` (the items file)."""
    if "after" in it:
        return it["after"], it["before"]
    return ("".join(t for k, t in it["full"] if k != "del"), "".join(t for k, t in it["full"] if k != "ins"))


def plan_text(p, texts, old, new):
    """Plan the local replacement of old by new in the item's file (texts is updated as the run will)."""
    f = p.item["file"]
    t = texts(f)
    if new and holds(t, new) and (old not in t or old in new):
        return True
    if t.count(old) != 1:
        p.steps, p.why = ["mismatch"], (f"{f}: the text to replace occurs {t.count(old)} times, not once, and the "
                                        f"new text is not there: {old[:60]!r}")
        return False
    p.edit = (f, old, new)
    p.steps.append("replace")
    texts(f, t.replace(old, new))
    return True


def plan_thread(p, reply, resolve):
    said = [m["text"].strip() for m in p.item.get("messages", [])]
    if reply and reply.strip() not in said:         # not posted again after a run that stopped before resolving
        p.reply = reply
        p.steps.append("reply")
    if resolve:
        p.steps.append("resolve")
    p.done = True


def plan_item(iid, it, d, texts, is_open):
    """The Planned of one item: it (the item, None if unknown), d (its decision, {} if undecided)."""
    act = d.get("action")
    p = Planned(iid, it["kind"] if it else "?", act or "undecided", item=it)

    def stop(step, why=""):
        p.steps, p.why = [step], why
        return p

    if d.get("done"):
        return stop("left", f"done {d['done']}")
    if act not in (None, "approve", "decline", "comment", "edit"):
        raise SystemExit(f"{iid}: action must be approve, decline, edit or comment, not {act!r}")
    if it and it.get("local"):
        draft = it.get("draft") or {}
        if act in ("approve", "edit") and draft.get("kind") == "fix" and not draft.get("applied"):
            return stop("left", "local item whose fix is not marked applied: make the change by hand")
        return stop("local only")
    if act is None:
        return stop("left", "undecided")
    if act == "comment":
        return stop("left", f"note from the author: {d.get('note', '')}")
    if it is None:
        return stop("left", "not in the items file; nothing done")
    if not is_open:
        if it["kind"] == "suggestion" and act == "edit" and d.get("after") and holds(texts(it["file"]), d["after"]):
            p.done = True       # accepted by a run that stopped before the push: the push is what is left
            return p
        return stop("left", "no longer open on Overleaf (settled there?); nothing done")
    if "of" in d:
        if act != "edit" or d["of"] != "reply" or "text" not in d:
            raise SystemExit(f"{iid}: unknown decision form: {d}")
        d = dict(d, reply=d["text"])
    after = d.get("after") if act == "edit" else None

    if it["kind"] == "suggestion":
        now, before = sides(it)
        if act == "decline":
            if not plan_text(p, texts, now, before):
                return p
        else:
            if after is not None and not plan_text(p, texts, now, after):
                return p
            p.steps.insert(0, "accept")
        p.done = True
        return p

    if act == "decline":
        p.done = True
        return stop("left", "declined: nothing changes")
    dr = it.get("draft") or {}
    kind = dr.get("kind")
    reply = d["reply"] if "reply" in d else dr.get("reply")
    inside = INSIDE_TALK.search(d.get("reply", ""))
    if inside:
        return stop("mismatch", f"the reply mentions our own process ({inside.group(0)!r})")
    resolve = d.get("reply") == "" or dr.get("resolve", True)
    if after is not None and kind != "fix":
        return stop("mismatch", "`after` given, but the item has no fix draft")
    if kind == "structural" and not it.get("done_locally"):
        return stop("left", "structural task, to do by hand: " + " / ".join(dr.get("plan", [])))
    if kind is None and "reply" not in d:
        return stop("left", "no draft and no reply; nothing to carry out")
    if kind == "fix":
        new = dr["new"] if after is None else after
        if dr.get("applied"):
            if new and not holds(texts(it["file"]), new):
                return stop("mismatch", f"{it['file']}: marked applied, but it does not hold: {new[:60]!r}")
        elif not plan_text(p, texts, dr["old"], new):
            return p
    plan_thread(p, reply, resolve)
    return p


def make_plan(items, dec, base, open_ids=None):
    """[Planned] for every item and decision, suggestions first, so a fix to the same sentence edits the
    settled text. items: {id: item}; open_ids: the ids open on Overleaf (None: not read, all taken as open)."""
    cache = {}

    def texts(f, new=None):
        if new is not None:
            cache[f] = new
        elif f not in cache:
            cache[f] = (base / f).read_text(encoding="utf-8")
        return cache[f]

    ids = sorted(dict.fromkeys([*items, *dec]), key=lambda k: not k.startswith("s-"))
    return [plan_item(i, items.get(i), dec.get(i, {}), texts, open_ids is None or i in open_ids) for i in ids]


def commit_paper(root, paper, paths):
    git("add", "--", *paths, root=root)
    git("commit", "-q", "-m", f"Apply the review decisions to {paper}", "--", *paths, root=root)


def apply(paper, root=ROOT, get=None, send=None, dry_run=False, changes_others=False):
    """Carry out the decisions not yet done; return [(id, step)] taken (dry_run: planned)."""
    root = Path(root)
    decf = root / DECISIONS.format(paper=paper)
    if not decf.exists():
        raise SystemExit(f"{decf}: no decisions; copy them from the review page's database first")
    dec = json.loads(decf.read_text())
    itemf = root / ITEMS.format(paper=paper)
    if not itemf.exists():
        raise SystemExit(f"{itemf}: no items; run `review build` first")
    shown = {it["id"]: it for it in json.loads(itemf.read_text())["items"]}    # what the decisions were made on
    base = root / paper_dir(paper)
    open_ids = None
    if dry_run:
        print("dry run: no pull, no Overleaf read; open items and text are taken from the items file and our copy")
        items = shown
    else:
        if git("status", "--porcelain", "--", paper_dir(paper), root=root):
            raise SystemExit(f"uncommitted changes in {paper_dir(paper)}/: commit them first")
        if overleaf.pull(paper, root=root):
            raise SystemExit("pull did not finish: resolve it, then rerun")
        pid, threads, ranges, users, docs, files = read_project(paper, root, get)
        live = {it["id"]: it for it in comment_items(threads, ranges, docs, files) + suggestion_items(ranges, users, docs, files)}
        open_ids = set(live)
        items = dict(shown)
        for i, it in live.items():
            items[i] = dict(it, **{k: shown[i][k] for k in ("draft", "local", "done_locally") if k in shown.get(i, {})})
    # validate the drafts that will be used
    used = [it for i, it in items.items() if it.get("draft") and not it.get("local") and i in dec and not dec[i].get("done")]
    with_drafts([dict(it) for it in used], {it["id"]: it["draft"] for it in used})
    plan = make_plan(items, dec, base, open_ids)
    acting = [p for p in plan if p.done or set(p.steps) & {"accept", "replace", "reply", "resolve"}]
    taken = [(p.id, s) for p in acting for s in p.steps if s in ("accept", "replace", "reply", "resolve")]
    if dry_run:
        for p in plan:
            print(p.line())
        count = {s: sum(p.steps.count(s) for p in plan) for s in get_args(Step)}
        print(f"totals: {len(plan)} items; " + ", ".join(f"{s} {n}" for s, n in count.items()))
        return taken
    for p in plan:
        if p.steps and p.steps[0] in ("local only", "left", "mismatch"):
            print(p.line())

    def finish(p):
        d = dec[p.id]
        d["done"] = datetime.date.today().isoformat()
        with open(root / LOG.format(paper=paper), "a", encoding="utf-8") as f:
            f.write(json.dumps({"id": p.id, "action": d["action"], "steps": p.steps, "note": d.get("note", ""),
                                "date": d["done"]}, ensure_ascii=False) + "\n")
        decf.write_text(json.dumps(dec, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    if not acting:
        return taken
    if send is None:
        head = olcomments.cookie()
        token = csrf(pid, head)
        send = lambda path, body: post(path, body, head, token)

    def call(p, step, path, body):
        print(f"{step}: {p.id}")
        try:
            send(path, body)
        except (SystemExit, OSError) as e:
            raise SystemExit(f"{p.id}: {step} failed: {e}")

    changed = []
    for p in plan:
        if p.edit:
            f, old, new = p.edit
            replace_once(base / f, old, new)
            changed.append(f"{paper_dir(paper)}/{f}")
    if changed:
        commit_paper(root, paper, sorted(set(changed)))
    for p in acting:
        if "accept" in p.steps:
            call(p, "accept", f"/project/{pid}/doc/{p.item['doc']}/changes/accept", {"change_ids": p.item["change_ids"]})
            if p.steps == ["accept"]:
                finish(p)
    overleaf.push(paper, root=root, changes_others=changes_others)
    for p in acting:
        if dec[p.id].get("done"):
            continue
        thread = p.item.get("thread")
        if "reply" in p.steps:
            call(p, "reply", f"/project/{pid}/thread/{thread}/messages", {"content": p.reply})
        if "resolve" in p.steps:
            call(p, "resolve", f"/project/{pid}/doc/{p.item['doc']}/thread/{thread}/resolve", {})
        finish(p)
    return taken


def main(args):
    if not args or args[0] not in ("build", "apply"):
        print(__doc__)
        return 2
    cmd, rest = args[0], args[1:]
    opt = lambda k: rest[rest.index(k) + 1] if k in rest else None
    values = {opt("--pdf"), opt("--out")}
    paper = next((a for a in rest if not a.startswith("--") and a not in values), PAPERS[0])
    if cmd == "build":
        build(paper, opt("--pdf"), opt("--out"))
    else:
        apply(paper, dry_run="--dry-run" in rest, changes_others="--changes-others" in rest)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
