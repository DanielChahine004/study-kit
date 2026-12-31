"""What a study's result records: the command that made it, what it read, and whether it is out of date.

Every function takes the project's root as an argument. A study's step tools import what they use:

    from studykit.provenance import made_by, stamp, stale
    json.dump({**stamp([ROOT / "runs" / "ref" / "result.json"], ROOT, command), "value": v}, f)

and its study.py keeps what is its own (which files a command writes, extra reasons to rerun):

    def stale_outputs(cmd):
        return stale(outputs(cmd), cmd, HERE)
"""
import hashlib
import json
import os
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import NewType, TypedDict

Command = NewType("Command", str)          # a command line as study.py writes it: script relative to the root, arguments
ProjectPath = NewType("ProjectPath", str)  # a file's path relative to the project's root, "/" between its parts
Sha256 = NewType("Sha256", str)
StrPath = str | os.PathLike[str]

MAX_HASHED_BYTES = 50 * 2**20              # larger inputs are not hashed


class Stamp(TypedDict):
    command: str
    inputs: dict[ProjectPath, str | None]          # the command each input records
    input_sha256: dict[ProjectPath, Sha256]        # of each input that could be hashed


def made_by(path: StrPath, root: StrPath) -> Command | None:
    """The command a JSON output records, or None where the file is missing, unreadable or records none.

    Reads "command", and the older form "argv" (sys.argv as a list, its first entry the script path as invoked),
    whose script is written relative to `root` where it lies inside it.
    """
    try:
        record = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(record, dict):
        return None
    if isinstance(record.get("command"), str):
        return Command(record["command"])
    argv = record.get("argv")
    if not isinstance(argv, list) or not argv:
        return None
    script, top = Path(argv[0]), Path(root).resolve()
    if script.is_absolute() and script.resolve().is_relative_to(top):
        script = script.resolve().relative_to(top)
    return Command(" ".join([script.as_posix(), *map(str, argv[1:])]))


def file_sha256(path: StrPath) -> Sha256 | None:
    """sha256 of a file, or of a folder's result.json; None when there is none, it cannot be read or it is over
    MAX_HASHED_BYTES."""
    p = Path(path)
    p = p / "result.json" if p.is_dir() else p
    try:
        if p.stat().st_size > MAX_HASHED_BYTES:
            return None
        return Sha256(hashlib.sha256(p.read_bytes()).hexdigest())
    except OSError:
        return None


def stamp(reads: Iterable[StrPath], root: StrPath, command: str) -> Stamp:
    """{"command", "inputs", "input_sha256"} for a tool's own output: its command, the command each file it read
    records and the sha256 of each. Name the record of a run (its result.json), not a large data file beside it.

    An input is recorded by its path under `root` as written: a symlink inside the project is not followed, so data
    kept elsewhere and linked in is recorded by its path here. ValueError for a path outside `root`.
    """
    top = Path(os.path.abspath(root))
    named = {ProjectPath(Path(os.path.abspath(p)).relative_to(top).as_posix()): p for p in reads}
    hashes = {name: file_sha256(p) for name, p in named.items()}
    return {"command": command, "inputs": {name: made_by(p, root) for name, p in named.items()},
            "input_sha256": {name: h for name, h in hashes.items() if h}}


def stale(outputs: Iterable[Path], command: str, root: StrPath, *,
          accepts: Callable[[Path, str], bool] | None = None,
          check: Callable[[Path], str | None] | None = None) -> list[tuple[Path, str]]:
    """The outputs of `command` that exist but are out of date: [(path, why)]. Only .json outputs are judged.

    One is out of date when it is not readable JSON; when the command it records differs from `command` (unless it
    lists `command` in "commands", as a file filled by several commands does); when an input it records has since
    been remade by another command, or is gone; or when an input's content differs from its recorded sha256. An
    output that records no command is taken as current.

    What is particular to a study comes in as arguments. `accepts(path, command)` says that an output recording
    another command is nevertheless this one's (its inputs are still checked). `check(path)` returns a further
    reason, or None, for an output nothing else has faulted.
    """
    found = []
    for p in outputs:
        if p.suffix != ".json" or not p.exists():
            continue
        why = _why(p, command, Path(root), accepts) or (check(p) if check else None)
        if why:
            found.append((p, why))
    return found


def _why(p: Path, command: str, root: Path, accepts: Callable[[Path, str], bool] | None) -> str | None:
    """`stale`'s reason from what the record itself says, or None."""
    try:
        record = json.loads(p.read_text(encoding="utf-8"))
    except ValueError as e:
        return f"not readable JSON: {e}"
    record = record if isinstance(record, dict) else {}        # a bare list of rows records nothing
    made = made_by(p, root)
    several = [c.split() for c in record.get("commands") or []]
    if made is not None and made.split() != command.split() and command.split() not in several:
        if not (accepts and accepts(p, command)):
            return f"made by `{made}`"
    hashes = record.get("input_sha256") or {}
    for name, was in (record.get("inputs") or {}).items():
        source = root / name
        # an input recorded with no command and remade since by one counts as remade
        now = made_by(source, root) if source.exists() else None if was is None else "(gone)"
        if now != was:
            return f"input {name} remade by `{now}`"
        if hashes.get(name) and source.exists() and file_sha256(source) not in (hashes[name], None):
            return f"input {name} remade with the same command but other content"
    return None
