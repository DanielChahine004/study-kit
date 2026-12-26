"""R14 and the joined-word check: each fails on the sentences it was written for (from others' Overleaf edits)."""
import pytest

from studykit import wording


def opens(*sentences, ok=()):
    return wording.pronoun_openers([("a.tex", 1, s) for s in sentences], ok)


def test_it_costs_is_flagged():
    s = "It costs energy resolution, so the gain holds only where each event's light yield is known."
    assert opens(s) == [("a.tex", 1, "It costs energy resolution,")]


@pytest.mark.parametrize("s", ["They differ.", "This is the case.", "These show the gain.", "That means no gain.",
                               "Those were the runs.", "This also holds.", "This reduced the gain."])
def test_pronoun_then_verb_is_flagged(s):
    assert len(opens(s)) == 1


@pytest.mark.parametrize("s", ["This paper quantifies the gain.", "These results hold.", "That optimum is 5 mm.",
                               "Those crystals scatter.", "This 0 is a value.", "Scattering costs resolution."])
def test_pronoun_then_noun_passes(s):
    assert opens(s) == []


def test_listed_phrase_is_exempt():
    assert opens("It follows that x holds.", ok=["It follows that"]) == []


def edit(tex, intact=True):
    return {"intact": intact, "file": "p/main.tex", "line": 7, "tex": tex, "new_words": []}


def joined(*tex):
    return wording.joined_words([edit(t) for t in tex], own_text="the crystal depth")


def test_joined_words_are_split():
    hits = joined("The depth resolution reached 1.6 mm FWHM whiledepth was estimated.")
    assert hits == [("p/main.tex", 7, "'whiledepth' is not a word; it splits into 'while depth'")]


def test_three_digit_decade_is_flagged():
    hits = joined("The method dates from the 199s.")
    assert hits == [("p/main.tex", 7, "'199s' is a decade written with three digits")]


def test_clean_sentence_and_commands_pass():
    assert joined(r"The \textbf{crystal} reached \fact{x} mm~\cite{whiledepth}, with $whiledepth$ aside.") == []


def test_word_of_the_paper_is_known():
    assert wording.joined_words([edit("The Geantfour run.")], own_text="Geantfour") == []


def test_replaced_sentence_is_ignored():
    assert wording.joined_words([edit("whiledepth", intact=False)], "") == []


def test_missing_package_names_it(monkeypatch):
    import sys
    monkeypatch.setitem(sys.modules, "spellchecker", None)
    with pytest.raises(RuntimeError, match="pyspellchecker"):
        wording.joined_words([], "")
