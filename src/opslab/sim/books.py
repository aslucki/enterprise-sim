"""The company's records when no ERPNext keeps them: a stand-in that agrees with the goods at all times.

ERPNext is filled from the events and then read back, so it may disagree with what is there; this cannot.
"""

from collections import Counter

from opslab.sim.records import OrderLine, Procurement


class Books:
    def __init__(self, enterprise, world, company):
        self.products = {p.id: p for p in enterprise.products}
        self.world, self.company = world, company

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
        return Procurement(dict(self.world.plant.part_stock), dict(reserved), lines)

    def on_order(self) -> list:
        """Deliveries still to leave the supplier, as (date on the order, supplier, price factor, quantities)."""
        return [(d.recorded, d.supplier, d.factor, d.quantities) for d in self.world.suppliers.open.values()]

    def enter_date(self, order: str, day) -> None:
        suppliers = self.world.suppliers
        for delivery in (suppliers.open | suppliers.unloading).values():
            if delivery.order == order:
                delivery.recorded = day
