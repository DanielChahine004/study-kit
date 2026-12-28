"""The kit's own checks: its rules ship, its figure style saves a clean figure and refuses a covered one."""
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from studykit import fresh, purpose, reflow, rules, snapshot
from studykit.figures import label_panels, legends_clear, panel_letters, panels, panels_labelled, pdf_panels, plt, save
from studykit import testing
from studykit.testing import figure_floats, letters_missing, machine_paths


def test_rules_ship_with_the_kit():
    assert rules.core().startswith("# Writing rules")


def test_a_clean_figure_saves(tmp_path):
    fig, ax = plt.subplots(figsize=(3, 2))
    ax.plot([0, 1], [0, 0.1], label="low")
    ax.set_ylim(0, 1)
    ax.legend(loc="upper right")
    ax.set_xlabel("x (mm)")
    ax.set_ylabel("y (a.u.)")
    fig.tight_layout()
    save(fig, tmp_path / "f.pdf")
    assert (tmp_path / "f.pdf").read_bytes().startswith(b"%PDF")


def test_a_legend_over_the_data_is_refused():
    fig, ax = plt.subplots(figsize=(3, 2))
    ax.plot([0, 1], [0, 1], label="diagonal")
    ax.legend(loc="center")
    with pytest.raises(AssertionError, match="legend covers"):
        legends_clear(fig)


def test_a_legend_past_the_top_is_refused():
    """The reflector figure of the optics paper: a figure legend anchored above the panels, cropped in the PDF."""
    from studykit.figures import lettering_inside
    fig, axs = plt.subplots(1, 2, figsize=(6.2, 1.9))
    for ax in axs:
        ax.plot([0, 1], [0, 1], label="a long series label")
    fig.legend(*axs[0].get_legend_handles_labels(), loc="upper center", bbox_to_anchor=(0.5, 1.08))
    fig.tight_layout()
    with pytest.raises(AssertionError, match="cropped"):
        lettering_inside(fig)


# --- panel letters ---------------------------------------------------------------------------

def test_panels_ignore_a_colourbar_a_twin_and_an_inset():
    fig, (a, b) = plt.subplots(1, 2, figsize=(6, 2.4))
    im = a.imshow([[0, 1], [1, 0]])
    fig.colorbar(im, ax=a)
    b.twinx()
    b.inset_axes([0.6, 0.6, 0.3, 0.3])
    assert panels(fig) == [a, b]


def test_label_panels_letters_a_grid_in_reading_order_keeping_text_and_is_idempotent():
    fig, axs = plt.subplots(2, 3, figsize=(6, 3))
    axs[0, 1].set_title("middle", loc="left")
    axs[1, 0].set_title("centre text")
    label_panels(fig)
    flat = [ax for row in axs for ax in row]
    assert [ax.get_title(loc="left") for ax in flat] == ["(a)", "(b) middle", "(c)", "(d) centre text", "(e)", "(f)"]
    assert axs[1, 0].get_title() == ""
    label_panels(fig)
    assert [ax.get_title(loc="left") for ax in flat][:2] == ["(a)", "(b) middle"] and panel_letters(fig) == list("abcdef")


def test_save_wants_panels_lettered(tmp_path):
    fig, axs = plt.subplots(1, 2, figsize=(5, 2))
    with pytest.raises(AssertionError, match=r"2 panels.*missing \(a\), \(b\).*label_panels.*panels=N.*panel_labels = false"):
        save(fig, tmp_path / "f.pdf", look=False)
    save(fig, tmp_path / "one.pdf", panels=1, look=False)
    assert pdf_panels(tmp_path / "one.pdf") is None
    label_panels(fig)
    save(fig, tmp_path / "two.pdf", look=False)
    assert pdf_panels(tmp_path / "two.pdf") == 2


def test_save_passes_single_panels_and_the_count_round_trips(tmp_path):
    fig, ax = plt.subplots(figsize=(3, 2))
    im = ax.imshow([[0, 1], [1, 0]])
    fig.colorbar(im, ax=ax)
    save(fig, tmp_path / "one.pdf", look=False)
    assert pdf_panels(tmp_path / "one.pdf") is None and b"Keywords" not in (tmp_path / "one.pdf").read_bytes()
    fig, axs = plt.subplots(1, 3, figsize=(6, 2))
    for ax in axs:
        ax.plot(range(500), [i % 7 for i in range(500)])
    label_panels(fig)
    save(fig, tmp_path / "three.pdf", look=False)
    assert pdf_panels(tmp_path / "three.pdf") == 3


def test_letters_drawn_with_fig_text_count(tmp_path):
    fig, axs = plt.subplots(1, 2, figsize=(5, 2))
    fig.text(0.02, 0.9, "(a)")
    fig.text(0.52, 0.9, "(b) right")
    save(fig, tmp_path / "f.pdf", look=False)
    assert pdf_panels(tmp_path / "f.pdf") == 2


def test_the_caption_parser_finds_every_letter_form():
    assert letters_missing("(a) Bound. (b) Ratio. (c) Fit.", 3) == []
    assert letters_missing("(a) Bound. (c) Fit.", 3) == ["b"]
    for form in ("(a to c)", "(a--c)", "(a-c)", "(a)--(c)", "(a) to (c)", "(a\u2013c)", "(a, b and c)"):
        assert letters_missing(f"Three views {form} of the bound.", 3) == [], form
    assert letters_missing("Panels (a to c).", 4) == ["d"]


def test_figure_floats_handle_nested_braces_and_comments():
    tex = ("\\begin{figure}\n\\includegraphics[width=\\linewidth]{figures/a.pdf}\n"
           "\\caption{(a) The $\\mathcal{N}$ bound {nested {deep}}. (b) The ratio.}\n\\label{fig:a}\n\\end{figure}\n"
           "% \\begin{figure}\\includegraphics{x.pdf}\\caption{gone}\\end{figure}\n"
           "\\begin{figure*}\\includegraphics{b}\\includegraphics{c}\\caption{Two.}\\end{figure*}")
    first, second = figure_floats(tex)
    assert len(figure_floats(tex)) == 2 and first["label"] == "fig:a" and first["files"] == ["figures/a.pdf"]
    assert first["caption"].endswith("(b) The ratio.") and letters_missing(first["caption"], 2) == []
    assert second["files"] == ["b", "c"] and letters_missing(second["caption"], 2) == ["a", "b"]


def test_panels_counts_subfigures_and_an_image_grid_and_a_twin_by_grouping():
    from mpl_toolkits.axes_grid1 import ImageGrid
    fig = plt.figure(figsize=(6, 2))
    for sf in fig.subfigures(1, 2):
        sf.subplots()
    assert len(panels(fig)) == 2
    fig = plt.figure(figsize=(6, 4))
    grid = ImageGrid(fig, 111, nrows_ncols=(2, 2))
    assert len(panels(fig)) == 4 and panels(fig) == list(grid)
    fig, ax = plt.subplots(1, 2)
    t = ax[0].twinx()
    t.set_position([0.2, 0.2, 0.2, 0.2])           # moved: still a twin
    assert panels(fig) == list(ax)


def test_stray_letters_are_ignored_and_a_wrong_count_has_a_working_fix(tmp_path):
    fig, axs = plt.subplots(1, 2, figsize=(5, 2))
    label_panels(fig)
    axs[0].text(0.5, 0.5, "(i) diffusive regime")
    axs[1].set_title("(s) time", loc="right")
    fig.text(0.5, 0.5, "(c) extra")
    save(fig, tmp_path / "a.pdf", look=False)
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(5, 2))
    holder = fig.add_axes([0.4, 0.4, 0.2, 0.1])
    holder.axis("off")
    label_panels([a1, a2])
    with pytest.raises(AssertionError, match=r"missing \(c\).*label_panels\(\[ax1, ax2\]\).*panels=N"):
        save(fig, tmp_path / "b.pdf", look=False)
    save(fig, tmp_path / "c.pdf", panels=2, look=False)
    assert pdf_panels(tmp_path / "c.pdf") == 2
    big = plt.figure()
    for i in range(27):
        big.add_axes([0.01 * i, 0.1, 0.005, 0.1])
    with pytest.raises(AssertionError, match="more than the 26 letters.*panels=N"):
        panels_labelled(big)


def test_label_panels_keeps_fonts_replaces_a_wrong_letter_and_keeps_a_centre_title():
    fig, axs = plt.subplots(1, 3, figsize=(7, 2))
    axs[0].set_title("bold one", loc="left", fontsize=10, fontweight="bold")
    axs[1].set_title("(c) wrong")
    axs[2].set_title("left", loc="left")
    axs[2].set_title("centre")
    label_panels(fig)
    left = axs[0]._left_title
    assert left.get_text() == "(a) bold one" and left.get_fontsize() == 10 and left.get_fontweight() == "bold"
    assert axs[1].get_title(loc="left") == "(b) wrong" and axs[1].get_title() == ""
    assert axs[2].get_title(loc="left") == "(c) left" and axs[2].get_title() == "centre"
    label_panels(fig, fontsize=7)
    assert axs[0]._left_title.get_fontsize() == 7 and axs[0].get_title(loc="left") == "(a) bold one"


def test_the_caption_parser_ignores_math_and_other_figures_and_reads_tex_spacing():
    assert letters_missing(r"Fig.~\ref{fig:x}(a) and Figure 3 (b) show $(a)$ and \(b\).", 2) == ["a", "b"]
    assert letters_missing(r"(a)~to~(c) and (a,~b)", 3) == []
    assert letters_missing(r"Panels (a\,--\,c).", 3) == []
    assert letters_missing(r"(a) one. (b) two.", 3) == ["c"]


def test_a_short_caption_and_a_subfigure_label():
    tex = (r"\begin{figure}\includegraphics{a}\includegraphics{b}"
           r"\caption[Short {x} [y]]{(a) one. (b) two with {nest}.}\label{fig:outer}\end{figure}"
           r"\begin{figure}\begin{subfigure}\includegraphics{c}\label{sub:c}\end{subfigure}"
           r"\begin{subfigure}\includegraphics{d}\label{sub:d}\end{subfigure}\caption{Both.}\label{fig:two}\end{figure}")
    one, two = figure_floats(tex)
    assert one["caption"] == "(a) one. (b) two with {nest}." and letters_missing(one["caption"], 2) == []
    assert two["label"] == "fig:two" and two["subfigures"] == 2


def test_the_manuscript_is_followed_through_its_inputs_and_an_unreadable_one_is_one_failing_case(tmp_path, monkeypatch):
    d = tmp_path / "p"
    (d / "sections").mkdir(parents=True)
    (d / "main.tex").write_text("\\input{sections/a}\n% \\input{sections/commented}\n\\include{b}\n")
    (d / "sections/a.tex").write_text("\\input{sections/deep}")
    (d / "sections/deep.tex").write_text("x")
    (d / "b.tex").write_text("y")
    cfg = {"papers": {"p": {}}, "checks": {"panel_labels": True, "panel_labels_allow": []}}
    monkeypatch.setattr(testing, "ROOT", tmp_path)
    monkeypatch.setattr(testing, "_CFG", cfg)
    monkeypatch.setattr(testing, "PAPERS", ["p"])
    assert sorted(testing.paper_tex("p")) == ["b", "main.tex", "sections/a", "sections/deep"]
    assert testing._panel_cases() == []
    (d / "sections/deep.tex").unlink()
    (case,) = testing._panel_cases()
    assert case[:3] == ("p", "unreadable", -1) and "sections/deep" in case[3]
    (d / "main.tex").unlink()
    (case,) = testing._panel_cases()
    assert case[1] == "unreadable" and "main.tex" in case[3]


# --- reflow ----------------------------------------------------------------------------------

def test_reflow_joins_prose_lines_and_leaves_floats_alone():
    src = "First line of a\nparagraph that wraps.\n\n\\begin{equation}\na =\nb\n\\end{equation}\n\\section{Next}\nMore\ntext.\n"
    assert reflow.reflow(src) == ("First line of a paragraph that wraps.\n\n\\begin{equation}\na =\nb\n\\end{equation}\n"
                                  "\\section{Next}\nMore text.\n")


def test_reflow_defaults_to_every_papers_sections(tmp_path):
    for d in ("one", "two/x"):
        (tmp_path / d / "sections").mkdir(parents=True)
    (tmp_path / "kit.toml").write_text('[papers.one]\n[papers.two]\ndir = "two/x"\n')
    (tmp_path / "one/sections/a.tex").write_text("a\nb\n")
    (tmp_path / "two/x/sections/b.tex").write_text("c\nd\n")
    from studykit import config
    paths = reflow.default_paths(config.load(tmp_path))
    assert [p.relative_to(tmp_path).as_posix() for p in paths] == ["one/sections/a.tex", "two/x/sections/b.tex"]
    reflow.main(paths)
    assert (tmp_path / "one/sections/a.tex").read_text() == "a b\n" and (tmp_path / "two/x/sections/b.tex").read_text() == "c d\n"


# --- fresh clone -----------------------------------------------------------------------------

def repo_with(tmp_path, files):
    repo = tmp_path / "r"
    repo.mkdir()
    for name, text in files.items():
        (repo / name).write_text(text)
    for args in (["init", "-q", "-b", "main"], ["config", "user.name", "t"], ["config", "user.email", "t@example.com"],
                 ["add", "."], ["commit", "-qm", "c"]):
        subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)
    return repo


def test_fresh_run_passes_and_fails_with_the_commands_status(tmp_path):
    repo = repo_with(tmp_path, {"a.txt": "x"})
    code, out = fresh.run(repo, "cat a.txt")
    assert (code, out) == (0, "x")
    code, out = fresh.run(repo, "echo oops >&2; exit 3")
    assert code == 3 and "oops" in out


def test_fresh_run_sees_only_the_commit_and_an_empty_home(tmp_path, monkeypatch):
    repo = repo_with(tmp_path, {"a.txt": "x"})
    (repo / "uncommitted.txt").write_text("y")
    monkeypatch.setenv("PAPERSTORE", "/somewhere")
    code, out = fresh.run(repo, "ls; echo HOME=$(ls -A $HOME | wc -l); echo STORE=${PAPERSTORE-unset} "
                                "NOUPDATE=$STUDYKIT_NO_UPDATE FRESH=$STUDYKIT_FRESH; pwd")
    assert code == 0
    assert "a.txt" in out and "uncommitted.txt" not in out
    assert "HOME=0" in out and "STORE=unset NOUPDATE=1 FRESH=1" in out and out.strip().endswith("/repo")


# --- machine paths ---------------------------------------------------------------------------

def test_machine_paths_are_flagged_unless_excluded_or_allowed(tmp_path):
    repo = repo_with(tmp_path, {"a.py": "p = '/home/someone/x'\n", "b.py": "fine = 1\n", "c.lock": "/Users/me/x\n",
                                "d.json": "{\"p\": \"C:\\\\Users\\\\me\"}\n", "e.sh": "cd ~/opt/tool\n",
                                "bin.dat": "\0/home/someone/x\n"})
    hits = machine_paths(repo, exclude=["*.lock"])
    assert sorted(h.split(":")[0] for h in hits) == ["a.py", "d.json", "e.sh"]
    assert hits[0].startswith("a.py:1:")
    assert machine_paths(repo, allow=["*.py", "*.json"], exclude=["*.lock", "*.sh"]) == []


def test_fresh_clone_keeps_the_origin_url_and_reports_a_failed_clone(tmp_path):
    repo = repo_with(tmp_path, {"a.txt": "x"})
    subprocess.run(["git", "remote", "add", "origin", "https://github.com/x/y.git"], cwd=repo, check=True)
    assert fresh.run(repo, "git remote get-url origin") == (0, "https://github.com/x/y.git\n")
    code, out = fresh.run(tmp_path / "nowhere", "true")
    assert code != 0 and "git clone failed" in out


def test_fresh_run_times_out(tmp_path):
    code, out = fresh.run(repo_with(tmp_path, {"a.txt": "x"}), "sleep 5", timeout=1)
    assert code != 0 and "timed out" in out


def test_more_machine_path_forms_and_a_git_failure(tmp_path):
    repo = repo_with(tmp_path, {"a.py": "C:/Users/me/x\n", "b.py": "/c/Users/me/x\n", "c.py": "~/Code/proj\n",
                                "d.py": "see ./a/Users/ok\n"})
    assert sorted(h.split(":")[0] for h in machine_paths(repo)) == ["a.py", "b.py", "c.py"]
    plain = tmp_path / "plain"
    plain.mkdir()
    with pytest.raises(subprocess.CalledProcessError):
        machine_paths(plain)


# --- snapshots -------------------------------------------------------------------------------

def commit_all(repo, files):
    for name, text in files.items():
        (repo / name).parent.mkdir(parents=True, exist_ok=True)
        (repo / name).write_text(text)
    for args in (["add", "."], ["commit", "-qm", "c"]):
        subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)
    return subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, check=True, capture_output=True, text=True).stdout.strip()


def test_snapshot_is_stamped_and_checked(tmp_path):
    repo = repo_with(tmp_path, {"a.py": "1\n"})
    full = commit_all(repo, {"src/b.py": "2\n"})
    dest = tmp_path / "paper"
    snapshot.take("code/x", repo, "HEAD", root=dest)
    folder = dest / "code/x"
    stamp = json.loads((folder / ".snapshot.json").read_text())
    assert stamp["commit"] == full and len(full) == 40 and "paths" not in stamp
    assert stamp["source"] == "r" and "/" not in json.dumps(stamp).replace(stamp["sha256"], "")
    assert snapshot.check(folder) == []
    (folder / "__pycache__").mkdir()
    (folder / "__pycache__/x.pyc").write_bytes(b"junk")
    assert snapshot.check(folder) == []
    (folder / "a.py").write_text("edited\n")
    assert "no longer matches its stamp" in snapshot.check(folder)[0]
    (folder / "a.py").write_text("1\n")
    (folder / "extra.py").write_text("x")
    assert snapshot.check(folder) != []
    (folder / "extra.py").unlink()
    (folder / "src/b.py").unlink()
    assert snapshot.check(folder) != []
    assert ".snapshot.json" in snapshot.check(tmp_path)[0]


def test_snapshot_paths_and_a_newer_commit(tmp_path):
    repo = repo_with(tmp_path, {"a.py": "1\n"})
    commit_all(repo, {"src/b.py": "2\n", "docs/c.md": "3\n"})
    snapshot.take("c", repo, paths=["src"], root=tmp_path)
    assert sorted(p.name for p in (tmp_path / "c").iterdir()) == [".snapshot.json", "src"]
    assert json.loads((tmp_path / "c/.snapshot.json").read_text())["paths"] == ["src"]
    commit_all(repo, {"a.py": "new\n"})
    subprocess.run(["git", "rm", "-q", "a.py"], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-qm", "rm"], cwd=repo, check=True)
    snapshot.take("c", repo, "HEAD~1", root=tmp_path)
    assert (tmp_path / "c/a.py").read_text() == "new\n" and (tmp_path / "c/src/b.py").exists()
    snapshot.take("c", repo, root=tmp_path)
    assert not (tmp_path / "c/a.py").exists() and (tmp_path / "c/src/b.py").exists() and snapshot.check(tmp_path / "c") == []


def test_snapshot_from_a_url_stores_the_github_name(tmp_path):
    repo = repo_with(tmp_path, {"a.py": "1\n"})
    subprocess.run(["git", "remote", "add", "origin", "git@github.com:me/thing.git"], cwd=repo, check=True)
    snapshot.take("c", repo, root=tmp_path)
    assert json.loads((tmp_path / "c/.snapshot.json").read_text())["source"] == "https://github.com/me/thing"
    snapshot.take("d", f"file://{repo}", root=tmp_path)
    assert (tmp_path / "d/a.py").exists() and json.loads((tmp_path / "d/.snapshot.json").read_text())["source"] == "r"


# --- purpose plan ----------------------------------------------------------------------------

MS = r"""
\documentclass{article}
\begin{document}
\begin{abstract}
One sentence. Another one.
\end{abstract}
Text before any section is in no section.

\section{Introduction}
\label{sec:intro}
First paragraph
over two lines.

% a comment-only paragraph

Second paragraph with an equation
\begin{equation}
a = b
\end{equation}
that continues it.

\begin{figure}[t]
\caption{A float alone is no paragraph.}
\end{figure}

\label{x}
\FloatBarrier
\input{tables/t}
\newpage

\section{Method \emph{used}}
\subsection{Sub}
Paragraph one of the method.

\begin{equation}
c = d
\end{equation}

where $c$ is defined here, so this continues the paragraph.

\begin{itemize}
\item an item

\item another item
\end{itemize}

\subsection{Other}

Paragraph in a subsection.

\begin{table*}
\caption{no}
\end{table*}
\appendix
\section*{Appendix}
Only one.
"""


def plan(**kw):
    sec = {"Introduction": ("a job", ["p1", "p2"]), "Method used": ("a job", ["p1", "p2", "p3"]), "Appendix": ("a job", ["p1"])}
    sec.update(kw.get("sections", {}))
    out = ["# Purpose plan: p", "", "Claim: " + kw.get("claim", "the claim"), "", "## Abstract", "Job: a job", "1. s1", "2. s2"]
    for h, (job, ents) in sec.items():
        if h:
            out += ["", f"## {h}", f"Job: {job}" if job else ""] + [f"{i}. {e}" for i, e in enumerate(ents, 1)]
    return "\n".join(out) + "\n"


def test_paragraphs_count_prose_blocks_by_section():
    assert purpose.paragraphs(MS) == {"Introduction": 2, "Method \\emph{used}": 3, "Appendix": 1}
    (title, label, blocks), *_ = purpose.sections(MS)
    assert (title, label) == ("Introduction", "sec:intro") and blocks[0] == "First paragraph over two lines."


def test_the_purpose_check_passes_a_matching_plan_and_accepts_a_label_heading():
    secs = purpose.sections(MS)
    assert purpose.problems(plan(), secs) == []
    assert purpose.problems(plan(sections={"sec:intro": ("job", ["a", "b"]), "Introduction": (None, [])}).replace(
        "## Introduction\n\n", ""), secs) == []


@pytest.mark.parametrize("kw,message", [
    ({"claim": ""}, "no non-empty `Claim:`"),
    ({"sections": {"Introduction": ("", ["p1", "p2"])}}, "'Introduction' has no `Job:`"),
    ({"sections": {"Method used": ("j", ["p1", "p2"])}}, "plan has 2 paragraph points but the manuscript has 3 paragraphs. Change the plan first, then the text"),
    ({"sections": {"Method used": ("j", ["p1", "", "p3"])}}, "1 empty numbered entry"),
    ({"sections": {"Results": ("j", ["p1"])}}, "plan heading 'Results' matches no \\section"),
])
def test_the_purpose_check_names_each_failure(kw, message):
    bad = purpose.problems(plan(**kw), purpose.sections(MS))
    assert any(message in b for b in bad), bad


def test_the_purpose_check_needs_the_abstract_and_every_section():
    secs = purpose.sections(MS)
    no_abs = plan().replace("## Abstract\nJob: a job\n1. s1\n2. s2\n", "")
    assert any("no `## Abstract`" in b for b in purpose.problems(no_abs, secs))
    assert any("Abstract has no numbered" in b for b in purpose.problems(plan().replace("1. s1\n2. s2\n", ""), secs))
    assert any("\\section{Appendix} has no" in b for b in purpose.problems(plan().replace("## Appendix", "## Other"), secs))


def test_the_missing_plan_file_is_one_failing_case(tmp_path, monkeypatch):
    d = tmp_path / "p"
    d.mkdir()
    (d / "main.tex").write_text(MS)
    cfg = {"papers": {"p": {"purpose": "report/purpose-p.md"}}, "checks": {}}
    monkeypatch.setattr(testing, "ROOT", tmp_path)
    monkeypatch.setattr(testing, "_CFG", cfg)
    with pytest.raises(AssertionError, match=r"purpose-p.md does not exist.*python -m studykit purpose p"):
        testing.test_purpose_plan_covers_the_paper("p")
    (tmp_path / "report").mkdir()
    (tmp_path / "report/purpose-p.md").write_text(plan(sections={"Method used": ("j", ["p1"])}))
    with pytest.raises(AssertionError, match="has 3 paragraphs"):
        testing.test_purpose_plan_covers_the_paper("p")
    (tmp_path / "report/purpose-p.md").write_text(plan())
    testing.test_purpose_plan_covers_the_paper("p")


def test_the_skeleton_fails_until_filled_and_then_passes(tmp_path):
    (tmp_path / "main.tex").write_text(MS)
    skel = purpose.skeleton("p", purpose.manuscript(tmp_path))
    assert skel.count("<!--") == 2 + 6 and "1. <!-- First paragraph over two lines. -->" in skel
    secs = purpose.sections(MS)
    assert len(purpose.problems(skel, secs)) >= 5          # claim, jobs and every empty entry
    filled = re.sub(r"^Claim: ", "Claim: c", skel, flags=re.M)
    filled = re.sub(r"^Job: ", "Job: j", filled, flags=re.M)
    filled = re.sub(r"^(\d+\.) <!--.*?-->", r"\1 point", filled, flags=re.M)
    assert purpose.problems(filled, secs) == []



def test_purpose_plan_allows_a_captions_heading():
    from studykit import purpose
    tex = "\\begin{abstract}A.\\end{abstract}\n\\section{Method}\n\nOne paragraph.\n"
    plan = "# Purpose plan: p\n\nClaim: c\n\n## Abstract\nJob: j\n1. s\n\n## Method\nJob: j\n1. p\n\n## Captions\nJob: j\n1. fig one\n"
    assert purpose.problems(plan, purpose.sections(tex)) == []


def test_a_block_of_setup_commands_is_not_a_paragraph():
    from studykit import purpose
    tex = ("\\section{Conclusion}\n\nOne paragraph of prose.\n\n"
           "\\begin{appendices}\\counterwithin*{figure}{section}\\renewcommand{\\thefigure}{A}\n\n"
           "\\textit{Objective.} A second paragraph.\n")
    assert purpose.paragraphs(tex) == {"Conclusion": 2}


# --- figure look (writing rules F1-F8) -----------------------------------------------------------

def _fig(**kw):
    fig, ax = plt.subplots(figsize=(3, 2), **kw)
    return fig, ax


def _labelled(ax):
    ax.set_xlabel("x (mm)")
    ax.set_ylabel("y (a.u.)")


def test_ink_dark():
    from studykit.figures import ink_dark
    fig, ax = _fig()
    ax.plot([0, 1], [0, 1])
    _labelled(ax)
    ink_dark(fig)
    ax.spines["left"].set_edgecolor("#bbbbbb")
    with pytest.raises(AssertionError, match="spine left is #bbbbbb"):
        ink_dark(fig)
    ax.spines["left"].set_edgecolor("black")
    ax.set_ylabel("y", color="#c0c0c0")
    with pytest.raises(AssertionError, match="y label"):
        ink_dark(fig)


def test_series_distinct():
    from studykit.figures import ramp, series_distinct
    fig, ax = _fig()
    for i, c in enumerate(ramp(6)):
        ax.plot([0, 1], [i, i + 1], color=c, marker="o", linestyle="-", label=f"s{i}")
    series_distinct(fig)                                   # an ordered ramp of one marker passes
    fig, ax = _fig()
    ax.plot([0, 1], [0, 1], color="#1c5cab", marker="o", ls="-", label="a")
    ax.plot([0, 1], [1, 2], color="#c8553d", marker="o", ls="-", label="b")        # luminances 0.33 and 0.42
    with pytest.raises(AssertionError, match="colour alone"):
        series_distinct(fig)
    fig, ax = _fig()
    ax.plot([0, 1], [0, 1], color="#1c5cab", marker="o", label="a")
    ax.plot([0, 1], [1, 2], color="#c8553d", marker="s", ls="solid", label="b")
    series_distinct(fig)
    fig, ax = _fig()                                       # "-" and "solid" are one style; unlabelled lines are ignored
    ax.plot([0, 1], [0, 1], color="#1c5cab", marker="None", ls="-", label="a")
    ax.plot([0, 1], [1, 2], color="#c8553d", marker="", ls="solid", label="b")
    ax.plot([0, 1], [1, 2], color="#c8553d", marker="", ls="solid")
    with pytest.raises(AssertionError, match="colour alone"):
        series_distinct(fig)


def test_ramp_is_monotonic_and_default_series_differ():
    from studykit.figures import CATEGORIES, ramp, series, series_distinct
    from matplotlib.colors import to_rgb
    lum = [0.2126 * r + 0.7152 * g + 0.0722 * b for r, g, b in map(to_rgb, ramp(6))]
    assert all(a > b for a, b in zip(lum, lum[1:]))
    assert len(CATEGORIES) >= 6
    fig, ax = _fig()
    for i in range(len(CATEGORIES)):
        ax.plot([0, 1], [i, i + 1], **series(i), label=f"s{i}")
    series_distinct(fig)


def test_no_rainbow():
    import numpy as np
    from studykit.figures import no_rainbow
    z = np.arange(4.).reshape(2, 2)
    fig, ax = _fig()
    ax.imshow(z)
    ax.scatter([0, 1], [0, 1], c=[0, 1], cmap="Blues")
    no_rainbow(fig)
    for make in (lambda a: a.imshow(z, cmap="jet"), lambda a: a.pcolormesh(z, cmap="turbo_r"),
                 lambda a: a.contourf(z, cmap="rainbow"), lambda a: a.scatter([0, 1], [0, 1], c=[0, 1], cmap="hsv")):
        fig, ax = _fig()
        make(ax)
        with pytest.raises(AssertionError, match="rainbow"):
            no_rainbow(fig)


def test_bars_from_zero():
    from studykit.figures import bars_from_zero
    fig, ax = _fig()
    ax.bar([0, 1], [5, 6])
    bars_from_zero(fig)
    ax.set_ylim(4, 7)
    with pytest.raises(AssertionError, match="excludes zero"):
        bars_from_zero(fig)
    fig, ax = _fig()
    ax.barh([0, 1], [5, 6])
    ax.set_xlim(4, 7)
    with pytest.raises(AssertionError, match="excludes zero"):
        bars_from_zero(fig)
    fig, ax = _fig()
    ax.bar([0, 1], [-5, -6])
    ax.set_ylim(-7, -4)
    with pytest.raises(AssertionError, match="excludes zero"):
        bars_from_zero(fig)
    fig, ax = _fig()
    ax.bar([0, 1], [5, 6])
    ax.set_yscale("log")
    ax.set_ylim(4, 7)
    bars_from_zero(fig)


def test_axes_labelled():
    from studykit.figures import axes_labelled
    fig, ax = _fig()
    ax.plot([0, 1], [0, 1])
    with pytest.raises(AssertionError, match="x axis"):
        axes_labelled(fig)
    _labelled(ax)
    axes_labelled(fig)
    fig, axs = plt.subplots(1, 2, figsize=(4, 2), sharey=True)       # outer labelling passes
    for a in axs:
        a.plot([0, 1], [0, 1])
        a.set_xlabel("x (mm)")
    axs[0].set_ylabel("y (a.u.)")
    axes_labelled(fig)
    fig, axs = plt.subplots(1, 2, figsize=(4, 2), sharey=True)       # tick labels shown, label on the other panel
    for a in axs:
        a.plot([0, 1], [0, 1])
        a.set_xlabel("x (mm)")
    axs[0].set_ylabel("y (a.u.)")
    axs[1].tick_params(labelleft=True)
    axes_labelled(fig)
    fig, ax = _fig()
    im = ax.imshow([[0, 1], [1, 0]])
    ax.set_xlabel("x (mm)")
    ax.set_ylabel("y (mm)")
    fig.colorbar(im, ax=ax)
    with pytest.raises(AssertionError, match="colour bar"):
        axes_labelled(fig)


def test_a_schematic_a_3d_axes_an_inset_and_an_empty_figure_pass_the_look():
    from studykit import figures as F
    fig, ax = _fig()
    ax.axis("off")
    ax.plot([0, 1], [0, 1], color="#cccccc", label="a")
    ax.plot([0, 1], [1, 2], color="#cccccc", label="b")
    ax.bar([0, 1], [5, 6])
    ax.set_ylim(4, 7)
    fig3 = plt.figure(figsize=(3, 2))
    fig3.add_subplot(projection="3d").plot([0, 1], [0, 1], [0, 1])
    fig4, ax4 = _fig()
    ax4.plot([0, 1], [0, 1])
    _labelled(ax4)
    ins = ax4.inset_axes([0.6, 0.1, 0.3, 0.3])
    ins.plot([0, 1], [0, 1])
    tw = ax4.twinx()
    tw.plot([0, 1], [0, 2])
    tw.set_ylabel("z")
    for f in (fig, fig3, fig4, plt.figure()):
        for check in (F.ink_dark, F.series_distinct, F.no_rainbow, F.bars_from_zero, F.axes_labelled):
            check(f)


def test_save_runs_the_look_checks_unless_look_is_false(tmp_path):
    fig, ax = _fig()
    ax.plot([0, 1], [0, 1])                                 # no axis labels
    with pytest.raises(AssertionError, match="no label"):
        save(fig, tmp_path / "a.pdf")
    save(fig, tmp_path / "b.pdf", look=False)
    assert (tmp_path / "b.pdf").exists()


def _lum(c):
    from matplotlib.colors import to_rgb
    r, g, b = to_rgb(c)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def test_ramp_monotonic_for_every_length_and_ramp_one_is_dark():
    from studykit.figures import ramp, series_distinct
    for n in range(1, 13):
        lum = [_lum(c) for c in ramp(n)]
        assert len(lum) == n and all(a > b for a, b in zip(lum, lum[1:]))
    assert _lum(ramp(1)[0]) < 0.3 and _lum(ramp(12)[0]) < 0.75
    fig, ax = _fig()
    for i, c in enumerate(ramp(12)):
        ax.plot([0, 1], [i, i + 1], color=c, marker="o", ls="-", label=f"s{i}")
    series_distinct(fig)


def test_default_plot_is_plain_and_series_gives_the_triple():
    from studykit.figures import CATEGORIES, series
    fig, ax = _fig()
    (ln,) = ax.plot([0, 1], [0, 1], color="k")
    assert ln.get_marker() in ("None", None, "") and ln.get_linestyle() == "-"
    (ln2,) = ax.plot([0, 1], [0, 1])
    assert ln2.get_marker() in ("None", None, "")
    assert series(7) == series(1) and series(1)["marker"] == CATEGORIES[1][1]
    dashes = {str(c[2]) for c in CATEGORIES}
    assert len(dashes) == len(CATEGORIES)


def test_dash_tuples_and_errorbars_and_identical_series():
    from studykit.figures import series_distinct
    fig, ax = _fig()
    ax.plot([0, 1], [0, 1], color="#1c5cab", marker="", ls=(0, (1, 1)), label="a")
    ax.plot([0, 1], [1, 2], color="#1c5cab", marker="", ls=(0, (5, 1)), label="b")
    series_distinct(fig)
    fig, ax = _fig()
    ax.errorbar([0, 1], [0, 1], yerr=0.1, color="#1c5cab", marker="o", ls="-", label="a")
    ax.errorbar([0, 1], [1, 2], yerr=0.1, color="#c8553d", marker="o", ls="-", label="b")
    with pytest.raises(AssertionError, match="colour alone"):
        series_distinct(fig)
    fig, ax = _fig()
    ax.scatter([0, 1], [0, 1], color="#1c5cab", marker="o", label="a")
    ax.scatter([0, 1], [1, 2], color="#c8553d", marker="o", label="b")
    with pytest.raises(AssertionError, match="colour alone"):
        series_distinct(fig)
    fig, ax = _fig()
    ax.scatter([0, 1], [0, 1], color="#1c5cab", marker="o", label="a")
    ax.scatter([0, 1], [1, 2], color="#c8553d", marker="s", label="b")
    series_distinct(fig)
    fig, ax = _fig()
    ax.plot([0, 1], [0, 1], color="#1c5cab", marker="o", ls="-", label="a")
    ax.plot([0, 1], [1, 2], color="#1c5cab", marker="o", ls="-", label="b")
    with pytest.raises(AssertionError, match="identical"):
        series_distinct(fig)


def test_colourbars_twins_category_axes_and_grey_ink():
    from studykit.figures import axes_labelled, ink_dark
    fig, ax = _fig()
    im = ax.imshow([[0, 1], [1, 0]])
    _labelled(ax)
    cb = fig.colorbar(im, ax=ax)
    cb.set_label("intensity (a.u.)")
    axes_labelled(fig)
    fig, ax = _fig()
    ax.bar(["LYSO", "BGO"], [1, 2])
    ax.set_ylabel("light (a.u.)")
    axes_labelled(fig)
    fig, ax = _fig()
    ax.plot([0, 1], [0, 1])
    _labelled(ax)
    ax.twinx().plot([0, 1], [0, 5])
    with pytest.raises(AssertionError, match="y axis"):
        axes_labelled(fig)
    fig, axs = plt.subplots(1, 2, figsize=(4, 2))
    for a in axs:
        a.plot([0, 1], [0, 1])
    fig.supxlabel("x (mm)")
    fig.supylabel("y (a.u.)")
    axes_labelled(fig)
    fig, ax = _fig()
    ax.plot([0, 1], [0, 1])
    _labelled(ax)
    ax.tick_params(labelcolor="#999999")
    with pytest.raises(AssertionError, match="tick label"):
        ink_dark(fig)


def test_the_repository_switch_turns_the_look_checks_off(tmp_path, monkeypatch):
    from studykit import config
    real = config.load
    monkeypatch.setattr(config, "load", lambda *a, **k: {**real(*a, **k), "checks": {**real(*a, **k)["checks"], "figure_look": False}})
    fig, ax = _fig()
    ax.plot([0, 1], [0, 1])
    save(fig, tmp_path / "x.pdf")
    assert (tmp_path / "x.pdf").exists()


# --- the shared agent rules in CLAUDE.md ------------------------------------------------------

OWN = "# CLAUDE.md\n\n## Objective\nObjective: this study's own.\n"


def test_agent_rules_ship_and_hold_no_objective():
    assert "## Never typed" in rules.agent() and "## Objective" not in rules.agent()


def test_a_fresh_repo_gets_the_marked_part():
    text, notice = rules.place("", "1.2.3")
    assert text.startswith("<!-- study-kit:begin v1.2.3 sha256:") and text.rstrip().endswith(rules.END)
    assert "created" in notice and rules.state(text, "1.2.3") == "current"
    assert rules.place(text, "1.2.3") == (text, None)


def test_a_file_without_markers_keeps_its_text_and_gets_the_part_appended():
    text, notice = rules.place(OWN, "1.2.3")
    assert text.startswith(OWN) and rules.state(text, "1.2.3") == "current" and "appended" in notice


def test_text_outside_the_markers_is_never_changed():
    after = "\n## This study's own rules\n- one of its own.\n"
    old = OWN + "\n" + rules.part("1.0.0") + "\n" + after
    assert rules.state(old, "1.2.3") == "outdated"
    text, notice = rules.place(old, "1.2.3")
    assert notice is None and rules.state(text, "1.2.3") == "current"
    assert text.startswith(OWN) and text.endswith(after) and "v1.0.0" not in text
    assert text.replace(rules.part("1.2.3"), "") == old.replace(rules.part("1.0.0"), "")


def test_a_hand_edited_part_is_reported_and_overwritten_with_a_notice():
    edited = (OWN + "\n" + rules.part("1.2.3")).replace(rules.END, "- a rule typed by hand.\n" + rules.END)
    assert rules.state(edited, "1.2.3") == "edited"
    text, notice = rules.place(edited, "1.2.3")
    assert "edited by hand" in notice and "- a rule typed by hand." in notice
    assert "typed by hand" not in text and rules.state(text, "1.2.3") == "current" and text.startswith(OWN)


def test_the_repository_check_flags_an_outdated_and_an_edited_part(tmp_path, monkeypatch):
    from studykit import __version__, testing
    monkeypatch.setattr(testing, "ROOT", tmp_path)
    monkeypatch.setattr(testing, "_CFG", {"rules": {"agent": "CLAUDE.md"}})
    f = tmp_path / "CLAUDE.md"
    for text, word in ((OWN, "no study-kit markers"), (OWN + rules.part("0.0.1"), "kit-update"),
                       (OWN + rules.part(__version__).replace(rules.END, "x\n" + rules.END), "edited by hand")):
        f.write_text(text)
        with pytest.raises(AssertionError, match=word):
            testing.test_agent_rules_part_is_the_kits()
    f.write_text(OWN + rules.part(__version__))
    testing.test_agent_rules_part_is_the_kits()
    monkeypatch.setattr(testing, "_CFG", {"rules": {}})
    with pytest.raises(pytest.skip.Exception):
        testing.test_agent_rules_part_is_the_kits()


def test_the_rules_command_writes_only_the_marked_part(tmp_path, monkeypatch, capsys):
    from studykit import __main__ as cli, __version__
    (tmp_path / "kit.toml").write_text('[rules]\ncopy = "report/writing-rules.md"\nagent = "CLAUDE.md"\n')
    (tmp_path / "CLAUDE.md").write_text(OWN)
    monkeypatch.chdir(tmp_path)
    cli.copy_rules()
    text = (tmp_path / "CLAUDE.md").read_text()
    assert text.startswith(OWN) and rules.state(text, __version__) == "current"
    assert "NOTICE CLAUDE.md" in capsys.readouterr().out
    cli.copy_rules()
    assert (tmp_path / "CLAUDE.md").read_text() == text and "NOTICE" not in capsys.readouterr().out


# --- writing rules grouped by kind of check ---------------------------------------------------

KIT = Path(rules.__file__).resolve().parents[2]
# Rules a kit test enforces in full, shortened to their statement and a pointer to the test: id -> test.
SHORTENED = {"R1": "1.21.0: \"we\" allowed (the user, 17 Dec 2026)",
             "R2": "a divided section opens with one paragraph (a supervisor's review, 27 Dec 2026)",
             "R6": "eight informal words added (the same review)",
             "E7": "independent panels are saved as separate files (the same review)"}  # rules whose text changed since v1.10.0


def rule_blocks(text):
    """{id: the block from `ID.` to the next rule or heading}."""
    stop = re.compile(r"^(?:[A-Z]\d+\. |## )", re.M)
    out = {}
    for m in rules.RULE.finditer(text):
        n = stop.search(text, m.end())
        out[m.group(1)] = text[m.start():n.start() if n else len(text)].rstrip("\n")
    return out


def released_rules(tag="v1.10.0"):
    r = subprocess.run(["git", "-C", str(KIT), "show", f"{tag}:src/studykit/rules/writing-rules.md"],
                       capture_output=True, text=True)
    if r.returncode:
        pytest.skip(f"no git history with {tag} beside the kit")
    return r.stdout


ADDED = {"R14": "1.20.0", **{f"L{i}": "1.21.0" for i in range(1, 14)}}      # rules added after v1.10.0


def test_every_rule_sits_in_one_group_and_none_is_lost_or_renumbered():
    ids = [i for g in rules.groups().values() for i in g]
    assert len(ids) == len(set(ids)), "a rule id appears twice"
    assert set(ids) == set(rules.RULE.findall(rules.core())), "a rule sits outside every group"
    assert set(ids) - set(ADDED) == set(rule_blocks(released_rules())), "the rule ids differ from v1.10.0 plus ADDED"


def test_every_unshortened_rule_reads_as_released():
    old, new = rule_blocks(released_rules()), rule_blocks(rules.core())
    changed = [i for i in old if i not in SHORTENED and old[i] != new.get(i)]
    assert not changed, f"rule text changed since v1.10.0: {changed}"


WORKFLOWS = sorted((KIT / "workflows").glob("*.js"))


@pytest.mark.parametrize("wf", WORKFLOWS, ids=lambda p: p.stem)
def test_the_workflow_names_only_groups_of_the_rules(wf):
    js = wf.read_text()
    m = re.search(r"const GROUPS = \{(.*?)\}", js, re.S)
    assert m, "no GROUPS literal in the workflow"
    names = set(re.findall(r":\s*'([^']+)'", m.group(1)))
    assert names and names <= set(rules.groups()), f"not a rules group: {names - set(rules.groups())}"


def test_rules_group_prints_one_group_and_refuses_an_unknown_name(capsys):
    from studykit import __main__ as cli
    cli.rules_cmd(["--group", "figures"])
    out = capsys.readouterr().out
    assert out.startswith("## Figures and captions") and "F1." in out and "R1." not in out and "## Reviewer output" in out
    assert rules.group("FIGURES AND CAPTIONS") == rules.group("fig")
    with pytest.raises(SystemExit, match="the groups are: Purpose plan"):
        cli.rules_cmd(["--group", "no such group"])
    with pytest.raises(SystemExit, match="more than one"):
        cli.rules_cmd(["--group", "p"])
    cli.rules_cmd(["--groups"])
    assert "Evidence and numbers: E1, " in capsys.readouterr().out


@pytest.mark.parametrize("wf", WORKFLOWS, ids=lambda p: p.stem)
def test_the_workflow_parses(tmp_path, wf):
    import shutil
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    js = wf.read_text().replace("export const meta", "const meta", 1)
    f = tmp_path / "wrapped.js"
    f.write_text("(async () => {\n" + js + "\n})\n")
    r = subprocess.run([node, "--check", str(f)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


# --- writing checks and the register report (1.13.0) ------------------------------------------

from studykit import register as G  # noqa: E402

# made-up prose; NOT holds math, a comment, a \url and a citation that would hit if they were prose
NOT = ("The bound falls $a---b$ and $x: y; z$. % we lose --- here: yes; no\n"
       "See \\url{https://example.org/a---b:c;d} and \\citep{Key:2020;x} for the full table of results.\n")


def _f(text):
    return {"p/sections/a.tex": text}


def test_em_dashes_are_found_in_prose_only():
    assert G.em_dashes(_f("The yield rises --- then falls.\nIt rises \u2014 slowly.\n")) == [
        ("p/sections/a.tex", 1, "The yield rises --- then falls."), ("p/sections/a.tex", 2, "It rises \u2014 slowly.")]
    assert G.em_dashes(_f(NOT + "\\begin{tikzpicture}\\node{a---b};\\end{tikzpicture}\nA range 2--4 holds.\n")) == []


def test_the_register_finds_each_rule_and_skips_math_comments_urls_and_citations():
    hits = G.register_hits(_f("The present work fits the model: it holds; the payoff is cheap.\n\n"
                              "It is not a collection effect. It is a pattern effect.\n\n"
                              "The median hides the rim. The key result follows here now.\n\n"
                              "One might think so, and it is wrong.\n\n"
                              "Five designs agree within two percent. The sixth does not.\n\n"
                              "Six designs. The error is a bias wearing the costume of noise.\n\n"
                              "The bound rises with the length of the crystal, and that is the kind of thing.\n\n"
                              "\\section{What the interior means}\n"))
    assert {r for r, h in hits.items() if h} == {"R1", "R4", "R5", "R6", "T1", "T2", "T3", "T4", "T5", "T6", "T7", "T8", "T9"}
    assert not any(G.register_hits(_f(NOT)).values())


def test_t10_and_a_sentence_after_a_display_equation():
    hits = G.register_hits(_f("The upshot is a smaller bound for every design.\n"))
    assert [r for r, h in hits.items() if h] == ["T10"]
    text = "The bound is estimated by\n\\begin{equation}\na = b\n\\end{equation}\nin three ways.\n"
    assert not G.register_hits(_f(text))["T8"]


def test_history_wording_is_found_outside_citations():
    assert [i for _, i, _ in G.history(_f("Fine.\nThe fit originally took longer.\n"))] == [2]
    assert G.history(_f("As \\citet{previously took} shows, the bound falls.\n" + NOT)) == []


def test_reflow_check_finds_a_wrapped_paragraph(tmp_path):
    (tmp_path / "a.tex").write_text("One line\nwrapped.\n")
    (tmp_path / "b.tex").write_text("One line.\n\n\\begin{equation}\na\n\\end{equation}\n")
    assert G.reflow_changes([tmp_path / "a.tex", tmp_path / "b.tex"], tmp_path) == [("a.tex", 1, "One line")]


def test_the_brief_is_flagged_only_when_results_exist_and_it_is_the_placeholder(tmp_path):
    (tmp_path / "report").mkdir()
    (tmp_path / "report/brief.md").write_text("# Brief\n\n" + G.BRIEF_PLACEHOLDER + " What would make it wrong.\n")
    assert G.brief_unwritten(tmp_path) == []
    (tmp_path / "results").mkdir()
    (tmp_path / "results/x.json").write_text("{}")
    assert len(G.brief_unwritten(tmp_path)) == 1
    (tmp_path / "report/brief.md").write_text("# Brief\n\nThe study tests whether scattering lowers the bound.\n")
    assert G.brief_unwritten(tmp_path) == []
    (tmp_path / "report/brief.md").unlink()
    assert "missing" in G.brief_unwritten(tmp_path)[0][2]


def test_float_placement_with_h_is_found():
    assert [i for _, i, _ in G.float_here(_f("\\begin{figure}[htbp]\n\\end{figure}\n\\begin{table}[H]\n\\end{table}\n"))] == [1, 3]
    assert G.float_here(_f("\\begin{figure}[tbp]\n\\end{figure}\n% \\begin{figure}[h]\n")) == []


def test_a_caption_above_a_tabularx_is_found():
    above = "\\begin{table}[tbp]\n\\caption{Rows.}\n\\begin{tabularx}{x}{l}\na\n\\end{tabularx}\n\\end{table}\n"
    below = "\\begin{table}[tbp]\n\\begin{tabularx}{x}{l}\na\n\\end{tabularx}\n\\caption{Rows.}\n\\end{table}\n"
    assert [i for _, i, _ in G.caption_above_tabularx(_f(above))] == [2]
    assert G.caption_above_tabularx(_f(below + "% \\caption{x}\\end{tabularx}\n")) == []


def test_a_reference_after_a_plain_space_is_found_and_lists_and_ranges_are_not():
    assert [i for _, i, _ in G.ref_without_tie(_f("Fine.\nAs Table \\ref{t} shows.\nSee Eq.\\eqref{e}.\n"))] == [2, 3]
    ok = ("Tables~\\ref{a}, \\ref{b} and \\ref{c}, Sections~\\ref{x}--\\ref{y}, Eq.~(\\ref{e}) and~\\autoref{f}.\n"
          "% Table \\ref{t}\n")
    assert G.ref_without_tie(_f(ok)) == []


def test_a_section_without_a_label_below_it_is_found():
    assert [i for _, i, _ in G.section_without_label(_f("\\section{Method}\nText.\n\\section{Results}\n\\label{fig:x}\n"))] == [1, 3]
    ok = "\\section{Method}\n\\label{sec:method}\n\\section{Results}\\label{sec:results}\n\\section*{Thanks}\n"
    assert G.section_without_label(_f(ok)) == []


def test_an_input_file_without_a_root_line_is_found_and_main_and_generated_files_are_not():
    files = {"p/main.tex": "\\documentclass{article}", "p/sections/a.tex": "% !TeX root = ../main.tex\nx",
             "p/sections/b.tex": "\\section{B}", "p/tables/t.tex": "% generated by tables.py -- do not edit\nx"}
    assert G.missing_root_line(files) == [("p/sections/b.tex", 1, "\\section{B}")]


def test_the_register_command_writes_a_report_and_the_annex_turns_a_rule_off(tmp_path, monkeypatch):
    (tmp_path / "p/sections").mkdir(parents=True)
    (tmp_path / "kit.toml").write_text("[papers.p]\n")
    (tmp_path / "p/main.tex").write_text("\\usepackage{a}\n\\begin{document}\n\\input{sections/a}\n\\end{document}\n")
    (tmp_path / "p/sections/a.tex").write_text("The present work fits it: once; twice.\n")
    monkeypatch.chdir(tmp_path)
    G.main(["p", "--out", str(tmp_path / "out")])
    text = (tmp_path / "out/register-p.md").read_text()
    assert "p/sections/a.tex:1  R1  The present work fits" in text and "- R4: 1" in text and "- R5: 1" in text
    assert "## Current, not history" in text and "p/sections/a.tex:1  \\section" not in text
    (tmp_path / "report").mkdir()
    (tmp_path / "report/writing-terms.md").write_text("# Terms\n\nRegister off: R4, R5\n")
    G.main(["p"])
    text = (tmp_path / "report/register-p.md").read_text()
    assert "## R4" not in text and "## R5" not in text and "## R1" in text and "takes out (`Register off:` in report/writing-terms.md): R4, R5" in text


@pytest.mark.parametrize("arg", ["--help", "-h", "help"])
def test_the_command_line_prints_its_help(arg):
    # `python -m studykit --help` raised KeyError '--help' up to 1.28.0
    r = subprocess.run([sys.executable, "-m", "studykit", arg], capture_output=True, text=True)
    assert r.returncode == 0 and "python -m studykit move" in r.stdout and not r.stderr, r.stderr


def test_an_unknown_command_is_named_with_the_way_to_the_list():
    r = subprocess.run([sys.executable, "-m", "studykit", "nosuch"], capture_output=True, text=True)
    assert r.returncode == 1 and "unknown command 'nosuch'" in r.stderr and "--help" in r.stderr and "Traceback" not in r.stderr
