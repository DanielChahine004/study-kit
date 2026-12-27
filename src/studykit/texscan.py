r"""A reader of citations in LaTeX source, for the paper store's checks and `references --adopt`.

It reads every command whose name holds "cite" (\citep, \Citep, \textcite, \parencites, \volcite,
\nocite ...), and \claim and \claim*, with their keys' positions, so the same reading finds a key
and rewrites it. What it cannot read in such a command (a key given by a macro or an argument, a
command with no braces) it reports. Comments, verbatim text and the insides of \url are blanked
first, so a % there is no comment.

It does not claim to see every citation: LaTeX can cite through commands it does not know
(\textcquote, \bibentry, a class's own macro). The guarantee rests elsewhere (studykit.storerefs):
every entry of a writeup's .bib is held to the store, so whatever cites a key gets a store key or
an undefined citation, which the build test fails on; and the build's .aux names every key it
cited, each of which this reader must have found.
"""
from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass, field

# commands whose name holds "cite" and that take no citation key
NOT_CITES = {"citestyle", "setcitestyle", "citetext", "citeindex", "citeindextrue", "citeindexfalse", "citereset",
             "citesetup", "newcites", "citeform", "citeleft", "citeright", "citepunct", "citedash", "citeorder", "citesort",
             "declarecitecommand", "declareautocitecommand", "executecitestyle", "ateverycite", "ateverycitekey",
             "bstctlcite"}            # IEEEtran's switches, kept in an entry that is no work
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
TYPED = re.compile(r"\\bibitem(?![a-zA-Z@])(?=\s*[\[{])|\\begin\s*\{thebibliography\}")
WRITES_BIB = re.compile(r"\\begin\s*\{filecontents\*?\}\s*(?:\[[^]]*\])?\s*\{([^{}]*\.bib)\}")


@dataclass(frozen=True)
class Use:
    """One key where the source cites it: text[start:end]."""
    start: int
    end: int
    key: str
    claim: bool = False   # named by \claim or \claim*


@dataclass
class Scan:
    uses: list[Use] = field(default_factory=list)
    unread: list[tuple[int, str]] = field(default_factory=list)   # (offset, why)
    inputs: list[tuple[int, str, bool]] = field(default_factory=list)  # (offset, file it reads, must exist)
    bibs: list[tuple[int, str]] = field(default_factory=list)     # (offset, bibliography file it names)
    packages: list[str] = field(default_factory=list)             # .sty and .cls files it loads
    typed: list[int] = field(default_factory=list)                # offsets of \bibitem and thebibliography
    writes: list[tuple[int, str]] = field(default_factory=list)   # (offset, .bib file a filecontents writes)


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


def uncomment(text: str) -> str:
    """The source with only its comments blanked (% to the line's end, comment environments), offsets unchanged."""
    out, pos = list(text), 0
    while (m := HIDDEN.search(text, pos)):
        if m.group("url"):
            pos = _closing(text, m.end() - 1) or m.end()
            continue
        if m.group("comment") or m.group("env") and m.group(2) == "comment":
            out[m.start():m.end()] = [c if c == "\n" else " " for c in m.group()]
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
        if len(key) > 1 and key.startswith("*"):       # REVTeX's merged reference: the key follows the star
            key = key[1:].lstrip()
        if key and not KEY.fullmatch(key):
            scan.unread.append((pos, f"cannot read the key {key!r}"))
        elif key:
            start = pos + word.index(key)
            scan.uses.append(Use(start, start + len(key), key, claim))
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


def _volcite(text: str, i: int, name: str, at: int, scan: Scan) -> None:
    """\\volcite[pre]{volume}[pages]{key}: the key is the last brace group; \\volcites repeats the four."""
    i += text[i:i + 1] == "*"
    found = False
    while True:
        groups = 0
        while groups < 2:
            i = _space(text, i)
            if text[i:i + 1] in ("[", "("):
                end = _closing(text, i)
                if not end:
                    break
                i = end
                continue
            group = _group(text, i)
            if not group:
                break
            groups, i = groups + 1, group[1] + 1
        if groups < 2:
            break
        _keys(text, *group, scan, False)
        found = True
        if not name.lower().endswith("s"):
            return
    if not found:
        scan.unread.append((at, f"cannot read the key of \\{name}"))


def _input(text: str, i: int, name: str, at: int, scan: Scan) -> None:
    """The file a command reads."""
    if name in IMPORTS:
        i += text[i:i + 1] == "*"
        folder = _group(text, i)
        file = _group(text, folder[1] + 1) if folder else None
        target = text[slice(*folder)].strip().rstrip("/") + "/" + text[slice(*file)].strip() if file else None
    else:
        group = _group(text, i)
        bare = None if group else re.compile(r'"[^"\n]*"|[^\s{}\\]+').match(text, _space(text, i))
        target = text[slice(*group)].strip() if group else bare.group() if bare else None
    target = target.replace('"', "") if target else target
    if target is None or "#" in target or "\\" in target:
        scan.unread.append((at, f"cannot read which file \\{name} reads"))
    else:
        scan.inputs.append((at, target, name != "InputIfFileExists"))


def arguments(source: str) -> Iterator[tuple[int, str]]:
    """(offset, inside) of every braced or bracketed argument of a command, verbatim text, comments and
    URLs aside: the places a key can be written."""
    text = mask(source)
    for m in COMMAND.finditer(text):
        i = m.end() + (text[m.end():m.end() + 1] == "*")
        while True:
            j = _space(text, i)
            if text[j:j + 1] not in ("{", "[") or text.count("\n", i, j) > 1:
                break
            end = _closing(text, j)
            if not end:
                break
            yield j + 1, text[j + 1:end - 1]
            i = end


def scan(source: str) -> Scan:
    """Every key the source cites or claims, the files and bibliographies it names, and what could not be read."""
    text, out = mask(source), Scan()
    for m in TYPED.finditer(text):
        before = text[max(0, m.start() - 80):m.start()]
        if not (DEFINING.search(before) or ALIASED.search(before)):
            out.typed.append(m.start())
    out.writes = [(m.start(), m.group(1).strip()) for m in WRITES_BIB.finditer(text)]
    named = {"bibliography", "addbibresource", "nobibliography"}
    for m in re.finditer(r"\\newcites\s*\{([^{}]*)\}", text):          # multibib: \bibliography<suffix>
        named |= {"bibliography" + s.strip() for s in m.group(1).split(",")}
    for m in COMMAND.finditer(text):
        name, at, low = m.group(1), m.start(), m.group(1).lower()
        cite = name == "claim" or "cite" in low.replace("excit", "") and low not in NOT_CITES
        reads = name in INPUTS or name in IMPORTS
        loads = name in ("usepackage", "RequirePackage", "documentclass", "LoadClass")
        if not (cite or reads or loads or name in named):
            continue
        before = text[max(0, at - 80):at]
        alias = ALIASED.search(before)
        if alias:
            if cite and "cite" not in alias.group(1).lower():
                out.unread.append((at, f"\\{name} is given the name \\{alias.group(1)}, whose uses cannot be read"))
            continue
        if DEFINING.search(before):
            continue
        if cite and low.rstrip("s").endswith("volcite"):
            _volcite(text, m.end(), name, at, out)
        elif cite:
            _cite(text, m.end(), name, at, out)
        elif reads:
            _input(text, m.end(), name, at, out)
        else:
            i = m.end()
            if text[_space(text, i):_space(text, i) + 1] == "[":
                i = _closing(text, _space(text, i)) or i
            group = _group(text, i)
            if group:
                words = [w.strip() for w in text[slice(*group)].split(",") if w.strip()]
                if loads:
                    ext = ".cls" if name in ("documentclass", "LoadClass") else ".sty"
                    out.packages += [w + ext for w in words]
                else:
                    out.bibs += [(at, w) for w in words]
    return out
