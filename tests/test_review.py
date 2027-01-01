"""studykit.review: items from Overleaf's ranges and threads, placing them in a PDF, drafts, and apply."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

from studykit import review

TEXT = "Intro line.\nThe bound falls fast here. Next one.\n"
USERS = [{"id": "u1", "first_name": "Ann", "last_name": "Lee"}]


def test_sentence_span_gives_the_sentence_without_surrounding_space():
    lo, hi = review.sentence_span(TEXT, 20)
    assert TEXT[lo:hi] == "The bound falls fast here."


def test_a_suggestion_item_rebuilds_the_old_wording_and_marks_the_change():
    p = TEXT.index("fast")
    ranges = [{"id": "d1", "ranges": {"changes": [
        {"id": "c1", "op": {"i": "fast", "p": p}, "metadata": {"user_id": "u1", "ts": "2026-12-17T08:00:00Z"}},
        {"id": "c2", "op": {"d": "slowly", "p": p + 4}, "metadata": {"user_id": "u1", "ts": "2026-12-16T08:00:00Z"}}]}}]
    [it] = review.suggestion_items(ranges, USERS, {"d1": TEXT}, {"d1": "sections/a.tex"})
    assert it["id"] == "s-c1" and it["change_ids"] == ["c1", "c2"] and it["by"] == "Ann Lee" and it["date"] == "2026-12-17"
    assert it["after"] == "The bound falls fast here." and it["before"] == "The bound falls slowly here."
    assert ["ins", "fast"] in it["change"] and ["del", "slowly"] in it["change"]


def test_open_comments_become_items_and_resolved_ones_do_not():
    p = TEXT.index("bound")
    ranges = [{"id": "d1", "ranges": {"comments": [{"op": {"c": "bound", "p": p, "t": "t1"}}, {"op": {"c": "Next", "p": 37, "t": "t2"}}]}}]
    threads = {"t1": {"messages": [{"content": "Which bound?", "timestamp": 1797500000000, "user": USERS[0]}]},
               "t2": {"resolved": True, "messages": [{"content": "ok", "timestamp": 1797500000000, "user": USERS[0]}]}}
    items = review.comment_items(threads, ranges, {"d1": TEXT}, {"d1": "a.tex"})
    assert [it["id"] for it in items] == ["c-t1"] and items[0]["title"] == "Which bound?"


def test_drafts_must_name_open_comments_and_a_fix_needs_old_and_new():
    items = [{"id": "c-t1", "kind": "comment"}]
    with pytest.raises(SystemExit, match="not open"):
        review.with_drafts(items, {"c-t9": {"kind": "reply"}})
    with pytest.raises(SystemExit, match="old and new"):
        review.with_drafts(items, {"c-t1": {"kind": "fix", "new": "x"}})
    [it] = review.with_drafts(items, {"c-t1": {"kind": "fix", "old": "a b", "new": "a c"}})
    assert ["del", "b"] in it["draft"]["change"] and ["ins", "c"] in it["draft"]["change"]


def test_plain_words_drop_latex_and_locate_finds_the_run():
    assert review.plain_words(r"The CRLB~\citep{X} is $x$ the \emph{bound}, Cram\'er--Rao.") == ["the", "crlb", "is", "the", "bound", "cramerrao"]
    words = [(0, (i, 0, i + 1, 1), w) for i, w in enumerate("a b c the bound falls fast here d e".split())]
    page, boxes, said = review.locate(words, "the bound falls fast here".split())
    assert page == 0 and [b[0] for b in boxes] == [3, 4, 5, 6, 7]


def test_trim_keeps_context_around_a_change():
    segs = review._trim([("", " ".join(f"w{i}" for i in range(40)) + " "), ("ins", "X"), ("", " end")])
    assert segs[0][1].startswith("… ") and segs[1] == ["ins", "X"]


def project(tmp_path, monkeypatch, items, decisions, text=TEXT):
    """A study repo with one paper file and a faked Overleaf whose open items are `items`; returns
    (the file, the decisions file, the calls made)."""
    (tmp_path / "paper").mkdir()
    f = tmp_path / "paper" / "a.tex"
    f.write_text(text)
    (tmp_path / "report").mkdir()
    (tmp_path / "report" / "review-items-paper.json").write_text(json.dumps({"items": items}))
    dec = tmp_path / "report" / "review-decisions-paper.json"
    dec.write_text(json.dumps(decisions))
    for a in (["init", "-q"], ["config", "user.name", "t"], ["config", "user.email", "t@t"], ["add", "."],
              ["commit", "-qm", "start"]):
        subprocess.run(["git", *a], cwd=tmp_path, check=True)
    calls = []
    live = [it for it in items if not it.get("local")]
    monkeypatch.setattr(review, "paper_dir", lambda paper: "paper")
    monkeypatch.setattr(review.overleaf, "pull", lambda *a, **k: calls.append("pull") or 0)
    monkeypatch.setattr(review.overleaf, "push", lambda *a, **k: calls.append("push") or 0)
    monkeypatch.setattr(review, "read_project", lambda *a, **k: calls.append("read") or ("P", {}, [], [], {}, {}))
    monkeypatch.setattr(review, "comment_items", lambda *a: [{k: v for k, v in it.items() if k != "draft"}
                                                             for it in live if it["kind"] == "comment"])
    monkeypatch.setattr(review, "suggestion_items", lambda *a: [it for it in live if it["kind"] == "suggestion"])
    return f, dec, calls


def run(calls, tmp_path, **kw):
    return review.apply("paper", root=tmp_path, send=lambda path, body: calls.append((path.split("/", 3)[3], body)), **kw)


def comment(i="c-t1", draft=None, **more):
    return dict({"id": i, "kind": "comment", "doc": "d1", "thread": i[2:], "file": "a.tex",
                 "messages": [{"by": "Ann", "text": "Say more"}]}, **({"draft": draft} if draft else {}), **more)


SUGGESTION = {"id": "s-c1", "kind": "suggestion", "doc": "d1", "file": "a.tex", "change_ids": ["c1"],
              "full": [["", "The bound falls "], ["ins", "fast"], ["del", "slowly"], ["", " here."]]}
ACCEPT = ("doc/d1/changes/accept", {"change_ids": ["c1"]})
RESOLVE = ("doc/d1/thread/t1/resolve", {})


def reply(text):
    return ("t1/messages", {"content": text})


def sent(calls):
    return [c for c in calls if not isinstance(c, str)]


def done(dec, i):
    return "done" in json.loads(dec.read_text())[i]


FIX = {"kind": "fix", "old": "Next one.", "new": "Next two.", "reply": "Done."}


def test_apply_orders_pull_accept_push_reply_resolve_and_commits_the_text(tmp_path, monkeypatch):
    f, dec, calls = project(tmp_path, monkeypatch, [SUGGESTION, comment(draft=FIX)],
                            {"s-c1": {"action": "approve"}, "c-t1": {"action": "approve"}})
    run(calls, tmp_path)
    assert calls == ["pull", "read", ACCEPT, "push", ("thread/t1/messages", {"content": "Done."}), RESOLVE]
    assert "Next two." in f.read_text() and done(dec, "s-c1") and done(dec, "c-t1")
    assert subprocess.run(["git", "status", "--porcelain", "paper"], cwd=tmp_path, capture_output=True).stdout == b""
    calls.clear()
    assert run(calls, tmp_path) == [] and sent(calls) == []


def test_a_declined_suggestion_puts_the_old_wording_back(tmp_path, monkeypatch):
    f, dec, calls = project(tmp_path, monkeypatch, [SUGGESTION], {"s-c1": {"action": "decline"}})
    run(calls, tmp_path)
    assert "falls slowly here." in f.read_text() and sent(calls) == [] and done(dec, "s-c1")


@pytest.mark.parametrize("text", [TEXT, TEXT.replace("The bound falls fast here.", "The limit drops quickly.")])
def test_edit_on_a_suggestion_accepts_and_the_sentence_becomes_after(tmp_path, monkeypatch, text):
    f, dec, calls = project(tmp_path, monkeypatch, [SUGGESTION], {"s-c1": {"action": "edit", "after": "The limit drops quickly."}}, text)
    run(calls, tmp_path)
    assert sent(calls) == [ACCEPT] and "The limit drops quickly. Next one." in f.read_text() and done(dec, "s-c1")


def test_edit_on_a_fix_uses_after_and_the_decision_reply(tmp_path, monkeypatch):
    f, dec, calls = project(tmp_path, monkeypatch, [comment(draft=FIX)],
                            {"c-t1": {"action": "edit", "after": "Next three.", "reply": "Mine."}})
    run(calls, tmp_path)
    assert "Next three." in f.read_text() and sent(calls) == [("thread/t1/messages", {"content": "Mine."}), RESOLVE]


@pytest.mark.parametrize("decision", [{"action": "edit", "reply": "Mine."}, {"action": "edit", "of": "reply", "text": "Mine."}])
def test_edit_on_a_reply_draft_posts_the_decision_reply(tmp_path, monkeypatch, decision):
    f, dec, calls = project(tmp_path, monkeypatch, [comment(draft={"kind": "reply", "reply": "Draft."})], {"c-t1": decision})
    run(calls, tmp_path)
    assert sent(calls) == [("thread/t1/messages", {"content": "Mine."}), RESOLVE] and f.read_text() == TEXT


def test_an_applied_fix_is_checked_not_replaced_claim_marks_ignored(tmp_path, monkeypatch):
    text = "Intro line.\nNext two\n\\claim*{Key/a}. End.\n"
    items = [comment(draft=dict(FIX, applied="r1")), comment("c-t2", draft=dict(FIX, new="Next nine.", applied="r1"))]
    f, dec, calls = project(tmp_path, monkeypatch, items, {"c-t1": {"action": "approve"}, "c-t2": {"action": "approve"}}, text)
    run(calls, tmp_path)
    assert f.read_text() == text and sent(calls) == [("thread/t1/messages", {"content": "Done."}), RESOLVE]
    assert done(dec, "c-t1") and not done(dec, "c-t2")


def test_local_comment_and_undecided_items_do_nothing_on_overleaf(tmp_path, monkeypatch):
    items = [comment("n-1", draft=dict(FIX, applied="r1"), local=True), comment(), comment("c-t2")]
    f, dec, calls = project(tmp_path, monkeypatch, items, {"n-1": {"action": "approve"}, "c-t1": {"action": "comment", "note": "hm"}})
    assert run(calls, tmp_path) == [] and sent(calls) == [] and "push" not in calls
    assert not done(dec, "n-1") and not done(dec, "c-t1")


def test_an_empty_decision_reply_resolves_without_a_reply(tmp_path, monkeypatch):
    f, dec, calls = project(tmp_path, monkeypatch, [comment(draft=dict(FIX, resolve=False))], {"c-t1": {"action": "approve", "reply": ""}})
    run(calls, tmp_path)
    assert sent(calls) == [RESOLVE]


@pytest.mark.parametrize("done_locally", [False, True])
def test_a_structural_task_is_replied_to_only_once_done_locally(tmp_path, monkeypatch, done_locally):
    item = comment(draft={"kind": "structural", "plan": ["Move it."], "reply": "Moved."}, done_locally=done_locally)
    f, dec, calls = project(tmp_path, monkeypatch, [item], {"c-t1": {"action": "approve"}})
    run(calls, tmp_path)
    assert sent(calls) == ([("thread/t1/messages", {"content": "Moved."}), RESOLVE] if done_locally else [])
    assert done(dec, "c-t1") is done_locally


def test_a_failure_names_the_item_and_a_rerun_continues(tmp_path, monkeypatch):
    items = [comment(draft={"kind": "reply", "reply": "One."}), comment("c-t2", draft={"kind": "reply", "reply": "Two."})]
    f, dec, calls = project(tmp_path, monkeypatch, items, {"c-t1": {"action": "approve"}, "c-t2": {"action": "approve"}})

    def fail(path, body):
        if "t2" in path:
            raise SystemExit("HTTP 500")

    with pytest.raises(SystemExit, match="c-t2: reply failed"):
        review.apply("paper", root=tmp_path, send=fail)
    assert done(dec, "c-t1") and not done(dec, "c-t2")
    run(calls, tmp_path)
    assert sent(calls) == [("thread/t2/messages", {"content": "Two."}), ("doc/d1/thread/t2/resolve", {})]


def test_a_push_that_fails_after_the_accept_is_made_up_by_the_rerun(tmp_path, monkeypatch):
    f, dec, calls = project(tmp_path, monkeypatch, [SUGGESTION], {"s-c1": {"action": "edit", "after": "The limit drops."}})

    def refuse(*a, **k):
        raise SystemExit("push refused")

    monkeypatch.setattr(review.overleaf, "push", refuse)
    with pytest.raises(SystemExit, match="push refused"):
        run(calls, tmp_path)
    assert not done(dec, "s-c1")
    calls.clear()
    monkeypatch.setattr(review.overleaf, "push", lambda *a, **k: calls.append("push") or 0)
    monkeypatch.setattr(review, "suggestion_items", lambda *a: [])      # accepted: no longer open
    run(calls, tmp_path)
    assert "push" in calls and sent(calls) == [] and done(dec, "s-c1")


def test_dry_run_calls_nothing_changes_nothing_and_prints_the_plan(tmp_path, monkeypatch, capsys):
    items = [SUGGESTION, comment(draft=FIX), comment("n-1", local=True), comment("c-t2", draft=dict(FIX, old="absent", new="gone"))]
    decisions = {"s-c1": {"action": "edit", "after": "The limit drops."}, "c-t1": {"action": "approve"}, "c-t2": {"action": "approve"}}
    f, dec, calls = project(tmp_path, monkeypatch, items, decisions)
    before = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    run(calls, tmp_path, dry_run=True)
    assert calls == [] and {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()} == before
    out = capsys.readouterr().out
    assert "s-c1  suggestion  edit  accept + replace" in out
    assert 'c-t1  comment  approve  replace + reply "Done." + resolve' in out
    assert "n-1  comment  undecided  local only" in out and "c-t2  comment  approve  mismatch:" in out
    assert "totals: 4 items; accept 1, replace 2, reply 1, resolve 1, local only 1, left 0, mismatch 1" in out


def test_place_keeps_the_pdf_words_at_the_boxes(tmp_path):
    pymupdf = pytest.importorskip("pymupdf")
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 100), "a b c the bound falls fast here d e")
    doc.save(tmp_path / "t.pdf")
    items = [{"id": "s-1", "locate": "the bound falls fast here"}, {"id": "s-2", "locate": "nowhere at all in it"}]
    lost = review.place(items, tmp_path / "t.pdf")
    assert lost == ["s-2"] and items[0]["page"] == 1 and items[0]["quote"] == "the bound falls fast here"
    assert items[1]["quote"] == ""


def test_a_reply_never_mentions_our_own_process():
    # the real slip of 24 Dec 2026: a drafted reply told the supervisor about our style rules
    item = [{"id": "c-1", "kind": "comment"}]
    bad = {"c-1": {"kind": "reply", "reply": "The error. I also replaced the dash with a comma, since our style rules avoid dashes in prose."}}
    with pytest.raises(SystemExit, match="our own process"):
        review.with_drafts(item, bad)
    ok = {"c-1": {"kind": "reply", "reply": "Good catch, it's the error."}}
    assert review.with_drafts([{"id": "c-1", "kind": "comment"}], ok)[0]["draft"]["reply"].startswith("Good")


def test_build_writes_only_the_items_file(tmp_path, monkeypatch):
    pymupdf = pytest.importorskip("pymupdf")
    (tmp_path / "paper").mkdir()
    (tmp_path / "paper" / "a.tex").write_text(TEXT)
    (tmp_path / "report").mkdir()
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 100), "Intro line. The bound falls fast here. Next one.")
    pdf = tmp_path / "t.pdf"
    doc.save(pdf)
    ranges = [{"id": "d1", "ranges": {"comments": [{"op": {"c": "The bound falls fast here.", "p": TEXT.index("The"), "t": "t1"}}]}}]
    threads = {"t1": {"messages": [{"content": "Which bound?", "timestamp": 1797500000000, "user": USERS[0]}]}}
    monkeypatch.setattr(review, "paper_dir", lambda paper: "paper")
    monkeypatch.setattr(review, "read_project", lambda *a, **k: ("P", threads, ranges, [], {"d1": TEXT}, {"d1": "a.tex"}))
    before = set(tmp_path.rglob("*"))
    review.build("paper", pdf, root=tmp_path)
    assert set(tmp_path.rglob("*")) - before == {tmp_path / "report" / "review-items-paper.json"}
    [it] = json.loads((tmp_path / "report" / "review-items-paper.json").read_text())["items"]
    assert it["id"] == "c-t1" and it["page"] == 1 and it["quote"] == "the bound falls fast here" and it["boxes"]


def cli(*args):
    return subprocess.run([sys.executable, "-m", "studykit", "review", *args], capture_output=True, text=True)


def test_the_phone_page_is_gone():
    assert not (Path(review.__file__).parent / "review_page.html").exists()
    for args in (["--help"], ["build", "--help"]):
        r = cli(*args)
        assert r.returncode == 0 and "--out" not in r.stdout and "index.html" not in r.stdout, r.stdout + r.stderr
    assert "{build,apply}" in cli("--help").stdout


@pytest.mark.parametrize("args", [["build", "--out", "somewhere"], ["publish"], ["apply", "--pdf", "x.pdf"]])
def test_an_unknown_subcommand_or_option_fails_loudly(args):
    r = cli(*args)
    assert r.returncode == 2 and ("unrecognized arguments" in r.stderr or "invalid choice" in r.stderr), r.stderr
