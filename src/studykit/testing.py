"""The checks every writeup shares, as pytest tests. A repository collects them with

    # tests/test_kit.py
    from studykit.testing import *  # noqa: F401,F403

and configures them in kit.toml (papers, venue limits, exempt names, sizes). Each test is
parametrised over the papers kit.toml lists. A repository's own tests sit beside this file
and can add to these; a check a repository needs to relax is relaxed in kit.toml, not by
editing the kit.

- sources:  every \\fact and \\claim holds, sources.tex and the source list
            (report/sources-<paper>.json) are current (writing rules E1, E3, E4)
- figures:  vector PDF, the papers' faces, drawn at the width it prints at
- build:    no undefined or doubled reference, no line into the margin; venue limits
- prose:    abbreviations spelled out at first use (S1), units joined by a thin space, no em-dash (R10),
            one line per paragraph (reflow changes nothing), no sentence opening with a bare pronoun (R14;
            exempt a phrase with `[checks] pronoun_opening_ok`)
- others' edits: in report/edits-<paper>.json, no intact sentence holds a joined word ("whiledepth") or a
            three-digit decade ("199s")
- latex:    \\ref tied to its noun by ~, \\caption below a tabularx, \\label{sec:...} under every \\section
- house style: no figure or table placed with h or H; a section of three or more subsections opens with a
            paragraph (R2)
- structure: floats before the references, every figure and table referred to, every appendix reached
- rules:    the repository's copy of the core writing rules is the kit's, and so is the marked part of
            [rules] agent (CLAUDE.md) when kit.toml sets it
- references: the generated bibliography is current, cites what the paper cites, and every
            entry is its DOI's record (where report/references.txt exists); with
            [references] source = "store", the list is what the paper store gives
- purpose:  every paper (relax: `[papers.X] purpose = false`, `[checks] purpose_plan = false`): the plan has a claim, a job for every
            section and a point for every paragraph (writing rules W5, W6); off for a paper that does not set it
- supplement: each paper that sets `supplement = "supplement.tex"`: it builds clean, its cross-reference files are current,
            every cross-reference resolves, its tables and figures are numbered in the order the main text first mentions them
- panels:   a figure of several panels has each one named by letter in its caption
- tables:   each paper that sets `tables = "<module>"` in kit.toml: its generated tables are current
            and the manuscript uses every one
- overleaf: every paper's sources.tex survives the trip to Overleaf and back
- release:  with `[release] study = "<module>"` in kit.toml, marked `release` (pytest -m release):
            nothing the paper rests on is imported, missing or blocked
- machine paths: no tracked file names a home directory or machine path; relax with
            `[checks] machine_paths_allow` / `machine_paths_exclude` in kit.toml
- ai disclosure: each paper's AI-tools paragraph names every model family with at least 10% of the repository's
            co-authored commits, and "mainly X" names the family with over 50%; relax with `[checks] ai_disclosure = false`,
            `[disclosure] humans` / `share` in kit.toml
- snapshots: each folder in `[snapshots] folders` still matches its .snapshot.json stamp
- fresh clone: marked `slow`: the last commit, cloned clean with an empty HOME, passes the fast tests
            (command in `[fresh_clone] command`)
"""
import fnmatch
import functools
import json
import importlib
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

from studykit import __version__, config, disclosure, fresh, purpose, reflow, register, rules, snapshot, wording

_CFG = config.load()
ROOT = _CFG["root"]
PAPERS = sorted(_CFG["papers"])
_ids = dict(ids=str)
_SUPP = [p for p in PAPERS if config.supplement(p, _CFG)]
TECTONIC = ROOT / ".pixi" / "envs" / "paper" / "bin" / "tectonic"
FACES = re.compile(r"^(LMRoman\d+-\w+|Cm[a-z]+\d+|CM[A-Z]+\d+)$")      # Latin Modern text, Computer Modern math
ACRONYM = re.compile(r"(?<!\w)([A-Za-z]*[A-Z][A-Za-z]*[A-Z][A-Za-z0-9]*?)s?(?!\w)")
UNIT = re.compile(r"\d( ?)(mm|cm|nm|um|m|ps|ns|keV|MeV|GeV|eV|kHz|MHz|GHz|Hz|MBq|Bq)(?!\w)")
REF = re.compile(r"\\(?:ref|eqref|autoref|cref|Cref|pageref|suppref|extref)\{([^}]*)\}")
_logs = {}
_auxes = {}      # the .aux files of the same builds


# --- reading a paper -------------------------------------------------------------------

def tex_files(paper):
    """{name: text, comments stripped} for main.tex and every section it inputs, then the supplement and its sections."""
    d = ROOT / config.paper_dir(paper, _CFG)
    out = {}
    for doc in config.documents(paper, _CFG):
        text = (d / doc).read_text()
        out[doc] = text
        out.update({f"sections/{m}.tex": (d / "sections" / f"{m}.tex").read_text()
                    for m in re.findall(r"\\input\{sections/([^}]+)\}", text)})
    return {f: re.sub(r"(?<!\\)%.*", "", t) for f, t in out.items()}


def plain(tex):
    """Prose only: no comments, references, citations, facts, math or commands."""
    tex = re.sub(r"(?<!\\)%.*", "", tex)
    tex = re.sub(r"\\(?:cite[a-z]*|claim\*?|ref|eqref|label|fact|studyfig|input|includegraphics|begin|end)\*?"
                 r"(?:\[[^\]]*\])*\{[^}]*\}", " ", tex)
    tex = re.sub(r"\$[^$]*\$", " ", tex)
    return re.sub(r"\\[a-zA-Z]+\*?", " ", tex)


def abstract(paper):
    m = re.search(r"\\begin\{abstract\}(.*?)\\end\{abstract\}", (ROOT / config.paper_dir(paper, _CFG) / "main.tex").read_text(), re.S)
    return m.group(1) if m else ""


def introduction(paper):
    return next((f.read_text() for f in sorted((ROOT / config.paper_dir(paper, _CFG)).glob("*/*.tex"))
                 if re.search(r"\\section\{Introduction\}", f.read_text())), "")


def built(paper, doc="main.tex"):
    """The build log of one of the paper's documents (main.tex, or its supplement), from one tectonic
    build into a temporary folder (seconds)."""
    if (paper, doc) not in _logs:
        if not TECTONIC.exists():
            pytest.skip("no paper environment here (pixi install -e paper)")
        out = Path(tempfile.mkdtemp())
        keep = ["--keep-logs", "--keep-intermediates"]
        subprocess.run([str(TECTONIC), *keep, "--outdir", str(out), str(ROOT / config.paper_dir(paper, _CFG) / doc)],
                       check=True, capture_output=True)
        _logs[paper, doc] = (out / (Path(doc).stem + ".log")).read_text(errors="replace")
        _auxes[paper, doc] = "\n".join(a.read_text(errors="replace") for a in sorted(out.rglob("*.aux")))
    return _logs[paper, doc]


def referred(texts):
    return {k.strip() for t in texts for g in REF.findall(t) for k in g.split(",")}


# --- sources: E1, E3, E4 ---------------------------------------------------------------

@pytest.mark.parametrize("paper", [p for p in PAPERS if "facts" in _CFG["papers"][p]], **_ids)
def test_sources_are_current(paper):
    from studykit import sources as S
    assert (ROOT / config.paper_dir(paper, _CFG) / "sources.tex").read_text() == S.render_tex(paper, _facts(paper)), \
        f"{paper}/sources.tex is stale: run step3_outputs/sources.py {paper}"


def _without_commits(data):
    """The source list with every "commit" value blanked."""
    if isinstance(data, dict):
        return {k: "" if k == "commit" else _without_commits(v) for k, v in data.items()}
    return [_without_commits(v) for v in data] if isinstance(data, list) else data


def _first_difference(stored, now, at=""):
    """The first key at which two source lists differ, in the present list's order, or None."""
    if isinstance(stored, dict) and isinstance(now, dict):
        for k in list(now) + [k for k in stored if k not in now]:
            key = f"{at}.{k}" if at else k
            if k not in stored or k not in now:
                return f"{key} (only in the {'present paper' if k in now else 'stored list'})"
            if found := _first_difference(stored[k], now[k], key):
                return found
        return None
    if isinstance(stored, list) and isinstance(now, list):
        if len(stored) != len(now):
            return f"{at} ({len(stored)} stored, {len(now)} now)"
        return next((found for i, (a, b) in enumerate(zip(stored, now)) if (found := _first_difference(a, b, f"{at}[{i}]"))), None)
    return None if stored == now else at


# render_json as `write` computes it, one paper in a new process: in the test session a file that a cached loader
# already read is not opened again, so it would be missing from the facts' "reads"
_RENDER_LIST = """
import json, sys
from pathlib import Path
from studykit import sources as S
paper, out, aliases = sys.argv[1], sys.argv[2], json.loads(sys.argv[3])
S.aliases = lambda _: aliases
Path(out).write_text(S.render_json(paper, S.facts(paper), S.uses(paper)), encoding="utf-8")
"""


def _present_list(paper, aliases):
    """The source list of the present paper, with the given aliases in place of a paper store's."""
    kit = str(Path(__file__).resolve().parents[1])
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(filter(None, [kit, os.environ.get("PYTHONPATH")]))}
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "list.json"
        r = subprocess.run([sys.executable, "-c", _RENDER_LIST, paper, str(out), json.dumps(aliases)],
                           cwd=ROOT, env=env, capture_output=True, text=True)
        assert r.returncode == 0, f"{paper}: its source list cannot be computed:\n{r.stdout}{r.stderr}"
        return json.loads(out.read_text(encoding="utf-8"))


@pytest.mark.parametrize("paper", PAPERS, **_ids)
def test_source_list_is_current(paper):
    """report/sources-<paper>.json is what studykit.sources would write for the present paper.

    Not compared: every "commit" field (a new commit alone must not make the list stale), and
    "aliases" and "claim_states", which only a paper store can give: the stored aliases are used to
    render the other fields, so the result is the same with and without a store (a passage verified
    there changes no file of the writeup). The .md written beside the list is not compared either
    (its commit links are inline)."""
    name = f"report/sources-{paper}.json"
    if not (ROOT / name).exists():
        pytest.skip(f"no {name} yet")
    stored = json.loads((ROOT / name).read_text(encoding="utf-8"))
    now = _present_list(paper, stored.get("aliases", {}))
    for key in ("aliases", "claim_states"):
        stored.pop(key, None)       # a list written before the key was recorded
        now.pop(key)
    key = _first_difference(_without_commits(stored), _without_commits(now))
    assert key is None, f"{name} is stale: run step3_outputs/sources.py {paper} (first difference: {key})"


@pytest.mark.parametrize("paper", [p for p in PAPERS if "facts" in _CFG["papers"][p]], **_ids)
def test_every_fact_and_claim_holds(paper):
    """Every \\fact is defined and used, and every \\claim names a real, undisputed annotation
    whose paper is in the bibliography and whose value its sentence states."""
    from studykit import sources as S
    problems, _ = S.check(paper, _facts(paper))
    assert not problems, "\n".join(problems)


# --- structure -------------------------------------------------------------------------

@pytest.mark.parametrize("paper", PAPERS, **_ids)
def test_floats_stay_before_the_references(paper):
    """placeins keeps floats in their section and a FloatBarrier flushes them before the bibliography."""
    main = (ROOT / config.paper_dir(paper, _CFG) / "main.tex").read_text()
    assert re.search(r"\\usepackage\[[^]]*section[^]]*\]\{placeins\}", main), f"{paper}/main.tex lacks \\usepackage[section]{{placeins}}"
    bib = main.index("\\bibliography{")
    assert "\\FloatBarrier" in main[:bib], f"{paper}/main.tex needs \\FloatBarrier before \\bibliography"


@pytest.mark.parametrize("paper", PAPERS, **_ids)
def test_every_table_and_figure_is_referred_to(paper):
    fs = tex_files(paper)
    labels = re.findall(r"\\label\{((?:fig|tab):[^}]*)\}", "\n".join(fs.values()))
    lost = sorted(set(labels) - referred(fs.values()))
    assert not lost, f"{paper}: tables or figures nothing refers to: {lost}"


@pytest.mark.parametrize("paper", PAPERS, **_ids)
def test_every_appendix_is_reached_from_the_main_text(paper):
    fs = tex_files(paper)
    body = referred(t for f, t in fs.items() if "appendix" not in f)
    lost = [f for f, t in fs.items() if "appendix" in f and not set(re.findall(r"\\label\{([^}]*)\}", t)) & body]
    assert not lost, f"{paper}: appendices the main text never points into: {lost}"


# --- the supplement: kit.toml [papers.X] supplement = "supplement.tex" (studykit.xref) ----------------

@pytest.mark.parametrize("paper", _SUPP, **_ids)
def test_every_cross_reference_resolves(paper):
    """Each \\suppref and \\extref names a label the other document writes, and has a known noun, so no
    reference prints "??" or stops the build."""
    from studykit import xref
    bad = xref.unresolved(paper, _CFG)
    assert not bad, f"{paper}:\n  " + "\n  ".join(bad)


@pytest.mark.parametrize("paper", _SUPP, **_ids)
def test_xref_files_are_current(paper):
    """xref-main.tex and xref-supplement.tex hold the numbers both documents' builds give (run `python -m studykit xref`)."""
    from studykit import xref
    if not TECTONIC.exists():
        pytest.skip("no paper environment here (pixi install -e paper)")
    new = xref.current(paper, TECTONIC, _CFG)
    d = ROOT / config.paper_dir(paper, _CFG)
    stale = [xref.filename(k) for k, v in new.items() if not (d / xref.filename(k)).exists() or (d / xref.filename(k)).read_text() != v]
    assert not stale, f"{paper}: {stale} do not match the build: run `python -m studykit xref {paper}`"


@pytest.mark.parametrize("paper", _SUPP, **_ids)
def test_supplement_is_numbered_in_order_of_first_mention(paper):
    """The supplement prints its tables, and separately its figures, in the order the main text first mentions
    them with \\suppref, and every one of them is mentioned there."""
    from studykit import xref
    bad = xref.order_problems(paper, _CFG)
    assert not bad, f"{paper}:\n  " + "\n  ".join(bad)


# --- figures ---------------------------------------------------------------------------

def _text_width_in(paper):
    m = re.search(r"\\usepackage\[margin=([\d.]+)cm\]\{geometry\}", (ROOT / config.paper_dir(paper, _CFG) / "main.tex").read_text())
    assert m, f"{paper}: no a4 margin=...cm geometry to take the text width from"
    return 210 / 25.4 - 2 * float(m.group(1)) / 2.54


def _printed(paper):
    tex = "".join(tex_files(paper).values())
    for opt, name in re.findall(r"\\(?:studyfig|includegraphics)(?:\[([^\]]*)\])?\{([^}#]+)\}", tex):
        w = re.search(r"([\d.]*)\\(?:linewidth|textwidth)", opt or "")
        yield (ROOT / config.paper_dir(paper, _CFG) / "figures" / (name if Path(name).suffix else name + ".pdf"),
               float(w.group(1) or 1) if w else 1.0)


@pytest.mark.parametrize("paper", PAPERS, **_ids)
def test_figures_are_vector_pdf_in_the_papers_faces_at_print_size(paper):
    """A PNG, a fallback font or a figure scaled to fit fails here (studykit.figures makes them right)."""
    width = _text_width_in(paper)
    for f, frac in _printed(paper):
        rel = f.relative_to(ROOT)
        assert f.suffix == ".pdf", f"{rel}: figures are vector PDF, not {f.suffix}"
        assert f.exists(), f"{rel}: missing; run step3_outputs/figures.py"
        pdf = f.read_bytes()
        box = re.search(rb"/MediaBox \[\s*([\d.]+) [\d.]+ ([\d.]+) [\d.]+", pdf)
        drawn = (float(box.group(2)) - float(box.group(1))) / 72
        assert abs(drawn - frac * width) <= 0.03 * width, (
            f"{rel}: drawn {drawn:.2f} in wide but printed at {frac * width:.2f} in; draw it at the width it prints at")
        faces = {n.decode().split("+")[-1] for n in re.findall(rb"/BaseFont /([\w+-]+)", pdf)}
        stray = sorted(n for n in faces if not FACES.match(n))
        assert not stray, f"{rel}: letters in {stray}; use studykit.figures"
    for f in (ROOT / config.paper_dir(paper, _CFG) / "figures").glob("[!.]*"):
        assert f.suffix == ".pdf", f"{f.relative_to(ROOT)}: figures are vector PDF"


def _braced(text, start):
    """The text of the {...} group opening at text[start], nested braces included, or None."""
    depth = 0
    for i in range(start, len(text)):
        depth += {"{": 1, "}": -1}.get(text[i], 0) if text[i - 1:i] != "\\" else 0
        if depth == 0:
            return text[start + 1:i]
    return None


def _caption_of(text):
    """The caption's long text: after \\caption, any [short form] (brackets and braces balanced) is skipped."""
    m = re.search(r"\\caption\s*", text)
    if not m:
        return ""
    i = m.end()
    if text[i:i + 1] == "[":
        brace = square = 0
        for i in range(i, len(text)):
            brace += {"{": 1, "}": -1}.get(text[i], 0)
            if brace == 0:
                square += {"[": 1, "]": -1}.get(text[i], 0)
                if square == 0:
                    i += 1
                    break
        while text[i:i + 1].isspace():
            i += 1
    return (_braced(text, i) or "") if text[i:i + 1] == "{" else ""


def figure_floats(tex):
    """Each figure environment of the text (comments ignored) as {label, files, subfigures, caption}.
    The label and caption are the outer figure's, not a subfigure's."""
    tex = re.sub(r"(?<!\\)%.*", "", tex)
    out = []
    for m in re.finditer(r"\\begin\{(figure\*?)\}(.*?)\\end\{\1\}", tex, re.S):
        body = m.group(2)
        subs = len(re.findall(r"\\begin\{subfigure\}|\\subfloat", body))
        outer = re.sub(r"\\begin\{subfigure\}.*?\\end\{subfigure\}", "", body, flags=re.S)
        label = re.search(r"\\label\{([^}]*)\}", outer)
        out.append({"label": label.group(1) if label else "",
                    "files": re.findall(r"\\(?:studyfig|includegraphics)(?:\[[^\]]*\])?\{([^}#]+)\}", body),
                    "subfigures": subs, "caption": _caption_of(outer)})
    return out


def letters_missing(caption, n):
    """The letters among the first n that the caption does not mention: (a), or a range such as
    (a to c), (a--c), (a-c), (a)--(c), (a) to (c), or a list (a, b and c). Math, a (x) after a \\ref and one
    after "Fig. 3" refer to something else and do not count; ~ and \\, are spaces."""
    t = re.sub(r"\$[^$]*\$|\\\(.*?\\\)", " ", caption)
    t = re.sub(r"\\(?:[cC]|auto|eq)?ref\{[^}]*\}\s*\([a-z]\)|\b(?:Figs?|Figures?)\.?[~\s]*\d+\s*\([a-z]\)", " ", t)
    t = re.sub(r"~|\\,|\;|\\ ", " ", t)
    got = set(re.findall(r"\(([a-z])\)", t))
    for a, b in re.findall(r"\(([a-z])\)?\s*(?:to|--|-|\u2013|\u2014)\s*\(?([a-z])\)", t):
        got |= {chr(c) for c in range(ord(a), ord(b) + 1)}
    for lst in re.findall(r"\(([a-z](?:\s*(?:,|and|&)\s*[a-z])+)\)", t):
        got |= set(re.findall(r"[a-z]", re.sub(r"\band\b", " ", lst)))
    return [c for c in "abcdefghijklmnopqrstuvwxyz"[:n] if c not in got]


def paper_tex(paper):
    """{path: text, comments stripped} of main.tex and every file it \\input or \\include, recursively.
    A missing file raises FileNotFoundError naming it."""
    d = ROOT / config.paper_dir(paper, _CFG)
    out = {}

    def visit(rel):
        f = d / rel
        if not f.is_file() and (d / (rel + ".tex")).is_file():
            f = d / (rel + ".tex")
        if not f.is_file():
            raise FileNotFoundError(f"{paper}: {rel} (named by \\input or \\include) does not exist under {d.relative_to(ROOT)}")
        out[rel] = re.sub(r"(?<!\\)%.*", "", f.read_text())
        for name in re.findall(r"\\(?:input|include)\{([^}#]+)\}", out[rel]):
            if name not in out:
                visit(name)
    for doc in config.documents(paper, _CFG):
        visit(doc)
    return out


def _panel_cases():
    """[(paper, figure, n, caption)] for the figures of several panels. A paper that cannot be read gives
    one case (paper, "unreadable", -1, the error), which fails with it, so the other tests still load."""
    from studykit.pdfpanels import pdf_panels
    if not _CFG["checks"]["panel_labels"]:
        return []
    cases = []
    for paper in PAPERS:
        d = ROOT / config.paper_dir(paper, _CFG)
        try:
            floats = [f for t in paper_tex(paper).values() for f in figure_floats(t)]
            found = []
            for fl in floats:
                n = len(fl["files"]) if len(fl["files"]) > 1 else fl["subfigures"] if fl["subfigures"] > 1 else None
                if n is None and len(fl["files"]) == 1:
                    name = fl["files"][0]
                    for c in (d / name, d / (name + ".pdf"), d / "figures" / name, d / "figures" / (name + ".pdf")):
                        if c.is_file() and c.suffix == ".pdf":
                            n = pdf_panels(c)
                            break
                ids = [fl["label"], fl["label"].split(":", 1)[-1], *[Path(f).stem for f in fl["files"]]]
                if n and n > 1 and not set(ids) & set(_CFG["checks"]["panel_labels_allow"]):
                    found.append((paper, fl["label"] or (Path(fl["files"][0]).stem if fl["files"] else "figure"), n, fl["caption"]))
            cases += found
        except Exception as e:
            cases.append((paper, "unreadable", -1, f"{type(e).__name__}: {e}"))
    return cases


_PANEL_CASES = _panel_cases()


@pytest.mark.parametrize("paper,figure,n,caption", _PANEL_CASES, ids=[f"{c[0]}-{c[1]}" for c in _PANEL_CASES])
def test_caption_names_every_panel(paper, figure, n, caption):
    """A figure of n panels has a caption that refers to (a) to the n-th letter, singly or as a range.
    Only a figure saved by this kit version carries its panel count; others are not checked."""
    assert n > 0, f"{paper}: the manuscript cannot be read for the panel check: {caption}"
    lost = letters_missing(caption, n)
    assert not lost, (f"{paper}: the caption of {figure} (a figure of {n} panels) does not mention "
                      f"{', '.join('(%s)' % c for c in lost)}: name each panel by its letter, or if the count is wrong "
                      f"state it with save(fig, path, panels=N), or list {figure!r} in kit.toml [checks] panel_labels_allow, "
                      f"or set [checks] panel_labels = false")


# --- the purpose plan: W5, W6 ----------------------------------------------------------------

@pytest.mark.parametrize("paper", [p for p in PAPERS if _CFG["checks"]["purpose_plan"]
                                   and _CFG["papers"][p].get("purpose", True) is not False], **_ids)
def test_purpose_plan_covers_the_paper(paper):
    """Writing rules W5 and W6: every paper has a plan file, report/purpose-<paper>.md unless kit.toml
    [papers.X] purpose names another, that states the claim, gives every section a job and every paragraph
    a point (the abstract: at least one sentence purpose). The purposes themselves (W1-W4, W7) are judged
    by reading. Relax: [papers.X] purpose = false for one paper, [checks] purpose_plan = false for all."""
    name = _CFG["papers"][paper].get("purpose") or f"report/purpose-{paper}.md"
    f = ROOT / name
    assert f.is_file(), (f"{paper}: the purpose plan {name} does not exist. `python -m studykit purpose {paper}` prints a "
                         f"skeleton to fill in; to leave this paper unchecked set kit.toml [papers.{paper}] purpose = false")
    try:
        secs = purpose.sections(purpose.manuscript(ROOT / config.paper_dir(paper, _CFG), config.supplement(paper, _CFG)))
    except Exception as e:
        pytest.fail(f"{paper}: the manuscript cannot be read for the purpose check: {type(e).__name__}: {e}", pytrace=False)
    bad = purpose.problems(f.read_text(), secs)
    assert not bad, f"{paper}: {name} does not cover the paper:\n" + "\n".join(f"  - {b}" for b in bad)


# --- build and venue -------------------------------------------------------------------

def _clean_log(paper, log):
    # TeX breaks its log at 79 columns. natbib says "Package natbib Warning:", biblatex quotes the key 'so'
    whole = re.sub(r"(?m)^(.{79})\n", r"\1", log)
    bad = re.findall(r"(?:LaTeX|Package \w+) Warning: (?:Reference|Citation) [`'][^']+' (?:on page \d+ )?undefined[^\n]*"
                     r"|(?:LaTeX|Package \w+) Warning: There were undefined (?:references|citations)\."
                     r"|LaTeX Warning: Label `[^']+' multiply defined", whole)
    assert not bad, f"{paper}: " + "; ".join(sorted(set(bad)))
    limit = _CFG["checks"]["overfull_pt"]
    over = [(float(w), where) for w, where in re.findall(r"Overfull \\hbox \(([\d.]+)pt too wide\) (in [^\n]*)", log)
            if float(w) > limit]
    assert not over, f"{paper}: lines into the margin: " + "; ".join(f"{w:.1f} pt {where}" for w, where in over)


@pytest.mark.parametrize("paper", PAPERS, **_ids)
def test_build_is_clean(paper):
    _clean_log(paper, built(paper))


@pytest.mark.parametrize("paper", _SUPP, **_ids)
def test_supplement_build_is_clean(paper):
    """The supplement builds alone, with no undefined reference and no line into the margin."""
    _clean_log(paper, built(paper, config.supplement(paper, _CFG)))


@pytest.mark.parametrize("paper", PAPERS, **_ids)
def test_within_venue_limits(paper):
    lim = _CFG["papers"][paper]
    if "abstract_words" in lim:
        n = len(re.findall(r"[A-Za-z0-9][\w.'’–-]*", plain(re.sub(r"\\fact\{[^}]*\}", " 0 ", abstract(paper)))))
        assert n <= lim["abstract_words"], f"{paper}: abstract is {n} words, the limit is {lim['abstract_words']}"
    if "pages" in lim:
        pages = int(re.findall(r"\((\d+) pages?", built(paper))[-1])
        assert pages <= lim["pages"], f"{paper}: {pages} pages, the limit is {lim['pages']}"


# --- prose -----------------------------------------------------------------------------

@pytest.mark.parametrize("paper", PAPERS, **_ids)
def test_abbreviations_spelled_out_at_first_use(paper):
    """Writing rule S1: in the abstract and again in the introduction, an abbreviation's first
    use sits inside its expansion; kit.toml [checks] names lists what is named, not abbreviated."""
    names, bad = set(_CFG["checks"]["names"]), []
    for part, tex in (("abstract", abstract(paper)), ("introduction", introduction(paper))):
        text, seen = plain(tex), set()
        for m in ACRONYM.finditer(text):
            a = m.group(1)
            if a in seen or a in names:
                continue
            seen.add(a)
            if text[m.start() - 1:m.start()] != "(":
                bad.append(f"{part}: {a} ({' '.join(text[max(0, m.start() - 40):m.end()].split())})")
    assert not bad, f"{paper}: first use not inside its expansion: " + "; ".join(bad)


@pytest.mark.parametrize("paper", PAPERS, **_ids)
def test_units_joined_by_a_thin_space(paper):
    """511\\,keV, not 511 keV or 511keV: the thin space keeps a number and its unit on one line."""
    bad = []
    d = ROOT / config.paper_dir(paper, _CFG)
    docs = [(n, (d / n).read_text().split("\\begin{document}")[-1]) for n in config.documents(paper, _CFG)]
    for name, tex in [*docs, *((f.name, f.read_text()) for f in sorted((d / "sections").glob("*.tex")))]:
        for i, line in enumerate(tex.split("\n"), 1):
            line = re.sub(r"(?<!\\)%.*", "", line)
            line = re.sub(r"\\(?:fact|cite[a-z]*|claim\*?|ref|label)\*?\{[^}]*\}", "0", line)   # names, not numbers
            line = re.sub(r"\$[^$]*\$", " ", line)
            bad += [f"{name}:{i}: {line[max(0, m.start() - 20):m.end()]}" for m in UNIT.finditer(line)]
    assert not bad, f"{paper}: units not joined by \\,: " + "; ".join(bad)


def _listed(hits):
    return "\n".join(f"  {f}:{i}: {t}" for f, i, t in hits)


@pytest.mark.parametrize("paper", PAPERS, **_ids)
def test_no_em_dash_in_prose(paper):
    """Writing rule R10: no em-dash (--- or the character) in prose; math, comments, \\url and TikZ are not prose."""
    hits = register.em_dashes(register.body_files(paper, _CFG))
    assert not hits, f"{paper}: em-dashes in prose (R10); use a comma, a full stop or a parenthesis:\n" + _listed(hits)


@pytest.mark.parametrize("paper", PAPERS, **_ids)
def test_no_sentence_opens_with_a_bare_pronoun(paper):
    """Writing rule R14: a sentence does not start with It or They, nor with This, These, That or Those
    followed by a verb; name the thing (rules in studykit.wording)."""
    hits = wording.pronoun_openers(((f, i, s) for f, i, s, _ in register._sentences(register.body_files(paper, _CFG))),
                                   _CFG["checks"]["pronoun_opening_ok"])
    assert not hits, f"{paper}: sentences opening with a bare pronoun (R14); name the noun:\n" + _listed(hits)


@pytest.mark.parametrize("paper", PAPERS, **_ids)
def test_others_edits_hold_no_joined_word_or_broken_decade(paper):
    """In the intact sentences of report/edits-<paper>.json: no token that is two words joined ("whiledepth")
    and no three-digit decade ("199s"); rules in studykit.wording. Needs pyspellchecker."""
    f = ROOT / "report" / f"edits-{paper}.json"
    if not f.exists():
        pytest.skip(f"{f.name} not written: this paper has no Overleaf edits log (python -m studykit edits {paper})")
    own = "\n".join(register.paper_files(paper, _CFG).values())
    hits = wording.joined_words(json.loads(f.read_text())["edits"], own, _CFG["checks"]["joined_words_ok"])
    assert not hits, f"{paper}: joined words or broken decades in others' edits:\n" + _listed(hits)


@pytest.mark.parametrize("paper", PAPERS, **_ids)
def test_one_line_per_paragraph(paper):
    """Each prose paragraph of sections/*.tex is one line, as Overleaf writes it: reflow would change nothing."""
    d = ROOT / config.paper_dir(paper, _CFG)
    paths = sorted((d / "sections").glob("*.tex"))
    hits = register.reflow_changes(paths, ROOT)
    assert not hits, f"{paper}: paragraphs over several lines; run `python -m studykit reflow`:\n" + _listed(hits)


# --- LaTeX house style -----------------------------------------------------------------

@pytest.mark.parametrize("paper", PAPERS, **_ids)
def test_every_reference_is_tied_to_its_noun(paper):
    """Table~\\ref{...}, not Table \\ref{...}: the ~ keeps the number on the line of its noun."""
    hits = register.ref_without_tie(register.body_files(paper, _CFG))
    assert not hits, f"{paper}: a \\ref after a plain space; write ~ before it:\n" + _listed(hits)


@pytest.mark.parametrize("paper", PAPERS, **_ids)
def test_table_captions_sit_below_a_tabularx(paper):
    hits = register.caption_above_tabularx(register.paper_files(paper, _CFG))
    assert not hits, f"{paper}: \\caption before \\end{{tabularx}}; put it after:\n" + _listed(hits)


@pytest.mark.parametrize("paper", PAPERS, **_ids)
def test_every_section_has_a_label_on_the_next_line(paper):
    hits = register.section_without_label(register.body_files(paper, _CFG))
    assert not hits, f"{paper}: a \\section without \\label{{sec:...}} on the next line:\n" + _listed(hits)


@pytest.mark.parametrize("paper", PAPERS, **_ids)
def test_no_float_is_placed_with_h(paper):
    """House style: a figure or table floats ([tbp], or [p] for a full page); h or H strands it mid-paragraph."""
    hits = register.float_here(register.paper_files(paper, _CFG))
    assert not hits, (f"{paper}: floats placed with h or H; house style is [tbp], or [p] for a full page:\n"
                      + _listed(hits))


@pytest.mark.parametrize("paper", PAPERS, **_ids)
def test_a_divided_section_opens_with_a_paragraph(paper):
    """Writing rule R2: a \\section of three or more \\subsections opens with a short paragraph saying what it
    does and in what order."""
    hits = register.sections_without_opening(paper, _CFG)
    assert not hits, (f"{paper}: a section of three or more subsections with no paragraph before the first (R2); "
                      "open it with one short paragraph saying what it does and in what order:\n" + _listed(hits))


# --- the rules -------------------------------------------------------------------------

def test_writing_rules_copy_is_the_kits():
    """The repository's copy of the core rules is the installed kit's; `python -m studykit update` refreshes it."""
    copy = ROOT / _CFG["rules"]["copy"]
    assert copy.exists() and copy.read_text() == rules.core(), \
        f"{copy.relative_to(ROOT)} is not the kit's core rules: run `pixi run kit-update`"


def test_agent_rules_part_is_the_kits():
    """The marked part of [rules] agent (CLAUDE.md) is the installed kit's shared agent rules, unedited."""
    name = _CFG["rules"].get("agent")
    if not name:
        pytest.skip("kit.toml sets no [rules] agent")
    f = ROOT / name
    s = rules.state(f.read_text() if f.exists() else "", __version__)
    assert s == "current", {
        "absent": f"{name} has no study-kit markers: run `python -m studykit rules`",
        "outdated": f"{name}: the shared rules are not this kit's: run `pixi run kit-update`",
        "edited": f"{name}: the shared rules were edited by hand; move the edit outside the markers or into "
                  f"study-kit, then run `python -m studykit rules`"}[s]


# --- references: report/references.txt -> references.bib (studykit.references) ------------

from studykit import references as R  # noqa: E402
from studykit import storerefs  # noqa: E402

_refs = pytest.mark.skipif(R.SOURCE == "list" and (not R.LIST.exists() or R.OUT is None),
                           reason="no generated bibliography here (report/references.txt)")
_store = pytest.mark.skipif(R.SOURCE != "store", reason='kit.toml has no [references] source = "store"')
_typed = pytest.mark.skipif(R.SOURCE == "store", reason="the list is generated; `paperstore check` holds each store entry to its record")


def _cited():
    if R.SOURCE == "store":
        return set().union(*(storerefs.cited_keys(p) for p in R.outputs()))
    return R.cited("\n".join(tex_files(R.PAPER).values())) if R.PAPER else set()


def _bibs():
    """[(writeup, its generated references.bib)]; with the store, those of the writeups that cite."""
    if R.SOURCE == "store":
        return [(p, out) for p, out in R.outputs().items() if out.exists() or storerefs.cited_keys(p)]
    return [(R.PAPER, R.OUT)]


def _or_fail(check, *args):
    """The check's result; an input it cannot read fails the test with its one line."""
    try:
        return check(*args)
    except SystemExit as e:
        pytest.fail(str(e), pytrace=False)


def _no_store(what):
    """Skip where there is no paper store; fail where PAPERSTORE names a folder that holds none."""
    if os.environ.get("PAPERSTORE"):
        pytest.fail(f"PAPERSTORE={storerefs.S.STORE} holds no references.bib", pytrace=False)
    pytest.skip(f"{what} not checked against the paper store: none at {storerefs.S.STORE} (set PAPERSTORE)")


def _listed_dois():
    """The list's entries with a DOI; none where the list cannot be read, which every test that reads it reports."""
    try:
        return [e for e in R.entries() if e[1]] if R.LIST.exists() else []
    except R.Unreadable:
        return []


@pytest.mark.skipif(not R.STORE_KEYS, reason='kit.toml has no [references] source = "keys" or "store"')
def test_cited_works_are_the_stores():
    """Every key a writeup cites is the paper store's key for that work, with the same DOI."""
    typed = _or_fail(storerefs.source_problems)
    if not storerefs.here():
        assert not typed, "\n".join(typed)
        _no_store("cited keys")
    bad = typed + _or_fail(storerefs.key_problems)
    assert not bad, "\n".join(bad)


@pytest.mark.skipif(not R.STORE_KEYS, reason='kit.toml has no [references] source = "keys" or "store"')
@pytest.mark.parametrize("paper", PAPERS, **_ids)
def test_the_build_cites_only_keys_the_scanner_read(paper):
    """The build is the witness: every key its .aux cites was found in the source, so none is cited
    through a command or file the kit does not read."""
    bad = []
    for doc in config.documents(paper, _CFG):
        built(paper, doc)
        bad += _or_fail(storerefs.build_problems, paper, _auxes[paper, doc])
    assert not bad, "\n".join(dict.fromkeys(bad))


@_store
def test_reference_list_is_the_stores():
    """Same keys and DOIs as the paper store gives for the cited keys, and no entry the store lacks."""
    if not storerefs.here():
        _no_store("references")
    bad = _or_fail(storerefs.problems)
    assert not bad, "\n".join([*bad, f"then: {storerefs.FIX}"])


@_refs
def test_bibliography_is_current():
    for paper, out in _bibs():
        assert out.exists() and out.read_text() == R.render(paper), f"{out.relative_to(ROOT)} is stale: run `pixi run references`"


@_refs
def test_every_citation_is_in_references_txt():
    missing = _cited() - {k for k, _, _ in R.entries()}
    assert not missing, f"cited but not in {R.LIST.relative_to(ROOT)}: {sorted(missing)}"


@_refs
def test_every_doi_is_cached():
    cache = R.load_cache()
    assert all(d.lower() in cache for _, d, _ in R.entries() if d), "run `pixi run references --fetch`"


@_refs
def test_every_entry_links():
    """Each generated entry carries a field its style prints as a link: a doi, or a url where the
    type prints no doi (misc) or there is no DOI. Only a book or unpublished paper may have neither."""
    bare = []
    for kind, key, body in [e for _, out in _bibs() for e in re.findall(r"^@(\w+)\{([^,]+),(.*?)^\}", out.read_text(), re.S | re.M)]:
        has = lambda f: re.search(rf"^\s*{f}\s*=", body, re.M)  # noqa: E731
        if not (has("url") or has("doi") and kind not in R.PRINT_NO_DOI or kind in R.NO_LINK_TYPES):
            bare.append(key)
    assert not bare, f"entries whose reference cannot link (give url=...): {bare}"


@_refs
def test_the_reference_list_prints_dois_as_links():
    for _, out in _bibs():
        main = (out.parent / "main.tex").read_text()
        style = re.search(r"\\bibliographystyle\{([^}]*)\}", main).group(1)
        assert style not in R.DROP_DOI, f"{style} drops the doi field, so no reference would link"
        assert re.search(r"\\newcommand\*?\{\\doi\}.*\\href\{https://doi\.org/", main), \
            f"{out.parent.name}/main.tex does not define \\doi as a link to doi.org, so the DOIs print as text"


@_refs
@_typed
def test_every_key_matches_its_record():
    """surname + year + word, against the record: a DOI that resolves to another paper fails."""
    cache = R.load_cache()
    bad = [R.key_problem(k, d, o, cache[d.lower()] if d else {}) for k, d, o in R.entries()]
    bad = [b for b in bad if b]
    assert not bad, "keys that do not match their DOI's record:\n" + "\n".join(bad)


@_refs
@_typed
def test_overrides_restyle_but_never_replace():
    """An override fills a gap or restyles a field; it cannot make the entry name a different work."""
    cache = R.load_cache()
    bad = [R.override_problem(k, d, o, cache[d.lower()] if d else {}) for k, d, o in R.entries() if o]
    bad = [b for b in bad if b]
    assert not bad, "overrides that change which work is cited:\n" + "\n".join(bad)


@pytest.mark.slow
@pytest.mark.parametrize("key,doi,over", _listed_dois(), ids=lambda v: v if isinstance(v, str) else "")
@_refs
def test_live_record_renders_as_cached(key, doi, over):
    """Every field, not only the title: an upstream correction to authors, year or pages fails."""
    live = R.render_one(key, doi, over, R.slim(R.fetch(doi)))
    cached = R.render_one(key, doi, over, R.load_cache()[doi.lower()])
    assert live == cached, f"{key}: the registry record changed; review it, then run --refresh"


# --- tables: kit.toml [papers.X] tables = "<module>" --------------------------------------

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


@functools.cache
def _facts(paper):
    """The paper's facts, computed once per test session: every fact recomputes from the study's results
    (about 6 s for slab's paper 1), and these tests only read them."""
    from studykit import sources as S
    return S.facts(paper)


def _tables_module(paper):
    return importlib.import_module(_CFG["papers"][paper]["tables"])


def _table_cases():
    """(paper, table) pairs; a tables module that will not import gives one case that fails with why."""
    cases = []
    for p in PAPERS:
        if "tables" in _CFG["papers"][p]:
            try:
                cases += [(p, n) for n in _tables_module(p).TABLES]
            except Exception as e:
                cases.append((p, f"!{type(e).__name__}: {e}"))
    return cases


def _broken(name):
    if name.startswith("!"):
        pytest.fail(f"kit.toml's tables module does not import: {name[1:]}", pytrace=False)


def _manuscript(paper):
    """main.tex and its sections, each \\fact replaced by its value when the paper has facts, squashed."""
    d = ROOT / config.paper_dir(paper, _CFG)
    text = "\n".join([*((d / n).read_text() for n in config.documents(paper, _CFG)),
                      *(f.read_text() for f in sorted((d / "sections").glob("*.tex")))])
    if "facts" in _CFG["papers"][paper]:
        from studykit import sources as S
        text = S.expand(text, _facts(paper))
    squash = getattr(_tables_module(paper), "squash", None)
    return squash(text) if squash else re.sub(r"\s+", " ", re.sub(r"(?<!\\)%.*", "", text))


@pytest.mark.parametrize("paper,name", _table_cases(), ids=str)
def test_generated_table_is_current(paper, name):
    _broken(name)
    mod, d = _tables_module(paper), config.paper_dir(paper, _CFG)
    assert (mod.OUT / f"{name}.tex").read_text() == mod.render(name), \
        f"{d}/tables/{name}.tex is stale: run the tables script ({_CFG['papers'][paper]['tables']})"


@pytest.mark.parametrize("paper,name", _table_cases(), ids=str)
def test_manuscript_uses_every_table(paper, name):
    """A generated table nothing prints is dead weight: main.tex or a section inputs tables/<name>."""
    _broken(name)
    text, mod = _manuscript(paper), _tables_module(paper)
    assert f"\\input{{tables/{name}}}" in text, f"{paper}: no part of the manuscript inputs tables/{name}"
    if hasattr(mod, "macro"):
        assert mod.macro(name) in text, f"{paper}: no part of the manuscript uses {mod.macro(name)}"


# --- the trip to Overleaf and back -----------------------------------------------------------

@pytest.mark.parametrize("paper", [p for p in PAPERS if (ROOT / config.paper_dir(p, _CFG) / "sources.tex").exists()], **_ids)
def test_every_paper_survives_the_trip(paper):
    """Flattening a paper's markup for Overleaf and putting it back returns every .tex file as it was."""
    from studykit import overleaf as O
    folder = ROOT / config.paper_dir(paper, _CFG)
    m = O.Markup((folder / "sources.tex").read_text(), bool(O.NATBIB.search((folder / "main.tex").read_text())))
    for f in sorted(folder.rglob("*.tex")):
        if f.relative_to(folder).as_posix() in O.LEFT_OUT:
            continue
        marked = f.read_text()
        plain, spans = m.flatten(marked)
        assert all(O.in_comment(plain, x.start()) for x in O.MARKUP.finditer(plain)), f
        assert O.unflatten(plain, spans, plain)[0] == marked, f


# --- release: kit.toml [release] study = "<module>" ------------------------------------------

_release = pytest.mark.skipif("study" not in _CFG.get("release", {}), reason="no [release] study in kit.toml")


ROW_KEYS = ("family", "command", "done", "missing", "blocked", "imported")


def _release_rows():
    study = importlib.import_module(_CFG["release"]["study"])
    rows = [r for r in study.status() if r["family"] not in study.ALWAYS]
    lacking = sorted({k for r in rows for k in ROW_KEYS if k not in r})
    assert not lacking, (f"{_CFG['release']['study']}.status() rows lack {lacking}; each row needs {list(ROW_KEYS)}. "
                         f"Set [release] study in kit.toml only for a module whose status() returns them.")
    return rows


@pytest.mark.release
@_release
def test_nothing_is_imported():
    """Before publishing, every result the paper rests on was made by this repository, from the
    command the study declares (its JSON records the command: common.record() or stamp())."""
    left = [(r["command"], r["imported"]) for r in _release_rows() if r["imported"]]
    assert not left, ("results made elsewhere, rerun them here (pixi run study --rerun-imported):\n"
                      + "\n".join(f"  {c}: {p}" for c, p in left))


@pytest.mark.release
@_release
def test_nothing_is_missing_or_blocked():
    left = [(r["command"], r["blocked"] or r["missing"]) for r in _release_rows() if not r["done"]]
    assert not left, "not done:\n" + "\n".join(f"  {c}: {w}" for c, w in left)


# --- machine paths ---------------------------------------------------------------------------

MACHINE_PATH = re.compile(r"/home/[\w.-]+/|/Users/[\w.-]+/|/mnt/[a-z]/Users/|\b[A-Za-z]:(?:\\+|/)Users(?:\\+|/)|(?<![\w.])/[a-z]/Users/|~/opt/|~/Code/")


def machine_paths(root, allow=(), exclude=()):
    """["file:line: text"] for each line of a tracked text file that names a machine path."""
    r = subprocess.run(["git", "ls-files", "-z"], cwd=root, capture_output=True, text=True, check=True)
    hits = []
    for rel in filter(None, r.stdout.split("\0")):
        if any(fnmatch.fnmatch(rel, g) for g in (*allow, *exclude)):
            continue
        f = Path(root) / rel
        if not f.is_file() or b"\0" in f.read_bytes()[:8192]:
            continue
        for i, line in enumerate(f.read_text(errors="replace").splitlines(), 1):
            if MACHINE_PATH.search(line):
                hits.append(f"{rel}:{i}: {line.strip()[:100]}")
    return hits


@pytest.mark.skipif(not (ROOT / ".git").exists(), reason="not a git checkout")
def test_no_machine_paths():
    """A path that names one machine's home directory fails on every other machine."""
    c = _CFG["checks"]
    hits = machine_paths(ROOT, c["machine_paths_allow"], c["machine_paths_exclude"])
    assert not hits, ("tracked files name a machine path:\n" + "\n".join(f"  {h}" for h in hits)
                      + "\nUse a path relative to the repository, an argument or a kit.toml setting, "
                        "or allow the file in kit.toml [checks] machine_paths_allow = [\"<glob>\"].")


# --- AI disclosure ---------------------------------------------------------------------------

@pytest.mark.parametrize("paper", [p for p in PAPERS if _CFG["checks"]["ai_disclosure"]], **_ids)
def test_ai_disclosure_matches_the_history(paper):
    """The paragraph that discloses AI use names the model families the git history shows (rules in studykit.disclosure).
    A history that cannot be read in full skips the test, with the reason."""
    why = disclosure.unreadable(ROOT)
    if why:
        pytest.skip(f"AI disclosure not checked: {why}")
    d = _CFG["disclosure"]
    fams, total = disclosure.families(ROOT, d["humans"])
    para = disclosure.disclosure_paragraph("\n\n".join(tex_files(paper).values()))
    bad = disclosure.problems(para, fams, total, d["share"])
    assert not bad, (f"{paper}: the AI-tools paragraph does not match the repository history:\n  " + "\n  ".join(bad)
                     + "\nName the models in the paragraph, or list people in kit.toml [disclosure] humans.")


# --- a fresh clone ---------------------------------------------------------------------------

@pytest.mark.slow
@pytest.mark.skipif(bool(os.environ.get("STUDYKIT_FRESH")), reason="already inside the fresh-clone test")
@pytest.mark.skipif(not (ROOT / ".git").exists(), reason="not a git checkout")
def test_fresh_clone():
    """The last commit, cloned clean with an empty HOME, passes the fast tests: no file missing from
    git, no reliance on the home directory. It reuses this Python environment, so it does not prove
    the environment installs. Set [fresh_clone] command in kit.toml to change what runs."""
    cmd = _CFG.get("fresh_clone", {}).get("command", "python -m pytest -q -m \"not slow and not release\"")
    code, output = fresh.run(ROOT, cmd)
    assert code == 0, (f"`{cmd}` failed in a clean clone (exit {code}). This test ran the last commit, not the "
                       f"working tree, in a fresh clone with an empty HOME: commit what is missing, or stop "
                       f"relying on the home directory. Tail of the output:\n" + output[-2000:])


# --- snapshots -------------------------------------------------------------------------------

@pytest.mark.parametrize("folder", _CFG.get("snapshots", {}).get("folders", []), **_ids)
def test_snapshot_matches_its_stamp(folder):
    """The copy of another repository's code equals what its stamp recorded (it does not re-fetch the source)."""
    problems = snapshot.check(ROOT / folder)
    assert problems == [], "\n".join(problems)
