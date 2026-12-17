r"""Overleaf comments and tracked suggestions, read with the user's Overleaf session cookie.

    python -m studykit feedback comments [paper]

Git carries an Overleaf project's text but not its comments or its tracked changes that nobody has
accepted yet. Overleaf has no public API for them; its editor loads them from three internal JSON
addresses of the project (undocumented, so they may change):

    /project/<id>/threads         {thread id: {"messages": [{"content", "timestamp", "user": {...}}], "resolved": ...}}
    /project/<id>/ranges          [{"id": doc id, "ranges": {"comments": [{"op": {"c": anchor, "t": thread id}}],
                                                             "changes": [{"op": {"i" | "d": text}, "metadata": {"user_id", "ts"}}]}}]
    /project/<id>/changes/users   [{"id", "first_name", "last_name", "email"}]

Each message of each thread becomes one entry of report/feedback-<paper>.jsonl with source "comment"
(`before` the anchored text, `after` the message); each tracked change one entry with source
"suggestion" (`before` the deleted text or "", `after` the inserted text or ""). Entries already in
the log are not added again, so a rerun adds only new messages and changes.

The cookie: the value of the `overleaf_session2` cookie of a signed-in browser (Developer tools ->
Application -> Cookies -> www.overleaf.com), in the file named by STUDYKIT_OVERLEAF_COOKIE, default
~/.config/studykit/overleaf-cookie, readable only by its owner. It is a credential: never in a
repository. It expires; an expired cookie, a changed address or an unexpected reply stops the read with
an error that says which.

The project id comes from the URL of the paper's Overleaf git remote. `pull` runs this read after the
edit log when kit.toml has `[overleaf] comments = true`.
"""
import datetime
import json
import os
import stat
import sys
import urllib.error
import urllib.request
from pathlib import Path

from studykit import feedback
from studykit.overleaf import PAPERS, ROOT, git, remote

SITE = "https://www.overleaf.com"
COOKIE_NAME = "overleaf_session2"
DEFAULT_COOKIE = Path.home() / ".config" / "studykit" / "overleaf-cookie"


def cookie_file():
    return Path(os.environ.get("STUDYKIT_OVERLEAF_COOKIE", DEFAULT_COOKIE)).expanduser()


def cookie():
    """The Cookie header value; raises if the file is missing, empty or readable by others."""
    f = cookie_file()
    if not f.is_file():
        raise SystemExit(f"no Overleaf cookie at {f}: put the value of the {COOKIE_NAME} cookie of a signed-in "
                         f"browser there (chmod 600), or set STUDYKIT_OVERLEAF_COOKIE")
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


def fetch(path, head, opener=urllib.request.urlopen):
    """The JSON at SITE + path; raises naming the address on a sign-in redirect, an HTTP error or non-JSON."""
    req = urllib.request.Request(SITE + path, headers={"Cookie": head, "Accept": "application/json",
                                                       "User-Agent": "study-kit"})
    try:
        with opener(req, timeout=30) as r:
            final, body = r.geturl(), r.read()
    except urllib.error.HTTPError as e:
        hint = " (cookie expired or not signed in)" if e.code in (401, 403) else ""
        raise SystemExit(f"Overleaf {path}: HTTP {e.code}{hint}")
    if "/login" in final:
        raise SystemExit(f"Overleaf {path}: redirected to the sign-in page; the cookie has expired, replace it in {cookie_file()}")
    try:
        return json.loads(body)
    except json.JSONDecodeError:
        raise SystemExit(f"Overleaf {path}: the reply is not JSON (the address may have changed)")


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


def entries(paper, threads, ranges, users):
    """Feedback entries from the three replies; raises on a shape it does not know."""
    if not isinstance(threads, dict) or not isinstance(ranges, list) or not isinstance(users, list):
        raise SystemExit("Overleaf: threads, ranges or changes/users has an unexpected shape (the addresses may have changed)")
    who = {u.get("id"): _name(u) for u in users if isinstance(u, dict)}
    anchor, out = {}, []
    for doc in ranges:
        r = doc.get("ranges") or {}
        for c in r.get("comments", []):
            anchor[c["op"]["t"]] = c["op"].get("c", "")
        for ch in r.get("changes", []):
            op, meta = ch["op"], ch.get("metadata", {})
            if "i" not in op and "d" not in op:
                raise SystemExit(f"Overleaf: a tracked change with neither insert nor delete: {op}")
            out.append(feedback.make(paper, "suggestion", _date(meta.get("ts")), who.get(meta.get("user_id"), meta.get("user_id", "")),
                                     "", "", op.get("d", ""), op.get("i", "")))
    for tid, t in threads.items():
        for m in t.get("messages", []):
            if "content" not in m:
                raise SystemExit(f"Overleaf: a comment message without content in thread {tid}")
            by = _name(m.get("user")) or who.get(m.get("user_id"), m.get("user_id", ""))
            out.append(feedback.make(paper, "comment", _date(m.get("timestamp")), by, "", "", anchor.get(tid, ""), m["content"]))
    return out


def write(paper, root=ROOT, get=None):
    """Append the project's new comments and tracked changes to the paper's feedback log; return how many."""
    get = get or (lambda p, h=cookie(): fetch(p, h))
    pid = project_id(paper, root)
    found = entries(paper, get(f"/project/{pid}/threads"), get(f"/project/{pid}/ranges"), get(f"/project/{pid}/changes/users"))
    return feedback.append(root / feedback.FILE.format(paper=paper), found)


def main(args):
    paper = next((a for a in args if not a.startswith("-")), next(iter(PAPERS), "paper"))
    n = write(paper)
    print(f"{paper}: {n} comment and suggestion entr{'y' if n == 1 else 'ies'} added to {feedback.FILE.format(paper=paper)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
