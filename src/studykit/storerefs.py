r"""References taken from the paper store: kit.toml `[references] source = "store"`.

    python -m studykit references --from-store   rewrite report/references.txt, report/references.json
                                                 and each writeup's references.bib for the keys it cites
    python -m studykit references --adopt        one time: where a paper's key differs from the store's
                                                 key for the same DOI, rewrite it in the .tex, list and .bib

The store (studykit.sources: $PAPERSTORE, else ../thesis-papers) holds the one record of each
work: its references.bib entry and the DOI's record in records.json. An entry with a DOI becomes
a list line with that DOI, and as overrides only the fields that say something other than the
record; an entry with no DOI becomes overrides alone. The list and the cache are then rendered by
studykit.references, so a clone without the store renders the same bibliography offline.
"""
from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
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
                 "publisher", "organization", "institution", "school", "address", "isbn", "url", "howpublished")
BIBTEX_KIND = {"online": "misc", "report": "techreport", "thesis": "phdthesis"}


def norm_doi(value: str) -> Doi | None:
    """A DOI as compared: lower case, without a doi.org address, a "doi:" or TeX escapes."""
    d = re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", "", value.strip().lower().replace("\\", ""))
    return Doi(d) if d else None


@dataclass(frozen=True)
class StoreEntry:
    """One entry of the store's references.bib."""
    key: Key
    kind: str
    fields: dict[str, str]

    @property
    def doi(self) -> Doi | None:
        """The entry's DOI, lower case."""
        return norm_doi(self.fields.get("doi", ""))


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
    raise ValueError(f"the store's references.bib: a brace never closes, from {text[i:i + 60]!r}")


def parse_bib(text: str) -> list[StoreEntry]:
    """The entries of a .bib or biblatex file, whatever their layout; raises on one it cannot read whole."""
    out, end = [], 0
    for m in re.finditer(r"@(\w+)\s*([{(])", text):
        kind = m.group(1).lower()
        if m.start() < end or kind in ("comment", "string", "preamble"):
            continue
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
            fields[f.group(1).lower()] = " ".join("".join(parts).split())
        if text[i:end - 1].strip(" ,\t\r\n"):
            raise ValueError(f"cannot read {head.group(1)}'s entry from {text[i:i + 60]!r}")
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
    entries = parse_bib((S.STORE / "references.bib").read_text(encoding="utf-8"))
    keys = [e.key for e in entries]
    dup = sorted({k for k in keys if keys.count(k) > 1})
    if dup:
        sys.exit(f"the store's references.bib holds these keys twice: {dup}; `paperstore check` in {S.STORE}")
    records = json.loads((S.STORE / "records.json").read_text(encoding="utf-8"))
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


def cited_keys(paper: str, star: bool = False) -> set[Key]:
    """The keys a writeup's source cites or claims; exits where a citation cannot be read."""
    files = sources_of(paper)
    bad = _unread(files)
    if bad:
        sys.exit("citations that cannot be read, so cannot be checked; write the key itself:\n  " + "\n  ".join(bad))
    keys = {Key(u.key) for _, s in files.values() for u in s.uses}
    if "*" in keys and not star:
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


def entries_of(paper: str) -> dict[Key, Doi | None]:
    """{key: DOI or None} of every entry of the writeup's .bib files and list; exits on a key held twice."""
    found: dict[Key, dict[str, Doi | None]] = {}
    seen: dict[str, str] = {}
    for f in bib_files(paper, sources_of(paper)):
        try:
            entries = parse_bib(_read(f))
        except ValueError as e:
            sys.exit(f"{_rel(f)}: {e}")
        for e in entries:
            if e.key.lower() in seen:
                sys.exit(f"{e.key} is in {seen[e.key.lower()]} and {_rel(f)}: the key is there twice; keep one")
            seen[e.key.lower()] = _rel(f)
            found.setdefault(e.key, {})[_rel(f)] = e.doi
    if _listed_here(paper):
        for key, doi, _ in R.entries():
            found.setdefault(Key(key.lstrip("\ufeff")), {})[R.LIST.name] = norm_doi(doi or "")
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
    for f, have in (("volume", c.get("volume")), ("number", c.get("issue")), ("pages", c.get("page") or c.get("article-number"))):
        if e.fields.get(f) and not _same(e.fields[f], str(have or "")):
            over[f] = _pages(e.fields[f]) if f == "pages" else e.fields[f]
    if _year(e) and _year(e) != str(R.year(c)):
        over["year"] = _year(e)
    return over


def listed(e: StoreEntry, store: Store) -> Listed:
    """A store entry as the line of the list that renders it."""
    note = e.fields.get("note", "")
    if e.doi:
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

def generate() -> None:
    """Write the list, the cache and each writeup's references.bib from the store; all or nothing."""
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
    R.LIST.parent.mkdir(parents=True, exist_ok=True)
    R.CACHE.parent.mkdir(parents=True, exist_ok=True)
    R.LIST.write_text(text, encoding="utf-8")
    first = '{"_generated": ' + json.dumps(CACHE_HEADER)
    R.CACHE.write_text(first + (",\n" + body if cache else "}") + "\n", encoding="utf-8")
    for out, bib in bibs.items():
        out.write_text(bib, encoding="utf-8")
        print("wrote", out.relative_to(R.ROOT))
    print(f"wrote {R.LIST.relative_to(R.ROOT)} and {R.CACHE.relative_to(R.ROOT)} ({len(lines)} entries from the store)")


# --- the check ------------------------------------------------------------------------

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


def key_problems(star: bool = False) -> list[str]:
    """Keys that are not the store's: missing there, held under another key, or with another DOI here (or
    a DOI on one side only). The check of [references] source = "keys", which leaves the bibliography as
    it is written. Every entry of a writeup's .bib counts, cited or not: LaTeX resolves no other key, so
    a citation through a command the kit cannot read is a store key or undefined."""
    store, out = load(), []
    for paper in writeups():
        cited, dois = cited_keys(paper, star) - {"*"}, entries_of(paper)
        keys = cited | set(dois)
        out += not_in_store(sorted(keys - set(store.entries)), store, {k: d for k, d in dois.items() if d})
        for key in sorted(keys & set(store.entries)):
            want, mine = store.entries[key].doi, dois.get(key)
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
AUX_CONTROL = re.compile(r"(?i)\*|(?:revtex|apsrev|aip)\w*control|achemso-control")   # entries a class cites itself


def build_problems(paper: str, aux: str) -> list[str]:
    """Keys the build cited (its .aux text) that the scanner did not find in the writeup's source."""
    seen = {u.key for _, s in sources_of(paper).values() for u in s.uses}
    cited = {k.strip() for group in AUX_CITE.findall(aux) for k in group.split(",")}
    return [f"{k}: cited through a command or file the scanner does not read" for k in sorted(cited - seen)
            if k and not AUX_CONTROL.fullmatch(k)]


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


BIB_KEY = re.compile(r"(@\w+\s*\{\s*)([^,\s{}]+)(?=\s*,)")
BIB_REF = re.compile(r"(\b(?:crossref|xref)\s*=\s*[{\"]\s*)([^}\",\s]+)", re.I)
LIST_KEY = re.compile(r"^([ \t\ufeff]*)([^#\s\ufeff]\S*)", re.M)
# arguments that name a label, not a work
LABELS = re.compile(r"\\(?:label|ref|eqref|autoref|cref|Cref|pageref|nameref|vref|suppref|extref)\*?\s*\{[^{}]*\}|\\hyperref\s*\[[^]]*\]")
SEARCHED = (".tex", ".sty", ".cls", ".bib")


def _repository_files() -> list[Path]:
    """Every .tex, .sty, .cls and .bib of the repository: git's tracked and untracked files (ignored ones
    aside), or without git every file outside hidden folders; the writeups' folders whole."""
    r = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                       cwd=R.ROOT, capture_output=True, text=True)
    if r.returncode == 0:
        found = [R.ROOT / n for n in r.stdout.split("\0") if n]
    else:
        found = [f for f in R.ROOT.rglob("*") if not any(p.startswith(".") for p in f.relative_to(R.ROOT).parts)]
    found += [f for p in writeups() for f in S.pdir(p).rglob("*")]
    return sorted({f.resolve() for f in found if f.suffix in SEARCHED and f.is_file()})


def _old_keys_in(f: Path, text: str, olds: set[Key]) -> list[str]:
    """file:line for each old key still written as a whole word outside comments and labels."""
    if not olds:
        return []
    if f.suffix != ".bib":
        text = LABELS.sub(lambda m: re.sub(r"[^\n]", " ", m.group()), texscan.uncomment(text))
    words = "|".join(sorted(map(re.escape, olds), key=len, reverse=True))
    return [f"{_at(f, text, m.start())}: still names {m.group()}"
            for m in re.finditer(rf"(?<![\w\-:.+/])(?:{words})(?![\w\-+]|[:.]\w)", text)]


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
    done: list[Path] = []
    try:
        for f, text in changed.items():
            swap(f, text.encode("utf-8"), before[f][1])
            done.append(f)
    except OSError as e:
        failed = []
        for g in done:
            try:
                swap(g, *before[g])
            except OSError as again:
                failed.append(f"{_rel(g)} ({again})")
        sys.exit(f"writing {_rel(f)} failed: {e}; " + (f"these could not be put back, restore them by hand: {failed}"
                                                     if failed else "nothing written"))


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


def adopt() -> None:
    """Rewrite the paper's keys to the store's wherever the DOI is the same, and print each rename. All
    or nothing: nothing is written unless every citation can be read, no old key would be left anywhere
    and every file can be written. Then the "keys" check is run, and what remains exits non-zero."""
    store, root = load(), R.ROOT.resolve()
    entries = {p: entries_of(p) for p in writeups()}
    files = {p: sources_of(p, every=True) for p in writeups()}
    cited = {p: {Key(u.key) for _, s in files[p].values() for u in s.uses} for p in writeups()}
    names = {p: renames(store, entries[p]) for p in writeups()}
    olds = {k for n in names.values() for k in n}

    kinds: dict[Path, tuple[str, set[str]]] = {}      # file -> (tex, bib or list; the writeups that use it)
    for p in writeups():
        for kind, found in (("tex", files[p]), ("bib", bib_files(p, files[p])),
                            ("list", [R.LIST.resolve()] if _listed_here(p) else [])):
            for f in found:
                if f.is_relative_to(root) and f.suffix not in (".sty", ".cls"):
                    kinds.setdefault(f, (kind, set()))[1].add(p)
    changed: dict[Path, str] = {}
    for f, (kind, users) in kinds.items():
        mine: dict[Key, Key] = {}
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
    for f in sorted(set(_repository_files()) | read):
        # a key a writeup keeps for its own work is no old key in the files only it uses
        users = kinds.get(f, ("", {p for p in writeups() if f in files[p]}))[1]
        keeps = {k for p in users for k in set(entries[p]) - set(names[p])}
        bad += _old_keys_in(f, changed[f] if f in changed else _read(f), olds - keeps)
    if bad:
        sys.exit("nothing written; these would be left wrong or cannot be read:\n  " + "\n  ".join(dict.fromkeys(bad)))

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
    sys.stdout.flush()
    left = key_problems(star=True)
    if left:
        sys.exit(("the renames were written; still to do:\n  " if done else "nothing to rename; still to do:\n  ")
                 + "\n  ".join(left))


def _report_left(names: dict[Key, Key]) -> None:
    """Name the files of the repository that still hold an old key (generators, notes): adopt does not rewrite them."""
    args = [a for old in names for a in ("-e", old)]
    r = subprocess.run(["git", "grep", "--untracked", "-lwF", *args], cwd=R.ROOT, capture_output=True, text=True)
    if r.returncode == 0:
        print("an old key is still named in (not rewritten):\n  " + "\n  ".join(r.stdout.split()))
    elif r.returncode != 1:
        print(f"other files were not searched for old keys: git grep: {r.stderr.strip()}")
