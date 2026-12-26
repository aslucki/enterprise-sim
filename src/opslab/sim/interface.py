"""Where the world and the company meet (docs/adr/0001-world-and-company.md).

The documents that pass between them, what the world brings to the company, and what the company can see and do in the
world. Each side is handed the other through `Only`, so that anything not listed here is out of its reach.
"""

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Protocol


@dataclass
class SalesOrder:
    id: str
    customer: str
    product: str
    qty: int
    due: date
    price: float
    shipped: datetime | None = None
    penalised: bool = False
    quotation: str = ""
    sent: datetime | None = None
    entered: datetime | None = None  # when the customer got it confirmed; until then it only exists for the customer
    received: int = 0  # units it has accepted so far
    confirmed: dict[str, int] = field(default_factory=dict)  # units each of the company's entries stands for
    delivered: set[str] = field(default_factory=set)  # entries goods have already come against
    chased: date | None = None


@dataclass
class SalesEntry:
    """A customer's order as the company has it on record, which need not be what the customer asked for."""

    id: str  # our number for it
    po: str  # the customer's number
    customer: str
    product: str
    qty: int
    due: date  # the day the customer is understood to want it
    price: float
    shipped: bool = False


@dataclass(frozen=True)
class Receipt:
    """What a customer makes of goods that arrive: which order they were for and how late that one was."""

    order: str
    due: date
    days_late: int
    accepted: int  # units kept; anything else goes back
    complete: bool  # the customer now has everything it ordered
    returned: tuple = ()  # the lots that go back


def po_number(customer: str, order: str, written: date) -> str:
    """The customer's own number for an order: the year it was written and the tail of ours."""
    return f"{customer[1:]}{written:%y}-{order[-5:]}"


@dataclass
class WorkOrder:
    id: str
    product: str
    qty: int
    planned: datetime | None = None  # not to be started before; only known where the order was read from ERPNext


@dataclass
class Delivery:
    """Goods on their way."""

    id: str
    order: str  # the purchase order; a short delivery's remainder has its own id
    supplier: str
    quantities: dict[str, float]
    factor: float  # price against the part's list price
    promised: date
    expected: date  # the supplier's latest word
    arrival: datetime
    missing: dict[str, float] = field(default_factory=dict)  # will follow, without having been announced
    missing_days: int = 0
    expedited: bool = False
    # The date on our order, which lags behind the supplier until someone enters it. It is the company's record, kept
    # here for runs without ERPNext; only books.py reads or writes it.
    recorded: date | None = None

    def __post_init__(self):
        self.recorded = self.recorded or self.expected


@dataclass(frozen=True)
class Message:
    """A supplier's message waiting in purchasing's mailbox. The facts are what a reader who understands it would take
    from it."""

    case: str  # the delivery it is about
    order: str
    supplier: str
    kind: str
    written: datetime
    expected: date | None  # the delivery date it names
    due: date  # the first day it gets looked at
    overlooked: bool  # read, and nothing done about it


@dataclass(frozen=True)
class OrderMail:
    """A customer's purchase order, enquiry or complaint waiting in a mailbox."""

    case: str
    written: datetime
    due: date  # the first day it gets looked at
    overlooked: bool  # read, and nothing done about it
    enquiry: bool = False
    dispute: str = ""  # "correction" of a confirmation or a "shortfall" in a delivery
    entry: str = ""  # which of the company's entries a correction is about


class Company(Protocol):
    """What the world brings to the company."""

    # Mail and calls from customers
    def order_received(self, order: SalesOrder) -> None: ...
    def order_chased(self, order: SalesOrder) -> None: ...
    def order_disputed(self, order: SalesOrder, dispute: str, entry: str) -> None: ...
    def enquiry_received(self, case: str, asked: dict, speed: float) -> None: ...
    def enquiry_chased(self, case: str) -> None: ...
    def price_review_requested(self, case: str, customer: str, product: str, reduction: float, talks: int) -> None: ...
    def complaint_received(self, case: str, facts: dict, terms: dict) -> None: ...
    def complaint_chased(self, case: str) -> None: ...
    def penalty_claimed(self, amount: float) -> None: ...
    def week_started(self, monday: date) -> None: ...

    # Suppliers
    def supplier_wrote(self, case: str, supplier: str, kind: str, expected: date | None) -> None: ...
    def goods_arrived(self, delivery: Delivery) -> None: ...
    def owes(self, supplier: str) -> bool: ...

    # The shop floor
    def queued(self, line: str) -> list[WorkOrder]: ...
    def next_work(self, ready: list[WorkOrder]) -> WorkOrder: ...
    def work_started(self, work: WorkOrder) -> None: ...
    def part_missing(self, line: str, part: str, needed: float) -> None: ...
    def service_due(self, station, wear: float) -> bool: ...
    def final_detection(self) -> float: ...
    def stocked(self, work: WorkOrder, scrap: int) -> None: ...
    def work_finished(self, work: WorkOrder, used: dict, scrap: int) -> None: ...


class Customers(Protocol):
    def confirm(self, order: SalesOrder, entry: SalesEntry) -> None: ...
    def withdraw(self, order: SalesOrder, entry: str) -> None: ...
    def receive(self, entry: SalesEntry, taken: list) -> Receipt: ...
    def pay(self, entry: SalesEntry, amount: float) -> None: ...
    def contract_price(self, customer: str, product: str) -> float: ...
    def schedule_ahead(self) -> list[tuple[date, list[tuple[str, float]]]]: ...
    def acknowledge_enquiry(self, case: str) -> None: ...
    def acknowledge_complaint(self, case: str) -> None: ...
    def consider(self, case: str, price: float, lead_days: int, answered_in: int) -> None: ...
    def agree_price(self, case: str, customer: str, product: str, price: float, refused: float) -> None: ...


class Suppliers(Protocol):
    def order(self, case: str, supplier: str, quantities: dict[str, int], factor: float) -> None: ...
    def outstanding(self) -> list[tuple[str, str, str]]: ...
    def coming(self, order: str) -> list[str]: ...
    def answer(self, delivery: str) -> None: ...
    def express_offer(self, delivery: str) -> tuple[date, float] | None: ...
    def express(self, delivery: str, day: date, cost: float) -> None: ...
    def accepted(self, delivery: Delivery, quantities: dict, missing: dict) -> None: ...
    def unloaded(self, delivery: Delivery) -> None: ...
    def send_rest(self, delivery: Delivery, day: date) -> None: ...


class Plant(Protocol):
    """Goods and machines: what can be counted, moved and worked on."""

    part_stock: dict[str, float]
    finished: dict[str, float]
    in_production: dict[str, int]

    def open_stock(self, parts: dict[str, float], finished: dict[str, float]) -> None: ...
    def pick(self, product: str, qty: int) -> list | None: ...
    def restock(self, product: str, lots: tuple) -> None: ...
    def inspect(self, part: str, supplier: str, qty: float, detection: float) -> tuple[int, float]: ...
    def store(self, part: str, lot: str, qty: float, defective: float) -> None: ...
    def investigate(self, target: str, success: float) -> tuple[str, str]: ...


class People(Protocol):
    cover: dict[str, float]  # share of each department's work the people at hand can do
    departments: dict
    people: list
    extra: list

    def leavers(self): ...
    def week(self, day: date): ...
    def next_name(self) -> str: ...
    def join(self, name: str, department: str, day: date) -> float: ...


class Only:
    """One side as the other may see it: the members its contract names, and no others."""

    def __init__(self, target, contract: type):
        self._target = target
        self._names = {n for n in [*vars(contract), *getattr(contract, "__annotations__", ())] if not n.startswith("_")}
        self._contract = contract.__name__

    def __getattr__(self, name: str):
        if name not in self._names:
            raise AttributeError(f"{name!r} is not part of the {self._contract} interface")
        return getattr(self._target, name)
