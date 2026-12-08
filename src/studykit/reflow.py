"""Put each prose paragraph of the manuscript on one line, as Overleaf's editor writes them.

    python -m studykit reflow                  # every paper's sections/*.tex, from kit.toml
    python -m studykit reflow paper/sections/x.tex
    python -m studykit reflow --check          # change nothing; list the files it would change, exit 1 if any

A collaborator's edit in Overleaf joins the paragraph it touches onto one
line, so in a hard-wrapped source every old line end shows as a change.
Written one line per paragraph from the start, the source comes back with
only the words that changed. Floats, math, item starts and comments are left
as they are; only a newline between two prose lines becomes a space, so the
typeset output does not change. It fails if any word would move.
"""
import pathlib
import re
import sys

from studykit import config

KEEP = {"equation", "equation*", "align", "align*", "gather", "gather*", "multline", "multline*",
        "table", "table*", "figure", "figure*", "tabular", "verbatim", "eqnarray", "array", "titlepage"}
# a line that starts its own unit, never joined onto the line before
STARTS = re.compile(r"\s*(\\(begin|end|item|section|subsection|subsubsection|paragraph|label|input|include|"
                    r"FloatBarrier|bibliography|bibliographystyle|maketitle|appendix|newpage|clearpage|\[|\])|%|$)")
# a line nothing may be joined onto
CLOSED = re.compile(r"\s*(\\(begin|end|section|subsection|subsubsection|label|input|include|"
                    r"FloatBarrier|bibliography|bibliographystyle|maketitle|appendix|newpage|clearpage|\[|\])|%)")
COMMENT = re.compile(r"(?<!\\)%")


def reflow(text):
    out, depth = [], 0
    for line in text.split("\n"):
        prev = out[-1] if out else None
        if (prev is not None and depth == 0 and prev.strip() and not COMMENT.search(prev)
                and not prev.rstrip().endswith("\\\\") and not STARTS.match(line) and not CLOSED.match(prev)):
            out[-1] = prev.rstrip() + " " + line.strip()
        else:
            out.append(line)
        code = COMMENT.split(line)[0]
        for kind, env in re.findall(r"\\(begin|end)\{([^}]*)\}", code):
            if env in KEEP:
                depth += 1 if kind == "begin" else -1
        depth += len(re.findall(r"\\\[", code)) - len(re.findall(r"\\\]", code))
    return "\n".join(out)


def default_paths(cfg=None):
    cfg = cfg or config.load()
    return [f for p in cfg["papers"] for f in sorted((cfg["root"] / config.paper_dir(p, cfg) / "sections").glob("*.tex"))]


def main(paths=None):
    paths = list(paths or [])
    if "--check" in paths:
        paths.remove("--check")
        cfg = config.load()
        from studykit.register import reflow_changes
        hits = reflow_changes([pathlib.Path(p).resolve() for p in paths] or default_paths(cfg), cfg["root"])
        for f, i, t in hits:
            print(f"{f}:{i}: would be joined to the line before: {t}")
        sys.exit(1 if hits else 0)
    for p in map(pathlib.Path, paths or default_paths()):
        text = p.read_text(encoding="utf-8")
        new = reflow(text)
        assert new.split() == text.split(), f"{p}: a word would move"
        if new != text:
            p.write_text(new, encoding="utf-8")
            print(f"{p.name}: {text.count(chr(10))} -> {new.count(chr(10))} lines")


if __name__ == "__main__":
    main(sys.argv[1:])
