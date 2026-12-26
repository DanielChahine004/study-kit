r"""Checks added after a supervisor's review of a paper written under the kit. Each fails on a short
fixture of the fault's shape and passes on the corrected form. Fixtures are written for these tests."""
from pathlib import Path

import pytest

from studykit import config, purpose, register, rules, testing, wording


def repo(tmp_path: Path, files: dict[str, str], toml: str = "[papers.paper]\n") -> dict:
    """Write a kit repository of these files and load its config."""
    (tmp_path / "kit.toml").write_text(toml)
    for name, text in files.items():
        f = tmp_path / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text)
    return config.load(tmp_path)


def doc(body: str) -> str:
    """body inside a minimal LaTeX document; body starts on line 3."""
    return "\\documentclass{article}\n\\begin{document}\n" + body + "\n\\end{document}\n"


def kit_test(monkeypatch: pytest.MonkeyPatch, cfg: dict, name: str) -> None:
    """Run the kit test `name` on the fixture repository."""
    monkeypatch.setattr(testing, "ROOT", cfg["root"])
    monkeypatch.setattr(testing, "_CFG", cfg)
    getattr(testing, name)("paper")


# --- 1: floats placed with h -------------------------------------------------------------------

@pytest.mark.parametrize("opt", ["[H]", "[h]", "[htp]"])
def test_a_float_placed_here_fails(tmp_path, monkeypatch, opt):
    cfg = repo(tmp_path, {"paper/main.tex": doc(f"\\input{{sections/a}}"),
                          "paper/sections/a.tex": f"Text.\n\\begin{{figure}}{opt}\n\\end{{figure}}\n"})
    with pytest.raises(AssertionError) as e:
        kit_test(monkeypatch, cfg, "test_no_float_is_placed_with_h")
    assert "paper/sections/a.tex:2:" in str(e.value) and "[tbp]" in str(e.value)


def test_a_floating_figure_passes(tmp_path, monkeypatch):
    cfg = repo(tmp_path, {"paper/main.tex": doc("\\begin{figure}[tbp]\n\\end{figure}\n\\begin{table}\n\\end{table}")})
    kit_test(monkeypatch, cfg, "test_no_float_is_placed_with_h")


def test_floats_left_the_report(tmp_path):
    cfg = repo(tmp_path, {"paper/main.tex": doc("Text.")})
    assert "Float placed with h" not in register.report("paper", cfg)


# --- 2: a joined word an edit brought in ---------------------------------------------------------

def edit(tex: str, new_words: list[str]) -> wording.Edit:
    """An intact entry of an edits report."""
    return {"intact": True, "file": "paper/main.tex", "line": 3, "tex": tex, "new_words": new_words}


SENT = "The crystal is read through an opticalcoupling layer."


def test_the_papers_own_copy_of_an_edit_does_not_make_the_word_known():
    hits = wording.joined_words([edit(SENT, ["opticalcoupling"])], own_text=SENT)
    assert hits == [("paper/main.tex", 3, "'opticalcoupling' is not a word; it splits into 'optical coupling'")]


def test_a_word_the_paper_held_before_the_edit_is_known():
    assert wording.joined_words([edit(SENT, ["layer"])], own_text=SENT) == []


def test_the_corrected_sentence_passes():
    s = "The crystal is read through an optical coupling layer."
    assert wording.joined_words([edit(s, ["coupling"])], own_text=s) == []


def test_an_edits_file_without_new_words_is_refused():
    old = edit(SENT, [])
    del old["new_words"]
    with pytest.raises(ValueError, match="python -m studykit edits"):
        wording.joined_words([old], own_text=SENT)


# --- 3: a section with three subsections and no opening -------------------------------------------

SUBS = "".join(f"\\subsection{{Part {i}}}\nProse of part {i}.\n\n" for i in "ABC")


def opening_files(opening: str, subs: str = SUBS) -> dict[str, str]:
    """A paper whose Method has `opening` before its subsections."""
    return {"paper/main.tex": doc("\\input{sections/method}\n\\section{Results}\n\\label{sec:r}\nProse."),
            "paper/sections/method.tex": f"\\section{{Method}}\n\\label{{sec:m}}\n{opening}\n{subs}"}


def test_a_section_opening_straight_on_a_subsection_fails(tmp_path, monkeypatch):
    cfg = repo(tmp_path, opening_files("% no opening yet\n\\FloatBarrier"))
    with pytest.raises(AssertionError) as e:
        kit_test(monkeypatch, cfg, "test_a_divided_section_opens_with_a_paragraph")
    assert "paper/sections/method.tex:1:" in str(e.value)


def test_an_opening_paragraph_passes(tmp_path, monkeypatch):
    cfg = repo(tmp_path, opening_files("The model comes first, then the detector and the metric.\n"))
    kit_test(monkeypatch, cfg, "test_a_divided_section_opens_with_a_paragraph")


def test_two_subsections_need_no_opening(tmp_path, monkeypatch):
    cfg = repo(tmp_path, opening_files("", subs="\\subsection{A}\nX.\n\n\\subsection{B}\nY.\n"))
    kit_test(monkeypatch, cfg, "test_a_divided_section_opens_with_a_paragraph")


def test_subsections_in_other_files_are_counted(tmp_path):
    cfg = repo(tmp_path, {"paper/main.tex": doc("\\section{Method}\n\\input{sections/a}\n\\input{sections/b}\n\\input{sections/c}"),
                          **{f"paper/sections/{m}.tex": f"\\subsection{{{m}}}\nProse.\n" for m in "abc"}})
    assert [(f, i) for f, i, _ in register.sections_without_opening("paper", cfg)] == [("paper/main.tex", 3)]


def test_rule_r2_allows_the_opening():
    text = " ".join(rules.group("Register").split())
    assert ("A section with three or more subsections opens with one short paragraph saying what it does "
            "and in what order. Elsewhere, no roadmap sentences.") in text


# --- 4: sentence length ---------------------------------------------------------------------------

def test_a_sentence_over_sixty_words_is_reported(tmp_path):
    long = "The run " + "and the run " * 20 + "ends."          # 2 + 60 + 1 = 63 words
    cfg = repo(tmp_path, {"paper/main.tex": doc("Short.\n\n" + long)})
    assert [(f, i, n) for f, i, n, _ in register.long_sentences(register.body_files("paper", cfg))] == [("paper/main.tex", 5, 63)]
    assert "paper/main.tex:5  63 words" in register.report("paper", cfg)


def test_sixty_words_pass(tmp_path):
    cfg = repo(tmp_path, {"paper/main.tex": doc("The " + "run " * 59 + "\n\n" + "Short.")})
    assert register.long_sentences(register.body_files("paper", cfg)) == []


# --- 5: informal words ----------------------------------------------------------------------------

@pytest.mark.parametrize("s", ["The sensors sit in a plate.", "The sensor sits in a plate.", "The light carries the depth.",
                               "The index was swept.", "The photon is lost for good.", "The values run across the crystal.",
                               "The trend runs across sizes.", "The fibre runs through the slab."])
def test_informal_words_are_reported(s):
    assert len(register.register_hits({"a.tex": s})["R6"]) == 1


def test_plain_words_are_not():
    assert register.register_hits({"a.tex": "The sensors are embedded in a plate and the index varies."})["R6"] == []


# --- 6: self-citation -----------------------------------------------------------------------------

BIB = """@article{Ours2020a, title={T}, author = {Sample, Ada and Other, Bo}, year={2020}}
@article{Ours2021b,
  author = {Eve {van Test} and {Example Collaboration}},
  year = {2021}}
@article{Theirs2019, author={Stranger, Cy}, year={2019}}
"""
OWN = '[checks]\nown_authors = ["Sample", "van Test"]\n\n[papers.paper]\n'


def test_a_citation_of_only_own_papers_is_reported(tmp_path):
    cfg = repo(tmp_path, {"paper/main.tex": doc("Known~\\citep{Ours2020a, Ours2021b}.\nClaimed \\claim{Ours2021b/n1}."),
                          "paper/references.bib": BIB}, OWN)
    hits = register.self_citations("paper", cfg)
    assert [(f, i) for f, i, _ in hits] == [("paper/main.tex", 3), ("paper/main.tex", 4)]
    assert "paper/main.tex:3" in register.report("paper", cfg)


def test_a_citation_with_an_outside_paper_passes(tmp_path):
    cfg = repo(tmp_path, {"paper/main.tex": doc("Known~\\citep{Ours2020a,Theirs2019} \\claim*{Ours2020a/x}."),
                          "paper/references.bib": BIB}, OWN)
    assert register.self_citations("paper", cfg) == []


def test_without_own_authors_the_report_says_so_once(tmp_path):
    cfg = repo(tmp_path, {"paper/main.tex": doc("Known~\\citep{Ours2020a}.")})
    assert register.self_citations("paper", cfg) is None
    assert register.report("paper", cfg).count("own_authors is not set") == 1


def test_a_cited_key_the_bibliography_lacks_is_an_error(tmp_path):
    cfg = repo(tmp_path, {"paper/main.tex": doc("Known~\\citep{Nobody2000}."), "paper/references.bib": BIB}, OWN)
    with pytest.raises(ValueError, match="Nobody2000"):
        register.self_citations("paper", cfg)


# --- 7: a justification planned into the Method ----------------------------------------------------

PLAN = """# Purpose plan: paper

Claim: c

## Introduction
Job: says why
1. Gives the reason for the study.

## Materials and Method
Job: describes the run so the reason is clear
1. Gives the reason for the absorbing wrap.
2. Explains the cone, so later results
   are understood.
   - justifies the cut
3. States the reasonable range of the index.
"""


def test_justifications_under_method_are_listed():
    assert [i for i, _ in purpose.method_justifications(PLAN)] == [11, 13, 14]


def test_a_method_that_only_states_passes():
    assert purpose.method_justifications("## Method\nJob: j\n1. States the wrap.\n") == []


def test_the_report_carries_the_note(tmp_path):
    cfg = repo(tmp_path, {"paper/main.tex": doc("Text."), "report/purpose-paper.md": PLAN})
    out = register.report("paper", cfg)
    assert "report/purpose-paper.md:11" in out
    assert "a justification belongs in the Discussion unless the reader needs it to follow the method" in out


def test_no_plan_is_said(tmp_path):
    cfg = repo(tmp_path, {"paper/main.tex": doc("Text.")})
    assert "not checked: report/purpose-paper.md does not exist" in register.report("paper", cfg)


# --- 8: rules text --------------------------------------------------------------------------------

def test_the_rules_hold_the_scope_line_and_the_reviewer_questions():
    core = " ".join(rules.core().split())
    assert "In a paper, one meaning outranks fewest words: keep the link words, the full noun and the reason." in core
    q = " ".join(rules.sections()["Reviewer questions"].split())
    assert all(x in q for x in ("Q1.", "Q2.", "Q3.", "physicist outside this project", "averaged over what",
                                "If this sentence were deleted"))


def test_a_word_listed_in_kit_toml_is_not_joined(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A real word the dictionary lacks passes once [checks] joined_words_ok lists it."""
    import json
    s = "The pointwise bound is shown."                        # "point wise"
    report = json.dumps({"edits": [edit(s, ["pointwise"])]})
    files = {"paper/main.tex": doc(s), "report/edits-paper.json": report}
    with pytest.raises(AssertionError, match="pointwise"):
        kit_test(monkeypatch, repo(tmp_path, files), "test_others_edits_hold_no_joined_word_or_broken_decade")
    cfg = repo(tmp_path, files, '[checks]\njoined_words_ok = ["Pointwise"]\n\n[papers.paper]\n')
    kit_test(monkeypatch, cfg, "test_others_edits_hold_no_joined_word_or_broken_decade")
