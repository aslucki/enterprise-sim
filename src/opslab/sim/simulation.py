"""The world and the company put together and set going; the only place that knows both."""

from datetime import date, datetime, timedelta

from opslab.profile import Enterprise
from opslab.sim import interface
from opslab.sim.books import Books
from opslab.sim.company import Company
from opslab.sim.handover import Handover
from opslab.sim.interface import Only
from opslab.sim.kernel import START, Kernel
from opslab.sim.scenario import Scenario
from opslab.sim.world import World


class Simulation:
    def __init__(
        self,
        enterprise: Enterprise,
        seed: int,
        emit,
        scenario: Scenario | None = None,
        handovers: list[Handover] = (),
        records=None,
        cutover: dict[str, datetime] | None = None,
    ):
        """`records` reads the company's systems, which others can write to; without it the stand-in books do."""
        scenario = scenario or Scenario()
        self.enterprise, self.scenario, self.records = enterprise, scenario, records
        policy = scenario.policy
        self.kernel = Kernel(seed, emit, [line.id for line in enterprise.lines])
        self.world = World(enterprise, self.kernel, scenario, handovers, policy.overtime_limit, policy.extra_operators)
        self.company = Company(
            enterprise,
            self.kernel,
            policy,
            season=scenario.demand.season,
            opening_cash=scenario.finance.opening_cash,
            overdraft_limit=scenario.finance.overdraft_limit,
            customers=Only(self.world.customers, interface.Customers),
            suppliers=Only(self.world.suppliers, interface.Suppliers),
            plant=Only(self.world.plant, interface.Plant),
            people=Only(self.world.people, interface.People),
            cutover=cutover,
        )
        self.books = self.company.books = Books(enterprise, self.world, self.company)
        self.company.records = records
        self.world.connect(Only(self.company, interface.Company))
        self.company.open()
        self.started = False

    def use(self, records) -> None:
        """Have the company work from these records from now on."""
        self.records = self.company.records = records

    def run(self, last_day: date, stop: datetime | None = None) -> None:
        """Simulate to the end of `last_day`, or to `stop` if that comes first. Calling it again goes on from there."""
        if not self.started:
            self._start()
            self.started = True
        self.kernel.run(last_day, stop)

    def _start(self) -> None:
        kernel, world, company = self.kernel, self.world, self.company
        policy = self.scenario.policy
        plant, finance = world.plant, company.finance
        on_hand = {p: q for p, q in plant.finished.items() if q}
        kernel.emit("opening balances", "OPEN", "finance", cash_eur=finance.money.cash, parts=dict(plant.part_stock),
                    finished=on_hand, stock_eur=finance.stock_value())  # fmt: skip
        for name, department in world.people.extra:
            company.hr.hire(name, department)
        # The order of these matters: it decides what happens first when two things fall on the same moment.
        kernel.daily(6, company.hr.staffing, weekday=0)
        kernel.env.process(world.customers.demand())
        kernel.env.process(world.customers.enquiries())
        kernel.env.process(world.customers.price_reviews())
        # The buyer goes through the mail in the morning and in the afternoon.
        for hour in (10, 15):
            kernel.daily(hour, company.purchasing.read_mail)
        kernel.daily(11, company.purchasing.chase)
        for hour in (9, 14):
            kernel.daily(hour, company.sales.read_orders)
        kernel.daily(12, world.customers.chase)
        if "sales.orders" in company.cutover:
            for hour in (9, 14):
                kernel.daily(hour, company.sales.take_in, stream="intake")
            for hour in (12, 16):
                kernel.daily(hour, self._deliver_confirmations, stream="confirmations")
        for hour in (10, 15):
            kernel.daily(hour, company.quality.read_complaints)
        if self.records:
            # Suppliers read what the company sent them. Without other writers there is nothing they do not know.
            for hour in (12, 16):
                # Their own stream of chance: without it, having records at all would shift every time in the run.
                kernel.daily(hour, self._deliver_post, stream="post")
        if policy.expedite or policy.second_source:
            kernel.daily(8, company.purchasing.watch_supply)
        kernel.daily(5, company.planning.plan_production)
        if policy.count_every_days:
            kernel.daily(4, company.purchasing.count_stock, stream="booking")
        if "planning.release" in company.cutover:
            for hour in (7, 13):
                kernel.daily(hour, company.planning.review_drafts, stream="planner")
        # Weekly purchasing; 0 is Monday.
        kernel.daily(9, company.purchasing.purchase, weekday=0)
        for hour in (10, 15):
            kernel.daily(hour, company.logistics.ship)
        for line in plant.lines.values():
            kernel.env.process(plant.run_line(line))
        kernel.later(kernel.moment(START + timedelta(days=1), 8), finance.approve_budget)
        kernel.daily(11, finance.forecast_cash, weekday=0)
        kernel.env.process(finance.investments())
        kernel.env.process(finance.month_end())
        kernel.env.process(finance.vat_returns())
        kernel.env.process(finance.cit_advances())

    def _deliver_confirmations(self) -> None:
        """Customers open what was sent to them in answer to their orders."""
        if self.company.does("sales.orders") or not self.records:
            return
        for confirmation in self.records.confirmations(self.kernel.now):
            self.world.customers.read_confirmation(**confirmation)

    def _deliver_post(self) -> None:
        """Suppliers open what the company sent them."""
        for letter in self.records.letters(self.kernel.now):
            self.world.suppliers.receive_letter(**letter)
