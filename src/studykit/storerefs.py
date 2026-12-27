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
import re
import shlex
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import NewType

from studykit import references as R
from studykit import sources as S

Key = NewType("Key", str)     # a citation key
Doi = NewType("Doi", str)     # a DOI, lower case

LIST_HEADER = "# Generated from the paper store by `python -m studykit references --from-store`; never edit."
CACHE_HEADER = "Generated from the paper store by `python -m studykit references --from-store`; never edit."
FIX = "python -m studykit references --from-store"
CITE = re.compile(r"(\\(?:no)?cite[a-zA-Z]*\*?(?:\[[^]]*\])*\{)([^}]*)\}")
CLAIM = re.compile(r"(\\claim\*?\{)([^}]*)\}")
INPUT = re.compile(r"\\(?:input|include)\{([^}#\\]+)\}")
# the order of an entry with no DOI; year last
NO_DOI_FIELDS = ("author", "title", "journal", "booktitle", "edition", "series", "volume", "number", "pages",
                 "publisher", "organization", "institution", "school", "address", "isbn", "url", "howpublished")
BIBTEX_KIND = {"online": "misc", "report": "techreport", "thesis": "phdthesis"}


@dataclass(frozen=True)
class StoreEntry:
    """One entry of the store's references.bib."""
    key: Key
    kind: str
    fields: dict[str, str]

    @property
    def doi(self) -> Doi | None:
        """The entry's DOI, lower case."""
        d = self.fields.get("doi", "").strip().lower()
        return Doi(d) if d else None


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
    """The entries of a biblatex file whose values are braced or quoted, as paperstore writes them."""
    out, end = [], 0
    for m in re.finditer(r"@(\w+)\s*\{\s*([^,\s{}]+)\s*,", text):
        if m.start() < end:
            continue
        end = _close(text, text.index("{", m.start()))
        fields, i = {}, m.end()
        field = re.compile(r"[\s,]*([A-Za-z][\w.-]*)\s*=\s*")
        while (f := field.match(text, i, end - 1)):
            i = f.end()
            if text[i] == "{":
                j = _close(text, i)
                value = text[i + 1:j - 1]
            elif text[i] == '"':
                j = text.index('"', i + 1) + 1
                value = text[i + 1:j - 1]
            else:
                j = re.compile(r"[^,}\s]*").match(text, i).end()
                value = text[i:j]
            fields[f.group(1).lower()] = " ".join(value.split())
            i = j
        out.append(StoreEntry(Key(m.group(2)), m.group(1).lower(), fields))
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

def cited_files(paper: str) -> list[Path]:
    """The writeup's documents, sections, chapters and every file they input, but not the generated sources.tex."""
    d = S.pdir(paper)
    todo, seen = S.files(paper), []
    while todo:
        f = todo.pop(0)
        if f in seen or f.name == "sources.tex":
            continue
        seen.append(f)
        for name in INPUT.findall(S.strip_comments(f.read_text(encoding="utf-8"))):
            g = d / (name if name.endswith(".tex") else name + ".tex")
            if g.is_file():
                todo.append(g)
    return seen


def cited_keys(paper: str) -> set[Key]:
    """The keys a writeup's source cites or claims."""
    keys = set()
    for f in cited_files(paper):
        tex = S.strip_comments(f.read_text(encoding="utf-8"))
        keys |= {k.strip() for _, group in CITE.findall(tex) for k in group.split(",")}
        keys |= {c.strip().split("/")[0] for star, group in CLAIM.findall(tex) if "*" not in star for c in group.split(",")}
    keys = {k for k in keys if k and "#" not in k and "\\" not in k}
    if "*" in keys:
        sys.exit(f"{paper}: \\nocite{{*}} cites no key; with [references] source = \"store\", cite each key")
    return {Key(k) for k in keys}


def writeups() -> dict[str, Path]:
    """{writeup: its references.bib} for every writeup of kit.toml, whichever mode the repository is in."""
    return {p: S.pdir(p) / "references.bib" for p in S.PAPERS}


def paper_dois() -> dict[Key, Doi]:
    """{the paper's key: DOI}, from the list and from each writeup's references.bib."""
    found: dict[Key, dict[str, Doi]] = {}
    if R.LIST.exists():
        for key, doi, _ in R.entries():
            if doi:
                found.setdefault(Key(key), {})[R.LIST.name] = Doi(doi.lower())
    for paper, out in writeups().items():
        for key, doi in S._bib_dois(out).items():
            found.setdefault(Key(key), {})[f"{paper}/references.bib"] = Doi(doi)
    clash = {k: v for k, v in found.items() if len(set(v.values())) > 1}
    if clash:
        sys.exit(f"one key, two DOIs; correct the wrong one first: {clash}")
    return {k: next(iter(v.values())) for k, v in found.items()}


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


def key_problems() -> list[str]:
    """Cited keys that are not the store's: missing there, held under another key, or with another DOI here.
    The check of [references] source = "keys", which leaves the bibliography as it is written."""
    store, dois = load(), paper_dois()
    cited = set().union(*(cited_keys(p) for p in S.PAPERS))
    out = not_in_store(sorted(cited - set(store.entries)), store, dois)
    for key in sorted(cited & set(store.entries)):
        want = store.entries[key].doi
        if key in dois and want and dois[key] != want:
            out.append(f"{key}: this repository gives DOI {dois[key]}, the store {want}")
    return out


# --- --adopt --------------------------------------------------------------------------

def renames(store: Store, dois: dict[Key, Doi], cited: set[Key]) -> dict[Key, Key]:
    """{the paper's key: the store's key for the same DOI}, refused where the result would merge two works."""
    out = {}
    for key, doi in dois.items():
        held = store.keys_of(doi)
        if held and key not in held:
            if len(held) > 1:
                sys.exit(f"{key}: the store holds {doi} under {held}; `paperstore check` in {S.STORE}")
            out[key] = held[0]
    taken = (set(dois) | cited) - set(out)
    new = list(out.values())
    clash = sorted({f"{a} -> {b}" for a, b in out.items() if b in taken or new.count(b) > 1})
    if clash:
        sys.exit(f"nothing renamed: the paper already uses the new key, or two keys would become one: {clash}")
    return out


def _rename_tex(text: str, names: dict[Key, Key]) -> str:
    """Old keys replaced inside \\cite and \\claim, nowhere else."""
    def group(m: re.Match) -> str:
        """One command with its keys replaced."""
        parts = []
        for part in m.group(2).split(","):
            found = re.match(r"(\s*)([^/\s]*)(.*)", part, re.S)
            parts.append(found.group(1) + names.get(found.group(2), found.group(2)) + found.group(3))
        return m.group(1) + ",".join(parts) + "}"
    return CLAIM.sub(group, CITE.sub(group, text))


def adopt() -> None:
    """Rewrite the paper's keys to the store's wherever the DOI is the same, and print each rename."""
    store, outputs = load(), writeups()
    names = renames(store, paper_dois(), set().union(*(cited_keys(p) for p in outputs)))
    if not names:
        print("no key differs from the store's for the same DOI")
        return
    edits: dict[Path, str] = {}
    for paper, bib in outputs.items():
        for f in sorted(S.pdir(paper).rglob("*.tex")):
            if f.name != "sources.tex":
                edits[f] = _rename_tex(f.read_text(encoding="utf-8"), names)
        if bib.exists():
            edits[bib] = re.sub(r"^(@\w+\{\s*)([^,\s]+)(?=\s*,)", lambda m: m.group(1) + names.get(m.group(2), m.group(2)),
                                bib.read_text(encoding="utf-8"), flags=re.M)
    if R.LIST.exists():
        edits[R.LIST] = re.sub(r"^([ \t]*)([^#\s]\S*)", lambda m: m.group(1) + names.get(m.group(2), m.group(2)),
                               R.LIST.read_text(encoding="utf-8"), flags=re.M)
    for f, text in edits.items():
        if text != f.read_text(encoding="utf-8"):
            f.write_text(text, encoding="utf-8")
    for old, new in sorted(names.items()):
        print(f"{old} -> {new}")
    print(f"{len(names)} keys renamed to the store's")
    _report_left(names)


def _report_left(names: dict[Key, Key]) -> None:
    """Name the tracked files that still hold an old key (generators, notes): adopt does not rewrite them."""
    args = [a for old in names for a in ("-e", old)]
    r = subprocess.run(["git", "grep", "-lwF", *args], cwd=R.ROOT, capture_output=True, text=True)
    if r.returncode == 0:
        print("an old key is still named in (not rewritten):\n  " + "\n  ".join(r.stdout.split()))
    elif r.returncode != 1:
        print(f"other files were not searched for old keys: git grep: {r.stderr.strip()}")
