"""Production planning handed to a solution from outside: the shop floor works from what ERPNext says."""

from datetime import date, datetime

from opslab.profile import load
from opslab.sim.scenario import load_scenario
from opslab.sim.simulation import Simulation

SINCE = datetime(2026, 3, 2)


class Systems:
    """Records that someone outside writes work orders into; everything else is as it is."""

    def __init__(self, sim: Simulation):
        self.sim = sim
        self.released: dict[str, list] = {}
        self.drafts: dict[str, list] = {}

    def work_orders(self, now):
        ours = [[w.id, w.product, w.qty, "2026-01-01 00:00:00"] for w in self.sim.company.planning.queue]
        return ours + [[name, *row] for name, row in self.released.items() if name not in self.started]

    def being_made(self, now):
        return dict(self.sim.world.plant.in_production)

    def draft_work_orders(self, now):
        return [[name, *row] for name, row in self.drafts.items() if name not in self.released]

    def procurement(self, now):
        return self.sim.books.procurement()

    def letters(self, now):
        return []

    def finished_stock(self, now):
        return dict(self.sim.world.plant.finished)

    def sales(self, now):
        return {
            o.id: [o.due.isoformat(), o.customer, o.po, o.product, o.qty, o.price]
            for o in self.sim.company.sales.book
            if not o.shipped
        }

    def open_quantities(self, now, order):
        return {line.part: line.qty for line in self.sim.books.procurement().lines if line.order == order}


def run(by_hand, *processes):
    events = []
    cutover = dict.fromkeys(processes, SINCE)
    sim = Simulation(load(), 1, events.append, load_scenario("baseline"), cutover=cutover)
    systems = Systems(sim)
    systems.started = []
    sim.use(systems)

    def note(event):
        events.append(event)
        if event.activity == "production started":
            systems.started.append(event.case)
        if event.activity == "work order approved":
            systems.released[event.case] = systems.drafts[event.case]

    sim.kernel.log = note
    sim.kernel.later(datetime(2026, 3, 2, 6), lambda: by_hand(systems))
    sim.run(date(2026, 3, 31))
    return events


def made(events) -> list[str]:
    since = [e for e in events if e.time >= datetime(2026, 3, 9)]
    return [e.case for e in since if e.activity == "production started"]


def order(product: str, planned: str, qty: int = 100) -> list:
    return [product, qty, planned]


def product() -> str:
    return load().products[0].id


def test_after_the_cutover_nothing_is_released_unless_the_solution_does_it():
    events = run(lambda systems: None, "planning.release")

    assert not [e for e in events if e.activity == "work order released" and e.time >= SINCE]


def test_a_released_order_is_made_without_anyone_approving_it():
    events = run(lambda s: s.released.update(OUT1=order(product(), "2026-03-10 08:00:00")), "planning.release")

    (started,) = [e for e in events if e.activity == "production started" and e.case == "OUT1"]
    assert started.time >= datetime(2026, 3, 10, 8)
    assert not [e for e in events if e.activity == "work order approved"]


def test_a_draft_is_made_once_the_planner_has_approved_it():
    events = run(lambda s: s.drafts.update(OUT1=order(product(), "2026-03-02 00:00:00")), "planning.release")

    (approved,) = [e for e in events if e.activity == "work order approved"]
    (started,) = [e for e in events if e.activity == "production started" and e.case == "OUT1"]
    assert approved.actor == "planning" and SINCE < approved.time <= started.time


def test_the_line_keeps_the_order_the_solution_plans():
    def three(systems):
        for name, day in (("OUT1", "12"), ("OUT2", "10"), ("OUT3", "11")):
            systems.released[name] = order(product(), f"2026-03-{day} 05:00:00", 100)

    events = run(three, "planning.release", "planning.sequence")

    assert made(events) == ["OUT2", "OUT3", "OUT1"]
