"""Customers: what they order, ask for, choose, complain about and pay."""

import math
from collections import deque
from datetime import date, datetime, time, timedelta

from opslab.sim.calendar import months, working_day_from
from opslab.sim.interface import Receipt, SalesEntry, SalesOrder, po_number
from opslab.sim.kernel import START, Kernel
from opslab.sim.world import market

HORIZON = 14  # weeks of demand known to the simulation in advance; the OEM shares 12 of them
SCHEDULE_WEEKS = 12


class Customers:
    def __init__(self, enterprise, kernel: Kernel, scenario):
        self.enterprise, self.kernel, self.scenario = enterprise, kernel, scenario
        self.company = None
        self.parties = {c.id: c for c in enterprise.customers}
        self.products = {p.id: p for p in enterprise.products}
        # Contract prices and volumes change at the yearly price reviews.
        self.prices = {(c.id, p): self.products[p].price for c in self.parties.values() for p in c.demand}
        self.volume = dict.fromkeys(self.prices, 1.0)
        self.market = {
            p: market.market_prices(kernel.seed, p, scenario.sales.competitor_drift, START) for p in self.products
        }
        self.record: dict[str, deque] = {c: deque(maxlen=20) for c in self.parties}  # recent orders on time
        self.ahead: deque = deque()  # (monday, the orders that week will bring)
        self.demand_level = dict.fromkeys(self.products, 0.0)  # how far true demand has drifted
        self.orders: list[SalesOrder] = []
        self.by_po: dict[tuple[str, str], SalesOrder] = {}  # as each customer knows them
        self.enquiries_open: dict[str, dict] = {}  # sent, not yet taken up: case -> what was asked
        self.enquiry_sent: dict[str, datetime] = {}
        self.enquiry_chased: dict[str, date] = {}
        self.complaints_open: dict[str, dict] = {}  # sent, not yet acknowledged
        self.complaint_chased: dict[str, date] = {}
        self.deciding: dict[str, tuple] = {}  # enquiry: what was asked, and the luck of its outcome

    # Orders

    def demand(self):
        """Each customer orders each of its products once a week; the OEM always on Monday morning."""
        monday = START + timedelta(days=7 - START.weekday())
        upcoming = monday
        while True:
            while len(self.ahead) <= HORIZON:
                self.ahead.append((upcoming, self._draw_week(upcoming)))
                upcoming += timedelta(days=7)
            _, week = self.ahead.popleft()
            for moment, customer, product, factor, rush, lead in week:
                yield self.kernel.until(moment)
                party = self.parties[customer]
                annual, step = party.demand[product], 100 if party.segment == "oem" else 10
                factor *= self._share(party, product, monday) * (1 + self.scenario.demand.rush_extra if rush else 1)
                qty = max(step, round(annual * factor / 52 / step) * step)
                self.order(customer, product, qty, lead)
            monday += timedelta(days=7)
            yield self.kernel.until(datetime.combine(monday, time()))
            self.company.week_started(monday)

    def _draw_week(self, monday: date) -> list[tuple]:
        """The orders of a week, in order of arrival, as factors on the average quantity."""
        chance, pattern = self.kernel.chance["demand"], self.scenario.demand
        for product in self.products:
            step = self.kernel.chance["levels"].gauss(0, pattern.level_drift)
            self.demand_level[product] = 0.97 * self.demand_level[product] + step
        week = []
        for customer in self.parties.values():
            for product in customer.demand:
                oem = customer.segment == "oem"
                factor = chance.uniform(1 - pattern.spread, 1 + pattern.spread) * pattern.season[monday.month - 1]
                factor *= max(0.5, 1 + self.demand_level[product])
                rush = oem and chance.random() < pattern.rush_probability
                day = working_day_from(monday + timedelta(days=0 if oem else chance.randrange(5)))
                hour = 7 if oem else chance.randrange(8, 16)
                lead = pattern.rush_lead_days if rush else customer.lead_time_days
                week.append((self.kernel.moment(day, hour, stream="demand"), customer.id, product, factor, rush, lead))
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

    def schedule_ahead(self) -> list[tuple[date, list[tuple[str, float]]]]:
        """The OEM's schedule, week by week: what it really means to order, less surprises, blurred the more the
        further ahead it looks."""
        chance, pattern = self.kernel.chance["forecast"], self.scenario.demand
        rushes = 1 + pattern.rush_probability * pattern.rush_extra  # urgent orders are not announced
        weeks = []
        for ahead, (day, week) in enumerate(self.ahead, start=1):
            wanted = []
            for _, customer, product, factor, _, _ in week:
                party = self.parties[customer]
                if party.segment == "oem":
                    # Beyond its schedule the OEM says nothing: an ordinary week is assumed.
                    factor = factor if ahead <= SCHEDULE_WEEKS else pattern.season[day.month - 1]
                    blur = max(0.3, 1 + chance.gauss(0, pattern.forecast_error * math.sqrt(ahead)))
                    wanted.append(
                        (product, party.demand[product] / 52 * self.volume[customer, product] * factor * rushes * blur)
                    )
            weeks.append((day, wanted))
        return weeks

    def contract_price(self, customer: str, product: str) -> float:
        return self.prices[customer, product]

    def order(
        self, customer: str, product: str, qty: int, lead_days: int, price: float = 0.0, quotation: str = ""
    ) -> None:
        now = self.kernel.now
        due = working_day_from(now.date() + timedelta(days=lead_days))
        price = price or self.prices[customer, product]
        order = SalesOrder(self.kernel.next_id("SO"), customer, product, qty, due, price, quotation=quotation, sent=now)
        self.orders.append(order)
        self.by_po[customer, po_number(customer, order.id, now)] = order
        data = {"customer": customer, "product": product, "qty": qty, "due": due, "price": price}
        if quotation:
            data["quotation"] = quotation
        self.kernel.emit("sales order received", order.id, "customer", **data)
        self.company.order_received(order)

    def confirm(self, order: SalesOrder, entry: SalesEntry) -> None:
        """The customer gets a confirmation, and may see that it is not what it ordered."""
        order.entered = order.entered or self.kernel.now
        order.confirmed[entry.id] = entry.qty
        # A date that had passed when the order was entered can only have been moved to that day.
        dated = entry.due == order.due or order.due < entry.due <= self.kernel.now.date()
        wrong = not dated or (entry.product, entry.price) != (order.product, order.price)
        if wrong or sum(order.confirmed.values()) != order.qty:
            if self.kernel.chance["disputes"].random() < self.scenario.sales.order_error_noticed:
                self._dispute(order, "correction", entry.id, order.qty)

    def read_confirmation(self, customer: str, po: str, orders: list[list]) -> None:
        """A confirmation that came as mail, from whoever sent it: the customer looks up what it confirms."""
        order = self.by_po.get((customer, po))
        if not order or not orders:
            return
        entries = [SalesEntry(n, po, customer, product, round(qty), date.fromisoformat(day), price)
                   for n, product, qty, day, price in orders]  # fmt: skip
        names = {e.id for e in entries}
        for gone in [n for n in order.confirmed if n not in names and n not in order.delivered]:
            del order.confirmed[gone]
        new = [e for e in entries if e.id not in order.confirmed]
        if new:
            self.kernel.emit("confirmation received", order.id, "customer", customer=customer,
                             entries=[e.id for e in new])  # fmt: skip
        for entry in new:
            self.confirm(order, entry)

    def withdraw(self, order: SalesOrder, entry: str) -> None:
        order.confirmed.pop(entry, None)

    def _dispute(self, order: SalesOrder, dispute: str, entry: str, qty: int) -> None:
        """Write the next working day about what is not as ordered."""

        def write():
            self.kernel.emit("customer disputed", order.id, "customer", customer=order.customer,
                             product=order.product, qty=qty, due=order.due, dispute=dispute)  # fmt: skip
            self.company.order_disputed(order, dispute, entry)

        day = working_day_from(self.kernel.now.date() + timedelta(days=1))
        self.kernel.later(self.kernel.moment(day, 9, stream="disputes"), write)

    def chase(self) -> None:
        """A customer whose order, enquiry or complaint has had no sign of life asks about it, then again a week
        later."""
        now, emit = self.kernel.now, self.kernel.emit
        wait = timedelta(days=self.scenario.sales.order_chase_days)
        today = now.date()
        for order in self.orders:
            if order.entered or order.shipped or now - order.sent < wait:
                continue
            if order.chased and (today - order.chased).days < 7:
                continue
            order.chased = today
            emit("customer chased", order.id, "customer", customer=order.customer, product=order.product,
                 qty=order.qty, due=order.due)  # fmt: skip
            self.company.order_chased(order)
        for case, asked in self.complaints_open.items():
            if now - asked["sent"] < wait or (today - self.complaint_chased.get(case, date.min)).days < 7:
                continue
            self.complaint_chased[case] = today
            emit("customer chased", case, "customer", complaint=True, **asked["facts"])
            self.company.complaint_chased(case)
        for case, asked in self.enquiries_open.items():
            if now - self.enquiry_sent[case] < wait or (today - self.enquiry_chased.get(case, date.min)).days < 7:
                continue
            self.enquiry_chased[case] = today
            emit("customer chased", case, "customer", customer=asked["customer"], product=asked["product"],
                 qty=asked["qty"], wanted_days=asked["wanted_days"], enquiry=True)  # fmt: skip
            self.company.enquiry_chased(case)

    # Quotations and prices

    def enquiries(self):
        """B2B customers ask for quotations for the part of their needs they have not contracted."""
        chance, rules = self.kernel.chance["enquiries"], self.scenario.sales
        wanted = [(c, p, annual) for c in self.parties.values() if c.segment == "b2b" for p, annual in c.demand.items()]
        if not rules.quoted_share:
            return
        for year, month, following in months(START):
            coming = []
            first = date(year, month, 1)
            for customer, product, annual in wanted:
                # On average, winning at the usual rate makes up the quoted share of the demand.
                size = annual * rules.quoted_share / (12 * rules.enquiries_per_month * market.BASE_WIN_RATE)
                count = int(rules.enquiries_per_month + chance.random())
                for _ in range(count):
                    day = working_day_from(first + timedelta(days=chance.randrange((following - first).days)))
                    moment = self.kernel.moment(day, chance.randrange(8, 16), stream="enquiries")
                    qty = max(10, round(size * self.scenario.demand.season[month - 1] * chance.uniform(0.6, 1.4), -1))
                    # Everything the outcome depends on is drawn now, so that rules meet the same luck.
                    luck = chance.random(), chance.random(), chance.randint(5, 20)
                    coming.append((moment, customer.id, product, int(qty), luck))
            for moment, customer, product, qty, luck in sorted(coming):
                if moment >= self.kernel.now:
                    yield self.kernel.until(moment)
                    self.enquire(customer, product, qty, *luck)
            yield self.kernel.until(datetime.combine(following, time()))

    def enquire(self, customer: str, product: str, qty: int, speed: float, luck: float, deciding: int) -> None:
        case = self.kernel.next_id("QT")
        wanted = self.parties[customer].lead_time_days
        asked = {"customer": customer, "product": product, "qty": qty, "wanted_days": wanted}
        self.kernel.emit("enquiry received", case, "customer", **asked)
        self.enquiries_open[case] = asked
        self.enquiry_sent[case] = self.kernel.now
        self.deciding[case] = asked, luck, deciding
        # How long the sales office takes is its own affair; the draw is made here with the rest.
        self.company.enquiry_received(case, asked, speed)

    def acknowledge_enquiry(self, case: str) -> None:
        del self.enquiries_open[case]

    def consider(self, case: str, price: float, lead_days: int, answered_in: int) -> None:
        """Take the quotation or not, some days after it arrives."""
        asked, luck, deciding = self.deciding.pop(case)
        customer, product, qty = asked["customer"], asked["product"], asked["qty"]

        def decide():
            now = self.kernel.now
            theirs = self.products[product].price * self.market[product][now.year, now.month]
            record = self.record[customer]
            factors = market.chances(
                price / theirs,
                lead_days - asked["wanted_days"],
                sum(record) / len(record) if record else 1.0,
                answered_in,
            )
            reason = market.outcome(factors, luck)
            if not reason:
                self.order(customer, product, qty, lead_days, price, quotation=case)
                return
            rivals = [c.name for c in self.enterprise.competitors if product in c.products]
            self.kernel.emit("quotation lost", case, "sales", customer=customer, product=product, qty=qty,
                             reason=reason, competitor=rivals[int(luck * 997) % len(rivals)])  # fmt: skip

        day = working_day_from(self.kernel.now.date() + timedelta(days=deciding))
        self.kernel.later(self.kernel.moment(day, 11, stream="enquiries"), decide)

    def price_reviews(self):
        """Once a year, in spring, contracted customers ask for a lower price."""
        chance, rules = self.kernel.chance["reviews"], self.scenario.sales
        asked = []
        for customer in self.parties.values():
            if customer.segment not in rules.price_reduction:
                continue
            for product in customer.demand:
                day = date(START.year, 2, 1) + timedelta(days=chance.randrange(90))
                reduction = round(chance.uniform(*rules.price_reduction[customer.segment]), 3)
                moment = self.kernel.moment(working_day_from(day), 10, stream="reviews")
                asked.append((moment, customer.id, product, reduction, chance.randint(14, 40)))
        for moment, customer, product, reduction, talks in sorted(asked):
            yield self.kernel.until(moment)
            case = self.kernel.next_id("PR")
            self.kernel.emit("price review requested", case, "sales", customer=customer, product=product,
                             reduction=reduction)  # fmt: skip
            self.company.price_review_requested(case, customer, product, reduction, talks)

    def agree_price(self, case: str, customer: str, product: str, price: float, refused: float) -> None:
        """What the customer does with the answer: part of the volume it got no reduction on goes elsewhere."""
        kept = max(0.0, 1 - self.scenario.sales.volume_sensitivity * refused)
        self.prices[customer, product] = price
        self.volume[customer, product] *= kept
        self.kernel.emit("price agreed", case, "sales", customer=customer, product=product, price=price,
                         volume_share=round(kept, 3))  # fmt: skip

    # What arrives

    def receive(self, entry: SalesEntry, taken: list[tuple[str, float, float]]) -> Receipt:
        """Goods arrive against one of the customer's orders. What it did not order it sends back; what it keeps
        counts against the supplier's record, and may cost a penalty or come back as a complaint."""
        now = self.kernel.now
        order = self.by_po.get((entry.customer, entry.po))
        if not order:  # nothing was ever ordered under this number
            return Receipt(entry.id, self.kernel.now.date(), 0, 0, False, tuple(taken))
        accepted = min(entry.qty, order.qty - order.received) if entry.product == order.product else 0
        kept, returned = _split(taken, accepted)
        order.received += accepted
        order.confirmed[entry.id] = accepted
        order.delivered.add(entry.id)
        complete = accepted > 0 and order.received >= order.qty
        late = max(0, (now.date() - order.due).days) if accepted else 0
        if complete:
            order.shipped = now
            self.record[order.customer].append(not late)
        elif order.received < order.qty:
            self._dispute(order, "shortfall", entry.id, order.qty - order.received)
        rules = self.scenario.penalties
        if late and self.parties[order.customer].segment == "oem" and rules.oem_per_day:
            value = accepted * order.price
            self.company.penalty_claimed(value * min(rules.oem_cap, rules.oem_per_day * late))
        if accepted:
            self._complain(order, kept)
        return Receipt(order.id, order.due, late, accepted, complete, returned)

    def _complain(self, order: SalesOrder, taken: list[tuple[str, float, float]]) -> None:
        """A shipment with bad units in it may come back as a complaint some days later."""
        bad = sum(qty * share for _, qty, share in taken)
        chance = self.kernel.chance["complaints"]
        if not bad or chance.random() > 1 - math.exp(-bad):
            return
        case = self.kernel.next_id("CC")
        work_orders = [lot for lot, _, share in taken if share]
        received = working_day_from(self.kernel.now.date() + timedelta(days=chance.randint(3, 25)))
        span = chance.randint(7, 30)  # working days from the day it is taken up to the answer
        cost = self.scenario.penalties.claim.get(self.parties[order.customer].segment, 0.0)
        cost += max(1, round(bad)) * order.price

        def receive():
            facts = {"customer": order.customer, "sales_order": order.id, "product": order.product,
                     "defective": max(1, round(bad)), "work_orders": work_orders}  # fmt: skip
            self.kernel.emit("complaint received", case, "customer", **facts)
            self.complaints_open[case] = {"facts": facts, "sent": self.kernel.now}
            self.company.complaint_received(case, facts, {"span": span, "cost": cost})

        self.kernel.later(self.kernel.moment(received, 11, 240), receive)

    def acknowledge_complaint(self, case: str) -> None:
        del self.complaints_open[case]

    def pay(self, entry: SalesEntry, amount: float) -> None:
        """Pay an invoice when due, or some time later, and no dearer than was ordered."""
        order, customer = self.by_po[entry.customer, entry.po], self.parties[entry.customer]
        paid = amount * min(1, order.price / entry.price)
        data = {"customer": customer.id, "amount": paid}
        if paid < amount:
            data["short"] = amount - paid
        if entry.id != order.id:
            data["entry"] = entry.id
        now = self.kernel.now
        due = now.date() + timedelta(days=customer.payment_days)
        rules, chance = self.scenario.payments, self.kernel.chance["payments"]
        # Consumers in the web shop pay when they buy.
        if customer.payment_days and chance.random() < rules.late_probability:
            due += timedelta(days=chance.randint(*rules.late_days))
        moment = max(self.kernel.moment(working_day_from(due), 13), now + timedelta(minutes=5))
        self.kernel.later(
            moment,
            lambda: self.kernel.emit("customer paid", order.id, "finance", **data),
        )


def _split(lots: list[tuple[str, float, float]], units: float) -> tuple[list, tuple]:
    """The first `units` of these lots, and the rest."""
    first, rest = [], []
    for lot, qty, share in lots:
        part = min(qty, units)
        units -= part
        if part:
            first.append((lot, part, share))
        if qty - part:
            rest.append((lot, qty - part, share))
    return first, tuple(rest)
