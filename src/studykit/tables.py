"""What a study's tables, facts and figures share: a number as the manuscript prints it, a result file as data.

    from studykit.tables import load, num
    rows = load(RESULTS / "x.json") or []
    num(row.get("edge"))          # "--" while there is no result
"""
import json
from pathlib import Path
from typing import Any

DASH = "--"                        # what the manuscript prints for no result


def num(x: float | None, places: int = 2, dash: str = DASH) -> str:
    """`x` to `places` decimals, so prose and table cannot disagree; `dash` for no result. A value that rounds to
    zero prints without a minus sign."""
    if x is None:
        return dash
    s = f"{x:.{places}f}"
    return s.lstrip("-") if float(s) == 0 else s


def load(path: str | Path) -> Any:
    """A JSON result file as data, or None when it does not exist yet. A list result that records its command is
    stored as {"command", "inputs", "rows"} and comes back as its rows."""
    p = Path(path)
    if not p.exists():
        return None
    data = json.loads(p.read_text(encoding="utf-8"))
    return data["rows"] if isinstance(data, dict) and "command" in data and "rows" in data else data
