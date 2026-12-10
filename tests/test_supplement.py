"""A paper with a supplement (kit.toml `supplement`): the kit finds both documents and the numbers each prints of the other."""
import subprocess

import pytest

from studykit import config, overleaf, purpose, register, xref
from studykit.testing import TECTONIC

KIT = """[papers.toy]
supplement = "supplement.tex"
"""
MAIN = r"""\documentclass{article}
\usepackage{hyperref}
\input{xref-supplement}
\begin{document}
\section{Results}
\label{sec:toy-results}
The effect is small, see \suppref{tab:first} and \suppref{tab:first}. Equation~(\ref{eq:one}) holds.
\begin{equation}\label{eq:one} a = b \end{equation}

\section{Checks}
Again \suppref{tab:first}, then \suppref{tab:second}, and \suppref{sec:supp}.
\end{document}
"""
SUPP = r"""\documentclass{article}
\usepackage{hyperref}
\renewcommand{\thetable}{S\arabic{table}}
\renewcommand{\thesection}{S\arabic{section}}
\input{xref-main}
\begin{document}
\section{Held tables}
\label{sec:supp}
This holds the tables behind Section~\extref{sec:toy-results} and Eq.~(\extref{eq:one}).
\input{sections/supp-tables}
\end{document}
"""
TABLES = r"""% !TeX root = ../supplement.tex
\begin{table}[h]\caption{One.}\label{tab:first}\end{table}
\begin{table}[h]\caption{Two.}\label{tab:second}\end{table}
"""


@pytest.fixture
def toy(tmp_path):
    (tmp_path / "kit.toml").write_text(KIT)
    d = tmp_path / "toy"
    (d / "sections").mkdir(parents=True)
    (d / "main.tex").write_text(MAIN)
    (d / "supplement.tex").write_text(SUPP)
    (d / "sections" / "supp-tables.tex").write_text(TABLES)
    return tmp_path, config.load(tmp_path)


def test_documents_lists_the_supplement(toy):
    _, cfg = toy
    assert config.documents("toy", cfg) == ["main.tex", "supplement.tex"]
    assert config.supplement("toy", cfg) == "supplement.tex"
    assert config.documents("none", cfg) == ["main.tex"] and config.supplement("none", cfg) is None


def test_labels_and_references_are_read_with_the_inputs_spliced_in(toy):
    _, cfg = toy
    assert xref.labels("toy", "supplement", cfg) == ["sec:supp", "tab:first", "tab:second"]
    assert xref.labels("toy", "main", cfg) == ["sec:toy-results", "eq:one"]
    assert [l for c, l in xref.references("toy", "main", cfg) if c == "suppref"] == ["tab:first", "tab:first", "tab:first", "tab:second", "sec:supp"]


def test_a_label_without_a_known_prefix_has_no_noun():
    assert xref.noun("tab:x") == "Table" and xref.noun("sec:y") == "Section"
    with pytest.raises(ValueError, match="no known prefix"):
        xref.noun("lstar")


def test_aux_numbers_are_read_and_odd_ones_refused():
    aux = r"\newlabel{tab:a}{{S3}{4}{x}{table.S3}{}}" + "\n" + r"\newlabel{sec:b}{{2.1\relax }{4}}"
    assert xref.aux_numbers(aux) == {"tab:a": "S3", "sec:b": "2.1"}
    with pytest.raises(ValueError, match="cannot print"):
        xref.aux_numbers(r"\newlabel{tab:a}{{no way}{4}}")


def test_a_reference_to_no_label_or_an_unknown_noun_is_listed(toy):
    root, cfg = toy
    assert xref.unresolved("toy", cfg) == []
    d = root / "toy"
    (d / "main.tex").write_text(MAIN.replace("\\suppref{tab:second}", "\\suppref{tab:nothere}"))
    (d / "supplement.tex").write_text(SUPP.replace("\\extref{eq:one}", "\\suppref{eq:one}"))
    bad = xref.unresolved("toy", cfg)
    assert any("tab:nothere" in b and "names no label" in b for b in bad)
    assert any("uses \\extref" in b for b in bad)


def test_the_supplement_must_follow_the_order_of_first_mention(toy):
    root, cfg = toy
    assert xref.order_problems("toy", cfg) == []
    d = root / "toy"
    (d / "sections" / "supp-tables.tex").write_text(TABLES.replace("tab:first", "tab:tmp").replace("tab:second", "tab:first").replace("tab:tmp", "tab:second"))
    assert "main text first mentions ['tab:first', 'tab:second'] but the supplement holds ['tab:second', 'tab:first']" in xref.order_problems("toy", cfg)[0]
    (d / "main.tex").write_text(MAIN.replace(", then \\suppref{tab:second}", ""))
    assert "never mentioned in the main text: ['tab:second']" in xref.order_problems("toy", cfg)[0]


def test_render_needs_a_number_for_every_label(toy):
    _, cfg = toy
    with pytest.raises(KeyError, match="tab:second"):
        xref.render("toy", "supplement", {"sec:supp": "S1", "tab:first": "S1"}, cfg)


def test_the_purpose_plan_reads_the_supplement_sections(toy):
    d = toy[0] / "toy"
    plain = purpose.sections(purpose.manuscript(d))
    both = purpose.sections(purpose.manuscript(d, "supplement.tex"))
    assert [t for t, _, _ in plain] == ["Results", "Checks"]
    assert [t for t, _, _ in both] == ["Results", "Checks", "Held tables"]


def test_register_reads_both_documents(toy):
    _, cfg = toy
    names = set(register.body_files("toy", cfg))
    assert {"toy/main.tex", "toy/supplement.tex", "toy/sections/supp-tables.tex"} <= names


def test_overleaf_flattens_the_supplement_like_the_paper():
    src = "\\makeatletter\n\\factdef{gain}{12}{gain}\n"
    plain, _ = overleaf.Markup(src, natbib=False).flatten("\\input{sources}\nThe gain is \\fact{gain}\\,\\%.\n")
    assert plain == "The gain is 12\\,\\%.\n"


needs_tectonic = pytest.mark.skipif(not TECTONIC.exists(), reason="no paper environment here (pixi install -e paper)")


@needs_tectonic
def test_both_documents_print_the_other_ones_numbers(toy):
    root, cfg = toy
    new = xref.current("toy", TECTONIC, cfg)
    d = root / "toy"
    for k, v in new.items():
        (d / xref.filename(k)).write_text(v)
    assert "\\extlabel{tab:second}{Table}{S2}" in new["supplement"]
    assert "\\extlabel{eq:one}{Equation}{1}" in new["main"]
    assert xref.current("toy", TECTONIC, cfg) == new          # settled: a second run changes nothing
    (root / "out").mkdir()
    for doc in ("main.tex", "supplement.tex"):
        r = subprocess.run([str(TECTONIC), "--keep-logs", "--outdir", str(root / "out"), str(d / doc)], capture_output=True, text=True)
        assert r.returncode == 0, r.stdout + r.stderr
    text = subprocess.run([str(TECTONIC.parent / "pdftotext"), str(root / "out" / "main.pdf"), "-"], capture_output=True, text=True).stdout
    flat = " ".join(text.split())
    # a table's first mention in a section carries the note, a repeat in the section does not, the next section repeats it
    assert "see Table S1 (Supplementary Material) and Table S1." in flat
    assert "Again Table S1 (Supplementary Material), then Table S2 (Supplementary Material), and Section S1 (Supplementary Material)." in flat
    assert flat.count("(Supplementary Material)") == 4


@needs_tectonic
def test_a_reference_to_a_missing_label_stops_the_build(toy):
    root, cfg = toy
    d = root / "toy"
    for k, v in xref.current("toy", TECTONIC, cfg).items():
        (d / xref.filename(k)).write_text(v)
    (d / "main.tex").write_text(MAIN.replace("\\suppref{tab:second}", "\\suppref{tab:nothere}"))
    (root / "out2").mkdir()
    r = subprocess.run([str(TECTONIC), "--outdir", str(root / "out2"), str(d / "main.tex")], capture_output=True, text=True)
    assert r.returncode != 0 and "no label `tab:nothere'" in r.stdout + r.stderr
