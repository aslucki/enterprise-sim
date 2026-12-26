"""Planning: what will be sold, what to make when, which order a line takes next, when stations are serviced."""

import math
from collections import Counter
from datetime import date, datetime

from opslab import economics
from opslab.sim.calendar import working_day_from, working_days_between
from opslab.sim.company import policy
from opslab.sim.interface import WorkOrder
from opslab.sim.scenario import Policy

LEVEL_WEIGHT = 0.04  # of last week's orders in the sales level: they are too lumpy to follow closely
SCHEDULE_WEEKS = 12  # published in the forecast


class Planning:
    def __init__(self, company):
        self.company, self.kernel = company, company.kernel
        enterprise = self.enterprise = company.enterprise
        self.products = {p.id: p for p in enterprise.products}
        self.lines = {line.id: line for line in enterprise.lines}
        self.segment = {p: c.segment for c in enterprise.customers for p in c.demand}
        annual = economics.demand(enterprise)
        working_days = enterprise.company.working_days_per_year
        self.daily_demand = {p: annual[p] / working_days for p in self.products}
        self.daily_use = Counter()
        for product in enterprise.products:
            for part, qty in product.bom.items():
                self.daily_use[part] += qty * self.daily_demand[product.id]
        self.schedule: list[tuple[date, Counter]] = []  # what the company expects in the weeks ahead
        self.level = dict.fromkeys(self.products, 1.0)  # demand against the plan, as observed
        self.recent = Counter()  # ordered last week by all but the OEM
        self.published = None  # the month of the last published forecast
        self.queue: list[WorkOrder] = []

    # Forecast

    def week_started(self, monday: date) -> None:
        self._forecast(monday)
        if monday.month != self.published:
            self.published = monday.month
            self._publish_forecast(monday)

    def _forecast(self, monday: date) -> None:
        """What the company expects each week ahead: the OEM's schedule, and its own guess for everyone else.

        The guess is the sales plan and season, corrected by how much was ordered lately.
        """
        season = self.company.season
        usual = Counter()
        for customer in self.enterprise.customers:
            if customer.segment != "oem":
                for product, annual in customer.demand.items():
                    usual[product] += annual / 52
        for product, average in usual.items():
            ratio = self.recent[product] / (average * season[_previous_week(monday).month - 1])
            self.level[product] += LEVEL_WEIGHT * (ratio - self.level[product])
        self.recent.clear()

        self.schedule = []
        for day, called_off in self.company.customers.schedule_ahead():
            wanted = Counter()
            for product, average in usual.items():
                wanted[product] = average * season[day.month - 1] * self.level[product]
            for product, qty in called_off:
                wanted[product] += qty
            self.schedule.append((day, wanted))

    def _publish_forecast(self, monday: date) -> None:
        items = [[product, day, round(qty)] for day, wanted in self.schedule[:SCHEDULE_WEEKS]
                 for product, qty in sorted(wanted.items())]  # fmt: skip
        self.kernel.later(
            self.kernel.moment(working_day_from(monday), 8, stream="forecast"),
            lambda: self.kernel.emit("forecast issued", self.kernel.next_id("FC"), "planning", items=items),
        )

    def expected_use(self, part: str, working_days: float) -> float:
        """Average use of a part per working day over the coming days, by what the company expects to sell."""
        if self.company.policy.planning == "average" or not self.schedule:
            return self.daily_use[part]
        weeks = max(1.0, working_days / 5)
        total = 0.0
        for i in range(math.ceil(weeks)):
            _, wanted = self.schedule[min(i, len(self.schedule) - 1)]
            week = sum(qty * self.products[p].bom.get(part, 0) for p, qty in wanted.items())
            total += week * min(1.0, weeks - i)
        # Weekly quantities are a 52nd of a year's demand; holidays make a working week a little more than that.
        return total / weeks * 52 / self.enterprise.company.working_days_per_year

    # Production

    def safety(self, product: str, rules: Policy | None = None) -> int:
        days = (rules or self.company.policy).finished_safety_days[self.segment[product]]
        return round(self.daily_demand[product] * days / 100) * 100

    def _max_lot(self, product: str) -> float:
        """What the line makes of this product in one day."""
        p = self.products[product]
        line = self.lines[p.line]
        hours = line.shifts * self.enterprise.company.hours_per_shift
        return hours * 3600 * line.oee / p.cycle_time * self.company.policy.lot_days

    def plan_production(self) -> None:
        if not self.company.does("planning.release"):
            return
        wanted = Counter()
        for order in self.company.sales.open_orders():
            wanted[order.product] += order.qty
        finished = self._finished()
        scheduled = Counter(self._being_made())
        for work in self._waiting():
            scheduled[work.product] += work.qty
        early = self._early()
        parts = self._free_parts() if self.company.policy.release_within_parts else None
        for product in self.products:
            while True:
                qty = policy.production_quantity(
                    wanted[product],
                    self.safety(product) + early[product],
                    finished[product],
                    scheduled[product],
                    self._max_lot(product),
                )
                if self.company.policy.fixed_lots:
                    short = (
                        wanted[product] + self.safety(product) + early[product] - finished[product] - scheduled[product]
                    )
                    qty = max(policy.SMALLEST_LOT, int(self._max_lot(product))) if short > 0 else 0
                if qty and parts is not None:
                    qty = self._take_parts(product, qty, parts)
                if not qty:
                    break
                scheduled[product] += qty
                work = WorkOrder(self.kernel.next_id("WO"), product, qty)
                self.queue.append(work)
                self.kernel.emit("work order released", work.id, "planning", product=product, qty=qty)

    def _early(self) -> Counter:
        """Units to make now for weeks not yet ordered: a fixed look ahead, or what a line cannot make in time."""
        rules, today = self.company.policy, self.kernel.now.date()
        # A week that has begun is already in the order book, as far as it will be.
        weeks = [(monday, wanted) for monday, wanted in self.schedule if monday > today]
        early = Counter()
        if rules.release_ahead_days:
            for monday, wanted in weeks:
                share = min(1.0, max(0.0, (rules.release_ahead_days - working_days_between(today, monday) + 1) / 5))
                for product, qty in wanted.items():
                    early[product] += share * qty
        for product, qty in self._levelled(weeks[: rules.level_weeks]).items():
            early[product] = max(early[product], qty)
        return early

    def _levelled(self, weeks: list) -> Counter:
        """What must be made before its week, because from then on a line has less time than the demand needs."""
        rules, hours = self.company.policy, self.enterprise.company.hours_per_shift
        early = Counter()
        for line in self.lines.values():
            time = 5 * line.shifts * hours * 3600 * line.oee * rules.level_load
            load = available = excess = 0.0
            ahead = Counter()
            for _, wanted in weeks:
                for product, qty in wanted.items():
                    if self.products[product].line == line.id:
                        load += qty * self.products[product].cycle_time
                        ahead[product] += qty
                available += time
                if load - available > excess:
                    excess = load - available
                    share = excess / load
                    due = {product: qty * share for product, qty in ahead.items()}
            if excess:
                early.update(due)
        return early

    def _free_parts(self) -> Counter:
        records = self.company.purchasing.records()
        free = Counter(records.stock)
        free.subtract(records.reserved)
        return free

    def _take_parts(self, product: str, qty: int, free: Counter) -> int:
        """The quantity the free parts allow, in whole lots; those parts are then spoken for."""
        bom = self.products[product].bom
        possible = min(free[part] / per_unit for part, per_unit in bom.items())
        qty = min(qty, max(0, int(possible // policy.PRODUCTION_LOT) * policy.PRODUCTION_LOT))
        for part, per_unit in bom.items():
            free[part] -= per_unit * qty
        return qty

    def _urgency(self, work: WorkOrder) -> tuple:
        """OEM orders first, then B2B by due date, then stock replenishment."""
        waiting = [o for o in self.company.sales.open_orders() if o.product == work.product]
        covered = self._finished()[work.product] + self._being_made().get(work.product, 0)
        for order in sorted(waiting, key=lambda o: o.due):
            covered -= order.qty
            if covered < 0:
                return policy.PRIORITY[self.company.sales.segment(order)], order.due, 0.0, work.id
        last = max(policy.PRIORITY.values())
        if self.company.policy.sequence_by_cover:
            covered = self._finished()[work.product] + self._being_made().get(work.product, 0)
            return last, date.max, covered / self.daily_demand[work.product], work.id
        return last, date.max, 0.0, work.id

    def review_drafts(self) -> None:
        """With somebody else deciding what to make, the planner goes through the drafts and releases them."""
        records = self.company.records
        if self.company.does("planning.release") or not records:
            return
        chance = self.kernel.chance["planner"]
        attention = self.company.people.cover["manufacturing"] * (1 - self.company.policy.draft_passed_over)
        for name, product, qty, _ in records.draft_work_orders(self.kernel.now):
            # One passed over is still a draft at the next review.
            if chance.random() < attention:
                self.kernel.emit("work order approved", name, "planning", product=product, qty=qty)

    # What the records say there is. Without ERPNext the world's own bookkeeping stands in, as in books.py.

    def _finished(self) -> dict[str, float]:
        records = self.company.records
        return Counter(records.finished_stock(self.kernel.now)) if records else self.company.plant.finished

    def _being_made(self) -> dict[str, float]:
        """Units still to come from work orders already started."""
        records = self.company.records
        return records.being_made(self.kernel.now) if records else self.company.plant.in_production

    def _waiting(self) -> list[WorkOrder]:
        """Work orders released and not started: anyone may have added, changed or cancelled one in ERPNext."""
        records = self.company.records
        if not records:
            return self.queue
        return [
            WorkOrder(name, product, qty, datetime.fromisoformat(planned))
            for name, product, qty, planned in records.work_orders(self.kernel.now)
        ]

    def queued(self, line_id: str) -> list[WorkOrder]:
        """What the line may start now."""
        now = self.kernel.now
        return [
            w
            for w in self._waiting()
            if self.products[w.product].line == line_id
            and (w.planned is None or w.planned <= now)
            and not self._takes_from_oem(w)
        ]

    def _takes_from_oem(self, work: WorkOrder) -> bool:
        """Whether making this would use parts being kept for the OEM's products."""
        days = self.company.policy.oem_reserve_days
        if not days or self.segment[work.product] == "oem":
            return False
        stock = self.company.purchasing.records().stock
        for part, per_unit in self.products[work.product].bom.items():
            kept = days * sum(
                self.daily_demand[p.id] * p.bom.get(part, 0)
                for p in self.enterprise.products
                if self.segment[p.id] == "oem"
            )
            if kept and stock.get(part, 0) - per_unit * work.qty < kept:
                return True
        return False

    def next_work(self, ready: list[WorkOrder]) -> WorkOrder:
        if len(ready) == 1:
            return ready[0]
        if not self.company.does("planning.sequence"):
            return min(ready, key=lambda w: (w.planned or datetime.min, w.id))
        return min(ready, key=self._urgency)

    def work_started(self, work: WorkOrder) -> None:
        self.queue = [w for w in self.queue if w.id != work.id]

    def backlog_days(self, line_id: str) -> float:
        """Days of work waiting for a line: what a new order would queue behind."""
        line = self.lines[line_id]
        seconds = sum(
            w.qty * self.products[w.product].cycle_time
            for w in self._waiting()
            if self.products[w.product].line == line_id
        )
        return seconds / 3600 / line.oee / (line.shifts * self.enterprise.company.hours_per_shift)

    def promise_days(self, product: str, qty: int) -> float:
        """Days from now at which a new order of this size can be offered."""
        line = self.products[product].line
        if not self.company.policy.promise_from_demand:
            return self.backlog_days(line)
        ordered = Counter({product: qty})
        for order in self.company.sales.open_orders():
            ordered[order.product] += order.qty
        stock, coming, released = self._finished(), self._being_made(), Counter()
        for work in self._waiting():
            released[work.product] += work.qty
        seconds = sum(
            max(released[p.id], ordered[p.id] + self.safety(p.id) - stock.get(p.id, 0) - coming.get(p.id, 0))
            * p.cycle_time
            for p in self.enterprise.products
            if p.line == line
        )
        data = self.lines[line]
        working = seconds / 3600 / data.oee / (data.shifts * self.enterprise.company.hours_per_shift)
        return max(working, self._parts_in(product, qty) + working) * 7 / 5

    def _parts_in(self, product: str, qty: int) -> int:
        """Working days until the parts for this order are there, over what released work already needs."""
        records, today = self.company.purchasing.records(), self.kernel.now.date()
        wait = 0
        for part, per_unit in self.products[product].bom.items():
            free = records.stock.get(part, 0) - records.reserved.get(part, 0)
            for line in sorted((x for x in records.lines if x.part == part), key=lambda x: x.expected):
                if free >= per_unit * qty:
                    break
                free += line.qty
                wait = max(wait, working_days_between(today, line.expected))
        return wait

    # Maintenance

    def service_due(self, station, wear: float) -> bool:
        return wear >= station.service_every * 60 * self.company.policy.service_interval_factor


def _previous_week(monday: date) -> date:
    return date.fromordinal(monday.toordinal() - 7)
