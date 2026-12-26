"""Release and promising rules that are off unless an experiment turns them on."""

from collections import Counter
from datetime import date

from opslab.profile import load
from opslab.sim.scenario import load_scenario
from opslab.sim.simulation import Simulation


def run(until=date(2026, 3, 13), **policy):
    scenario = load_scenario("baseline")
    scenario = scenario.model_copy(update={"policy": scenario.policy.model_copy(update=policy)})
    events = []
    sim = Simulation(load(), 1, events.append, scenario)
    sim.run(until)
    return sim, events


def change(sim, **policy):
    sim.company.policy = sim.company.policy.model_copy(update=policy)


def released(events):
    return sum(e.data["qty"] for e in events if e.activity == "work order released")


def test_looking_ahead_releases_more():
    assert released(run(release_ahead_days=5)[1]) > released(run()[1])


def test_levelling_builds_early_only_what_does_not_fit():
    sim, _ = run(level_weeks=12, level_load=0.05)
    assert sum(sim.company.planning._early().values()) > 0
    change(sim, level_load=10)
    assert not sim.company.planning._early()


def test_release_within_parts_cuts_to_whole_lots():
    sim, _ = run()
    product = sim.enterprise.products[0]
    free = Counter({part: per_unit * 250 for part, per_unit in product.bom.items()})
    assert sim.company.planning._take_parts(product.id, 1000, free) == 200
    assert sim.company.planning._take_parts(product.id, 1000, free) == 0


def test_promise_counts_more_than_released_work():
    sim, _ = run()
    planning, product = sim.company.planning, sim.enterprise.products[0].id
    qty = 10_000_000  # more than any line makes in the customer's lead time
    backlog = planning.promise_days(product, qty)
    change(sim, promise_from_demand=True)
    assert planning.promise_days(product, qty) > backlog
