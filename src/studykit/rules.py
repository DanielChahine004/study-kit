"""The rules shipped with this version of the kit: the core writing rules, and the agent rules
that every repository made from study-template carries in its CLAUDE.md.

The agent rules sit in the repository's file between two marker lines,

    <!-- study-kit:begin v1.10.0 sha256:0123456789ab shared rules: edit them in study-kit, not here -->
    ...
    <!-- study-kit:end -->

and `python -m studykit rules` replaces only what is between them; the repository's own text (its
Objective, its own rules) stays outside the markers and is never changed. The begin line records
the kit version and a digest of the part as written, so a part edited by hand is told from one
that is merely out of date."""
import hashlib
import re
from pathlib import Path

PATH = Path(__file__).resolve().parent / "rules" / "writing-rules.md"
AGENT = Path(__file__).resolve().parent / "rules" / "agent-rules.md"
END = "<!-- study-kit:end -->"
_PART = re.compile(r"<!-- study-kit:begin v(\S+) sha256:([0-9a-f]{12})[^\n]*-->\n(.*?)" + re.escape(END), re.S)


def core():
    return PATH.read_text()


def agent():
    return AGENT.read_text().strip() + "\n"


def _digest(body):
    return hashlib.sha256(body.encode()).hexdigest()[:12]


def part(version):
    """The marked part as this kit version writes it."""
    body = agent()
    return (f"<!-- study-kit:begin v{version} sha256:{_digest(body)} shared rules: edit them in study-kit, "
            f"not here -->\n{body}{END}")


def state(text, version):
    """'current', 'absent' (no markers), 'edited' (changed by hand since it was written) or 'outdated'."""
    m = _PART.search(text or "")
    if not m:
        return "absent"
    if _digest(m.group(3)) != m.group(2):
        return "edited"
    return "current" if m.group(0) == part(version) else "outdated"


def place(text, version):
    """(the file's new text, a notice or None). Only the marked part changes. A file without markers
    gets the part appended; a part edited by hand is overwritten, and the notice lists the lines lost."""
    new = part(version)
    s = state(text, version)
    if s == "absent":
        if not (text or "").strip():
            return new + "\n", "created with the kit's shared rules"
        return (text.rstrip("\n") + "\n\n" + new + "\n",
                "had no study-kit markers: the shared rules were appended; delete any older copy of them above the markers")
    m = _PART.search(text)
    out = text[:m.start()] + new + text[m.end():]
    if s == "edited":
        kit = set(agent().splitlines())
        lost = [line for line in m.group(3).splitlines() if line.strip() and line not in kit]
        return out, ("the shared part had been edited by hand and is overwritten; put such text outside the markers "
                     "or into study-kit. Lines dropped:\n" + "\n".join("    " + line for line in lost))
    return out, None
