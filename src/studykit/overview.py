r"""A project's one-page overview, built so that no number is typed and changed numbers flag their wording.

    python -m studykit overview check|build [--claude FILE] [--forbid REGEX ...] [--draw]
    python -m studykit overview confirm SECTION [the same options]
    python -m studykit overview example        print a starter plan/overview.toml
    python -m studykit overview value          slots on stdin, traced values on stdout (--help says the fields)

`check` lists every refusal (exit 1) or every block whose wording to check (exit 0). Both `check` and
`build` print each measure of the Objective, as `measure "NAME" is shown in section "ID"`, or with "not shown
yet" or "NO BLOCK"; plan/overview.sources.md holds the same list. Both also print "typed by hand: N" and each
`cite` and `date` entry (name, value, cite), the values no file, fact or Objective backs; sources.md opens with
them, then the values quoted "from the Objective". Under each section it names each value's kind: paper fact,
result-file row, from the Objective, cited (typed by hand) or date. `build` also writes plan/overview.html and plan/overview.sources.md. `confirm SECTION` records that the project's owner has checked that section's wording, storing its current hashes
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

    [values]                           # one entry per number, one of six forms
    a = { fact = "name" }              # studykit.sources.facts(paper)
    b = { file = "results/x.csv", where = { case = "dev" }, column = "edge", format = ".2f" }
    c = { file = "results/x.json", rows = "data.rows", tag = "dev", column = "pet.sobp", format = ".1f" }
    d = { cite = "Author et al. 2022", value = "1.7" }      # a literature value, typed
    e = { date = "2026-12-26" }        # shown as "26 Dec 2026"; style = "day-month" ("26 Dec")
    g = { range = ["d1", "d2"] }       # two date entries, earlier first: "22 to 26 Dec 2026"
    f = { objective = "7.3 %" }        # quoted from the Objective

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
    type = "bars"                      # title, unit, format, top, target; items = [{ label, value, colour }]
    type = "bars"                      # grouped: measures = [{ title, unit, format, top, target }], head = true,
                                       #   items = [{ label, values = [..], colour }]
    type = "table"                     # head = [..], rows = [[..], ..]
    type = "picture"                   # file, caption, alt; half = true, width = 460, produced_by = "x.py"
    type = "fold"                      # summary; body = the nested elements ([[section.body.body]])
    type = "compare"                   # series = [ours, theirs], items = [{ label, value, against, target?,
                                       #   unit? }], title?, colours = [two keys]?, better = "lower"|"higher". Or
                                       #   series = [ours], each item with a target and no `against`. Each
                                       #   row is one quantity, on its own scale; its values share one unit (set
                                       #   unit where some carry none; a "%" format counts the cell times 100).
                                       #   axis = "log": dots on decade ticks, values above zero
    type = "grid"                      # a map: file, scale = "sequential"|"diverging" (centred on zero), alt;
                                       #   a JSON 2-D array (at key = "a.b"), or row, column, value columns of a
                                       #   row file (rows = the JSON list's key); title, unit, xlabel, ylabel,
                                       #   format, cells = true (prints up to 100 values); at most 4,096 cells. A row
                                       #   file's numeric keys are sorted, text keys keep file order; each axis
                                       #   prints its first and last key
    type = "flow"                      # steps = [{ text, images = [{ file, alt, label, produced_by }] }]; the
                                       #   first is the input, the last the output, the tool numbers the others.
                                       #   row = true: the model at a glance, 3 to 6 boxes side by side (a column
                                       #   on a phone), at most 8 words (its picture's label among them) and one
                                       #   picture each

A bars `target` names one entry, which may carry its unit (the chart's unit): a tick on each bar and "target X"
under them. In a measure section, a compare row or a bar chart without a target says "no target set". A map's
alt text is also its visible caption, unless the section already shows that text. Under "results saved DATE" a
section names its source files, and the page ends by naming plan/overview.sources.md.

In any text, `**bold**`, `*italic*`, and lines all starting "- " make a list. `value` and `values` name
[values] entries; a bar's length is its number over `top` (an entry name or a list of names, their maximum
taken; without it the largest item). `format` prints a bar's number; without it the entry's text is used.
A picture is a whole PNG, a whole AVIF (still or animated), or an SVG holding only drawing elements, "#..." links and
embedded PNG, JPEG or AVIF images (no script, event attribute, foreignObject or remote url()), of at most 2,000,000
bytes, inside the project, tracked by git, or made by the tracked script `produced_by`
(.py, .sh, .R, .jl, .ipynb or executable). Empty texts, tables, flows and folds are refused.
A section's values_hash covers its table in overview.toml (the two hashes aside), each value it shows, as
shown, and the bytes of its pictures.

The page follows the viewer's light or dark theme. A picture NAME.EXT with a sibling NAME.dark.EXT (same folder and
extension) shows that sibling in a dark theme; the sibling passes the same checks. Any other picture is shown
unchanged on a light panel. A drawing script gives a dark variant by also writing OUT's sibling NAME.dark.EXT.

A term is a name of one of these forms: 1D to 4D, optionally with -LETTERS (4D-CT); a capital letter, letters,
an optional hyphen and one to four digits (C-12, Geant4, F-18); or a formula of capitalised symbols with
counts and at least one digit (H2O, CO2). The forms cannot tell a name from "Error-21", so `check` and `build`
print every accepted term and sources.md lists them under "Typed by hand".

A value entry's file is a CSV or TSV (by suffix) with a header, or a JSON list of objects (at the dotted key
`rows`, else at the top). `where` gives the selecting column values, `tag = "x"` means `where = {tag = "x"}`,
and exactly one row must match. In JSON, `where` keys and `column` may be dotted paths into an object.
`format` is a Python format spec; a JSON float needs one, and a text cell with one must hold a number. No
entry may resolve to nothing, "none", "nan" or "inf". A `cite` value is one number with an optional unit word
or "%": ASCII digits, "." as the decimal mark, "," only between groups of three, no month names; on the page it
carries its citation as a title attribute. A date placeholder may not touch a digit or another placeholder,
nor be joined to one through a single "." or "," without a space ("{d}." and "{d}, then" are fine). An `objective`
value is such a number, with its leading bound sign (< > ~ and the like) if it has one, and must stand in the
`## Objective` section as a whole quantity: not beside "/", ":", a dash, "×", "<", ">" or a further number, and
with its unit ("%", mm, Gy, ...) where one stands there. A section quoting an uncommitted Objective says so. The
--claude file must be inside the project. A cell that is not a number
("n/a", "-") is shown only where its entry says `text = true`. A repository whose facts() is non-empty takes no
`cite`. Bars set no `format` on a fact, a cited or a quoted value: each is shown as given. No value may hold a control
character. A fact may be LaTeX with `$`, `\times`, `\,` or
a power of ten (`10^{-5}`, `3 \times 10^{-5}`), shown with a superscript; a bar measures its value.

A result file or picture must be tracked by git, and so must the file a symlink leads to; nothing outside the
project is read. Where a folder of the project is a repository of its own (plan/, say), each file is looked up and
dated in the nearest repository above it. A section's date is the latest commit date of its result files and of its facts' code, with
"uncommitted changes" where one of them is changed. A fact that reads a git-ignored file is labelled that way,
not refused.

A page shows at most 550 visible words of the writer's (kit.toml `[overview] word_cap` may only lower that): the
words outside folds plus each fold's summary, a word being `\w[\w.,'-]*`, split where "," or "_" joins letters
and where hyphens join three or more parts; the <text> of a shown SVG picture included; not style, script, title or
alt text (a map's alt is counted: it shows as its caption), nor what the tool adds by itself (the "results saved
DATE" line with any "(uncommitted changes)", the source file lines, "target", "no target set" and the wording
badges). `check` and `build` print the total and each section's count.

A picture may instead say `draw = "scripts/fig.py"` and `data = ["results/a.json"]`, with `format = "png"` (the
default), "svg" or "avif": `build` and `confirm` run that tracked script, with the running Python and without a shell, as
`python SCRIPT OUT` in the project folder, OUT being a file in a temporary folder that is removed afterwards. A
non-zero exit, no output or more than 120 s fails the build. So does a script that changes a file `git status` lists (named in the\nrefusal and not restored) or leaves anything but a plain file at OUT. Every process it started is killed.
Pictures that also give `name = "tiles"` (letters, digits, "-", "_", not first a "-" or "_") and share a `draw`
script are drawn by one call, `python SCRIPT --pictures NAME=OUT [NAME=OUT ...]`: every OUT must be there
afterwards, the 120 s are for the call, and an uncommitted change in any of their data files marks every section
the call draws. plan/overview.toml listed in `data` counts in neither the date nor that mark (its relevant parts
are hashed). `check` only validates the paths unless given
--draw, and says which sections it therefore cannot compare. The script must draw the same bytes from the same
data (in matplotlib, SVG needs metadata={"Date": None} and a fixed svg.hashsalt). Script and data files count in
the section's date and "(uncommitted changes)". Numbers drawn inside any picture are NOT checked.

Every section that shows must hold a visual outside folds: a picture, bars with a row, or a flow that has a picture
or is in a row, a compare or a grid. Exempt: the "aim" section, and the `place = "gap"` notes while those without a visual hold under 40 words
together.

The measures are the `Measures:` line of `## Objective`, split on ";". Titles and texts may hold no numeric
character (str.isnumeric: digits, superscripts, fractions) outside a {placeholder} or a listed term; this
covers titles, lead, notes, text, labels, units, heads, cells, summaries, captions and alt texts. The page
title and lead take no placeholder. Built text (picture data aside, but the text of an SVG included) holding an
absolute path, or matching a --forbid pattern or one of kit.toml's `[overview] forbid`, is refused. An absolute
path is: "/name" at the start of a word (so not the "/" of a ratio "a/b" or inside a URL), a drive "X:\\" or
"X:/", a UNC "\\\\host\\share", "~/" or "~user/", "file:/", and a path glued to a flag ("-I/name"). A unit after
a slash ("counts /s", "(/Gy)") is no path: up to three letters and an optional ² or ³, no further slash, and not
a top-level directory name (tmp, usr, var, ...). "/home/", "/mnt/" and "/Users/" are refused after any
character, outside a URL with a scheme.

Known gaps
- A hyphenated pair of words counts as one, so pairs can at most halve the count; "." and "'" join words too.
- Number words, and the digits of scripts that str.isnumeric misses, are not refused.
- A short token after a slash, such as "/sw", reads as a unit, so it is not refused as an absolute path.
- "$HOME/x" and a drive-relative "c:data" are not refused as paths.
- An `objective` quote "12" can be taken from "C 12", where the number is part of a name.
- A bound written in words ("under", "at most") does not stop a quote of the bare number.
- A cited value's source is a `title` attribute, which does not show on a phone.
- Numbers drawn inside a picture are not checked.
- A drawing script that reads an undeclared, untracked file is not seen; nor is a change it makes to a
  git-ignored file or outside the repository, or a process that leaves its process group.
- A row of three one-word boxes can be a section's only visual.
- A change to a file marked `git update-index --assume-unchanged` is not flagged; nor is one to a module that the
  facts code or a drawing script imports.
"""
import argparse
import base64
import contextlib
import csv
import dataclasses
import datetime
import hashlib
import html
import importlib
import json
import math
import os
import re
import signal
import subprocess
import sys
import tempfile
import tomllib
import urllib.parse
import xml.etree.ElementTree as ET
import zlib
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, NewType

from studykit import config

SectionId = NewType("SectionId", str)
EntryName = NewType("EntryName", str)
NO_ARITHMETIC = "the tool does no arithmetic: save a derived number to a tracked results file"
Hash = NewType("Hash", str)          # first 16 hex digits of a SHA-256
RelPath = NewType("RelPath", str)    # relative to the project root
Colour = NewType("Colour", str)      # a validated CSS colour
DataUri = NewType("DataUri", str)    # an embedded picture
Percent = NewType("Percent", float)  # a bar's length over its scale
Words = NewType("Words", int)        # words that show before any tap
Kind = Literal["aim", "measure", "free"]
Form = Literal["fact", "file", "cite", "date", "objective"]      # a range of dates is a "date"
Place = Literal["left", "right", "fold", "gap"]
Style = Literal["", "small", "sub", "heading", "rail"]
Better = Literal["", "lower", "higher"]
Scale = Literal["sequential", "diverging"]

WORD_CAP = Words(550)                # visible words of a page; kit.toml may only lower it
WORD = re.compile(r"\w[\w.,'-]*")      # a token; count_words splits those that join words
LETTER = r"[^\W\d_]"
JOINER = re.compile(rf"(?<={LETTER})-*[,_][,_-]*(?={LETTER})")      # "," or "_" between letters parts two words
HYPHEN = re.compile(rf"(?<={LETTER})-+(?={LETTER})")               # a hyphen does in a chain of three parts or more
ROW_BOXES, BOX_WORDS = (3, 6), 8     # a flow in a row
PICTURE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*")     # of a drawn picture that shares its script's call
PICTURE_BYTES = 2_000_000            # the largest picture a page takes
SERIES = (Colour("#0072b2"), Colour("#999999"))      # ours and theirs, where compare names no colours
GAP_WORDS = 40                       # gap notes holding fewer words together need no visual
DRAW_TIMEOUT = 120                   # seconds a drawing script may take
MAP_CELLS, PRINTED_CELLS = 4096, 100  # the most a grid holds, and the most it holds with printed values
PLAN = "plan/overview.toml"
PAGE = "plan/overview.html"
SOURCES = "plan/overview.sources.md"
START = r"(?<![^\s\"'`(\[{=,;:|>])"                          # at the start of a word
DIRS = "bin|dev|etc|lib|mnt|opt|run|srv|sys|tmp|usr|var"        # three-letter directories: never read as units
UNIT = rf"(?!(?:{DIRS})(?!\w))[A-Za-z\u00b5]{{1,3}}[\u00b2\u00b3]?(?![\w/~-]|\.\w)"
ABSOLUTE = (
    rf"{START}/(?!/)(?!{UNIT})[A-Za-z_.~][\w.~-]*",               # POSIX: "/name" starting a word, not a unit
    rf"{START}--?[A-Za-z][A-Za-z-]*/(?!{UNIT})[A-Za-z_.~][\w.~-]*",    # a path glued to a flag
    r"(?<![A-Za-z])[A-Za-z]:(?:\\|/(?!/))",                     # a Windows drive
    r"(?<![\\\w])\\\\[\w.-]+\\[\w$.-]+",                          # UNC
    r"(?<![\w.])~(?:[A-Za-z_][\w-]*)?/",                         # a home directory
    r"\bfile:/",
)
PLACEHOLDER = re.compile(r"\{([^{}]*)\}")
NUMBER = re.compile(r"\s*[+-]?(\d+(\.\d*)?|\.\d+)([eE][+-]?\d+)?\s*")
NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_-]*")
FORMAT = re.compile(r"[+\- ]?[,_]?(\.\d+)?[dfFeEgG%]?")     # no fill, width or zeros: they would type digits
COLOUR = re.compile(r"#[0-9a-fA-F]{3}([0-9a-fA-F]{3})?|[a-z]+")
TERM = re.compile(r"[1-4]D(?:-[A-Z]+)?|[A-Z][A-Za-z]*-?\d{1,4}|(?:[A-Z][a-z]?\d{0,3})+")
ONE_NUMBER = re.compile(r"[+\-\u2212]?(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.[0-9]+)?(?:[eE][+\-]?[0-9]+)?"
                        r"(?:[ \u00a0\u2009]?(?P<unit>%|(?:\u00b0|[^\W\d_]){1,12}(?:/[^\W\d_]{1,12})?[\u00b2\u00b3]?))?")
NOT_UNITS = ("to", "of", "and", "or", "from", "by", "at", "on", "vs", "per")
BOUND = "<>\u2264\u2265~\u2248\u00b1"                              # a sign that bounds a quoted number
GAP = "[ \t\u00a0\u2009]*"                                         # spaces within a line
UNIT_WORDS = ("%|\u2030|\u00b0C|\u00b0|mm[\u00b2\u00b3]?|cm[\u00b2\u00b3]?|\u00b5m|um|nm|km|m|\u00b5s|ms|ns|s|min|h|days?|d|years?|yr|"
              "hours?|minutes?|seconds?|percent|million|billion|thousand|mGy|cGy|Gy|keV|MeV|GeV|TeV|eV|kBq|MBq|GBq|Bq|"
              "mSv|Sv|kg|mg|g|kHz|MHz|GHz|Hz|kV|T|V|K|J|kW|MW|W|kB|MB|GB|TB|B|mL|L|px")
HOME = re.compile(r"/(?:home|mnt|Users)/")
URL = re.compile(r"\b(?!file:)[A-Za-z][A-Za-z0-9+.-]*://(?=[^/\s])[^\s\"'<>()\[\]\u2018\u2019\u201c\u201d]*")
DATE_START, DATE_END = "\x07", "\x0e"                                # around a date while its neighbours are checked
VALUE_START, VALUE_END = "\x0f", "\x10"                              # around any other value, meanwhile
MARKS = DATE_START + DATE_END + VALUE_START + VALUE_END
# a date against a digit or another placeholder, directly or through one "." or ","
JOINED = re.compile(rf"{DATE_END}[.,]?[0-9{DATE_START}{VALUE_START}]|[0-9{DATE_END}{VALUE_END}][.,]?{DATE_START}")
UNCOMMITTED = "(uncommitted changes)"
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
SCRIPTS = (".py", ".sh", ".R", ".jl", ".ipynb")
CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
SUP, END_SUP = "\x05", "\x06"                                      # around a superscript in a filled text
POWER = re.compile("(?:(?P<mantissa>[+\\-\u2212]?\\d+(?:\\.\\d+)?)\\s*\u00d7\\s*)?10\\^(?:\\{(?P<exp>[+\\-\u2212]?\\d+)\\}|(?P<digit>\\d))")
CITED = re.compile("\x02([^\x04]*)\x04([^\x03]*)\x03")          # a cited value in a filled text, with its citation
SVG_DATA = re.compile(r"data:[\w/+.-]+;base64,[A-Za-z0-9+/=\s]*")
MADE_LINK = re.compile(r"\]\(/blob/[^)]*\)")                      # a fact's link where the repository has no remote
PAYLOAD = re.compile(r'src(?:set)?="data:image/(?:png|avif|svg\+xml);base64,[A-Za-z0-9+/=]*"')


class OverviewError(Exception):
    """What refuses a build: one line per problem, each naming the section, the entry and the cause."""

    def __init__(self, *problems: str, coverage: tuple["Coverage", ...] = (), typed: tuple["Value", ...] | None = None,
                 terms: tuple[str, ...] = (), words: tuple[tuple[str, int], ...] = (), cap: Words = WORD_CAP):
        super().__init__("\n".join(problems))
        self.problems = problems
        self.coverage = coverage         # the measure list, where the Objective could be read
        self.typed = typed               # the cite entries, where [values] could be read
        self.terms = terms               # the accepted terms
        self.words, self.cap = words, cap    # visible words by part, where the page could be rendered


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
    day: datetime.date | None = None # a single date entry's day, for a range to take


@dataclass(frozen=True)
class Image:
    """An embedded picture."""
    uri: DataUri
    alt: str
    label: str
    words: int = 0                   # in the <text> elements of an SVG
    dark: DataUri | None = None      # shown instead in a dark theme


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
    targets: tuple[Bar | None, ...]   # one per measure; None where it has none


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
    row: bool = False                # short boxes side by side (a column on a phone)


@dataclass(frozen=True)
class CompareRow:
    label: str
    unit: str                        # said once for the row; "" where the values have none
    ours: Bar
    other: Bar | None                 # None where the compare has one series
    target: Bar | None
    decades: tuple[int, int] | None = None     # a log axis from 10^first to 10^last; None where bars are drawn


@dataclass(frozen=True)
class Compare:
    """Our value beside another's, row by row, each row on its own scale."""
    title: str
    series: tuple[str, ...]           # ours, and what it is compared with where there is one
    colours: tuple[Colour, Colour]
    better: Better
    rows: tuple[CompareRow, ...]


@dataclass(frozen=True)
class Cell:
    at: float                        # its place on the colour scale, 0 to 1
    text: str                        # "" unless the cells are printed


@dataclass(frozen=True)
class Grid:
    """A map of rows by columns of values on one colour scale."""
    title: str
    unit: str
    alt: str
    xlabel: str
    ylabel: str
    scale: Scale
    low: str                         # the values at the two ends of the colour scale
    high: str
    cells: tuple[tuple[Cell, ...], ...]
    across: tuple[str, ...] = ()     # the first and last column key and row key; () for a plain 2-D array
    down: tuple[str, ...] = ()


Block = Text | Bars | Table | Picture | Fold | Flow | Compare | Grid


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
    objective_uncommitted: bool      # it quotes an Objective that has uncommitted changes
    sources: tuple[str, ...]         # the names of the files its values and pictures come from


@dataclass(frozen=True)
class Coverage:
    """A measure of the Objective and the sections that claim it."""
    measure: str
    sections: tuple[SectionId, ...]
    listed: bool                     # named in not_shown

    def source_line(self) -> str:
        """As plan/overview.sources.md lists it."""
        said = ", ".join(self.sections) or ("not shown yet" if self.listed else "NO BLOCK")
        return f"{self.measure}: {said}"

    def printed_line(self) -> str:
        """As `check` and `build` print it: a section id must not read as a failure."""
        if not self.sections:
            return f"measure: {self.source_line()}"
        word = "section" if len(self.sections) == 1 else "sections"
        return f'measure "{self.measure}" is shown in {word} ' + ", ".join(f'"{s}"' for s in self.sections)


@dataclass(frozen=True)
class Model:
    """Everything a renderer needs; the layout can change without touching the checks."""
    title: str
    lead: str
    sections: tuple[Section, ...]
    values: dict[EntryName, Value]
    coverage: tuple[Coverage, ...]
    typed: tuple[Value, ...]         # the cite and date entries
    quoted: tuple[Value, ...]        # the objective entries
    terms: tuple[str, ...]           # the accepted terms
    refs: dict[str, str]             # each fact's code and result file (path[#Lnn]) as markdown
    words: tuple[tuple[str, int], ...] = ()     # visible words of the headline and of each section
    cap: Words = WORD_CAP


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


def repository(root: Path, rel: str) -> Path:
    """The folder git is run in for the project's file `rel`: the nearest one above it that holds a `.git` (a project
    may keep a folder, such as plan/, as its own repository), else the root, from which git looks further up."""
    for parent in (root / rel).parents:
        if parent == root or (parent / ".git").exists():
            return parent
    raise OverviewError(f"{rel} is not inside the project")


def git_file(root: Path, rel: str, *args: str) -> subprocess.CompletedProcess:
    """`git ARGS -- FILE`, run in the repository that encloses the project's file `rel`."""
    repo = repository(root, rel)
    return git(repo, *args, "--", (root / rel).relative_to(repo).as_posix())


def project_file(root: Path, rel: str, what: str, tracked: bool = True) -> Path:
    """The path of a project file that must exist and, unless said otherwise, be tracked (a link's target too)."""
    names = both(root, rel, what)
    path = root / rel
    if not path.is_file():
        raise OverviewError(f"{what} {rel} is missing")
    if tracked and any(git_file(root, n, "ls-files", "--error-unmatch").returncode for n in names):
        raise OverviewError(f"{what} {rel} is not tracked by git")
    return path


def bare(text: str) -> str:
    """A filled text without its citation markers, a superscript written "^"."""
    return CITED.sub(r"\1", text).replace(SUP, "^").replace(END_SUP, "")


def cite_mark(text: str, value: Value) -> str:
    """`text`, carrying the citation where the value is a cited one."""
    return f"\x02{text}\x04{' '.join(value.origin.split())}\x03" if value.form == "cite" else text


def table(data: object, what: str, required: dict[str, type], optional: dict[str, type]) -> dict:
    """`data` if it is a table with exactly these keys and types; OverviewError naming `what` otherwise."""
    if not isinstance(data, dict):
        raise OverviewError(f"{what}: must be a table")
    allowed = ", ".join([*required, *optional])
    bad = [f"{what}: unknown key {k!r} (allowed here: {allowed})" for k in data if k not in required and k not in optional]
    bad += [f"{what}: no {k!r}" for k in required if k not in data]
    bad += [f"{what}: {k!r} must be a {t.__name__}" for k, t in {**required, **optional}.items()
            if k in data and not isinstance(data[k], t)]
    if bad:
        raise OverviewError(*bad)
    return data


def objective_section(path: Path) -> str:
    """The text under `## Objective`; "" where the file has no such heading."""
    if not path.is_file():
        raise OverviewError(f"Objective: no file {path.name}")
    block = re.search(r"^## Objective[ \t]*$(.*?)(?=^## |\Z)", path.read_text(encoding="utf-8"), re.M | re.S)
    return block.group(1) if block else ""


def measures(path: Path) -> list[str]:
    """The measures of the `Measures:` line under `## Objective`, split on ";"."""
    lines = re.findall(r"^Measures:(.*)$", objective_section(path), re.M)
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
    """A fact's simple LaTeX as text: $...$, \\times, \\, and a whole-value power of ten."""
    if CONTROL.search(latex):
        raise OverviewError(f"{latex!r} holds a control character")
    text = re.sub(r"\$([^$]*)\$", r"\1", latex)
    text = re.sub(r"\\times(?![A-Za-z])", "\u00d7", text).replace("\\,", "\u2009")
    if power := POWER.fullmatch(text.strip()):
        exponent = (power["exp"] or power["digit"]).replace("-", "\u2212")
        mantissa = f"{power['mantissa']} \u00d7 " if power["mantissa"] else ""
        return f"{mantissa}10{SUP}{exponent}{END_SUP}"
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
    table(entry, "entry", {"file": str, "column": str}, {"where": dict, "tag": str, "rows": str, "format": str, "text": bool})
    rel, column = RelPath(entry["file"]), entry["column"]
    path = project_file(root, rel, "result file")
    where = dict(entry.get("where", {}))
    if "tag" in entry:
        if "tag" in where:
            raise OverviewError("give tag or where.tag, not both")
        where["tag"] = entry["tag"]
    if not where:
        raise OverviewError("no row selector: give where = {...} or tag = \"...\"")
    value, said = one_cell(rel, read_rows(path, entry.get("rows")), where, column)
    found = check_value(Value(name, shown(value, entry.get("format")), f"{column} at {said}", (rel,),
                              number=numeric(value)))
    if isinstance(value, str) and found.number is None and not entry.get("text"):
        raise OverviewError(f"the cell holds {value!r}, not a number: set text = true if the word is meant")
    return found


def one_cell(rel: RelPath, rows: list[dict], where: dict, column: str,
             by_json_text: bool = False) -> tuple[object, str]:
    """The cell at `column` of the one row of `rows` (the result file `rel`) that `where` selects, and the selector
    said in words. `by_json_text`: the wanted values are text, and a JSON cell that is no string matches its JSON text."""
    text_file = Path(rel).suffix.lower() != ".json"
    get = (lambda r, k: (r.get(k) is not None, r.get(k))) if text_file else dotted
    for key in (*where, column):
        if not any(get(r, key)[0] for r in rows):
            raise OverviewError(f"no column {key!r} in {rel}")

    def same(row: dict, key: str, want: object) -> bool:
        found, have = get(row, key)
        if text_file:
            return found and have == str(want)
        if by_json_text and isinstance(have, (bool, int, float, type(None))):
            return found and json.dumps(have) == want
        return found and have == want and isinstance(have, bool) == isinstance(want, bool)

    hits = [r for r in rows if all(same(r, k, v) for k, v in where.items())]
    said = ", ".join(f"{k}={v!r}" for k, v in where.items())
    if len(hits) != 1:
        raise OverviewError(f"{said} matches {f'{len(hits)} rows' if hits else 'no row'} of {rel}")
    found, value = get(hits[0], column)
    if not found:
        raise OverviewError(f"no column {column!r} in the row {said} of {rel}")
    return value, said


@dataclass(frozen=True)
class Source:
    """A result file as `value` traces it."""
    file: RelPath                    # the file that holds the numbers (a link's target)
    path: Path
    commit: str                      # HEAD of the repository that holds it
    blob: str                        # its blob id at that commit


def traced(root: Path, rel: str) -> Source:
    """The project's file `rel`, refused unless it, and a link to it, are tracked and hold what HEAD holds."""
    project_file(root, rel, "result file")

    def asked(name: str, *args: str) -> str:
        done = git_file(root, name, *args)
        if done.returncode:
            raise OverviewError(f"git cannot check {name}: {done.stderr.strip()}")
        return done.stdout.strip()

    names = both(root, rel, "result file")
    for name in names:
        if asked(name, "status", "--porcelain"):
            raise OverviewError(f"result file {name} has uncommitted changes")
    real = (root / rel).resolve()
    file = RelPath(real.relative_to(root).as_posix())
    repo = repository(root, file)
    ids = git(repo, "rev-parse", "HEAD", f"HEAD:./{real.relative_to(repo).as_posix()}")
    if ids.returncode:
        raise OverviewError(f"result file {file} has uncommitted changes: HEAD does not hold it")
    commit, blob = ids.stdout.split()
    if asked(file, "hash-object") != blob:        # also where git status was told to look away
        raise OverviewError(f"result file {file} has uncommitted changes")
    return Source(file, real, commit, blob)


def once(cache: dict, key: object, make: Callable[[], object]) -> object:
    """`make()`, run once per key; its refusal is kept and raised again."""
    if key not in cache:
        try:
            cache[key] = (make(), None)
        except Exception as e:
            cache[key] = (None, e)
    got, error = cache[key]
    if error is not None:
        raise error
    return got


def slot_value(root: Path, line: bytes, cache: dict) -> dict:
    """The answer to one slot line of `value`."""
    try:
        slot = json.loads(line.decode("utf-8"))
    except ValueError as e:
        raise OverviewError(f"the line is not a JSON object: {e}") from e
    if not isinstance(slot, dict):
        raise OverviewError("the line is not a JSON object")
    table(slot, "slot", {"file": str, "col": str}, {"slot": str, "where": str, "tag": str, "rows": str, "fmt": str})
    if "where" in slot and "tag" in slot:
        raise OverviewError("give where or tag, not both")
    if "where" in slot:
        key, colon, want = slot["where"].partition(":")
        if not (key and colon):
            raise OverviewError(f"where {slot['where']!r}: written COL:VALUE")
        where = {key: want}
    elif "tag" in slot:
        where = {"tag": slot["tag"]}
    else:
        raise OverviewError("no row selector: give where or tag (rows only names the key of a JSON file's rows)")
    column, spec, rows_key = slot["col"], slot.get("fmt"), slot.get("rows")
    if spec == "":
        raise OverviewError("fmt is empty: leave it out for the cell's own text")
    source = once(cache, slot["file"], lambda: traced(root, slot["file"]))
    rows = once(cache, (source.path, rows_key), lambda: read_rows(source.path, rows_key))
    value, _ = one_cell(source.file, rows, where, column, by_json_text="where" in slot)
    text = check_value(Value(EntryName("slot"), shown(value, spec, "fmt"), "", ())).text
    check_value(Value(EntryName("slot"), str(value), "", ()))
    if source.path.suffix.lower() != ".json":            # a CSV or TSV cell is all text
        value = as_number(value)
    said = [f"{k}={v}" for k, v in where.items()] + ([f"rows={rows_key}"] if rows_key is not None else [])
    return {"value": value, "text": text, "file": source.file, "commit": source.commit, "blob": source.blob,
            "col": column, "row": ", ".join(said)}


def as_number(cell: str) -> int | float | str:
    """A text cell as the number it holds, else the word itself; refused where it is not finite."""
    try:
        number = float(cell)
    except ValueError:
        return cell
    if not math.isfinite(number):
        raise OverviewError(f"the cell holds {cell!r}: no value")
    return int(cell) if re.fullmatch(r"\s*[+-]?\d+\s*", cell) else number


def values(root: Path, lines: list[bytes]) -> int:
    """`value`: one output line per slot line, in order; exit status 1 where any is an error."""
    cache, status = {}, 0
    for line in lines:
        try:
            out = slot_value(root, line, cache)
        except Exception as e:           # every slot gets its line, whatever refused it
            said = str(e) if isinstance(e, OverviewError) else f"{type(e).__name__}: {e}"
            out, status = {"error": " ".join(said.split())}, 1
        print(json.dumps(out, allow_nan=False))
    return status


def numeric(value: object) -> float | None:
    """The finite number a cell, text or power of ten holds, else None."""
    if isinstance(value, str) and SUP in value:
        head, _, exponent = value.partition(SUP)
        mantissa = head.removesuffix("10").rstrip(" \u00d7") or "1"
        value = f"{mantissa}e{exponent.removesuffix(END_SUP)}".replace("\u2212", "-")
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    except OverflowError as e:
        raise OverviewError("it holds an integer too large for a number") from e
    if not math.isfinite(number):
        return None
    return int(number) if isinstance(value, int) else number


def check_format(spec: str, word: str = "format") -> None:
    """Refuse a format spec that could put digits of its own on the page."""
    if not FORMAT.fullmatch(spec):
        raise OverviewError(f"{word} {spec!r}: only a sign, a thousands separator, a precision and a type")


def unsigned_zero(text: str) -> str:
    """`text` without the minus sign of a number that rounds to zero."""
    return re.sub(r"^-(?=0(?:\.0*)?%?$)", "", text)


def key_order(keys: list[str], what: str) -> list[str]:
    """A grid's row or column keys: numbers in ascending order, text as first seen; a mixture is refused."""
    numbers = [bool(NUMBER.fullmatch(k)) for k in keys]
    if not any(numbers):
        return keys
    if not all(numbers):
        raise OverviewError(f"{what} keys must be all numbers or all text: {', '.join(map(repr, keys[:6]))}")
    if len({float(k) for k in keys}) != len(keys):
        raise OverviewError(f"{what} keys name one number twice: {', '.join(map(repr, keys[:6]))}")
    return sorted(keys, key=float)


def count_words(text: str) -> int:
    """The words of a text: "a,b" and "a_b" are two, "far-edge" one and "a-b-c" three; "1,000" and "C-12" one."""
    total = 0
    for token in WORD.findall(text):
        for piece in JOINER.split(token):
            joins = len(HYPHEN.findall(piece))
            total += 1 + (joins if joins > 1 else 0)
    return total


def shown(value: object, spec: str | None, word: Literal["format", "fmt"] = "format") -> str:
    """A cell as page text, formatted with `spec`; a text cell with a spec is read as a number first. `word` is what
    the caller calls a spec, for the refusals."""
    if isinstance(value, bool) or not isinstance(value, (str, int, float)) or value == "":
        raise OverviewError(f"the cell holds {value!r}, not a number or a word (no value)")
    if isinstance(value, str) and CONTROL.search(value):
        raise OverviewError(f"the cell holds {value!r}: a control character")
    if spec is None:
        if isinstance(value, float):
            need = 'a format (for example format = ".2f")' if word == "format" else "fmt (for example .2f)"
            raise OverviewError(f"{value!r} needs {need}")
        return str(value)
    check_format(spec, word)
    number = value
    if isinstance(value, str):
        try:
            number = int(value) if spec.endswith("d") else float(value)
        except ValueError as e:
            raise OverviewError(f"the cell holds {value!r}, not a number (no value {'to format' if word == 'format' else 'for fmt'})") from e
    if isinstance(number, float) and not math.isfinite(number):
        raise OverviewError(f"the cell holds {value!r}: no value")
    try:
        return format(number, spec)
    except OverflowError as e:
        raise OverviewError("it holds an integer too large for a number") from e
    except ValueError as e:
        why = f": {e}" if word == "format" else ""          # Python's own words say "format"
        raise OverviewError(f"{word} {spec!r} does not fit {value!r}{why}") from e


def date_value(name: EntryName, entry: dict) -> Value:
    """A `date` entry as the page shows it."""
    given, style = entry["date"], entry.get("style", "")
    try:
        if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", given):
            raise ValueError("write it YYYY-MM-DD")
        day = datetime.date.fromisoformat(given)
    except ValueError as e:
        raise OverviewError(f"date {given!r} is not a date: {e}") from e
    forms = {"": f"{day.day} {MONTHS[day.month - 1]} {day.year}", "day-month": f"{day.day} {MONTHS[day.month - 1]}"}
    if style not in forms:
        raise OverviewError(f"style {style!r} is not day-month")
    return Value(name, forms[style], f"date {given}", (), form="date", day=day)


def range_value(name: EntryName, names: list, values: dict[EntryName, Value]) -> Value:
    """"A to B" from two date entries, saying a shared month or year once."""
    ends = [values.get(n) if isinstance(n, str) else None for n in names]
    if len(ends) != 2 or not all(v is not None and v.day is not None for v in ends):
        raise OverviewError(f"range = {names!r}: name two date entries")
    first, last = (v.day for v in ends)
    if first >= last:
        raise OverviewError(f"range: {first} is not before {last}")
    start = str(first.day)
    if (first.month, first.year) != (last.month, last.year):
        start += f" {MONTHS[first.month - 1]}"
    if first.year != last.year:
        start += f" {first.year}"
    text = f"{start} to {last.day} {MONTHS[last.month - 1]} {last.year}"
    return Value(name, text, f"date range {first} to {last}", (), form="date")


def check_value(value: Value) -> Value:
    """`value` if it says something: not blank, none, nan or inf."""
    text = value.text.strip().lower()
    words = re.split(r"[\s\u00d7]+", text)
    if not text or text == "none" or any(w.strip("()").lstrip("+-\u2212") in ("nan", "inf", "infinity") for w in words):
        raise OverviewError(f"it holds {value.text!r}: no value")
    return value


def one_number(text: str) -> bool:
    """Whether a typed or quoted value is one number with an optional unit, and no date."""
    found = ONE_NUMBER.fullmatch(text)
    unit = (found["unit"] or "") if found else ""
    return bool(found) and unit[:3].title() not in MONTHS and unit.lower() not in NOT_UNITS


def whole(before: str, after: str, has_unit: bool) -> bool:
    """Whether what stands around a quoted text leaves it the whole quantity."""
    bullet = re.search(rf"(?:^|\n){GAP}-{GAP}$", before)
    if re.search(r"[\w.,^+\-\u2212/:]$", before) and not bullet:
        return False
    if re.search(rf"(?:[/\u2013\-\u00d7{BOUND}]|[0-9]| x){GAP}$", before) and not bullet:
        return False
    if re.match(r"[\w%^/:]|[.,][0-9]", after):
        return False
    if re.match(rf"{GAP}(?:[/\u2013\-\u00d7{BOUND}]|[0-9]|x )", after):
        return False
    return has_unit or not re.match(rf"{GAP}(?:{UNIT_WORDS})(?![\w])", after)


def quoted(name: EntryName, text: str, objective: str) -> Value:
    """A quantity that stands, whole, in the Objective section."""
    number = re.sub(rf"^[{BOUND}]{GAP}", "", text)
    if not one_number(number):
        raise OverviewError(f"objective {text!r}: quote one number with an optional unit")
    has_unit = bool(ONE_NUMBER.fullmatch(number)["unit"])
    if not any(whole(objective[:m.start()], objective[m.end():], has_unit) for m in re.finditer(re.escape(text), objective)):
        raise OverviewError(f"objective {text!r} does not stand in the Objective section as a whole quantity: quote the "
                            f'whole quantity with its unit as it stands there, such as {{objective = "1 mm"}}')
    return Value(name, text, "the Objective", (), number=numeric(text), form="objective")


def computes(entry: object) -> bool:
    """Whether a [values] entry holds a key no form has, or none of the forms: a try at computing a number."""
    known = {"fact", "file", "cite", "date", "range", "objective",
             "column", "where", "tag", "rows", "format", "text", "value", "style"}
    return isinstance(entry, dict) and (not set(entry) <= known or not set(entry) & {"fact", "file", "cite", "date",
                                                                                    "range", "objective"})


def resolve_entry(root: Path, name: EntryName, entry: object, facts: dict, objective: str,
                  values: dict[EntryName, Value]) -> Value:
    """The value of one [values] entry, in any of its six forms; `values` are those a range may name."""
    if not isinstance(entry, dict):
        raise OverviewError("must be a table")
    forms = [k for k in ("fact", "file", "cite", "date", "range", "objective") if k in entry]
    if len(forms) != 1:
        raise OverviewError("needs exactly one of fact, file, cite, date, range or objective")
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
        return from_file(root, name, entry)
    if forms[0] == "objective":
        table(entry, "entry", {"objective": str}, {})
        return quoted(name, entry["objective"], objective)
    if forms[0] == "date":
        table(entry, "entry", {"date": str}, {"style": str})
        return date_value(name, entry)
    if forms[0] == "range":
        table(entry, "entry", {"range": list}, {})
        return range_value(name, entry["range"], values)
    if facts:
        raise OverviewError("a repository with facts takes no cite: give the value as a fact, a result file "
                            "or a quote from the Objective")
    table(entry, "entry", {"cite": str, "value": str}, {})
    cite, text = entry["cite"], entry["value"]
    if not cite.strip() or CONTROL.search(cite):
        raise OverviewError("cite must be a text naming the source")
    if not one_number(text):
        raise OverviewError(f"value {text!r}: a cited value is one number with an optional unit; a date is a date entry")
    return Value(name, text, cite, (), number=numeric(text), form="cite")


def repository_state(root: Path) -> dict[str, str]:
    """Each path `git status` lists, with its status and a hash of what it holds: in the repository of `root` and, where
    plan/ is a repository of its own, in that one too."""
    state = changes(root)
    plan = repository(root, PLAN)
    if plan != root:
        state.update({(plan / path).relative_to(root).as_posix(): held for path, held in changes(plan).items()})
    return state


def changes(root: Path) -> dict[str, str]:
    """`repository_state` of the one repository holding `root`, paths relative to its top folder."""
    top = git(root, "rev-parse", "--show-toplevel")
    listed = git(root, "status", "--porcelain", "-z", "--untracked-files=all", "--no-renames")
    if top.returncode or listed.returncode:
        raise OverviewError(f"git cannot list the changes: {(top.stderr or listed.stderr).strip()}")
    state = {}
    for line in filter(None, listed.stdout.split("\0")):
        path = Path(top.stdout.rstrip("\n")) / line[3:]
        if path.is_symlink():
            held = os.readlink(path)
        else:
            held = hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else ""
        state[line[3:]] = f"{line[:2]} {held}"
    return state


@dataclass(frozen=True)
class Drawing:
    """What a drawing script wrote for one picture."""
    light: bytes
    dark: bytes | None


class Drawings:
    """The page's named drawn pictures: those of one script are drawn by one call, when the first is asked for."""

    def __init__(self, root: Path, sections: list):
        self.root = root
        self.uses: dict[tuple[str, str], int] = {}             # (script, name): pictures that give it
        self.forms: dict[str, dict[str, str]] = {}             # script: name: format
        self.data: dict[tuple[str, bool], list[RelPath]] = {}   # (script, True): every file its one call reads
        self.done: dict[str, dict[str, Drawing] | OverviewError] = {}
        pending = list(sections)
        while pending:
            item = pending.pop(0)
            if not isinstance(item, dict):
                continue
            pending[:0] = item.get("body", []) if isinstance(item.get("body"), list) else []
            rel, name, form = item.get("draw"), item.get("name"), item.get("format", "png")
            if not (item.get("type") == "picture" and isinstance(rel, str) and isinstance(name, str)
                    and PICTURE_NAME.fullmatch(name) and form in ("png", "svg", "avif")):
                continue
            self.uses[rel, name] = self.uses.get((rel, name), 0) + 1
            self.forms.setdefault(rel, {})[name] = form
            sources = item.get("data") if isinstance(item.get("data"), list) else []
            self.data.setdefault((rel, True), []).extend(RelPath(s) for s in sources if isinstance(s, str))

    def named(self, rel: str, name: str) -> Drawing:
        if rel not in self.done:
            try:
                self.done[rel] = run_named(self.root, rel, self.forms[rel])
            except OverviewError as e:
                self.done[rel] = e
        if isinstance(found := self.done[rel], OverviewError):
            raise found
        return found[name]


def dark_sibling(path: Path) -> Path:
    """Where the dark-theme variant of a picture is: NAME.dark.EXT next to NAME.EXT."""
    return path.with_name(f"{path.stem}.dark{path.suffix}")


def run_drawing(root: Path, rel: str, form: str) -> Drawing:
    """What `python SCRIPT OUT`, run in the project, writes to OUT."""
    return run_script(root, rel, {"": f"picture.{form}"}, lambda outs: [str(outs[""])])[""]


def run_named(root: Path, rel: str, forms: dict[str, str]) -> dict[str, Drawing]:
    """What `python SCRIPT --pictures NAME=OUT ...` writes to each OUT."""
    return run_script(root, rel, {n: f"{n}.{form}" for n, form in forms.items()},
                      lambda outs: ["--pictures", *(f"{n}={out}" for n, out in outs.items())])


def run_script(root: Path, rel: str, files: dict[str, str],
               arguments: Callable[[dict[str, Path]], list[str]]) -> dict[str, Drawing]:
    """One run of a drawing script in the project, its output files in a folder made and removed here."""
    if os.name != "posix":
        raise OverviewError("drawing scripts need a POSIX system, to stop every process one starts")
    with tempfile.TemporaryDirectory(prefix="overview-") as folder, tempfile.TemporaryFile() as errors:
        outs = {name: Path(folder) / file for name, file in files.items()}
        before = repository_state(root)
        script = subprocess.Popen([sys.executable, str(root / rel), *arguments(outs)], cwd=root, stdin=subprocess.DEVNULL,
                                  stdout=subprocess.DEVNULL, stderr=errors, start_new_session=True,
                                  env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
        late = False
        try:
            script.wait(DRAW_TIMEOUT)
        except subprocess.TimeoutExpired:
            late = True
        finally:
            with contextlib.suppress(ProcessLookupError):       # the script and whatever it started
                os.killpg(script.pid, signal.SIGKILL)
            script.wait()
        after = repository_state(root)
        if changed := sorted(p for p in before.keys() | after.keys() if before.get(p) != after.get(p)):
            raise OverviewError(f"drawing script {rel} changed files of the repository (left as they are now): "
                                + ", ".join(changed))
        if late:
            raise OverviewError(f"drawing script {rel} took more than {DRAW_TIMEOUT} s")
        if script.returncode:
            errors.seek(0)
            tail = " | ".join(errors.read().decode(errors="replace").strip().splitlines()[-5:])
            raise OverviewError(f"drawing script {rel} failed with exit {script.returncode}: {tail}")
        def read(out: Path, which: str) -> bytes:
            if out.is_symlink() or (out.exists() and not out.is_file()) or out.resolve().parent != Path(folder).resolve():
                raise OverviewError(f"drawing script {rel}: what it left at the output path{which} is not a plain file there")
            if not out.exists() or not out.stat().st_size:
                raise OverviewError(f"drawing script {rel} wrote no picture to the path it was given{which}")
            return out.read_bytes()

        found = {}
        for name, out in outs.items():
            which = f" for {name}" if name else ""
            light, dark = read(out, which), dark_sibling(out)
            found[name] = Drawing(light, read(dark, f"{which} (dark)") if dark.exists() or dark.is_symlink() else None)
        return found


# --- pictures ----------------------------------------------------------------------------------

def png_fault(raw: bytes) -> str | None:
    """Why these bytes are not a whole PNG, chunk by chunk to IEND; None where they are."""
    if not raw.startswith(b"\x89PNG\r\n\x1a\n"):
        return "no PNG signature"
    at, kinds = 8, []
    while at < len(raw) and kinds[-1:] != [b"IEND"]:
        end = at + 12 + int.from_bytes(raw[at:at + 4], "big")
        if end > len(raw):
            return "cut short"
        if zlib.crc32(raw[at + 4:end - 4]) != int.from_bytes(raw[end - 4:end], "big"):
            return "a chunk's CRC is wrong"
        kinds.append(raw[at + 4:at + 8])
        at = end
    if kinds[-1:] != [b"IEND"]:
        return "cut short"
    if kinds[0] != b"IHDR" or b"IDAT" not in kinds:
        return "no header or no image data"
    return "bytes after IEND" if at != len(raw) else None


def avif_problem(data: bytes) -> str | None:
    """Why these bytes are not a whole AVIF file (an `ftyp` box with the avif or avis brand, then top-level boxes
    that tile the file to its last byte, one of them `meta`); None where they are. Box contents are not decoded."""
    if data[4:8] != b"ftyp":
        return "does not start with an ftyp box"
    at, kinds = 0, []
    while at < len(data):
        if len(data) - at < 8:
            return f"{len(data) - at} bytes after the last box"
        size, kind, header = int.from_bytes(data[at:at + 4], "big"), data[at + 4:at + 8], 8
        name = repr(kind.decode("latin-1"))
        if size == 1:
            if len(data) - at < 16:
                return f"box {name} is cut short in its 64-bit size"
            size, header = int.from_bytes(data[at + 8:at + 16], "big"), 16
        elif size == 0:
            size = len(data) - at
        if size < header:
            return f"box {name} gives a size of {size}, smaller than its header"
        if size > len(data) - at:
            return f"box {name} runs past the end of the file (cut short, or bytes after the last box)"
        if not kinds:
            if size < header + 8:
                return "ftyp box too short for a brand and version"
            body = data[header:size]                     # major brand, minor version, compatible brands
            brands = [body[:4], *(body[i:i + 4] for i in range(8, len(body), 4))]
            if b"avif" not in brands and b"avis" not in brands:
                return "ftyp holds no avif or avis brand"
        kinds.append(kind)
        at += size
    return None if b"meta" in kinds else "no meta box"


SVG_NS, XLINK = "http://www.w3.org/2000/svg", "{http://www.w3.org/1999/xlink}"
SVG_ELEMENTS = frozenset(
    "svg g defs path use image style metadata title desc clipPath mask pattern linearGradient radialGradient stop "
    "filter feBlend feColorMatrix feComposite feFlood feGaussianBlur feMerge feMergeNode feOffset rect circle ellipse "
    "line polyline polygon text tspan marker symbol".split())
SVG_ATTRIBUTES = frozenset(
    "id class d x y x1 y1 x2 y2 cx cy r rx ry fx fy dx dy width height viewBox version baseProfile preserveAspectRatio "
    "points transform style type color display visibility overflow opacity fill fill-opacity fill-rule stroke "
    "stroke-width stroke-opacity stroke-linecap stroke-linejoin stroke-miterlimit stroke-dasharray stroke-dashoffset "
    "stop-color stop-opacity offset clip-path clip-rule clipPathUnits mask maskUnits maskContentUnits filter "
    "filterUnits primitiveUnits in in2 k1 k2 k3 k4 operator mode values result stdDeviation flood-color "
    "flood-opacity gradientUnits gradientTransform spreadMethod patternUnits patternContentUnits patternTransform "
    "shape-rendering text-rendering image-rendering font font-family font-size font-weight font-style font-variant "
    "font-stretch text-anchor dominant-baseline alignment-baseline baseline-shift letter-spacing word-spacing "
    "textLength lengthAdjust rotate marker marker-start marker-mid marker-end markerWidth markerHeight markerUnits "
    "orient refX refY vector-effect paint-order role aria-label".split()
) | {"{http://www.w3.org/XML/1998/namespace}space", "{http://www.w3.org/XML/1998/namespace}lang"}
METADATA_NS = ("http://www.w3.org/1999/02/22-rdf-syntax-ns#", "http://purl.org/dc/elements/1.1/",
               "http://creativecommons.org/ns#")
DATA_IMAGE = re.compile(r"data:image/(png|jpeg|avif);base64,[A-Za-z0-9+/=\s]*")


def remote_css(text: str, sheet: bool) -> bool:
    """Whether CSS (a style sheet or a style attribute if `sheet`, else an attribute) could fetch something."""
    if "\\" in text or (sheet and ("@" in text or "//" in text or "image-set" in text.lower())):
        return True
    return any(not m.group(1).startswith("#") for m in re.finditer(r"url\s*\(\s*['\"]?\s*([^\s'\")]*)", text, re.I))


def svg_fault(root: ET.Element) -> str | None:
    """The first thing in a parsed SVG that the page does not take: only drawing elements and attributes, links
    inside the picture ("#...") and embedded PNG, JPEG or AVIF images; no script, event, foreignObject or remote url()."""
    def walk(element: ET.Element, inside_metadata: bool) -> str | None:
        space, _, name = element.tag.rpartition("}")
        space = space.lstrip("{")
        if inside_metadata:
            if space not in METADATA_NS:
                return f"element <{name}> in metadata"
        elif space not in ("", SVG_NS) or name not in SVG_ELEMENTS:
            return f"element <{name}>"
        for key, value in element.attrib.items():
            if key in ("href", f"{XLINK}href"):
                local = DATA_IMAGE.fullmatch(value) if name == "image" else value.startswith("#")
                if inside_metadata or not local:
                    return f"a link from <{name}> to {value[:60]!r}"
                continue
            if inside_metadata:
                if key.rpartition("}")[0].lstrip("{") not in METADATA_NS:
                    return f"attribute {key!r} in metadata"
            elif key not in SVG_ATTRIBUTES:
                return f"attribute {key.rpartition('}')[2]!r} of <{name}>"
            if remote_css(value, key == "style"):
                return f"{key!r} of <{name}> could fetch something"
        if name == "style" and remote_css("".join(element.itertext()), True):
            return "a <style> that could fetch something"
        for child in element:
            if fault := walk(child, inside_metadata or name == "metadata"):
                return fault
        return None

    if root.tag not in ("svg", f"{{{SVG_NS}}}svg"):
        return "a root that is not <svg>"
    return walk(root, False)


def svg_words(root: ET.Element) -> int:
    """The words of an SVG's <text> elements, a word split over <tspan>s counted once."""
    return sum(count_words("".join(e.itertext())) for e in root.iter() if e.tag.rpartition("}")[2] == "text")


def svg_strings(root: ET.Element) -> str:
    """What a reader or a scraper gets from an SVG: its text joined as drawn and its attribute values, embedded
    images aside, each also URL-decoded."""
    said = ["".join(root.itertext())]
    said += [v for e in root.iter() for v in e.attrib.values() if not v.startswith("data:image/")]
    return "\n".join(dict.fromkeys([*said, *map(urllib.parse.unquote, said)]))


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
                 patterns: list[re.Pattern], draw: bool, drawings: "Drawings"):
        self.root, self.at, self.values, self.declared = root, at, values, declared
        self.draw = draw                                  # whether drawing scripts are run
        self.drawings = drawings
        self.together: list[RelPath] = []                 # data of a shared drawing call: dirty-checked, not dated
        self.files: list[RelPath] = []                    # files read besides the entries': dated with them
        self.shown_files: list[RelPath] = []              # picture, map and drawing data files, named under the date
        self.undrawn = False                              # a drawn picture was left out, so no hash to compare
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

    def typed(self, template: str, field: str) -> None:
        """A problem for each number typed into a field, naming the field and how to write the number there."""
        said = template if len(template) <= 60 else template[:60] + "..."
        for w in typed_numbers(template, self.terms):
            if self.at.startswith("[overview]"):
                self.problems.append(f"{self.at}: typed number {w!r}: the page's {field} takes no placeholder: remove "
                                     f"the number, or list it in [overview] terms if it is part of a name")
            else:
                self.problem(f"{field} {said!r}: typed number {w!r}: add a [values] entry and write {{name}} in the "
                             f"{field}")

    def prose(self, template: object, field: str) -> str:
        """The template with its placeholders filled; typed numbers and bad placeholders are problems."""
        if not isinstance(template, str):
            self.problem(f"{template!r} must be a text")
            return ""
        if CONTROL.search(template):
            self.problem("a text holds a control character")
            return ""
        self.typed(template, field)

        def put(m: re.Match) -> str:
            name = m.group(1)
            if not NAME.fullmatch(name):
                self.problem(f"bad placeholder {m.group(0)!r}")
                return ""
            value = self.entry(name)
            if value is None:
                return ""
            self.cited.add((name, value.text))
            shown_as = cite_mark(value.text, value)
            start, end = (DATE_START, DATE_END) if value.form == "date" else (VALUE_START, VALUE_END)
            return f"{start}{shown_as}{end}"

        if re.search(r"[{}]", PLACEHOLDER.sub("", template)):
            self.problem("unmatched brace")
        text = PLACEHOLDER.sub(put, template)
        if JOINED.search(bare(text).replace("*", "")):
            self.problem(f"a date is joined to a digit or another placeholder: {template!r}")
        text = text.translate(str.maketrans("", "", MARKS))
        self.texts.append(bare(text))
        return text

    def required(self, template: object, what: str) -> str:
        """`prose` of a template that must not be empty."""
        if isinstance(template, str) and not template.strip():
            raise OverviewError(f"empty {what}")
        return self.prose(template, what)

    def paragraphs(self, template: object) -> tuple[str, ...]:
        return tuple(p.strip() for p in re.split(r"\n[ \t]*\n", self.prose(template, "text")) if p.strip())

    # --- pictures

    def image(self, data: dict, label: str) -> Image:
        """The embedded picture of an element or flow image."""
        rel, maker = data["file"], data.get("produced_by")
        path = project_file(self.root, rel, "picture", tracked=maker is None)
        if maker is not None:
            script = project_file(self.root, maker, "script").resolve()
            if script.suffix not in SCRIPTS and not script.stat().st_mode & 0o111:
                raise OverviewError(f"produced_by {maker} is not a script ({', '.join(SCRIPTS)} or executable)")
        uri, inside = self.picture_file(path, rel, maker)
        dark = None
        if (sibling := dark_sibling(path)).exists() or sibling.is_symlink():
            dark_rel = dark_sibling(Path(rel)).as_posix()
            path = project_file(self.root, dark_rel, "picture", tracked=maker is None)
            dark, dark_inside = self.picture_file(path, dark_rel, maker)
            inside = max(inside, dark_inside)        # one of the two shows: the cap holds in both themes
        return Image(uri, self.alt(data, rel), label, inside, dark)

    def picture_file(self, path: Path, rel: str, maker: str | None) -> tuple[DataUri, int]:
        """One picture file, checked, embedded and recorded as shown."""
        raw = path.read_bytes()
        uri, inside = self.embed(raw, path.suffix.lower(), rel)
        self.cited.add((f"file {rel}", hashlib.sha256(raw).hexdigest()[:16]))
        self.shown_files.append(RelPath(rel))
        self.pictures.append(f"picture `{rel}`" + (f", produced by `{maker}`" if maker else ""))
        return uri, inside

    def alt(self, data: dict, what: str) -> str:
        alt = bare(self.prose(data["alt"], "alt"))
        if not alt.strip():
            raise OverviewError(f"picture {what}: 'alt' must not be empty")
        return alt

    def embed(self, raw: bytes, suffix: str, what: str) -> tuple[DataUri, int]:
        """A whole PNG or AVIF, or an SVG with nothing active or remote, as a data URI with the words drawn as text in
        it; an SVG's text is searched for forbidden patterns."""
        if len(raw) > PICTURE_BYTES:
            raise OverviewError(f"picture {what} is {len(raw):,} bytes, more than {PICTURE_BYTES:,}")
        words = 0
        if suffix == ".png" and raw.startswith(b"\x89PNG\r\n\x1a\n"):
            if fault := png_fault(raw):
                raise OverviewError(f"picture {what} is not a PNG or SVG file that is whole: {fault}")
            mime = "image/png"
        elif suffix == ".avif":
            if fault := avif_problem(raw):
                raise OverviewError(f"picture {what} is not a whole AVIF file: {fault}")
            mime = "image/avif"
        elif suffix == ".svg" and b"<svg" in raw:
            mime = "image/svg+xml"
            try:
                inside = html.unescape(SVG_DATA.sub("", raw.decode("utf-8")))
            except UnicodeDecodeError as e:
                raise OverviewError(f"picture {what} is not UTF-8 text: {e}") from e
            if bad := forbidden(f"inside picture {what}", inside, self.patterns):
                raise OverviewError(*bad)
            if re.search(rb"<!ENTITY|<\?xml-stylesheet|<!DOCTYPE[^>]*\[", raw):
                raise OverviewError(f"picture {what}: an entity, style sheet or DTD subset is not allowed")
            try:
                root = ET.fromstring(raw)
            except (ET.ParseError, ValueError, LookupError) as e:
                raise OverviewError(f"picture {what} is not a PNG or SVG file that parses: {e}") from e
            if fault := svg_fault(root):
                raise OverviewError(f"picture {what}: {fault} is not allowed in an SVG")
            if bad := forbidden(f"inside picture {what}", svg_strings(root), self.patterns):
                raise OverviewError(*bad)
            words = svg_words(root)
        else:
            raise OverviewError(f"picture {what} is not a PNG, SVG or AVIF file")
        return DataUri(f"data:{mime};base64,{base64.b64encode(raw).decode()}"), words

    def drawn(self, data: dict) -> Image:
        """The picture a tracked script of the project draws from tracked data files; run only when drawing."""
        rel, form, sources, name = data["draw"], data.get("format", "png"), data["data"], data.get("name")
        if form not in ("png", "svg", "avif"):
            raise OverviewError(f"format {form!r} is not png, svg or avif")
        script = project_file(self.root, rel, "drawing script")
        if script.suffix != ".py":
            raise OverviewError(f"drawing script {rel} is not a .py file")
        if not sources or not all(isinstance(n, str) for n in sources):
            raise OverviewError("'data' must list the result files the script reads")
        if name is not None and not PICTURE_NAME.fullmatch(name):
            raise OverviewError(f"name {name!r} is not letters, digits, - and _, starting with a letter or digit")
        if self.drawings.uses.get((rel, name), 0) > 1:
            raise OverviewError(f"name {name!r} is given twice for {rel}")
        for source in sources:
            project_file(self.root, source, "data file")
        alt = self.alt(data, rel)
        self.files += [RelPath(rel), *map(RelPath, sources)]
        self.shown_files += map(RelPath, sources)
        self.together += self.drawings.data.get((rel, name is not None), [])
        self.pictures.append(f"picture drawn by `{rel}`" + (f" ({name})" if name else "") + " from " + ", ".join(f"`{n}`" for n in sources)
                             + " (numbers inside it are not checked)")
        if not self.draw:
            self.undrawn = True
            return Image(DataUri(""), alt, "")
        made = run_drawing(self.root, rel, form) if name is None else self.drawings.named(rel, name)
        key = f"drawn by {rel}" + (f" ({name})" if name else "")
        uri, inside = self.embed(made.light, f".{form}", f"drawn by {rel}")
        self.cited.add((key, hashlib.sha256(made.light).hexdigest()[:16]))
        dark = None
        if made.dark is not None:
            dark, dark_inside = self.embed(made.dark, f".{form}", f"drawn by {rel} (dark)")
            inside = max(inside, dark_inside)
            self.cited.add((f"{key} dark", hashlib.sha256(made.dark).hexdigest()[:16]))
        return Image(uri, alt, "", inside, dark)

    # --- bars

    def number(self, name: str) -> tuple[float, Value] | None:
        value = self.entry(name)
        if value is None:
            return None
        if value.number is None or value.number < 0:
            raise OverviewError(f"entry {name} is {bare(value.text)!r}: a bar needs a number from zero up; save the bare "
                                f'number in a results file and write unit = " mm" on the chart; a quantity with its unit, '
                                f'such as goal = {{objective = "1 mm"}}, goes in the chart\'s target = "goal"')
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
        single = {"title": str, "unit": str, "format": str, "top": object, "target": str}
        if grouped:
            table(data, "bars", {"type": str, "measures": list, "items": list}, {"head": bool})
            measures_ = [table(m, "measure", {"title": str}, {"unit": str, "format": str, "top": object, "target": str})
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
        columns, goals = [], []
        for k, m in enumerate(measures_):
            title, unit = self.prose(m.get("title", ""), "title"), self.prose(m.get("unit", ""), "unit")
            spec = m.get("format")
            if spec is not None:
                check_format(spec)
            top = self.scale(m.get("top"), [n[k] for n in names]) if names else None
            goal = self.bar_target(m["target"], bare(unit), spec) if "target" in m and names else None
            if goal is not None and top is not None:
                if "top" not in m:
                    top = max(top, goal[0])
                elif goal[0] > top:
                    raise OverviewError(f"entry {m['target']} = {bare(goal[1])} is above the top {top:g}")
            columns.append((title, unit, spec, top))
            goals.append(goal)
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
                if value.form != "file" and spec is not None:
                    how = "a fact, shown as given" if value.form == "fact" else "a cited or quoted value, shown as typed"
                    raise OverviewError(f"entry {name} is {how}: no format")
                if number > top:
                    raise OverviewError(f"entry {name} = {bare(value.text)} is above the top {top:g}")
                try:
                    text = value.text if spec is None else format(number, spec)
                except ValueError as e:
                    raise OverviewError(f"format {spec!r} does not fit entry {name}: {e}") from e
                self.cited.add((name, text))
                self.texts.append(text + bare(unit))
                cells.append(Bar(cite_mark(text, value) + unit, Percent(100 * number / top if top else 0.0)))
            rows.append(BarRow(self.prose(item["label"], "label"), self.colours[item["colour"]], tuple(cells)))
        targets = tuple(None if g is None or c[3] is None else
                        Bar(g[1] + c[1], Percent(100 * g[0] / c[3] if c[3] else 0.0)) for g, c in zip(goals, columns))
        return Bars(tuple(c[0] for c in columns), grouped, data.get("head", False), tuple(rows), targets)

    def bar_target(self, name: str, unit: str, spec: str | None) -> tuple[float, str] | None:
        """(its place on the chart's scale, the number as shown) of a chart's target, in the chart's unit."""
        got = self.quantity(name)
        if got is None:
            return None
        number, own, said, value = got
        if own and own != unit.strip() and not (own == "%" and (spec or "").endswith("%")):
            raise OverviewError(f"target {name} and the chart hold different units: {own} and {unit.strip() or 'none'} "
                                f'(write unit = " {own}" on the chart if its bars are in {own})')
        if (spec or "").endswith("%"):                  # the bars' cells hold fractions
            number /= 100
        return number, cite_mark(said, value)

    # --- compare

    def quantity(self, name: str) -> tuple[float, str, str, Value] | None:
        """(number, unit, the number as shown, entry) of an entry drawn to scale."""
        value = self.entry(name)
        if value is None:
            return None
        number, unit, said = value.number, "", value.text
        if number is not None and said.endswith("%"):          # a percent format: the cell holds a fraction
            number, unit, said = 100 * number, "%", said[:-1].rstrip()
        elif number is None:
            sign = re.match(rf"(?:[{BOUND}]{GAP})?", said).group()
            found = None if value.form == "date" else ONE_NUMBER.fullmatch(said[len(sign):])
            if not found:
                raise OverviewError(f"entry {name} is {bare(said)!r}: not a number")
            unit = found["unit"] or ""
            digits = found.string[:found.start("unit")].rstrip() if unit else found.string
            number, said = float(digits.replace(",", "").replace("\u2212", "-")), sign + digits
        if number < 0:
            raise OverviewError(f"entry {name} is {bare(value.text)!r}: a drawing needs a number from zero up")
        self.cited.add((name, value.text))
        self.texts.append(bare(value.text))
        return number, unit, said, value

    def compare(self, data: dict) -> Compare:
        table(data, "compare", {"type": str, "series": list, "items": list},
              {"title": str, "better": str, "colours": list, "axis": str})
        better, axis = data.get("better", ""), data.get("axis", "linear")
        if axis not in ("linear", "log"):
            raise OverviewError(f"axis {axis!r} is not linear or log")
        if better not in ("", "lower", "higher"):
            raise OverviewError(f"better {better!r} is not lower or higher")
        alone = len(data["series"]) == 1
        two = ("'series' is two names: ours, then what it is compared with (or ours alone, where no row has "
               "'against' and each row has a 'target')")
        if len(data["series"]) not in (1, 2) or (alone and any(isinstance(i, dict) and "against" in i for i in data["items"])):
            raise OverviewError(two)
        keys = data.get("colours")
        if keys is not None and (len(keys) != 2 or not all(isinstance(k, str) and k in self.colours for k in keys)):
            raise OverviewError(f"'colours' is two keys of [overview] colours, not {keys!r}")
        colours = SERIES if keys is None else tuple(self.colours[k] for k in keys)
        if not data["items"]:
            raise OverviewError("no items")
        found = []
        for item in data["items"]:
            table(item, "item", {"label": str, "value": str}, {"against": str, "target": str, "unit": str})
            if alone and "target" not in item:
                raise OverviewError("a row without 'against' needs a 'target'")
            if not alone and "against" not in item:
                raise OverviewError("a row has no 'against': give one, or name one series only and give each row a 'target'")
            given = [self.quantity(item[k]) if k in item else None for k in ("value", "against", "target")]
            label, unit = self.required(item["label"], "label"), self.prose(item.get("unit", ""), "unit")
            units = dict.fromkeys(u for u in (bare(unit), *(q[1] for q in given if q)) if u)
            if len(units) > 1:
                raise OverviewError(f"row {bare(label)!r} holds values of different units: {', '.join(units)}")
            if units and not bare(unit) and any(not q[1] for q in given if q):
                raise OverviewError(f"row {bare(label)!r} has a value in {next(iter(units))} and one with no unit: "
                                    f"set unit = \"...\" on the row if they share it")
            found.append((label, next(iter(units), ""), given))
        rows = []
        for label, unit, given in found:
            if given[0] is None or (not alone and given[1] is None) or (alone and given[2] is None):
                continue                              # the missing entry is already a problem
            numbers = [q[0] for q in given if q]              # a row is one quantity, with its own scale
            decades = None
            if axis == "log":
                if min(numbers) <= 0:
                    raise OverviewError(f"row {bare(label)!r}: a log axis needs values above zero")
                first, last = math.floor(math.log10(min(numbers))), math.ceil(math.log10(max(numbers)))
                decades = (first, max(last, first + 1))
                place = lambda v: (math.log10(v) - first) / (decades[1] - first)
            else:
                place = lambda v: v / max(numbers) if max(numbers) else 0.0
            bars = [None if q is None else Bar(cite_mark(q[2], q[3]), Percent(100 * place(q[0]))) for q in given]
            rows.append(CompareRow(label, unit, *bars, decades))
        return Compare(self.prose(data.get("title", ""), "title"), tuple(self.required(n, "series name") for n in data["series"]),
                       colours, better, tuple(rows))

    # --- grid

    def matrix(self, data: dict) -> tuple[list[list[float]], tuple[str, ...], tuple[str, ...]]:
        """The grid's numbers, row by row, from one tracked result file, with its row and column keys."""
        rel = data["file"]
        path = project_file(self.root, rel, "result file")
        by_name = [k for k in ("row", "column", "value") if k in data]
        if not by_name:
            if path.suffix.lower() != ".json" or "rows" in data:
                raise OverviewError("a row file needs 'row', 'column' and 'value'")
            try:
                found = json.loads(path.read_text(encoding="utf-8"))
            except ValueError as e:
                raise OverviewError(f"{path.name} is not JSON: {e}") from e
            if "key" in data:
                there, found = dotted(found, data["key"])
                if not there:
                    raise OverviewError(f"no key {data['key']!r} in {rel}")
            if not isinstance(found, list) or not found or not all(isinstance(r, list) and r for r in found):
                raise OverviewError(f"{rel}: not a 2-D array (a list of lists of numbers)")
            if len({len(r) for r in found}) != 1:
                raise OverviewError(f"{rel}: ragged rows, of {sorted({len(r) for r in found})} cells")
            cells = [[(v, False) for v in r] for r in found]
            down, across = [], []
        else:
            if len(by_name) != 3 or "key" in data:
                missing = [k for k in ("row", "column", "value") if k not in data]
                raise OverviewError(f"a row file takes 'row', 'column' and 'value' and no 'key' (missing: {missing})")
            rows = read_rows(path, data.get("rows"))
            text_file = path.suffix.lower() != ".json"
            get = (lambda r, k: (r.get(k) is not None, r.get(k))) if text_file else dotted
            at: dict[tuple[str, str], object] = {}
            for record in rows:
                got = [get(record, data[k]) for k in ("row", "column", "value")]
                for (there, _), k in zip(got, ("row", "column", "value")):
                    if not there:
                        raise OverviewError(f"no column {data[k]!r} in a row of {rel}")
                where = (str(got[0][1]), str(got[1][1]))
                if where in at:
                    raise OverviewError(f"{rel} gives row {where[0]!r}, column {where[1]!r} twice")
                at[where] = got[2][1]
            down, across = list(dict.fromkeys(r for r, _ in at)), list(dict.fromkeys(c for _, c in at))
            if not at or len(at) != len(down) * len(across):
                raise OverviewError(f"{rel}: ragged, {len(at)} values for {len(down)} rows by {len(across)} columns")
            down, across = key_order(down, "row"), key_order(across, "column")
            if any(CONTROL.search(k) for k in (*down, *across)):
                raise OverviewError(f"{rel}: a key holds a control character")
            cells = [[(at[r, c], text_file) for c in across] for r in down]
        if (size := len(cells) * len(cells[0])) > MAP_CELLS:
            raise OverviewError(f"{rel}: {size} cells, more than {MAP_CELLS}")

        def number(value: object, text: bool) -> float:
            if text:                                        # a CSV or TSV cell
                try:
                    value = int(value) if re.fullmatch(r"\s*[+-]?[0-9]+\s*", value) else float(value)
                except ValueError:
                    pass
            if isinstance(value, int) and abs(value) > sys.float_info.max:
                raise OverviewError(f"{rel}: a cell holds an integer too large for a number")
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise OverviewError(f"{rel}: cell {value!r} is not a number")
            return value

        ends = lambda keys: (keys[0], keys[-1]) if keys else ()
        return [[number(v, text) for v, text in r] for r in cells], ends(down), ends(across)

    def grid(self, data: dict) -> Grid:
        table(data, "grid", {"type": str, "file": str, "scale": str, "alt": str},
              {"key": str, "rows": str, "row": str, "column": str, "value": str, "title": str, "unit": str,
               "format": str, "cells": bool, "xlabel": str, "ylabel": str})
        rel, scale, spec, printed = data["file"], data["scale"], data.get("format"), data.get("cells", False)
        if scale not in ("sequential", "diverging"):
            raise OverviewError(f"scale {scale!r} is not sequential or diverging")
        if spec is not None:
            check_format(spec)
        matrix, down, across = self.matrix(data)
        self.texts += [*down, *across]
        flat = [v for r in matrix for v in r]
        if printed and len(flat) > PRINTED_CELLS:
            raise OverviewError(f"cells = true with {len(flat)} cells, more than {PRINTED_CELLS}")
        if scale == "diverging":
            high = max(abs(v) for v in flat)
            low = -high
        else:
            low, high = min(flat), max(flat)
        if not math.isfinite(high - low):
            raise OverviewError(f"{rel}: its values span too wide a range to colour ({low:g} to {high:g})")
        place = lambda v: (v - low) / (high - low) if high > low else (0.5 if scale == "diverging" else 0.0)
        cells = tuple(tuple(Cell(place(v), unsigned_zero(shown(v, spec)) if printed else "") for v in r) for r in matrix)
        alt = self.required(data["alt"], "alt")
        self.cited.add((f"grid {rel}", digest(json.dumps([matrix, down, across]))))
        self.files.append(RelPath(rel))
        self.shown_files.append(RelPath(rel))
        self.pictures.append(f"grid drawn from `{rel}`")
        words = [self.prose(data.get(k, ""), k) for k in ("title", "unit")]
        axes = [self.prose(data.get(k, ""), k) for k in ("xlabel", "ylabel")]
        return Grid(words[0], words[1], bare(alt), *axes, scale, unsigned_zero(shown(low, spec)),
                    unsigned_zero(shown(high, spec)), cells, across, down)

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
            return Table(tuple(self.prose(h, "head") for h in data["head"]),
                         tuple(tuple(self.prose(c, "cell") for c in r) for r in data["rows"]))
        if kind == "picture":
            if "draw" in data:
                if "file" in data:
                    raise OverviewError("a picture takes either 'file' or 'draw'")
                table(data, "picture", {"type": str, "draw": str, "data": list, "caption": str, "alt": str},
                      {"half": bool, "width": int, "format": str, "name": str})
            else:
                table(data, "picture", {"type": str, "file": str, "caption": str, "alt": str},
                      {"half": bool, "width": int, "produced_by": str})
            caption = self.prose(data["caption"], "caption")
            if not caption.strip():
                raise OverviewError("'caption' must not be empty")
            picture = self.drawn(data) if "draw" in data else self.image(data, "")
            return Picture(picture, caption, data.get("half", False), data.get("width"))
        if kind == "fold":
            table(data, "fold", {"type": str, "summary": str, "body": list}, {})
            if not data["body"]:
                raise OverviewError("empty fold")
            return Fold(self.prose(data["summary"], "summary"), self.body(data["body"]))
        if kind == "flow":
            table(data, "flow", {"type": str, "steps": list}, {"row": bool})
            if not data["steps"]:
                raise OverviewError("empty flow")
            row = data.get("row", False)
            if row and not ROW_BOXES[0] <= len(data["steps"]) <= ROW_BOXES[1]:
                raise OverviewError(f"a flow in a row has {ROW_BOXES[0]} to {ROW_BOXES[1]} boxes, not {len(data['steps'])}")
            steps = []
            for raw in data["steps"]:
                step = table(raw, "step", {"text": str}, {"images": list})
                images = []
                for i in step.get("images", []):
                    table(i, "image", {"file": str, "alt": str}, {"label": str, "produced_by": str})
                    images.append(self.image(i, self.prose(i.get("label", ""), "label")))
                said = self.required(step["text"], "step")
                if row:
                    if (count := count_words(" ".join(map(bare, (said, *(i.label for i in images)))))) > BOX_WORDS:
                        raise OverviewError(f"a box of a flow in a row says {count} words, more than {BOX_WORDS}")
                    if len(images) > 1:
                        raise OverviewError("a box of a flow in a row takes one picture")
                steps.append(Step(said, tuple(images)))
            return Flow(tuple(steps), row)
        if kind == "compare":
            return self.compare(data)
        if kind == "grid":
            return self.grid(data)
        raise OverviewError(f"type {kind!r} is not text, bars, table, picture, fold, flow, compare or grid")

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


def commit_date(root: Path, files: list[RelPath], together: list[RelPath] = []) -> str:
    """The latest commit date of the files, saying so where one, or one of `together`, has uncommitted changes."""
    dates, dirty = [], False
    for f in dict.fromkeys(n for rel in together for n in both(root, rel, "file") if (root / n).is_file()):
        dirty = dirty or bool(git_file(root, f, "status", "--porcelain", "--ignored").stdout.strip())
    for f in dict.fromkeys(n for rel in files for n in both(root, rel, "file")):
        log = git_file(root, f, "log", "-1", "--format=%cs")
        status = git_file(root, f, "status", "--porcelain", "--ignored")
        if log.returncode or status.returncode:
            raise OverviewError(f"git cannot date {f}: {(log.stderr or status.stderr).strip()}")
        dates += log.stdout.split()
        dirty = dirty or bool(status.stdout.strip())
    said = [max(dates)] if dates else []
    return " ".join(said + ([UNCOMMITTED] if dirty else []))


def forbidden(where: str, text: str, patterns: list[re.Pattern]) -> list[str]:
    """A problem for each pattern the text matches, and for a home or mount directory outside a URL."""
    found = [f"{where}: forbidden text {m.group(0)!r} (pattern {p.pattern})" for p in patterns if (m := p.search(text))]
    if not found and (m := HOME.search(URL.sub(" ", text))):
        found = [f"{where}: forbidden text {m.group(0)!r} (pattern {HOME.pattern})"]
    return found


def word_cap(kit: dict) -> Words:
    """The page's cap: WORD_CAP, or the lower [overview] word_cap of kit.toml."""
    given = kit.get("word_cap", WORD_CAP)
    if type(given) is not int or not 0 < given <= WORD_CAP:
        raise OverviewError(f"kit.toml [overview] word_cap = {given!r}: it may only lower the cap of {WORD_CAP} words")
    return Words(given)


def word_lines(words: tuple[tuple[str, int], ...], cap: Words) -> list[str]:
    """What `check` and `build` print about the page's length."""
    if not words:
        return []
    return [f"visible words: {sum(n for _, n in words)} of {cap}"] + [f"  {part}: {n}" for part, n in words]


def draws(block: Block) -> bool:
    """Whether an element is a visual: a picture, bars with a row, a flow with a picture or in a row."""
    match block:
        case Picture() | Compare() | Grid():
            return True
        case Bars():
            return bool(block.rows)
        case Flow():
            return block.row or any(step.images for step in block.steps)
    return False


def unillustrated(sections: tuple[Section, ...], words: tuple[tuple[str, int], ...]) -> list[str]:
    """A refusal for each section that shows words and no visual. The aim is exempt, and so are the gap notes while
    those without a visual hold under GAP_WORDS words together; a folded section does not show."""
    count = dict(words)
    bare_ones = [s for s in sections if s.place != "fold" and s.kind != "aim" and not any(draws(b) for b in s.body)]
    gap_words = sum(count[s.id] for s in bare_ones if s.place == "gap")
    return [f"section {s.id}: no picture, chart or drawing outside folds ({count[s.id]} words"
            + (f"; {gap_words} words in the page's gap notes without one, {GAP_WORDS} or more" if s.place == "gap" else "")
            + ")" for s in bare_ones if s.place != "gap" or gap_words >= GAP_WORDS]


def resolve(root: Path, claude: str = "CLAUDE.md", forbid: tuple[str, ...] = (), draw: bool = False) -> Model:
    """The checked page of the project at `root`; OverviewError lists every problem."""
    root = root.resolve()
    plan = root / PLAN
    if not plan.is_file():
        raise OverviewError(f"no {PLAN} in the project; `python -m studykit overview example` prints a starter")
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
    kit = config.load(root).get("overview", {}) if (root / "kit.toml").is_file() else {}
    kit_forbid, cap = kit.get("forbid", []), word_cap(kit)
    for p in (*forbid, *kit_forbid):
        try:
            patterns.append(re.compile(p))
        except (re.error, TypeError) as e:
            raise OverviewError(f"forbid pattern {p!r}: {e}") from e

    facts = paper_facts(root, head.get("paper"))
    objective, objective_dirty, claude_ok = "", False, False
    try:
        names = both(root, claude, "Objective file")
        objective = objective_section(root / claude)
        claude_ok = True
        objective_dirty = any(git_file(root, n, "status", "--porcelain", "--ignored").stdout.strip() for n in names)
    except OverviewError as e:
        problems += e.problems
    values: dict[EntryName, Value] = {}
    failed: dict[EntryName, str] = {}
    for name, entry in sorted(declared.items(), key=lambda kv: isinstance(kv[1], dict) and "range" in kv[1]):
        try:
            if not NAME.fullmatch(name):
                raise OverviewError("a name is letters, digits, _ and -, starting with a letter or _")
            values[name] = resolve_entry(root, name, entry, facts, objective, values)
        except OverviewError as e:
            failed[name] = "; ".join(e.problems)
    if any(computes(declared[name]) for name in failed):
        problems.append(f"[values]: {NO_ARITHMETIC}")

    found, no_measures = [], True
    if claude_ok:
        try:
            found, no_measures = measures(root / claude), False
        except OverviewError as e:
            problems += e.problems

    not_shown = []
    for key in head.get("not_shown", []):
        try:
            if not no_measures:
                not_shown.append(match_measure(str(key), found))
        except OverviewError as e:
            problems.append(f"[overview] not_shown: {e}")

    drawings = Drawings(root, data["section"])

    def reader(at: str) -> Reader:
        return Reader(root, at, values, declared, failed, tuple(terms), colours, patterns, draw, drawings)

    heads = {}
    for key in ("title", "lead"):
        r = reader(f"[overview] {key}")
        template = head.get(key, "")
        heads[key] = bare(r.prose(template, key))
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
        heading = r.prose(s["title"], "title")
        note = r.prose(s.get("note", ""), "note")
        body = (Text(r.paragraphs(s["text"]), ""),) if s.get("text", "").strip() else ()
        body += r.body(s.get("body", []))
        used.update(r.names)
        problems += r.problems + forbidden(at, "\n".join(r.texts), patterns)

        written = {k: v for k, v in s.items() if k not in ("values_hash", "objective_hash")}
        values_hash = digest(json.dumps([written, sorted(r.cited)], sort_keys=True, default=str))
        objective_hash = digest(measure) if measure else None
        marks = []
        if r.undrawn and "values_hash" in s:
            marks.append("has a drawn picture: check --draw compares it")
        elif s.get("values_hash") != values_hash:
            marks.append("its text or values changed" if "values_hash" in s else "not confirmed yet")
        if objective_hash and s.get("objective_hash") != objective_hash and "values_hash" in s:
            marks.append("its Objective line changed")
        cited = tuple(e for e in r.names if e in values)
        code = (RelPath(values[e].code.partition("#")[0]) for e in cited if values[e].code)
        try:
            read = [*(f for e in cited for f in values[e].files), *code, *r.files]
            own = lambda files: [f for f in dict.fromkeys(files) if Path(f).as_posix() != PLAN]      # hashed already
            date = commit_date(root, own(read), own(r.together))
            shown_files = own([*(f for e in cited for f in values[e].files), *r.shown_files])
            names = tuple(dict.fromkeys(Path(f).name for f in shown_files))
        except OverviewError as e:
            date, names = "", ()
            problems += [f"{at}: {why}" for why in e.problems]
        sections.append(Section(sid, kind, place, heading, note, body, cited, tuple(r.pictures), date,
                                values_hash, objective_hash, tuple(marks),
                                objective_dirty and any(values[e].form == "objective" for e in cited), names))

    problems += [f"section -: entry {e}: {why}" for e, why in failed.items() if e not in used]
    if aims != 1:
        problems.append(f"sections: need exactly one with kind = \"aim\", found {aims}")
    for m in found:
        if m not in explained and m not in not_shown:
            problems.append(f"measure {m!r}: neither explained by a section nor listed in not_shown")
        if m in explained and m in not_shown:
            problems.append(f"measure {m!r}: explained by a section and also listed in not_shown")

    coverage = tuple(Coverage(m, tuple(explained.get(m, ())), m in not_shown) for m in found)
    ordered = [values[n] for n in declared if n in values]
    typed = tuple(v for v in ordered if v.form in ("cite", "date"))
    from_objective = tuple(v for v in ordered if v.form == "objective")
    model = Model(heads["title"], heads["lead"], tuple(sections), values, coverage, typed, from_objective, tuple(terms),
                  references(root, values, facts), cap=cap)
    if not problems:
        from studykit.overview_page import render_html, render_sources, word_counts    # it imports this module
        model = dataclasses.replace(model, words=word_counts(model))
        problems += unillustrated(model.sections, model.words)
        total = sum(n for _, n in model.words)
        if total > cap:
            problems.append(f"page: {total} visible words of yours, more than {cap}: fold or cut text")
        page = html.unescape(PAYLOAD.sub('src=""', render_html(model)))
        for name, text in ((PAGE, page), (SOURCES, MADE_LINK.sub("]", render_sources(model)))):
            problems += forbidden(name, text, patterns)
    if problems:
        raise OverviewError(*problems, coverage=coverage, typed=typed, terms=tuple(terms), words=model.words, cap=cap)
    return model


# --- references (rendering is in overview_page.py) --------------------------------------------

def references(root: Path, values: dict[EntryName, Value], facts: dict) -> dict[str, str]:
    """Markdown for each value's code and result files: linked as studykit.sources links them in a paper
    repository, else the path and the commit that last changed it."""
    refs = list(dict.fromkeys(r for v in values.values() for r in (v.code, *v.files) if r))
    commits = {p: git_file(root, p, "log", "-1", "--format=%h").stdout.strip() for p in (r.partition("#")[0] for r in refs)}
    if facts:
        sources = sys.modules["studykit.sources"]
        return {r: sources.link(r, commits) for r in refs}
    return {r: f"`{r}`" + (f" @ `{commits[r]}`" if commits[r] else " (uncommitted)") for r in refs}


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


# --- the starter and the help ------------------------------------------------------------------

EXAMPLE = """\
# A starter for plan/overview.toml: a complete page. Replace the names with your own.
#
# It reads two things of your project.
# CLAUDE.md, under "## Objective", these lines:
#     Objective: predict the far edge within 1 mm.
#     Measures: far edge error.
# results/edge.csv, tracked by git, with these rows:
#     case,edge_mm
#     model,0.6
#     plan,2.4
#
# No number is typed in a text: each is an entry under [values], written as {name}.
# The tool does no arithmetic: save a derived number to a tracked results file.

[overview]
title = "Example: how far off is the edge"
# lead = "One line under the title."

[values]
# one row and column of a result file
model = { file = "results/edge.csv", where = { case = "model" }, column = "edge_mm", format = ".1f" }
plan = { file = "results/edge.csv", where = { case = "plan" }, column = "edge_mm", format = ".1f" }
# a quantity quoted from the Objective, whole, with its unit
goal = { objective = "1 mm" }

# exactly one section of kind "aim"
[[section]]
id = "aim"
kind = "aim"
title = "The aim"
text = "Predict the far edge within {goal}."

# one section for each measure of the Objective (or list the measure in [overview] not_shown)
[[section]]
id = "edge"
kind = "measure"
measure = "far edge error"          # words found in exactly one measure
title = "Closer than the plan"

[[section.body]]
type = "compare"                    # our value beside another, with the target as a tick
series = ["This model", "Plan only"]
better = "lower"
items = [{ label = "Far edge error", value = "model", against = "plan", target = "goal", unit = "mm" }]
# one series only: series = ["This model"] and items with value and target, no against

# a free section; every open section but the aim needs a picture, chart or flow
[[section]]
id = "method"
title = "How it works"

[[section.body]]
type = "flow"
row = true                          # three to six short boxes side by side
steps = [{ text = "Read the scan" }, { text = "Fit the model" }, { text = "Report the edge" }]
"""

HELP = """\
commands:
  check             list every refusal, or every section whose wording to check; writes nothing
  build             check, then write the page
  confirm SECTION   record that the project's owner has checked SECTION's wording against its present numbers
  example           print a starter plan/overview.toml to copy and edit
  value             one JSON slot per stdin line -> one traced value per line: {"file", "col", "where": "COL:VALUE"
                    or "tag", "rows": JSON key, "fmt"} -> {"value", "text", "file", "commit", "blob", "col", "row"}
                    or {"error"}; exit 1 where any is an error. A file with uncommitted changes is refused.
                    VALUE matches a JSON number, true, false or null by its JSON text

files, under the project root (the nearest folder with kit.toml, else the current one):
  reads   plan/overview.toml, the result files and pictures it names, kit.toml where there is one, and
          CLAUDE.md for its "## Objective" section (--claude FILE names another file inside the project)
  writes  build: plan/overview.html (the page) and plan/overview.sources.md (where each value comes from)
          confirm: two hash lines in plan/overview.toml

The tool does no arithmetic: save a derived number to a tracked results file.
"""


def main(argv: list[str]) -> int:
    """The `overview` command; the exit status. An error no refusal names is one line and exit status 2."""
    try:
        return command(argv)
    except ModuleNotFoundError as e:
        print(f"this python lacks the module {e.name!r}, which a script of the project needs: run the command in the "
              f"project's environment (for example `pixi run python -m studykit overview ...`)", file=sys.stderr)
        return 2
    except Exception as e:
        print(f"internal error: {type(e).__name__}: {' '.join(str(e).split())}", file=sys.stderr)
        return 2


def command(argv: list[str]) -> int:
    """`main` without its last resort."""
    ap = argparse.ArgumentParser(prog="python -m studykit overview", description="a project's checked one-page overview",
                                 epilog=HELP, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=("check", "build", "confirm", "example", "value"),
                    help="see below")
    ap.add_argument("section", nargs="?", help="the section id, for confirm")
    ap.add_argument("--claude", default="CLAUDE.md", metavar="FILE",
                    help="the file inside the project that holds the ## Objective section (default: CLAUDE.md)")
    ap.add_argument("--forbid", nargs="+", action="extend", default=[], metavar="REGEX",
                    help="refuse a page that matches REGEX")
    ap.add_argument("--draw", action="store_true", help="check: run the drawing scripts too, as build and confirm do")
    a = ap.parse_args(argv)
    if (a.command == "confirm") != (a.section is not None):
        ap.error("confirm takes one SECTION; check, build, example and value take none")
    if a.command == "example":
        print(EXAMPLE, end="")
        return 0
    if a.command == "value":
        lines = sys.stdin.buffer.read().split(b"\n")
        return values(config.root().resolve(), lines[:-1] if lines[-1] == b"" else lines)
    from studykit.overview_page import render_html, render_sources, typed_lines
    root = config.root().resolve()
    try:
        model = resolve(root, a.claude, tuple(a.forbid), draw=a.draw or a.command != "check")
        if a.command == "confirm":
            confirm(root, model, a.section)
            print(f"recorded that the project's owner has checked the wording of section {a.section}")
            return 0
        if a.command == "build":
            (root / PAGE).write_text(render_html(model), encoding="utf-8")
            (root / SOURCES).write_text(render_sources(model), encoding="utf-8")
            print(f"wrote {PAGE} and {SOURCES}")
    except OverviewError as e:
        if a.command != "confirm":
            for line in e.coverage:
                print(line.printed_line())
            if e.typed is not None:
                print(*typed_lines(e.typed, e.terms), sep="\n")
            for line in word_lines(e.words, e.cap):
                print(line)
        print(e, file=sys.stderr)
        return 1
    for line in model.coverage:
        print(line.printed_line())
    if a.command != "confirm":
        print(*typed_lines(model.typed, model.terms), *word_lines(model.words, model.cap), sep="\n")
    for s in model.sections:
        if s.marks:
            print(f"check the wording: section {s.id}: {', '.join(s.marks)}")
    return 0
