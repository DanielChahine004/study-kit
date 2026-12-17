"""Overleaf comments: entries from sample replies, no duplicates on a rerun, and a loud
stop on an expired cookie, an unknown shape or a cookie file others can read."""
import io
import json
import urllib.error

import pytest

from studykit import feedback, olcomments

THREADS = {"t1": {"messages": [
    {"content": "Is this a photopeak event?", "timestamp": 1797000000000, "user": {"first_name": "Ann", "last_name": "Lee"}},
    {"content": "Yes, single-site.", "timestamp": 1797000600000, "user": {"first_name": "Bo", "last_name": "Ng"}}]}}
RANGES = [{"id": "d1", "ranges": {
    "comments": [{"id": "c1", "op": {"c": "single-site photopeak interactions", "p": 10, "t": "t1"}}],
    "changes": [{"id": "x1", "op": {"i": "events", "p": 40}, "metadata": {"user_id": "u1", "ts": "2026-12-16T10:00:00Z"}}]}}]


def test_each_message_becomes_one_entry_and_tracked_changes_none():
    es = olcomments.entries("p", THREADS, RANGES)
    got = {(e["source"], e["by"], e["before"], e["after"]) for e in es}
    assert got == {("comment", "Ann Lee", "single-site photopeak interactions", "Is this a photopeak event?"),
                   ("comment", "Bo Ng", "single-site photopeak interactions", "Yes, single-site.")}
    assert all(set(e) == set(feedback.FIELDS) for e in es)


def test_a_rerun_adds_nothing(tmp_path):
    dest = tmp_path / "f.jsonl"
    es = olcomments.entries("p", THREADS, RANGES)
    assert feedback.append(dest, es) == 2
    assert feedback.append(dest, olcomments.entries("p", THREADS, RANGES)) == 0


def test_an_unknown_shape_stops():
    with pytest.raises(SystemExit, match="unexpected shape"):
        olcomments.entries("p", [], RANGES)


class _Reply(io.BytesIO):
    def __init__(self, body, url):
        super().__init__(body)
        self.url = url

    def geturl(self):
        return self.url


def test_a_sign_in_redirect_stops_with_the_reason():
    opener = lambda req, timeout: _Reply(b"<html>", "https://www.overleaf.com/login")
    with pytest.raises(SystemExit, match="cookie has expired"):
        olcomments.fetch("/project/abc/threads", "x=y", opener)


def test_an_http_403_stops_with_the_reason():
    def opener(req, timeout):
        raise urllib.error.HTTPError(req.full_url, 403, "Forbidden", {}, None)
    with pytest.raises(SystemExit, match="403.*cookie expired"):
        olcomments.fetch("/project/abc/threads", "x=y", opener)


def test_json_is_returned_and_the_cookie_is_sent():
    seen = {}

    def opener(req, timeout):
        seen["cookie"] = req.get_header("Cookie")
        return _Reply(json.dumps({"a": 1}).encode(), "https://www.overleaf.com/project/abc/threads")
    assert olcomments.fetch("/project/abc/threads", "overleaf_session2=v", opener) == {"a": 1}
    assert seen["cookie"] == "overleaf_session2=v"


def test_the_cookie_file_must_be_private(tmp_path, monkeypatch):
    f = tmp_path / "c"
    f.write_text("secret\n")
    monkeypatch.setenv("STUDYKIT_OVERLEAF_COOKIE", str(f))
    f.chmod(0o644)
    with pytest.raises(SystemExit, match="readable by others"):
        olcomments.cookie()
    f.chmod(0o600)
    assert olcomments.cookie() == "overleaf_session2=secret"
    f.unlink()
    with pytest.raises(SystemExit, match="no Overleaf cookie"):
        olcomments.cookie()


def test_sentence_at_finds_the_sentence_holding_a_position():
    t = "Intro line.\nFirst one here. Second \\cite{x} two. Third.\nNext"
    assert olcomments.sentence_at(t, 0) == "Intro line."
    assert olcomments.sentence_at(t, 13) == "First one here."
    assert olcomments.sentence_at(t, 30) == "Second \\cite{x} two."
    assert olcomments.sentence_at(t, len(t)) == "Next"


def test_pending_groups_changes_by_sentence_and_names_the_file():
    text = "One sentence here. The bound falls fast.\n"
    ranges = [{"id": "d1", "ranges": {"changes": [
        {"op": {"i": "fast", "p": 35}, "metadata": {"user_id": "u1", "ts": "2026-12-17T08:00:00Z"}},
        {"op": {"d": "slowly", "p": 39}, "metadata": {"user_id": "u1", "ts": "2026-12-16T08:00:00Z"}}]}},
        {"id": "d2", "ranges": {}}]
    items = olcomments.pending("p", ranges, USERS_PENDING, {"d1": text}, {"sections/a.tex": text})
    assert items == [("sections/a.tex", "The bound falls fast.",
                      [("Ann Lee", "2026-12-17", "fast", ""), ("Ann Lee", "2026-12-16", "", "slowly")])]
    md = olcomments.pending_markdown("p", items)
    assert "- `sections/a.tex`: The bound falls fast." in md and "Ann Lee, 2026-12-17: inserts “fast”; deletes “slowly”" in md
    assert "None." in olcomments.pending_markdown("p", [])


def test_pending_stops_when_a_document_matches_no_file():
    ranges = [{"id": "d1", "ranges": {"changes": [{"op": {"i": "x", "p": 0}, "metadata": {"ts": "2026-12-17"}}]}}]
    with pytest.raises(SystemExit, match="pull first"):
        olcomments.pending("p", ranges, [], {"d1": "newer text"}, {"a.tex": "older text"})


USERS_PENDING = [{"id": "u1", "first_name": "Ann", "last_name": "Lee"}]
