"""The world and the company stay apart (docs/adr/0001-world-and-company.md)."""

import ast
from datetime import date
from pathlib import Path

import pytest

from opslab.profile import load
from opslab.sim import interface
from opslab.sim.simulation import Simulation

SIM = Path(interface.__file__).parent


def imports(path: Path) -> set[str]:
    found = set()
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.Import):
            found |= {name.name for name in node.names}
        elif isinstance(node, ast.ImportFrom):
            assert not node.level, f"{path.name}: relative imports would slip past this check"
            found |= {f"{node.module}.{name.name}" for name in node.names}
    return found


@pytest.mark.parametrize(("side", "other"), [("world", "company"), ("company", "world")])
def test_one_side_does_not_import_the_other(side, other):
    forbidden = (f"opslab.sim.{other}", "opslab.sim.simulation", "opslab.sim.books")
    for path in (SIM / side).rglob("*.py"):
        assert not [name for name in imports(path) if name.startswith(forbidden)], path


def test_each_side_reaches_only_what_the_interface_lists():
    sim = Simulation(load(), 1, lambda event: None)

    with pytest.raises(AttributeError, match="not part of the Customers interface"):
        _ = sim.company.customers.demand_level
    with pytest.raises(AttributeError, match="not part of the Plant interface"):
        _ = sim.company.plant.problems
    with pytest.raises(AttributeError, match="not part of the Company interface"):
        _ = sim.world.plant.company.finance


def test_the_interface_lists_nothing_that_is_missing():
    sim = Simulation(load(), 1, lambda event: None)
    sim.run(date(2026, 1, 31))
    company = sim.company
    sides = [
        (company.customers, interface.Customers),
        (company.suppliers, interface.Suppliers),
        (company.plant, interface.Plant),
        (company.people, interface.People),
        (sim.world.customers.company, interface.Company),
    ]

    for side, contract in sides:
        for name in [n for n in [*vars(contract), *getattr(contract, "__annotations__", ())] if not n.startswith("_")]:
            assert hasattr(side, name), f"{contract.__name__}.{name}"
