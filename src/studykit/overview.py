r"""A project's one-page overview, built so that no number is typed and changed numbers flag their wording.

    python -m studykit overview check|build [--claude FILE] [--forbid REGEX ...]
    python -m studykit overview confirm SECTION [the same options]

`check` lists every refusal (exit 1) or every block whose wording to check (exit 0). Both `check` and
`build` print each measure of the Objective with the ids of the blocks that claim it, "not shown yet" or
"NO BLOCK"; plan/overview.sources.md holds the same list. Both also print "typed by hand: N" and each
`cite` and `date` entry (name, value, cite), the values no file or fact backs; sources.md opens with them. `build` also writes plan/overview.html and plan/overview.sources.md. `confirm SECTION` stores that section's current hashes
in plan/overview.toml, leaving every other byte as it was. It runs inside the project: the root is the nearest
directory with kit.toml, else the working directory; --claude (default CLAUDE.md) holds the `## Objective` section.

plan/overview.toml:

    [overview]
    title = "..."
    paper = "paper1"                   # only where kit.toml gives several papers a facts module
    not_shown = ["ion-count"]          # measures no block explains yet
    lead = "So far **simulated** data."   # under the title; no placeholders
    terms = ["3D", "C-12"]             # names that hold a digit, allowed in any text exactly as listed
    colours = { pet = "#d55e00" }      # the colour keys of the bars (#rgb, #rrggbb or a CSS name)

    [values]                           # one entry per number, one of four forms
    a = { fact = "name" }              # studykit.sources.facts(paper)
    b = { file = "results/x.csv", where = { case = "dev" }, column = "edge", format = ".2f" }
    c = { file = "results/x.json", rows = "data.rows", tag = "dev", column = "pet.sobp", format = ".1f" }
    d = { cite = "Author et al. 2022", value = "1.7" }      # a literature value, typed
    e = { date = "2026-12-26" }        # shown as "26 Dec 2026"; style = "day-month" ("26 Dec") or "day" ("26")

    [[section]]
    id = "edge"                        # what `confirm` takes
    kind = "measure"                   # "aim" (exactly one), "measure", or "free" (the default)
    measure = "edge error"             # words found in exactly one measure (kind = "measure" only)
    title = "Far edge"                 # open sections are numbered by the tool
    place = "left"                     # "left" (default), "right" (second PC column), "fold", "gap" (callout)
    note = "Development results"       # grey line under the title; "results saved DATE" is appended
    text = "Off by {b} millimetres."   # a blank line starts a paragraph; `text` comes before `body`
    values_hash = "..."                # written by `confirm`
    objective_hash = "..."             # written by `confirm` (kind = "measure" only)

    [[section.body]]                   # ordered elements (a section needs `text`, `body` or both)
    type = "text"                      # text; style = "small" | "sub" | "heading" | "rail"
    type = "bars"                      # title, unit, format, top; items = [{ label, value, colour }]
    type = "bars"                      # grouped: measures = [{ title, unit, format, top }], head = true,
                                       #   items = [{ label, values = [..], colour }]
    type = "table"                     # head = [..], rows = [[..], ..]
    type = "picture"                   # file, caption, alt; half = true, width = 460, produced_by = "x.py"
    type = "fold"                      # summary; body = the nested elements ([[section.body.body]])
    type = "flow"                      # steps = [{ text, images = [{ file, alt, label, produced_by }] }]; the
                                       #   first is the input, the last the output, the tool numbers the others

In any text, `**bold**`, `*italic*`, and lines all starting "- " make a list. `value` and `values` name
[values] entries; a bar's length is its number over `top` (an entry name or a list of names, their maximum
taken; without it the largest item). `format` prints a bar's number; without it the entry's text is used.
A picture is a PNG or SVG inside the project, tracked by git, or made by the tracked script `produced_by`
(.py, .sh, .R, .jl, .ipynb or executable). Empty texts, tables, flows and folds are refused.
A section's values_hash covers its table in overview.toml (the two hashes aside), each value it shows, as
shown, and the bytes of its pictures.

A term is a name of one of these forms: 1D to 4D, optionally with -LETTERS (4D-CT); a capital letter, letters,
an optional hyphen and one to four digits (C-12, Geant4, F-18); or a formula of capitalised symbols with
counts and at least one digit (H2O, CO2).

A value entry's file is a CSV or TSV (by suffix) with a header, or a JSON list of objects (at the dotted key
`rows`, else at the top). `where` gives the selecting column values, `tag = "x"` means `where = {tag = "x"}`,
and exactly one row must match. In JSON, `where` keys and `column` may be dotted paths into an object.
`format` is a Python format spec; a JSON float needs one, and a text cell with one must hold a number. No
entry may resolve to nothing, "none", "nan" or "inf". A `cite` value is one number with an optional unit word
or "%" (no month names); on the page it carries its citation as a title attribute. A repository whose facts()
is non-empty takes only `fact` and `date` entries, and a fact is shown as given: bars set no `format` on it.

A result file or picture must be tracked by git, and so must the file a symlink leads to; nothing outside the
project is read. A section's date is the latest commit date of its result files and of its facts' code, with
"uncommitted changes" where one of them is changed.

The measures are the `Measures:` line of `## Objective`, split on ";". Titles and texts may hold no numeric
character (str.isnumeric: digits, superscripts, fractions) outside a {placeholder} or a listed term; this
covers titles, lead, notes, text, labels, units, heads, cells, summaries, captions and alt texts. The page
title and lead take no placeholder. Built text (picture data aside, but the text of an SVG included) holding an
absolute path, or matching a --forbid pattern or one of kit.toml's `[overview] forbid`, is refused. An absolute
path is: "/name" at the start of a word (so not the "/" of a ratio "a/b" or inside a URL), a drive "X:\\" or
"X:/", a UNC "\\\\host\\share", "~/" or "~user/", and "file:/".

Known gaps: number words and the digits of scripts that str.isnumeric misses are not refused; a change to a
file marked `git update-index --assume-unchanged` is not flagged; nor is one to a module the facts code imports.
"""
import argparse
import base64
import csv
import datetime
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
Colour = NewType("Colour", str)      # a validated CSS colour
DataUri = NewType("DataUri", str)    # an embedded picture
Percent = NewType("Percent", float)  # a bar's length over its scale
Kind = Literal["aim", "measure", "free"]
Form = Literal["fact", "file", "cite", "date"]
Place = Literal["left", "right", "fold", "gap"]
Style = Literal["", "small", "sub", "heading", "rail"]

PLAN = "plan/overview.toml"
PAGE = "plan/overview.html"
SOURCES = "plan/overview.sources.md"
ABSOLUTE = (
    r"(?<![^\s\"'`(\[{=,;:|>])/(?!/)[A-Za-z_.~][\w.~-]*",     # POSIX: "/name" starting a word
    r"(?<![A-Za-z])[A-Za-z]:(?:\\|/(?!/))",                     # a Windows drive
    r"(?<![\\\w])\\\\[\w.-]+\\[\w$.-]+",                          # UNC
    r"(?<![\w.])~(?:[A-Za-z_][\w-]*)?/",                         # a home directory
    r"\bfile:/",
)
PLACEHOLDER = re.compile(r"\{([^{}]*)\}")
NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_-]*")
FORMAT = re.compile(r"[+\- ]?[,_]?(\.\d+)?[dfFeEgG%]?")     # no fill, width or zeros: they would type digits
COLOUR = re.compile(r"#[0-9a-fA-F]{3}([0-9a-fA-F]{3})?|[a-z]+")
TERM = re.compile(r"[1-4]D(?:-[A-Z]+)?|[A-Z][A-Za-z]*-?\d{1,4}|(?:[A-Z][a-z]?\d{0,3})+")
ONE_NUMBER = re.compile(r"[+\-\u2212]?(?:\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:[.,]\d+)?)(?:[eE][+\-]?\d+)?"
                        r"(?:[ \u00a0\u2009]?(?P<unit>%|(?:\u00b0|[^\W\d_]){1,12}(?:/[^\W\d_]{1,12})?[\u00b2\u00b3]?))?")
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
SCRIPTS = (".py", ".sh", ".R", ".jl", ".ipynb")
CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
CITED = re.compile("\x02([^\x04]*)\x04([^\x03]*)\x03")          # a cited value in a filled text, with its citation
SVG_DATA = re.compile(r"data:[\w/+.-]+;base64,[A-Za-z0-9+/=\s]*")
MADE_LINK = re.compile(r"\]\(/blob/[^)]*\)")                      # a fact's link where the repository has no remote
PAYLOAD = re.compile(r'src="data:image/(?:png|svg\+xml);base64,[A-Za-z0-9+/=]*"')


class OverviewError(Exception):
    """What refuses a build: one line per problem, each naming the section, the entry and the cause."""

    def __init__(self, *problems: str, coverage: tuple[str, ...] = (), typed: tuple["Value", ...] | None = None):
        super().__init__("\n".join(problems))
        self.problems = problems
        self.coverage = coverage         # the measure list, where the Objective could be read
        self.typed = typed               # the cite entries, where [values] could be read


@dataclass(frozen=True)
class Value:
    """A resolved entry: the text it puts in the page and where that came from."""
    name: EntryName
    text: str
    origin: str                      # "fact <name>", "row of <file>" or the citation
    files: tuple[RelPath, ...]       # its result files
    code: str = ""                   # path#Lnn of a fact's function
    number: float | None = None      # what a bar measures; None where the entry is not a number
    form: Form = "file"


@dataclass(frozen=True)
class Image:
    """An embedded picture."""
    uri: DataUri
    alt: str
    label: str


@dataclass(frozen=True)
class Text:
    paragraphs: tuple[str, ...]
    style: Style


@dataclass(frozen=True)
class Bar:
    shown: str                       # the number and its unit
    percent: Percent


@dataclass(frozen=True)
class BarRow:
    label: str
    colour: Colour
    bars: tuple[Bar, ...]


@dataclass(frozen=True)
class Bars:
    """One measure (grouped = False, `titles` its title) or several side by side."""
    titles: tuple[str, ...]
    grouped: bool
    head: bool
    rows: tuple[BarRow, ...]


@dataclass(frozen=True)
class Table:
    head: tuple[str, ...]
    rows: tuple[tuple[str, ...], ...]


@dataclass(frozen=True)
class Picture:
    image: Image
    caption: str
    half: bool
    width: int | None


@dataclass(frozen=True)
class Fold:
    summary: str
    body: tuple["Block", ...]


@dataclass(frozen=True)
class Step:
    text: str
    images: tuple[Image, ...]


@dataclass(frozen=True)
class Flow:
    steps: tuple[Step, ...]


Block = Text | Bars | Table | Picture | Fold | Flow


@dataclass(frozen=True)
class Section:
    """A section with its values filled in, its hashes and the reasons to reread its wording."""
    id: SectionId
    kind: Kind
    place: Place
    title: str
    note: str
    body: tuple[Block, ...]
    cited: tuple[EntryName, ...]
    pictures: tuple[str, ...]        # markdown: each picture file and how it is kept
    date: str                        # latest commit date of its result files; "" if it has none
    values_hash: Hash
    objective_hash: Hash | None
    marks: tuple[str, ...]


@dataclass(frozen=True)
class Model:
    """Everything a renderer needs; the layout can change without touching the checks."""
    title: str
    lead: str
    sections: tuple[Section, ...]
    values: dict[EntryName, Value]
    coverage: tuple[str, ...]        # "measure: blocks that claim it" lines
    typed: tuple[Value, ...]         # the cite and date entries
    refs: dict[str, str]             # each fact's code and result file (path[#Lnn]) as markdown


def digest(data: str) -> Hash:
    """The stored hash of a text."""
    return Hash(hashlib.sha256(data.encode()).hexdigest()[:16])


def git(root: Path, *args: str) -> subprocess.CompletedProcess:
    """Run git in `root`, file names taken literally."""
    return subprocess.run(["git", "--literal-pathspecs", *args], cwd=root, capture_output=True, text=True)


def both(root: Path, rel: str, what: str) -> list[str]:
    """`rel` and, where a symlink leads elsewhere, the file it leads to; refused outside the project."""
    real = (root / rel).resolve()
    if Path(rel).is_absolute() or not real.is_relative_to(root):
        raise OverviewError(f"{what} {rel} must be a path inside the project")
    return list(dict.fromkeys((rel, real.relative_to(root).as_posix())))


def project_file(root: Path, rel: str, what: str, tracked: bool = True) -> Path:
    """The path of a project file that must exist and, unless said otherwise, be tracked (a link's target too)."""
    names = both(root, rel, what)
    path = root / rel
    if not path.is_file():
        raise OverviewError(f"{what} {rel} is missing")
    if tracked and any(git(root, "ls-files", "--error-unmatch", "--", n).returncode for n in names):
        raise OverviewError(f"{what} {rel} is not tracked by git")
    return path


def bare(text: str) -> str:
    """A filled text without its citation markers."""
    return CITED.sub(r"\1", text)


def cite_mark(text: str, value: Value) -> str:
    """`text`, carrying the citation where the value is a cited one."""
    return f"\x02{text}\x04{' '.join(value.origin.split())}\x03" if value.form == "cite" else text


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
        sources = importlib.import_module("studykit.sources")
        if sources.ROOT != root:          # it fixes its root when first imported
            raise OverviewError(f"facts are already loaded for another project: one project per process, run inside it")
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
    path = project_file(root, rel, "result file")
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
    return Value(name, shown(value, entry.get("format")), f"{column} at {said}", (rel,), number=numeric(value))


def numeric(value: object) -> float | None:
    """The finite number a cell or text holds, else None."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    return int(number) if isinstance(value, int) else number


def check_format(spec: str) -> None:
    """Refuse a format spec that could put digits of its own on the page."""
    if not FORMAT.fullmatch(spec):
        raise OverviewError(f"format {spec!r}: only a sign, a thousands separator, a precision and a type")


def shown(value: object, spec: str | None) -> str:
    """A cell as page text, formatted with `spec`; a text cell with a spec is read as a number first."""
    if isinstance(value, bool) or not isinstance(value, (str, int, float)) or value == "":
        raise OverviewError(f"the cell holds {value!r}, not a number or a word (no value)")
    if spec is None:
        if isinstance(value, float):
            raise OverviewError(f"{value!r} needs a format (for example format = \".2f\")")
        return str(value)
    check_format(spec)
    number = value
    if isinstance(value, str):
        try:
            number = int(value) if spec.endswith("d") else float(value)
        except ValueError as e:
            raise OverviewError(f"the cell holds {value!r}, not a number (no value to format)") from e
    if isinstance(number, float) and not math.isfinite(number):
        raise OverviewError(f"the cell holds {value!r}: no value")
    try:
        return format(number, spec)
    except ValueError as e:
        raise OverviewError(f"format {spec!r} does not fit {value!r}: {e}") from e


def date_text(entry: dict) -> str:
    """A `date` entry as the page shows it."""
    given, style = entry["date"], entry.get("style", "")
    try:
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", given):
            raise ValueError("write it YYYY-MM-DD")
        day = datetime.date.fromisoformat(given)
    except ValueError as e:
        raise OverviewError(f"date {given!r} is not a date: {e}") from e
    forms = {"": f"{day.day} {MONTHS[day.month - 1]} {day.year}", "day-month": f"{day.day} {MONTHS[day.month - 1]}",
             "day": str(day.day)}
    if style not in forms:
        raise OverviewError(f"style {style!r} is not day-month or day")
    return forms[style]


def check_value(value: Value) -> Value:
    """`value` if it says something: not blank, none, nan or inf."""
    text = value.text.strip().lower()
    words = re.split(r"[\s\u00d7]+", text)
    if not text or text == "none" or any(w.strip("()").lstrip("+-\u2212") in ("nan", "inf", "infinity") for w in words):
        raise OverviewError(f"it holds {value.text!r}: no value")
    return value


def resolve_entry(root: Path, name: EntryName, entry: object, facts: dict) -> Value:
    """The value of one [values] entry, in any of its four forms."""
    if not isinstance(entry, dict):
        raise OverviewError("must be a table")
    forms = [k for k in ("fact", "file", "cite", "date") if k in entry]
    if len(forms) != 1:
        raise OverviewError("needs exactly one of fact, file, cite or date")
    if forms[0] == "fact":
        table(entry, "entry", {"fact": str}, {})
        fact = facts.get(entry["fact"])
        if fact is None:
            raise OverviewError(f"no fact named {entry['fact']!r}" + ("" if facts else " (no facts module here)"))
        files = tuple(dict.fromkeys(RelPath(r.partition("#")[0]) for r in fact.reads))
        if not isinstance(fact.value, str):
            raise OverviewError(f"fact {fact.name} is {fact.value!r}: no value")
        text = plain(fact.value)
        return check_value(Value(name, text, f"fact {fact.name}", files, fact.code, numeric(text), "fact"))
    if forms[0] == "file":
        if facts:
            raise OverviewError("this repository has facts: use fact = \"...\", not a result file")
        return check_value(from_file(root, name, entry))
    if forms[0] == "date":
        table(entry, "entry", {"date": str}, {"style": str})
        return Value(name, date_text(entry), f"date {entry['date']}", (), form="date")
    if facts:
        raise OverviewError("a repository with facts takes no cite: give the literature value through a fact")
    table(entry, "entry", {"cite": str, "value": str}, {})
    cite, text = entry["cite"], entry["value"]
    if not cite.strip() or CONTROL.search(cite):
        raise OverviewError("cite must be a text naming the source")
    found = ONE_NUMBER.fullmatch(text)
    if not found or (found["unit"] or "")[:3].title() in MONTHS:
        raise OverviewError(f"value {text!r}: a cited value is one number with an optional unit; a date is a date entry")
    return Value(name, text, cite, (), number=numeric(text), form="cite")


# --- sections ----------------------------------------------------------------------------------

def is_name(term: str) -> bool:
    """Whether a term is a name that holds a digit, not a quantity (the forms are in the module docstring)."""
    return bool(TERM.fullmatch(term)) and any(c.isdigit() for c in term)


def typed_numbers(text: str, terms: tuple[str, ...]) -> list[str]:
    """The words of `text` that hold a numeric character outside a placeholder or a listed term."""
    bare = PLACEHOLDER.sub(lambda m: " " if NAME.fullmatch(m.group(1)) else m.group(0), text)
    for term in sorted(terms, key=len, reverse=True):
        bare = re.sub(rf"(?<![\w.,]){re.escape(term)}(?!\w|[.,]\d)", " ", bare)
    return [w for w in bare.split() if any(c.isnumeric() for c in w)]


class Reader:
    """Reads one section's (or the page head's) text and elements, collecting what it shows and what is wrong."""

    def __init__(self, root: Path, at: str, values: dict[EntryName, Value], declared: dict,
                 failed: dict[EntryName, str], terms: tuple[str, ...], colours: dict[str, Colour],
                 patterns: list[re.Pattern]):
        self.root, self.at, self.values, self.declared = root, at, values, declared
        self.failed, self.terms, self.colours, self.patterns = failed, terms, colours, patterns
        self.problems: list[str] = []
        self.texts: list[str] = []                        # every filled text, for the forbidden patterns
        self.cited: set[tuple[str, str]] = set()          # (entry or "file x", as shown): the values hash
        self.names: list[EntryName] = []                  # entries referred to
        self.pictures: list[str] = []

    def problem(self, why: str) -> None:
        self.problems.append(f"{self.at}: {why}")

    def entry(self, name: str) -> Value | None:
        """The resolved entry `name`; None (with the problem recorded) where there is none."""
        if name not in self.declared:
            self.problem(f"entry {name}: no such entry in [values]")
            return None
        if name not in self.names:
            self.names.append(EntryName(name))
            if name in self.failed:
                self.problem(f"entry {name}: {self.failed[name]}")
        return self.values.get(name)

    def prose(self, template: object) -> str:
        """The template with its placeholders filled; typed numbers and bad placeholders are problems."""
        if not isinstance(template, str):
            self.problem(f"{template!r} must be a text")
            return ""
        if CONTROL.search(template):
            self.problem("a text holds a control character")
            return ""
        for w in typed_numbers(template, self.terms):
            self.problem(f"typed number {w!r}: put it in a [values] entry")

        def put(m: re.Match) -> str:
            name = m.group(1)
            if not NAME.fullmatch(name):
                self.problem(f"bad placeholder {m.group(0)!r}")
                return ""
            value = self.entry(name)
            if value is None:
                return ""
            self.cited.add((name, value.text))
            return cite_mark(value.text, value)

        if re.search(r"[{}]", PLACEHOLDER.sub("", template)):
            self.problem("unmatched brace")
        text = PLACEHOLDER.sub(put, template)
        self.texts.append(bare(text))
        return text

    def required(self, template: object, what: str) -> str:
        """`prose` of a template that must not be empty."""
        if isinstance(template, str) and not template.strip():
            raise OverviewError(f"empty {what}")
        return self.prose(template)

    def paragraphs(self, template: object) -> tuple[str, ...]:
        return tuple(p.strip() for p in re.split(r"\n[ \t]*\n", self.prose(template)) if p.strip())

    # --- pictures

    def image(self, data: dict, label: str) -> Image:
        """The embedded picture of an element or flow image."""
        rel, maker = data["file"], data.get("produced_by")
        path = project_file(self.root, rel, "picture", tracked=maker is None)
        if maker is not None:
            script = project_file(self.root, maker, "script").resolve()
            if script.suffix not in SCRIPTS and not script.stat().st_mode & 0o111:
                raise OverviewError(f"produced_by {maker} is not a script ({', '.join(SCRIPTS)} or executable)")
        raw = path.read_bytes()
        suffix = path.suffix.lower()
        if suffix == ".png" and raw.startswith(b"\x89PNG\r\n\x1a\n"):
            mime = "image/png"
        elif suffix == ".svg" and b"<svg" in raw:
            mime = "image/svg+xml"
            try:
                inside = html.unescape(SVG_DATA.sub("", raw.decode("utf-8")))
            except UnicodeDecodeError as e:
                raise OverviewError(f"picture {rel} is not UTF-8 text: {e}") from e
            if bad := forbidden(f"inside picture {rel}", inside, self.patterns):
                raise OverviewError(*bad)
        else:
            raise OverviewError(f"picture {rel} is not a PNG or SVG file")
        alt = bare(self.prose(data["alt"]))
        if not alt.strip():
            raise OverviewError(f"picture {rel}: 'alt' must not be empty")
        self.cited.add((f"file {rel}", hashlib.sha256(raw).hexdigest()[:16]))
        self.pictures.append(f"picture `{rel}`" + (f", produced by `{maker}`" if maker else ""))
        return Image(DataUri(f"data:{mime};base64,{base64.b64encode(raw).decode()}"), alt, label)

    # --- bars

    def number(self, name: str) -> tuple[float, Value] | None:
        value = self.entry(name)
        if value is None:
            return None
        if value.number is None or value.number < 0:
            raise OverviewError(f"entry {name} is {value.text!r}: a bar needs a number from zero up")
        return value.number, value

    def scale(self, top: object, names: list[str]) -> float | None:
        """The number a full bar stands for."""
        if top is None:
            given = names
        else:
            given = [top] if isinstance(top, str) else top
            if not given or not all(isinstance(n, str) for n in given):
                raise OverviewError("'top' is an entry name or a list of entry names")
        found = []
        for n in given:
            got = self.number(n)
            if got is None:
                return None
            if top is not None:
                self.cited.add((n, got[1].text))
            found.append(got[0])
        return max(found)

    def bars(self, data: dict) -> Bars | None:
        grouped = "measures" in data
        single = {"title": str, "unit": str, "format": str, "top": object}
        if grouped:
            table(data, "bars", {"type": str, "measures": list, "items": list}, {"head": bool})
            measures_ = [table(m, "measure", {"title": str}, {"unit": str, "format": str, "top": object})
                         for m in data["measures"]]
        else:
            table(data, "bars", {"type": str, "items": list}, single)
            measures_ = [data]
        value_key, value_type = ("values", list) if grouped else ("value", str)
        items = [table(i, "item", {"label": str, "colour": str, value_key: value_type}, {}) for i in data["items"]]
        if not measures_ or not (items or data.get("head")):
            raise OverviewError("no items or no measures")
        names = [i["values"] if grouped else [i["value"]] for i in items]
        if any(len(n) != len(measures_) or not all(isinstance(x, str) for x in n) for n in names):
            raise OverviewError("each item needs one entry name per measure")
        columns = []
        for k, m in enumerate(measures_):
            title, unit = self.prose(m.get("title", "")), self.prose(m.get("unit", ""))
            spec = m.get("format")
            if spec is not None:
                check_format(spec)
            top = self.scale(m.get("top"), [n[k] for n in names]) if names else None
            columns.append((title, unit, spec, top))
        rows = []
        for item, given in zip(items, names):
            if item["colour"] not in self.colours:
                raise OverviewError(f"no colour {item['colour']!r} in [overview] colours")
            cells = []
            for name, (_, unit, spec, top) in zip(given, columns):
                got = self.number(name)
                if got is None or top is None:
                    continue
                number, value = got
                if value.form == "fact" and spec is not None:
                    raise OverviewError(f"entry {name} is a fact, shown as given: no format")
                if number > top:
                    raise OverviewError(f"entry {name} = {value.text} is above the top {top:g}")
                try:
                    text = value.text if spec is None else format(number, spec)
                except ValueError as e:
                    raise OverviewError(f"format {spec!r} does not fit entry {name}: {e}") from e
                self.cited.add((name, text))
                self.texts.append(text + bare(unit))
                cells.append(Bar(cite_mark(text, value) + unit, Percent(100 * number / top if top else 0.0)))
            rows.append(BarRow(self.prose(item["label"]), self.colours[item["colour"]], tuple(cells)))
        return Bars(tuple(c[0] for c in columns), grouped, data.get("head", False), tuple(rows))

    # --- elements

    def element(self, data: object) -> Block | None:
        """One element of a body."""
        kind = data.get("type") if isinstance(data, dict) else None
        if kind == "text":
            table(data, "text", {"type": str, "text": str}, {"style": str})
            style = data.get("style", "")
            if style not in ("", "small", "sub", "heading", "rail"):
                raise OverviewError(f"style {style!r} is not small, sub, heading or rail")
            if not data["text"].strip():
                raise OverviewError("empty text")
            return Text(self.paragraphs(data["text"]), style)
        if kind == "bars":
            return self.bars(data)
        if kind == "table":
            table(data, "table", {"type": str, "head": list, "rows": list}, {})
            if not data["head"] or not data["rows"]:
                raise OverviewError("empty table: it needs a head and rows")
            if not all(isinstance(r, list) and len(r) == len(data["head"]) for r in data["rows"]):
                raise OverviewError("each row needs as many cells as the head")
            return Table(tuple(self.prose(h) for h in data["head"]),
                         tuple(tuple(self.prose(c) for c in r) for r in data["rows"]))
        if kind == "picture":
            table(data, "picture", {"type": str, "file": str, "caption": str, "alt": str},
                  {"half": bool, "width": int, "produced_by": str})
            caption = self.prose(data["caption"])
            if not caption.strip():
                raise OverviewError("'caption' must not be empty")
            return Picture(self.image(data, ""), caption, data.get("half", False), data.get("width"))
        if kind == "fold":
            table(data, "fold", {"type": str, "summary": str, "body": list}, {})
            if not data["body"]:
                raise OverviewError("empty fold")
            return Fold(self.prose(data["summary"]), self.body(data["body"]))
        if kind == "flow":
            table(data, "flow", {"type": str, "steps": list}, {})
            if not data["steps"]:
                raise OverviewError("empty flow")
            steps = []
            for raw in data["steps"]:
                step = table(raw, "step", {"text": str}, {"images": list})
                images = []
                for i in step.get("images", []):
                    table(i, "image", {"file": str, "alt": str}, {"label": str, "produced_by": str})
                    images.append(self.image(i, self.prose(i.get("label", ""))))
                steps.append(Step(self.required(step["text"], "step"), tuple(images)))
            return Flow(tuple(steps))
        raise OverviewError(f"type {kind!r} is not text, bars, table, picture, fold or flow")

    def body(self, elements: list) -> tuple[Block, ...]:
        blocks = []
        for n, data in enumerate(elements, 1):
            try:
                block = self.element(data)
            except OverviewError as e:
                kind = data.get("type") if isinstance(data, dict) else None
                for why in e.problems:
                    self.problem(f"element {n} ({kind}): {why}")
                continue
            if block is not None:
                blocks.append(block)
        return tuple(blocks)


def commit_date(root: Path, files: list[RelPath]) -> str:
    """The latest commit date of the files, saying so where one has uncommitted changes."""
    dates, dirty = [], False
    for f in dict.fromkeys(n for rel in files for n in both(root, rel, "file")):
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
    head = table(data["overview"], "[overview]", {"title": str},
                 {"paper": str, "not_shown": list, "lead": str, "terms": list, "colours": dict})
    declared = data.get("values", {})
    problems: list[str] = []
    terms = []
    for term in head.get("terms", []):
        if isinstance(term, str) and is_name(term):
            terms.append(term)
        else:
            problems.append(f"[overview] terms: {term!r} is not a name holding a digit (such as 3D, C-12 or H2O)")
    colours = {}
    for key, css in head.get("colours", {}).items():
        if isinstance(css, str) and COLOUR.fullmatch(css):
            colours[key] = Colour(css)
        else:
            problems.append(f"[overview] colours: {key} = {css!r} is not #rgb, #rrggbb or a colour name")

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

    def reader(at: str) -> Reader:
        return Reader(root, at, values, declared, failed, tuple(terms), colours, patterns)

    heads = {}
    for key in ("title", "lead"):
        r = reader(f"[overview] {key}")
        template = head.get(key, "")
        heads[key] = bare(r.prose(template))
        if PLACEHOLDER.search(template):
            r.problem("no placeholders here: no stored hash would mark a changed value")
        problems += r.problems + forbidden(r.at, heads[key], patterns)

    sections: list[Section] = []
    explained: dict[str, list[str]] = {}
    used: set[str] = set()
    ids: set[str] = set()
    aims = 0
    for n, raw in enumerate(data["section"], 1):
        try:
            s = table(raw, f"section {raw.get('id', n) if isinstance(raw, dict) else n}",
                      {"id": str, "title": str},
                      {"kind": str, "measure": str, "values_hash": str, "objective_hash": str, "place": str,
                       "note": str, "text": str, "body": list})
        except OverviewError as e:
            problems += e.problems
            continue
        sid, at = SectionId(s["id"]), f"section {s['id']}"
        kind = s.get("kind", "free")
        place = s.get("place", "left")
        if sid in ids:
            problems.append(f"{at}: the id is used twice")
        ids.add(sid)
        if kind not in ("aim", "measure", "free"):
            problems.append(f"{at}: kind {kind!r} is not aim, measure or free")
        if place not in ("left", "right", "fold", "gap"):
            problems.append(f"{at}: place {place!r} is not left, right, fold or gap")
        if "text" not in s and "body" not in s:
            problems.append(f"{at}: no 'text' or 'body'")
        if ("text" in s and not s["text"].strip()) or ("text" not in s and s.get("body") == []):
            problems.append(f"{at}: empty 'text' or 'body'")
        aims += kind == "aim"
        if (kind == "measure") != ("measure" in s):
            problems.append(f"{at}: kind = \"measure\" and measure = \"...\" go together")
        measure = None
        if kind == "measure" and "measure" in s and not no_measures:
            try:
                measure = match_measure(s["measure"], found)
                explained.setdefault(measure, []).append(sid)
            except OverviewError as e:
                problems.append(f"{at}: {e}")

        r = reader(at)
        heading = r.prose(s["title"])
        note = r.prose(s.get("note", ""))
        body = (Text(r.paragraphs(s["text"]), ""),) if s.get("text", "").strip() else ()
        body += r.body(s.get("body", []))
        used.update(r.names)
        problems += r.problems + forbidden(at, "\n".join(r.texts), patterns)

        written = {k: v for k, v in s.items() if k not in ("values_hash", "objective_hash")}
        values_hash = digest(json.dumps([written, sorted(r.cited)], sort_keys=True, default=str))
        objective_hash = digest(measure) if measure else None
        marks = []
        if s.get("values_hash") != values_hash:
            marks.append("its text or values changed" if "values_hash" in s else "not confirmed yet")
        if objective_hash and s.get("objective_hash") != objective_hash and "values_hash" in s:
            marks.append("its Objective line changed")
        cited = tuple(e for e in r.names if e in values)
        code = (RelPath(values[e].code.partition("#")[0]) for e in cited if values[e].code)
        try:
            date = commit_date(root, list(dict.fromkeys([*(f for e in cited for f in values[e].files), *code])))
        except OverviewError as e:
            date = ""
            problems += [f"{at}: {why}" for why in e.problems]
        sections.append(Section(sid, kind, place, heading, note, body, cited, tuple(r.pictures), date,
                                values_hash, objective_hash, tuple(marks)))

    problems += [f"section -: entry {e}: {why}" for e, why in failed.items() if e not in used]
    if aims != 1:
        problems.append(f"sections: need exactly one with kind = \"aim\", found {aims}")
    for m in found:
        if m not in explained and m not in not_shown:
            problems.append(f"measure {m!r}: neither explained by a section nor listed in not_shown")
        if m in explained and m in not_shown:
            problems.append(f"measure {m!r}: explained by a section and also listed in not_shown")

    coverage = tuple(f"{m}: " + (", ".join(explained[m]) if m in explained else
                                 "not shown yet" if m in not_shown else "NO BLOCK") for m in found)
    typed = tuple(v for v in values.values() if v.form in ("cite", "date"))
    model = Model(heads["title"], heads["lead"], tuple(sections), values, coverage, typed,
                  references(root, values, facts))
    if not problems:
        page = html.unescape(PAYLOAD.sub('src=""', render_html(model)))
        for name, text in ((PAGE, page), (SOURCES, MADE_LINK.sub("]", render_sources(model)))):
            problems += forbidden(name, text, patterns)
    if problems:
        raise OverviewError(*problems, coverage=coverage, typed=typed)
    return model


# --- rendering ---------------------------------------------------------------------------------

# The approved page shell.
CSS = """
:root{color-scheme:light}*{box-sizing:border-box}body{margin:0;background:#f4f4f2;color:#1b1b1b;font:14px/1.4 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;overflow-wrap:break-word}
main{max-width:1100px;margin:0 auto;padding:8px}header{padding:2px 2px 8px}h1{font-size:20px;line-height:1.2;margin:0 0 4px}
section,main>.wide>details{background:#fff;border-radius:10px;padding:10px;margin:0 0 7px;min-width:0}
h2{font-size:16.5px;line-height:1.25;margin:0;text-wrap:balance}h3{font-size:14px;margin:9px 0 0;border-top:2px solid #1b1b1b;padding-top:5px}
h4{font-size:13px;margin:9px 0 3px}p{margin:5px 0;text-wrap:pretty}.d{font-size:11.5px;color:#666;margin:0 0 5px}.s{font-size:12.5px;color:#444;line-height:1.35}
.r{display:grid;grid-template-columns:96px 1fr 62px;gap:6px;align-items:center;font-size:12.5px;margin:2px 0}
.g{display:grid;grid-template-columns:76px 1fr 1fr;column-gap:14px;align-items:center;font-size:12px;line-height:17px}
.g.hd{margin-top:8px;font-weight:700;line-height:1.25}.c{display:grid;grid-template-columns:1fr 44px;gap:4px;align-items:center}
.t{display:block;height:10px}.t i{display:block;height:100%;min-width:2px;border-radius:0 3px 3px 0}.v{text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums}
.sub{font-size:12px;color:#444;margin:4px 0 1px}
img{max-width:100%;display:block;margin:0 auto}.pair{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin:4px 0;text-align:center;font-size:12.5px}
.pair img{width:100%;max-width:146px}
summary{cursor:pointer;color:#0b5c8c;padding:6px 0 2px;font-size:13px}
.wide>details>summary{font-size:14px;font-weight:600;padding:0}.wide>details[open]>summary{margin-bottom:6px}
table{border-collapse:collapse;width:100%;font-size:12px;margin-top:8px}th,td{text-align:right;padding:3px 4px;border-bottom:1px solid #e3e3e3}th:first-child,td:first-child{text-align:left}
.flow{list-style:none;padding:0;margin:6px 0}.flow li{border-radius:8px;padding:6px 9px;position:relative;margin-bottom:14px}
.flow li:not(:last-child):after{content:"\\2193";position:absolute;left:50%;bottom:-16px;font-size:13px;line-height:16px;color:#555}
.in{background:#eef3f7}.st{background:#f6f1e8}.out{background:#eaf4ec;margin-bottom:0!important}
.in{display:flex;gap:8px;align-items:center}.th{display:flex;gap:4px;text-align:center;font-size:12px;flex:none}.th img{width:70px}
.out{display:flex;gap:10px;align-items:center}.out img{width:70px;margin:0;flex:none}
.gap{background:#fff4d6;border-radius:10px;padding:8px 10px;margin:0 0 8px}.gap p{margin:0}
ul.n{padding-left:18px;margin:6px 0}ul.n li{margin:4px 0}
.rail{border-left:4px solid #666;padding:2px 0 2px 9px;margin:9px 0}
.check{display:inline-block;background:#fff4d6;border:1px solid #c99700;border-radius:6px;font-size:11px;font-weight:400;color:#5c4300;padding:0 6px;margin:2px 0}
@media(min-width:900px){.grid{display:grid;grid-template-columns:1fr 1fr;gap:10px;align-items:start}main{padding:16px}}
"""


def esc(text: str, markup: bool = False) -> str:
    """Escaped text, with **bold** and *italic* if `markup`; a cited value gets its citation as a title."""
    spans: list[str] = []

    def keep(m: re.Match) -> str:
        spans.append(f'<span title="{html.escape(m.group(2))}">{html.escape(m.group(1))}</span>')
        return f"\x02{len(spans) - 1}\x03"

    out = html.escape(CITED.sub(keep, text))
    if markup:
        out = re.sub(r"\*\*(\S(?:.*?\S)?)\*\*", r"<b>\1</b>", out, flags=re.S)
        out = re.sub(r"(?<!\*)\*(\S(?:[^*]*?\S)?)\*(?!\*)", r"<i>\1</i>", out)
    return re.sub("\x02(\\d+)\x03", lambda m: spans[int(m.group(1))], out)


def rich(text: str) -> str:
    return esc(text, markup=True)


def img(i: Image, extra: str = "") -> str:
    return f'<img src="{i.uri}" alt="{html.escape(i.alt)}"{extra}>'


def paragraph(text: str, style: Style) -> str:
    """One paragraph; lines that all start "- " are a list."""
    lines = [l.strip() for l in text.split("\n")]
    if all(l.startswith("- ") for l in lines):
        return '<ul class="n">' + "".join(f"<li>{rich(l[2:])}</li>" for l in lines) + "</ul>"
    if style == "heading":
        return f"<h3>{rich(text)}</h3>"
    if style == "rail":
        return '<div class="rail">' + "<br>".join(rich(l) for l in lines) + "</div>"
    if style == "sub":
        return f'<div class="sub">{rich(text)}</div>'
    return f'<p class="s">{rich(text)}</p>' if style == "small" else f"<p>{rich(text)}</p>"


def render_bars(b: Bars) -> str:
    track = lambda bar, colour: f'<span class="t"><i style="width:{bar.percent:.1f}%;background:{colour}"></i></span>'
    value = lambda bar: f'<span class="v">{esc(bar.shown)}</span>'
    if not b.grouped:
        rows = "".join(f'<div class="r"><span class="l">{rich(r.label)}</span> {track(r.bars[0], r.colour)} '
                       f"{value(r.bars[0])}</div>" for r in b.rows)
        title = f"<h4>{rich(b.titles[0])}</h4>" if b.titles[0] else ""
        return f'<div class="m">{title}{rows}</div>'
    columns = "" if len(b.titles) == 2 else f' style="grid-template-columns:76px repeat({len(b.titles)},1fr)"'
    out = ""
    if b.head:
        out += f'<div class="g hd"{columns}><span></span>' + "".join(f"<span>{rich(t)}</span>" for t in b.titles) + "</div>"
    if b.rows:
        out += f'<div class="g"{columns}>' + "".join(
            f"<span>{rich(r.label)}</span> " + " ".join(
                f'<span class="c">{track(bar, r.colour)} {value(bar)}</span>' for bar in r.bars)
            for r in b.rows) + "</div>"
    return out


def render_blocks(blocks: tuple[Block, ...]) -> str:
    out, pair = [], []

    def close_pair() -> None:
        if pair:
            out.append('<div class="pair">' + "".join(pair) + "</div>")
            pair.clear()

    for b in blocks:
        if isinstance(b, Picture) and b.half:
            pair.append(f"<div><b>{rich(b.caption)}</b>{img(b.image)}</div>")
            continue
        close_pair()
        match b:
            case Text():
                out += [paragraph(p, b.style) for p in b.paragraphs]
            case Bars():
                out.append(render_bars(b))
            case Table():
                out.append("<table><tr>" + " ".join(f"<th>{rich(h)}</th>" for h in b.head) + "</tr>" + "".join(
                    "<tr>" + " ".join(f"<td>{rich(c)}</td>" for c in r) + "</tr>" for r in b.rows) + "</table>")
            case Picture():
                size = f' style="width:100%;max-width:{b.width}px"' if b.width else ""
                out.append(f'{img(b.image, size)}<p class="s">{rich(b.caption)}</p>')
            case Fold():
                out.append(f"<details><summary>{rich(b.summary)}</summary>{render_blocks(b.body)}</details>")
            case Flow():
                items = []
                for n, step in enumerate(b.steps):
                    cls = "in" if n == 0 else "out" if n == len(b.steps) - 1 else "st"
                    thumbs = "".join(f"<div>{img(i)}{rich(i.label)}</div>" for i in step.images)
                    thumbs = f'<div class="th">{thumbs}</div>' if thumbs else ""
                    said = step.text
                    if cls == "st":                  # numbered here: a typed number is refused
                        bold = "**" if said.startswith("**") else ""
                        said = f"{bold}{n}. {said[len(bold):]}"
                    text = f"<div>{rich(said)}</div>" if thumbs or cls != "st" else rich(said)
                    items.append(f'<li class="{cls}">{text}{thumbs}</li>')
                out.append('<ol class="flow">' + "".join(items) + "</ol>")
    close_pair()
    return "\n".join(out)


def render_section(s: Section, number: int | None) -> str:
    """One section as a card, a fold or the callout, with its date line and marker."""
    mark = f'<span class="check">check the wording: {html.escape(", ".join(s.marks))}</span>' if s.marks else ""
    dated = f"results saved {s.date}" if s.date else ""
    line = "; ".join(x for x in (rich(s.note), html.escape(dated)) if x)
    line = f'<p class="d">{line[0].upper() + line[1:]}</p>' if line else ""
    body = render_blocks(s.body)
    if s.place == "gap":
        return f'<div class="gap">{mark}{line}{body}</div>'
    if s.place == "fold":
        return f"<details><summary>{esc(s.title)} {mark}</summary>{line}{body}</details>"
    return f"<section><h2>{number}. {esc(s.title)}</h2>{mark}{line}\n{body}</section>"


def render_html(model: Model) -> str:
    """The approved page: headline, open sections in one or two columns, then the callout and folds."""
    columns = {p: [s for s in model.sections if s.place == p] for p in ("left", "right", "gap", "fold")}
    number = 0
    cards = {}
    for place in ("left", "right"):
        cards[place] = []
        for s in columns[place]:
            number += 1
            cards[place].append(render_section(s, number))
    left, right = ("\n".join(cards[p]) for p in ("left", "right"))
    top = f'<div class="grid"><div>\n{left}\n</div><div>\n{right}\n</div></div>' if right else left
    wide = "\n".join(render_section(s, None) for p in ("gap", "fold") for s in columns[p])
    title = html.escape(model.title)
    lead = f"<div>{rich(model.lead)}</div>" if model.lead else ""
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" '
            f'content="width=device-width,initial-scale=1">\n<title>{title}</title><style>{CSS}</style></head><body><main>\n'
            f"<header><h1>{title}</h1>{lead}</header>\n{top}\n"
            + (f'<div class="wide">\n{wide}\n</div>' if wide else "") + "</main></body></html>\n")


def references(root: Path, values: dict[EntryName, Value], facts: dict) -> dict[str, str]:
    """Markdown for each value's code and result files: linked as studykit.sources links them in a paper
    repository, else the path and the commit that last changed it."""
    refs = list(dict.fromkeys(r for v in values.values() for r in (v.code, *v.files) if r))
    commits = {p: git(root, "log", "-1", "--format=%h", "--", p).stdout.strip() for p in (r.partition("#")[0] for r in refs)}
    if facts:
        sources = sys.modules["studykit.sources"]
        return {r: sources.link(r, commits) for r in refs}
    return {r: f"`{r}`" + (f" @ `{commits[r]}`" if commits[r] else " (uncommitted)") for r in refs}


def one_line(text: str) -> str:
    return " ".join(text.split())


def typed_lines(typed: tuple[Value, ...]) -> list[str]:
    """What `check` and `build` print about the values typed by hand."""
    return [f"typed by hand: {len(typed)}"] + [f"  {v.name} = {one_line(v.text)} ({one_line(v.origin)})" for v in typed]


def render_sources(model: Model) -> str:
    """Where each value comes from, kept out of the page."""
    cell = lambda text: one_line(text).replace("|", "\\|")
    out = [f"# Sources of the overview: {model.title}", "", f"## Typed by hand: {len(model.typed)}", "",
           "| name | value | cite |", "|---|---|---|"]
    out += [f"| {v.name} | {cell(v.text)} | {cell(v.origin)} |" for v in model.typed] + [""]
    for s in model.sections:
        out += [f"## {s.id}: {bare(s.title)}", ""]
        for name in s.cited:
            v = model.values[name]
            parts = [f"`{name}` = {v.text}", v.origin]
            if v.code:
                parts.append("computed by " + model.refs[v.code])
            if v.files:
                parts.append("from " + ", ".join(model.refs[f] for f in v.files))
            out.append("- " + "; ".join(parts))
        out += [f"- {p}" for p in s.pictures]
        out.append("")
    out += ["## Measures of the Objective", ""] + [f"- {line}" for line in model.coverage]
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
    ap.add_argument("--claude", default="CLAUDE.md")
    ap.add_argument("--forbid", nargs="+", action="extend", default=[], metavar="REGEX")
    a = ap.parse_args(argv)
    if (a.command == "confirm") != (a.section is not None):
        ap.error("confirm takes one SECTION; check and build take none")
    root = config.root().resolve()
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
        if a.command != "confirm":
            for line in e.coverage:
                print(f"measure: {line}")
            if e.typed is not None:
                print(*typed_lines(e.typed), sep="\n")
        print(e, file=sys.stderr)
        return 1
    for line in model.coverage:
        print(f"measure: {line}")
    if a.command != "confirm":
        print(*typed_lines(model.typed), sep="\n")
    for s in model.sections:
        if s.marks:
            print(f"check the wording: section {s.id}: {', '.join(s.marks)}")
    return 0
