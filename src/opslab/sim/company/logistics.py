"""The warehouse: receiving deliveries, shipping orders, and the invoices that follow both."""

from collections import Counter
from datetime import date, datetime, timedelta

from opslab import economics
from opslab.sim.calendar import working_day_from
from opslab.sim.company import policy
from opslab.sim.interface import Delivery, Receipt, SalesEntry

DOMESTIC_VAT = 0.23


class Logistics:
    def __init__(self, company):
        self.company, self.kernel = company, company.kernel
        self.enterprise = company.enterprise
        self.products = {p.id: p for p in company.enterprise.products}
        self.parts = {p.id: p for p in company.enterprise.parts}
        self.suppliers = {s.id: s for s in company.enterprise.suppliers}
        self.customers = {c.id: c for c in company.enterprise.customers}
        self.short_picks: dict[str, date] = {}  # when an order's pick last found less than the records said

    # Receiving

    def goods_arrived(self, delivery: Delivery) -> None:
        company, kernel = self.company, self.kernel
        case, supplier_id, quantities = delivery.id, delivery.supplier, delivery.quantities
        supplier = self.suppliers[supplier_id]
        arrived = kernel.now
        asked = None
        if company.records:
            # The warehouse takes no more than an order still asks for.
            asked = company.records.open_quantities(kernel.now, delivery.order)
            accepted = {p: min(q, round(asked.get(p, 0))) for p, q in quantities.items() if asked.get(p, 0) >= 0.5}
            refused = {p: q - accepted.get(p, 0) for p, q in quantities.items() if q > accepted.get(p, 0)}
            missing = {
                p: m
                for p, q in delivery.missing.items()
                if (m := min(q, round(asked.get(p, 0)) - accepted.get(p, 0))) > 0
            }
            if refused:
                kernel.emit("delivery refused", case, "logistics", supplier=supplier_id, quantities=refused)
            company.suppliers.accepted(delivery, accepted, missing)
            quantities = accepted
            if not quantities:
                company.suppliers.unloaded(delivery)
                return
        late = max(0, (arrived.date() - delivery.promised).days)
        value = sum(qty * self.parts[part].price * delivery.factor for part, qty in quantities.items())
        payable = value * (1 + DOMESTIC_VAT if supplier.country == "PL" else 1)
        rest_expected = None
        if delivery.missing:
            rest_expected = working_day_from(arrived.date() + timedelta(days=delivery.missing_days))
            kernel.emit("supplier wrote", case, "supplier", supplier=supplier_id, kind="part delivery",
                        delivered=quantities, outstanding=delivery.missing, expected=rest_expected)  # fmt: skip
            company.purchasing.supplier_wrote(case, supplier_id, "part delivery", rest_expected)

        # Unloaded and inspected before it counts as stock.
        self.kernel.later(
            arrived + timedelta(minutes=kernel.chance["timing"].randrange(60, 240)),
            lambda: self._inspect(delivery, quantities, asked, arrived, late, value, payable, rest_expected),
        )

    def _inspect(
        self,
        delivery: Delivery,
        quantities: dict,
        asked: dict | None,
        arrived: datetime,
        late: int,
        value: float,
        payable: float,
        rest_expected: date | None,
    ) -> None:
        company, kernel = self.company, self.kernel
        case, supplier_id = delivery.id, delivery.supplier
        supplier = self.suppliers[supplier_id]
        company.suppliers.unloaded(delivery)
        rejected = {}
        for part, qty in quantities.items():
            detection = company.quality.incoming_detection(supplier_id)
            sorted_out, share = company.plant.inspect(part, supplier_id, qty, detection)
            if sorted_out:
                rejected[part] = sorted_out
            company.plant.store(part, case, qty - sorted_out, share)
            company.books.received(part, qty - sorted_out)
        refused = sum(qty * self.parts[part].price * delivery.factor for part, qty in rejected.items())
        payable *= (value - refused) / value
        value -= refused
        data = {"supplier": supplier_id, "days_late": late, "arrived": arrived, "rejected": rejected}
        if delivery.order != case:
            data["order"] = delivery.order
        partly = asked is not None and any(quantities.get(p, 0) < round(q) for p, q in asked.items())
        if delivery.order != case or delivery.missing or partly:
            data |= {"delivered": quantities, "more": bool(delivery.missing)}
        kernel.emit("goods received", case, "logistics", **data)
        if delivery.missing:
            company.suppliers.send_rest(delivery, rest_expected)
        for part, qty in rejected.items():
            company.quality.nonconformity("incoming inspection", case, part, qty, [], supplier_id,
                                          supplier=supplier.name)  # fmt: skip
        # The invoice travels with the goods: ERPNext wants one exchange rate for receipt and invoice.
        kernel.later(
            kernel.now + timedelta(minutes=kernel.chance["timing"].randrange(60, 240)),
            lambda: company.finance.book_supplier_invoice(case, supplier, value, payable),
        )

    # Shipping

    def ship(self) -> None:
        company, kernel = self.company, self.kernel
        plant, sales = company.plant, company.sales

        def priority(order: SalesEntry):
            return policy.PRIORITY[sales.segment(order)], order.due, order.id

        book = sales.order_book() if company.records else None
        # What the warehouse believes is in stock, from its records; what is on the shelves may differ.
        believed = Counter(company.records.finished_stock(kernel.now)) if company.records else plant.finished
        for order in sorted(sales.open_orders(book), key=priority):
            # Orders from stock and B2B orders leave on the due date the order book gives, not before.
            leaves = date.fromisoformat(book[order.id][0]) if book else order.due
            if leaves > kernel.now.date() or believed[order.product] < order.qty:
                continue
            if plant.finished[order.product] < order.qty:
                # The records promise what the shelves do not have: nothing leaves, and it is noticed once a day.
                if self.short_picks.get(order.id) != kernel.now.date():
                    self.short_picks[order.id] = kernel.now.date()
                    kernel.emit("pick failed", order.id, "logistics", product=order.product, qty=order.qty,
                                recorded=believed[order.product], found=plant.finished[order.product])  # fmt: skip
                continue
            # A short-handed warehouse does not get everything out in one go.
            cover = company.people.cover["logistics"]
            if cover < 1 and kernel.chance["logistics"].random() > cover:
                continue
            taken = plant.pick(order.product, order.qty)
            if company.records:
                believed[order.product] -= order.qty
            order.shipped = True
            if entry := sales.entered.get(order.id):
                entry.shipped = True
            receipt = company.customers.receive(order, taken)
            value = receipt.accepted * order.price
            cost = receipt.accepted * economics.material_cost(self.enterprise, self.products[order.product])
            data = {"customer": order.customer, "product": order.product, "qty": order.qty, "due": receipt.due,
                    "days_late": receipt.days_late, "value": value, "material_cost": cost,
                    "lots": [[lot, qty] for lot, qty, _ in taken]}  # fmt: skip
            if order.id != receipt.order:
                data["entry"] = order.id
            if receipt.accepted != order.qty:
                data["accepted"] = receipt.accepted
            if not receipt.complete:
                data["complete"] = False
            kernel.emit("goods shipped", receipt.order, "logistics", **data)
            company.finance.sold(value - cost)
            if receipt.returned:
                self._expect_back(order, receipt)
            if receipt.accepted:
                delay = timedelta(minutes=kernel.chance["timing"].randrange(20, 120))
                kernel.later(kernel.now + delay, lambda o=order, r=receipt: self._invoice(o, r))

    def _expect_back(self, order: SalesEntry, receipt: Receipt) -> None:
        """What the customer did not accept comes back the next working day."""

        def arrive():
            self.company.plant.restock(order.product, receipt.returned)
            data = {"product": order.product, "qty": order.qty - receipt.accepted}
            if order.id != receipt.order:
                data["entry"] = order.id
            self.kernel.emit("goods returned", receipt.order, "logistics", **data)

        day = working_day_from(self.kernel.now.date() + timedelta(days=1))
        self.kernel.later(self.kernel.moment(day, 10), arrive)

    def _invoice(self, order: SalesEntry, receipt: Receipt) -> None:
        customer = self.customers[order.customer]
        value = receipt.accepted * order.price
        payable = value * (1 + DOMESTIC_VAT if customer.country == "PL" else 1)
        data = {"customer": customer.id, "amount": payable,
                "due": self.kernel.now.date() + timedelta(days=customer.payment_days)}  # fmt: skip
        if order.id != receipt.order:
            data["entry"] = order.id
        if receipt.accepted != order.qty:
            data["qty"] = receipt.accepted
        self.kernel.emit("sales invoice issued", receipt.order, "finance", **data)
        self.company.finance.output_tax(payable - value)
        self.company.customers.pay(order, payable)
