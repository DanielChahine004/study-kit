"""The register report: sentences a pattern can flag for a reader to judge, never a failure.

    python -m studykit register [paper] [--out DIR]   # writes DIR/register-<paper>.md (default report/)

Each detector returns hits (file, line, text): file relative to the repository root, line from 1.
The report lists each hit as `file:line  rule  text`, then a count per rule. A rule leaves the report
when the paper's annex (`report/writing-terms.md`) has a line

    Register off: R4, T8

Detectors that the kit's tests enforce (studykit.testing) live here too, so one reading of the
manuscript serves both; the tests use them, the report does not repeat them.

What is prose: the document body of main.tex and every file it inputs, without comments, math,
\\url, verbatim, TikZ, table bodies, citations, references, labels, facts or file names; each line
keeps its number.

Lexical tics (T1-T10) are found by their own examples' words. Not found: T8 "without a verb" (only
"fewer than five words" is), the general "not X but Y" of T1 (only "It is not X. It is Y." and
"X is not A, it is B" are), and T6's "looks like ... and is not".
"""
import re
import sys
from pathlib import Path

from studykit import config, purpose, reflow

# --- reading a paper -----------------------------------------------------------------------------

DROP_ENVS = ("verbatim", "lstlisting", "tikzpicture", "equation", "align", "gather", "multline", "eqnarray",
             "displaymath", "math", "tabular", "tabularx", "tabular*", "longtable", "comment", "thebibliography")
# commands whose braced arguments are names, not prose: (name, number of {...} arguments dropped)
DROP_CMDS = {"cite": 1, "citep": 1, "citet": 1, "citealp": 1, "citeauthor": 1, "citeyear": 1, "nocite": 1,
             "ref": 1, "eqref": 1, "autoref": 1, "cref": 1, "Cref": 1, "pageref": 1, "label": 1, "fact": 1,
             "claim": 1, "studyfig": 1, "input": 1, "include": 1, "includegraphics": 1, "url": 1, "href": 1,
             "begin": 1, "end": 1, "usepackage": 1, "bibliography": 1, "bibliographystyle": 1, "hyperref": 0,
             "setlength": 2, "vspace": 1, "hspace": 1, "newcommand": 2, "renewcommand": 2, "def": 0,
             "doi": 1, "texttt": 1, "path": 1, "multicolumn": 2, "color": 1, "textcolor": 1}


# commands that print a value or a number: replaced by 0, so a sentence keeps its length
VALUES = {"fact", "ref", "eqref", "autoref", "cref", "Cref", "pageref"}


def _blank(s):
    """s with everything but its newlines removed, so line numbers survive."""
    return "\n" * s.count("\n")


def _group_end(text, i, open_="{", close="}"):
    """The index after the group opening at text[i], nested groups included; len(text) if unclosed."""
    depth, k = 0, i
    while k < len(text):
        c = text[k]
        if c == "\\":
            k += 2
            continue
        depth += 1 if c == open_ else -1 if c == close else 0
        k += 1
        if depth == 0:
            return k
    return len(text)


def drop_commands(text, cmds=DROP_CMDS):
    """text with each \\cmd*[...]{...} in cmds removed (its options and its first n braced groups)."""
    pat = re.compile(r"\\(" + "|".join(sorted(map(re.escape, cmds), key=len, reverse=True)) + r")(?![A-Za-z])\*?")
    out, i = [], 0
    while (m := pat.search(text, i)):
        out.append(text[i:m.start()])
        j, n = m.end(), cmds[m.group(1)]
        while True:
            k = j
            while k < len(text) and text[k] in " \t":
                k += 1
            if k < len(text) and text[k] == "[":
                j = _group_end(text, k, "[", "]")
            elif n and k < len(text) and text[k] == "{":
                j, n = _group_end(text, k), n - 1
            else:
                break
        out.append((" 0" if m.group(1) in VALUES else "") + _blank(text[m.start():j]))
        i = j
    return "".join(out) + text[i:]


def strip_comments(tex):
    return re.sub(r"(?<!\\)%[^\n]*", "", tex)


def _body(tex):
    """tex without comments and with its preamble (if any) blanked, line for line."""
    tex = strip_comments(tex)
    if "\\begin{document}" in tex:
        head, body = tex.split("\\begin{document}", 1)
        tex = _blank(head) + body
    return tex


def prose(tex):
    """The prose of a .tex text, line for line (see the module docstring)."""
    tex = _body(tex)
    for env in DROP_ENVS:
        e = re.escape(env)
        tex = re.sub(rf"\\begin\{{{e}\*?\}}.*?\\end\{{{e}\*?\}}", lambda m: _blank(m.group(0)), tex, flags=re.S)
    tex = re.sub(r"\\\[.*?\\\]|\$\$.*?\$\$", lambda m: _blank(m.group(0)), tex, flags=re.S)
    tex = re.sub(r"\\\(.*?\\\)|(?<!\\)\$.*?(?<!\\)\$", lambda m: " 0" + _blank(m.group(0)), tex, flags=re.S)   # a value
    tex = drop_commands(tex)
    return re.sub(r"\\[;:,!> ]", " ", tex)


def paper_files(paper, cfg):
    """{path relative to the root: raw text} of main.tex and every file it inputs or includes, recursively
    (from the preamble too). A missing file is skipped."""
    root, d = cfg["root"], cfg["root"] / config.paper_dir(paper, cfg)
    out = {}

    def visit(rel):
        f = d / rel
        if not f.is_file():
            f = d / (rel + ".tex")
        key = f.relative_to(root).as_posix() if f.is_file() else None
        if key is None or key in out:
            return
        out[key] = f.read_text(encoding="utf-8")
        for name in re.findall(r"\\(?:input|include)\{([^}#]+)\}", strip_comments(out[key])):
            visit(name)
    for doc in config.documents(paper, cfg):
        visit(doc)
    return out


def body_files(paper, cfg):
    """paper_files without the files only the preamble inputs (generated macros: sources, tables)."""
    files = paper_files(paper, cfg)
    d = config.paper_dir(paper, cfg)
    roots = [f"{d}/{n}" for n in config.documents(paper, cfg) if f"{d}/{n}" in files]
    keep = set(roots)

    def reach(text):
        for name in re.findall(r"\\(?:input|include)\{([^}#]+)\}", strip_comments(text)):
            for k in files:
                if k not in keep and (k.endswith("/" + name) or k.endswith("/" + name + ".tex")):
                    keep.add(k)
                    reach(files[k])
    for r in roots:
        reach(strip_comments(files[r]).split("\\begin{document}")[-1])
    return {k: v for k, v in files.items() if k in keep}


def _hits(files, pattern, flags=0, view=prose):
    """(file, line, the line's text) for each line whose view matches pattern."""
    rx = re.compile(pattern, flags)
    out = []
    for f, raw in files.items():
        for i, line in enumerate(view(raw).split("\n"), 1):
            if (m := rx.search(line)):
                out.append((f, i, _around(line, m.start(), m.end())))
    return out


def _around(line, a, b, width=60):
    """The text of line around [a, b), whitespace squashed, with ... where it is cut."""
    left, right = line[max(0, a - width):a], line[b:b + width]
    return (("..." if a > width else "") + " ".join((left + line[a:b] + right).split())
            + ("..." if b + width < len(line) else ""))


# --- C1: R10 em-dashes ---------------------------------------------------------------------------

def em_dashes(files):
    """R10: an em-dash, `---` or the character, in prose."""
    return _hits(files, r"---|\u2014")


# --- C2: the register rules ----------------------------------------------------------------------

R6_WORDS = ["in hand", "payoff", "builder", "fragile", "destroys", "go dark", "buys", "handful", "audited", "verdict",
            "wins", "loses", "beats", "gains nothing", "gains most", "pays off", "kills", "blows up", "cheap",
            "expensive", "the clearest case", "the obvious example", "sit in", "sits in", "carries", "swept", "for good",
            "run across", "runs across", "runs through"]


def _words(ws):
    return r"\b(?:" + "|".join(re.escape(w).replace(r"\ ", r"\s+") for w in ws) + r")\b"


ABBREV = r"(?<!\bEq)(?<!\bEqs)(?<!\bFig)(?<!\bFigs)(?<!\bRef)(?<!\bRefs)(?<!\bSec)(?<!\be\.g)(?<!\bi\.e)(?<!\bal)(?<!\bvs)(?<!\bcf)(?<!\bNo)(?<!\bapprox)"
# a sentence ends at . ? or ! followed by white space and a capital, a digit or a backslash, or by the end of the paragraph
SENTENCE = re.compile(r".*?(?:" + ABBREV + r"[.?!]+(?=\s+[A-Z0-9\\(]|\s*$)|$)", re.S)


def _sentences(files):
    """(file, line, sentence) for each sentence of prose, at the line it starts on; paragraphs are split
    at blank lines, and the last sentence of each paragraph is marked by a trailing None."""
    out = []
    for f, raw in files.items():
        text, gaps = prose(raw), [not ln.strip() for ln in strip_comments(raw).split("\n")]
        # a paragraph ends at a line blank in the source, not at a display equation the prose view blanked
        text = "\n".join(ln if ln.strip() or gaps[k] else "\x00" for k, ln in enumerate(text.split("\n")))
        for para in re.finditer(r"(?:[^\n]|\n(?!\s*\n))+", text):
            sents = [s for s in SENTENCE.finditer(para.group(0)) if s.group(0).strip()]
            for k, s in enumerate(sents):
                start = para.start() + s.start() + len(s.group(0)) - len(s.group(0).lstrip())
                out.append((f, text.count("\n", 0, start) + 1, " ".join(s.group(0).replace("\x00", " ").split()),
                            k == len(sents) - 1))
    return out


def _sentence_hits(files, test):
    return [(f, i, s[:160]) for f, i, s, last in _sentences(files) if test(s, last)]


TICS = {
    "T2": r"\bthe \w+ that answers\b|\bthe one that matters\b|\bthe key result\b|\bthe crucial point\b|\bwhat decides\b",
    "T3": r"\b(?:median|mean|bound|table|figure|data)s?\s+(?:hides?|hid|reveals?|revealed|tells?|told|masks?|masked|admits?|admitted)\b",
    "T7": r"\bthe obvious reading\b|\bthe natural interpretation\b|\bone might think\b|\bit is tempting to\b|\band it is wrong\b",
    "T9": r"\bwearing\b|\bcostume\b|\bin disguise\b|\bmasquerading\b|\bdressed as\b|\bin the guise of\b|\bunder the hood\b",
    "T10": r"^(?:The short answer|The answer|The point|The catch|The upshot|The takeaway|In short)\b",
}


L6_WORDS = ["minimised", "minimized", "maximised", "maximized", "approximately", "utilise", "utilize", "utilised",
            "utilized", "in order to", "a reduction of"]
FLOW = {   # sentence-flow rules a pattern can point at (L1-L13 in the rules); each hit is for a reader to judge
    "L2": r"\d[\d.]*\s*%?\s*,\s*\d[\d.]*\s*%?\s*,\s*\d[\d.]*\s*%?\s*,?\s*(?:and|or)\s+\d",
    "L6": _words(L6_WORDS),
    "L9": r"\bresults? in an?\b|\bresulted in an?\b|\bthe introduction of\b|\ban? (?:reduction|increase|decrease) (?:in|of)\b"
          r"|\bleads? to an? (?:increase|decrease|reduction)\b|\bis observed\b",
    "L10": r"\b\d+(?:\.\d+)?(?:\s*(?:to|-+)\s*\d+(?:\.\d+)?)?\s+times\s+(?:above|below|higher|lower|larger|smaller|greater)\b",
    "L12": r"\b(?:Figures?|Figs?\.|Tables?)\W+\w+\W*\s+(?:shows?|presents?|illustrates?|demonstrates?)\b|\b[Aa]s shown in\b",
}


def flow_hits(files):
    """{rule id: hits} for the sentence-flow rules a pattern can point at: L2 (a list of four or more
    numbers), L6 (formal words), L9 (a noun doing a verb's work), L10 (a difference as a ratio) and L12
    (the figure before the finding). L1 has no check: a count of numbers does not tell one finding from
    three (the user's own pick carried six numbers in one finding)."""
    h = {}
    for rule, pat in FLOW.items():
        h[rule] = _sentence_hits(files, lambda s, last, rx=re.compile(pat, re.I): rx.search(s))
    return h


def register_hits(files):
    """{rule id: hits} for R1, R4, R5, R6, the sentence-flow rules a pattern can point at and the lexical tics of T1-T10."""
    h = {
        "R1": _hits(files, r"\bI\b|\b[Tt]he present work\b|\b[Tt]he authors\b"),
        "R4": _hits(files, r":"),
        "R5": _hits(files, r";"),
        "R6": _hits(files, _words(R6_WORDS), re.I),
        "T1": _hits(files, r"\bIt is not\b[^.]*\.\s*It is\b|\bis not [^.,]+, it is\b"),
    }
    for rule, pat in TICS.items():
        h[rule] = _sentence_hits(files, lambda s, last, rx=re.compile(pat, re.I if rule != "T10" else 0): rx.search(s))
    h.update(flow_hits(files))
    h["T4"] = _sentence_hits(files, lambda s, last: re.search(r"\b(?:is|does) not\.$", s))
    h["T5"] = [(f, i, t) for f, i, t in headings(files)
               if re.match(r"[\"'`]|(?:What|Why|How|The one|When)\b", t) or t.rstrip().endswith("?")]
    h["T6"] = _sentence_hits(files, lambda s, last: last and re.search(r"\bthe kind of\b|\bis what\b|\band that is\b", s, re.I))
    h["T8"] = _sentence_hits(files, lambda s, last: not s.startswith("\\")      # an item, caption, heading or note
                             and 0 < len(re.findall(r"[A-Za-z0-9]+", re.sub(r"\\[A-Za-z]+", " ", s))) < 5
                             and s.endswith((".", "?", "!")))
    return {k: v for k, v in sorted(h.items(), key=lambda kv: (kv[0][0], int(kv[0][1:])))}


def headings(files):
    """(file, line, heading text) for each \\section, \\subsection, \\subsubsection and \\paragraph."""
    out = []
    for f, raw in files.items():
        text = strip_comments(raw)
        for m in re.finditer(r"\\(?:sub)*section\*?\{|\\paragraph\*?\{", text):
            end = _group_end(text, m.end() - 1)
            out.append((f, text.count("\n", 0, m.start()) + 1, " ".join(text[m.end():end - 1].split())))
    return out


# --- a divided section without an opening ------------------------------------------------------------

def _in_order(paper, cfg):
    """(file, line, text) for each body line of the paper's documents in reading order, \\input and \\include
    followed (tables/ files only fill floats and are left out)."""
    files = paper_files(paper, cfg)
    d = config.paper_dir(paper, cfg)

    def walk(key, text):
        for i, line in enumerate(text.split("\n"), 1):
            pos = 0
            for m in re.finditer(r"\\(?:input|include)\{([^}#]+)\}", line):
                yield key, i, line[pos:m.start()]
                pos, name = m.end(), m.group(1)
                if not name.startswith("tables/"):
                    sub = next((k for k in (f"{d}/{name}", f"{d}/{name}.tex") if k in files), None)
                    if sub:                       # a missing file fails the build, not this check
                        yield from walk(sub, _body(files[sub]))
            yield key, i, line[pos:]

    for name in config.documents(paper, cfg):
        text = _body(files[f"{d}/{name}"]).split("\\end{document}")[0]
        yield from walk(f"{d}/{name}", text)
        yield name, 0, "\\end{document}"


def sections_without_opening(paper, cfg):
    """(file, line, heading line) for each \\section with three or more \\subsections and no prose paragraph
    before the first (rule R2). A paragraph is what studykit.purpose counts as one."""
    out, head, opening, subs = [], None, [], 0

    def close():
        if head and subs >= 3 and not purpose._blocks("\n".join(opening)):
            out.append(head)

    for f, i, text in _in_order(paper, cfg):
        for part in re.split(r"(?=\\(?:sub)?section\*?\s*[\[{]|\\bibliography\{|\\end\{document\})", text):
            if re.match(r"\\section\*?\s*[\[{]", part):
                close()
                k = part.index("{")
                end = _group_end(part, k)
                head, opening, subs = (f, i, " ".join(part[:end].split())), [], 0
                part = part[end:]
            elif re.match(r"\\(?:bibliography\{|end\{document\})", part):
                close()
                head = None
            elif re.match(r"\\subsection\*?\s*[\[{]", part):
                subs += 1
            if not subs:
                opening.append(part)
    close()
    return out


# --- sentence length ---------------------------------------------------------------------------------

LONG_SENTENCE = 60


def long_sentences(files, limit=LONG_SENTENCE):
    """(file, line, words, start of the sentence) for each sentence of prose over `limit` words; a formula or
    a printed value counts as one word, a command or citation as none."""
    out = []
    for f, i, s, _ in _sentences(files):
        n = sum(1 for w in re.sub(r"\\[A-Za-z]+\*?(?:\{[^{}]*\})?", " ", s).split() if re.search(r"[A-Za-z0-9]", w))
        if n > limit:
            out.append((f, i, n, s[:160]))
    return out


# --- self-citation -----------------------------------------------------------------------------------

def _surname(name):
    """The surname of one BibTeX name: "Last, First" or "First von Last"; a braced group is one word."""
    name = name.strip()
    if "," in name:
        return name.split(",")[0]
    words = re.findall(r"(?:\{[^{}]*\}|[^\s{}])+", name)
    return words[-1] if words else ""


def _bib_surnames(bib):
    """{key: {surnames as studykit.references.plain writes them}} of a .bib text."""
    from studykit.references import plain
    out = {}
    for m in re.finditer(r"@\w+\s*\{\s*([^,\s]+)\s*,", bib):
        body = bib[m.start():_group_end(bib, bib.index("{", m.start()))]
        a = re.search(r"\bauthor\s*=\s*([{\"])", body)
        names = ""
        if a:
            k = a.start(1)
            names = body[k + 1:_group_end(body, k) - 1] if a.group(1) == "{" else body[k + 1:body.index('"', k + 1)]
        out[m.group(1)] = {plain(_surname(n)) for n in re.split(r"\s+and\s+", " ".join(names.split())) if n}
    return out


CITE_OR_CLAIM = re.compile(r"\\(?:(cite(?!style)[a-zA-Z]*)\*?|(claim))(?:\[[^\]]*\])*\{([^}]*)\}")


def self_citations(paper, cfg):
    """(file, line, command) for each citation command (a \\claim prints one) whose keys all have an author
    in kit.toml [checks] own_authors; None when that list is not set."""
    own = cfg["checks"]["own_authors"]
    if not own:
        return None
    from studykit.references import plain
    own = {plain(n) for n in own}
    bibfile = cfg["root"] / config.paper_dir(paper, cfg) / "references.bib"
    bib, out = None, []
    for f, raw in body_files(paper, cfg).items():
        for i, line in enumerate(_body(raw).split("\n"), 1):
            for m in CITE_OR_CLAIM.finditer(line):
                keys = [k.strip().split("/")[0] if m.group(2) else k.strip() for k in m.group(3).split(",") if k.strip()]
                if not keys or m.group(1) == "citeauthor" or "#" in m.group(3):
                    continue
                if bib is None:
                    bib = _bib_surnames(bibfile.read_text(encoding="utf-8"))
                missing = [k for k in keys if k not in bib]
                if missing:
                    raise ValueError(f"{f}:{i}: {', '.join(missing)} cited but not in {bibfile}")
                if all(bib[k] & own for k in keys):
                    out.append((f, i, m.group(0)))
    return out


# --- C5: current, not history --------------------------------------------------------------------

def history(files):
    """Paper states current, not history: wording that tells how the study got here."""
    return _hits(files, r"\boriginally\b|\brepeated with\b|\ban earlier (?:run|fit|version)\b|\bpreviously (?:ran|took)\b", re.I)


# --- C3: one line per paragraph ------------------------------------------------------------------

def reflow_changes(paths, root):
    """(file, line, text) at the first line reflow would join, for each file reflow would change."""
    out = []
    for p in map(Path, paths):
        text = p.read_text(encoding="utf-8")
        old, new = text.split("\n"), reflow.reflow(text).split("\n")
        if old != new:
            i = next(k for k in range(len(old)) if k >= len(new) or old[k] != new[k])
            out.append((p.relative_to(root).as_posix(), i + 1, " ".join(old[i].split())[:160]))
    return out


# --- C4: the brief -------------------------------------------------------------------------------

BRIEF_PLACEHOLDER = "What this study is for, in a paragraph."


def brief_unwritten(root):
    """[(report/brief.md, 1, why)] when results/ holds a file and the brief is missing or still the template's."""
    root = Path(root)
    res = root / "results"
    if not (res.is_dir() and any(f.is_file() for f in res.rglob("*"))):
        return []
    f = root / "report" / "brief.md"
    if not f.is_file():
        return [("report/brief.md", 1, "missing, though results/ holds results")]
    if BRIEF_PLACEHOLDER in f.read_text(encoding="utf-8"):
        return [("report/brief.md", 1, "still the template's placeholder: " + BRIEF_PLACEHOLDER)]
    return []


# --- C6: LaTeX house style -----------------------------------------------------------------------

def float_here(files):
    """A figure or table placed with h (or H): it strands the float mid-paragraph."""
    return _hits(files, r"\\begin\{(?:figure|table)\*?\}\s*\[[^\]]*[hH][^\]]*\]", view=strip_comments)


def caption_above_tabularx(files):
    """A \\caption before \\end{tabularx} in the same table: captions go below the content."""
    out = []
    for f, raw in files.items():
        text = strip_comments(raw)
        for m in re.finditer(r"\\begin\{(table\*?)\}.*?\\end\{\1\}", text, re.S):
            body, end = m.group(0), m.group(0).find("\\end{tabularx}")
            cap = body.find("\\caption")
            if end >= 0 and 0 <= cap < end:
                i = text.count("\n", 0, m.start() + cap) + 1
                out.append((f, i, " ".join(raw.split("\n")[i - 1].split())[:160]))
    return out


def ref_without_tie(files):
    """\\ref, \\eqref or \\autoref after a word and a space ("Table \\ref"), or at a line start: the number can break
    from its noun. A ~, "~(", a comma, "--" or "and", "or", "to" before it (a list or a range) is not a hit."""
    return _hits(files, r"(?:^\s*|[A-Za-z.]|(?<!~)\b(?!and\b|or\b|to\b)[A-Za-z.]+\s+)\\(?:ref|eqref|autoref)\{", view=_body)


def section_without_label(files):
    """A numbered \\section whose next line (or its own line) has no \\label{sec:...}."""
    out = []
    for f, raw in files.items():
        lines = strip_comments(raw).split("\n")
        for i, line in enumerate(lines):
            if re.search(r"\\section\{", line):
                nxt = lines[i + 1] if i + 1 < len(lines) else ""
                if not (re.match(r"\s*\\label\{sec:", nxt) or re.search(r"\\section\{.*\\label\{sec:", line)):
                    out.append((f, i + 1, " ".join(raw.split("\n")[i].split())[:160]))
    return out


def missing_root_line(files):
    """A .tex file main.tex inputs whose first line is not `% !TeX root = ...`; a file whose first line says it is
    generated is its generator's business and is skipped."""
    out = []
    for f, raw in list(files.items())[1:]:
        if "\\documentclass" in raw:     # a document's own root file
            continue
        first = raw.split("\n", 1)[0]
        if not re.match(r"%\s*!TeX root\s*=", first, re.I) and not re.match(r"%.*\bgenerated\b", first, re.I):
            out.append((f, 1, first[:160]))
    return out


# --- the report ----------------------------------------------------------------------------------

def overrides(root):
    """Rule ids the annex takes out of the report: `Register off: R4, T8` lines in report/writing-terms.md."""
    f = Path(root) / "report" / "writing-terms.md"
    if not f.is_file():
        return set()
    return {i for line in re.findall(r"^Register off:(.*)$", f.read_text(encoding="utf-8"), re.M)
            for i in re.findall(r"[A-Z]+\d+", line)}


# Detectors with true hits on the papers that use the kit when they were written (1.13.0): reported, not tested,
# so no paper's suite breaks at its next kit sync. Each takes (paper, cfg).
REPORT_ONLY = {
    "Input file without a `% !TeX root` first line": lambda p, cfg: missing_root_line(paper_files(p, cfg)),
    "The brief is unwritten though results/ holds results": lambda p, cfg: brief_unwritten(cfg["root"]),
}


def report(paper, cfg=None):
    """The register report of one paper, as Markdown."""
    cfg = cfg or config.load()
    root = cfg["root"]
    files = body_files(paper, cfg)
    off = overrides(root)
    hits = {r: h for r, h in register_hits(files).items() if r not in off}
    lines = [f"# Register report: {paper}", "",
             "Sentences a pattern flagged for a reader to judge; none is a failure. Each line is `file:line  rule  text`.",
             f"Rules the annex takes out (`Register off:` in report/writing-terms.md): {', '.join(sorted(off)) or 'none'}.", ""]
    for rule, h in hits.items():
        lines += [f"## {rule}", ""] + [f"    {f}:{i}  {rule}  {t}" for f, i, t in h] + ([""] if h else ["    none", ""])
    lines += ["## Count per rule", ""] + [f"- {rule}: {len(h)}" for rule, h in hits.items()] + [""]
    lines += ["## Current, not history", ""]
    h = history(files)
    lines += [f"    {f}:{i}  {t}" for f, i, t in h] or ["    none"]
    for title, fn in REPORT_ONLY.items():
        h = fn(paper, cfg)
        lines += ["", f"## {title}", ""] + ([f"    {f}:{i}  {t}" for f, i, t in h] or ["    none"])
    lines += ["", f"## Sentence over {LONG_SENTENCE} words", ""]
    h = long_sentences(files)
    lines += [f"    {f}:{i}  {n} words  {t}" for f, i, n, t in h] or ["    none"]
    lines += ["", f"Count: {len(h)}", "", "## Citation of own papers only", ""]
    h = self_citations(paper, cfg)
    if h is None:
        lines += ["    not checked: kit.toml [checks] own_authors is not set"]
    else:
        lines += [f"    {f}:{i}  {t}" for f, i, t in h] or ["    none"]
    lines += ["", "## Justification planned in the Method", ""] + _method_lines(paper, cfg)
    return "\n".join(lines) + "\n"


def _method_lines(paper, cfg):
    name = cfg["papers"][paper].get("purpose")
    if name is False or not cfg["checks"]["purpose_plan"]:
        return ["    not checked: the paper has no purpose plan (kit.toml)"]
    name = name or f"report/purpose-{paper}.md"
    f = cfg["root"] / name
    if not f.is_file():
        return [f"    not checked: {name} does not exist"]
    h = purpose.method_justifications(f.read_text(encoding="utf-8"))
    if not h:
        return ["    none"]
    return [f"    {name}:{i}  {t}" for i, t in h] + ["", f"Note: {purpose.METHOD_NOTE}."]


def main(args):
    out = None
    if "--out" in args:
        k = args.index("--out")
        out, args = Path(args[k + 1]), args[:k] + args[k + 2:]
    cfg = config.load()
    papers = args or sorted(cfg["papers"])
    out = out or cfg["root"] / "report"
    out.mkdir(parents=True, exist_ok=True)
    for p in papers:
        if p not in cfg["papers"]:
            sys.exit(f"no paper {p!r} in kit.toml (papers: {', '.join(sorted(cfg['papers']))})")
        f = out / f"register-{p}.md"
        f.write_text(report(p, cfg), encoding="utf-8")
        print(f"wrote {f}")
