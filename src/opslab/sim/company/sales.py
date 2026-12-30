"""The sales office: orders and enquiries arriving by mail, quotations, and the yearly price talks."""

import math
from bisect import insort
from dataclasses import replace
from datetime import date, timedelta

from opslab.sim.calendar import working_day_from
from opslab.sim.interface import OrderMail, SalesEntry, SalesOrder, po_number


class Sales:
    def __init__(self, company):
        self.company, self.kernel = company, company.kernel
        self.products = {p.id: p for p in company.enterprise.products}
        self.customers = {c.id: c for c in company.enterprise.customers}
        self.orders_inbox: list[OrderMail] = []  # what customers sent and the clerk has not read yet
        self.mailed: dict[str, SalesOrder] = {}  # every purchase order received, entered or not
        self.book: list[SalesEntry] = []  # the orders entered, by number
        self.entered: dict[str, SalesEntry] = {}  # the same, by our number
        self.entries: dict[str, list[str]] = {}  # by case: the numbers of the entries made for one order
        self.waiting_enquiries: dict[str, dict] = {}  # asked for, not yet entered: case -> what was asked

    def segment(self, order: SalesOrder | SalesEntry) -> str:
        return self.customers[order.customer].segment

    # Mail

    def order_received(self, order: SalesOrder) -> None:
        if self.segment(order) != "oem":
            self.company.planning.recent[order.product] += order.qty
        self.mailed[order.id] = order
        self._file(order.id)

    def _file(self, case: str, enquiry: bool = False) -> None:
        """Put a message in the clerk's mailbox."""
        rules, chance = self.company.policy, self.kernel.chance["clerk"]
        # Both are drawn for every message, so that a more careful clerk meets the same ones.
        late, overlooked = chance.random(), chance.random()
        days = chance.randint(*rules.order_late_days)
        due = self.kernel.now.date()
        for _ in range(days if late < rules.order_late else 0):
            due = working_day_from(due + timedelta(days=1))
        self.orders_inbox.append(OrderMail(case, self.kernel.now, due, overlooked < rules.order_overlooked, enquiry))

    def _file_reminder(self, case: str, enquiry: bool = False) -> None:
        """A customer writing again is read the next day and not forgotten."""
        due = working_day_from(self.kernel.now.date() + timedelta(days=1))
        self.orders_inbox.append(OrderMail(case, self.kernel.now, due, False, enquiry))

    def order_chased(self, order: SalesOrder) -> None:
        self._file_reminder(order.id)

    def enquiry_chased(self, case: str) -> None:
        self._file_reminder(case, enquiry=True)

    def order_disputed(self, order: SalesOrder, dispute: str, entry: str) -> None:
        self._file_reminder(order.id)
        self.orders_inbox[-1] = replace(self.orders_inbox[-1], dispute=dispute, entry=entry)

    def read_orders(self) -> None:
        today = self.kernel.now.date()
        waiting = [m for m in self.orders_inbox if m.due <= today]
        for mail in waiting:
            self.orders_inbox.remove(mail)
        if not self.company.does("sales.orders"):
            waiting = [m for m in waiting if m.enquiry]  # orders are somebody else's to read
        if waiting:
            self.kernel.env.process(self._handle(waiting))

    def _handle(self, messages: list[OrderMail]):
        chance, emit = self.kernel.chance["clerk"], self.kernel.emit
        for message in messages:
            # Mistakes and what follows from them draw on their own stream, so that the clerk's day is the same one.
            pace = self.kernel.chance["entry"] if message.dispute else chance
            yield self.kernel.env.timeout(pace.randrange(3, 12))
            if message.enquiry:
                emit("order mail read", message.case, "sales", written=message.written, overlooked=message.overlooked)
                asked = self.waiting_enquiries.get(message.case)
                if message.overlooked or asked is None:
                    continue
                yield self.kernel.env.timeout(chance.randrange(2, 6))
                del self.waiting_enquiries[message.case]
                self.company.customers.acknowledge_enquiry(message.case)
                emit("enquiry entered", message.case, "sales", **asked)
                continue
            order = self.mailed[message.case]
            emit("order mail read", order.id, "sales", written=message.written, overlooked=message.overlooked)
            if message.dispute:
                yield self.kernel.env.timeout(pace.randrange(2, 6))
                self._settle(order, message)
                continue
            if message.overlooked or order.id in self.entries:
                continue
            yield self.kernel.env.timeout(chance.randrange(2, 6))
            entry, twice = self._mistype(self._copy(order), order)
            self._enter(order, entry, message.written)
            if twice:
                yield self.kernel.env.timeout(self.kernel.chance["entry"].randrange(2, 6))
                self._enter(order, replace(entry, id=self._next_number(order)), message.written)

    # Entries

    def _copy(self, order: SalesOrder) -> SalesEntry:
        """The order as the customer wrote it."""
        po = po_number(order.customer, order.id, order.sent)
        return SalesEntry(order.id, po, order.customer, order.product, order.qty, order.due, order.price)

    def _mistype(self, entry: SalesEntry, order: SalesOrder) -> tuple[SalesEntry, bool]:
        """What the clerk types, and whether it gets typed twice. An accepted quotation is not typed again."""
        chance = self.kernel.chance["entry"]
        wrong = chance.random() < self.company.policy.order_mistyped
        if order.quotation or not wrong:
            return entry, False
        others = [p for p in self.customers[order.customer].demand if p != order.product]
        kinds = ["quantity", "date", "price", "duplicate", *(["product"] if others else [])]
        if only := self.company.policy.order_mistake_kinds:
            kinds = [k for k in kinds if k in only]
            if not kinds:
                return entry, False
        kind = chance.choice(kinds)
        match kind:
            case "quantity":
                entry.qty = _transposed(entry.qty, chance)
            case "date":
                later = working_day_from(entry.due + timedelta(days=7))
                earlier = working_day_from(entry.due - timedelta(days=7))
                entry.due = earlier if earlier > self.kernel.now.date() and chance.random() < 0.5 else later
            case "price":
                entry.price = round(entry.price * chance.choice([0.9, 0.95, 1.05, 1.1]), 2)
            case "product":
                entry.product = chance.choice(others)
        return entry, kind == "duplicate"

    def _next_number(self, order: SalesOrder) -> str:
        return f"{order.id}/{len(self.entries[order.id]) + 1}"

    def _enter(self, order: SalesOrder, entry: SalesEntry, written, activity: str = "sales order entered") -> None:
        """Put an entry in the order book and send the customer its confirmation."""
        if entry.id in self.entered:
            self.book.remove(self.entered[entry.id])
        else:
            self.entries.setdefault(order.id, []).append(entry.id)
        self.entered[entry.id] = entry
        insort(self.book, entry, key=lambda o: o.id)
        self.company.customers.confirm(order, entry)
        data = {"customer": entry.customer, "product": entry.product, "qty": entry.qty, "due": entry.due,
                "price": entry.price, "written": written}  # fmt: skip
        if order.quotation:
            data["quotation"] = order.quotation
        if entry.id != order.id:
            data["entry"] = entry.id
        self.kernel.emit(activity, order.id, "sales", **data)

    def _settle(self, order: SalesOrder, message: OrderMail) -> None:
        """A customer says a confirmation or a delivery is not what it ordered: put right what is still to come."""
        open_entries = [self.entered[n] for n in self.entries.get(order.id, []) if n in self.entered]
        coming = {e.id: e.qty for e in open_entries if not e.shipped}
        if message.dispute == "shortfall":
            missing = order.qty - order.received - sum(coming.values())
            if missing > 0:
                entry = replace(self._copy(order), id=self._next_number(order), qty=missing)
                self._enter(order, entry, message.written)
        elif message.entry in coming:
            rest = order.qty - order.received - sum(q for n, q in coming.items() if n != message.entry)
            if rest > 0:
                entry = replace(self._copy(order), id=message.entry, qty=rest)
                self._enter(order, entry, message.written, "sales order corrected")
            else:
                self.book.remove(self.entered.pop(message.entry))
                self.company.customers.withdraw(order, message.entry)
                data = {"entry": message.entry} if message.entry != order.id else {}
                self.kernel.emit("sales order cancelled", order.id, "sales", **data)

    # Orders made by somebody else

    def take_in(self) -> None:
        """With orders entered from outside, the clerk approves the drafts and the order book takes in what is new."""
        records = self.company.records
        if self.company.does("sales.orders") or not records:
            return
        asked = {(o.customer, po_number(o.customer, o.id, o.sent)): o for o in self.mailed.values()}
        chance, rules = self.kernel.chance["intake"], self.company.policy
        attention = self.company.people.cover["sales"] * (1 - rules.draft_passed_over)
        for name, docstatus, customer, po, product, qty, day, price in records.sales_documents(self.kernel.now):
            if name in self.entered:
                continue
            order = asked.get((customer, po))
            due = date.fromisoformat(day)
            if not docstatus:
                # One passed over is still a draft at the next review.
                if chance.random() >= attention:
                    continue
                data = {"order": name}
                wanted = order and (order.product, order.qty, max(order.due, self.kernel.now.date()), order.price)
                if wanted != (product, qty, due, price) and chance.random() < rules.draft_error_caught:
                    if not order:
                        continue  # nothing was asked for under this number: it stays a draft
                    product, qty, due, price = wanted
                    data |= {"product": product, "qty": qty, "due": due, "price": price}
                self.kernel.emit("sales order approved", order.id if order else name, "sales", **data)
            case = order.id if order else name
            number = self._next_number(order) if order and order.id in self.entries else case
            entry = SalesEntry(number, po, customer, product, round(qty), due, price)
            self.entries.setdefault(case, []).append(number)
            self.entered[number] = entry
            insort(self.book, entry, key=lambda o: o.id)
            data = {"customer": customer, "product": product, "qty": entry.qty, "due": due, "price": price,
                    "order": name, "po": po}  # fmt: skip
            if number != case:
                data["entry"] = number
            self.kernel.emit("sales order entered", case, "sales", **data)

    # The order book

    def open_orders(self, book: dict[str, list] | None = None) -> list[SalesEntry]:
        """What the company believes customers wait for: the orders in its order book, not those still in the mail."""
        if not self.company.records:
            return [o for o in self.book if not o.shipped]
        book = book if book is not None else self.order_book()
        return [self._recorded(name, *book[name]) for name in sorted(book)]

    def order_book(self) -> dict[str, list]:
        """Each open order as the order book says: [day to leave, customer, their number, product, quantity, price]."""
        return self.company.records.sales(self.kernel.now)

    def _recorded(self, name: str, leaves: str, customer: str, po: str, product: str, qty: float, price: float):
        """An order as the records have it. The day the customer asked for is remembered by whoever entered it."""
        known = self.entered.get(name)
        due = known.due if known else date.fromisoformat(leaves)
        return SalesEntry(name, po, customer, product, round(qty), due, price)

    # Quotations

    def enquiry_received(self, case: str, asked: dict, speed: float) -> None:
        self.waiting_enquiries[case] = asked
        self._file(case, enquiry=True)
        first, last = self.company.policy.quote_days
        # A short-handed sales office answers later.
        days = first + int(speed * (last - first + 1)) + round(10 * (1 / self.company.people.cover["sales"] - 1))
        sent = self.kernel.moment(_working_days_after(self.kernel.now.date(), days), 14, stream="enquiries")
        self.kernel.later(sent, lambda: self._quote(case, asked, days))

    def _quote(self, case: str, asked: dict, days: int) -> None:
        if case in self.waiting_enquiries:
            # Nobody has entered the enquiry yet, so there is nothing to answer.
            tomorrow = working_day_from(self.kernel.now.date() + timedelta(days=1))
            again = self.kernel.moment(tomorrow, 14, stream="clerk")
            self.kernel.later(again, lambda: self._quote(case, asked, days))
            return
        product = self.products[asked["product"]]
        price = round(product.price * self.company.policy.quote_price, 2)
        offered = max(asked["wanted_days"], math.ceil(self.company.planning.promise_days(product.id, asked["qty"])))
        self.kernel.emit("quotation sent", case, "sales", customer=asked["customer"], product=product.id,
                         qty=asked["qty"], price=price, lead_days=offered)  # fmt: skip
        self.company.customers.consider(case, price, offered, days)

    # Price talks

    def price_review_requested(self, case: str, customer: str, product: str, reduction: float, talks: int) -> None:
        def agree():
            granted = reduction * self.company.policy.price_concession
            price = round(self.company.customers.contract_price(customer, product) * (1 - granted), 2)
            self.company.customers.agree_price(case, customer, product, price, reduction - granted)

        answer = working_day_from(self.kernel.now.date() + timedelta(days=talks))
        self.kernel.later(self.kernel.moment(answer, 15, stream="reviews"), agree)


def _transposed(qty: int, chance) -> int:
    """Two neighbouring digits swapped; a digit too many where there are none to swap."""
    digits = str(qty)
    places = [i for i in range(len(digits) - 1) if digits[i] != digits[i + 1] and (i or digits[1] != "0")]
    if not places:
        return qty * 10
    i = chance.choice(places)
    return int(digits[:i] + digits[i + 1] + digits[i] + digits[i + 2 :])


def _working_days_after(day: date, count: int) -> date:
    for _ in range(count):
        day = working_day_from(day + timedelta(days=1))
    return day
