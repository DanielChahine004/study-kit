"""studykit.review: items from Overleaf's ranges and threads, placing them in a PDF, drafts, and apply."""
import json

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


def test_apply_accepts_restores_edits_replies_and_resolves(tmp_path, monkeypatch):
    (tmp_path / "paper" / "sections").mkdir(parents=True)
    f = tmp_path / "paper" / "sections" / "a.tex"
    f.write_text(TEXT)
    (tmp_path / "report").mkdir()
    p = TEXT.index("fast")
    ranges = [{"id": "d1", "ranges": {
        "changes": [{"id": "c1", "op": {"i": "fast", "p": p}, "metadata": {"user_id": "u1", "ts": "2026-12-17"}}],
        "comments": [{"op": {"c": "Next", "p": TEXT.index("Next"), "t": "t1"}}]}}]
    threads = {"t1": {"messages": [{"content": "Say more", "timestamp": 1797500000000, "user": USERS[0]}]}}
    monkeypatch.setattr(review, "read_project", lambda *a, **k: ("P", threads, ranges, USERS, {"d1": TEXT}, {"d1": "sections/a.tex"}))
    monkeypatch.setattr(review, "paper_dir", lambda paper: "paper")
    (tmp_path / "report" / "review-paper.json").write_text(json.dumps(
        {"c-t1": {"kind": "fix", "old": "Next one.", "new": "Next two.", "reply": "Done."}}))
    dec = tmp_path / "report" / "review-decisions-paper.json"
    dec.write_text(json.dumps({"s-c1": {"action": "approve"}, "c-t1": {"action": "approve"}}))
    sent = []
    done = review.apply("paper", root=tmp_path, send=lambda path, body: sent.append((path, body)))
    assert sent == [("/project/P/doc/d1/changes/accept", {"change_ids": ["c1"]}),
                    ("/project/P/thread/t1/messages", {"content": "Done."}),
                    ("/project/P/doc/d1/thread/t1/resolve", {})]
    assert "Next two." in f.read_text() and ("c-t1", "edit") in done
    assert all(d["done"] for d in json.loads(dec.read_text()).values())
    assert review.apply("paper", root=tmp_path, send=lambda *a: sent.append(a)) == []     # done decisions are not repeated
    # a declined suggestion puts the old wording back
    dec.write_text(json.dumps({"s-c1": {"action": "decline"}}))
    review.apply("paper", root=tmp_path, send=lambda *a: None)
    assert "falls  here" in f.read_text()


def test_place_keeps_the_pdf_words_at_the_boxes(tmp_path):
    pymupdf = pytest.importorskip("pymupdf")
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 100), "a b c the bound falls fast here d e")
    doc.save(tmp_path / "t.pdf")
    items = [{"id": "s-1", "locate": "the bound falls fast here"}, {"id": "s-2", "locate": "nowhere at all in it"}]
    lost = review.place(items, tmp_path / "t.pdf", tmp_path)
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
