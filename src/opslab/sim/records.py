"""What the company's systems say, as opposed to what is so.

People decide on these records. In a booked run they are read from ERPNext, where anyone may have changed them,
and every reading is kept so that the run can be replayed. Without ERPNext the world's own bookkeeping stands in.
"""

import json
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import date, datetime
from pathlib import Path


class Diverged(RuntimeError):
    """The replay no longer matches what was booked."""


@dataclass(frozen=True)
class OrderLine:
    order: str
    part: str
    qty: float  # still to come
    expected: date


@dataclass(frozen=True)
class Procurement:
    stock: dict[str, float]  # parts in stores
    reserved: dict[str, float]  # needed by work orders not yet started
    lines: list[OrderLine]

    def to_json(self) -> dict:
        return json.loads(json.dumps(asdict(self), default=date.isoformat))

    @classmethod
    def from_json(cls, data: dict) -> "Procurement":
        lines = [OrderLine(**line | {"expected": date.fromisoformat(line["expected"])}) for line in data["lines"]]
        return cls(data["stock"], data["reserved"], lines)


class Readings:
    """Records read from another system, each written down; a replay gets back what was read the first time."""

    def __init__(self, read: Callable[[], Procurement], path: Path | None, resume: bool = False):
        self.read, self.path = read, path
        self.earlier = []
        if path and resume and path.exists():
            self.earlier = [json.loads(line) for line in path.read_text().splitlines()]
        elif path:
            path.unlink(missing_ok=True)
        self.replayed = 0

    def __call__(self, now: datetime, replaying: bool) -> Procurement:
        """`replaying` says that the run is still within its booked history, where nothing new may be read."""
        stamp = now.isoformat(timespec="seconds")
        if self.replayed < len(self.earlier):
            reading = self.earlier[self.replayed]
            self.replayed += 1
            if reading.pop("time") != stamp:
                raise Diverged(f"replay reads the records at {stamp}, the booked run did not")
            return Procurement.from_json(reading)
        if replaying:
            raise Diverged(f"no record of what was read at {stamp}")
        records = self.read()
        if self.path:
            with self.path.open("a") as file:
                file.write(json.dumps({"time": stamp} | records.to_json()) + "\n")
        return records
