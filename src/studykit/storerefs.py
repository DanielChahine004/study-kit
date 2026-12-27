r"""References taken from the paper store: kit.toml `[references] source = "store"`.

    python -m studykit references --from-store   rewrite report/references.txt, report/references.json
                                                 and each writeup's references.bib for the keys it cites;
                                                 over files typed by hand it only lists what would change,
                                                 until --replace
    python -m studykit references --entry Key    print the store's entry, ready for a hand-written .bib
    python -m studykit references --adopt        one time: where a paper's key differs from the store's
                                                 key for the same DOI, rewrite it in the citations of every
                                                 .tex, .sty and .cls git tracks, and in the list and .bib

The store (studykit.sources: $PAPERSTORE, else ../thesis-papers) holds the one record of each
work: its references.bib entry and the DOI's record in records.json. An entry with a DOI becomes
a list line with that DOI, and as overrides only those of author, title, journal or booktitle,
volume, number, pages, year and version that say something other than the record (every other
printed field comes from the record); an entry with no DOI becomes overrides alone. The list and the cache are then rendered by
studykit.references, so a clone without the store renders the same bibliography offline.

Limits. The guarantee covers BibTeX and natbib papers built by the kit's build tests, with one set of
.bib files per writeup: every entry is the store's (same key and DOI; with no DOI, same title and
year), the build reads no other .bib and cites no key without an entry. Refused: a bibliography typed
into the source (\bibitem, thebibliography), a filecontents that writes a .bib, a .bib outside the
repository, a repeated field, a citation whose key cannot be read. Not checked: biblatex's
refsection and biber, multibib's and chapterbib's separate lists, a bibliography a macro builds from
parts, and, where there is no tectonic, everything only a build shows. Without a paper store nothing
is compared with it (a push says so in its log). `--adopt` runs no build.
"""
from __future__ import annotations

import json
import os
import re
import shlex
import signal
import subprocess
import sys
import tempfile
import unicodedata
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import NewType

from studykit import references as R
from studykit import sources as S
from studykit import texscan

Key = NewType("Key", str)     # a citation key
Doi = NewType("Doi", str)     # a DOI, lower case

LIST_HEADER = "# Generated from the paper store by `python -m studykit references --from-store`; never edit."
CACHE_HEADER = "Generated from the paper store by `python -m studykit references --from-store`; never edit."
FIX = "python -m studykit references --from-store"
# the order of an entry with no DOI; year last
NO_DOI_FIELDS = ("author", "title", "journal", "booktitle", "edition", "series", "volume", "number", "pages",
                 "publisher", "organization", "institution", "school", "address", "isbn", "url", "howpublished", "version")
BIBTEX_KIND = {"online": "misc", "software": "misc", "report": "techreport", "thesis": "phdthesis"}


def norm_doi(value: str) -> Doi | None:
    """A DOI as compared: lower case, without a doi.org address, a "doi:" or TeX escapes."""
    d = re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", "", value.strip().lower().replace("\\", ""))
    return Doi(d) if d else None


def url_doi(value: str) -> Doi | None:
    """The DOI of a doi.org address; None for any other."""
    value = value.strip()
    return norm_doi(value) if re.match(r"https?://(?:dx\.)?doi\.org/", value, re.I) else None


@dataclass(frozen=True)
class StoreEntry:
    """One entry of the store's references.bib."""
    key: Key
    kind: str
    fields: dict[str, str]

    @property
    def doi(self) -> Doi | None:
        """The entry's DOI, lower case: its doi field, else the DOI a doi.org address in url names."""
        return norm_doi(self.fields.get("doi", "")) or url_doi(self.fields.get("url", ""))


@dataclass(frozen=True)
class Store:
    entries: dict[Key, StoreEntry]
    records: dict[Doi, dict]

    def keys_of(self, doi: Doi) -> list[Key]:
        """The store's keys for a DOI."""
        return [k for k, e in self.entries.items() if e.doi == doi]


@dataclass(frozen=True)
class Listed:
    """One line of report/references.txt, and the record it renders from (None with no DOI)."""
    key: Key
    doi: Doi | None
    over: dict[str, str]
    record: dict | None
    note: str

    def line(self) -> str:
        """The entry as report/references.txt writes it."""
        words = [self.key, self.doi or "-", *(shlex.quote(f"{f}={v}") for f, v in self.over.items())]
        line = "  ".join(words) + (f"  # {self.note}" if self.note else "")
        if any(" #" in v for v in self.over.values()):
            sys.exit(f"{self.key}: a field holding ' #' cannot go in {R.LIST.name}; reword it in the store's references.bib")
        return line


# --- reading the store ----------------------------------------------------------------

def _close(text: str, i: int) -> int:
    """The index just past the brace that closes the one at text[i]."""
    depth = 0
    for m in re.finditer(r"\\.|[{}]", text[i:], re.S):
        depth += {"{": 1, "}": -1}.get(m.group(), 0)
        if depth == 0:
            return i + m.end()
    raise ValueError(f"a brace never closes, from {text[i:i + 60]!r}")


def parse_bib(text: str, where: str) -> list[StoreEntry]:
    """The entries of a .bib or biblatex file, whatever their layout; raises Unreadable, naming `where`
    and the entry's line, on one it cannot read whole or that gives a field twice (BibTeX refuses it)."""
    out, end = [], 0
    for m in re.finditer(r"@\s*(\w+)\s*([{(])", text):
        kind = m.group(1).lower()
        if m.start() < end or kind in ("comment", "string", "preamble"):
            continue
        at = f"{where}:{text.count(chr(10), 0, m.start()) + 1}"
        try:
            head = re.compile(r"\s*([^,\s{}]+)\s*,").match(text, m.end()) if m.group(2) == "{" else None
            if not head:
                if m.start() and text[m.start() - 1] not in " \t\r\n}":
                    continue                       # an address in running text, not an entry
                raise ValueError(f"cannot read the entry starting {text[m.start():m.start() + 60]!r}")
            end = _close(text, m.end() - 1)
            fields, i = {}, head.end()
            field = re.compile(r"[\s,]*([A-Za-z][\w.-]*)\s*=\s*")
            while (f := field.match(text, i, end - 1)):
                i, parts = f.end(), []
                while True:
                    if text[i] == "{":
                        j = _close(text, i)
                        parts.append(text[i + 1:j - 1])
                    elif text[i] == '"':
                        j = text.index('"', i + 1) + 1
                        parts.append(text[i + 1:j - 1])
                    else:
                        j = re.compile(r"[^,}#\s]*").match(text, i).end()
                        parts.append(text[i:j])
                    more = re.compile(r"\s*#\s*").match(text, j)
                    i = more.end() if more else j
                    if not more:
                        break
                if f.group(1).lower() in fields:
                    raise ValueError(f"{head.group(1)} gives the field {f.group(1).lower()} twice")
                fields[f.group(1).lower()] = " ".join("".join(parts).split())
            if text[i:end - 1].strip(" ,\t\r\n"):
                raise ValueError(f"cannot read {head.group(1)}'s entry from {text[i:i + 60]!r}")
        except (ValueError, IndexError) as e:
            why = "the entry is cut off or a quote never closes" if isinstance(e, IndexError) or "substring" in str(e) else e
            raise R.Unreadable(f"{at}: {why}, in the entry starting {text[m.start():m.start() + 40]!r}") from None
        out.append(StoreEntry(Key(head.group(1)), kind, fields))
    return out


def here() -> bool:
    """Whether there is a paper store to check against."""
    return (S.STORE / "references.bib").exists()


def load() -> Store:
    """The store's entries and records; exits where there is no store."""
    missing = [n for n in ("references.bib", "records.json") if not (S.STORE / n).exists()]
    if missing:
        sys.exit(f"no paper store at {S.STORE} (no {', '.join(missing)}): set PAPERSTORE to a checkout of the store")
    bib = S.STORE / "references.bib"
    entries = parse_bib(_read(bib), str(bib))
    keys = [e.key for e in entries]
    dup = sorted({k for k in keys if keys.count(k) > 1})
    if dup:
        sys.exit(f"the store's references.bib holds these keys twice: {dup}; `paperstore check` in {S.STORE}")
    held = S.STORE / "records.json"
    try:
        records = json.loads(_read(held))
    except json.JSONDecodeError as e:
        raise R.Unreadable(f"{held}:{e.lineno}: not valid JSON: {e.msg}") from None
    return Store({e.key: e for e in entries}, {Doi(d.lower()): c for d, c in records.items()})


# --- reading the paper ----------------------------------------------------------------

def _read(f: Path) -> str:
    """A file's text with its line endings as they are."""
    try:
        with open(f, encoding="utf-8", newline="") as h:
            return h.read()
    except UnicodeDecodeError as e:
        raise SystemExit(f"{_rel(f)} is not UTF-8 (byte {e.start}): save it as UTF-8") from None


# inputs LaTeX finds in its own installation, or writes itself
DISTRIBUTION = {"glyphtounicode", "pdfescape", "miniltx", "ltxtable", "binhex", "epsf"}
GENERATED = (".aux", ".bbl", ".toc", ".lof", ".lot", ".out")


def _at(f: Path, text: str, offset: int) -> str:
    """file:line of an offset."""
    return f"{_rel(f)}:{text.count(chr(10), 0, offset) + 1}"


def _rel(f: Path) -> str:
    """A path as messages name it."""
    return f.relative_to(R.ROOT.resolve()).as_posix() if f.is_relative_to(R.ROOT.resolve()) else str(f)


def sources_of(paper: str, changed: dict[Path, str] | None = None, every: bool = False) -> dict[Path, tuple[str, texscan.Scan]]:
    """{file: (text, scan)} of the writeup's documents, sections, chapters, every file they read and
    the .sty and .cls files of the repository they load, but not the generated sources.tex; `every` adds
    the other .tex files of its folder; `changed` stands in for files on disk. A missing \\input is
    among the scan's unread. A .sty or .cls gives the keys written in it, and nothing unread: a class's
    own macros cite through arguments, which the build's .aux covers."""
    d, out = S.pdir(paper), {}
    todo = [f.resolve() for f in S.files(paper) + (sorted(d.rglob("*.tex")) if every else [])]
    while todo:
        f = todo.pop(0)
        if f in out or f.name == "sources.tex":
            continue
        text = (changed or {}).get(f)
        text = _read(f) if text is None else text
        scan = texscan.scan(text)
        out[f] = text, scan
        package = f.suffix in (".sty", ".cls")
        for name in scan.packages:
            found = next((g for base in (d, f.parent) if (g := base / name).is_file()), None)
            if found:            # else a package of the TeX distribution
                todo.append(found.resolve())
        for at, name, needed in scan.inputs:
            names = [name] if name.endswith(".tex") else [name + ".tex", name]
            found = next((g for base in (d, f.parent) for n in names if (g := base / n).is_file()), None)
            stem = Path(name).name.removesuffix(".tex")
            if found:
                todo.append(found.resolve())
            elif needed and stem != "sources" and stem not in DISTRIBUTION and not name.endswith(GENERATED):
                scan.unread.append((at, f"reads {name}, which is not there"))
        if package:
            scan.unread.clear()
    return out


def _unread(files: dict[Path, tuple[str, texscan.Scan]]) -> list[str]:
    """file:line and why, for each citation the scanner could not read."""
    return [f"{_at(f, text, at)}: {why}" for f, (text, s) in files.items() for at, why in s.unread]


def cited_keys(paper: str) -> set[Key]:
    """The keys a writeup's source cites or claims; exits where a citation cannot be read."""
    files = sources_of(paper)
    bad = _unread(files)
    if bad:
        sys.exit("citations that cannot be read, so cannot be checked; write the key itself:\n  " + "\n  ".join(bad))
    keys = {Key(u.key) for _, s in files.values() for u in s.uses}
    if "*" in keys:
        mode = R._REF.get("source", "list")
        sys.exit(f"{paper}: \\nocite{{*}} cites no key; with [references] source = \"{mode}\", cite each key")
    return keys


def writeups() -> dict[str, Path]:
    """{writeup: its references.bib} for every writeup of kit.toml, whichever mode the repository is in."""
    return {p: S.pdir(p) / "references.bib" for p in S.PAPERS}


def bib_files(paper: str, files: dict[Path, tuple[str, texscan.Scan]]) -> list[Path]:
    """The writeup's .bib files: references.bib and any its source names. A named one that lies outside
    the repository or is not there exits: LaTeX would read entries the kit does not see."""
    d, root = S.pdir(paper), R.ROOT.resolve()
    generated = {o.resolve() for o in R.outputs().values()} if R.SOURCE == "store" else set()
    out = [f.resolve() for f in [d / "references.bib", *([R.OUT] if paper == R.PAPER and R.OUT else [])] if f.is_file()]
    for f, (text, s) in files.items():
        for at, name in s.bibs:
            name = name if name.endswith(".bib") else name + ".bib"
            found = next((g.resolve() for base in (d, f.parent) if (g := base / name).is_file()), None)
            if found is None and (d / name).resolve() in generated:
                continue
            if found is None:
                sys.exit(f"{_at(f, text, at)}: the bibliography {name} is not there")
            if not found.is_relative_to(root):
                sys.exit(f"{_at(f, text, at)}: the bibliography {name} is outside the repository; keep it inside")
            out.append(found)
    return list(dict.fromkeys(out))


def _listed_here(paper: str) -> bool:
    """Whether report/references.txt is this writeup's list."""
    return R.LIST.exists() and (R.SOURCE == "store" or R.PAPER in (None, paper))


CONTROL = "ieeetranbstctl"   # IEEEtran's entry of switches: no work


def bib_entries(paper: str, control: bool = False) -> list[tuple[Path, StoreEntry]]:
    """(file, entry) of every work in the writeup's .bib files (or with `control`, of the entries that
    are no work); exits on a key held twice."""
    out, seen = [], {}
    for f in bib_files(paper, sources_of(paper)):
        for e in parse_bib(_read(f), _rel(f)):
            if e.key.lower() in seen:
                sys.exit(f"{e.key} is in {seen[e.key.lower()]} and {_rel(f)}: the key is there twice; keep one")
            seen[e.key.lower()] = _rel(f)
            if (e.kind == CONTROL) == control:
                out.append((f, e))
    return out


def entries_of(paper: str) -> dict[Key, Doi | None]:
    """{key: DOI or None} of every entry of the writeup's .bib files and list; exits on a key held twice."""
    found: dict[Key, dict[str, Doi | None]] = {}
    for f, e in bib_entries(paper):
        found.setdefault(e.key, {})[_rel(f)] = e.doi
    if _listed_here(paper):
        for key, doi, over in R.entries():
            found.setdefault(Key(key.lstrip("\ufeff")), {})[R.LIST.name] = (
                norm_doi(doi or "") or url_doi(over.get("url", "")))
    out = {}
    for key, where in found.items():
        dois = {d for d in where.values() if d}
        if len(dois) > 1:
            sys.exit(f"one key, two DOIs; correct the wrong one first: {key}: {where}")
        out[key] = next(iter(dois), None)
    return out


def paper_dois() -> dict[Key, Doi]:
    """{the paper's key: DOI}, over every writeup."""
    out: dict[Key, Doi] = {}
    for paper in writeups():
        for key, doi in entries_of(paper).items():
            if doi and out.setdefault(key, doi) != doi:
                sys.exit(f"one key, two DOIs; correct the wrong one first: {key}: {out[key]}, {doi}")
    return out


def not_in_store(missing: list[Key], store: Store, dois: dict[Key, Doi]) -> list[str]:
    """For each cited key the store does not hold, the command that fixes it."""
    out = []
    for key in missing:
        doi = dois.get(key)
        held = store.keys_of(doi) if doi else []
        if held:
            out.append(f"{key}: the store holds {doi} as {', '.join(held)}: python -m studykit references --adopt")
        elif doi:
            out.append(f"{key}: not in the paper store: paperstore add {doi}")
        else:
            out.append(f"{key}: not in the paper store and no DOI is known here: paperstore add <DOI>, "
                       "or for a work with none, add its entry to the store's references.bib")
    return out


# --- a store entry as a list line -----------------------------------------------------

def _split_names(value: str) -> list[str]:
    """A biblatex name list split at the "and"s outside braces."""
    out, depth, last = [], 0, 0
    for m in re.finditer(r"[{}]|\s+and\s+", value):
        if m.group() in "{}":
            depth += 1 if m.group() == "{" else -1
        elif depth == 0:
            out.append(value[last:m.start()])
            last = m.end()
    return out + [value[last:]]


def bibtex_name(name: str) -> str:
    """biblatex's "family=Laan, given=Dennis J., prefix=van der" as "van der Laan, Dennis J.", which bibtex reads."""
    if not name.startswith(("family=", "given=")):
        return name
    part = dict(p.strip().split("=", 1) for p in name.split(","))
    unknown = set(part) - {"family", "given", "prefix", "suffix", "useprefix", "given-i", "family-i"}
    if unknown:
        sys.exit(f"store author {name!r}: unknown name part {sorted(unknown)}")
    family = " ".join(p for p in (part.get("prefix"), part.get("family")) if p)
    return ", ".join(p for p in (family, part.get("suffix"), part.get("given")) if p)


def _same(a: str, b: str) -> bool:
    """Whether two values say the same, markup, braces and dash length aside."""
    def norm(v: str) -> str:
        """The words of a value."""
        v = R.tex(v).replace("\\,", " ")
        v = re.sub(r"\\([&%#_])", r"\1", v).replace("{", "").replace("}", "")
        return " ".join(re.sub(r"-+", "-", v).split())
    return norm(a) == norm(b)


def _year(e: StoreEntry) -> str | None:
    """The year of an entry's date."""
    m = re.search(r"\d{4}", e.fields.get("date") or e.fields.get("year") or "")
    return m.group() if m else None


def _pages(v: str) -> str:
    """A page range with bibtex's double dash."""
    return re.sub(r"\s*(?:-+|\u2013)\s*", "--", v)


def overrides(e: StoreEntry, c: dict) -> dict[str, str]:
    """The fields of the store's entry that say something other than the DOI's record."""
    over = {}
    if "author" in e.fields:
        mine = [bibtex_name(n) for n in _split_names(e.fields["author"])]
        theirs = [R.name(a) for a in c.get("author", [])]
        if len(mine) != len(theirs) or not all(map(_same, mine, theirs)):
            if len(mine) > R.MAX_AUTHORS:
                mine = mine[:R.KEEP_AUTHORS] + ["others"]
            over["author"] = " and ".join(mine)
    if "title" in e.fields and not _same(e.fields["title"], c.get("title", "")):
        over["title"] = e.fields["title"]
    venue = {"journal-article": "journal", "proceedings-article": "booktitle", "paper-conference": "booktitle"}.get(c.get("type"))
    mine = e.fields.get("journaltitle") or e.fields.get("journal") or e.fields.get("booktitle")
    if venue and mine and not _same(mine, c.get("container-title", "")):
        over[venue] = mine
    for f, have in (("volume", c.get("volume")), ("number", c.get("issue")), ("pages", c.get("page") or c.get("article-number")),
                    ("version", c.get("version"))):
        if e.fields.get(f) and not _same(e.fields[f], str(have or "")):
            over[f] = _pages(e.fields[f]) if f == "pages" else e.fields[f]
    if _year(e) and _year(e) != str(R.year(c)):
        over["year"] = _year(e)
    return over


def listed(e: StoreEntry, store: Store) -> Listed:
    """A store entry as the line of the list that renders it."""
    note = e.fields.get("note", "")
    if norm_doi(e.fields.get("doi", "")):     # a url's DOI matches works; only the doi field renders from a record
        c = store.records.get(e.doi)
        if c is None:
            sys.exit(f"{e.key}: the store has no record of {e.doi}: run `paperstore fetch` in {S.STORE}")
        return Listed(e.key, e.doi, overrides(e, c), R.slim(c), "")
    f = dict(e.fields)
    for old, new in (("journaltitle", "journal"), ("location", "address")):
        if old in f:
            f.setdefault(new, f[old])
    if e.kind == "thesis" and "institution" in f:
        f["school"] = f.pop("institution")
    if "author" in f:
        f["author"] = " and ".join(bibtex_name(n) for n in _split_names(f["author"]))
    if "pages" in f:
        f["pages"] = _pages(f["pages"])
    over = {"type": BIBTEX_KIND.get(e.kind, e.kind), **{k: f[k] for k in NO_DOI_FIELDS if f.get(k)}}
    if not _year(e):
        sys.exit(f"{e.key}: the store's entry has no date; add it to the store's references.bib")
    over["year"] = _year(e)
    return Listed(e.key, None, over, None, note)


# --- --from-store ---------------------------------------------------------------------

@R.readable
def entry(keys: list[str]) -> None:
    """Print each key's entry as --from-store would render it."""
    if not keys:
        sys.exit("studykit references --entry: name at least one key")
    store = load()
    missing = [k for k in keys if k not in store.entries]
    if missing:
        sys.exit(f"not in the paper store ({S.STORE}): {', '.join(missing)}; paperstore add <DOI>")
    lines = [listed(store.entries[Key(k)], store) for k in keys]
    print("\n".join(R.render_one(l.key, l.doi, l.over, l.record) for l in lines), end="")


def _fields(text: str, where: str) -> dict[Key, dict[str, str]]:
    """{key: {field: printed value}} of a .bib's text, the entry's type among them."""
    return {e.key: {"type": e.kind, **e.fields} for e in parse_bib(text, where)}


def _comments(text: str, mark: str) -> list[tuple[int, str]]:
    """(line number, comment) of a hand-written file: in a list ("#") whole lines and trailing notes,
    in a .bib ("%") whole lines."""
    pattern = re.compile(r"(?:^\s*| )#(.*)" if mark == "#" else r"^\s*%(.*)")
    found = ((n, pattern.search(line)) for n, line in enumerate(text.splitlines(), 1))
    return [(n, m.group(1).strip()) for n, m in found if m and m.group(1).strip()]


def _replaced(text: str, lines: list[Listed], bibs: dict[Path, str]) -> tuple[bool, list[str], int, int]:
    """What writing `text` (the list) and `bibs` would do to the files there now: (whether any of them was
    typed by hand, one line per printed field that would change and comment that would be lost, the
    number of entries that would change, the number of comment lines lost)."""
    hand, said, entries, lost, seen = False, [], set(), 0, set()
    for out, new in bibs.items():
        if not out.exists() or not (old := _read(out)).strip():
            continue
        typed = not old.startswith(R.STORE_HEADER.split(";")[0])
        hand |= typed
        after = _fields(new, _rel(out))
        for key, was in _fields(old, _rel(out)).items():
            seen.add(key)
            now = after.get(key)
            if now is None:
                said.append(f"{key}: the entry would be removed from {_rel(out)}")
                entries.add(key)
            elif now != was:
                said += [f"{key} {f}: {was.get(f, '(none)')} -> {now.get(f, '(none)')}"
                         for f in [*was, *(f for f in now if f not in was)] if was.get(f) != now.get(f)]
                entries.add(key)
        if typed:
            gone = [f"{_rel(out)}:{n}: comment would be lost: {c}" for n, c in _comments(old, "%") if c not in new]
            said, lost = said + gone, lost + len(gone)
    if R.LIST.exists() and not (old := _read(R.LIST).lstrip("\ufeff")).startswith(LIST_HEADER):
        hand = True
        notes = {c for _, c in _comments(text, "#")}
        gone = [f"{_rel(R.LIST)}:{n}: comment would be lost: {c}" for n, c in _comments(old, "#") if c not in notes]
        said, lost = said + gone, lost + len(gone)
        new = {l.key: {"DOI": l.doi or "-", **l.over} for l in lines}
        for key, doi, over in R.entries():
            was = {"DOI": doi or "-", **over}
            if key in seen or new.get(key) == was:      # a .bib above showed what the entry prints
                continue
            now = new.get(key)
            said += [f"{key}: the entry would be removed from {_rel(R.LIST)}"] if now is None else [
                f"{key} {f}: {was.get(f, '(none)')} -> {now.get(f, '(none)')}"
                for f in [*was, *(f for f in now if f not in was)] if was.get(f) != now.get(f)]
            entries.add(key)
    return hand, list(dict.fromkeys(said)), len(entries), lost


def _n(count: int, one: str, many: str) -> str:
    """A count with its noun."""
    return f"{count} {one if count == 1 else many}"


@R.readable
def generate(replace: bool = False) -> None:
    """Write the list, the cache and each writeup's references.bib from the store; all or nothing. Over a
    list or .bib typed by hand, where anything printed or any comment would change, only with `replace`."""
    store, outputs = load(), R.outputs()
    wanted = {p: cited_keys(p) for p in outputs}
    keys = sorted(set().union(*wanted.values()), key=lambda k: (k.lower(), k))
    missing = [k for k in keys if k not in store.entries]
    if missing:
        sys.exit(f"cited but not in the paper store ({S.STORE}):\n  "
                 + "\n  ".join(not_in_store(missing, store, paper_dois())))
    lines = [listed(store.entries[k], store) for k in keys]
    text = "\n".join([LIST_HEADER, *(l.line() for l in lines)]) + "\n"
    cache = {l.doi: l.record for l in sorted((l for l in lines if l.doi), key=lambda l: l.doi)}
    entries = [(l.key, l.doi, l.over) for l in lines]
    bibs = {out: R.render(p, entries, cache) for p, out in outputs.items() if wanted[p] or out.exists()}
    body = json.dumps(cache, indent=1, ensure_ascii=False)[1:].lstrip("\n")
    hand, said, changed, lost = _replaced(text, lines, bibs)
    if hand and said and not replace:
        sys.exit("\n".join(said) + f"\n{_n(changed, 'entry', 'entries')} would change and "
                 f"{_n(lost, 'comment line', 'comment lines')} would be lost; nothing written. These files were typed "
                 "by hand: correct the store's entry and rerun, or keep the paper's wording with [references] "
                 'source = "keys", or write over them with --from-store --replace.')
    if said and hand:
        print("\n".join(said))
    R.LIST.parent.mkdir(parents=True, exist_ok=True)
    R.CACHE.parent.mkdir(parents=True, exist_ok=True)
    R.LIST.write_text(text, encoding="utf-8")
    first = '{"_generated": ' + json.dumps(CACHE_HEADER)
    R.CACHE.write_text(first + (",\n" + body if cache else "}") + "\n", encoding="utf-8")
    for out, bib in bibs.items():
        out.write_text(bib, encoding="utf-8")
        print("wrote", out.relative_to(R.ROOT))
    print(f"wrote {R.LIST.relative_to(R.ROOT)} and {R.CACHE.relative_to(R.ROOT)} ({len(lines)} entries from the store); "
          f"text changed in {_n(changed, 'entry', 'entries')}")


# --- the check ------------------------------------------------------------------------

@R.readable
def problems() -> list[str]:
    """How the paper's reference list differs from what the store gives for the keys it cites."""
    store, dois, cache = load(), paper_dois(), R.load_cache()
    mine = {Key(k): (d, o) for k, d, o in R.entries()}
    cited = set().union(*(cited_keys(p) for p in R.outputs()))
    out = not_in_store(sorted(cited - set(store.entries)), store, dois)
    for key in sorted(set(mine) - cited):
        out.append(f"{key}: listed but cited nowhere" + ("" if key in store.entries else ", and the store lacks it"))
    for key in sorted(cited & set(store.entries)):
        want = listed(store.entries[key], store)
        if key not in mine:
            out.append(f"{key}: cited but not listed")
            continue
        doi, over = mine[key]
        if (doi.lower() if doi else None) != want.doi:
            out.append(f"{key}: the list has DOI {doi}, the store {want.doi}")
        elif over != want.over:
            differ = sorted(f for f in {*over, *want.over} if over.get(f) != want.over.get(f))
            out.append(f"{key}: {', '.join(differ)} differ from the store's entry")
        elif doi and cache.get(doi.lower()) != want.record:
            out.append(f"{key}: the cached record of {doi} differs from the store's")
    return out


@R.readable
def source_problems() -> list[str]:
    """file:line of what puts references in a paper past the key check: a bibliography typed into the
    source, or a filecontents that writes a .bib."""
    out = []
    for paper in writeups():
        for f, (text, s) in sources_of(paper).items():
            out += [f"{_at(f, text, at)}: a typed bibliography is never compared with the paper store; "
                    "cite each work and use \\bibliography" for at in s.typed]
            out += [f"{_at(f, text, at)}: filecontents writes {name} at build time, past the key check; "
                    "keep the .bib as a file" for at, name in s.writes]
        if R._REF.get("source") == "keys":        # BibTeX ignores biblatex's names, as a pasted store entry has them
            for f, e in bib_entries(paper):
                out += [f"{_rel(f)}: {e.key} has {long} and no {short}, so BibTeX prints no {short}: "
                        f"python -m studykit references --entry {e.key}"
                        for long, short in (("date", "year"), ("journaltitle", "journal"))
                        if long in e.fields and short not in e.fields]
    return list(dict.fromkeys(out))


def _words(value: str) -> str:
    """A title as compared: case, accents, TeX commands, braces, punctuation and spaces dropped."""
    value = unicodedata.normalize("NFKD", re.sub(r"\\[a-zA-Z]+", "", value))
    return re.sub(r"[\W_]+", "", value.casefold())


def _differs(mine: StoreEntry, theirs: StoreEntry) -> str | None:
    """With no DOI on either side, why the paper's entry may be another work than the store's."""
    a, b = mine.fields.get("title", ""), theirs.fields.get("title", "")
    if _words(a) == _words(b) and _year(mine) == _year(theirs):
        return None
    return (f"{mine.key}: neither side gives a DOI and they differ: here {a!r} ({_year(mine)}), the store "
            f"{b!r} ({_year(theirs)}); if it is one work copy the store's title and year, else give this one its own key")


@R.readable
def key_problems() -> list[str]:
    """Keys that are not the store's: missing there, held under another key, or with another DOI here (or
    a DOI on one side only). The check of [references] source = "keys", which leaves the bibliography as
    it is written. Every entry of a writeup's .bib counts, cited or not: LaTeX resolves no other key, so
    a citation through a command the kit cannot read is a store key or undefined."""
    store, out = load(), []
    for paper in writeups():
        cited, dois = cited_keys(paper), entries_of(paper)
        works = {e.key: e for _, e in bib_entries(paper)}
        uses = [u for _, s in sources_of(paper).values() for u in s.uses]
        keys = cited | set(dois)
        out += not_in_store(sorted(keys - set(store.entries)), store, {k: d for k, d in dois.items() if d})
        for key in sorted(keys & set(store.entries)):
            want, mine = store.entries[key].doi, dois.get(key)
            # a \claim names the store's key; until --adopt, the paper's own key carries its entry
            aliased = want in dois.values() and all(u.claim for u in uses if u.key == key)
            if key in cited and key not in works and not aliased:
                out.append(f"{key}: cited, but no .bib entry of {paper} has it: "
                           f"python -m studykit references --entry {key}")
            if not want and not mine and key in works:
                out += filter(None, [_differs(works[key], store.entries[key])])
            if want == mine or key not in dois and want in dois.values():
                continue        # the entry is there under the paper's own key, which its own line reports
            if not mine:
                out.append(f"{key}: this repository gives no DOI, the store {want}")
            elif not want:
                out.append(f"{key}: this repository gives DOI {mine}, the store's entry has no DOI")
            else:
                out.append(f"{key}: this repository gives DOI {mine}, the store {want}")
    return list(dict.fromkeys(out))


AUX_CITE = re.compile(r"\\(?:citation|abx@aux@cite(?:\{\d+\})?)\{([^{}]*)\}")
# entries a class cites itself
AUX_CONTROL = re.compile(r"(?i)\*|(?:revtex|apsrev|aip)\w*control|achemso-control|biblatex-control")
AUX_BIBS = re.compile(r"\\bibdata\{([^{}]*)\}")
CLASS_BIB = re.compile(r".*(?:Notes|-blx)")   # the control .bib revtex and biblatex write beside the document


@R.readable
def build_problems(paper: str, aux: str) -> list[str]:
    """What the build (its .aux text) read or cited that the key check did not: a .bib file, a
    bibliography from no .bib, a key the scanner did not find, a key with no entry."""
    d, files = S.pdir(paper), sources_of(paper)
    checked = set(bib_files(paper, files))
    out, named = [], [n.strip() for group in AUX_BIBS.findall(aux) for n in group.split(",") if n.strip()]
    for name in named:
        f = d / (name if name.endswith(".bib") else name + ".bib")
        if not (CLASS_BIB.fullmatch(name) and not f.is_file()) and f.resolve() not in checked:
            out.append(f"{paper}: the build reads {f.name}, which the key check did not")
    if "\\bibcite{" in aux and not named:
        out.append(f"{paper}: the build has a bibliography from no .bib file, so nothing checked it")
    seen = {u.key for _, s in files.values() for u in s.uses}
    cited = {k.strip() for group in AUX_CITE.findall(aux) for k in group.split(",")}
    cited = {k[1:] if len(k) > 1 and k.startswith("*") else k for k in cited}
    control = {e.key for _, e in bib_entries(paper, control=True)}
    held = set(entries_of(paper)) if named else set()
    for k in sorted(cited - control):
        if not k or AUX_CONTROL.fullmatch(k):
            continue
        if k not in seen:
            out.append(f"{k}: cited through a command or file the scanner does not read")
        if named and k not in held:
            out.append(f"{k}: cited, but no .bib entry of {paper} has it: python -m studykit references --entry {k}")
    return out


# --- --adopt --------------------------------------------------------------------------

def renames(store: Store, entries: dict[Key, Doi | None]) -> dict[Key, Key]:
    """{one writeup's key: the store's key for the same DOI}, refused where the result would merge two keys."""
    out = {}
    for key, doi in entries.items():
        held = store.keys_of(doi) if doi else []
        if held and key not in held:
            if len(held) > 1:
                sys.exit(f"{key}: the store holds {doi} under {held}; `paperstore check` in {S.STORE}")
            out[key] = held[0]
    # a cited key with no entry is no other work: a \claim names the store's key before the .bib does
    taken = {k.lower() for k in set(entries) - set(out)}
    new = [n.lower() for n in out.values()]
    chain = sorted(f"{a} -> {b}, {b} -> {out[b]}" for a, b in out.items() if b in out)
    if chain:
        sys.exit("nothing renamed: two keys would exchange names or pass one on, so no key can be read as old or "
                 f"new afterwards: {chain}. By hand: give one of them a temporary key in its .bib entry and "
                 "every citation, run --adopt, then rename the temporary key to the store's.")
    clash = sorted(f"{a} -> {b}" for a, b in out.items() if b.lower() in taken or new.count(b.lower()) > 1)
    if clash:
        sys.exit(f"nothing renamed: the paper already uses the new key, or two keys would become one: {clash}")
    return out


BIB_KEY = re.compile(r"(@\s*\w+\s*\{\s*)([^,\s{}]+)(?=\s*,)")
BIB_REF = re.compile(r"(\b(?:crossref|xref)\s*=\s*[{\"]\s*)([^}\",\s]+)", re.I)
LIST_KEY = re.compile(r"^([ \t\ufeff]*)([^#\s\ufeff]\S*)", re.M)
# arguments that name a label, not a work
LABELS = re.compile(r"\\(?:label|ref|eqref|autoref|cref|Cref|pageref|nameref|vref|suppref|extref)\*?\s*\{[^{}]*\}|\\hyperref\s*\[[^]]*\]")
SEARCHED = (".tex", ".sty", ".cls", ".bib")
# a .bib field that names entries by key
KEY_FIELD = re.compile(r"\b(?:crossref|xref|xdata|related|entryset|ids)\s*=\s*(?:\{([^{}]*)\}|\"([^\"]*)\"|([^,}\s\"{]+))", re.I)
ITEM = re.compile(r"[^,;=]+")
NO_GIT = "git is not on PATH: treated as outside git"


def _git(*args: str) -> subprocess.CompletedProcess | None:
    """git's result in the repository, its output as bytes; None where git is not on PATH."""
    try:
        return subprocess.run(["git", *args], cwd=R.ROOT, capture_output=True)
    except FileNotFoundError:
        return None


def _repository_files() -> list[Path]:
    """Every .tex, .sty, .cls and .bib of the repository: git's tracked and untracked files (ignored ones
    aside), or without git every file outside hidden folders; the writeups' folders whole."""
    r = _git("ls-files", "-z", "--cached", "--others", "--exclude-standard")
    if r and r.returncode == 0:
        found = [R.ROOT / os.fsdecode(n) for n in r.stdout.split(b"\0") if n]
    else:
        found = [f for f in R.ROOT.rglob("*") if not any(p.startswith(".") for p in f.relative_to(R.ROOT).parts)]
    found += [f for p in writeups() for f in S.pdir(p).rglob("*")]
    return sorted({f.resolve() for f in found if f.suffix in SEARCHED and f.is_file()})


def _key_places(f: Path, text: str) -> Iterator[tuple[int, str]]:
    """(offset, word) wherever a key can be written: in a .bib an entry's key and the fields that name
    one; else each item of a command's braced or bracketed argument, labels aside. Prose is no key."""
    if f.suffix == ".bib":
        for m in BIB_KEY.finditer(text):
            yield m.start(2), m.group(2)
        groups = [(m.start(m.lastindex), m.group(m.lastindex)) for m in KEY_FIELD.finditer(text) if m.lastindex]
    else:
        groups = texscan.arguments(LABELS.sub(lambda m: re.sub(r"[^\n]", " ", m.group()), texscan.uncomment(text)))
    for start, inside in groups:
        for m in ITEM.finditer(inside):
            word = m.group().strip(" \t\r\n{}*")
            if word:
                at = start + m.start() + m.group().index(word)
                yield at, word
                if "/" in word:                      # \claim's Key/id
                    yield at, word.split("/")[0].strip()


def _old_keys_in(f: Path, text: str, olds: dict[Key, Key]) -> list[str]:
    """"file:line: old -> new" for each old key still written where a key can be."""
    return [f"{_at(f, text, at)}: {word} -> {olds[word]}" for at, word in _key_places(f, text) if word in olds] if olds else []


def _tracked_sources() -> list[Path]:
    """The .tex, .sty and .cls files git tracks in the repository; none outside git."""
    r, root = _git("ls-files", "-z", "--cached"), R.ROOT.resolve()
    if not r or r.returncode:
        return []
    found = [(R.ROOT / os.fsdecode(n)).resolve() for n in r.stdout.split(b"\0") if n]
    return [f for f in found if f.suffix in (".tex", ".sty", ".cls") and f.name != "sources.tex"
            and f.is_file() and f.is_relative_to(root)]


class Terminated(BaseException):
    """SIGTERM arrived during the write."""


def _killed_earlier() -> None:
    """Exits where a temporary file of --adopt is left over: only a kill that nothing can catch leaves one."""
    folders = {f.parent for f in _repository_files()} | {R.LIST.parent} | {S.pdir(p) for p in writeups()}
    left = sorted(_rel(t.resolve()) for d in folders for t in d.glob(".adopt-*"))
    if left:
        sys.exit("an earlier adopt was killed while writing: git checkout the paper files, delete these files, "
                 f"rerun: {', '.join(left)}")


def _write_all(changed: dict[Path, str]) -> None:
    """Write every file or none: each through a temporary file beside it, the originals put back on any error."""
    def swap(f: Path, data: bytes, mode: int) -> None:
        """f replaced by data in one step."""
        fd, tmp = tempfile.mkstemp(dir=f.parent, prefix=".adopt-")
        try:
            with os.fdopen(fd, "wb") as h:
                h.write(data)
            os.chmod(tmp, mode)
            os.replace(tmp, f)
        finally:
            Path(tmp).unlink(missing_ok=True)

    locked = [_rel(f) for f in changed if not (os.access(f, os.W_OK) and os.access(f.parent, os.W_OK))]
    if locked:
        sys.exit(f"nothing written: not writable: {', '.join(locked)}")
    before = {f: (f.read_bytes(), f.stat().st_mode & 0o7777) for f in changed}

    def stop(*_: object) -> None:
        """SIGTERM while writing."""
        raise Terminated("terminated")

    handler = signal.signal(signal.SIGTERM, stop)
    f = None
    try:
        for f, text in changed.items():
            swap(f, text.encode("utf-8"), before[f][1])
    except BaseException as e:
        for again in (signal.SIGINT, signal.SIGTERM):       # the originals go back first
            signal.signal(again, signal.SIG_IGN)
        failed = []
        for g, (data, mode) in before.items():
            try:
                if g.read_bytes() != data:
                    swap(g, data, mode)
            except OSError as why:
                failed.append(f"{_rel(g)} ({why})")
        for tmp in [t for parent in {g.parent for g in before} for t in parent.glob(".adopt-*")]:
            tmp.unlink()
        why = "interrupted" if isinstance(e, KeyboardInterrupt) else str(e) or type(e).__name__
        said = f"writing {_rel(f)} failed: {why}; " + (
            f"these could not be put back, restore them by hand: {failed}" if failed else "nothing written")
        print(" ".join(said.split()), file=sys.stderr)
        raise SystemExit(130 if isinstance(e, KeyboardInterrupt) else 143 if isinstance(e, Terminated) else 1) from None
    finally:
        signal.signal(signal.SIGTERM, handler)
        signal.signal(signal.SIGINT, signal.default_int_handler)


def _rename(text: str, names: dict[Key, Key], patterns: tuple[re.Pattern, ...]) -> str:
    """The second group of each pattern, renamed."""
    for pattern in patterns:
        text = pattern.sub(lambda m: m.group(1) + names.get(m.group(2), m.group(2)), text)
    return text


def _rename_cites(text: str, names: dict[Key, Key]) -> str:
    """The source with old keys replaced where the scanner reads a citation, nowhere else."""
    for u in sorted(texscan.scan(text).uses, key=lambda u: -u.start):
        if u.key in names:
            text = text[:u.start] + names[u.key] + text[u.end:]
    return text


@R.readable
def adopt() -> None:
    """Rewrite the paper's keys to the store's wherever the DOI is the same, and print each rename. All
    or nothing: nothing is written unless every citation can be read, no old key would be left anywhere
    and every file can be written. Then the "keys" check is run, and what remains exits non-zero. The
    build is not run: only the build check says what LaTeX cites."""
    _killed_earlier()
    store, root = load(), R.ROOT.resolve()
    entries = {p: entries_of(p) for p in writeups()}
    files = {p: sources_of(p, every=True) for p in writeups()}
    cited = {p: {Key(u.key) for _, s in files[p].values() for u in s.uses} for p in writeups()}
    names = {p: renames(store, entries[p]) for p in writeups()}

    kinds: dict[Path, tuple[str, set[str]]] = {}      # file -> (tex, bib or list; the writeups that use it)
    for p in writeups():
        for kind, found in (("tex", files[p]), ("bib", bib_files(p, files[p])),
                            ("list", [R.LIST.resolve()] if _listed_here(p) else [])):
            for f in found:
                if f.is_relative_to(root):
                    kinds.setdefault(f, (kind, set()))[1].add(p)
    for f in _tracked_sources():
        kinds.setdefault(f, ("tex", set()))
    # for a file no writeup reads: the renames every writeup agrees on
    agreed = {old: new for n in names.values() for old, new in n.items()
              if all(m.get(old, new) == new for m in names.values())
              and not any(old in entries[q] and old not in names[q] for q in names)}
    changed: dict[Path, str] = {}
    for f, (kind, users) in kinds.items():
        mine: dict[Key, Key] = {} if users else dict(agreed)
        for p in sorted(users):
            for old, new in names[p].items():
                if mine.setdefault(old, new) != new or any(old in entries[q] and old not in names[q] for q in users):
                    sys.exit(f"nothing renamed: {_rel(f)} is shared by writeups that mean different works by {old}")
        text = _read(f)
        if kind == "tex":
            after = _rename_cites(text, mine)
        else:
            after = _rename(text, mine, (LIST_KEY,) if kind == "list" else (BIB_KEY, BIB_REF))
        if after != text:
            changed[f] = after

    bad, read = [], {f for p in writeups() for f in files[p]}
    for p in writeups():
        bad += _unread(sources_of(p, changed, every=True))
    for p in writeups():          # a claim's key is the store's already: renaming it would name another work
        bad += [f"{_at(f, text, u.start)}: \\claim names the store's work {u.key}, but {p}'s entry {u.key} has the "
                f"DOI of the store's {names[p][u.key]}; correct that entry or give it its own key"
                for f, (text, s) in files[p].items() for u in s.uses
                if u.claim and u.key in names[p] and u.key in store.entries]
    for f in sorted(set(_repository_files()) | read):
        # a key a writeup keeps for its own work is no old key in the files only it uses
        users = kinds.get(f, ("", {p for p in writeups() if f in files[p]}))[1]
        keeps = {k for p in users for k in set(entries[p]) - set(names[p])}
        left_here = {old: new for n in names.values() for old, new in n.items() if old not in keeps}
        bad += _old_keys_in(f, changed[f] if f in changed else _read(f), left_here)
    if bad:
        sys.exit("nothing written; these would be left wrong or cannot be read:\n  " + "\n  ".join(dict.fromkeys(bad))
                 + "\nWrite the new key there by hand (or delete the line), then rerun python -m studykit references --adopt.")

    _write_all(changed)
    done = {old: new for n in names.values() for old, new in n.items()}
    for old, new in sorted(done.items()):
        print(f"{old} -> {new}")
    print(f"{len(done)} keys renamed to the store's" if done else "no key differs from the store's for the same DOI")
    unknown = sorted({k for p in writeups() for k in cited[p] - set(store.entries) - {"*"} if not entries[p].get(k)})
    if unknown:
        print(f"no DOI is known here for these cited keys, so they could not be matched: {', '.join(unknown)}")
    if done:
        _report_left(done)
    print("the build check was not run: adopt cannot see what LaTeX cites; run it: "
          "python -m pytest --pyargs studykit.testing -k build")
    sys.stdout.flush()
    try:
        left = source_problems() + key_problems()
    except SystemExit as e:
        left = [str(e)]
    if left:
        sys.exit(("the renames were written; still to do:\n  " if done else "nothing to rename; still to do:\n  ")
                 + "\n  ".join(left))


def _report_left(names: dict[Key, Key]) -> None:
    """Name the files of the repository that still hold an old key (generators, notes): adopt does not rewrite them."""
    args = [a for old in names for a in ("-e", old)]
    r = _git("grep", "--untracked", "-lwF", *args)
    if r is None:
        print(f"other files were not searched for old keys: {NO_GIT}")
    elif r.returncode == 0:
        found = r.stdout.decode("utf-8", "backslashreplace").splitlines()
        print("an old key is still named in (not rewritten):\n  " + "\n  ".join(found))
    elif r.returncode != 1:
        print(f"other files were not searched for old keys: git grep: {r.stderr.decode('utf-8', 'replace').strip()}")
