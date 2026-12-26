"""What the company decides and records. An experiment changes this package, or the policy it is run with.

It reaches the world only through what interface.py lists, and does not import it; see
docs/adr/0001-world-and-company.md.
"""

from datetime import datetime

from opslab import economics
from opslab.sim.company.finance import Accounts
from opslab.sim.company.hr import HumanResources
from opslab.sim.company.logistics import Logistics
from opslab.sim.company.planning import Planning
from opslab.sim.company.purchasing import Purchasing
from opslab.sim.company.quality import Quality
from opslab.sim.company.sales import Sales
from opslab.sim.scenario import Policy

# The processes an outside solution can take over, and what the company's people then stop doing.
PROCESSES = {
    "purchasing": "ordering parts, reading what suppliers write, chasing late orders and covering shortages",
    "planning.release": "deciding what to make and how much; they approve draft work orders instead",
    "planning.sequence": "deciding in which order a line takes its work orders",
    "sales.orders": "reading customers' orders, entering and confirming them; they approve draft sales orders instead",
}


class Company:
    def __init__(
        self,
        enterprise,
        kernel,
        policy,
        season: list[float],
        opening_cash: float | None,
        overdraft_limit: float | None,
        customers,
        suppliers,
        plant,
        people,
        cutover: dict[str, datetime] | None = None,
    ):
        """`season` is what the sales plan expects of each month. `cutover` says from when each process named in it
        is no longer done here."""
        self.enterprise, self.kernel, self.policy, self.season = enterprise, kernel, policy, season
        self.customers, self.suppliers, self.plant, self.people = customers, suppliers, plant, people
        self.cutover = cutover or {}
        self.books = None  # stands in for ERPNext
        self.records = None  # reads ERPNext, which others can write to
        self.finance = Accounts(self, opening_cash, overdraft_limit)
        self.planning = Planning(self)
        self.purchasing = Purchasing(self)
        self.sales = Sales(self)
        self.logistics = Logistics(self)
        self.quality = Quality(self)
        self.hr = HumanResources(self)

        self.order_received = self.sales.order_received
        self.order_chased = self.sales.order_chased
        self.order_disputed = self.sales.order_disputed
        self.enquiry_received = self.sales.enquiry_received
        self.enquiry_chased = self.sales.enquiry_chased
        self.price_review_requested = self.sales.price_review_requested
        self.complaint_received = self.quality.complaint_received
        self.complaint_chased = self.quality.complaint_chased
        self.penalty_claimed = self.finance.penalty_claimed
        self.week_started = self.planning.week_started
        self.supplier_wrote = self.purchasing.supplier_wrote
        self.goods_arrived = self.logistics.goods_arrived
        self.owes = self.finance.owes
        self.queued = self.planning.queued
        self.next_work = self.planning.next_work
        self.work_started = self.planning.work_started
        self.part_missing = self.purchasing.part_missing
        self.service_due = self.planning.service_due
        self.final_detection = self.quality.final_detection
        self.stocked = self.finance.scrapped
        self.work_finished = self.quality.work_finished

    def does(self, process: str) -> bool:
        """Whether the company's own people still run it."""
        return process not in self.cutover or self.kernel.now < self.cutover[process]

    def open(self) -> None:
        """The stock the company has built up before the run starts, by its own rules."""
        parts = {p.id: float(round(self.purchasing.target(p.id))) for p in self.enterprise.parts}
        finished = {p.id: self.planning.safety(p.id) for p in self.enterprise.products}
        self.plant.open_stock(parts, finished)
        # A company that keeps more than usual has paid for the difference before the run starts.
        usual = Policy()
        extra = sum((parts[p.id] - round(self.purchasing.target(p.id, usual))) * p.price for p in self.enterprise.parts)
        extra += sum(
            (finished[p.id] - self.planning.safety(p.id, usual)) * economics.material_cost(self.enterprise, p)
            for p in self.enterprise.products
        )
        self.finance.money.cash -= extra
