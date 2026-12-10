"""The AI-disclosure check: the paragraph of a paper that discloses AI use names the model families the
repository's git history shows.

A family is a `Co-Authored-By:` name with its trailing version number removed ("Claude Fable 5.2" is the
family "Claude Fable"). Names listed in kit.toml `[disclosure] humans` are left out. Rules (`problems`):
every family with at least `[disclosure] share` (default 0.10) of the co-authored commits is named in the
paragraph, and a model named right after "mainly", "primarily", "chiefly" or "mostly" is the family with the
largest share, and that share exceeds 50%. A history that cannot be read in full is skipped, with the reason
(`unreadable`), never passed silently.
"""
import re
import subprocess
from collections import Counter
from pathlib import Path

DISCLOSES = re.compile(r"language model|AI tool", re.I)
MAINLY = re.compile(r"\b(?:mainly|primarily|chiefly|mostly)\s+((?:[A-Z][\w.-]*)(?:\s+[A-Z0-9][\w.-]*)*)")
VERSION = re.compile(r"\s+v?\d+(?:\.\d+)*$")
TRAILER = re.compile(r"^co-authored-by:\s*(.*?)\s*(?:<[^>]*>)?\s*$", re.I | re.M)


def family(name):
    return VERSION.sub("", name.strip())


def unreadable(root):
    """The reason the history of `root` cannot be read in full, or None."""
    def git(*a):
        return subprocess.run(["git", *a], cwd=root, capture_output=True, text=True)
    try:
        r = git("rev-parse", "--is-shallow-repository")
    except FileNotFoundError:
        return "git is not installed"
    if r.returncode:
        return f"{root} is not a git repository"
    if r.stdout.strip() == "true":
        return f"{root} is a shallow clone: its history is not complete"
    return None


def families(root, humans=()):
    """({family: commits}, commits with an AI co-author). A commit counts once per family."""
    why = unreadable(root)
    if why:
        raise RuntimeError(why)
    log = subprocess.run(["git", "log", "--format=%x00%B"], cwd=root, capture_output=True, text=True, check=True).stdout
    skip = {h.strip().lower() for h in humans}
    count, total = Counter(), 0
    for msg in log.split("\0")[1:]:
        fams = {family(n) for n in TRAILER.findall(msg) if n.strip().lower() not in skip}
        count.update(fams)
        total += bool(fams)
    return dict(count), total


def disclosure_paragraph(tex):
    """The blocks of `tex` (split at blank lines) that mention "language model" or "AI tool", joined; None if none."""
    hits = [b.strip() for b in re.split(r"\n\s*\n", tex) if DISCLOSES.search(b)]
    return "\n\n".join(hits) or None


def problems(paragraph, fams, total, share=0.10):
    """List of failure messages (empty: the paragraph agrees with the history). `paragraph` None: no such paragraph."""
    if not fams:
        return []
    table = "\n".join(f"    {f}: {n} commits ({100 * n / total:.0f}%)" for f, n in sorted(fams.items(), key=lambda x: -x[1]))
    head = f"co-authored commits by family ({total} commits):\n{table}"
    if paragraph is None:
        return [f"no paragraph mentions a language model or an AI tool, but the history has AI co-authors\n{head}"]
    out = []
    for f, n in sorted(fams.items(), key=lambda x: -x[1]):
        if n / total >= share and f not in paragraph:
            out.append(f"{f} has {100 * n / total:.0f}% of the co-authored commits (limit {100 * share:.0f}%) and is not named in the paragraph")
    top = max(fams, key=fams.get)
    for m in MAINLY.finditer(paragraph):
        named = family(m.group(1).rstrip(".-"))
        match = next((f for f in fams if named == f or named.startswith(f + " ")), None) or named
        if match != top:
            out.append(f"the paragraph says \"mainly {named}\", but the family with the largest share is {top} "
                       f"({100 * fams[top] / total:.0f}%)" + ("" if match in fams else f"; {named} is not in the history"))
        elif fams[top] / total <= 0.5:
            out.append(f"the paragraph says \"mainly {named}\", but its share is {100 * fams[top] / total:.0f}%, not over 50%")
    return out + [head] if out else []
