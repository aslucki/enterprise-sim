"""The company's records when no ERPNext keeps them: a stand-in that agrees with the goods at all times.

ERPNext is filled from the events and then read back, so it may disagree with what is there; this cannot.
"""

from collections import Counter

from opslab.sim.records import OrderLine, Procurement


class Books:
    def __init__(self, enterprise, world, company):
        self.products = {p.id: p for p in enterprise.products}
        self.world, self.company = world, company
        self.errors = world.plant.scenario.stock
        self.misbooked = Counter()  # by part: booked in above what came
        self.corrected = Counter()  # by part: differences that counts have removed

    def received(self, part: str, qty: float) -> None:
        """The warehouse books a receipt, now and then wrongly."""
        if not self.errors.booking_errors:
            return
        chance = self.company.kernel.chance["booking"]
        wrong, size, up = chance.random(), chance.uniform(*self.errors.booking_error_size), chance.random() < 0.5
        if wrong < self.errors.booking_errors:
            self.misbooked[part] += qty * size * (1 if up else -1)

    def count(self, parts: list[str]) -> None:
        for part in parts:
            self.corrected[part] = self.world.plant.vanished[part] + self.misbooked[part]

    def _recorded(self, part: str, on_shelf: float) -> float:
        return on_shelf + self.world.plant.vanished[part] + self.misbooked[part] - self.corrected[part]

    def procurement(self) -> Procurement:
        reserved = Counter()
        for work in self.company.planning.queue:
            for part, per_unit in self.products[work.product].bom.items():
                reserved[part] += per_unit * work.qty
        suppliers = self.world.suppliers
        lines = [
            OrderLine(d.order, part, d.quantities.get(part, 0) + d.missing.get(part, 0), d.recorded)
            for d in (suppliers.open | suppliers.unloading).values()
            for part in d.quantities | d.missing
        ]
        stock = {part: self._recorded(part, qty) for part, qty in self.world.plant.part_stock.items()}
        return Procurement(stock, dict(reserved), lines)

    def on_order(self) -> list:
        """Deliveries still to leave the supplier, as (date on the order, supplier, price factor, quantities)."""
        return [(d.recorded, d.supplier, d.factor, d.quantities) for d in self.world.suppliers.open.values()]

    def enter_date(self, order: str, day) -> None:
        suppliers = self.world.suppliers
        for delivery in (suppliers.open | suppliers.unloading).values():
            if delivery.order == order:
                delivery.recorded = day
