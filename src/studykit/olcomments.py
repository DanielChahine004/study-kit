r"""Overleaf comments, read with the user's Overleaf session cookie.

    python -m studykit feedback comments [paper]             # log the comments
    python -m studykit feedback comments [paper] --pending   # rewrite report/pending-<paper>.md

Git carries an Overleaf project's text but not its comments. Tracked changes need no reading here: the
git copy holds the text with every pending tracked change applied (insertions in, deletions out; seen
17 Dec 2026), so `pull` already logs them sentence by sentence as edits. Overleaf has no public API for
comments; its editor loads them from internal JSON addresses of the project (undocumented, so they may
change; shapes as seen 17 Dec 2026):

    /project/<id>/threads         {thread id: {"messages": [{"content", "timestamp", "user": {...}}], "resolved": ...}}
    /project/<id>/ranges          [{"id": doc id, "ranges": {"comments": [{"op": {"c": anchor, "t": thread id}}], ...}}]

Each message of each thread becomes one entry of report/feedback-<paper>.jsonl with source "comment"
(`before` the anchored text, "" if its text was deleted, `after` the message). Entries already in the log
are not added again, so a rerun adds only new messages.

The cookie: the value of the `overleaf_session2` cookie of a signed-in browser, in the file named by
STUDYKIT_OVERLEAF_COOKIE, default ~/.config/studykit/overleaf-cookie, readable only by its owner. It is a
credential: never in a repository. `python -m studykit overleaf-login` writes it after one sign-in in a
private browser profile (ollogin.py); by hand it is under Developer tools -> Application -> Cookies ->
www.overleaf.com. It expires: a read that finds it expired renews it once from that profile, saying so on
stderr, and reads again (`reader`); if that fails, or on a changed address or an unexpected reply, the read
stops with an error that says which.

Pending suggestions: `pull` applies them to our copy, since the git copy holds them, and `push` already
refuses to change a sentence another author wrote on Overleaf, so a pending suggestion cannot be lost or
silently accepted by a push. To show which of those sentences are still pending, `pending` writes
report/pending-<paper>.md, rewritten at each pull: each sentence that holds a tracked change nobody has
accepted or rejected, with who suggested what. It also reads

    /project/<id>/changes/users   [{"id", "first_name", "last_name", "email"}]
    /Project/<id>/doc/<doc id>/download   the document's text, matched to a .tex file of the remote's tip

The project id comes from the URL of the paper's Overleaf git remote. `pull` runs this read after the
edit log when kit.toml has `[overleaf] comments = true`, and writes the pending list with `pending = true`.
"""
import argparse
import datetime
import json
import os
import stat
import sys
import urllib.error
import urllib.request
from pathlib import Path

from studykit import feedback
import re

from studykit import edits, ollogin
from studykit.ollogin import COOKIE_NAME, DEFAULT_COOKIE, SITE, cookie_file   # one home: ollogin.py
from studykit.overleaf import PAPERS, ROOT, blob, git, remote

PENDING = "report/pending-{paper}.md"


class Expired(SystemExit):
    """The read was refused because the cookie has expired or is not signed in."""


def cookie():
    """The Cookie header value; raises if the file is missing, empty or readable by others."""
    f = cookie_file()
    if not f.is_file():
        raise SystemExit(f"no Overleaf cookie at {f}: run {ollogin.COMMAND}, or put the value of the {COOKIE_NAME} "
                         f"cookie of a signed-in browser there (chmod 600), or set STUDYKIT_OVERLEAF_COOKIE")
    if f.stat().st_mode & (stat.S_IRWXG | stat.S_IRWXO):
        raise SystemExit(f"{f} is readable by others: chmod 600 {f}")
    v = f.read_text().strip()
    if not v:
        raise SystemExit(f"{f} is empty")
    return v if "=" in v else f"{COOKIE_NAME}={v}"


def project_id(paper, root=ROOT):
    url = git("config", "--get", f"remote.{remote(paper)}.url", root=root).decode().strip()
    pid = url.rstrip("/").rsplit("/", 1)[-1]
    if not pid or not all(c in "0123456789abcdef" for c in pid):
        raise SystemExit(f"remote {remote(paper)} URL {url!r} does not end in an Overleaf project id")
    return pid


def fetch(path, head, opener=urllib.request.urlopen, raw=False):
    """The JSON at SITE + path (its text with raw=True); raises naming the address on a sign-in redirect,
    an HTTP error or a reply that is not JSON."""
    req = urllib.request.Request(SITE + path, headers={"Cookie": head, "Accept": "*/*" if raw else "application/json",
                                                       "User-Agent": "study-kit"})
    try:
        with opener(req, timeout=30) as r:
            final, body = r.geturl(), r.read()
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            raise Expired(f"Overleaf {path}: HTTP {e.code} (cookie expired or not signed in)")
        raise SystemExit(f"Overleaf {path}: HTTP {e.code}")
    if "/login" in final:
        raise Expired(f"Overleaf {path}: redirected to the sign-in page; the cookie has expired, replace it in {cookie_file()}")
    if raw:
        return body.decode("utf-8")
    try:
        return json.loads(body)
    except json.JSONDecodeError:
        raise SystemExit(f"Overleaf {path}: the reply is not JSON (the address may have changed)")


def reader(opener=urllib.request.urlopen, renew=None):
    """get(path, raw=False): `fetch` with the stored cookie. The first read that finds the cookie expired
    renews it once from the sign-in profile (`overleaf-login --refresh`, named on stderr each time) and reads
    again; a later expiry, a missing profile or a failed renewal raises the read's error with the command to run."""
    renew = renew or ollogin.refresh
    state = {"head": cookie(), "renewed": False}

    def get(path, raw=False):
        try:
            return fetch(path, state["head"], opener, raw=raw)
        except Expired as e:
            if state["renewed"]:
                raise
            state["renewed"] = True
            if not ollogin.profile_dir().is_dir():
                raise Expired(f"{e}; run: {ollogin.COMMAND}")
            print(f"studykit: the Overleaf cookie has expired ({path}); renewing it from the sign-in profile "
                  f"(overleaf-login --refresh)", file=sys.stderr)
            try:
                renew()
            except ollogin.LoginError as r:
                raise Expired(f"{e}; the renewal failed ({r}); run: {ollogin.COMMAND}")
            state["head"] = cookie()
            return fetch(path, state["head"], opener, raw=raw)
    return get


def _name(u):
    if not isinstance(u, dict):
        return ""
    return " ".join(x for x in (u.get("first_name", ""), u.get("last_name", "")) if x).strip() or u.get("email", "")


def _date(t):
    """An ISO date from a millisecond timestamp, an ISO string or ''."""
    if isinstance(t, (int, float)):
        return datetime.datetime.fromtimestamp(t / 1000, datetime.timezone.utc).date().isoformat()
    if isinstance(t, str) and len(t) >= 10:
        return t[:10]
    raise SystemExit(f"Overleaf: unexpected timestamp {t!r}")


def entries(paper, threads, ranges):
    """Feedback entries, one per comment message; raises on a shape it does not know."""
    if not isinstance(threads, dict) or not isinstance(ranges, list):
        raise SystemExit("Overleaf: threads or ranges has an unexpected shape (the addresses may have changed)")
    anchor = {}
    for doc in ranges:
        for c in (doc.get("ranges") or {}).get("comments", []):
            anchor[c["op"]["t"]] = c["op"].get("c", "")
    out = []
    for tid, t in threads.items():
        for m in t.get("messages", []):
            if "content" not in m:
                raise SystemExit(f"Overleaf: a comment message without content in thread {tid}")
            by = _name(m.get("user")) or m.get("user_id", "")
            out.append(feedback.make(paper, "comment", _date(m.get("timestamp")), by, "", "", anchor.get(tid, ""), m["content"]))
    return out


def write(paper, root=ROOT, get=None):
    """Append the project's new comments to the paper's feedback log; return how many."""
    get = get or reader()
    pid = project_id(paper, root)
    found = entries(paper, get(f"/project/{pid}/threads"), get(f"/project/{pid}/ranges"))
    return feedback.append(root / feedback.FILE.format(paper=paper), found)


SENTENCE_END = re.compile(r"(?<=[.?!])\s+(?=[A-Z\\])")


def sentence_at(text, p):
    """The sentence of text that holds position p: within p's line, split where . ? or ! meets a capital."""
    p = max(0, min(p, len(text)))
    a = text.rfind("\n", 0, p) + 1
    b = text.find("\n", p)
    b = len(text) if b < 0 else b
    cuts = [a] + [m.end() for m in SENTENCE_END.finditer(text, a, b)] + [b + 1]
    for lo, hi in zip(cuts, cuts[1:]):
        if lo <= p < hi:
            return text[lo:min(hi, b)].strip()
    return text[a:b].strip()


def pending(paper, ranges, users, docs, files):
    """[(file, sentence, [(by, date, inserted, deleted)])] for every sentence holding a pending tracked change.
    docs: {doc id: text}; files: {path: text} of the remote's tip. A document with changes that matches no
    file raises: pull first."""
    who = {u.get("id"): _name(u) for u in users if isinstance(u, dict)}
    by_text = {t.rstrip("\n"): f for f, t in files.items()}
    found = {}
    for doc in ranges:
        changes = (doc.get("ranges") or {}).get("changes", [])
        if not changes:
            continue
        text = docs[doc["id"]]
        f = by_text.get(text.rstrip("\n"))
        if f is None:
            raise SystemExit(f"Overleaf document {doc['id']} matches no .tex file of the remote's tip: pull first, then rerun")
        for ch in sorted(changes, key=lambda c: c["op"]["p"]):
            op, meta = ch["op"], ch.get("metadata", {})
            if "i" not in op and "d" not in op:
                raise SystemExit(f"Overleaf: a tracked change with neither insert nor delete: {op}")
            s = sentence_at(text, op["p"])
            found.setdefault((f, s), []).append((who.get(meta.get("user_id"), meta.get("user_id", "")),
                                                 _date(meta.get("ts")), op.get("i", ""), op.get("d", "")))
    return [(f, s, v) for (f, s), v in found.items()]


def pending_markdown(paper, items):
    lines = [f"# Pending suggestions: {paper}", "",
             "Sentences of the Overleaf project that hold a tracked change nobody has accepted or rejected yet. "
             "Our copy already shows them applied (the git copy holds them), and a push will not change these "
             "sentences. Rewritten at each pull.", ""]
    if not items:
        return "\n".join(lines + ["None.", ""])
    for f, s, v in items:
        lines.append(f"- `{f}`: {s}")
        for by in sorted({x[0] for x in v}):
            mine = [x for x in v if x[0] == by]
            ins = " / ".join(x[2] for x in mine if x[2])
            dels = " / ".join(x[3] for x in mine if x[3])
            what = "; ".join(w for w in (f"inserts \u201c{ins}\u201d" if ins else "", f"deletes \u201c{dels}\u201d" if dels else "") if w)
            lines.append(f"  - {by}, {max(x[1] for x in mine)}: {what}")
    return "\n".join(lines) + "\n"


def write_pending(paper, rem=None, root=ROOT, get=None):
    """Rewrite report/pending-<paper>.md from the live project; return how many sentences it lists."""
    rem = rem or remote(paper)
    get = get or reader()
    pid = project_id(paper, root)
    ranges, users = get(f"/project/{pid}/ranges"), get(f"/project/{pid}/changes/users")
    if not isinstance(ranges, list) or not isinstance(users, list):
        raise SystemExit("Overleaf: ranges or changes/users has an unexpected shape (the addresses may have changed)")
    ids = [d["id"] for d in ranges if (d.get("ranges") or {}).get("changes")]
    docs = {i: get(f"/Project/{pid}/doc/{i}/download", raw=True) for i in ids}
    files = {f: blob(b, root).decode() for f, b in edits.tex_files(f"{rem}/main", paper, root).items()} if ids else {}
    items = pending(paper, ranges, users, docs, files)
    dest = root / PENDING.format(paper=paper)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(pending_markdown(paper, items), encoding="utf-8")
    return len(items)


def main(args):
    ap = argparse.ArgumentParser(prog="python -m studykit feedback comments", allow_abbrev=False)
    ap.add_argument("paper", nargs="?")
    ap.add_argument("--pending", action="store_true", help="write the pending suggestions instead")
    o = ap.parse_args(args)
    paper = o.paper or next(iter(PAPERS), "paper")
    if o.pending:
        n = write_pending(paper)
        print(f"{paper}: {n} sentence(s) with pending suggestions in {PENDING.format(paper=paper)}")
        return 0
    n = write(paper)
    print(f"{paper}: {n} comment entr{'y' if n == 1 else 'ies'} added to {feedback.FILE.format(paper=paper)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
