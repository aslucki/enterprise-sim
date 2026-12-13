"""Stretches of time in which a line is not simulated here but run elsewhere, such as in 3D, and what it made.

They are inputs to a run, like the scenario: replaying the history needs them, so they are stored beside its log.
"""

import json
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path


@dataclass(frozen=True)
class Handover:
    line: str
    start: datetime
    end: datetime
    good: int  # units the other side made
    bad: int


def read(path: Path) -> list[Handover]:
    if not path.exists():
        return []
    rows = json.loads(path.read_text())
    stamp = datetime.fromisoformat
    return [Handover(**row | {"start": stamp(row["start"]), "end": stamp(row["end"])}) for row in rows]


def record(path: Path, handover: Handover) -> None:
    earlier = read(path)
    if any(h.line == handover.line and h.end > handover.start for h in earlier):
        raise ValueError("a handover can only follow the earlier ones of its line")
    rows = [asdict(h) for h in [*earlier, handover]]
    path.write_text(json.dumps(rows, indent=1, default=lambda moment: f"{moment:%Y-%m-%dT%H:%M:%S}") + "\n")
