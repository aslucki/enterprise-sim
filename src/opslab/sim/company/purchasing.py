"""Purchasing: how much to order and from whom, reading what suppliers write, and watching for shortages."""

import math
from collections import Counter
from datetime import date, timedelta

from opslab.sim.calendar import working_day_from, working_days_between
from opslab.sim.company import policy
from opslab.sim.interface import Message
from opslab.sim.records import Procurement
from opslab.sim.scenario import Policy

SHORTAGE_LOOKAHEAD = 45  # working days
EXPEDITE_GAP = 5  # working days a line would stand before express transport is paid for


class Purchasing:
    def __init__(self, company):
        self.company, self.kernel = company, company.kernel
        self.parts = {p.id: p for p in company.enterprise.parts}
        self.suppliers = {s.id: s for s in company.enterprise.suppliers}
        self.inbox: list[Message] = []  # what suppliers wrote and the buyer has not read yet
        self.mail_done: Counter = Counter()  # messages read, by day
        self.chased: dict[str, date] = {}  # when an overdue order was last asked about
        self.held = Counter()  # decided, not yet ordered
        self.missing_seen: set = set()  # (line, part, day) already reported by the lines
        self.days_since_count = 0

    def records(self) -> Procurement:
        company = self.company
        return company.records.procurement(self.kernel.now) if company.records else company.books.procurement()

    # Stock records

    def part_missing(self, line: str, part: str, needed: float) -> None:
        """A line finds less of a part than a work order takes. Where the records say it is there, somebody counts
        the next morning."""
        key = line, part, self.kernel.now.date()
        if key in self.missing_seen:
            return
        self.missing_seen.add(key)
        shown = self.records().stock.get(part, 0) >= needed
        self.kernel.emit("part missing", self.kernel.next_id("MISS"), line, part=part, shown=shown)
        if shown:
            day = working_day_from(self.kernel.now.date() + timedelta(days=1))
            self.kernel.later(self.kernel.moment(day, 7, stream="booking"), lambda: self.company.books.count([part]))

    def count_stock(self) -> None:
        self.days_since_count += 1
        if self.days_since_count >= self.company.policy.count_every_days:
            self.days_since_count = 0
            self.company.books.count(list(self.parts))

    # Ordering

    def purchase(self) -> None:
        if not self.company.does("purchasing"):
            return
        records = self.records()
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
            late = round(10 * (1 / self.company.people.cover["procurement"] - 1))
            if late:
                # A short-handed purchasing office gets the orders out later.
                self.kernel.later(
                    self.kernel.now + timedelta(days=late), lambda s=supplier_id, q=quantities: self.order_parts(s, q)
                )
                self.held.update(quantities)
            else:
                self.order_parts(supplier_id, quantities)

    def target(self, part: str, rules: Policy | None = None) -> float:
        """The stock and open orders of a part that purchasing aims for."""
        rules = rules or self.company.policy
        lead = self.suppliers[self.parts[part].supplier].lead_time_days
        use = self.company.planning.expected_use(part, lead * 5 / 7 + rules.purchase_review_days)
        safety = rules.part_safety_days_by_part.get(part, rules.part_safety_days)
        return policy.part_target(use, lead, rules.purchase_review_days, safety)

    def order_parts(self, supplier_id: str, quantities: dict[str, int], factor: float = 1.0) -> None:
        case = self.kernel.next_id("PO")
        self.held.subtract({p: min(q, self.held[p]) for p, q in quantities.items()})
        data = {"supplier": supplier_id, "quantities": quantities}
        if factor != 1:
            premium = sum(qty * self.parts[part].price for part, qty in quantities.items()) * (factor - 1)
            self.company.finance.premium_paid(premium)
            data |= {"price_factor": factor, "premium": round(premium, 2)}
        self.kernel.emit("purchase order sent", case, "procurement", **data)
        self.company.suppliers.order(case, supplier_id, quantities, factor)

    # Mail

    def supplier_wrote(self, case: str, supplier_id: str, kind: str, expected: date | None) -> None:
        rules, chance = self.company.policy, self.kernel.chance["buyer"]
        # Both are drawn for every message, so that a more careful buyer meets the same ones.
        late, overlooked = chance.random(), chance.random()
        days = chance.randint(*rules.mail_late_days)
        due = self.kernel.now.date()
        for _ in range(days if late < rules.mail_late else 0):
            due = working_day_from(due + timedelta(days=1))
        if not self.company.does("purchasing"):
            return  # the message stays in the mailbox for whoever does the job now
        self.inbox.append(
            Message(
                case,
                case.removesuffix("-B"),
                supplier_id,
                kind,
                self.kernel.now,
                expected,
                due,
                overlooked < rules.mail_overlooked,
            )
        )

    def read_mail(self) -> None:
        """Oldest first, up to the day's limit. A short-handed office gets through less."""
        if not self.company.does("purchasing"):
            return
        today = self.kernel.now.date()
        limit = max(1, round(self.company.policy.mail_per_day * self.company.people.cover["procurement"]))
        waiting = [m for m in self.inbox if m.due <= today][: max(0, limit - self.mail_done[today])]
        self.mail_done[today] += len(waiting)
        for message in waiting:
            self.inbox.remove(message)
        if waiting:
            self.kernel.env.process(self._handle_mail(waiting))

    def _handle_mail(self, messages: list[Message]):
        chance = self.kernel.chance["buyer"]
        for message in messages:
            yield self.kernel.env.timeout(chance.randrange(3, 10))
            self.kernel.emit("mail read", message.case, "procurement", supplier=message.supplier, kind=message.kind,
                             written=message.written, overlooked=message.overlooked)  # fmt: skip
            # A confirmation repeats the date the order already has, and a cancellation has none.
            if message.overlooked or message.kind not in ("new date", "part delivery"):
                continue
            yield self.kernel.env.timeout(chance.randrange(2, 6))
            self._enter_date(message)

    def _enter_date(self, message: Message) -> None:
        """Put the supplier's date on the order, if it still has something to bring."""
        if not any(line.order == message.order for line in self.records().lines):
            return
        self.company.books.enter_date(message.order, message.expected)
        self.kernel.emit("delivery date entered", message.case, "procurement", supplier=message.supplier,
                         expected=message.expected)  # fmt: skip

    def chase(self) -> None:
        """Ask about orders whose date has passed with nothing received."""
        if not self.company.does("purchasing"):
            return
        after, today = self.company.policy.chase_after_days, self.kernel.now.date()
        if not after:
            return
        overdue = {
            line.order
            for line in self.records().lines
            if line.qty > 0 and working_days_between(line.expected, today) >= after
        }
        for delivery, order, supplier in self.company.suppliers.outstanding():
            last = self.chased.get(order)
            if order in overdue and (not last or working_days_between(last, today) >= after):
                self.chased[order] = today
                self.kernel.emit("order chased", delivery, "procurement", supplier=supplier)
                self.company.suppliers.answer(delivery)

    # Shortages

    def watch_supply(self) -> None:
        """Every morning: which part would run out before the next delivery of it, and what to do about it."""
        if not self.company.does("purchasing"):
            return
        rules, today = self.company.policy, self.kernel.now.date()
        records = self.records()
        for part in self.parts.values():
            use = self.company.planning.expected_use(part.id, 20)
            coming = sorted(
                (max(1, working_days_between(today, line.expected)), line.qty, line.order)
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
                self._expedite(delivery)
                for day, order in later
                if day - out >= EXPEDITE_GAP
                for delivery in self.company.suppliers.coming(order)
            ):
                continue
            if rules.second_source and part.second:
                self._buy_elsewhere(part, use, out, later[0][0] if later else None)

    def _expedite(self, delivery: str) -> bool:
        """Pay for faster transport, if that brings the goods at least two days sooner."""
        offer = self.company.suppliers.express_offer(delivery)
        if not offer:
            return False
        day, cost = offer
        self.company.finance.freight_charged(cost)
        self.company.suppliers.express(delivery, day, cost)
        return True

    def _buy_elsewhere(self, part, use: float, out: int, next_due: int | None) -> None:
        """Bridge the gap with the second supplier, once it is close enough that ordering cannot wait."""
        supplier = self.suppliers[part.second.supplier]
        lead, rules = round(supplier.lead_time_days * 5 / 7), self.company.policy
        if out > lead + rules.second_source_notice_days or (next_due is not None and next_due <= max(out, lead) + 2):
            return
        cover = rules.second_source_cover_days
        gap = min(cover, (next_due or out + cover) - max(out, lead) + 5)
        qty = math.ceil(use * gap / policy.PURCHASE_LOT) * policy.PURCHASE_LOT
        self.order_parts(supplier.id, {part.id: qty}, part.second.price_factor)
