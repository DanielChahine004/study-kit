r"""The one reader of citations in LaTeX source, for the paper store's checks and `references --adopt`.

It reads every command whose name holds "cite" (\citep, \Citep, \textcite, \parencites,
\nocite ...), and \claim and \claim*, with their keys' positions, so the same reading finds a key
and rewrites it. What it cannot read (a key given by a macro or an argument, a command with no
braces, \cite given a name without "cite") it reports; it never skips a citation silently.
Comments, verbatim text and the insides of \url are blanked first, so a % there is no comment.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

# commands whose name holds "cite" and that take no citation key
NOT_CITES = {"citestyle", "setcitestyle", "citetext", "citeindex", "citeindextrue", "citeindexfalse", "citereset",
             "citesetup", "citeform", "citeleft", "citeright", "citepunct", "citedash", "citeorder", "citesort",
             "declarecitecommand", "declareautocitecommand", "executecitestyle", "ateverycite", "ateverycitekey"}
INPUTS = {"input", "include", "subfile", "subfileinclude", "InputIfFileExists"}
IMPORTS = {"import", "subimport", "inputfrom", "subinputfrom", "includefrom", "subincludefrom"}
HIDDEN = re.compile(
    r"(?P<env>\\begin\{(verbatim\*?|Verbatim|lstlisting|minted|comment)\}[\s\S]*?\\end\{\2\})"
    r"|(?P<verb>\\(?:verb\*?|lstinline(?:\[[^]\n]*\])?)(?![a-zA-Z])(?P<d>[^a-zA-Z*\s{\[])[^\n]*?(?P=d))"
    r"|(?P<url>\\(?:url|nolinkurl|path|href)\s*\{)"
    r"|(?P<pair>\\[^a-zA-Z@])"
    r"|(?P<comment>%[^\n]*)")
COMMAND = re.compile(r"\\([a-zA-Z@]+)")
DEFINING = re.compile(r"\\(?:(?:(?:re)?newcommand|providecommand|DeclareRobustCommand|newrobustcmd|renewrobustcmd"
                      r"|(?:New|Renew|Provide|Declare)DocumentCommand)\*?\s*\{?|[gex]?def|let)\s*$")
ALIASED = re.compile(r"\\let\s*\\([a-zA-Z@]+)\s*=?\s*$")
KEY = re.compile(r"[^\s{}\\#~]+")


@dataclass(frozen=True)
class Use:
    """One key where the source cites it: text[start:end]."""
    start: int
    end: int
    key: str


@dataclass
class Scan:
    uses: list[Use] = field(default_factory=list)
    unread: list[tuple[int, str]] = field(default_factory=list)   # (offset, why)
    inputs: list[str] = field(default_factory=list)               # files the source reads
    bibs: list[str] = field(default_factory=list)                 # bibliography files it names


def _closing(text: str, i: int) -> int | None:
    """The index just past what closes the bracket at text[i], brackets inside braces aside; None if nothing does."""
    opening, shut = text[i], {"{": "}", "[": "]", "(": ")"}[text[i]]
    depth = braces = 0
    for j in range(i, len(text)):
        c = text[j]
        if opening != "{" and c in "{}":
            braces += 1 if c == "{" else -1
        elif not braces and c == opening:
            depth += 1
        elif not braces and c == shut:
            depth -= 1
            if not depth:
                return j + 1
    return None


def mask(text: str) -> str:
    """The source with comments, verbatim text, URLs and escaped characters blanked, offsets unchanged."""
    out, pos = list(text), 0

    def blank(a: int, b: int) -> None:
        """Spaces over text[a:b], line ends kept."""
        out[a:b] = [c if c == "\n" else " " for c in text[a:b]]

    while (m := HIDDEN.search(text, pos)):
        if m.group("url"):
            end = _closing(text, m.end() - 1) or m.end()
            blank(m.end(), max(m.end(), end - 1))
            pos = end
        else:
            blank(*m.span())
            pos = m.end()
    return "".join(out)


def _space(text: str, i: int) -> int:
    """The index of the next character that is not white space."""
    return re.compile(r"\s*").match(text, i).end()


def _group(text: str, i: int) -> tuple[int, int] | None:
    """(start, end) of the inside of the braced group at or after the white space at i; None if there is none."""
    i = _space(text, i)
    end = _closing(text, i) if text[i:i + 1] == "{" else None
    return (i + 1, end - 1) if end else None


def _keys(text: str, a: int, b: int, scan: Scan, claim: bool) -> None:
    """The comma-separated keys of text[a:b]; of a claim's Key/id, the key."""
    pos = a
    for item in text[a:b].split(","):
        word = item.split("/")[0] if claim else item
        key = word.strip()
        if key and not KEY.fullmatch(key):
            scan.unread.append((pos, f"cannot read the key {key!r}"))
        elif key:
            start = pos + word.index(key)
            scan.uses.append(Use(start, start + len(key), key))
        pos += len(item) + 1


def _cite(text: str, i: int, name: str, at: int, scan: Scan) -> None:
    """The arguments of the cite command \\name whose name ends at i."""
    claim = name == "claim"
    many = name.lower().endswith("cites")
    i += text[i:i + 1] == "*"
    found = False
    while True:
        i = _space(text, i)
        if not claim and (text[i:i + 1] == "[" or many and text[i:i + 1] == "("):
            end = _closing(text, i)
            if not end:
                break
            i = end
            continue
        group = _group(text, i)
        if not group:
            break
        _keys(text, *group, scan, claim)
        found, i = True, group[1] + 1
        if not many:
            return
    if not found:
        scan.unread.append((at, f"cannot read the keys of \\{name}"))


def _input(text: str, i: int, name: str, at: int, scan: Scan) -> None:
    """The file a command reads."""
    if name in IMPORTS:
        i += text[i:i + 1] == "*"
        folder = _group(text, i)
        file = _group(text, folder[1] + 1) if folder else None
        target = text[slice(*folder)].strip().rstrip("/") + "/" + text[slice(*file)].strip() if file else None
    else:
        group = _group(text, i)
        bare = None if group else re.compile(r"[^\s{}\\]+").match(text, _space(text, i))
        target = text[slice(*group)].strip() if group else bare.group() if bare else None
    if target is None or "#" in target or "\\" in target:
        scan.unread.append((at, f"cannot read which file \\{name} reads"))
    else:
        scan.inputs.append(target)


def scan(source: str) -> Scan:
    """Every key the source cites or claims, the files and bibliographies it names, and what could not be read."""
    text, out = mask(source), Scan()
    for m in COMMAND.finditer(text):
        name, at, low = m.group(1), m.start(), m.group(1).lower()
        cite = name == "claim" or "cite" in low.replace("excit", "") and low not in NOT_CITES
        reads = name in INPUTS or name in IMPORTS
        if not (cite or reads or name in ("bibliography", "addbibresource")):
            continue
        before = text[max(0, at - 80):at]
        alias = ALIASED.search(before)
        if alias:
            if cite and "cite" not in alias.group(1).lower():
                out.unread.append((at, f"\\{name} is given the name \\{alias.group(1)}, whose uses cannot be read"))
            continue
        if DEFINING.search(before):
            continue
        if cite:
            _cite(text, m.end(), name, at, out)
        elif reads:
            _input(text, m.end(), name, at, out)
        else:
            i = m.end()
            if text[_space(text, i):_space(text, i) + 1] == "[":
                i = _closing(text, _space(text, i)) or i
            group = _group(text, i)
            if group:
                out.bibs += [b.strip() for b in text[slice(*group)].split(",") if b.strip()]
    return out
