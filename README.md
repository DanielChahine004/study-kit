# study-kit

What every writeup shares, in one place, so the study repositories, the paper
repositories and the thesis hold the same rules and checks:

- **writing rules** (`studykit/rules/writing-rules.md`), the core rubric every
  writeup follows; each repository adds an annex, `writing-terms.md`, that can
  override a rule by id or add its own (L1, L2, ...); the rules are grouped by kind of check (purpose,
  evidence, figures, inference, register, definitions, paragraphs, machine tics), and a reviewer is handed
  one group: `python -m studykit rules --groups` lists the groups and their ids, `rules --group NAME` prints one;
- **agent rules** (`studykit/rules/agent-rules.md`), the rules an agent must not break in a repository
  made from study-template. With `agent = "CLAUDE.md"` under `[rules]` in `kit.toml`, `python -m studykit rules`
  writes them between two marker lines in that file and changes nothing outside the markers (the
  repository's Objective and own rules); a test fails when the marked part is out of date or was edited
  by hand, and the command overwrites a hand-edited part with a notice listing the lines dropped;
- **figures** (`studykit.figures`): vector PDF lettered in the papers' faces
  (Latin Modern Roman 8, Computer Modern math), and `save()`, which refuses a
  figure whose legend covers its data, whose lettering is too small or whose panels are not
  lettered (see "Panel letters"), and applies the shared journal style (rules F1-F8 of the writing
  rules; see "Figure look");
- **sources** (`studykit.sources`): every `\fact` from a facts function, every
  `\claim` against the paperstore's annotations; `sources.tex` and the list `report/sources-<paper>.json`
  are current. `python -m studykit claims [paper]` counts the claims by the
  state of their passage (verified, unchecked, disputed, no PDF), as every test run and source list does;
  run it with `--submission` before submitting, which exits 1 until every claim is verified;
- **Overleaf sync** (`studykit.overleaf`): the paper goes to Overleaf without
  its markup and comes back with it. Overleaf gets the paper alone: no comments (they stay in the repository
  and return on `pull`), no generator headers, and a history that reads "Update the manuscript";
- **edits by others** (`studykit.edits`): `pull` ends by writing `report/edits-<paper>.json`, which
  lists the sentences that an author who is not the repository's own added or changed on Overleaf (one
  entry per sentence, the latest such author), and whether each still stands word for word in the paper
  (`intact`, with its file and line). Own authors are `[overleaf] own = ["name or email", ...]` in
  `kit.toml`; unset, they are `git config user.name` and `user.email`, and the commits `push` makes are
  always own. `python -m studykit edits [paper]` writes the file from the branch as last fetched;
  it fails if the paper has no Overleaf remote. The paperstore viewer reads the file. `push` first checks
  the text it would send against those sentences: if it would reword one, it lists each (author, date, sentence,
  nearest current text), sends nothing and exits non-zero; `push <paper> --changes-others` sends it anyway
  and prints how many such sentences it overrode (no other switch turns the check off);
- **feedback log** (`studykit.feedback`): `pull` appends every change made on Overleaf (a commit without the
  Repository-Commit trailer, by an author who is not own or whose message starts `Update on Overleaf`) to
  `report/feedback-<paper>.jsonl`, one entry per changed or deleted sentence (`before`, `after`, author, date,
  commit, file; `kind` and `note` blank for later sorting). The file is append-only: entries already there are not
  added again and hand edits survive. `python -m studykit feedback [paper]` writes it from the branch as last
  fetched. Comments and tracked suggestions go in by hand: `python -m studykit feedback add <paper> --source
  comment|suggestion --by NAME --on "anchor text" --text "the comment" [--date YYYY-MM-DD]`. The log holds
  people's names and paper text: keep it in a private repository;
- **references** (`studykit.references`): a writeup's `references.bib` generated from
  `report/references.txt` (key and DOI per line) and the DOIs' doi.org records, cached, so an
  invented reference cannot enter it and a DOI that names another paper fails on its key. With
  kit.toml `[references] source = "store"` the list and the cache are generated instead, from a
  paperstore folder (`$PAPERSTORE`, else `../thesis-papers`):
  `python -m studykit references --from-store` takes each cited key's entry from it, `--adopt` moves a
  paper's keys to the store's where the DOI is the same, and the tests hold the list to the store
  where a paper store is found (where none is, they skip and a push says so in its log; a `PAPERSTORE`
  that holds none fails them). `source = "keys"` leaves the bibliography as written and holds only its
  entries; `references --entry Key` prints a store entry ready to paste.
  Limits of both: BibTeX and natbib papers built by the kit's build tests, one set of .bib files per
  writeup. Refused: a typed `\bibitem` or `thebibliography`, a `filecontents` that writes a .bib, a
  .bib outside the repository, a repeated field, an unreadable key. Not checked: without a paper store, anything against it; biber and biblatex
  refsections, multibib, chapterbib, and, without tectonic, what only a build shows. `--adopt` runs
  no build: run the tests after it;
- **project overview** (`studykit.overview`): `python -m studykit overview check|build` makes
  `plan/overview.html` from `plan/overview.toml` (`overview example` prints a starter): one script-free file with open sections on top and folds
  below, made of text, bar charts, tables, pictures (PNG, SVG or AVIF, still or animated; also drawn at build time by a tracked script), comparisons,
  colour maps, folds and step flows. Every number is a placeholder for a
  fact, a row of a git-tracked result file or a cited value; it refuses typed numbers (names such as `3D` are
  listed under `terms`), unexplained Objective measures and absolute paths, prints which block claims each
  measure, and marks wording whose numbers or Objective line changed until `overview confirm SECTION`. A page
  shows at most 550 words of the writer's before a tap, and every open section but the aim holds a visual. The
  schema and the known gaps are in the module's docstring. A picture inside a fold cannot be tapped to
  enlarge. `overview value` reads one JSON slot per stdin line (`file`, `col`, `where` or `tag`, optional `rows`,
  `fmt`) from the same result files and prints, per line, the value, its text, the file's commit and blob id, or
  an error; it refuses a file with uncommitted changes;
- **tests** (`studykit.testing`): the checks above, plus a clean build, venue
  limits, abbreviations spelled out at first use and units joined by a thin
  space.

## Using it in a repository

```toml
# pixi.toml -- the kit is not a dependency (a release changes no pixi.lock); its own dependencies are
[pypi-dependencies]
matplotlib = ">=3.8"
pytest = "*"
pyspellchecker = "*"
pymupdf = ">=1.24"       # only for `review`; numpy is needed too

[activation]
scripts = ["tools/studykit_activate.sh"]

[tasks]
kit-update = "python -m studykit move"     # to the newest release
test = "python -m studykit sync && pytest -q"
```

```toml
# kit.toml, at the repository root
[kit]
version = "v1.28.0"       # a release tag, or a 40-hex commit to try `next`; `url` defaults to this repo

[papers.paper]
facts = "step3_outputs.facts"
abstract_words = 300

[checks]
names = ["GATE"]          # named, not abbreviated
```

Settings. Tables and release are opt-in (off until set); the machine-path check and the fresh-clone
test (marked `slow`) are on by default and are relaxed here:

```toml
[papers.paper]
tables = "step3_outputs.tables"    # module with TABLES, OUT, render(name) [, macro(name), squash(text)]
purpose = "report/purpose-paper.md"   # the paper's purpose plan (this path is the default); false leaves the paper unchecked

[release]
study = "study"                    # module with ALWAYS and status() (rows with family, command, done,
                                   # missing, blocked, imported): enables the `release` tests

[fresh_clone]
command = "python -m pytest -q -m 'not slow and not release'"     # the default

[checks]
figure_look = true                 # false: no journal-look checks in save() (see "Figure look")
panel_labels = true                # false: no panel-letter check in save(), no caption test
panel_labels_allow = []            # figure labels or file stems exempt from the caption test
own_authors = []                   # surnames of your group (matched to the .bib author field): the register report
                                   # lists each citation of only their papers; unset, it says "not checked"
joined_words_ok = []               # real words the joined-word check splits, e.g. ["pointwise"]
machine_paths_allow = []           # globs of tracked files allowed to name a machine path
machine_paths_exclude = ["*.lock", "*.log", "results/*", "build/*", "correspondence.md", "plan/*"]   # the default
```

## Helpers a study imports

A study imports these from the kit and keeps no copy of its own. The project's root is always an argument.

- `studykit.provenance`: `made_by(path, root)` (the command a result records), `file_sha256(path)`,
  `stamp(reads, root, command)` (the `command`, `inputs` and `input_sha256` a tool writes with its result) and
  `stale(outputs, command, root, accepts=..., check=...)` (for study.py: which outputs are out of date, and why;
  `accepts` and `check` carry what is particular to the study);
- `studykit.tables`: `num(x, places=2, dash="--")` (a number as the manuscript prints it) and `load(path)`
  (a JSON result, None while it does not exist, the rows of a `{"command", "inputs", "rows"}` record).

```python
# step1_tools/common.py
from studykit.provenance import made_by, stamp
# step3_outputs/tables.py
from studykit.tables import load, num
# study.py
from studykit.provenance import stale
```

## Checks before each push

With a `[prepush]` table in kit.toml, `python -m studykit sync` (run by the `test` task) installs a
git pre-push hook. It tests the commit being pushed in a clean clone (nothing uncommitted comes
along), runs the named pixi tasks there with this checkout's environments and the kit that commit's kit.toml names, and refuses the push if
any fails, if an environment is missing or if the commit's pixi.lock differs from the checkout's.
A push changing only `correspondence.md` or `plan/` runs nothing. After a push to main passes, the
drafts it built are force-pushed as the one-commit `drafts` branch once the remote has the commit.
`git config studykit.runner "<prefix>"` runs the checks under a job runner. Details in `prepush.py`;
`python -m studykit hooks status` shows the hook. `python -m studykit hooks precheck` (or a `precheck` pixi task) checks HEAD before you push; a commit that already passed is not checked again, so the push takes seconds and GitHub does not drop the connection while a job queue waits. `git push --no-verify` skips the checks.

## Commands

- `python -m studykit.overleaf init <project-id> [paper]`: once, after the first commit, adds the
  Overleaf remote and makes the first (adopting) push; `push` and `pull` follow (see the module's docstring).
- `python -m studykit reflow [paths]`: one line per prose paragraph, as Overleaf's editor writes
  them; with no paths, every paper's `sections/*.tex` from kit.toml. It fails if any word would move.
  `--check` changes nothing and exits 1 if a file would change.
- `python -m studykit register [paper] [--out DIR]`: writes `report/register-<paper>.md`, lines a pattern
  flags for a reader (R1, R4, R5, R6, the words of T1-T10, history wording, sentences over 60 words, citations of only own papers, Method plan points that justify, files
  without `% !TeX root`, an unwritten brief); never a failure. `Register off: R4, T8` in
  `report/writing-terms.md` drops rules. A paper repo's pixi task: `register = "python -m studykit register"`.
- `studykit.fresh.run(root, command)`: runs a command on the last commit in a local clone, with an
  empty `HOME`, no `PAPERSTORE`, `STUDYKIT_NO_UPDATE=1` and `STUDYKIT_FRESH=1`.

- `python -m studykit snapshot <folder> <source> [commit] [-- path ...]`: a stamped copy of another
  repository's code (see below).

## Snapshots

A paper repository keeps a frozen copy of the code behind its results (say `code/slab_g4`) so it runs
from a fresh clone. The command empties the folder, extracts `git archive` of the source (a local
checkout or a git URL, given only on the command line) at the commit (default HEAD), optionally only
the given paths, and writes `.snapshot.json`: the source's GitHub URL (never a local path), the full
commit hash, the paths and a sha256 of the folder's files. List the folders in `kit.toml`:

```toml
[snapshots]
folders = ["code/slab_g4", "code/gate"]
```

`test_snapshot_matches_its_stamp` fails when a copied file was edited, added or removed. It proves the
copy equals what the stamp recorded; it does not re-fetch the source to compare.

## Checks added in 1.4

- `test_generated_table_is_current`, `test_manuscript_uses_every_table`: for each paper with `tables`.
- `test_every_paper_survives_the_trip`: each paper with a `sources.tex` goes to Overleaf and back unchanged.
- `test_nothing_is_imported`, `test_nothing_is_missing_or_blocked` (marker `release`): only with `[release] study`.
- `test_no_machine_paths`: no tracked text file names `/home/<user>/`, `/Users/<user>/`,
  `/mnt/<drive>/Users/`, `X:\Users\` or `~/opt/`. Relax it with `machine_paths_allow` / `machine_paths_exclude`.
- `test_fresh_clone` (marker `slow`): clones HEAD to a temporary folder, with an empty `HOME`, and runs
  the `[fresh_clone] command`. It runs the last commit, not the working tree. Its limits: it reuses
  the current Python environment, so it does not prove `pixi install` works; it catches files missing
  from git and reliance on the home directory, not every dependency on the machine. The clone has no
  paper build environment, so the build and page-limit tests skip there and a build input missing
  from git is not caught. Set `[release]` only where `status()` returns the row keys above.

## Figure look

`studykit.figures` sets one journal style when it is imported (not in `save`): black thin axes, ticks in on all
four sides, no grid, no legend frame, viridis, and a colour-only default cycle. `figures.series(i)` returns
`dict(color, marker, linestyle)` from `figures.CATEGORIES` for unordered series (`ax.plot(x, y, **series(1),
label=...)`); `figures.ramp(n)` gives n light-to-dark hex colours (equal luminance steps, `ramp(1)` the darkest)
for an ordered quantity. `save()` runs five checks (writing rules F1-F8): `ink_dark` (spines, tick labels, labels
and titles dark), `series_distinct` (labelled lines, errorbar series and scatter differ by marker, dash
pattern or luminance; one-hue ramps need only 0.04 luminance), `no_rainbow` (no jet, turbo, ... map),
`bars_from_zero` (a linear value axis includes zero) and `axes_labelled` (every axis with numeric tick labels,
and every colour bar, has a label; `supxlabel` and `supylabel` count). The checks skip 3D axes, axes turned
off, inset axes, axes of category names and polar axes. Switch off: `save(fig, path, look=False)` for one
figure, or `[checks] figure_look = false` in kit.toml for the repository.

## Panel letters (1.6)

A figure of several panels letters them (a), (b), (c) and its caption names each one.

- `figures.label_panels(fig)`: sets each panel's left title to `"(a) <text>"` in reading order, keeping the
  panel's existing left (else centre) title as `<text>`; safe to call twice. `figures.panels(fig)` lists the
  data panels (no colourbar, twin axis or inset); `figures.panel_letters(fig)` the letters a figure carries
  (any title, or any text on the figure or an axes, that starts with `(x)`).
- `save()` refuses a figure of more than one panel whose letters are not exactly a, b, c, ... , and records the
  count in the PDF (`figures.pdf_panels(path)` reads it back; a single-panel PDF is unchanged).
  Relax it: `save(fig, path, panels=N)` states the true count when `panels(fig)` miscounts (N=1 turns the
  check off for that figure), or `[checks] panel_labels = false` in kit.toml for the repository.
- `test_caption_names_every_panel`: for each figure of the manuscript with more than one panel (the number of
  images, of `subfigure`s or `\subfloat`s, else the count recorded in the one PDF included; unknown means no
  requirement), the caption mentions every letter, as `(a)` or a range: `(a to c)`, `(a--c)`, `(a-c)`,
  `(a)--(c)`, `(a) to (c)`, or a list `(a, b and c)`. Relax it: `[checks] panel_labels_allow = ["fig:label"]`
  (a figure's label or its file's name without the extension), or `panel_labels = false`.
- The caption check only knows the panel count of a figure saved by this version of the kit (or of one with
  several images or subfigures in the float). A PDF saved earlier, and an image made elsewhere, carries no
  count and is not checked; regenerate the PDF to bring it under the check.
- An image made outside the kit (a photo, a diagram) follows the rule by hand; no check sees inside it.

## Purpose plan (1.7)

Writing rules W1-W7 ask for a plan of purposes before a writeup is drafted: the paper's claim, each
section's job, each paragraph's point. The plan is a Markdown file beside the paper, named per paper in kit.toml:

```toml
[papers.paper]
purpose = "report/purpose-paper.md"
```

```
# Purpose plan: <paper name>

Claim: <the paper's claim in one sentence>

## Abstract
Job: <what the abstract must do>
1. <purpose of sentence 1>

## <section title as in \section{...}, or its label such as sec:method>
Job: <the section's job>
1. <point of paragraph 1>
   - <optional sentence-level purposes, indented bullets; not counted>
```

- `python -m studykit purpose <paper>` prints a skeleton to stdout (headings, empty `Job:` lines, one empty
  numbered entry per paragraph with its first words as an HTML comment hint). It never writes a file.
- `test_purpose_plan_covers_the_paper` runs for **every paper**; the plan is `report/purpose-<paper>.md`
  unless `purpose` names another file. Relax with `[papers.X] purpose = false` (one paper) or
  `[checks] purpose_plan = false` (the repository). A heading `## Captions` may hold the caption purposes (W5).
  It fails, listing every problem, when the file is missing; `Claim:` is empty; a
  `\section` has no `## ` heading (matched by title or `\label`, after dropping LaTeX commands, braces and
  case); a heading has no `Job:` or matches no section; the numbered entries of a section differ in number
  from the manuscript's paragraphs; or any `Job:` or numbered entry is empty (so an unfilled skeleton fails).
  The Abstract needs a `Job:` and at least one entry, and its entries (sentences) are not counted against anything.
- Paragraphs are counted by `studykit.purpose.paragraphs` (rule in its docstring): blocks of prose between
  blank lines within a `\section`, subsections included; floats, displays and command-only blocks do not count;
  a block after a display that opens in lower case ("where ...") continues the paragraph before it.
  The purposes themselves (W1-W4, W7) are judged by reading.

The markers `slow` and `release` are registered by the kit's pytest plugin.

## Checks added in 1.13

- `test_no_em_dash_in_prose`: R10, no `---` or em-dash character outside math, comments, `\url`, TikZ.
- `test_one_line_per_paragraph`: `reflow` would change no `sections/*.tex` file.
- `test_every_reference_is_tied_to_its_noun`: no `Table \ref{...}` with a plain space (lists and ranges pass).
- `test_table_captions_sit_below_a_tabularx`: no `\caption` before `\end{tabularx}`.
- `test_every_section_has_a_label_on_the_next_line`: `\label{sec:...}` under (or beside) each `\section`.

## Next release

- `python -m studykit.overleaf`, `feedback`, `feedback comments`, `overleaf-login`, `status`, `bump` and `sync` act
  on nothing when given `--help` (exit 0) or an option they do not take (exit 2); before, some ignored it and ran.
- The `overview` page follows the viewer's light or dark theme. What a project's figure script should do: for a
  picture `NAME.svg` or `NAME.png`, also write `NAME.dark.svg` or `.png` beside it, at the same size (for a `draw` script: `OUT`'s
  sibling, `out.with_name(out.stem + ".dark" + out.suffix)`), and commit it unless `produced_by` makes it. A
  picture with no such sibling is shown unchanged on a light panel, so its ink must read on light. A figure with a
  transparent background and ink that reads on both themes goes without the panel when written under both names.
  Run `overview build` again; a section whose pictures gain a variant asks to be confirmed again.
- `test_no_float_is_placed_with_h`: no figure or table with `h` or `H` in its placement (was a report line).
- `test_a_divided_section_opens_with_a_paragraph`: R2, a section of three or more subsections has an opening paragraph.
- `report/edits-<paper>.json` gains `new_words`, so a pulled joined word is caught; rerun `python -m studykit edits <paper>` once.

### Overleaf sign-in (`python -m studykit overleaf-login`)

The comment reader needs the session cookie of a signed-in Overleaf browser. Instead of copying it by hand:

1. Once: `python -m studykit overleaf-login`. A browser window opens on Overleaf's sign-in page, on a profile kept for Overleaf alone. Sign in, then close the window (it closes itself after 10 minutes). The command then checks that the profile reaches your project list and writes the cookie to the cookie file (mode 600), printing where and when it expires, never the value.
2. After that, renewal needs nobody: a comment read that finds the cookie expired runs `python -m studykit overleaf-login --refresh` once by itself (no window; one line on stderr says so) and reads again. A timer may run the same command. It exits 1 with `session expired: run overleaf-login` when Overleaf has signed the profile out; then repeat step 1.

- The profile lives in `~/.local/share/studykit/overleaf-profile` (mode 700; `STUDYKIT_OVERLEAF_PROFILE` moves it), the cookie in `~/.config/studykit/overleaf-cookie` (`STUDYKIT_OVERLEAF_COOKIE`).
- The profile is a credential, like the cookie file: whoever holds it is signed in as you. Never put it in a repository or in a backup that leaves the machine.
- The browser is optional and not a dependency of the kit: Playwright's Chromium, `pip install playwright && playwright install chromium`, in this Python or in the one named by `STUDYKIT_BROWSER_PYTHON`. The sign-in window is that browser started as a plain program, so sign-in pages that refuse an automated browser accept it; only the check afterwards is automated. The window needs a display (`DISPLAY` or `WAYLAND_DISPLAY`).

## Added in 1.24

- `review build <paper>`: the open Overleaf feedback (each sentence holding pending tracked changes, each open comment with an optional draft from `report/review-<paper>.json`) as items in `report/review-items-<paper>.json`, each placed on its PDF page with its sentence's boxes, for the paperstore viewer's Review tab. `review apply <paper>` carries out the decisions that tab writes (`report/review-decisions-<paper>.json`): it pulls, accepts tracked changes on Overleaf, puts back the old wording of declined ones, applies drafted or edited fixes, pushes, posts replies and resolves the threads; `--dry-run` prints that plan with no network and no file change. Needs the `review` extra (pymupdf). Details in `review.py`. Each item's `quote` is the PDF's words at its boxes. 1.25.1: items are placed on the draft (`build/<paper>-draft/draft.pdf`), the PDF the viewer shows. 1.25.2: `build` refuses a drafted reply that mentions our own rules or tools (the reviewer sees only Overleaf).

## Added in 1.23

- `[overleaf] pending = true`: each `pull` rewrites `report/pending-<paper>.md`, every sentence holding a tracked change on Overleaf that nobody has accepted or rejected, with who suggested what (`feedback comments <paper> --pending` by hand). The pull already brings these suggestions into the copy, and `push` already refuses to change a sentence another author wrote on Overleaf, so a push cannot lose or silently accept one.

## Added in 1.22

- `python -m studykit feedback comments [paper]`: logs the Overleaf project's comments in `report/feedback-<paper>.jsonl`, read with the user's Overleaf session cookie (kept outside the repo; see `olcomments.py`). With `[overleaf] comments = true` in kit.toml every `pull` runs it. Tracked changes need no reading: Overleaf's git copy holds them applied, so `pull` already logs them as edits.

## Rules added in 1.21

- Sentence flow, L1-L13, from the user's blind A/B picks of 17 Dec 2026: one finding per sentence, a trend in words with its ends, verbs over noun phrases, percentages over ratios, the finding before the figure, at most two modifiers before a noun, and seven more. The register report lists hits for L2, L6, L9, L10 and L12; none is a test failure.
- R1 now allows "we" where the authors act.

## Checks added in 1.20

- `test_no_sentence_opens_with_a_bare_pronoun`: R14, no sentence starts with It or They, or with This, These, That or Those plus a verb; exempt a phrase in `[checks] pronoun_opening_ok`.
- `test_others_edits_hold_no_joined_word_or_broken_decade`: no intact sentence of `report/edits-<paper>.json` holds two words joined ("whiledepth") or a three-digit decade ("199s"); needs `pyspellchecker`.

```python
# tests/test_kit.py
from studykit.testing import *  # noqa: F401,F403
```

Every `pixi run` and `pixi shell` fetches the kit kit.toml names into `.studykit/<ref>` (git-ignored; the network is
needed only the first time) and puts it on `PYTHONPATH` (`tools/studykit_fetch.py`). A failed fetch makes every
`import studykit` raise the cause. `STUDYKIT_PATH=<kit checkout>/src` uses a local kit instead (not in pre-push checks).

**Move to a release** (one command, one commit): `pixi run python -m studykit move vX.Y.Z`. It commits kit.toml (the
tag and its commit: a tag that moves is then refused) and the files the kit writes (`tools/studykit_*`, `.gitignore`,
the rules copy) in a temporary worktree, runs the pre-push checks on that commit and fast-forwards your branch.
When the new kit needs more or newer dependencies, the commit also changes pixi.toml and pixi.lock. Uncommitted work
elsewhere stays. It needs a committed pixi.lock.

**A repository still pinned in pixi.toml**: run the same command with a kit checkout that has `move`, once:
`PYTHONPATH=<kit>/src pixi run python -m studykit move vX.Y.Z`. It also drops the pin, adds the kit's dependencies,
adds the activation and renews pixi.lock.

**A new repository**: add the two tables above, then `PYTHONPATH=<kit>/src python -m studykit sync` writes the kit's
files (Python 3.11 or newer).

`pixi run test` runs `studykit sync` first: it rewrites the kit's files if they differ and says when a release is out.
It does neither in CI (`CI` set) or with `STUDYKIT_NO_UPDATE=1`.
A repository relaxes a check in `kit.toml`, never by editing the kit.

## AI disclosure check

`test_ai_disclosure_matches_the_history` compares each paper's AI-tools paragraph (the paragraph with "language model"
or "AI tool") with the `Co-Authored-By:` names in the repository's git history: every model family (version number
dropped) with at least 10% of the co-authored commits must be named, and "mainly X" must be the family with over 50%.
Set `[disclosure] humans` and `share` in `kit.toml`; a shallow clone or a missing git history skips the test with the reason.

## A supplement beside the paper

`[papers.X] supplement = "supplement.tex"` in kit.toml declares a second document of the same paper: its own
`\documentclass` and `\title`, its body inputs from `sections/`, built apart (page limit and abstract limit are the
paper's alone). The kit then reads both documents for `\fact` and `\claim`, the unit, one-line-paragraph, reference-tie
and caption checks, the purpose plan (the supplement's sections get headings in the paper's plan) and the register
report; the Overleaf push already sends every `.tex` of the paper's folder.

Numbers cross between the two builds through two generated files, `xref-supplement.tex` and `xref-main.tex` (`python -m studykit xref`,
which builds both documents and reads their `.aux` files). `main.tex` and the supplement `\input{xref-...}` in the preamble.
In the main text `\suppref{tab:x}` prints "Table S3 (Supplementary Material)" at the first mention in a section and
"Table S3" after; `\extref{sec:y}` prints the other document's bare number. A label the file lacks stops the build with a
package error, under tectonic and pdfLaTeX alike. Tests: the supplement builds clean, the files are current, every reference
resolves, and the supplement's tables (and figures) stand in the order the main text first mentions them. The supplement sets
`\renewcommand{\thetable}{S\arabic{table}}` (and likewise figure).

## Releasing

`python tools/release.py X.Y.Z` (from an environment with pytest, e.g. a project's: `PYTHONPATH=src <project>/.pixi/envs/default/bin/python tools/release.py X.Y.Z`) sets the version, runs the kit's tests, commits, tags and pushes. It allows at most one release a day; a fix for a fault that refuses projects' pushes passes `--blocks-push "the fault"`. Work between releases goes on the `next` branch and is tried in slab only (`move <commit>`). A project takes a release with `python -m studykit move vX.Y.Z`. Announce a release only to the projects it affects, saying whether they need it now or can skip it.

## Paper claim check (multi-agent workflow)

`workflows/paper-claim-check.js` checks at most two claims of one paper with one agent per kind of check and
claim, each holding only its rules group (`GROUPS` in the script): `source` traces every printed number to its stored
file and says whether it is a computed macro or hand-typed; `support` asks whether the stated difference, optimum or
trend exceeds run-to-run noise and seeks a simpler explanation; `qualifier` asks whether the sentence states every
condition the claim needs; `figure` checks the cited figure or table and its caption against the sentence. One
verifier then opens the evidence of every finding, seeing only the finding, and marks it confirmed, rejected or could
not check. It is read-only and starts no simulations. Run it before a headline claim goes into a paper, once per version of the claim, with
`args = {repo, paper, data, claims: [{id, text, where}]}`; the lead checks the returned evidence before any paper
text changes. The kit's tests check that printed numbers match their sources; this workflow checks whether the
wording is supported.

## Purpose review (multi-agent workflow)

`workflows/purpose-review.js` judges by reading what the purpose-plan test cannot: whether each sentence serves its
paragraph's point, each paragraph its section's job, each section the paper's claim, and whether the claim says no
more than the results show. One agent maps the paper's sections to the plan; one reviews the claim, abstract and
conclusion; one reviews each prose section (at most six); one verifier then opens every finding and marks it
confirmed, confirmed with a corrected wording, rejected or could not check. Findings are of five kinds: `cut`, `move`,
`weak-link`, `claim` and `plan-stale`. It is read-only. Run it before a draft goes to co-authors or a journal, once
per version of the paper, one paper per run, with `args = {repo, paper, plan?, keep?}` (`keep` names text the
reviewers must not reword, such as a co-author's sentences). The lead checks each verdict, asks the author before a
claim changes, and runs the paper claim check on any changed claim.
