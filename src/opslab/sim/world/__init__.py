"""What the company cannot change by deciding: customers, suppliers, its own people, goods and machines.

Scenario parameters set how it behaves. It does not import the company; see docs/adr/0001-world-and-company.md.
"""

from opslab.sim.kernel import START
from opslab.sim.world.customers import Customers
from opslab.sim.world.plant import Plant
from opslab.sim.world.staff import Staff
from opslab.sim.world.suppliers import Suppliers


class World:
    def __init__(self, enterprise, kernel, scenario, handovers, overtime_limit: float, extra_operators: float):
        """The last two are the company's: how much extra time it asks for, and how many more people it keeps."""
        self.people = Staff(enterprise, scenario.staff, overtime_limit, extra_operators, kernel.seed, START)
        self.plant = Plant(enterprise, kernel, scenario, handovers, self.people)
        self.customers = Customers(enterprise, kernel, scenario)
        self.suppliers = Suppliers(enterprise, kernel, scenario, self.plant)

    def connect(self, company) -> None:
        self.plant.company = self.customers.company = self.suppliers.company = company
