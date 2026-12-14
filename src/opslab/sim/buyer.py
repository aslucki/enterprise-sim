"""The purchasing person who reads what suppliers write and enters it in the company's records.

Until a message is entered, the order keeps its old date and everyone who plans from the records believes it.
"""

from dataclasses import dataclass
from datetime import date, datetime


@dataclass(frozen=True)
class Message:
    """Waiting in purchasing's mailbox. The facts are what a reader who understands it would take from it."""

    case: str  # the delivery it is about
    order: str
    supplier: str
    kind: str
    written: datetime
    expected: date | None  # the delivery date it names
    due: date  # the first day it gets looked at
    overlooked: bool  # read, and nothing done about it
