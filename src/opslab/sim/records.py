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


class Systems:
    """The company's systems as the world meets them, read from somewhere that others can write to.

    Each reading is written down, and a replay gets back what was read the first time. `source` provides
    `procurement()`, `letters(until)`, `order_book()`,
    `sales_documents()`, `confirmations(until)`, `finished_stock()`, `open_quantities(order)`,
    `work_orders(draft)` and `being_made()`.
    """

    def __init__(self, source, path: Path | None, resume: bool = False, replaying: Callable[[], bool] = lambda: False):
        """`replaying` says that the run is still within its booked history, where nothing new may be read."""
        self.source, self.path, self.replaying = source, path, replaying
        self.earlier = []
        if path and resume and path.exists():
            self.earlier = [json.loads(line) for line in path.read_text().splitlines()]
        elif path:
            path.unlink(missing_ok=True)
        self.replayed = 0

    def _read(self, now: datetime, kind: str, read: Callable):
        stamp = now.isoformat(timespec="seconds")
        if self.replayed < len(self.earlier):
            reading = self.earlier[self.replayed]
            self.replayed += 1
            if (reading["time"], reading["kind"]) != (stamp, kind):
                raise Diverged(f"replay reads {kind} at {stamp}, the booked run did not")
            return reading["value"]
        if self.replaying():
            raise Diverged(f"no record of the {kind} read at {stamp}")
        value = read()
        if self.path:
            with self.path.open("a") as file:
                file.write(json.dumps({"time": stamp, "kind": kind, "value": value}) + "\n")
        return value

    def procurement(self, now: datetime) -> Procurement:
        return Procurement.from_json(self._read(now, "procurement", lambda: self.source.procurement().to_json()))

    def letters(self, now: datetime) -> list[dict]:
        """What suppliers find in their mail from the company: which order, and how it stands."""
        return self._read(now, "letters", lambda: self.source.letters(now))

    def sales(self, now: datetime) -> dict[str, list]:
        """The orders customers wait for, as the order book has them: by order, [day it is to leave, customer, their
        number, product, quantity left, price]."""
        return self._read(now, "sales", lambda: self.source.order_book())

    def sales_documents(self, now: datetime) -> list[list]:
        """Sales orders still to leave, drafts included, as someone other than the clerk may have made them:
        [order, docstatus, customer, their number, product, quantity, delivery date, price]."""
        return self._read(now, "sales documents", lambda: self.source.sales_documents())

    def confirmations(self, now: datetime) -> list[dict]:
        """What customers find in their mail from the company: for each of their numbers it speaks of, the orders
        ERPNext holds under it."""
        return self._read(now, "confirmations", lambda: self.source.confirmations(now))

    def finished_stock(self, now: datetime) -> dict[str, float]:
        """Finished goods by product, as the warehouse's stock records have them."""
        return self._read(now, "finished", lambda: self.source.finished_stock())

    def open_quantities(self, now: datetime, order: str) -> dict[str, float]:
        """What an order still asks for, as the warehouse sees it when a truck arrives."""
        return self._read(now, "gate", lambda: self.source.open_quantities(order))

    def work_orders(self, now: datetime) -> list[list]:
        """Work orders released and not yet started: [order, product, quantity, planned start]."""
        return self._read(now, "work orders", lambda: self.source.work_orders(False))

    def draft_work_orders(self, now: datetime) -> list[list]:
        """Work orders somebody has prepared and nobody has approved, in the same form."""
        return self._read(now, "draft work orders", lambda: self.source.work_orders(True))

    def being_made(self, now: datetime) -> dict[str, float]:
        """Units still to come from work orders already started, by product."""
        return self._read(now, "being made", lambda: self.source.being_made())
