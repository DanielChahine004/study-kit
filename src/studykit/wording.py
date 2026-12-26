"""Two wording checks, as plain functions (the tests in studykit.testing call them).

Sentence-opening pronoun (rule R14). A sentence that starts with "It" or "They" is flagged, and so is
one that starts with "This", "These", "That" or "Those" when the next word is not a noun. Without a
tagger, "not a noun" means: the next word is in VERBS (or an adverb in ADVERBS), or ends in one of
VERB_ENDINGS. A number or a value (printed as 0 in the prose view) after the pronoun is not a verb.
Fixed phrases are exempt through kit.toml `[checks] pronoun_opening_ok = ["It follows that", ...]`:
a sentence that starts with one of them is not flagged.

Joined and broken words in others' Overleaf edits. For each sentence that report/edits-<paper>.json
lists as still `intact` (its `new_words`, the words the paper did not hold before the edit, never count as the
paper's own): (a) a token that is not a word but splits into two words ("whiledepth" ->
"while depth"), and (b) a three-digit decade ("199s"). Words are those of the `pyspellchecker`
package's list plus every word the paper's own text uses; LaTeX commands, citation keys and math are
dropped first (register.prose); a token with a capital after its first letter or a digit is not
checked.
"""
import re
from collections.abc import Sequence
from typing import TypedDict

from studykit import register

VERBS = frozenset("""is are was were be been being am has have had having do does did done doing can could may might
must shall should will would cannot gives give gave shows show showed shown means mean meant makes make made holds 
held costs lets leaves leave left needs needed takes take took requires require requires provides provide
produces produce yields yield remains remain remained follows follow followed depends depend explains explain
suggests suggest implies imply indicates indicate matters applies fits works occurs occur
happens happen reflects reflect reduces reduce increases raises raise lowers lower 
grows grow falls rises helps allows allow enables enable permits permit determines determine
sees see seems seem appears appear becomes become gets get goes go lies stands comes come keeps 
leads contains contain includes include covers ensures ensure avoids avoid""".split())
# words that are verbs and nouns both are left out (result, set, change, limit, work, fit, rise, fall, help, hold, keep)
ADVERBS = frozenset("also then thus only not just still already again never often always rarely nearly".split())
VERB_ENDINGS = ("ed", "izes", "ises", "ifies", "ates")
_OPEN = re.compile(r"^(?:\\[A-Za-z]+\*?\s*)*([A-Za-z]+)\s+([A-Za-z0-9]+)?")


def pronoun_openers(sentences, ok=()):
    """[(file, line, first words)] for each (file, line, sentence) that opens with a pronoun the rule flags."""
    out = []
    for f, i, s in sentences:
        m = _OPEN.match(s)
        if not m or any(s.startswith(p) for p in ok):
            continue
        first, nxt = m.group(1), (m.group(2) or "").lower()
        plural = first in ("These", "Those")       # "These results": a plural pronoun takes the bare verb, so an s-form is a noun
        verb = nxt in ADVERBS or nxt.endswith(VERB_ENDINGS) or (nxt in VERBS and not (plural and nxt.endswith("s")))
        if first in ("It", "They") or (first in ("This", "These", "That", "Those") and verb):
            out.append((f, i, " ".join(s.split()[:4])))
    return out


# --- joined and broken words ---------------------------------------------------------------------

SHORT = frozenset("a an as at be by do go he if in is it me my no of on or so to up us we".split())
DECADE = re.compile(r"(?<![\w.])(?:1[5-9]\d|20\d)s\b")
_TOKEN = re.compile(r"[A-Za-z]+")


def _speller():
    try:
        from spellchecker import SpellChecker
    except ImportError as e:
        raise RuntimeError("the joined-word check needs the `pyspellchecker` package (a study-kit dependency): "
                           "install it into this environment") from e
    return SpellChecker()


def words_of(text):
    """The lower-case words of text's prose view (no commands, citations, math)."""
    return {w.lower() for w in _TOKEN.findall(register.prose(text))}


def split_of(token, known):
    """'while depth' when token is not a known word but is two known words joined, else None.
    A part under three letters must be a function word (SHORT)."""
    t = token.lower()
    if t in known:
        return None
    for k in range(2, len(t) - 1):
        a, b = t[:k], t[k:]
        if all(p in known and (len(p) >= 3 or p in SHORT) for p in (a, b)):
            return f"{token[:k]} {token[k:]}"
    return None


class Edit(TypedDict):
    """One entry of report/edits-<paper>.json, as far as this check reads it."""
    intact: bool
    file: str
    line: int
    tex: str
    new_words: list[str]      # lower-case words of the sentence that the text before the edit did not hold


def joined_words(edits: Sequence[Edit], own_text: str, ok: Sequence[str] = ()) -> list[tuple[str, int, str]]:
    """[(file, line, message)] for each intact edit with a joined word or a three-digit decade.
    A word is known if it is in the dictionary, or in the paper's own text (own_text) and not one the edit
    brought in: a pulled joined word is in the paper too. `ok` lists words the dictionary lacks (any case)."""
    sp = _speller()
    dictionary = set(sp.word_frequency.dictionary)
    own = words_of(own_text)
    out = []
    for e in edits:
        if not e["intact"]:
            continue
        if "new_words" not in e:
            raise ValueError("the edits report was written by an older study-kit and holds no new_words: "
                             "run `python -m studykit edits <paper>` and commit it")
        known = dictionary | {w.lower() for w in ok} | (own - set(e["new_words"]))
        where = (e["file"], e["line"])
        text = register.prose(e["tex"])
        text = re.sub(r"\\[A-Za-z]+\*?", " ", text)
        for m in DECADE.finditer(text):
            out.append((*where, f"'{m.group(0)}' is a decade written with three digits"))
        for tok in _TOKEN.findall(text):
            if tok[1:].lower() != tok[1:] or len(tok) < 5:
                continue                      # an acronym or a name with a capital inside; too short to be two words
            if (s := split_of(tok, known)):
                out.append((*where, f"'{tok}' is not a word; it splits into '{s}'"))
    return out
