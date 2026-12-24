"""The sales office: orders and enquiries arriving by mail, quotations, and the yearly price talks."""

import math
from bisect import insort
from datetime import date, timedelta

from opslab.sim.calendar import working_day_from
from opslab.sim.interface import OrderMail, SalesOrder


class Sales:
    def __init__(self, company):
        self.company, self.kernel = company, company.kernel
        self.products = {p.id: p for p in company.enterprise.products}
        self.customers = {c.id: c for c in company.enterprise.customers}
        self.orders_inbox: list[OrderMail] = []  # what customers sent and the clerk has not read yet
        self.mailed: dict[str, SalesOrder] = {}  # every purchase order received, entered or not
        self.book: list[SalesOrder] = []  # the orders entered, by number
        self.waiting_enquiries: dict[str, dict] = {}  # asked for, not yet entered: case -> what was asked

    def segment(self, order: SalesOrder) -> str:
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

    def read_orders(self) -> None:
        today = self.kernel.now.date()
        waiting = [m for m in self.orders_inbox if m.due <= today]
        for mail in waiting:
            self.orders_inbox.remove(mail)
        if waiting:
            self.kernel.env.process(self._handle(waiting))

    def _handle(self, messages: list[OrderMail]):
        chance, emit = self.kernel.chance["clerk"], self.kernel.emit
        for message in messages:
            yield self.kernel.env.timeout(chance.randrange(3, 12))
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
            if message.overlooked or order.entered:
                continue
            yield self.kernel.env.timeout(chance.randrange(2, 6))
            self.company.customers.confirm(order)
            insort(self.book, order, key=lambda o: o.id)
            data = {"customer": order.customer, "product": order.product, "qty": order.qty, "due": order.due,
                    "price": order.price, "written": message.written}  # fmt: skip
            if order.quotation:
                data["quotation"] = order.quotation
            emit("sales order entered", order.id, "sales", **data)

    # The order book

    def open_orders(self, book: dict[str, str] | None = None) -> list[SalesOrder]:
        """What the company believes customers wait for: the orders in its order book, not those still in the mail."""
        entered = [o for o in self.book if not o.shipped]
        if self.company.records:
            book = book if book is not None else self.order_book()
            return [o for o in entered if o.id in book]
        return entered

    def order_book(self) -> dict[str, str]:
        """The day each open order is to leave, as the order book says."""
        return self.company.records.sales(self.kernel.now)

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
        offered = max(asked["wanted_days"], math.ceil(self.company.planning.backlog_days(product.line)))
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


def _working_days_after(day: date, count: int) -> date:
    for _ in range(count):
        day = working_day_from(day + timedelta(days=1))
    return day
