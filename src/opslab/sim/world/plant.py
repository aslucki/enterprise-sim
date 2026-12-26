"""Goods and machines: stock and its lots, lines that run, break down and drift, and what goes wrong inside them."""

import math
import random
from collections import Counter, deque

from opslab import economics, measure
from opslab.profile import Line, Station
from opslab.sim.calendar import schedule
from opslab.sim.handover import Handover
from opslab.sim.interface import WorkOrder
from opslab.sim.kernel import START, Kernel
from opslab.sim.scenario import StockErrors
from opslab.sim.world import problems
from opslab.sim.world.staff import OPERATORS

OPENING_LOT = "OPENING"


class Plant:
    def __init__(self, enterprise, kernel: Kernel, scenario, handovers: list[Handover], people):
        self.enterprise, self.kernel, self.scenario, self.people = enterprise, kernel, scenario, people
        self.company = None
        self.handovers = sorted(handovers, key=lambda h: h.start)
        self.products = {p.id: p for p in enterprise.products}
        self.lines = {line.id: line for line in enterprise.lines}
        days = enterprise.company.working_days_per_year
        self.daily_demand = {p: q / days for p, q in economics.demand(enterprise).items()}
        # Running minutes since each station was last serviced. A new year does not start with a fresh plant.
        self.wear = {
            s.id: kernel.chance[line.id].uniform(0, s.service_every * 60)
            for line in enterprise.lines
            for s in line.stations
        }
        production = scenario.production
        self.performance = (measure.stored() if production.use_measurements else {}) | production.performance
        self.part_stock: dict[str, float] = {}
        self.finished: dict[str, float] = {}
        # First in, first out: [lot, quantity, share of it that is defective]. The lot of a part is the purchase
        # it came with, the lot of a product the work order that made it.
        self.part_lots: dict[str, deque] = {}
        self.finished_lots: dict[str, deque] = {}
        self.in_production: dict[str, int] = Counter()
        self.busy_minutes = Counter()
        quality = scenario.quality
        self.problems = {
            line.id: problems.history(kernel.seed, line.id, quality.line_problems, quality.line_problem_scrap,
                                      quality.problem_days, START, tuple(s.id for s in line.stations))
            for line in enterprise.lines
        } | {
            s.id: problems.history(kernel.seed, s.id, quality.supplier_problems, (quality.supplier_problem_lots,) * 2,
                                   quality.problem_days, START)
            for s in enterprise.suppliers
        }  # fmt: skip
        if quality.latent_share:
            for line in enterprise.lines:
                chance = random.Random(f"{kernel.seed}-latent-{line.id}")
                for problem in self.problems[line.id]:
                    problem.latent = chance.random() < quality.latent_share
        self.vanished = Counter()  # parts gone without anyone writing it down
        self.last_made: dict[str, str] = {}  # by line: the product it is set up for

    # Stock

    def open_stock(self, parts: dict[str, float], finished: dict[str, float]) -> None:
        self.part_stock, self.finished = dict(parts), dict(finished)
        self.part_lots = {p: deque([[OPENING_LOT, q, 0.0]]) for p, q in parts.items()}
        self.finished_lots = {p: deque([[OPENING_LOT, q, 0.0]] if q else []) for p, q in finished.items()}

    def consume(self, part: str, qty: float) -> list[tuple[str, float, float]]:
        self.part_stock[part] -= qty
        taken = _take(self.part_lots[part], qty)
        errors = self.scenario.stock
        if errors.loss_rate:
            lost = min(self.part_stock[part], qty * errors.loss_rate * self.kernel.chance["losses"].uniform(0.5, 1.5))
            self.part_stock[part] -= lost
            _take(self.part_lots[part], lost)
            if not errors.loss_recorded:
                self.vanished[part] += lost
        return taken

    def store(self, part: str, lot: str, qty: float, defective: float) -> None:
        self.part_stock[part] += qty
        self.part_lots[part].append([lot, qty, defective])

    def pick(self, product: str, qty: int) -> list[tuple[str, float, float]] | None:
        """Take finished goods off the shelves, or nothing if there are not enough."""
        if self.finished[product] < qty:
            return None
        self.finished[product] -= qty
        return _take(self.finished_lots[product], qty)

    def restock(self, product: str, lots: tuple) -> None:
        """Goods that come back are the first to leave again."""
        self.finished[product] += sum(qty for _, qty, _ in lots)
        for lot in reversed(lots):
            self.finished_lots[product].appendleft(list(lot))

    # What is wrong

    def _problem(self, target: str) -> problems.Problem | None:
        return problems.active(self.problems[target], self.kernel.now)

    def inspect(self, part: str, supplier: str, qty: float, detection: float) -> tuple[int, float]:
        """A delivered lot: whether it is defective, and whether inspection of this reach notices. Returns the units
        sorted out, and the share of defective ones among those that stay."""
        rules, chance = self.scenario.quality, self.kernel.chance["quality"]
        share = 0.0
        trouble = self._problem(supplier)
        if chance.random() < max(rules.defective_lot_probability, trouble.share if trouble else 0.0):
            share = chance.uniform(*rules.defective_share)
            if chance.random() < detection * self.people.cover["quality"]:
                # The lot is sorted: the defective units are refused and not paid for.
                return max(1, round(qty * share)), 0.0
        return 0, share

    def investigate(self, target: str, success: float) -> tuple[str, str]:
        """Look for the cause on a line or at a supplier and try to remove it: the outcome, and the station."""
        problem = self._problem(target)
        if not problem:
            return "no lasting cause found", ""
        if self.kernel.chance["actions"].random() < success:
            problem.removed = True
            return "cause removed", problem.station
        return "not effective", ""

    # Lines

    def _has_parts(self, work: WorkOrder) -> bool:
        bom = self.products[work.product].bom
        return all(self.part_stock[part] >= per_unit * work.qty - 1e-6 for part, per_unit in bom.items())

    def _has_room(self, work: WorkOrder) -> bool:
        """Whether the racks for this product are not yet full."""
        days = self.scenario.production.warehouse_days
        held = self.finished[work.product] + self.in_production[work.product]
        return not days or held < days * self.daily_demand[work.product]

    def run_line(self, line: Line):
        hours = self.enterprise.company.hours_per_shift
        waiting_since = None
        while True:
            # A minute of work placed from now tells when the line is next staffed.
            opening = schedule(self.kernel.now, 1, line.shifts, hours)[0][0]
            handover = self._handover(line.id)
            if handover and handover.start < opening:
                # Run elsewhere, the line can work outside its shifts.
                opening = max(self.kernel.now, handover.start)
            yield self.kernel.until(opening)
            queued = [w for w in self.company.queued(line.id) if self._has_room(w)]
            ready = [w for w in queued if self._has_parts(w)]
            if self.scenario.stock != StockErrors():
                for work in queued:
                    self._report_missing(line, work)
            if queued and not ready:
                waiting_since = waiting_since or self.kernel.now
            if not ready:
                yield self.kernel.env.timeout(60)
                continue
            if not (handover and handover.start <= self.kernel.now):
                yield from self.service(line)
                # Another line may have taken the parts while this one was being serviced.
                waiting = self.company.queued(line.id)
                ready = [w for w in ready if w in waiting and self._has_parts(w) and self._has_room(w)]
                if not ready:
                    continue
            work = self.company.next_work(ready)
            if waiting_since:
                now = self.kernel.now
                idle = schedule(waiting_since, (now - waiting_since).total_seconds() / 60, line.shifts, hours)
                lost = sum((min(b, now) - a).total_seconds() / 3600 for a, b in idle if a < now)
                self.kernel.emit("line waited for parts", self.kernel.next_id("WAIT"), line.id, hours=round(lost, 2))
                waiting_since = None
            yield from self.make(line, work)

    def _report_missing(self, line: Line, work: WorkOrder) -> None:
        for part, per_unit in self.products[work.product].bom.items():
            if self.part_stock[part] < per_unit * work.qty - 1e-6:
                self.company.part_missing(line.id, part, per_unit * work.qty)

    def _handover(self, line_id: str) -> Handover | None:
        """The current or next time the line is run elsewhere."""
        return next((h for h in self.handovers if h.line == line_id and h.end > self.kernel.now), None)

    def service(self, line: Line):
        """Service every station the company finds due, before the next work order starts."""
        if not self.scenario.production.hours_between_breakdowns:
            return
        for station in line.stations:
            if not self.company.service_due(station, self.wear[station.id]):
                continue
            case = self.kernel.next_id("PM")
            since = self.kernel.now
            self.kernel.emit("maintenance started", case, "maintenance", line=line.id, station=station.id)
            work = schedule(
                since,
                station.service_hours * 60 / self.people.cover["maintenance"],
                line.shifts,
                self.enterprise.company.hours_per_shift,
            )
            yield self.kernel.until(work[-1][1])
            self.wear[station.id] = 0.0
            self.kernel.emit("maintenance finished", case, "maintenance", line=line.id, station=station.id,
                             since=since, hours=station.service_hours)  # fmt: skip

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
        rules, chance, kernel = self.scenario.production, self.kernel.chance[line.id], self.kernel
        hours = self.enterprise.company.hours_per_shift
        self.company.work_started(work)
        product = self.products[work.product]
        used = {part: self.consume(part, per_unit * work.qty) for part, per_unit in product.bom.items()}
        self.in_production[work.product] += work.qty
        lots = {part: [[lot, round(qty, 3)] for lot, qty, _ in taken] for part, taken in used.items()}
        drift = self._problem(line.id)
        if rules.changeover_hours and self.last_made.get(line.id, work.product) != work.product:
            stretch = schedule(kernel.now, rules.changeover_hours * 60, line.shifts, hours)
            yield kernel.until(stretch[-1][1])
            kernel.emit("line changed over", kernel.next_id("CO"), line.id, hours=rules.changeover_hours)
        self.last_made[line.id] = work.product
        kernel.emit("production started", work.id, line.id, product=work.product, qty=work.qty, lots=lots)

        # Positions nobody can fill slow the lines down.
        remaining = work.qty * product.cycle_time / self._speed(line) / self.people.cover[OPERATORS] / 60
        if rules.pace_spread:
            # Drawn for the order, so that runs with different rules meet the same slow and fast ones.
            pace = random.Random(f"{kernel.seed}-pace-{work.id}")
            remaining *= pace.lognormvariate(-(rules.pace_spread**2) / 2, rules.pace_spread)
        per_unit = remaining / work.qty
        segments = []
        elsewhere = elsewhere_bad = 0  # units made during handovers
        booked = booked_bad = 0  # of those, reported before the order was complete
        while remaining > 1 / 60:  # less than a second of work is none
            handover = self._handover(line.id)
            if handover and handover.start <= kernel.now:
                yield kernel.until(handover.end)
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
                        kernel.emit("production reported", work.id, line.id, product=work.product, qty=taken,
                                    scrap=bad, segments=[(handover.start, handover.end)])  # fmt: skip
                    else:
                        segments.append((handover.start, handover.end))
                # Units beyond what the order still needed are not counted anywhere.
                kernel.emit("line handed back", work.id, line.id, since=handover.start, good=taken - bad, bad=bad,
                            beyond=made - taken)  # fmt: skip
                continue
            # Looked at in slices of a few hours, so that the hazard follows the wear.
            run = min(remaining, 240.0)
            hazards = [self._hazard(line, s) for s in line.stations]
            total = sum(hazards)
            failure = chance.expovariate(total) if total else float("inf")
            failed = failure < run
            run = max(1.0, failure) if failed else run
            stretch = schedule(kernel.now, run, line.shifts, hours)
            if handover and stretch[-1][1] > handover.start:
                stretch = [(a, min(b, handover.start)) for a, b in stretch if a < handover.start]
                run = sum((b - a).total_seconds() for a, b in stretch) / 60
                failed = False
            segments += stretch
            yield kernel.until(stretch[-1][1] if stretch else handover.start)
            remaining -= run
            self.busy_minutes[line.id] += run
            for station in line.stations:
                self.wear[station.id] += run
            if failed and remaining > 0:
                station = chance.choices(line.stations, weights=hazards)[0]
                major = chance.random() < rules.major_repair_probability
                repair = chance.expovariate(1 / (rules.major_repair_hours if major else rules.repair_hours)) * 60
                case = kernel.next_id("BD")
                since = kernel.now
                kernel.emit("line broke down", case, line.id, station=station.id, work_order=work.id, major=major)
                down = schedule(since, max(15.0, repair / self.people.cover["maintenance"]), line.shifts, hours)
                yield kernel.until(down[-1][1])
                lost = sum((b - a).total_seconds() for a, b in down) / 3600
                kernel.emit("line repaired", case, "maintenance", line=line.id, station=station.id, since=since,
                            hours=round(lost, 2))  # fmt: skip

        # Bad units come from the line itself and from defective parts that got through incoming inspection.
        from_parts = sum(
            sum(q * share for _, q, share in taken) / (product.bom[p] * work.qty) for p, taken in used.items()
        )
        # For units made elsewhere the bad ones were counted there.
        seen = drift.share if drift and not drift.latent else 0.0
        hidden = drift.share if drift and drift.latent else 0.0
        own = rules.scrap_rate * chance.uniform(0.5, 1.5) + seen
        bad = (work.qty - elsewhere) * min(0.5, own + from_parts)
        # With inspectors missing, more bad units get past the end of the line.
        missed = (1 - self.company.final_detection()) * (1 + 10 * (1 - self.people.cover["quality"]))
        found = round(bad * max(0.0, 1 - missed))
        scrap = found + elsewhere_bad
        escaped = max(0.0, bad - found) + (work.qty - elsewhere) * hidden
        self._receive(work, work.qty - booked, scrap - booked_bad, escaped=escaped)
        data = {"product": work.product, "qty": work.qty, "scrap": scrap, "segments": segments}
        if booked:
            data["booked"] = {"qty": booked, "scrap": booked_bad}
        kernel.emit("production finished", work.id, line.id, **data)
        self.company.work_finished(work, used, scrap)

    def _receive(self, work: WorkOrder, qty: int, scrap: int, escaped: float = 0.0) -> None:
        """Put the good units of an order, or of part of one, into stock. `escaped` are bad units not noticed."""
        good = qty - scrap
        self.in_production[work.product] -= qty
        self.finished[work.product] += good
        self.finished_lots[work.product].append([work.id, good, escaped / max(1, good)])
        self.company.stocked(work, scrap)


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
