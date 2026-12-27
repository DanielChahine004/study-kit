"""A repository's study-kit settings: kit.toml at its root.

    [kit]                                 # the kit used here (studykit.fetch); `python -m studykit move` sets it
    version = "v1.28.0"                   # a release tag or a 40-hex commit
    commit = "<40-hex>"                   # written by `move` for a tag; fetching another commit is refused

    [papers.paper1]                       # one table per writeup, by name
    facts = "step3_outputs.facts1"        # its facts module (studykit.sources); none for claims only
    dir = "paper1"                        # its folder, if not the name (a thesis: "src/thesis")
    pages = 28                            # venue limits, if any (studykit.testing)
    abstract_words = 300
    tables = "step3_outputs.tables"       # its generated-tables module (TABLES, OUT, render(name), and
                                          # optionally macro(name), squash(text)); none if it has no tables
    purpose = "report/purpose-paper.md"   # its purpose plan (writing rules W1-W7); default report/purpose-<paper>.md; false: unchecked
    supplement = "supplement.tex"         # a second document of the same paper, beside main.tex (studykit.xref); its sections,
                                          # fit checks and captions are held to the paper's rules; the page limit is the paper's alone

    [checks]                              # optional; these are the defaults
    names = ["GATE"]                      # named, not abbreviated: exempt from S1
    overfull_pt = 1.0
    min_text_pt = 6.5
    panel_labels = true                   # figures of several panels letter them (a), (b), ... and captions name each
    figure_look = true                    # save() checks dark ink, distinct series, no rainbow map, bars from zero, labelled axes
    purpose_plan = true                   # every paper has a purpose plan (W5, W6); [papers.X] purpose = false exempts one
    panel_labels_allow = []               # figure labels or file stems whose caption need not name every panel
    ai_disclosure = true                  # each paper's AI-tools paragraph names the model families the git history shows
    pronoun_opening_ok = []               # sentence starts exempt from R14 (a sentence opening "It", "They", "This is" ...), e.g. "It follows that"
    own_authors = []                      # surnames of the authors' group: the register report lists citations of only their papers
    joined_words_ok = []                  # words others' edits may hold that the dictionary lacks, e.g. "pointwise"
    machine_paths_allow = []              # globs of tracked files allowed to hold a machine path
    machine_paths_exclude = ["*.lock", "*.log", "results/*", "build/*", "correspondence.md", "plan/*"]   # globs the scan skips

    [disclosure]                          # optional (studykit.disclosure); these are the defaults
    humans = []                           # Co-Authored-By names that are people, left out of the count
    share = 0.10                          # a family with at least this share of the co-authored commits must be named

    [release]                             # optional; the checks run with `pytest -m release`
    study = "study"                       # a module with ALWAYS and status(): a list of rows, each a dict
                                          # with family, command, done, missing, blocked, imported; set it
                                          # only in a repository whose status() returns them

    [fresh_clone]                         # optional; the slow test of the last commit in a clean clone
    command = "python -m pytest -q -m 'not slow and not release'"   # the default

    [snapshots]                           # optional; frozen copies of other repositories' code (studykit.snapshot)
    folders = ["code/slab_g4", "code/gate"]   # each must match its .snapshot.json; default: none

    [overleaf]                            # optional (studykit.edits)
    own = ["name or email"]               # authors on Overleaf counted as the repository's own; default: git config user.name and user.email
    comments = false                      # true: each pull also logs the project's comments (studykit.olcomments; needs the Overleaf cookie)
    pending = false                       # true: each pull rewrites report/pending-<paper>.md, the sentences holding unsettled tracked changes (same cookie)

    [prepush]                             # optional (studykit.prepush): checks on this PC before each push, in place of CI
    checks = ["test", "paper1-draft"]     # pixi tasks run on the pushed commit in a clean clone; a failure refuses the push
    drafts = ["paper1"]                   # build/<p>-draft/draft.pdf published to the drafts branch after a push to main
    skip = ["correspondence.md", "plan/**"]   # a push changing only these runs nothing (the default)

    [references]                          # optional (studykit.references)
    source = "list"                       # "keys": each cited key must be the paper store's key for that work,
                                          # same DOI; the bibliography stays as written. "store": report/references.txt, .json and each references.bib are
                                          # generated from the paper store (`python -m studykit references --from-store`)

    [rules]
    copy = "report/writing-rules.md"      # where `python -m studykit rules` puts the core rules
    agent = "CLAUDE.md"                   # optional: the file whose marked part holds the kit's shared agent
                                          # rules (studykit.rules); unset, no file is touched or checked

The root is the nearest directory at or above the working directory that holds kit.toml.
"""
import tomllib
from pathlib import Path

DEFAULTS = {"names": ["GATE"], "overfull_pt": 1.0, "min_text_pt": 6.5, "panel_labels": True, "figure_look": True, "purpose_plan": True, "ai_disclosure": True, "panel_labels_allow": [],
            "machine_paths_allow": [], "pronoun_opening_ok": [], "own_authors": [], "joined_words_ok": [],
            "machine_paths_exclude": ["*.lock", "*.log", "results/*", "build/*", "correspondence.md", "plan/*"]}


def root(start=None):
    here = Path(start or Path.cwd()).resolve()
    for d in (here, *here.parents):
        if (d / "kit.toml").exists():
            return d
    return here


def load(start=None):
    r = root(start)
    f = r / "kit.toml"
    cfg = tomllib.loads(f.read_text()) if f.exists() else {}
    cfg.setdefault("papers", {})
    cfg["checks"] = {**DEFAULTS, **cfg.get("checks", {})}
    cfg["disclosure"] = {"humans": [], "share": 0.10, **cfg.get("disclosure", {})}
    cfg.setdefault("rules", {}).setdefault("copy", "report/writing-rules.md")
    cfg["root"] = r
    return cfg


def facts_modules(cfg=None):
    cfg = cfg or load()
    return {p: v["facts"] for p, v in cfg["papers"].items() if "facts" in v}


def paper_dir(name, cfg=None):
    """The writeup's folder, relative to the root: its `dir`, else its name."""
    cfg = cfg or load()
    return cfg["papers"].get(name, {}).get("dir", name)


def documents(name, cfg=None):
    """The paper's .tex entry points, relative to its folder: main.tex, then its `supplement` if kit.toml sets one."""
    cfg = cfg or load()
    extra = cfg["papers"].get(name, {}).get("supplement")
    return ["main.tex"] + ([extra] if extra else [])


def supplement(name, cfg=None):
    """The paper's supplement entry point (relative to its folder), or None."""
    return (documents(name, cfg) + [None])[1]
