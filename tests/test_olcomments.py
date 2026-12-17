"""Overleaf comments and tracked changes: entries from sample replies, no duplicates on a rerun, and a loud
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
    "changes": [{"id": "x1", "op": {"i": "events", "p": 40}, "metadata": {"user_id": "u1", "ts": "2026-12-16T10:00:00Z"}},
                {"id": "x2", "op": {"d": "interactions", "p": 46}, "metadata": {"user_id": "u1", "ts": "2026-12-16T10:00:00Z"}}]}}]
USERS = [{"id": "u1", "first_name": "Ann", "last_name": "Lee"}]


def test_each_message_and_change_becomes_one_entry():
    es = olcomments.entries("p", THREADS, RANGES, USERS)
    got = {(e["source"], e["by"], e["before"], e["after"]) for e in es}
    assert got == {("comment", "Ann Lee", "single-site photopeak interactions", "Is this a photopeak event?"),
                   ("comment", "Bo Ng", "single-site photopeak interactions", "Yes, single-site."),
                   ("suggestion", "Ann Lee", "", "events"), ("suggestion", "Ann Lee", "interactions", "")}
    assert all(set(e) == set(feedback.FIELDS) for e in es)
    assert {e["date"] for e in es if e["source"] == "suggestion"} == {"2026-12-16"}


def test_a_rerun_adds_nothing(tmp_path):
    dest = tmp_path / "f.jsonl"
    es = olcomments.entries("p", THREADS, RANGES, USERS)
    assert feedback.append(dest, es) == 4
    assert feedback.append(dest, olcomments.entries("p", THREADS, RANGES, USERS)) == 0


def test_an_unknown_shape_stops():
    with pytest.raises(SystemExit, match="unexpected shape"):
        olcomments.entries("p", [], RANGES, USERS)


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
