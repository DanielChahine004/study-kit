# study-kit

What every writeup shares, in one place, so the study repositories, the paper
repositories and the thesis hold the same rules and checks:

- **writing rules** (`studykit/rules/writing-rules.md`), the core rubric every
  writeup follows; each repository adds an annex, `writing-terms.md`, that can
  override a rule by id or add its own (L1, L2, ...);
- **figures** (`studykit.figures`): vector PDF lettered in the papers' faces
  (Latin Modern Roman 8, Computer Modern math), and `save()`, which refuses a
  figure whose legend covers its data or whose lettering is too small;
- **sources** (`studykit.sources`): every `\fact` from a facts function, every
  `\claim` against the paperstore's annotations;
- **Overleaf sync** (`studykit.overleaf`): the paper goes to Overleaf without
  its markup and comes back with it;
- **references** (`studykit.references`): a writeup's `references.bib` generated from
  `report/references.txt` (key and DOI per line) and the DOIs' doi.org records, cached, so an
  invented reference cannot enter it and a DOI that names another paper fails on its key;
- **tests** (`studykit.testing`): the checks above, plus a clean build, venue
  limits, abbreviations spelled out at first use and units joined by a thin
  space.

## Using it in a repository

```toml
# pixi.toml
[pypi-dependencies]
study-kit = { git = "https://github.com/DanielChahine004/study-kit.git", tag = "v1.5.0" }

[tasks]
kit-update = "python -m studykit bump && pixi install && pixi run python -m studykit rules"
test = "python -m studykit sync && pytest -q"
```

```toml
# kit.toml, at the repository root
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

[release]
study = "study"                    # module with ALWAYS and status() (rows with family, command, done,
                                   # missing, blocked, imported): enables the `release` tests

[fresh_clone]
command = "python -m pytest -q -m 'not slow and not release'"     # the default

[checks]
machine_paths_allow = []           # globs of tracked files allowed to name a machine path
machine_paths_exclude = ["*.lock", "*.log", "results/*", "build/*", "correspondence.md", "plan/*"]   # the default
```

## Commands

- `python -m studykit.overleaf init <project-id> [paper]`: once, after the first commit, adds the
  Overleaf remote and makes the first (adopting) push; `push` and `pull` follow (see the module's docstring).
- `python -m studykit reflow [paths]`: one line per prose paragraph, as Overleaf's editor writes
  them; with no paths, every paper's `sections/*.tex` from kit.toml. It fails if any word would move.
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

The markers `slow` and `release` are registered by the kit's pytest plugin.

```python
# tests/test_kit.py
from studykit.testing import *  # noqa: F401,F403
```

The version is pinned, and `pixi run test` moves it: `studykit sync` runs first,
and when a newer release is out (it asks GitHub on every run, under a second) it bumps the pin,
installs, refreshes the rules copy and says to commit `pixi.toml`, `pixi.lock`
and the copy, so the tests then run against the new kit. It never fails a run
(offline it gives up after 3 s), and does nothing in CI (`CI` set), or with `STUDYKIT_NO_UPDATE=1`.
Leave it out of a release or submission check, which should test the pinned
kit as it is. `pixi run kit-update` does the same by hand, and every test run's
header says which version it tested against.
A repository relaxes a check in `kit.toml`, never by editing the kit.

## Releasing

Run the kit's own tests first: from a repository with an environment with pytest, e.g.
`cd <a repository that uses the kit> && KIT=<path to this checkout> && PYTHONPATH=$KIT/src STUDYKIT_NO_UPDATE=1 pixi run python -m pytest -q $KIT/tests --rootdir $KIT -c /dev/null`
Then edit, bump `version` in `pyproject.toml` and `src/studykit/__init__.py`, commit,
tag `vX.Y.Z`, push the tag.
