r"""A project's one-page overview, built so that no number is typed and changed numbers flag their wording.

    python -m studykit overview check|build [--root DIR] [--claude FILE] [--forbid REGEX ...]
    python -m studykit overview confirm SECTION [the same options]

`check` lists every refusal (exit 1) or every block whose wording to check (exit 0). `build` also writes
plan/overview.html and plan/overview.sources.md. `confirm SECTION` stores that section's current hashes
in plan/overview.toml, leaving every other byte as it was. --root defaults to the nearest directory with
kit.toml, else the working directory; --claude (default CLAUDE.md) holds the `## Objective` section.

plan/overview.toml:

    [overview]
    title = "..."
    paper = "paper1"                   # only where kit.toml gives several papers a facts module
    not_shown = ["ion-count"]          # measures no block explains yet

    [values]                           # one entry per number, one of three forms
    a = { fact = "name" }              # studykit.sources.facts(paper)
    b = { file = "results/x.csv", where = { case = "dev" }, column = "edge", format = ".2f" }
    c = { file = "results/x.json", rows = "data.rows", tag = "dev", column = "pet.sobp", format = ".1f" }
    d = { cite = "Author et al. 2022", value = "1.7" }      # a literature value, typed

    [[section]]
    id = "edge"                        # what `confirm` takes
    kind = "measure"                   # "aim" (exactly one), "measure", or "free" (the default)
    measure = "edge error"             # words found in exactly one measure (kind = "measure" only)
    title = "Far edge"
    text = "Off by {b} millimetres."   # a blank line starts a paragraph
    values_hash = "..."                # written by `confirm`
    objective_hash = "..."             # written by `confirm` (kind = "measure" only)

A value entry's file is a CSV or TSV (by suffix) with a header, or a JSON list of objects (at the dotted key
`rows`, else at the top). `where` gives the selecting column values, `tag = "x"` means `where = {tag = "x"}`,
and exactly one row must match. In JSON, `where` keys and `column` may be dotted paths into an object.
`format` is a Python format spec; a JSON float needs one. A repository whose facts() is non-empty takes
only `fact` and `cite` entries.

The measures are the `Measures:` line of `## Objective`, split on ";". Titles and texts may hold no numeric
character (str.isnumeric: digits, superscripts, fractions) outside a {placeholder}. The page title takes no placeholder. Built text holding an
absolute path, or matching a --forbid pattern or one of kit.toml's `[overview] forbid`, is refused.
"""
import argparse
import csv
import hashlib
import html
import importlib
import json
import math
import os
import re
import subprocess
import sys
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, NewType

from studykit import config

SectionId = NewType("SectionId", str)
EntryName = NewType("EntryName", str)
Hash = NewType("Hash", str)          # first 16 hex digits of a SHA-256
RelPath = NewType("RelPath", str)    # relative to the project root
Kind = Literal["aim", "measure", "free"]

PLAN = "plan/overview.toml"
PAGE = "plan/overview.html"
SOURCES = "plan/overview.sources.md"
ABSOLUTE = (r"/home/", r"/mnt/", r"C:\\", r"~/")
PLACEHOLDER = re.compile(r"\{([^{}]*)\}")
NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_-]*")


class OverviewError(Exception):
    """What refuses a build: one line per problem, each naming the section, the entry and the cause."""

    def __init__(self, *problems: str):
        super().__init__("\n".join(problems))
        self.problems = problems


@dataclass(frozen=True)
class Value:
    """A resolved entry: the text it puts in the page and where that came from."""
    name: EntryName
    text: str
    origin: str                      # "fact <name>", "row of <file>" or the citation
    files: tuple[RelPath, ...]       # its result files
    code: str = ""                   # path#Lnn of a fact's function


@dataclass(frozen=True)
class Section:
    """A section with its values filled in, its hashes and the reasons to reread its wording."""
    id: SectionId
    kind: Kind
    title: str
    paragraphs: tuple[str, ...]
    cited: tuple[EntryName, ...]
    date: str                        # latest commit date of its result files; "" if it has none
    values_hash: Hash
    objective_hash: Hash | None
    marks: tuple[str, ...]


@dataclass(frozen=True)
class Model:
    """Everything a renderer needs; the layout can change without touching the checks."""
    title: str
    sections: tuple[Section, ...]
    values: dict[EntryName, Value]
    not_shown: tuple[str, ...]       # measure texts
    refs: dict[str, str]             # each fact's code and result file (path[#Lnn]) as markdown


def digest(data: str) -> Hash:
    """The stored hash of a text."""
    return Hash(hashlib.sha256(data.encode()).hexdigest()[:16])


def git(root: Path, *args: str) -> subprocess.CompletedProcess:
    """Run git in `root`, file names taken literally."""
    return subprocess.run(["git", "--literal-pathspecs", *args], cwd=root, capture_output=True, text=True)


def table(data: object, what: str, required: dict[str, type], optional: dict[str, type]) -> dict:
    """`data` if it is a table with exactly these keys and types; OverviewError naming `what` otherwise."""
    if not isinstance(data, dict):
        raise OverviewError(f"{what}: must be a table")
    bad = [f"{what}: unknown key {k!r}" for k in data if k not in required and k not in optional]
    bad += [f"{what}: no {k!r}" for k in required if k not in data]
    bad += [f"{what}: {k!r} must be a {t.__name__}" for k, t in {**required, **optional}.items()
            if k in data and not isinstance(data[k], t)]
    if bad:
        raise OverviewError(*bad)
    return data


def measures(path: Path) -> list[str]:
    """The measures of the `Measures:` line under `## Objective`, split on ";"."""
    if not path.is_file():
        raise OverviewError(f"Objective: no file {path.name}")
    block = re.search(r"^## Objective[ \t]*$(.*?)(?=^## |\Z)", path.read_text(encoding="utf-8"), re.M | re.S)
    lines = re.findall(r"^Measures:(.*)$", block.group(1), re.M) if block else []
    if len(lines) != 1:
        raise OverviewError(f"Objective: {path.name} needs one 'Measures:' line under '## Objective', found {len(lines)}")
    found = [" ".join(m.split()).rstrip(".") for m in lines[0].split(";")]
    found = [m for m in found if m]
    if not found:
        raise OverviewError(f"Objective: the 'Measures:' line of {path.name} is empty")
    return found


def match_measure(key: str, found: list[str]) -> str:
    """The one measure that holds `key`."""
    hits = [m for m in found if key and key in m]
    if len(hits) != 1:
        raise OverviewError(f"{key!r} matches {'no measure' if not hits else f'{len(hits)} measures'} of the Objective")
    return hits[0]


# --- values ------------------------------------------------------------------------------------

def paper_facts(root: Path, paper: str | None) -> dict:
    """The facts of the project's paper ({} where there is none), computed from inside the project.
    Whatever the facts code raises (a `holds` guard included) goes through."""
    if not (root / "kit.toml").is_file():
        if paper:
            raise OverviewError(f"[overview]: paper {paper!r} given but there is no kit.toml")
        return {}
    modules = config.facts_modules(config.load(root))
    if paper is None:
        if len(modules) > 1:
            raise OverviewError(f"[overview]: kit.toml gives facts to {', '.join(sorted(modules))}; set paper = \"...\"")
        paper = next(iter(modules), None)
    elif paper not in modules:
        raise OverviewError(f"[overview]: paper {paper!r} has no facts module in kit.toml")
    if paper is None:
        return {}
    old = os.getcwd()
    os.chdir(root)
    try:
        sources = sys.modules.get("studykit.sources")
        if sources is None:
            sources = importlib.import_module("studykit.sources")
        elif sources.ROOT != root:        # imported from another directory: it fixes its root on import
            sources = importlib.reload(sources)
        return sources.facts(paper)
    finally:
        os.chdir(old)


def plain(latex: str) -> str:
    """A fact's simple LaTeX as text: $...$, \\times and \\, only."""
    text = re.sub(r"\$([^$]*)\$", r"\1", latex)
    text = re.sub(r"\\times(?![A-Za-z])", "\u00d7", text).replace("\\,", "\u2009")
    if re.search(r"[\\{}$^_~]", text):
        raise OverviewError(f"cannot turn LaTeX {latex!r} into text (only $..$, \\times and \\, are converted)")
    return text


def dotted(row: object, key: str) -> tuple[bool, object]:
    """(found, value) at the dotted key of a JSON object."""
    for part in key.split("."):
        if not isinstance(row, dict) or part not in row:
            return False, None
        row = row[part]
    return True, row


def read_rows(path: Path, key: str | None) -> list[dict]:
    """The rows of a CSV, TSV or JSON result file."""
    suffix = path.suffix.lower()
    if suffix in (".csv", ".tsv"):
        if key is not None:
            raise OverviewError("'rows' is for JSON files only")
        with path.open(encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f, delimiter="\t" if suffix == ".tsv" else ",")
            names = reader.fieldnames or []
            if len(set(names)) != len(names):
                raise OverviewError(f"{path.name} names a column twice")
            return list(reader)
    if suffix != ".json":
        raise OverviewError(f"{path.name}: a result file is .csv, .tsv or .json")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as e:
        raise OverviewError(f"{path.name} is not JSON: {e}") from e
    if key is not None:
        found, data = dotted(data, key)
        if not found:
            raise OverviewError(f"no key {key!r} in {path.name}")
    if not isinstance(data, list) or not all(isinstance(r, dict) for r in data):
        raise OverviewError(f"{path.name}: the rows must be a list of objects (set 'rows' to its key)")
    return data


def from_file(root: Path, name: EntryName, entry: dict) -> Value:
    """A number from one row and column of a git-tracked result file."""
    table(entry, "entry", {"file": str, "column": str}, {"where": dict, "tag": str, "rows": str, "format": str})
    rel, column = RelPath(entry["file"]), entry["column"]
    path = root / rel
    if Path(rel).is_absolute() or not path.resolve().is_relative_to(root):
        raise OverviewError(f"result file {rel} must be a path inside the project")
    if not path.is_file():
        raise OverviewError(f"result file {rel} is missing")
    if git(root, "ls-files", "--error-unmatch", "--", rel).returncode:
        raise OverviewError(f"result file {rel} is not tracked by git")
    where = dict(entry.get("where", {}))
    if "tag" in entry:
        if "tag" in where:
            raise OverviewError("give tag or where.tag, not both")
        where["tag"] = entry["tag"]
    if not where:
        raise OverviewError("no row selector: give where = {...} or tag = \"...\"")
    rows = read_rows(path, entry.get("rows"))
    text_file = path.suffix.lower() != ".json"
    get = (lambda r, k: (r.get(k) is not None, r.get(k))) if text_file else dotted
    for key in (*where, column):
        if not any(get(r, key)[0] for r in rows):
            raise OverviewError(f"no column {key!r} in {rel}")

    def same(row: dict, key: str, want: object) -> bool:
        found, have = get(row, key)
        if text_file:
            return found and have == str(want)
        return found and have == want and isinstance(have, bool) == isinstance(want, bool)

    hits = [r for r in rows if all(same(r, k, v) for k, v in where.items())]
    said = ", ".join(f"{k}={v!r}" for k, v in where.items())
    if len(hits) != 1:
        raise OverviewError(f"{said} matches {f'{len(hits)} rows' if hits else 'no row'} of {rel}")
    found, value = get(hits[0], column)
    if not found:
        raise OverviewError(f"no column {column!r} in the row {said} of {rel}")
    return Value(name, shown(value, entry.get("format"), text_file), f"{column} at {said}", (rel,))


def shown(value: object, spec: str | None, text_file: bool) -> str:
    """A cell as page text, formatted with `spec`."""
    if isinstance(value, bool) or not isinstance(value, (str, int, float)) or value == "":
        raise OverviewError(f"the cell holds {value!r}, not a number or a word")
    if spec is None:
        if isinstance(value, float):
            raise OverviewError(f"{value!r} needs a format (for example format = \".2f\")")
        text = str(value)
    else:
        try:
            number = float(value) if text_file else value
            if isinstance(number, float) and not math.isfinite(number):
                raise OverviewError(f"the cell holds {value!r}")
            text = format(number, spec)
        except ValueError as e:
            raise OverviewError(f"format {spec!r} does not fit {value!r}: {e}") from e
    if text.strip().lower().lstrip("+-") in ("nan", "inf", "infinity"):
        raise OverviewError(f"the cell holds {value!r}")
    return text


def resolve_entry(root: Path, name: EntryName, entry: object, facts: dict) -> Value:
    """The value of one [values] entry, in any of its three forms."""
    if not isinstance(entry, dict):
        raise OverviewError("must be a table")
    forms = [k for k in ("fact", "file", "cite") if k in entry]
    if len(forms) != 1:
        raise OverviewError("needs exactly one of fact, file or cite")
    if forms[0] == "fact":
        table(entry, "entry", {"fact": str}, {})
        fact = facts.get(entry["fact"])
        if fact is None:
            raise OverviewError(f"no fact named {entry['fact']!r}" + ("" if facts else " (no facts module here)"))
        files = tuple(dict.fromkeys(RelPath(r.partition("#")[0]) for r in fact.reads))
        return Value(name, plain(fact.value), f"fact {fact.name}", files, fact.code)
    if forms[0] == "file":
        if facts:
            raise OverviewError("this repository has facts: use fact = \"...\" (or cite), not a result file")
        return from_file(root, name, entry)
    table(entry, "entry", {"cite": str, "value": str}, {})
    if not entry["cite"].strip() or not entry["value"].strip():
        raise OverviewError("cite and value must not be empty")
    return Value(name, entry["value"], entry["cite"], ())


# --- sections ----------------------------------------------------------------------------------

def typed_numbers(text: str) -> list[str]:
    """The words of `text` that hold a numeric character outside a placeholder."""
    bare = PLACEHOLDER.sub(lambda m: " " if NAME.fullmatch(m.group(1)) else m.group(0), text)
    return [w for w in bare.split() if any(c.isnumeric() for c in w)]


def fill(text: str, values: dict[EntryName, Value], declared: dict, cited: dict) -> tuple[str, list[str]]:
    """(text with its placeholders filled, problems). An entry that failed to resolve is reported once, elsewhere."""
    problems = [f"typed number {w!r}: put it in a [values] entry" for w in typed_numbers(text)]

    def put(m: re.Match) -> str:
        name = m.group(1)
        if not NAME.fullmatch(name):
            problems.append(f"bad placeholder {m.group(0)!r}")
        elif name not in declared:
            problems.append(f"entry {name}: no such entry in [values]")
        elif name in values:
            cited[name] = values[name].text
        return values[name].text if name in values else ""

    if re.search(r"[{}]", PLACEHOLDER.sub("", text)):
        problems.append("unmatched brace")
    return PLACEHOLDER.sub(put, text), problems


def commit_date(root: Path, files: list[RelPath]) -> str:
    """The latest commit date of the files, saying so where one has uncommitted changes."""
    dates, dirty = [], False
    for f in files:
        log = git(root, "log", "-1", "--format=%cs", "--", f)
        status = git(root, "status", "--porcelain", "--ignored", "--", f)
        if log.returncode or status.returncode:
            raise OverviewError(f"git cannot date {f}: {(log.stderr or status.stderr).strip()}")
        dates += log.stdout.split()
        dirty = dirty or bool(status.stdout.strip())
    said = [max(dates)] if dates else []
    return " ".join(said + (["(uncommitted changes)"] if dirty else []))


def forbidden(where: str, text: str, patterns: list[re.Pattern]) -> list[str]:
    """A problem for each pattern the text matches."""
    return [f"{where}: forbidden text {m.group(0)!r} (pattern {p.pattern})" for p in patterns if (m := p.search(text))]


def resolve(root: Path, claude: str = "CLAUDE.md", forbid: tuple[str, ...] = ()) -> Model:
    """The checked page of the project at `root`; OverviewError lists every problem."""
    root = root.resolve()
    plan = root / PLAN
    if not plan.is_file():
        raise OverviewError(f"no {PLAN} in the project")
    try:
        data = tomllib.loads(plan.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as e:
        raise OverviewError(f"{PLAN}: {e}") from e
    table(data, PLAN, {"overview": dict, "section": list}, {"values": dict})
    head = table(data["overview"], "[overview]", {"title": str}, {"paper": str, "not_shown": list})
    declared = data.get("values", {})
    problems: list[str] = []

    patterns = [re.compile(p) for p in ABSOLUTE]
    kit_forbid = config.load(root).get("overview", {}).get("forbid", []) if (root / "kit.toml").is_file() else []
    for p in (*forbid, *kit_forbid):
        try:
            patterns.append(re.compile(p))
        except (re.error, TypeError) as e:
            raise OverviewError(f"forbid pattern {p!r}: {e}") from e

    facts = paper_facts(root, head.get("paper"))
    values: dict[EntryName, Value] = {}
    failed: dict[EntryName, str] = {}
    for name, entry in declared.items():
        try:
            if not NAME.fullmatch(name):
                raise OverviewError("a name is letters, digits, _ and -, starting with a letter or _")
            values[name] = resolve_entry(root, name, entry, facts)
        except OverviewError as e:
            failed[name] = "; ".join(e.problems)

    try:
        found = measures(root / claude)
    except OverviewError as e:
        found, no_measures = [], True
        problems += e.problems
    else:
        no_measures = False

    not_shown = []
    for key in head.get("not_shown", []):
        try:
            if not no_measures:
                not_shown.append(match_measure(str(key), found))
        except OverviewError as e:
            problems.append(f"[overview] not_shown: {e}")

    title, bad = fill(head["title"], values, declared, {})
    if PLACEHOLDER.search(head["title"]):
        bad.append("no placeholders here: no stored hash would mark a changed value")
    problems += [f"[overview] title: {b}" for b in bad] + forbidden("[overview] title", title, patterns)

    sections: list[Section] = []
    explained: set[str] = set()
    used: set[str] = set()
    ids: set[str] = set()
    aims = 0
    for n, raw in enumerate(data["section"], 1):
        try:
            s = table(raw, f"section {raw.get('id', n) if isinstance(raw, dict) else n}",
                      {"id": str, "title": str, "text": str},
                      {"kind": str, "measure": str, "values_hash": str, "objective_hash": str})
        except OverviewError as e:
            problems += e.problems
            continue
        sid, at = SectionId(s["id"]), f"section {s['id']}"
        kind = s.get("kind", "free")
        if sid in ids:
            problems.append(f"{at}: the id is used twice")
        ids.add(sid)
        if kind not in ("aim", "measure", "free"):
            problems.append(f"{at}: kind {kind!r} is not aim, measure or free")
        aims += kind == "aim"
        if (kind == "measure") != ("measure" in s):
            problems.append(f"{at}: kind = \"measure\" and measure = \"...\" go together")
        measure = None
        if kind == "measure" and "measure" in s and not no_measures:
            try:
                measure = match_measure(s["measure"], found)
                explained.add(measure)
            except OverviewError as e:
                problems.append(f"{at}: {e}")

        cited: dict[EntryName, str] = {}
        heading, bad_title = fill(s["title"], values, declared, cited)
        body, bad_body = fill(s["text"], values, declared, cited)
        problems += [f"{at}: {b}" for b in bad_title + bad_body]
        names = PLACEHOLDER.findall(s["title"] + s["text"])
        used.update(names)
        problems += [f"{at}: entry {e}: {failed[e]}" for e in dict.fromkeys(names) if e in failed]
        problems += forbidden(at, f"{heading}\n{body}", patterns)

        values_hash = digest(json.dumps(sorted([k, v] for k, v in cited.items())))
        objective_hash = digest(measure) if measure else None
        marks = []
        if s.get("values_hash") != values_hash:
            marks.append("its values changed" if "values_hash" in s else "not confirmed yet")
        if objective_hash and s.get("objective_hash") != objective_hash and "values_hash" in s:
            marks.append("its Objective line changed")
        date = commit_date(root, list(dict.fromkeys(f for e in cited for f in values[e].files)))
        sections.append(Section(sid, kind, heading, tuple(p.strip() for p in re.split(r"\n[ \t]*\n", body) if p.strip()),
                                tuple(cited), date, values_hash, objective_hash, tuple(marks)))

    problems += [f"section -: entry {e}: {why}" for e, why in failed.items() if e not in used]
    if aims != 1:
        problems.append(f"sections: need exactly one with kind = \"aim\", found {aims}")
    for m in found:
        if m not in explained and m not in not_shown:
            problems.append(f"measure {m!r}: neither explained by a section nor listed in not_shown")
        if m in explained and m in not_shown:
            problems.append(f"measure {m!r}: explained by a section and also listed in not_shown")

    model = Model(title, tuple(sections), values, tuple(not_shown), references(root, values, facts))
    if not problems:
        for name, text in ((PAGE, html.unescape(render_html(model))), (SOURCES, render_sources(model))):
            problems += forbidden(name, text, patterns)
    if problems:
        raise OverviewError(*problems)
    return model


# --- rendering ---------------------------------------------------------------------------------

def render_html(model: Model) -> str:
    """A plain, self-contained page without scripts."""
    e = html.escape
    out = ["<!doctype html>", '<html lang="en"><head><meta charset="utf-8">',
           '<meta name="viewport" content="width=device-width,initial-scale=1">', f"<title>{e(model.title)}</title>",
           "<style>body{font:16px/1.45 system-ui,sans-serif;max-width:40em;margin:auto;padding:1em}"
           ".date{color:#666;font-size:.8em}.check{background:#fff4d6;padding:.3em .6em}</style></head><body>",
           f"<h1>{e(model.title)}</h1>"]
    for s in model.sections:
        out.append(f"<section><h2>{e(s.title)}</h2>")
        if s.date:
            out.append(f'<p class="date">Results of {e(s.date)}</p>')
        if s.marks:
            out.append(f'<p class="check">Check the wording: {e(", ".join(s.marks))}.</p>')
        out += [f"<p>{e(p)}</p>" for p in s.paragraphs]
        out.append("</section>")
    return "\n".join(out + ["</body></html>", ""])


def references(root: Path, values: dict[EntryName, Value], facts: dict) -> dict[str, str]:
    """Markdown for each value's code and result files: linked as studykit.sources links them in a paper
    repository, else the path and the commit that last changed it."""
    refs = list(dict.fromkeys(r for v in values.values() for r in (v.code, *v.files) if r))
    commits = {p: git(root, "log", "-1", "--format=%h", "--", p).stdout.strip() for p in (r.partition("#")[0] for r in refs)}
    if facts:
        sources = sys.modules["studykit.sources"]
        return {r: sources.link(r, commits) for r in refs}
    return {r: f"`{r}`" + (f" @ `{commits[r]}`" if commits[r] else " (uncommitted)") for r in refs}


def render_sources(model: Model) -> str:
    """Where each value comes from, kept out of the page."""
    out = [f"# Sources of the overview: {model.title}", ""]
    for s in model.sections:
        out += [f"## {s.id}: {s.title}", ""]
        for name in s.cited:
            v = model.values[name]
            parts = [f"`{name}` = {v.text}", v.origin]
            if v.code:
                parts.append("computed by " + model.refs[v.code])
            if v.files:
                parts.append("from " + ", ".join(model.refs[f] for f in v.files))
            out.append("- " + "; ".join(parts))
        out.append("")
    out += ["## Measures not shown yet", ""] + [f"- {m}" for m in model.not_shown]
    return "\n".join(out) + "\n"


# --- confirm -----------------------------------------------------------------------------------

def statement_lines(lines: list[str]) -> list[int]:
    """The indices of the lines that start a TOML statement: not inside a multi-line string or array."""
    out, quote, depth = [], "", 0
    for n, line in enumerate(lines):
        if not quote and not depth:
            out.append(n)
        i = 0
        while i < len(line):
            c = line[i]
            if quote:
                if c == "\\" and quote[0] == '"':
                    i += 2
                    continue
                if line.startswith(quote, i):
                    i += len(quote)
                    if len(quote) == 3:          # a multi-line string may end in up to two more quotes
                        while i < len(line) and line[i] == quote[0]:
                            i += 1
                    quote = ""
                    continue
            elif c == "#":
                break
            elif c in "\"'":
                quote = c * 3 if line.startswith(c * 3, i) else c
                i += len(quote)
                continue
            elif c in "[{":
                depth += 1
            elif c in "]}":
                depth -= 1
            i += 1
    return out


def with_hashes(text: str, index: int, hashes: dict[str, Hash]) -> str:
    """`text` with the hash lines of its `index`th [[section]] set, every other byte unchanged."""
    lines = text.split("\n")
    starts = statement_lines(lines)
    headers = [n for n in starts if re.match(r"\s*\[", lines[n])]
    sections = [n for n in headers if re.match(r"\s*\[\[\s*section\s*\]\]", lines[n])]
    if index >= len(sections):
        raise OverviewError(f"{PLAN}: confirm needs each section written under a [[section]] line")
    first = sections[index]
    last = min((n for n in headers if n > first), default=len(lines))
    own = [n for n in starts if first < n < last]
    missing = []
    for key, value in hashes.items():
        pattern = re.compile(rf"(\s*{key}\s*=\s*)(\"[^\"]*\"|'[^']*')(.*)", re.S)
        for n in own:
            if m := pattern.fullmatch(lines[n]):
                lines[n] = f'{m.group(1)}"{value}"{m.group(3)}'
                break
        else:
            missing.append(f'{key} = "{value}"')
    if missing:
        after = next((n for n in own if re.match(r"\s*id\s*=", lines[n])), None)
        if after is None:
            raise OverviewError(f"{PLAN}: confirm needs the section's id on a line of its own")
        end = "\r" if lines[first].endswith("\r") else ""
        if after == len(lines) - 1:          # the file ends on the id line, with no newline
            lines[after] += end
            lines += (end + "\n").join(missing).split("\n")
        else:
            lines[after + 1:after + 1] = [m + end for m in missing]
    return "\n".join(lines)


def confirm(root: Path, model: Model, section: str) -> None:
    """Store the section's current hashes in plan/overview.toml."""
    index = next((n for n, s in enumerate(model.sections) if s.id == section), None)
    if index is None:
        raise OverviewError(f"no section {section!r} (there are: {', '.join(s.id for s in model.sections)})")
    s = model.sections[index]
    hashes = {"values_hash": s.values_hash}
    if s.objective_hash:
        hashes["objective_hash"] = s.objective_hash
    plan = root / PLAN
    old = plan.read_bytes().decode("utf-8")
    new = with_hashes(old, index, hashes)
    want = tomllib.loads(old)
    want["section"][index].update(hashes)
    if tomllib.loads(new) != want:
        raise OverviewError(f"{PLAN}: the hashes of section {section} cannot be set line by line; nothing written")
    plan.write_bytes(new.encode("utf-8"))


def main(argv: list[str]) -> int:
    """The `overview` command; the exit status."""
    ap = argparse.ArgumentParser(prog="python -m studykit overview", description="a project's checked one-page overview")
    ap.add_argument("command", choices=("check", "build", "confirm"))
    ap.add_argument("section", nargs="?")
    ap.add_argument("--root", type=Path)
    ap.add_argument("--claude", default="CLAUDE.md")
    ap.add_argument("--forbid", nargs="+", action="extend", default=[], metavar="REGEX")
    a = ap.parse_args(argv)
    if (a.command == "confirm") != (a.section is not None):
        ap.error("confirm takes one SECTION; check and build take none")
    root = (a.root or config.root()).resolve()
    try:
        model = resolve(root, a.claude, tuple(a.forbid))
        if a.command == "confirm":
            confirm(root, model, a.section)
            print(f"confirmed section {a.section}")
            return 0
        if a.command == "build":
            (root / PAGE).write_text(render_html(model), encoding="utf-8")
            (root / SOURCES).write_text(render_sources(model), encoding="utf-8")
            print(f"wrote {PAGE} and {SOURCES}")
    except OverviewError as e:
        print(e, file=sys.stderr)
        return 1
    for s in model.sections:
        if s.marks:
            print(f"check the wording: section {s.id}: {', '.join(s.marks)}")
    return 0
