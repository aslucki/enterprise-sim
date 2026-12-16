"""The company and its surroundings in simulated time. Every change is reported as a dated event."""

import math
import random
from collections import Counter, deque
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta

import simpy

from opslab import economics, measure, rates
from opslab.profile import Enterprise, Line, Station
from opslab.sim import policy, problems, sales
from opslab.sim.buyer import Message
from opslab.sim.calendar import is_working_day, months, schedule, working_day_from
from opslab.sim.clerk import OrderMail
from opslab.sim.finance import Finance
from opslab.sim.handover import Handover
from opslab.sim.records import OrderLine, Procurement
from opslab.sim.scenario import Scenario
from opslab.sim.staff import OPERATORS, Staff
from opslab.sim.taxes import CIT_RATE, payroll

START = date(2026, 1, 1)
DOMESTIC_VAT = 0.23
HORIZON = 14  # weeks of demand known to the simulation in advance; the OEM shares 12 of them
SCHEDULE_WEEKS = 12
SHORTAGE_LOOKAHEAD = 45  # working days
EXPEDITE_GAP = 5  # working days a line would stand before express transport is paid for
LEVEL_WEIGHT = 0.04  # of last week's orders in the sales level: they are too lumpy to follow closely
NCR_SCRAP_SHARE = 0.03  # a work order with more scrap than this gets a nonconformity report
OPENING_LOT = "OPENING"


@dataclass
class Event:
    time: datetime
    activity: str
    case: str  # groups the events of one order, purchase, work order or month
    actor: str
    data: dict = field(default_factory=dict)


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
    entered: datetime | None = None  # when the company wrote it down; until then it only exists for the customer
    chased: date | None = None


@dataclass
class WorkOrder:
    id: str
    product: str
    qty: int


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
    recorded: date | None = None  # the date on our order, which lags behind the supplier until someone enters it

    def __post_init__(self):
        self.recorded = self.recorded or self.expected


class World:
    def __init__(
        self,
        enterprise: Enterprise,
        seed: int,
        emit,
        scenario: Scenario | None = None,
        handovers: list[Handover] = (),
        records=None,
    ):
        """`records` reads the company's systems, which others can write to; without it the world's own books do."""
        self.enterprise = enterprise
        self.records = records
        self.handovers = sorted(handovers, key=lambda h: h.start)
        self.scenario = scenario or Scenario()
        # Separate streams, so that changing one thing in an experiment does not reshuffle all the other chances.
        self.chance = {
            name: random.Random(f"{seed}-{name}")
            for name in [
                "timing",
                "demand",
                "levels",
                "forecast",
                "enquiries",
                "reviews",
                "supply",
                "payments",
                "quality",
                "complaints",
                "actions",
                "logistics",
                "mail",
                "buyer",
                "clerk",
                "post",
            ]
        } | {line.id: random.Random(f"{seed}-{line.id}") for line in enterprise.lines}
        self.emit_event = emit
        self.env = simpy.Environment()
        self.products = {p.id: p for p in enterprise.products}
        self.parts = {p.id: p for p in enterprise.parts}
        self.suppliers = {s.id: s for s in enterprise.suppliers}
        self.customers = {c.id: c for c in enterprise.customers}
        self.lines = {line.id: line for line in enterprise.lines}
        self.segment = {p: c.segment for c in enterprise.customers for p in c.demand}

        annual = economics.demand(enterprise)
        working_days = enterprise.company.working_days_per_year
        self.daily_demand = {p: annual[p] / working_days for p in self.products}
        self.daily_use = Counter()
        for product in enterprise.products:
            for part, qty in product.bom.items():
                self.daily_use[part] += qty * self.daily_demand[product.id]
        # Running minutes since each station was last serviced. A new year does not start with a fresh plant.
        self.wear = {
            s.id: self.chance[line.id].uniform(0, s.service_every * 60)
            for line in enterprise.lines
            for s in line.stations
        }
        production = self.scenario.production
        self.performance = (measure.stored() if production.use_measurements else {}) | production.performance
        self.penalties_due = 0.0
        # Domestic VAT by month of invoice. Reverse-charged VAT on imports cancels itself out and never costs cash.
        # Estimated taxable profit by month, EUR; ERPNext computes the tax itself from its own ledger.
        self.profit: Counter = Counter()
        self.published_rates = rates.load()
        self.output_vat: Counter = Counter()
        self.input_vat: Counter = Counter()

        self.schedule: list[tuple[date, Counter]] = []  # what the company expects in the weeks ahead
        self.part_stock = {p: float(round(self.target(p))) for p in self.parts}
        self.finished = {p: self._safety(p) for p in self.products}
        # First in, first out: [lot, quantity, share of it that is defective]. The lot of a part is the purchase
        # it came with, the lot of a product the work order that made it.
        self.part_lots = {p: deque([[OPENING_LOT, q, 0.0]]) for p, q in self.part_stock.items()}
        self.finished_lots = {p: deque([[OPENING_LOT, q, 0.0]] if q else []) for p, q in self.finished.items()}
        self.suspects: dict[str, list[tuple[str, str]]] = {}  # work order: (part, lot) that carried defects
        quality = self.scenario.quality
        self.problems = {
            line.id: problems.history(seed, line.id, quality.line_problems, quality.line_problem_scrap,
                                      quality.problem_days, START, tuple(s.id for s in line.stations))
            for line in enterprise.lines
        } | {
            s: problems.history(seed, s, quality.supplier_problems, (quality.supplier_problem_lots,) * 2,
                                quality.problem_days, START)
            for s in self.suppliers
        }  # fmt: skip
        self.engineers = simpy.PriorityResource(self.env, self.scenario.policy.quality_engineers)
        self.investigated: set[str] = set()  # lines and suppliers with a corrective action asked for and not closed
        # Contract prices and volumes change at the yearly price reviews.
        self.prices = {(c.id, p): self.products[p].price for c in self.customers.values() for p in c.demand}
        self.volume = dict.fromkeys(self.prices, 1.0)
        self.market = {
            p: sales.market_prices(seed, p, self.scenario.sales.competitor_drift, START) for p in self.products
        }
        self.record: dict[str, deque] = {c: deque(maxlen=20) for c in self.customers}  # recent orders on time
        self.ahead: deque = deque()  # (monday, the orders that week will bring)
        self.level = dict.fromkeys(self.products, 1.0)  # demand against the plan, as observed
        self.recent = Counter()  # ordered last week by all but the OEM
        self.demand_level = dict.fromkeys(self.products, 0.0)  # how far true demand has drifted
        self.staff = Staff(
            enterprise,
            self.scenario.staff,
            self.scenario.policy.overtime_limit,
            self.scenario.policy.extra_operators,
            seed,
            START,
        )
        self.cover = dict.fromkeys((d.id for d in enterprise.departments), 1.0)  # share of each one's work done
        self.overtime_due: Counter = Counter()
        self.recruiting_due = 0.0
        cash = self.scenario.finance.opening_cash
        self.money = Finance(enterprise, enterprise.finance.opening_cash if cash is None else cash, START)
        if self.scenario.finance.overdraft_limit is not None:
            self.money.limit = self.scenario.finance.overdraft_limit
        self.open_deliveries: dict[str, Delivery] = {}
        self.unloading: dict[str, Delivery] = {}  # arrived, not yet counted into stock
        self.inbox: list[Message] = []  # what suppliers wrote and the buyer has not read yet
        self.mail_done: Counter = Counter()  # messages read, by day
        self.chased: dict[str, date] = {}  # when an overdue order was last asked about
        self.held = Counter()  # decided, not yet ordered
        self.freight_due = 0.0
        self.claims_due = 0.0
        self.sales_orders: list[SalesOrder] = []
        self.waiting_complaints: dict[str, dict] = {}  # received, not yet opened in the books
        self.quality_inbox: list[OrderMail] = []  # what customers sent quality and the engineer has not read yet
        self.short_picks: dict[str, date] = {}  # when an order's pick last found less than the records said
        self.waiting_enquiries: dict[str, dict] = {}  # asked for, not yet entered: case -> what was asked
        self.enquiry_sent: dict[str, datetime] = {}
        self.enquiry_chased: dict[str, date] = {}
        self.complaint_chased: dict[str, date] = {}
        self.orders_inbox: list[OrderMail] = []  # what customers sent and the clerk has not read yet
        self.queue: list[WorkOrder] = []
        self.in_production: dict[str, int] = Counter()
        self.busy_minutes = Counter()
        self.counts = Counter()

    # Time and events

    @property
    def now(self) -> datetime:
        return datetime.combine(START, time()) + timedelta(minutes=self.env.now)

    def until(self, moment: datetime):
        return self.env.timeout(max(0, (moment - self.now) / timedelta(minutes=1)))

    def moment(self, day: date, hour: int, spread_minutes: int = 45, stream: str = "timing") -> datetime:
        seconds = self.chance[stream].randrange(spread_minutes * 60)
        return datetime.combine(day, time(hour)) + timedelta(seconds=seconds)

    def emit(self, activity: str, case: str, actor: str, **data) -> None:
        self.money.observe(self.now.date(), activity, case, data)
        self.emit_event(Event(self.now, activity, case, actor, data))

    def next_id(self, prefix: str) -> str:
        self.counts[prefix] += 1
        return f"{prefix}-{self.counts[prefix]:05d}"

    def later(self, moment: datetime, action) -> None:
        def process():
            yield self.until(moment)
            action()

        self.env.process(process())

    def daily(self, hour: int, action, weekday: int | None = None, stream: str = "timing"):
        day = START
        while True:
            day += timedelta(days=1)
            if not is_working_day(day) or (weekday is not None and day.weekday() != weekday):
                continue
            yield self.until(self.moment(day, hour, 20, stream))
            action()

    def run(self, last_day: date, stop: datetime | None = None) -> None:
        """Simulate to the end of `last_day`, or to `stop` if that comes first."""
        self.emit("opening balances", "OPEN", "finance", cash_eur=self.money.cash, parts=dict(self.part_stock),
                  finished={p: q for p, q in self.finished.items() if q}, stock_eur=self.stock_value())  # fmt: skip
        for name, department in self.staff.extra:
            self.hire(name, department)
        self.env.process(self.daily(6, self.staffing, weekday=0))
        self.env.process(self.demand())
        self.env.process(self.enquiries())
        self.env.process(self.price_reviews())
        # The buyer goes through the mail in the morning and in the afternoon.
        for hour in (10, 15):
            self.env.process(self.daily(hour, self.read_mail))
        self.env.process(self.daily(11, self.chase))
        for hour in (9, 14):
            self.env.process(self.daily(hour, self.read_orders))
        self.env.process(self.daily(12, self.customers_chase))
        for hour in (10, 15):
            self.env.process(self.daily(hour, self.read_complaints))
        if self.records:
            # Suppliers read what the company sent them. Without other writers there is nothing they do not know.
            for hour in (12, 16):
                # Their own stream of chance: without it, having records at all would shift every time in the run.
                self.env.process(self.daily(hour, self.suppliers_read_mail, stream="post"))
        if self.scenario.policy.expedite or self.scenario.policy.second_source:
            self.env.process(self.daily(8, self.watch_supply))
        self.env.process(self.daily(5, self.plan_production))
        # Weekly purchasing; 0 is Monday.
        self.env.process(self.daily(9, self.purchase, weekday=0))
        for hour in (10, 15):
            self.env.process(self.daily(hour, self.ship))
        for line in self.lines.values():
            self.env.process(self.run_line(line))
        self.later(self.moment(START + timedelta(days=1), 8), self.approve_budget)
        self.env.process(self.daily(11, self.forecast_cash, weekday=0))
        self.env.process(self.investments())
        self.env.process(self.month_end())
        self.env.process(self.vat_returns())
        self.env.process(self.cit_advances())
        end = datetime.combine(last_day + timedelta(days=1), time())
        end = min(end, stop) if stop else end
        self.env.run(until=(end - datetime.combine(START, time())) / timedelta(minutes=1))

    # Money

    def approve_budget(self) -> None:
        # One planning rate for the whole year, as a budget has.
        rate = rates.rate_for(self.now.date(), self.published_rates)
        rows = self.money.budget(self.scenario.demand.season, rate)
        self.emit("budget approved", f"BUDGET-{START.year}", "finance", rows=rows)

    def forecast_cash(self) -> None:
        """Every Monday, the next thirteen weeks."""
        if not self.schedule:
            return
        monday = self.now.date()
        sales_ahead = [sum(qty * self.products[p].price for p, qty in wanted.items()) for _, wanted in self.schedule]
        on_order = [
            (d.recorded + timedelta(days=self.suppliers[d.supplier].payment_days),
             sum(qty * self.parts[p].price * d.factor for p, qty in d.quantities.items()))
            for d in self.open_deliveries.values()
        ]  # fmt: skip
        staff = sum(d.annual_cost * sum(p.department == d.id for p in self.staff.people)
                    for d in self.enterprise.departments)  # fmt: skip
        monthly = (staff + self.enterprise.company.other_annual_costs) / 12
        weeks = self.money.forecast(monday, sales_ahead or [0.0], on_order, monthly)
        self.emit("cash forecast", f"CF-{monday.isoformat()}", "finance", cash=round(self.money.cash, 2), weeks=weeks,
                  lowest=self.money.lowest_forecast)  # fmt: skip

    def investments(self):
        """Equipment in the year's plan is bought in its month, paid a month later."""
        waiting = []
        for year, month, _ in months(START):
            day = working_day_from(date(year, month, 8))
            yield self.until(self.moment(day, 12))
            waiting += [i for i in self.enterprise.finance.investments if i.month == month]
            for item in list(waiting):
                if self.scenario.policy.defer_investments and self.money.lowest_forecast < 0:
                    self.emit("investment postponed", self.next_id("INV"), "finance", name=item.name)
                    continue
                waiting.remove(item)
                case = self.next_id("INV")
                self.money.buy(item)
                self.emit("investment made", case, "finance", name=item.name, account=item.account, amount=item.cost)
                paid = working_day_from(self.now.date() + timedelta(days=30))
                self.later(self.moment(paid, 11), lambda c=case, a=item.cost: self.emit(
                    "investment paid", c, "finance", amount=a))  # fmt: skip

    # People

    def staffing(self) -> None:
        """Every Monday: who has left, and how much of each department's work the people at hand can do."""
        for person, days in self.staff.leavers():
            self.emit("employee left", person.name, "HR", name=person.name, department=person.department)
            day = working_day_from(self.now.date() + timedelta(days=days))
            post = person.department
            self.later(self.moment(day, 8), lambda d=post: self.hire(self.staff.next_name(), d))
        week = self.staff.week(self.now.date())
        self.cover = week.cover
        for department, cost in week.overtime_eur.items():
            self.overtime_due[department] += cost
        self.emit("staffing", f"WEEK-{self.now.date().isoformat()}", "HR", employed=week.employed,
                  present=week.present, filled={k: round(v, 3) for k, v in week.filled.items()},
                  cover={k: round(v, 3) for k, v in week.cover.items()},
                  overtime_eur=round(sum(week.overtime_eur.values()), 2))  # fmt: skip

    def hire(self, name: str, department: str) -> None:
        self.staff.join(name, department, self.now.date())
        d = self.staff.departments[department]
        self.recruiting_due += d.annual_cost * self.scenario.staff.recruitment_cost
        self.emit("employee hired", name, "HR", name=name, department=department)

    # Customers

    def demand(self):
        """Each customer orders each of its products once a week; the OEM always on Monday morning."""
        monday = START + timedelta(days=7 - START.weekday())
        upcoming, month = monday, None
        while True:
            while len(self.ahead) <= HORIZON:
                self.ahead.append((upcoming, self._draw_week(upcoming)))
                upcoming += timedelta(days=7)
            _, week = self.ahead.popleft()
            for moment, customer, product, factor, rush, lead in week:
                yield self.until(moment)
                party = self.customers[customer]
                annual, step = party.demand[product], 100 if party.segment == "oem" else 10
                factor *= self._share(party, product, monday) * (1 + self.scenario.demand.rush_extra if rush else 1)
                qty = max(step, round(annual * factor / 52 / step) * step)
                self.take_order(customer, product, qty, lead)
            monday += timedelta(days=7)
            yield self.until(datetime.combine(monday, time()))
            self._forecast(monday)
            if monday.month != month:
                month = monday.month
                self._publish_forecast(monday)

    def _publish_forecast(self, monday: date) -> None:
        items = [[product, day, round(qty)] for day, wanted in self.schedule[:SCHEDULE_WEEKS]
                 for product, qty in sorted(wanted.items())]  # fmt: skip
        self.later(
            self.moment(working_day_from(monday), 8, stream="forecast"),
            lambda: self.emit("forecast issued", self.next_id("FC"), "planning", items=items),
        )

    def _draw_week(self, monday: date) -> list[tuple]:
        """The orders of a week, in order of arrival, as factors on the average quantity."""
        chance, pattern = self.chance["demand"], self.scenario.demand
        for product in self.products:
            step = self.chance["levels"].gauss(0, pattern.level_drift)
            self.demand_level[product] = 0.97 * self.demand_level[product] + step
        week = []
        for customer in self.customers.values():
            for product in customer.demand:
                oem = customer.segment == "oem"
                factor = chance.uniform(1 - pattern.spread, 1 + pattern.spread) * pattern.season[monday.month - 1]
                factor *= max(0.5, 1 + self.demand_level[product])
                rush = oem and chance.random() < pattern.rush_probability
                day = working_day_from(monday + timedelta(days=0 if oem else chance.randrange(5)))
                hour = 7 if oem else chance.randrange(8, 16)
                lead = pattern.rush_lead_days if rush else customer.lead_time_days
                week.append((self.moment(day, hour, stream="demand"), customer.id, product, factor, rush, lead))
        return sorted(week)

    def _share(self, customer, product: str, monday: date) -> float:
        """How much of its average need a customer orders under contract."""
        share = self.volume[customer.id, product]
        if customer.segment == "b2b":
            share *= 1 - self.scenario.sales.quoted_share
        elif customer.segment == "own":
            theirs = self.market[product][monday.year, monday.month]
            share *= math.exp(self.scenario.sales.own_price_elasticity * (theirs - 1))
        return share

    def _forecast(self, monday: date) -> None:
        """What the company expects each week ahead: the OEM's schedule, and its own guess for everyone else.

        The guess is the sales plan and season, corrected by how much was ordered lately. The schedule is what the OEM
        really means to order, less surprises, blurred the more the further ahead it looks.
        """
        chance, pattern = self.chance["forecast"], self.scenario.demand
        rushes = 1 + pattern.rush_probability * pattern.rush_extra  # urgent orders are not announced
        usual = Counter()
        for customer in self.customers.values():
            if customer.segment != "oem":
                for product, annual in customer.demand.items():
                    usual[product] += annual / 52
        for product, average in usual.items():
            ratio = self.recent[product] / (average * pattern.season[(monday - timedelta(days=7)).month - 1])
            self.level[product] += LEVEL_WEIGHT * (ratio - self.level[product])
        self.recent.clear()

        self.schedule = []
        for ahead, (day, week) in enumerate(self.ahead, start=1):
            wanted = Counter()
            for product, average in usual.items():
                wanted[product] = average * pattern.season[day.month - 1] * self.level[product]
            for _, customer, product, factor, _, _ in week:
                party = self.customers[customer]
                if party.segment == "oem":
                    # Beyond its schedule the OEM says nothing: an ordinary week is assumed.
                    factor = factor if ahead <= SCHEDULE_WEEKS else pattern.season[day.month - 1]
                    blur = max(0.3, 1 + chance.gauss(0, pattern.forecast_error * math.sqrt(ahead)))
                    wanted[product] += (
                        party.demand[product] / 52 * self.volume[customer, product] * factor * rushes * blur
                    )
            self.schedule.append((day, wanted))

    def expected_use(self, part: str, working_days: float) -> float:
        """Average use of a part per working day over the coming days, by what the company expects to sell."""
        if self.scenario.policy.planning == "average" or not self.schedule:
            return self.daily_use[part]
        weeks = max(1.0, working_days / 5)
        total = 0.0
        for i in range(math.ceil(weeks)):
            _, wanted = self.schedule[min(i, len(self.schedule) - 1)]
            week = sum(qty * self.products[p].bom.get(part, 0) for p, qty in wanted.items())
            total += week * min(1.0, weeks - i)
        # Weekly quantities are a 52nd of a year's demand; holidays make a working week a little more than that.
        return total / weeks * 52 / self.enterprise.company.working_days_per_year

    def take_order(
        self, customer: str, product: str, qty: int, lead_days: int, price: float = 0.0, quotation: str = ""
    ) -> None:
        due = working_day_from(self.now.date() + timedelta(days=lead_days))
        price = price or self.prices[customer, product]
        order = SalesOrder(self.next_id("SO"), customer, product, qty, due, price, quotation=quotation, sent=self.now)
        self.sales_orders.append(order)
        if self.customers[customer].segment != "oem":
            self.recent[product] += qty
        data = {"customer": customer, "product": product, "qty": qty, "due": due, "price": price}
        if quotation:
            data["quotation"] = quotation
        self.emit("sales order received", order.id, "customer", **data)
        self._mail_to_sales(order.id)

    def _mail_to_sales(self, case: str, enquiry: bool = False) -> None:
        rules, chance = self.scenario.policy, self.chance["clerk"]
        # Both are drawn for every message, so that a more careful clerk meets the same ones.
        late, overlooked = chance.random(), chance.random()
        days = chance.randint(*rules.order_late_days)
        due = self.now.date()
        for _ in range(days if late < rules.order_late else 0):
            due = working_day_from(due + timedelta(days=1))
        self.orders_inbox.append(OrderMail(case, self.now, due, overlooked < rules.order_overlooked, enquiry))

    def read_orders(self) -> None:
        today = self.now.date()
        waiting = [m for m in self.orders_inbox if m.due <= today]
        for mail in waiting:
            self.orders_inbox.remove(mail)
        if waiting:
            self.env.process(self.handle_orders(waiting))

    def handle_orders(self, messages: list[OrderMail]):
        chance = self.chance["clerk"]
        for message in messages:
            yield self.env.timeout(chance.randrange(3, 12))
            if message.enquiry:
                self.emit("order mail read", message.case, "sales", written=message.written,
                          overlooked=message.overlooked)  # fmt: skip
                asked = self.waiting_enquiries.get(message.case)
                if message.overlooked or asked is None:
                    continue
                yield self.env.timeout(chance.randrange(2, 6))
                del self.waiting_enquiries[message.case]
                self.emit("enquiry entered", message.case, "sales", **asked)
                continue
            order = next(o for o in self.sales_orders if o.id == message.case)
            self.emit("order mail read", order.id, "sales", written=message.written, overlooked=message.overlooked)
            if message.overlooked or order.entered:
                continue
            yield self.env.timeout(chance.randrange(2, 6))
            order.entered = self.now
            data = {"customer": order.customer, "product": order.product, "qty": order.qty, "due": order.due,
                    "price": order.price, "written": message.written}  # fmt: skip
            if order.quotation:
                data["quotation"] = order.quotation
            self.emit("sales order entered", order.id, "sales", **data)

    def customers_chase(self) -> None:
        """A customer whose order has not shown in the company's books asks about it, then again a week later."""
        wait = timedelta(days=self.scenario.policy.order_chase_days)
        today = self.now.date()
        for order in self.sales_orders:
            if order.entered or order.shipped or self.now - order.sent < wait:
                continue
            if order.chased and (today - order.chased).days < 7:
                continue
            order.chased = today
            self.emit("customer chased", order.id, "customer", customer=order.customer, product=order.product,
                      qty=order.qty, due=order.due)  # fmt: skip
            self.orders_inbox.append(OrderMail(order.id, self.now, working_day_from(today + timedelta(days=1)), False))
        for case, asked in self.waiting_complaints.items():
            if self.now - asked["sent"] < wait or (today - self.complaint_chased.get(case, date.min)).days < 7:
                continue
            self.complaint_chased[case] = today
            self.emit("customer chased", case, "customer", complaint=True, **asked["facts"])
            self.quality_inbox.append(OrderMail(case, self.now, working_day_from(today + timedelta(days=1)), False))
        for case, asked in self.waiting_enquiries.items():
            if self.now - self.enquiry_sent[case] < wait or (today - self.enquiry_chased.get(case, date.min)).days < 7:
                continue
            self.enquiry_chased[case] = today
            self.emit("customer chased", case, "customer", customer=asked["customer"], product=asked["product"],
                      qty=asked["qty"], wanted_days=asked["wanted_days"], enquiry=True)  # fmt: skip
            self.orders_inbox.append(
                OrderMail(case, self.now, working_day_from(today + timedelta(days=1)), False, True)
            )

    def enquiries(self):
        """B2B customers ask for quotations for the part of their needs they have not contracted."""
        chance, rules = self.chance["enquiries"], self.scenario.sales
        wanted = [
            (c, p, annual) for c in self.customers.values() if c.segment == "b2b" for p, annual in c.demand.items()
        ]
        if not rules.quoted_share:
            return
        for year, month, following in months(START):
            coming = []
            first = date(year, month, 1)
            for customer, product, annual in wanted:
                # On average, winning at the usual rate makes up the quoted share of the demand.
                size = annual * rules.quoted_share / (12 * rules.enquiries_per_month * sales.BASE_WIN_RATE)
                count = int(rules.enquiries_per_month + chance.random())
                for _ in range(count):
                    day = working_day_from(first + timedelta(days=chance.randrange((following - first).days)))
                    moment = self.moment(day, chance.randrange(8, 16), stream="enquiries")
                    qty = max(10, round(size * self.scenario.demand.season[month - 1] * chance.uniform(0.6, 1.4), -1))
                    # Everything the outcome depends on is drawn now, so that rules meet the same luck.
                    luck = chance.random(), chance.random(), chance.randint(5, 20)
                    coming.append((moment, customer.id, product, int(qty), luck))
            for moment, customer, product, qty, luck in sorted(coming):
                if moment >= self.now:
                    yield self.until(moment)
                    self.enquiry(customer, product, qty, *luck)
            yield self.until(datetime.combine(following, time()))

    def enquiry(self, customer: str, product: str, qty: int, speed: float, luck: float, deciding: int) -> None:
        case = self.next_id("QT")
        wanted = self.customers[customer].lead_time_days
        asked = {"customer": customer, "product": product, "qty": qty, "wanted_days": wanted}
        self.emit("enquiry received", case, "customer", **asked)
        self.waiting_enquiries[case] = asked
        self.enquiry_sent[case] = self.now
        self._mail_to_sales(case, enquiry=True)
        first, last = self.scenario.policy.quote_days
        # A short-handed sales office answers later.
        days = first + int(speed * (last - first + 1)) + round(10 * (1 / self.cover["sales"] - 1))
        sent = self.moment(_working_days_after(self.now.date(), days), 14, stream="enquiries")

        def send():
            if case in self.waiting_enquiries:
                # Nobody has entered the enquiry yet, so there is nothing to answer.
                tomorrow = working_day_from(self.now.date() + timedelta(days=1))
                self.later(self.moment(tomorrow, 14, stream="clerk"), send)
                return
            price = round(self.products[product].price * self.scenario.policy.quote_price, 2)
            offered = max(wanted, math.ceil(self.backlog_days(self.products[product].line)))
            self.emit("quotation sent", case, "sales", customer=customer, product=product, qty=qty, price=price,
                      lead_days=offered)  # fmt: skip
            answer = self.moment(working_day_from(self.now.date() + timedelta(days=deciding)), 11, stream="enquiries")
            self.later(answer, lambda: decide(price, offered))

        def decide(price: float, offered: int):
            theirs = self.products[product].price * self.market[product][self.now.year, self.now.month]
            record = self.record[customer]
            factors = sales.chances(
                price / theirs, offered - wanted, sum(record) / len(record) if record else 1.0, days
            )
            reason = sales.outcome(factors, luck)
            if not reason:
                self.take_order(customer, product, qty, offered, price, quotation=case)
                return
            rivals = [c.name for c in self.enterprise.competitors if product in c.products]
            self.emit("quotation lost", case, "sales", customer=customer, product=product, qty=qty, reason=reason,
                      competitor=rivals[int(luck * 997) % len(rivals)])  # fmt: skip

        self.later(sent, send)

    def backlog_days(self, line_id: str) -> float:
        """Days of work waiting for a line: what a new order would queue behind."""
        line = self.lines[line_id]
        seconds = sum(w.qty * self.products[w.product].cycle_time for w in self.queue
                      if self.products[w.product].line == line_id)  # fmt: skip
        return seconds / 3600 / line.oee / (line.shifts * self.enterprise.company.hours_per_shift)

    def price_reviews(self):
        """Once a year, in spring, contracted customers ask for a lower price."""
        chance, rules = self.chance["reviews"], self.scenario.sales
        asked = []
        for customer in self.customers.values():
            if customer.segment not in rules.price_reduction:
                continue
            for product in customer.demand:
                day = date(START.year, 2, 1) + timedelta(days=chance.randrange(90))
                reduction = round(chance.uniform(*rules.price_reduction[customer.segment]), 3)
                moment = self.moment(working_day_from(day), 10, stream="reviews")
                asked.append((moment, customer.id, product, reduction, chance.randint(14, 40)))
        for moment, customer, product, reduction, talks in sorted(asked):
            yield self.until(moment)
            self.price_review(customer, product, reduction, talks)

    def price_review(self, customer: str, product: str, reduction: float, talks: int) -> None:
        case = self.next_id("PR")
        self.emit("price review requested", case, "sales", customer=customer, product=product, reduction=reduction)

        def agree():
            granted = reduction * self.scenario.policy.price_concession
            kept = max(0.0, 1 - self.scenario.sales.volume_sensitivity * (reduction - granted))
            price = round(self.prices[customer, product] * (1 - granted), 2)
            self.prices[customer, product] = price
            self.volume[customer, product] *= kept
            self.emit("price agreed", case, "sales", customer=customer, product=product, price=price,
                      volume_share=round(kept, 3))  # fmt: skip

        answer = working_day_from(self.now.date() + timedelta(days=talks))
        self.later(self.moment(answer, 15, stream="reviews"), agree)

    def open_orders(self, book: dict[str, str] | None = None) -> list[SalesOrder]:
        """What the company believes customers wait for: the orders in its order book, not those still in the mail."""
        entered = [o for o in self.sales_orders if o.entered and not o.shipped]
        if self.records:
            book = book if book is not None else self.order_book()
            return [o for o in entered if o.id in book]
        return entered

    def order_book(self) -> dict[str, str]:
        """The day each open order is to leave, as the order book says."""
        return self.records.sales(self.now)

    # Production

    def _safety(self, product: str) -> int:
        days = self.scenario.policy.finished_safety_days[self.segment[product]]
        return round(self.daily_demand[product] * days / 100) * 100

    def _max_lot(self, product: str) -> float:
        """What the line makes of this product in one day."""
        p = self.products[product]
        line = self.lines[p.line]
        hours = line.shifts * self.enterprise.company.hours_per_shift
        return hours * 3600 * line.oee / p.cycle_time

    def plan_production(self) -> None:
        wanted = Counter()
        for order in self.open_orders():
            wanted[order.product] += order.qty
        for product in self.products:
            while True:
                scheduled = self.in_production[product] + sum(w.qty for w in self.queue if w.product == product)
                qty = policy.production_quantity(
                    wanted[product], self._safety(product), self.finished[product], scheduled, self._max_lot(product)
                )
                if not qty:
                    break
                work = WorkOrder(self.next_id("WO"), product, qty)
                self.queue.append(work)
                self.emit("work order released", work.id, "planning", product=product, qty=qty)

    def _urgency(self, work: WorkOrder) -> tuple:
        """OEM orders first, then B2B by due date, then stock replenishment."""
        waiting = [o for o in self.open_orders() if o.product == work.product]
        covered = self.finished[work.product] + self.in_production[work.product]
        for order in sorted(waiting, key=lambda o: o.due):
            covered -= order.qty
            if covered < 0:
                return policy.PRIORITY[self.customers[order.customer].segment], order.due, work.id
        return max(policy.PRIORITY.values()), date.max, work.id

    def _has_parts(self, work: WorkOrder) -> bool:
        bom = self.products[work.product].bom
        return all(self.part_stock[part] >= per_unit * work.qty - 1e-6 for part, per_unit in bom.items())

    def run_line(self, line: Line):
        hours = self.enterprise.company.hours_per_shift
        waiting_since = None
        while True:
            # A minute of work placed from now tells when the line is next staffed.
            opening = schedule(self.now, 1, line.shifts, hours)[0][0]
            handover = self._handover(line.id)
            if handover and handover.start < opening:
                # Run elsewhere, the line can work outside its shifts.
                opening = max(self.now, handover.start)
            yield self.until(opening)
            queued = [w for w in self.queue if self.products[w.product].line == line.id]
            ready = [w for w in queued if self._has_parts(w)]
            if queued and not ready:
                waiting_since = waiting_since or self.now
            if not ready:
                yield self.env.timeout(60)
                continue
            if not (handover and handover.start <= self.now):
                yield from self.service(line)
                # Another line may have taken the parts while this one was being serviced.
                ready = [w for w in ready if w in self.queue and self._has_parts(w)]
                if not ready:
                    continue
            work = min(ready, key=self._urgency)
            if waiting_since:
                idle = schedule(waiting_since, (self.now - waiting_since).total_seconds() / 60, line.shifts, hours)
                lost = sum((min(b, self.now) - a).total_seconds() / 3600 for a, b in idle if a < self.now)
                self.emit("line waited for parts", self.next_id("WAIT"), line.id, hours=round(lost, 2))
                waiting_since = None
            yield from self.make(line, work)

    def _handover(self, line_id: str) -> Handover | None:
        """The current or next time the line is run elsewhere."""
        return next((h for h in self.handovers if h.line == line_id and h.end > self.now), None)

    def service(self, line: Line):
        """Service every station that is due, before the next work order starts."""
        if not self.scenario.production.hours_between_breakdowns:
            return
        factor = self.scenario.policy.service_interval_factor
        for station in line.stations:
            if self.wear[station.id] < station.service_every * 60 * factor:
                continue
            case = self.next_id("PM")
            since = self.now
            self.emit("maintenance started", case, "maintenance", line=line.id, station=station.id)
            work = schedule(
                self.now,
                station.service_hours * 60 / self.cover["maintenance"],
                line.shifts,
                self.enterprise.company.hours_per_shift,
            )
            yield self.until(work[-1][1])
            self.wear[station.id] = 0.0
            self.emit("maintenance finished", case, "maintenance", line=line.id, station=station.id, since=since,
                      hours=station.service_hours)  # fmt: skip

    def _hazard(self, line: Line, station: Station) -> float:
        """Breakdowns per running minute. Wear raises it: half the average just after a service, 1.5 times when due."""
        between = self.scenario.production.hours_between_breakdowns
        if not between:
            return 0.0
        return station.failure_share / (between * 60) * (0.5 + self.wear[station.id] / (station.service_every * 60))

    def _speed(self, line: Line) -> float:
        """The share of the ideal rate the line runs at while it runs.

        For a measured line this is what the 3D run lost to uneven times and jams. Otherwise it is what remains of the
        planned OEE: that is meant to include breakdowns and scrap, which are simulated here, so they are taken out.
        """
        if line.id in self.performance:
            return self.performance[line.id]
        p = self.scenario.production
        available = 1.0
        if p.hours_between_breakdowns:
            repair = p.repair_hours + p.major_repair_probability * p.major_repair_hours
            servicing = sum(s.service_hours / s.service_every for s in line.stations)
            available = 1 / (1 + repair / p.hours_between_breakdowns + servicing)
        good = 1 - p.scrap_rate
        return min(1.0, line.oee / (available * good))

    def make(self, line: Line, work: WorkOrder):
        rules, chance = self.scenario.production, self.chance[line.id]
        hours = self.enterprise.company.hours_per_shift
        self.queue.remove(work)
        product = self.products[work.product]
        used = {part: self.consume(part, per_unit * work.qty) for part, per_unit in product.bom.items()}
        self.in_production[work.product] += work.qty
        lots = {part: [[lot, round(qty, 3)] for lot, qty, _ in taken] for part, taken in used.items()}
        drift = self.problem(line.id)
        self.emit("production started", work.id, line.id, product=work.product, qty=work.qty, lots=lots)

        # Positions nobody can fill slow the lines down.
        remaining = work.qty * product.cycle_time / self._speed(line) / self.cover[OPERATORS] / 60
        per_unit = remaining / work.qty
        segments = []
        elsewhere = elsewhere_bad = 0  # units made during handovers
        booked = booked_bad = 0  # of those, reported before the order was complete
        while remaining > 1 / 60:  # less than a second of work is none
            handover = self._handover(line.id)
            if handover and handover.start <= self.now:
                yield self.until(handover.end)
                made = handover.good + handover.bad
                taken = min(made, math.ceil(remaining / per_unit - 1e-6))
                bad = round(handover.bad * taken / made) if made else 0
                if taken:
                    remaining -= taken * per_unit
                    elsewhere += taken
                    elsewhere_bad += bad
                    if remaining > 1 / 60:
                        # The order goes on. What has been made so far is in stock and can be shipped.
                        self._receive(work, taken, bad)
                        booked += taken
                        booked_bad += bad
                        self.emit("production reported", work.id, line.id, product=work.product, qty=taken, scrap=bad,
                                  segments=[(handover.start, handover.end)])  # fmt: skip
                    else:
                        segments.append((handover.start, handover.end))
                # Units beyond what the order still needed are not counted anywhere.
                self.emit("line handed back", work.id, line.id, since=handover.start, good=taken - bad, bad=bad,
                          beyond=made - taken)  # fmt: skip
                continue
            # Looked at in slices of a few hours, so that the hazard follows the wear.
            run = min(remaining, 240.0)
            hazards = [self._hazard(line, s) for s in line.stations]
            total = sum(hazards)
            failure = chance.expovariate(total) if total else float("inf")
            failed = failure < run
            run = max(1.0, failure) if failed else run
            stretch = schedule(self.now, run, line.shifts, hours)
            if handover and stretch[-1][1] > handover.start:
                stretch = [(a, min(b, handover.start)) for a, b in stretch if a < handover.start]
                run = sum((b - a).total_seconds() for a, b in stretch) / 60
                failed = False
            segments += stretch
            yield self.until(stretch[-1][1] if stretch else handover.start)
            remaining -= run
            self.busy_minutes[line.id] += run
            for station in line.stations:
                self.wear[station.id] += run
            if failed and remaining > 0:
                station = chance.choices(line.stations, weights=hazards)[0]
                major = chance.random() < rules.major_repair_probability
                repair = chance.expovariate(1 / (rules.major_repair_hours if major else rules.repair_hours)) * 60
                case = self.next_id("BD")
                since = self.now
                self.emit("line broke down", case, line.id, station=station.id, work_order=work.id, major=major)
                down = schedule(self.now, max(15.0, repair / self.cover["maintenance"]), line.shifts, hours)
                yield self.until(down[-1][1])
                lost = sum((b - a).total_seconds() for a, b in down) / 3600
                self.emit("line repaired", case, "maintenance", line=line.id, station=station.id, since=since,
                          hours=round(lost, 2))  # fmt: skip

        # Bad units come from the line itself and from defective parts that got through incoming inspection.
        from_parts = sum(
            sum(q * share for _, q, share in taken) / (product.bom[p] * work.qty) for p, taken in used.items()
        )
        # For units made elsewhere the bad ones were counted there.
        own = rules.scrap_rate * chance.uniform(0.5, 1.5) + (drift.share if drift else 0.0)
        bad = (work.qty - elsewhere) * min(0.5, own + from_parts)
        # With inspectors missing, more bad units get past the end of the line.
        missed = (1 - self.scenario.policy.final_detection) * (1 + 10 * (1 - self.cover["quality"]))
        found = round(bad * max(0.0, 1 - missed))
        scrap = found + elsewhere_bad
        self._receive(work, work.qty - booked, scrap - booked_bad, escaped=max(0.0, bad - found))
        self.suspects[work.id] = [(p, lot) for p, taken in used.items() for lot, _, share in taken if share]
        data = {"product": work.product, "qty": work.qty, "scrap": scrap, "segments": segments}
        if booked:
            data["booked"] = {"qty": booked, "scrap": booked_bad}
        self.emit("production finished", work.id, line.id, **data)
        if scrap > NCR_SCRAP_SHARE * work.qty:
            target = self._suspect(self.suspects[work.id], work.product)
            self.nonconformity("final inspection", work.id, work.product, scrap, self.suspects[work.id], target)

    def _receive(self, work: WorkOrder, qty: int, scrap: int, escaped: float = 0.0) -> None:
        """Put the good units of an order, or of part of one, into stock. `escaped` are bad units not noticed."""
        good = qty - scrap
        self.in_production[work.product] -= qty
        self.finished[work.product] += good
        self.finished_lots[work.product].append([work.id, good, escaped / max(1, good)])
        self.profit[self.now.year, self.now.month] -= scrap * economics.material_cost(
            self.enterprise, self.products[work.product]
        )

    # Quality

    def consume(self, part: str, qty: float) -> list[tuple[str, float, float]]:
        self.part_stock[part] -= qty
        return _take(self.part_lots[part], qty)

    def problem(self, target: str) -> problems.Problem | None:
        return problems.active(self.problems[target], self.now)

    def _suspect(self, lots: list, product: str) -> str:
        """Where quality would look first: the supplier of a defective part that went in, else the line."""
        return self.parts[lots[0][0]].supplier if lots else self.products[product].line

    def corrective_action(self, target: str, reference: str, priority: int) -> None:
        """Ask for the cause on a line or at a supplier to be found and removed, unless that is already asked for."""
        rules = self.scenario.policy
        if not rules.corrective_actions or target in self.investigated:
            return
        self.investigated.add(target)
        case, asked, chance = self.next_id("CA"), self.now, self.chance["actions"]

        def work():
            with self.engineers.request(priority=priority) as engineer:
                yield engineer
                self.emit("corrective action opened", case, "quality", target=target, reference=reference,
                          asked=asked)  # fmt: skip
                days = round(chance.randint(*rules.action_days) / self.cover["quality"])
                day = working_day_from(self.now.date() + timedelta(days=days))
                yield self.until(self.moment(day, 14, stream="actions"))
                problem, station = self.problem(target), ""
                if not problem:
                    result = "no lasting cause found"
                elif chance.random() < rules.action_success:
                    problem.removed, station = True, problem.station
                    result = "cause removed"
                else:
                    result = "not effective"
                self.investigated.discard(target)
                self.emit("corrective action closed", case, "quality", target=target, station=station, result=result)

        self.env.process(work())

    def nonconformity(
        self, source: str, reference: str, item: str, qty: int, lots: list, target: str, supplier: str = ""
    ) -> None:
        """Block, decide, record the cause. Parts rejected at the door also go back to the supplier."""
        chance = self.chance["timing"]
        opened = self.now + timedelta(minutes=chance.randrange(15, 90))
        case = self.next_id("NC")
        cause = f"defective parts from {lots[0][1]}" if lots else "line process"
        closed = self.moment(working_day_from(opened.date() + timedelta(days=chance.randint(4, 20))), 14)
        returned = self.moment(working_day_from(opened.date() + timedelta(days=chance.randint(3, 4))), 12)

        def open_report():
            self.emit("nonconformity opened", case, "quality", source=source, reference=reference, item=item, qty=qty)
            self.corrective_action(target, case, 1 if source == "final inspection" else 2)
            if supplier:
                cause_here = f"defective lot from {supplier}"
                self.later(returned, lambda: self.emit("rejected parts returned", case, "logistics", item=item,
                                                       qty=qty, purchase=reference))  # fmt: skip
            else:
                cause_here = cause
            self.later(closed, lambda: self.emit("nonconformity closed", case, "quality", cause=cause_here))

        self.later(opened, open_report)

    def complain(self, order: SalesOrder, taken: list[tuple[str, float, float]]) -> None:
        """A shipment with bad units in it may come back as a complaint some days later."""
        bad = sum(qty * share for _, qty, share in taken)
        chance = self.chance["complaints"]
        if not bad or chance.random() > 1 - math.exp(-bad):
            return
        case = self.next_id("CC")
        work_orders = [lot for lot, _, share in taken if share]
        suspects = [s for wo in work_orders for s in self.suspects.get(wo, [])]
        received = working_day_from(self.now.date() + timedelta(days=chance.randint(3, 25)))
        span = chance.randint(7, 30)  # working days from the day it is taken up to the answer
        cost = self.scenario.penalties.claim.get(self.customers[order.customer].segment, 0.0)
        cost += max(1, round(bad)) * order.price

        def receive():
            facts = {"customer": order.customer, "sales_order": order.id, "product": order.product,
                     "defective": max(1, round(bad)), "work_orders": work_orders}  # fmt: skip
            self.emit("complaint received", case, "customer", **facts)
            oem = self.customers[order.customer].segment == "oem"
            self.waiting_complaints[case] = {"facts": facts, "sent": self.now, "suspects": suspects, "span": span,
                                             "cost": cost, "oem": oem}  # fmt: skip
            self._mail_to_quality(case)

        self.later(self.moment(received, 11, 240), receive)

    def _mail_to_quality(self, case: str) -> None:
        rules, chance = self.scenario.policy, self.chance["clerk"]
        late, overlooked = chance.random(), chance.random()
        days = chance.randint(*rules.order_late_days)
        due = self.now.date()
        for _ in range(days if late < rules.order_late else 0):
            due = working_day_from(due + timedelta(days=1))
        self.quality_inbox.append(OrderMail(case, self.now, due, overlooked < rules.order_overlooked))

    def read_complaints(self) -> None:
        today = self.now.date()
        waiting = [m for m in self.quality_inbox if m.due <= today]
        for mail in waiting:
            self.quality_inbox.remove(mail)
        if waiting:
            self.env.process(self.handle_complaints(waiting))

    def handle_complaints(self, messages: list[OrderMail]):
        chance = self.chance["clerk"]
        for message in messages:
            yield self.env.timeout(chance.randrange(3, 12))
            self.emit("order mail read", message.case, "quality", written=message.written,
                      overlooked=message.overlooked, desk="quality")  # fmt: skip
            asked = self.waiting_complaints.get(message.case)
            if message.overlooked or asked is None:
                continue
            yield self.env.timeout(chance.randrange(5, 20))
            del self.waiting_complaints[message.case]
            self.enter_complaint(message.case, asked)

    def enter_complaint(self, case: str, asked: dict) -> None:
        """Quality opens the complaint in the books: only now is it looked into and the clock to the answer runs."""
        facts = asked["facts"]
        self.emit("complaint entered", case, "quality", **facts)
        suspects = asked["suspects"]
        # Car makers ask for an 8D report on every complaint; it comes before everything else.
        if asked["oem"]:
            self.corrective_action(self._suspect(suspects, facts["product"]), case, 0)

        def close():
            self.claims_due += asked["cost"]
            cause = f"defective parts from {suspects[0][1]}" if suspects else "line process"
            self.emit("complaint closed", case, "quality", cause=cause, cost=round(asked["cost"], 2))

        closing = working_day_from(self.now.date() + timedelta(days=asked["span"]))
        self.later(self.moment(closing, 15), close)

    # Procurement

    def own_records(self) -> Procurement:
        """What the company's systems would say if nobody but the simulation wrote to them."""
        reserved = Counter()
        for work in self.queue:
            for part, per_unit in self.products[work.product].bom.items():
                reserved[part] += per_unit * work.qty
        lines = [
            OrderLine(d.order, part, d.quantities.get(part, 0) + d.missing.get(part, 0), d.recorded)
            for d in (self.open_deliveries | self.unloading).values()
            for part in d.quantities | d.missing
        ]
        return Procurement(dict(self.part_stock), dict(reserved), lines)

    def procurement_records(self) -> Procurement:
        return self.records.procurement(self.now) if self.records else self.own_records()

    def purchase(self) -> None:
        records = self.procurement_records()
        on_order = Counter(self.held)  # decided by the buyer, not yet in the system
        for line in records.lines:
            on_order[line.part] += line.qty
        needed: dict[str, dict[str, int]] = {}
        for part in self.parts.values():
            qty = policy.purchase_quantity(
                self.target(part.id),
                records.stock.get(part.id, 0),
                on_order[part.id],
                records.reserved.get(part.id, 0),
            )
            if qty:
                needed.setdefault(part.supplier, {})[part.id] = qty
        for supplier_id, quantities in needed.items():
            late = round(10 * (1 / self.cover["procurement"] - 1))
            if late:
                # A short-handed purchasing office gets the orders out later.
                self.later(self.now + timedelta(days=late), lambda s=supplier_id, q=quantities: self.order_parts(s, q))
                self.held.update(quantities)
            else:
                self.order_parts(supplier_id, quantities)

    def target(self, part: str) -> float:
        """The stock and open orders of a part that purchasing aims for."""
        rules = self.scenario.policy
        lead = self.suppliers[self.parts[part].supplier].lead_time_days
        use = self.expected_use(part, lead * 5 / 7 + rules.purchase_review_days)
        return policy.part_target(use, lead, rules.purchase_review_days, rules.part_safety_days)

    def order_parts(self, supplier_id: str, quantities: dict[str, int], factor: float = 1.0) -> None:
        supplier, rules, chance = self.suppliers[supplier_id], self.scenario.supply, self.chance["supply"]
        case = self.next_id("PO")
        self.held.subtract({p: min(q, self.held[p]) for p, q in quantities.items()})
        data = {"supplier": supplier_id, "quantities": quantities}
        if factor != 1:
            premium = sum(qty * self.parts[part].price for part, qty in quantities.items()) * (factor - 1)
            self.profit[self.now.year, self.now.month] -= premium
            data |= {"price_factor": factor, "premium": round(premium, 2)}
        self.emit("purchase order sent", case, "procurement", **data)
        due = self.now.date() + timedelta(days=supplier.lead_time_days)
        promised, arrival = working_day_from(due), working_day_from(self._arrival(supplier, due))
        if supplier_id in self.money.overdue.values():
            # A supplier owed money past its date is in no hurry to ship more.
            arrival = working_day_from(arrival + timedelta(days=7))
        missing, days = {}, 0
        if chance.random() < rules.short_deliveries:
            share = chance.uniform(*rules.short_share)
            missing = {p: round(q * share) for p, q in quantities.items() if round(q * share)}
            days = chance.randint(*rules.short_days)
        sent = {p: q - missing.get(p, 0) for p, q in quantities.items()}
        delivery = Delivery(case, case, supplier_id, sent, factor, promised, promised,
                            self.moment(arrival, 7, 180), missing, days)  # fmt: skip
        self.expect(delivery)
        self.confirm(delivery, quantities)
        if arrival > promised:
            # Suppliers say they will be late shortly before the goods were due, and at once when they have stopped.
            told = working_day_from(promised - timedelta(days=10))
            for outage in self.scenario.supply.outages:
                if outage.supplier == supplier_id and arrival > outage.end:
                    told = min(told, working_day_from(outage.start))
            told = max(told, working_day_from(self.now.date() + timedelta(days=1)))
            moment = self.moment(told, 10)
            # The message is in the mailbox a while before anyone enters the new date.
            written = moment - timedelta(minutes=self.chance["mail"].randrange(10, 120))
            self.later(written, lambda: self.announce_delay(delivery, arrival))

    def supplier_wrote(self, case: str, supplier_id: str, kind: str, **facts) -> None:
        self.emit("supplier wrote", case, "supplier", supplier=supplier_id, kind=kind, **facts)
        rules, chance = self.scenario.policy, self.chance["buyer"]
        # Both are drawn for every message, so that a more careful buyer meets the same ones.
        late, overlooked = chance.random(), chance.random()
        days = chance.randint(*rules.mail_late_days)
        due = self.now.date()
        for _ in range(days if late < rules.mail_late else 0):
            due = working_day_from(due + timedelta(days=1))
        self.inbox.append(
            Message(
                case,
                case.removesuffix("-B"),
                supplier_id,
                kind,
                self.now,
                facts.get("expected"),
                due,
                overlooked < rules.mail_overlooked,
            )
        )

    def read_mail(self) -> None:
        """Oldest first, up to the day's limit. A short-handed office gets through less."""
        today = self.now.date()
        limit = max(1, round(self.scenario.policy.mail_per_day * self.cover["procurement"]))
        waiting = [m for m in self.inbox if m.due <= today][: max(0, limit - self.mail_done[today])]
        self.mail_done[today] += len(waiting)
        for message in waiting:
            self.inbox.remove(message)
        if waiting:
            self.env.process(self.handle_mail(waiting))

    def handle_mail(self, messages: list[Message]):
        chance = self.chance["buyer"]
        for message in messages:
            yield self.env.timeout(chance.randrange(3, 10))
            self.emit("mail read", message.case, "procurement", supplier=message.supplier, kind=message.kind,
                      written=message.written, overlooked=message.overlooked)  # fmt: skip
            # A confirmation repeats the date the order already has, and a cancellation has none.
            if message.overlooked or message.kind not in ("new date", "part delivery"):
                continue
            yield self.env.timeout(chance.randrange(2, 6))
            self.enter_date(message)

    def enter_date(self, message: Message) -> None:
        """Put the supplier's date on the order, if it still has something to bring."""
        if not any(line.order == message.order for line in self.procurement_records().lines):
            return
        for delivery in (self.open_deliveries | self.unloading).values():
            if delivery.order == message.order:
                delivery.recorded = message.expected
        self.emit("delivery date entered", message.case, "procurement", supplier=message.supplier,
                  expected=message.expected)  # fmt: skip

    def confirm(self, delivery: Delivery, quantities: dict[str, int]) -> None:
        """The supplier answers an order within the day, with the date it was given by its own lead time."""
        moment = self.moment(working_day_from(self.now.date()), 11, 240, "mail")
        promised = delivery.promised
        self.later(
            max(moment, self.now + timedelta(hours=1)),
            lambda: self.supplier_wrote(
                delivery.id,
                delivery.supplier,
                "confirmation",
                quantities=quantities,
                expected=promised,
                price_factor=delivery.factor,
            ),
        )

    def announce_delay(self, delivery: Delivery, day: date) -> None:
        if delivery.id in self.open_deliveries and not delivery.expedited:
            delivery.expected = day
            self.supplier_wrote(delivery.id, delivery.supplier, "new date", expected=day, was=delivery.promised)

    def chase(self) -> None:
        """Ask about orders whose date has passed with nothing received."""
        after, today = self.scenario.policy.chase_after_days, self.now.date()
        if not after:
            return
        overdue = {
            line.order
            for line in self.procurement_records().lines
            if line.qty > 0 and _working_days_between(line.expected, today) >= after
        }
        for delivery in list(self.open_deliveries.values()):
            last = self.chased.get(delivery.order)
            if delivery.order in overdue and (not last or _working_days_between(last, today) >= after):
                self.chased[delivery.order] = today
                self.emit("order chased", delivery.id, "procurement", supplier=delivery.supplier)
                self.answer(delivery)

    def answer(self, delivery: Delivery) -> None:
        """The supplier says a few hours later when the goods will come."""
        moment = self.now + timedelta(minutes=self.chance["mail"].randrange(60, 240))

        def reply():
            if delivery.id in self.open_deliveries:
                self.supplier_wrote(delivery.id, delivery.supplier, "new date", expected=delivery.expected,
                                    was=delivery.promised)  # fmt: skip

        self.later(moment, reply)

    def suppliers_read_mail(self) -> None:
        """A supplier takes an order as it stands when the company's mail about it is read."""
        for letter in self.records.letters(self.now):
            self.supplier_receives(**letter)

    def supplier_receives(self, order: str, supplier: str, state: str, lines: dict[str, list[float]]) -> None:
        """`lines` are what the order still asks for, as quantity and unit price by part."""
        coming = [d for d in self.open_deliveries.values() if d.order == order]
        if state == "cancelled":
            for delivery in coming:
                del self.open_deliveries[delivery.id]
                self.emit("order cancelled", delivery.id, "supplier", supplier=supplier)
                self.supplier_wrote(delivery.id, supplier, "cancellation")
            return
        if state != "open" or not lines:
            return
        quantities = {part: round(qty) for part, (qty, _) in lines.items()}
        if not coming:
            # Something ordered before, and arrived: the supplier has nothing to add.
            if order.startswith("PO-"):
                return
            self.accept(order, supplier, lines, quantities)
            return
        delivery = coming[0]
        if quantities == {p: delivery.quantities.get(p, 0) + delivery.missing.get(p, 0) for p in quantities}:
            self.answer(delivery)
            return
        delivery.quantities, delivery.missing = quantities, {}
        self.emit("order changed", delivery.id, "supplier", supplier=supplier, quantities=quantities)
        self.confirm(delivery, quantities)

    def accept(self, order: str, supplier_id: str, lines: dict, quantities: dict[str, int]) -> None:
        """An order the simulation did not place: typed into the system and sent by mail."""
        supplier, case = self.suppliers[supplier_id], self.next_id("PO")
        listed = sum(qty * self.parts[p].price for p, (qty, _) in lines.items())
        factor = sum(qty * price for qty, price in lines.values()) / listed
        self.emit("order received", case, "supplier", supplier=supplier_id, order=order, quantities=quantities)
        due = self.now.date() + timedelta(days=supplier.lead_time_days)
        promised, arrival = working_day_from(due), working_day_from(self._arrival(supplier, due))
        delivery = Delivery(case, case, supplier_id, quantities, factor, promised, promised,
                            self.moment(arrival, 7, 180), recorded=promised)  # fmt: skip
        self.expect(delivery)
        self.confirm(delivery, quantities)
        if arrival > promised:
            told = working_day_from(max(promised - timedelta(days=10), self.now.date() + timedelta(days=1)))
            self.later(self.moment(told, 9), lambda: self.announce_delay(delivery, arrival))

    def expect(self, delivery: Delivery) -> None:
        """Have the goods arrive; a delivery moved since is left to the later call."""
        self.open_deliveries[delivery.id] = delivery
        moment = delivery.arrival

        def arrive():
            # Not if it was moved, or cancelled, since this was arranged.
            if delivery.arrival == moment and self.open_deliveries.get(delivery.id) is delivery:
                del self.open_deliveries[delivery.id]
                self.unloading[delivery.id] = delivery
                self.receive_delivery(delivery)

        self.later(moment, arrive)

    def receive_delivery(self, delivery: Delivery) -> None:
        case, supplier_id, quantities = delivery.id, delivery.supplier, delivery.quantities
        supplier = self.suppliers[supplier_id]
        arrived = self.now
        asked = None
        if self.records:
            # The warehouse takes no more than an order still asks for.
            asked = self.records.open_quantities(self.now, delivery.order)
            accepted = {p: min(q, round(asked.get(p, 0))) for p, q in quantities.items() if asked.get(p, 0) >= 0.5}
            refused = {p: q - accepted.get(p, 0) for p, q in quantities.items() if q > accepted.get(p, 0)}
            missing = delivery.missing.items()
            delivery.missing = {
                p: m for p, q in missing if (m := min(q, round(asked.get(p, 0)) - accepted.get(p, 0))) > 0
            }
            if refused:
                self.emit("delivery refused", case, "logistics", supplier=supplier_id, quantities=refused)
            quantities = delivery.quantities = accepted
            if not quantities:
                del self.unloading[delivery.id]
                return
        late = max(0, (arrived.date() - delivery.promised).days)
        value = sum(qty * self.parts[part].price * delivery.factor for part, qty in quantities.items())
        payable = value * (1 + DOMESTIC_VAT if supplier.country == "PL" else 1)
        rest_expected = None
        if delivery.missing:
            rest_expected = working_day_from(arrived.date() + timedelta(days=delivery.missing_days))
            self.supplier_wrote(case, supplier_id, "part delivery", delivered=quantities,
                                outstanding=delivery.missing, expected=rest_expected)  # fmt: skip

        def inspect(arrived: datetime, late: int):
            nonlocal value, payable
            rules, chance = self.scenario.quality, self.chance["quality"]
            del self.unloading[delivery.id]
            rejected = {}
            for part, qty in quantities.items():
                share = 0.0
                trouble = self.problem(supplier_id)
                if chance.random() < max(rules.defective_lot_probability, trouble.share if trouble else 0.0):
                    share = chance.uniform(*rules.defective_share)
                    rules_here = self.scenario.policy
                    contained = supplier_id in self.investigated
                    if (
                        chance.random()
                        < (rules_here.containment_detection if contained else rules_here.incoming_detection)
                        * self.cover["quality"]
                    ):
                        # The lot is sorted: the defective units are refused and not paid for.
                        rejected[part], share = max(1, round(qty * share)), 0.0
                accepted = qty - rejected.get(part, 0)
                self.part_stock[part] += accepted
                self.part_lots[part].append([case, accepted, share])
            refused = sum(qty * self.parts[part].price * delivery.factor for part, qty in rejected.items())
            payable *= (value - refused) / value
            value -= refused
            data = {"supplier": supplier_id, "days_late": late, "arrived": arrived, "rejected": rejected}
            if delivery.order != case:
                data["order"] = delivery.order
            partly = asked is not None and any(quantities.get(p, 0) < round(q) for p, q in asked.items())
            if delivery.order != case or delivery.missing or partly:
                data |= {"delivered": quantities, "more": bool(delivery.missing)}
            self.emit("goods received", case, "logistics", **data)
            if delivery.missing:
                day = rest_expected
                self.expect(Delivery(f"{case}-B", case, supplier_id, delivery.missing, delivery.factor,
                                     delivery.promised, day, self.moment(day, 7, 180),
                                     recorded=delivery.recorded))  # fmt: skip
            for part, qty in rejected.items():
                self.nonconformity("incoming inspection", case, part, qty, [], supplier_id, supplier=supplier.name)
            # The invoice travels with the goods: ERPNext wants one exchange rate for receipt and invoice.
            self.later(self.now + timedelta(minutes=self.chance["timing"].randrange(60, 240)), invoice)

        def invoice():
            paid = working_day_from(self.now.date() + timedelta(days=supplier.payment_days))
            self.emit("supplier invoice booked", case, "finance", supplier=supplier_id, amount=payable, due=paid)
            self.input_vat[self.now.year, self.now.month] += payable - value
            self.later(self.moment(paid, 11), lambda: self.pay_supplier(case, supplier_id, payable))

        # Unloaded and inspected before it counts as stock.
        self.later(
            arrived + timedelta(minutes=self.chance["timing"].randrange(60, 240)), lambda: inspect(arrived, late)
        )

    def pay_supplier(self, case: str, supplier_id: str, amount: float) -> None:
        """Pay when due, unless that would take the overdraft past its limit; then try again a week later."""
        self.money.accrue(self.now.date())
        if self.money.can_pay(amount):
            self.emit("supplier paid", case, "finance", supplier=supplier_id, amount=amount)
            return
        if case not in self.money.overdue:
            self.money.overdue[case] = supplier_id
            self.emit("supplier payment postponed", case, "finance", supplier=supplier_id, amount=amount)
        later = working_day_from(self.now.date() + timedelta(days=7))
        self.later(self.moment(later, 11), lambda: self.pay_supplier(case, supplier_id, amount))

    def watch_supply(self) -> None:
        """Every morning: which part would run out before the next delivery of it, and what to do about it."""
        rules, today = self.scenario.policy, self.now.date()
        records = self.procurement_records()
        for part in self.parts.values():
            use = self.expected_use(part.id, 20)
            coming = sorted(
                (max(1, _working_days_between(today, line.expected)), line.qty, line.order)
                for line in records.lines
                if line.part == part.id and line.qty > 0
            )
            stock = records.stock.get(part.id, 0) - records.reserved.get(part.id, 0)
            out = next(
                (n for n in range(1, SHORTAGE_LOOKAHEAD + 1)
                 if stock - use * n + sum(q for day, q, _ in coming if day <= n) < 0),
                None,
            )  # fmt: skip
            if not use or out is None:
                continue
            later = [(day, order) for day, _, order in coming if day >= out]
            # An order the supplier never got, such as one typed in by hand, has nothing to hurry.
            if rules.expedite and any(
                self.expedite(delivery)
                for day, order in later
                if day - out >= EXPEDITE_GAP
                for delivery in [d for d in self.open_deliveries.values() if d.order == order]
            ):
                continue
            if rules.second_source and part.second:
                self.buy_elsewhere(part, use, out, later[0][0] if later else None)

    def expedite(self, delivery: Delivery) -> bool:
        """Pay for faster transport, if that brings the goods at least two days sooner."""
        supplier, today = self.suppliers[delivery.supplier], self.now.date()
        day = working_day_from(max(delivery.expected - timedelta(days=supplier.express_saves_days),
                                   today + timedelta(days=3)))  # fmt: skip
        # A supplier that is not delivering at all cannot be hurried.
        stopped = any(o.supplier == supplier.id and o.start <= day <= o.end for o in self.scenario.supply.outages)
        if delivery.expedited or stopped or (delivery.expected - day).days < 2:
            return False
        cost = supplier.express_premium * sum(
            qty * self.parts[part].price * delivery.factor for part, qty in delivery.quantities.items()
        )
        self.freight_due += cost
        delivery.expedited, delivery.expected, delivery.arrival = True, day, self.moment(day, 7, 180)
        self.expect(delivery)
        self.emit("delivery expedited", delivery.id, "procurement", supplier=supplier.id, expected=day,
                  cost=round(cost, 2))  # fmt: skip
        answered = self.now + timedelta(minutes=self.chance["mail"].randrange(60, 180))
        self.later(
            answered,
            lambda: self.supplier_wrote(delivery.id, supplier.id, "new date", expected=day, was=delivery.promised),
        )
        return True

    def buy_elsewhere(self, part, use: float, out: int, next_due: int | None) -> None:
        """Bridge the gap with the second supplier, once it is close enough that ordering cannot wait."""
        supplier = self.suppliers[part.second.supplier]
        lead = round(supplier.lead_time_days * 5 / 7)
        if out > lead + 5 or (next_due is not None and next_due <= max(out, lead) + 2):
            return
        gap = min(20, (next_due or out + 20) - max(out, lead) + 5)
        qty = math.ceil(use * gap / policy.PURCHASE_LOT) * policy.PURCHASE_LOT
        self.order_parts(supplier.id, {part.id: qty}, part.second.price_factor)

    def _arrival(self, supplier, promised: date) -> date:
        """When the goods really come: late as often as the supplier is, and not during an outage."""
        rules, chance = self.scenario.supply, self.chance["supply"]
        arrival = promised
        if rules.late_deliveries and chance.random() > supplier.on_time:
            delay = supplier.lead_time_days * chance.uniform(*rules.delay_share)
            arrival += timedelta(days=max(2, round(delay)))
        for outage in rules.outages:
            if outage.supplier == supplier.id and outage.start <= arrival <= outage.end:
                arrival = outage.end + timedelta(days=1)
        return arrival

    # Shipping and money

    def ship(self) -> None:
        def priority(order: SalesOrder):
            return policy.PRIORITY[self.customers[order.customer].segment], order.due, order.id

        book = self.order_book() if self.records else None
        # What the warehouse believes is in stock, from its records; the goods themselves are `self.finished`.
        believed = Counter(self.records.finished_stock(self.now)) if self.records else self.finished
        for order in sorted(self.open_orders(book), key=priority):
            # Orders from stock and B2B orders leave on the due date the order book gives, not before.
            leaves = date.fromisoformat(book[order.id]) if book else order.due
            if leaves > self.now.date() or believed[order.product] < order.qty:
                continue
            if self.finished[order.product] < order.qty:
                # The records promise what the shelves do not have: nothing leaves, and it is noticed once a day.
                if self.short_picks.get(order.id) != self.now.date():
                    self.short_picks[order.id] = self.now.date()
                    self.emit("pick failed", order.id, "logistics", product=order.product, qty=order.qty,
                              recorded=believed[order.product], found=self.finished[order.product])  # fmt: skip
                continue
            # A short-handed warehouse does not get everything out in one go.
            if self.cover["logistics"] < 1 and self.chance["logistics"].random() > self.cover["logistics"]:
                continue
            self.finished[order.product] -= order.qty
            if self.records:
                believed[order.product] -= order.qty
            taken = _take(self.finished_lots[order.product], order.qty)
            order.shipped = self.now
            late = max(0, (self.now.date() - order.due).days)
            self.record[order.customer].append(not late)
            value = order.qty * order.price
            cost = order.qty * economics.material_cost(self.enterprise, self.products[order.product])
            self.emit("goods shipped", order.id, "logistics", customer=order.customer, product=order.product,
                      qty=order.qty, due=order.due, days_late=late, value=value, material_cost=cost,
                      lots=[[lot, qty] for lot, qty, _ in taken])  # fmt: skip
            self.profit[self.now.year, self.now.month] += value - cost
            self._penalise(order, late)
            self.complain(order, taken)
            delay = timedelta(minutes=self.chance["timing"].randrange(20, 120))
            self.later(self.now + delay, lambda o=order: self.invoice(o))

    def _penalise(self, order: SalesOrder, days_late: int) -> None:
        rules = self.scenario.penalties
        if days_late and self.customers[order.customer].segment == "oem" and rules.oem_per_day:
            value = order.qty * order.price
            self.penalties_due += value * min(rules.oem_cap, rules.oem_per_day * days_late)

    def invoice(self, order: SalesOrder) -> None:
        customer = self.customers[order.customer]
        value = order.qty * order.price
        payable = value * (1 + DOMESTIC_VAT if customer.country == "PL" else 1)
        self.emit("sales invoice issued", order.id, "finance", customer=customer.id, amount=payable,
                  due=self.now.date() + timedelta(days=customer.payment_days))  # fmt: skip
        self.output_vat[self.now.year, self.now.month] += payable - value
        due = self.now.date() + timedelta(days=customer.payment_days)
        rules, chance = self.scenario.payments, self.chance["payments"]
        # Consumers in the web shop pay when they buy.
        if customer.payment_days and chance.random() < rules.late_probability:
            due += timedelta(days=chance.randint(*rules.late_days))
        moment = max(self.moment(working_day_from(due), 13), self.now + timedelta(minutes=5))
        self.later(
            moment, lambda: self.emit("customer paid", order.id, "finance", customer=customer.id, amount=payable)
        )

    def stock_value(self) -> float:
        """Parts and finished goods at material cost, EUR."""
        parts = sum(qty * self.parts[p].price for p, qty in self.part_stock.items())
        finished = sum(
            qty * economics.material_cost(self.enterprise, self.products[p]) for p, qty in self.finished.items()
        )
        return parts + finished

    def vat_returns(self):
        """Each month's VAT is declared and paid by the 25th of the next one. An excess of input VAT carries over."""
        carried = 0.0
        for year, month, following in months(START):
            yield self.until(self.moment(working_day_from(following.replace(day=25)), 9))
            case = f"VAT-{year}-{month:02d}"
            output, paid_on_purchases = self.output_vat[year, month], self.input_vat[year, month]
            net = output - paid_on_purchases - carried
            carried = max(0.0, -net)
            self.emit(
                "vat return filed", case, "finance", year=year, month=month, output=output, input=paid_on_purchases
            )
            if net > 0:
                self.later(
                    self.now + timedelta(minutes=self.chance["timing"].randrange(30, 180)),
                    lambda c=case, a=net: self.emit("vat paid", c, "finance", amount=a),
                )

    def cit_advances(self):
        """Income tax on the year's profit so far, less what was advanced, is due on the 20th of the next month."""
        advanced = 0.0
        for year, month, following in months(START):
            yield self.until(self.moment(working_day_from(following.replace(day=20)), 9))
            case = f"CIT-{year}-{month:02d}"
            if month == 1:
                advanced = 0.0
            so_far = sum(self.profit[year, m] for m in range(1, month + 1))
            amount = max(0.0, so_far * CIT_RATE - advanced)
            advanced += amount
            self.emit("income tax advance declared", case, "finance", year=year, month=month, amount=amount)
            if amount:
                self.later(
                    self.now + timedelta(minutes=self.chance["timing"].randrange(30, 180)),
                    lambda c=case, a=amount: self.emit("income tax paid", c, "finance", amount=a),
                )

    def close_month(self, year: int, month: int) -> None:
        """Set the month's results beside the budget."""
        budget = Counter()
        season = self.scenario.demand.season
        rate = rates.rate_for(START + timedelta(days=1), self.published_rates)
        for _, account, values in self.money.budget(season, rate):
            item = {"7": "revenue"}.get(account[0]) if account != "710" else "materials"
            item = item or {"405": "personnel", "406": "personnel", "400": "depreciation"}.get(account, "overheads")
            budget[item] += values[month - 1]
        items = ("revenue", "materials", "personnel", "overheads", "depreciation", "interest")
        self.emit("month closed", f"CLOSE-{year}-{month:02d}", "finance", year=year, month=month,
                  actual={k: round(self.money.actual[year, month, k], 2) for k in items},
                  budget={k: round(budget[k], 2) for k in items}, cash=round(self.money.cash, 2))  # fmt: skip

    def month_end(self):
        """Payroll and overheads are booked on the last working day and paid on their statutory days."""
        company = self.enterprise.company
        other = company.other_annual_costs / 12
        for year, month, following in months(START):
            last = following - timedelta(days=1)
            while not is_working_day(last):
                last -= timedelta(days=1)
            yield self.until(self.moment(last, 16))
            case = f"MONTH-{year}-{month:02d}"
            depreciation = self.money.depreciate()
            self.emit("depreciation posted", f"DEP-{year}-{month:02d}", "finance", amounts={"070": depreciation})
            self.money.accrue(last)
            interest = round(self.money.interest, 2)
            if interest:
                self.emit("interest charged", f"INT-{year}-{month:02d}", "finance", amount=interest)
            rate = rates.rate_for(last, self.published_rates)
            departments = {}
            for d in self.enterprise.departments:
                count = sum(p.department == d.id for p in self.staff.people)
                cost = count * d.annual_cost / 12 + self.overtime_due.pop(d.id, 0.0)
                departments[d.name] = payroll(cost, max(1, count), rate)
            recruiting, self.recruiting_due = self.recruiting_due, 0.0
            costs = {"departments": departments, "other": other + recruiting, "penalties": round(self.penalties_due, 2),
                     "claims": round(self.claims_due, 2), "freight": round(self.freight_due, 2)}  # fmt: skip
            self.penalties_due = self.claims_due = self.freight_due = 0.0
            employed = sum(d["gross"] + d["employer"] for d in departments.values())
            self.profit[year, month] -= (
                employed + costs["other"] + costs["penalties"] + costs["claims"] + costs["freight"]
            )
            self.profit[year, month] -= depreciation + interest
            self.emit("monthly costs booked", case, "finance", costs=costs, stock_eur=self.stock_value())
            self.close_month(year, month)
            owed = {key: sum(d[key] for d in departments.values()) for key in ("net", "zus", "pit")}
            for activity, day, amount in [
                (
                    "salaries and overheads paid",
                    10,
                    owed["net"] + costs["other"] + costs["penalties"] + costs["claims"] + costs["freight"],
                ),
                ("social insurance paid", 15, owed["zus"]),
                ("payroll tax paid", 20, owed["pit"]),
            ]:
                moment = self.moment(working_day_from(following.replace(day=day)), 10)
                self.later(moment, lambda a=activity, c=case, v=amount: self.emit(a, c, "finance", amount=v))


def _working_days_after(day: date, count: int) -> date:
    for _ in range(count):
        day = working_day_from(day + timedelta(days=1))
    return day


def _working_days_between(first: date, last: date) -> int:
    return sum(is_working_day(first + timedelta(days=i)) for i in range(1, (last - first).days + 1))


def _take(lots: deque, qty: float) -> list[tuple[str, float, float]]:
    """Take a quantity from the oldest lots: what was taken as (lot, quantity, defective share)."""
    taken = []
    while qty > 1e-6 and lots:
        lot = lots[0]
        amount = min(qty, lot[1])
        taken.append((lot[0], amount, lot[2]))
        lot[1] -= amount
        qty -= amount
        if lot[1] <= 1e-6:
            lots.popleft()
    return taken
