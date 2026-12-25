r"""Review queue: the open Overleaf feedback on a paper, one item at a time, decided on a phone page.

    python -m studykit review build [paper] [--pdf PATH] [--out DIR]
    python -m studykit review apply [paper] [--dry-run]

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
4. `apply` carries out each decision not yet marked done, against a fresh read of the project:
   - tracked change, approve: accepted on Overleaf.
   - tracked change, decline: Overleaf has no address that rejects one (its editor rejects by editing the
     text), so the sentence's old wording goes back into our copy; the next push carries it, and the next
     `build` shows whether the suggestion is gone.
   - comment, approve: the draft is carried out. kind "fix": `old` is replaced by `new` in our copy (it must
     occur once); kind "reply": nothing changes in the copy. Then `reply`, if any, is posted on the thread,
     and the thread is resolved unless the draft says "resolve": false. kind "structural": printed as a
     task for the author or agent; nothing is posted.
   - decline: nothing changes; note: printed.
   Each action is appended to report/review-log-<paper>.jsonl and its decision marked done. Changes to the
   copy then need a build and `overleaf-push --changes-others` (the sentences are others' on Overleaf).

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
from pathlib import Path

from studykit import edits, olcomments
from studykit.config import paper_dir
from studykit.overleaf import PAPERS, ROOT, blob, remote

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


def apply(paper, root=ROOT, get=None, send=None, dry=False):
    """Carry out the decisions not yet done; return the list of actions taken."""
    root = Path(root)
    decf = root / DECISIONS.format(paper=paper)
    if not decf.exists():
        raise SystemExit(f"{decf}: no decisions; copy them from the review page's database first")
    dec = json.loads(decf.read_text())
    pid, threads, ranges, users, docs, files = read_project(paper, root, get)
    df = root / DRAFTS.format(paper=paper)
    drafts = json.loads(df.read_text()) if df.exists() else {}
    live = {it["id"]: it for it in comment_items(threads, ranges, docs, files) + suggestion_items(ranges, users, docs, files)}
    drafts = {k: v for k, v in drafts.items() if k in live}
    with_drafts(list(live.values()), drafts)
    if send is None and not dry:
        head = olcomments.cookie()
        token = csrf(pid, head)
        send = lambda path, body: post(path, body, head, token)
    base = root / paper_dir(paper)
    done, todo = [], []
    # tracked changes first, so a fix to the same sentence edits the settled text
    for iid, d in sorted(dec.items(), key=lambda kv: not kv[0].startswith("s-")):
        if d.get("done"):
            continue
        it, act = live.get(iid), d.get("action")
        if act not in ("approve", "decline", "comment"):
            raise SystemExit(f"{iid}: action must be approve, decline or comment, not {act!r}")
        if it is None:
            todo.append(f"{iid}: no longer open on Overleaf (settled there?); nothing done")
            continue
        steps = []
        if act == "comment":
            todo.append(f"{iid} ({it['file']}): note from the author: {d.get('note', '')}")
        elif it["kind"] == "suggestion" and act == "approve":
            steps.append(("accept", f"/project/{pid}/doc/{it['doc']}/changes/accept", {"change_ids": it["change_ids"]}))
        elif it["kind"] == "suggestion":
            steps.append(("restore", it["file"], (it["after"], it["before"])))
        elif act == "approve":
            dr = it.get("draft")
            if not dr:
                todo.append(f"{iid}: approved, but it has no draft; nothing done")
            elif dr["kind"] == "structural":
                todo.append(f"{iid} ({it['file']}): structural task approved: " + " / ".join(dr.get("plan", [])))
            else:
                if dr["kind"] == "fix":
                    steps.append(("edit", it["file"], (dr["old"], dr["new"])))
                if dr.get("reply"):
                    steps.append(("reply", f"/project/{pid}/thread/{it['thread']}/messages", {"content": dr["reply"]}))
                if dr.get("resolve", True):
                    steps.append(("resolve", f"/project/{pid}/doc/{it['doc']}/thread/{it['thread']}/resolve", {}))
        for kind, where, what in steps:
            print(f"{'would ' if dry else ''}{kind}: {iid} {where}")
            if dry:
                continue
            if kind in ("restore", "edit"):
                replace_once(base / where, *what)
            else:
                send(where, what)
        if not dry and (steps or act != "comment"):
            d["done"] = datetime.date.today().isoformat()
            with open(root / LOG.format(paper=paper), "a", encoding="utf-8") as f:
                f.write(json.dumps({"id": iid, "action": act, "steps": [s[0] for s in steps], "note": d.get("note", ""),
                                    "date": d["done"]}, ensure_ascii=False) + "\n")
        done += [(iid, s[0]) for s in steps]
    if not dry:
        decf.write_text(json.dumps(dec, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for t in todo:
        print("  to do by hand: " + t)
    if any(s in ("restore", "edit") for _, s in done):
        print("  our copy changed: build, then push with --changes-others")
    return done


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
        apply(paper, dry="--dry-run" in rest)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
