r"""References between a paper and its supplement, which are two documents built apart.

A paper sets `supplement = "supplement.tex"` in kit.toml ([papers.X]). The supplement is a document of its
own (own \documentclass, own \title), beside main.tex, that inputs its body from sections/ and is sent to
Overleaf with the paper. LaTeX cannot see the other document's numbers, so the kit writes them down:

    <paper>/xref-supplement.tex   the number of every label of the supplement, for main.tex to \input
    <paper>/xref-main.tex         the number of every label of main.tex, for the supplement to \input

    \suppref{tab:x}   in main.tex: "Table S3 (Supplementary Material)" at a table's first mention in each section,
                      "Table S3" at the later ones of the same table (the noun comes from the label's prefix: tab, fig, sec, eq)
    \extref{sec:y}    in either document: the bare number the label has in the other document
                      (write "Section~\extref{sec:y}" and "Eq.~(\extref{eq:z})")

Both macros stop the build with a package error when the label is not in the file, so a reference that
resolves nowhere never prints "??". The files are plain LaTeX, so they work under tectonic and under
Overleaf's pdfLaTeX alike, with no `xr` and no auxiliary file to copy.

    python -m studykit xref [paper]       build both documents, read their .aux files and write the two files
                                          (repeated until the numbers stop changing)

Make the supplement's counters print S1, S2, ...: \renewcommand{\thetable}{S\arabic{table}}. The tests in
studykit.testing check that the files are current, that every reference resolves and that the supplement
lists its tables and figures in the order the main text first mentions them.
"""
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from studykit import config

NOUNS = {"tab": "Table", "fig": "Figure", "sec": "Section", "eq": "Equation"}
REFERENCE = re.compile(r"\\(suppref|extref)\{([^}]*)\}")
LABEL = re.compile(r"\\label\{([^}]*)\}")
NEWLABEL = re.compile(r"\\newlabel\{([^}]+)\}\{\{([^{}]*)\}")

MACROS = r"""\makeatletter
\providecommand\extlabel[3]{\@namedef{ext@n@#1}{#2}\@namedef{ext@v@#1}{#3}}
\providecommand\extref[1]{\@ifundefined{ext@v@#1}%
  {\PackageError{xref}{The other document has no label `#1'}{Run: python -m studykit xref}}%
  {\@nameuse{ext@v@#1}}}
\newcount\supp@secno
\def\supp@note#1{\ (Supplementary Material)\expandafter\xdef\csname ext@s@#1\endcsname{\the\supp@secno}}
\providecommand\suppref[1]{\@ifundefined{ext@v@#1}%
  {\PackageError{xref}{The supplement has no label `#1'}{Run: python -m studykit xref}}%
  {\@nameuse{ext@n@#1}~\@nameuse{ext@v@#1}%
   \@ifundefined{ext@s@#1}{\supp@note{#1}}{\ifnum\@nameuse{ext@s@#1}=\supp@secno\else\supp@note{#1}\fi}}}
\AtBeginDocument{\let\supp@section\section\renewcommand\section{\global\advance\supp@secno by 1 \supp@section}}
\makeatother
"""


def noun(label):
    """The word that goes before a label's number, from its prefix; a prefix the kit does not know raises."""
    prefix = label.split(":", 1)[0]
    if ":" not in label or prefix not in NOUNS:
        raise ValueError(f"label `{label}' has no known prefix ({', '.join(p + ':' for p in NOUNS)}), so its noun is unknown")
    return NOUNS[prefix]


def _strip(text):
    return re.sub(r"(?<!\\)%.*", "", text)


def tex_of(folder, doc):
    """The text of a document with its \\input and \\include files spliced in (the generated xref files not), comments stripped."""
    folder = Path(folder)

    def read(rel):
        f = folder / rel
        if not f.is_file():
            f = folder / (rel + ".tex")
        if not f.is_file():
            raise FileNotFoundError(f"{rel} (named by \\input or \\include) does not exist under {folder}")
        return _strip(f.read_text())

    def expand(text):
        return re.sub(r"\\(?:input|include)\{([^}#]+)\}",
                      lambda m: "" if m.group(1).startswith("xref-") else expand(read(m.group(1))), text)
    return expand(read(doc))


def _file(name, cfg):
    return config.paper_dir(name, cfg)


def other(doc, paper, cfg):
    """(this document's entry point, the other's) for doc 'main' or 'supplement'."""
    main, supp = config.documents(paper, cfg)[0], config.supplement(paper, cfg)
    if supp is None:
        raise ValueError(f"{paper} has no supplement in kit.toml")
    return (main, supp) if doc == "main" else (supp, main)


def labels(paper, doc, cfg=None):
    """The labels written in a document's source (its inputs spliced in), in order of appearance."""
    cfg = cfg or config.load()
    folder = cfg["root"] / config.paper_dir(paper, cfg)
    mine, _ = other(doc, paper, cfg)
    return list(dict.fromkeys(LABEL.findall(tex_of(folder, mine))))


def references(paper, doc, cfg=None):
    """[(command, label)] for each \\suppref and \\extref in a document's source, in order."""
    cfg = cfg or config.load()
    folder = cfg["root"] / config.paper_dir(paper, cfg)
    mine, _ = other(doc, paper, cfg)
    return REFERENCE.findall(tex_of(folder, mine))


def unresolved(paper, cfg=None):
    """Sentences for each reference that cannot work: a label the other document does not write, a \\suppref
    in the supplement, or a label whose prefix gives no noun."""
    cfg = cfg or config.load()
    bad = []
    for doc, there in (("main", "supplement"), ("supplement", "main")):
        known = set(labels(paper, there, cfg))
        for cmd, lab in references(paper, doc, cfg):
            if lab not in known:
                bad.append(f"{doc}: \\{cmd}{{{lab}}} names no label of the {there} document")
            elif cmd == "suppref" and doc == "supplement":
                bad.append(f"{doc}: \\suppref{{{lab}}}: \\suppref is for the main text; the supplement uses \\extref")
            else:
                try:
                    noun(lab)
                except ValueError as e:
                    bad.append(f"{doc}: {e}")
    return bad


def order_problems(paper, cfg=None):
    """Sentences for each table or figure of the supplement that the main text never mentions with \\suppref, or
    mentions in another order than the supplement prints them (tables and figures are numbered apart)."""
    cfg = cfg or config.load()
    mentions = list(dict.fromkeys(l for c, l in references(paper, "main", cfg) if c == "suppref"))
    problems = []
    for prefix in ("tab", "fig"):
        theirs = [l for l in labels(paper, "supplement", cfg) if l.startswith(prefix + ":")]
        said = [l for l in mentions if l.startswith(prefix + ":")]
        unmentioned = [l for l in theirs if l not in said]
        if unmentioned:
            problems.append(f"{prefix}: in the supplement and never mentioned in the main text: {unmentioned}")
        elif said != theirs:
            problems.append(f"{prefix}: the main text first mentions {said} but the supplement holds {theirs}; reorder the supplement")
    return problems


def filename(doc):
    """The generated file that gives a document's labels to the other one."""
    return f"xref-{doc}.tex"


def render(paper, doc, numbers, cfg=None):
    """The text of xref-<doc>.tex: every label of that document with its noun and number.
    `numbers` is {label: number}; a label of the source missing from it raises."""
    cfg = cfg or config.load()
    missing = [x for x in labels(paper, doc, cfg) if x not in numbers]
    if missing:
        raise KeyError(f"{paper}/{doc}: labels with no number: {missing}")
    other_doc = "supplement" if doc == "main" else "main"
    head = [f"% Generated by `python -m studykit xref` from the build of {other(doc, paper, cfg)[0]} -- do not edit.",
            f"% The number each label of {other(doc, paper, cfg)[0]} has there, for {other(doc, paper, cfg)[1]} to print "
            f"(\\extref, \\suppref).", ""]
    body = [f"\\extlabel{{{x}}}{{{noun(x) if x.split(':', 1)[0] in NOUNS else ''}}}{{{numbers[x]}}}"
            for x in labels(paper, doc, cfg) if x.split(':', 1)[0] in NOUNS]
    return "\n".join(head) + MACROS + "\n".join(body) + "\n"


def aux_numbers(aux_text):
    """{label: number} from an .aux file's \\newlabel lines; `\\relax` is dropped, anything else odd raises."""
    out = {}
    for lab, num in NEWLABEL.findall(aux_text):
        num = re.sub(r"\\relax\s*", "", num).strip()
        if not re.fullmatch(r"[A-Za-z0-9.]+", num):
            raise ValueError(f"label `{lab}' has a number the kit cannot print: {num!r}")
        out[lab] = num
    return out


def build(folder, doc, tectonic, outdir):
    """Build one document into outdir, keeping its .aux and .log; raise with the log's tail on failure."""
    r = subprocess.run([str(tectonic), "--keep-logs", "--keep-intermediates", "--outdir", str(outdir), str(Path(folder) / doc)],
                       capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f"{doc} did not build:\n{(r.stdout + r.stderr)[-1500:]}")
    stem = Path(doc).stem
    return (outdir / f"{stem}.aux").read_text(errors="replace"), (outdir / f"{stem}.log").read_text(errors="replace")


def current(paper, tectonic, cfg=None, passes=4):
    """{doc: text of xref-<doc>.tex}, computed by building both documents until the numbers stop changing.
    The files in the folder are used as they are for the first pass; a missing one starts from the
    placeholder number 0 for every label."""
    cfg = cfg or config.load()
    folder = cfg["root"] / config.paper_dir(paper, cfg)
    main, supp = other("main", paper, cfg)
    have = {d: (folder / filename(d)) for d in ("main", "supplement")}
    for d, f in have.items():
        if not f.exists():
            f.write_text(render(paper, d, {x: "0" for x in labels(paper, d, cfg)}, cfg))
    saved = {d: f.read_text() for d, f in have.items()}
    try:
        text = dict(saved)
        for _ in range(passes):
            with tempfile.TemporaryDirectory() as tmp:
                aux = {}
                for d, entry in (("main", main), ("supplement", supp)):
                    aux[d], _log = build(folder, entry, tectonic, Path(tmp))
            new = {d: render(paper, d, aux_numbers(aux[d]), cfg) for d in aux}
            if new == text:
                return new
            text = new
            for d, f in have.items():
                f.write_text(text[d])
        raise RuntimeError(f"{paper}: the cross-reference numbers did not settle in {passes} passes")
    finally:
        for d, f in have.items():
            f.write_text(saved[d])


def main(args):
    cfg = config.load()
    papers = args or [p for p in cfg["papers"] if config.supplement(p, cfg)]
    tectonic = cfg["root"] / ".pixi" / "envs" / "paper" / "bin" / "tectonic"
    if not tectonic.exists():
        sys.exit(f"no tectonic at {tectonic}: pixi install -e paper")
    for p in papers:
        if not config.supplement(p, cfg):
            sys.exit(f"{p} has no `supplement` in kit.toml")
        new = current(p, tectonic, cfg)
        folder = cfg["root"] / config.paper_dir(p, cfg)
        for d, text in new.items():
            (folder / filename(d)).write_text(text)
            print(f"wrote {config.paper_dir(p, cfg)}/{filename(d)}")
