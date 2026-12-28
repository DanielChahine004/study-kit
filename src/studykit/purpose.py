"""The purpose plan (writing rules W1-W7): reading it, counting a manuscript's paragraphs, checking the two agree.

The plan is one Markdown file per paper, named in kit.toml (`[papers.<name>] purpose = "report/purpose-<name>.md"`):

    # Purpose plan: <paper name>

    Claim: <the paper's claim in one sentence>

    ## Abstract
    Job: <what the abstract must do>
    1. <purpose of sentence 1>

    ## <section title as in \\section{...}, or its label such as sec:method>
    Job: <the section's job>
    1. <point of paragraph 1>
       - <optional sentence-level purposes, indented bullets; not counted>

`python -m studykit purpose <paper>` prints a skeleton of it.
"""
import re
import sys
from pathlib import Path

from studykit import config

FLOATS = ("figure", "figure*", "table", "table*", "tabular", "tabular*", "center", "abstract")
DISPLAYS = ("equation", "equation*", "align", "align*", "gather", "gather*", "multline", "multline*", "eqnarray", "eqnarray*")
LISTS = ("itemize", "enumerate", "description")
# commands that carry no prose with their argument
NOT_PROSE = ("label", "input", "include", "vspace", "hspace", "bibliography", "bibliographystyle", "subsection",
             "subsubsection", "paragraph", "subparagraph", "section", "pagebreak", "setcounter", "clearpage", "begin", "end")


def _strip_comments(t):
    return re.sub(r"(?<!\\)%.*", "", t)


def _braced(text, start):
    """Text of the {...} group opening at text[start], nested braces included, or None."""
    depth = 0
    for i in range(start, len(text)):
        if text[i - 1:i] != "\\":
            depth += {"{": 1, "}": -1}.get(text[i], 0)
        if depth == 0:
            return text[start + 1:i]
    return None


def manuscript(folder, supplement=None):
    """The text of folder/main.tex with every \\input and \\include after \\begin{document} replaced by the
    file it names (recursively, comments stripped), except tables/ files, which only fill floats.
    With `supplement` (a file of the folder, as kit.toml names it) its body is expanded the same way and
    appended, so its sections need a place in the same plan.
    A missing file raises FileNotFoundError naming it."""
    folder = Path(folder)

    def read(rel):
        f = folder / rel
        if not f.is_file():
            f = folder / (rel + ".tex")
        if not f.is_file():
            raise FileNotFoundError(f"{rel} (named by \\input or \\include) does not exist under {folder}")
        return _strip_comments(f.read_text())

    def expand(text):
        def one(m):
            return m.group(0) if m.group(1).startswith("tables/") else expand(read(m.group(1)))
        return re.sub(r"\\(?:input|include)\{([^}#]+)\}", one, text)

    main = read("main.tex")
    head, sep, body = main.partition("\\begin{document}")
    text = head + sep + expand(body)
    if supplement:
        text = text.partition("\\end{document}")[0]
        body = read(supplement).partition("\\begin{document}")[2].partition("\\end{document}")[0]
        text += "\n\n" + expand(body)
    return text


def _remove_envs(tex, names, repl=" "):
    for n in names:
        tex = re.sub(rf"\\begin\{{{re.escape(n)}\}}.*?\\end\{{{re.escape(n)}\}}", repl, tex, flags=re.S)
    return tex


def _blocks(tex):
    """The prose blocks of a stretch of text, by the rule of `paragraphs`."""
    tex = _remove_envs(tex, FLOATS)
    tex = _remove_envs(tex, DISPLAYS, "\x00")
    tex = re.sub(r"\\\[.*?\\\]|\$\$.*?\$\$", "\x00", tex, flags=re.S)
    for n in LISTS:       # a list is part of its paragraph: no blank line inside it splits the paragraph
        tex = re.sub(rf"\\begin\{{{n}\}}.*?\\end\{{{n}\}}", lambda m: re.sub(r"\n\s*\n", "\n", m.group(0)), tex, flags=re.S)
    out, after_display = [], False
    for b in re.split(r"\n\s*\n", tex):
        t = b.replace("\x00", " ")
        for c in NOT_PROSE:
            t = re.sub(rf"\\{c}(?![a-zA-Z])\*?(?:\[[^\]]*\])*(?:\{{[^}}]*\}})?", " ", t)
        t = re.sub(r"\\[a-zA-Z]+\*?(?:\{[^\s{}]*\})+", " ", t)   # \begin{appendices}, \counterwithin*{figure}{section}: commands, not prose
        t = re.sub(r"\\[a-zA-Z]+\*?", " ", t)
        t = re.sub(r"\$[^$]*\$", " ", t)
        if re.search(r"[A-Za-z]{2,}", t) and not (after_display and (t.lstrip()[:1].islower() or b.lstrip().startswith("\\noindent"))):
            out.append(" ".join(b.replace("\x00", "[display]").split()))
        after_display = b.rstrip().endswith("\x00")
    return out


def sections(tex):
    """[(title, label, [paragraph text, ...])] for each \\section (starred ones too) of the text, in order.
    The label is the \\label that follows the heading, or ''."""
    tex = _strip_comments(tex)
    tex = tex.split("\\begin{document}")[-1].split("\\end{document}")[0]
    tex = _remove_envs(tex, ("abstract",))
    marks = [(m.start(), m.end()) for m in re.finditer(r"\\section\*?\s*(?=\{)", tex)]
    out = []
    for i, (s, e) in enumerate(marks):
        title = _braced(tex, e) or ""
        rest = tex[e + len(title) + 2: marks[i + 1][0] if i + 1 < len(marks) else len(tex)]
        lab = re.match(r"\s*\\label\{([^}]*)\}", rest)
        rest = rest[lab.end():] if lab else rest
        rest = re.sub(r"\\(?:sub)*section\*?\s*\{[^}]*\}", "\n\n", rest)    # a heading ends a paragraph
        out.append((title, lab.group(1) if lab else "", _blocks(rest)))
    return out


def paragraphs(tex):
    """{section title: number of paragraphs} for the \\section blocks of the manuscript text (a repeated
    title adds up). A paragraph is a block of prose separated by blank lines within a section, after
    removing comments; the text before the first \\section and the abstract are not in any section.
    A block that holds no prose does not count: only commands (\\label, \\input{tables/...}, \\FloatBarrier,
    \\newpage, \\appendix, \\subsection{...} and other headings) or only a float (figure, table, their
    starred forms, a bare tabular). A display (equation, align, ...) inside a paragraph does not split
    it and a display standing alone does not count; the block after a display that opens with a lower-case
    word or \\noindent ("where ...", "with ...") continues the paragraph before the display. itemize and enumerate count as part of the paragraph around them, or as one paragraph
    when they stand alone. Subsections have no entry of their own: their paragraphs count toward the
    section."""
    out = {}
    for title, _, blocks in sections(tex):
        out[title] = out.get(title, 0) + len(blocks)
    return out


def norm(s):
    """A heading or title compared: LaTeX commands, braces and math signs dropped, whitespace collapsed, lower case."""
    s = re.sub(r"\\[a-zA-Z]+\*?", " ", s)
    s = re.sub(r"[{}$\\`*_]", " ", s)
    return " ".join(s.lower().split())


def _text(s):
    """An entry's text without HTML comments."""
    return " ".join(re.sub(r"<!--.*?-->", " ", s, flags=re.S).split())


def read_plan(text):
    """{"claim": str, "sections": [{"heading", "job", "entries": [str, ...]}]} from a plan's text. Blank lines
    are ignored; a numbered entry continues on indented lines that are not bullets; bullets are not entries."""
    claim, secs, cur, last = "", [], None, None
    for line in text.splitlines():
        if m := re.match(r"##\s+(.*?)\s*$", line):
            cur = {"heading": m.group(1), "job": "", "entries": []}
            secs.append(cur)
            last = None
        elif m := re.match(r"Claim:\s*(.*)", line):
            claim = _text(m.group(1))
        elif cur is not None and (m := re.match(r"Job:\s*(.*)", line)):
            cur["job"] = _text(m.group(1))
            last = None
        elif cur is not None and (m := re.match(r"\d+\.\s*(.*)", line)):
            cur["entries"].append(m.group(1).strip())
            last = len(cur["entries"]) - 1
        elif cur is not None and last is not None and re.match(r"\s+[^\s-]", line):
            cur["entries"][last] += " " + line.strip()
        elif line.strip():
            last = None
    return {"claim": claim, "sections": secs}


def problems(plan_text, secs):
    """Every way a plan fails to cover a manuscript, as sentences. `secs` is `sections(manuscript)`."""
    plan = read_plan(plan_text)
    bad = []
    if not plan["claim"]:
        bad.append("there is no non-empty `Claim:` line")
    heads = {}
    for s in plan["sections"]:
        heads.setdefault(norm(s["heading"]), s)
    used = set()
    abstract = heads.get("abstract")
    for key, s in heads.items():
        if not s["job"]:
            bad.append(f"section '{s['heading']}' has no `Job:` line (W5)")
        if key == "abstract":
            if not [e for e in s["entries"] if _text(e)]:
                bad.append("the Abstract has no numbered sentence purpose (W5)")
            elif any(not _text(e) for e in s["entries"]):
                bad.append("the Abstract has an empty numbered entry")
    if abstract is None:
        bad.append("there is no `## Abstract` heading")
    for title, label, blocks in secs:
        s = heads.get(norm(title)) or (heads.get(norm(label)) if label else None)
        if s is None:
            bad.append(f"\\section{{{title}}} has no `## ` heading in the plan (match its title or its label)")
            continue
        used.add(id(s))
        empty = sum(1 for e in s["entries"] if not _text(e))
        if empty:
            bad.append(f"section '{s['heading']}' has {empty} empty numbered entr{'y' if empty == 1 else 'ies'} (W5)")
        if len(s["entries"]) != len(blocks):
            bad.append(f"section '{s['heading']}': the plan has {len(s['entries'])} paragraph points but the manuscript "
                       f"has {len(blocks)} paragraphs. Change the plan first, then the text (W4)")
    for s in plan["sections"]:
        if norm(s["heading"]) not in ("abstract", "captions") and id(s) not in used:
            bad.append(f"plan heading '{s['heading']}' matches no \\section of the manuscript")
    return bad


JUSTIFIES = re.compile(r"\b(?:reasons?|why|justif\w*|understood)\b", re.I)
METHOD_NOTE = "a justification belongs in the Discussion unless the reader needs it to follow the method"


def method_justifications(plan_text):
    """[(line, text)] for each line of a point (numbered entry, its continuation or bullet) under a plan heading
    holding "method" that speaks of a reason, why, justification or being understood."""
    out, inside, point = [], False, False
    for i, line in enumerate(plan_text.splitlines(), 1):
        if m := re.match(r"##\s+(.*)", line):
            inside, point = "method" in norm(m.group(1)), False
        elif re.match(r"\d+\.", line):
            point = True
        elif not line.startswith((" ", "\t")) and line.strip():
            point = False
        if inside and point and JUSTIFIES.search(_text(line)):
            out.append((i, " ".join(line.split())))
    return out


def _hint(text, n=7):
    words = text.split()
    return " ".join(words[:n]).replace("--", "- -") + (" ..." if len(words) > n else "")


def skeleton(name, tex):
    """A plan for the manuscript text `tex`: the headings, empty `Job:` and entries, one hint per paragraph."""
    ab = re.search(r"\\begin\{abstract\}(.*?)\\end\{abstract\}", _strip_comments(tex), re.S)
    sents = [" ".join(x.split()) for x in re.split(r"(?<=[.?!])\s+(?=[A-Z\\])", ab.group(1).strip())] if ab else []
    lines = [f"# Purpose plan: {name}", "", "Claim: ", "", "## Abstract", "Job: "]
    lines += [f"{i}. <!-- {_hint(s)} -->" for i, s in enumerate(sents or [""], 1)]
    for title, _, blocks in sections(tex):
        lines += ["", f"## {title}", "Job: "]
        lines += [f"{i}. <!-- {_hint(b)} -->" for i, b in enumerate(blocks, 1)]
    return "\n".join(lines) + "\n"


def main(args):
    if len(args) != 1:
        sys.exit("usage: python -m studykit purpose <paper>")
    cfg = config.load()
    if args[0] not in cfg["papers"]:
        sys.exit(f"{args[0]} is not a paper in kit.toml ({', '.join(cfg['papers']) or 'none'})")
    print(skeleton(args[0], manuscript(cfg["root"] / config.paper_dir(args[0], cfg), config.supplement(args[0], cfg))), end="")
