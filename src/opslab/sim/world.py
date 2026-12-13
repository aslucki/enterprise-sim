"""The company and its surroundings in simulated time. Every change is reported as a dated event."""

import random
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta

import simpy

from opslab import economics
from opslab.profile import Enterprise, Line
from opslab.sim import policy
from opslab.sim.calendar import is_working_day, schedule, working_day_from

START = date(2026, 1, 1)
OPENING_CASH = 3_000_000  # EUR
DEMAND_SPREAD = 0.15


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
    shipped: datetime | None = None


@dataclass
class WorkOrder:
    id: str
    product: str
    qty: int


class World:
    def __init__(self, enterprise: Enterprise, seed: int, emit):
        self.enterprise = enterprise
        self.rng = random.Random(seed)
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
        self.part_target = {
            p: policy.part_target(self.daily_use[p], self.suppliers[self.parts[p].supplier].lead_time_days)
            for p in self.parts
        }

        self.part_stock = {p: float(round(self.part_target[p])) for p in self.parts}
        self.finished = {p: self._safety(p) for p in self.products}
        self.on_order = Counter()
        self.sales_orders: list[SalesOrder] = []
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

    def moment(self, day: date, hour: int, spread_minutes: int = 45) -> datetime:
        return datetime.combine(day, time(hour)) + timedelta(seconds=self.rng.randrange(spread_minutes * 60))

    def emit(self, activity: str, case: str, actor: str, **data) -> None:
        self.emit_event(Event(self.now, activity, case, actor, data))

    def next_id(self, prefix: str) -> str:
        self.counts[prefix] += 1
        return f"{prefix}-{self.counts[prefix]:05d}"

    def later(self, moment: datetime, action) -> None:
        def process():
            yield self.until(moment)
            action()

        self.env.process(process())

    def daily(self, hour: int, action, weekday: int | None = None):
        day = START
        while True:
            day += timedelta(days=1)
            if not is_working_day(day) or (weekday is not None and day.weekday() != weekday):
                continue
            yield self.until(self.moment(day, hour, 20))
            action()

    def run(self, last_day: date) -> None:
        self.emit("opening balances", "OPEN", "finance", cash_eur=OPENING_CASH, parts=dict(self.part_stock),
                  finished={p: q for p, q in self.finished.items() if q})  # fmt: skip
        self.env.process(self.demand())
        self.env.process(self.daily(5, self.plan_production))
        # Weekly purchasing; 0 is Monday.
        self.env.process(self.daily(9, self.purchase, weekday=0))
        for hour in (10, 15):
            self.env.process(self.daily(hour, self.ship))
        for line in self.lines.values():
            self.env.process(self.run_line(line))
        self.env.process(self.month_end())
        end = datetime.combine(last_day + timedelta(days=1), time())
        self.env.run(until=(end - datetime.combine(START, time())) / timedelta(minutes=1))

    # Customers

    def demand(self):
        """Each customer orders each of its products once a week; the OEM always on Monday morning."""
        monday = START + timedelta(days=7 - START.weekday())
        while True:
            week = []
            for customer in self.customers.values():
                for product, annual in customer.demand.items():
                    step = 100 if customer.segment == "oem" else 10
                    spread = self.rng.uniform(1 - DEMAND_SPREAD, 1 + DEMAND_SPREAD)
                    qty = max(step, round(annual / 52 * spread / step) * step)
                    oem = customer.segment == "oem"
                    day = working_day_from(monday + timedelta(days=0 if oem else self.rng.randrange(5)))
                    week.append((self.moment(day, 7 if oem else self.rng.randrange(8, 16)), customer.id, product, qty))
            for moment, customer, product, qty in sorted(week):
                yield self.until(moment)
                self.take_order(customer, product, qty)
            monday += timedelta(days=7)
            yield self.until(datetime.combine(monday, time()))

    def take_order(self, customer: str, product: str, qty: int) -> None:
        due = working_day_from(self.now.date() + timedelta(days=self.customers[customer].lead_time_days))
        order = SalesOrder(self.next_id("SO"), customer, product, qty, due)
        self.sales_orders.append(order)
        self.emit("sales order received", order.id, "sales", customer=customer, product=product, qty=qty, due=due)

    def open_orders(self) -> list[SalesOrder]:
        return [o for o in self.sales_orders if not o.shipped]

    # Production

    def _safety(self, product: str) -> int:
        days = policy.FINISHED_SAFETY_DAYS[self.segment[product]]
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
        while True:
            # A minute of work placed from now tells when the line is next staffed.
            opening = schedule(self.now, 1, line.shifts, hours)[0][0]
            yield self.until(opening)
            ready = [w for w in self.queue if self.products[w.product].line == line.id and self._has_parts(w)]
            if not ready:
                yield self.env.timeout(60)
                continue
            work = min(ready, key=self._urgency)
            self.queue.remove(work)
            product = self.products[work.product]
            for part, per_unit in product.bom.items():
                self.part_stock[part] -= per_unit * work.qty
            self.in_production[work.product] += work.qty
            minutes = work.qty * product.cycle_time / line.oee / 60
            segments = schedule(self.now, minutes, line.shifts, hours)
            self.emit("production started", work.id, line.id, product=work.product, qty=work.qty)
            yield self.until(segments[-1][1])
            self.in_production[work.product] -= work.qty
            self.finished[work.product] += work.qty
            self.busy_minutes[line.id] += minutes
            self.emit("production finished", work.id, line.id, product=work.product, qty=work.qty, segments=segments)

    # Procurement

    def purchase(self) -> None:
        reserved = Counter()
        for work in self.queue:
            for part, per_unit in self.products[work.product].bom.items():
                reserved[part] += per_unit * work.qty
        needed: dict[str, dict[str, int]] = {}
        for part in self.parts.values():
            qty = policy.purchase_quantity(
                self.part_target[part.id], self.part_stock[part.id], self.on_order[part.id], reserved[part.id]
            )
            if qty:
                needed.setdefault(part.supplier, {})[part.id] = qty
        for supplier_id, quantities in needed.items():
            self.order_parts(supplier_id, quantities)

    def order_parts(self, supplier_id: str, quantities: dict[str, int]) -> None:
        supplier = self.suppliers[supplier_id]
        case = self.next_id("PO")
        self.on_order.update(quantities)
        self.emit("purchase order sent", case, "procurement", supplier=supplier_id, quantities=quantities)
        arrival = working_day_from(self.now.date() + timedelta(days=supplier.lead_time_days))

        def receive():
            for part, qty in quantities.items():
                self.on_order[part] -= qty
                self.part_stock[part] += qty
            self.emit("goods received", case, "logistics", supplier=supplier_id)
            # The invoice travels with the goods: ERPNext wants one exchange rate for receipt and invoice.
            self.later(self.now + timedelta(minutes=self.rng.randrange(60, 240)), invoice)

        def invoice():
            self.emit("supplier invoice booked", case, "finance", supplier=supplier_id)
            paid = working_day_from(self.now.date() + timedelta(days=supplier.payment_days))
            self.later(self.moment(paid, 11), lambda: self.emit("supplier paid", case, "finance", supplier=supplier_id))

        self.later(self.moment(arrival, 7, 180), receive)

    # Shipping and money

    def ship(self) -> None:
        def priority(order: SalesOrder):
            return policy.PRIORITY[self.customers[order.customer].segment], order.due, order.id

        for order in sorted(self.open_orders(), key=priority):
            # Orders from stock and B2B orders leave on the due date, not before.
            if order.due > self.now.date() or self.finished[order.product] < order.qty:
                continue
            self.finished[order.product] -= order.qty
            order.shipped = self.now
            self.emit("goods shipped", order.id, "logistics", customer=order.customer, product=order.product,
                      qty=order.qty, on_time=self.now.date() <= order.due)  # fmt: skip
            self.later(self.now + timedelta(minutes=self.rng.randrange(20, 120)), lambda o=order: self.invoice(o))

    def invoice(self, order: SalesOrder) -> None:
        customer = self.customers[order.customer]
        self.emit("sales invoice issued", order.id, "finance", customer=customer.id)
        due = working_day_from(self.now.date() + timedelta(days=customer.payment_days))
        moment = max(self.moment(due, 13), self.now + timedelta(minutes=5))
        self.later(moment, lambda: self.emit("customer paid", order.id, "finance", customer=customer.id))

    def month_end(self):
        # Monthly amounts in EUR. Depreciation is part of "other" and is treated as paid like the rest.
        departments = {d.name: d.headcount * d.annual_cost / 12 for d in self.enterprise.departments}
        other = self.enterprise.company.other_annual_costs / 12
        costs = {"departments": departments, "other": other}
        year, month = START.year, START.month
        while year == START.year:
            following = date(year + month // 12, month % 12 + 1, 1)
            last = following - timedelta(days=1)
            while not is_working_day(last):
                last -= timedelta(days=1)
            yield self.until(self.moment(last, 16))
            case = f"MONTH-{month:02d}"
            self.emit("monthly costs booked", case, "finance", costs=costs)
            paid = working_day_from(following + timedelta(days=9))
            self.later(
                self.moment(paid, 10),
                lambda c=case: self.emit("monthly costs paid", c, "finance", costs=costs),
            )
            year, month = following.year, following.month
