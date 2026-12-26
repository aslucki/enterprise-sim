"""Suppliers and their carriers: what they accept, when it comes, and what they write about it."""

from datetime import date, timedelta

from opslab.sim.calendar import working_day_from
from opslab.sim.interface import Delivery
from opslab.sim.kernel import Kernel


class Suppliers:
    def __init__(self, enterprise, kernel: Kernel, scenario, plant):
        self.kernel, self.scenario, self.plant = kernel, scenario, plant
        self.company = None
        self.suppliers = {s.id: s for s in enterprise.suppliers}
        self.parts = {p.id: p for p in enterprise.parts}
        self.open: dict[str, Delivery] = {}
        self.unloading: dict[str, Delivery] = {}  # arrived, not yet counted into stock

    def order(self, case: str, supplier_id: str, quantities: dict[str, int], factor: float) -> None:
        """Take an order the company has placed."""
        supplier, rules, chance = self.suppliers[supplier_id], self.scenario.supply, self.kernel.chance["supply"]
        now = self.kernel.now
        due = now.date() + timedelta(days=supplier.lead_time_days)
        promised, arrival = working_day_from(due), working_day_from(self._arrival(supplier, due))
        if self.company.owes(supplier_id):
            # A supplier owed money past its date is in no hurry to ship more.
            arrival = working_day_from(arrival + timedelta(days=7))
        missing, days = {}, 0
        if chance.random() < rules.short_deliveries:
            share = chance.uniform(*rules.short_share)
            missing = {p: round(q * share) for p, q in quantities.items() if round(q * share)}
            days = chance.randint(*rules.short_days)
        sent = {p: q - missing.get(p, 0) for p, q in quantities.items()}
        delivery = Delivery(case, case, supplier_id, sent, factor, promised, promised,
                            self.kernel.moment(arrival, 7, 180), missing, days)  # fmt: skip
        self._expect(delivery)
        self._confirm(delivery, quantities)
        if arrival > promised:
            # Suppliers say they will be late shortly before the goods were due, and at once when they have stopped.
            told = working_day_from(promised - timedelta(days=10))
            for outage in rules.outages:
                if outage.supplier == supplier_id and arrival > outage.end:
                    told = min(told, working_day_from(outage.start))
            told = max(told, working_day_from(now.date() + timedelta(days=1)))
            moment = self.kernel.moment(told, 10)
            # The message is in the mailbox a while before anyone enters the new date.
            written = moment - timedelta(minutes=self.kernel.chance["mail"].randrange(10, 120))
            self.kernel.later(written, lambda: self._announce_delay(delivery, arrival))

    def receive_letter(self, order: str, supplier: str, state: str, lines: dict[str, list[float]]) -> None:
        """A supplier takes an order as it stands when the company's mail about it is read. `lines` are what the order
        still asks for, as quantity and unit price by part."""
        coming = [d for d in self.open.values() if d.order == order]
        if state == "cancelled":
            for delivery in coming:
                del self.open[delivery.id]
                self.kernel.emit("order cancelled", delivery.id, "supplier", supplier=supplier)
                self._write(delivery.id, supplier, "cancellation")
            return
        # A supplier delivers only what it sells, whatever an order asks for.
        lines = {part: line for part, line in lines.items() if self._sells(supplier, part)}
        if state != "open" or not lines:
            return
        quantities = {part: round(qty) for part, (qty, _) in lines.items()}
        if not coming:
            # Something ordered before, and arrived: the supplier has nothing to add.
            if order.startswith("PO-"):
                return
            self._accept(order, supplier, lines, quantities)
            return
        delivery = coming[0]
        if quantities == {p: delivery.quantities.get(p, 0) + delivery.missing.get(p, 0) for p in quantities}:
            self.answer(delivery.id)
            return
        delivery.quantities, delivery.missing = quantities, {}
        self.kernel.emit("order changed", delivery.id, "supplier", supplier=supplier, quantities=quantities)
        self._confirm(delivery, quantities)

    def _sells(self, supplier: str, part: str) -> bool:
        goods = self.parts.get(part)
        return bool(goods) and (goods.supplier == supplier or bool(goods.second) and goods.second.supplier == supplier)

    def _accept(self, order: str, supplier_id: str, lines: dict, quantities: dict[str, int]) -> None:
        """An order the simulation did not place: typed into the system and sent by mail."""
        supplier, case = self.suppliers[supplier_id], self.kernel.next_id("PO")
        listed = sum(qty * self.parts[p].price for p, (qty, _) in lines.items())
        factor = sum(qty * price for qty, price in lines.values()) / listed
        self.kernel.emit("order received", case, "supplier", supplier=supplier_id, order=order, quantities=quantities)
        today = self.kernel.now.date()
        due = today + timedelta(days=supplier.lead_time_days)
        promised, arrival = working_day_from(due), working_day_from(self._arrival(supplier, due))
        delivery = Delivery(case, case, supplier_id, quantities, factor, promised, promised,
                            self.kernel.moment(arrival, 7, 180), recorded=promised)  # fmt: skip
        self._expect(delivery)
        self._confirm(delivery, quantities)
        if arrival > promised:
            told = working_day_from(max(promised - timedelta(days=10), self.kernel.now.date() + timedelta(days=1)))
            self.kernel.later(self.kernel.moment(told, 9), lambda: self._announce_delay(delivery, arrival))

    def _arrival(self, supplier, promised: date) -> date:
        """When the goods really come: late as often as the supplier is, and not during an outage."""
        rules, chance = self.scenario.supply, self.kernel.chance["supply"]
        arrival = promised
        if rules.late_deliveries and chance.random() > supplier.on_time:
            delay = supplier.lead_time_days * chance.uniform(*rules.delay_share)
            arrival += timedelta(days=max(2, round(delay)))
        for outage in rules.outages:
            if outage.supplier == supplier.id and outage.start <= arrival <= outage.end:
                arrival = outage.end + timedelta(days=1)
        return arrival

    # What they write

    def _write(self, case: str, supplier_id: str, kind: str, **facts) -> None:
        self.kernel.emit("supplier wrote", case, "supplier", supplier=supplier_id, kind=kind, **facts)
        self.company.supplier_wrote(case, supplier_id, kind, facts.get("expected"))

    def _confirm(self, delivery: Delivery, quantities: dict[str, int]) -> None:
        """The supplier answers an order within the day, with the date it was given by its own lead time."""
        moment = self.kernel.moment(working_day_from(self.kernel.now.date()), 11, 240, "mail")
        promised = delivery.promised
        self.kernel.later(
            max(moment, self.kernel.now + timedelta(hours=1)),
            lambda: self._write(
                delivery.id,
                delivery.supplier,
                "confirmation",
                quantities=quantities,
                expected=promised,
                price_factor=delivery.factor,
            ),
        )

    def _announce_delay(self, delivery: Delivery, day: date) -> None:
        if delivery.id in self.open and not delivery.expedited:
            delivery.expected = day
            self._write(delivery.id, delivery.supplier, "new date", expected=day, was=delivery.promised)

    def outstanding(self) -> list[tuple[str, str, str]]:
        """Deliveries not yet arrived, as (delivery, purchase order, supplier)."""
        return [(d.id, d.order, d.supplier) for d in self.open.values()]

    def coming(self, order: str) -> list[str]:
        return [d.id for d in self.open.values() if d.order == order]

    def answer(self, delivery: str) -> None:
        """Asked about an order, the supplier says a few hours later when the goods will come."""
        asked = self.open[delivery]
        moment = self.kernel.now + timedelta(minutes=self.kernel.chance["mail"].randrange(60, 240))

        def reply():
            if asked.id in self.open:
                self._write(asked.id, asked.supplier, "new date", expected=asked.expected, was=asked.promised)

        self.kernel.later(moment, reply)

    # Faster transport

    def express_offer(self, delivery: str) -> tuple[date, float] | None:
        """The day the goods could be here and what that costs, if it is at least two days sooner."""
        goods = self.open[delivery]
        supplier, today = self.suppliers[goods.supplier], self.kernel.now.date()
        day = working_day_from(max(goods.expected - timedelta(days=supplier.express_saves_days),
                                   today + timedelta(days=3)))  # fmt: skip
        # A supplier that is not delivering at all cannot be hurried.
        stopped = any(o.supplier == supplier.id and o.start <= day <= o.end for o in self.scenario.supply.outages)
        if goods.expedited or stopped or (goods.expected - day).days < 2:
            return None
        cost = supplier.express_premium * sum(
            qty * self.parts[part].price * goods.factor for part, qty in goods.quantities.items()
        )
        return day, cost

    def express(self, delivery: str, day: date, cost: float) -> None:
        goods = self.open[delivery]
        goods.expedited, goods.expected, goods.arrival = True, day, self.kernel.moment(day, 7, 180)
        self._expect(goods)
        self.kernel.emit("delivery expedited", goods.id, "procurement", supplier=goods.supplier, expected=day,
                         cost=round(cost, 2))  # fmt: skip
        answered = self.kernel.now + timedelta(minutes=self.kernel.chance["mail"].randrange(60, 180))
        self.kernel.later(
            answered,
            lambda: self._write(goods.id, goods.supplier, "new date", expected=day, was=goods.promised),
        )

    # The trucks

    def _expect(self, delivery: Delivery) -> None:
        """Have the goods arrive; a delivery moved since is left to the later call."""
        self.open[delivery.id] = delivery
        moment = delivery.arrival

        def arrive():
            # Not if it was moved, or cancelled, since this was arranged.
            if delivery.arrival == moment and self.open.get(delivery.id) is delivery:
                if self.scenario.supply.credit_hold and self.company.owes(delivery.supplier):
                    later = working_day_from(self.kernel.now.date() + timedelta(days=7))
                    delivery.arrival = self.kernel.moment(later, 7, 180)
                    self.kernel.emit("delivery held", delivery.id, "supplier", supplier=delivery.supplier)
                    self._expect(delivery)
                    return
                del self.open[delivery.id]
                self.unloading[delivery.id] = delivery
                self.company.goods_arrived(delivery)

        self.kernel.later(moment, arrive)

    def accepted(self, delivery: Delivery, quantities: dict, missing: dict) -> None:
        """What the warehouse took; the rest goes back on the truck, and what was to follow shrinks with it."""
        delivery.quantities, delivery.missing = quantities, missing

    def unloaded(self, delivery: Delivery) -> None:
        del self.unloading[delivery.id]

    def send_rest(self, delivery: Delivery, day: date) -> None:
        """What was missing from a delivery follows."""
        self._expect(
            Delivery(f"{delivery.id}-B", delivery.id, delivery.supplier, delivery.missing, delivery.factor,
                     delivery.promised, day, self.kernel.moment(day, 7, 180), recorded=delivery.recorded)
        )  # fmt: skip
