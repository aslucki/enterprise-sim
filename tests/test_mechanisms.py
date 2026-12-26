"""Changeovers, defects the end test cannot see, and records that drift from the shelves: all off by default."""

from datetime import date

import pytest

from opslab.profile import load
from opslab.sim.run import simulate
from opslab.sim.scenario import load_scenario

UNTIL = date(2026, 6, 30)


def run(**sections):
    scenario = load_scenario("baseline")
    scenario = scenario.model_copy(
        update={name: getattr(scenario, name).model_copy(update=change) for name, change in sections.items()}
    )
    return simulate(load(), UNTIL, 1, scenario, runs=None)


def count(events, activity):
    return sum(e.activity == activity for e in events)


def test_a_line_loses_time_when_it_goes_over_to_another_product():
    result = run(production={"changeover_hours": 2.0})
    changed = [e for e in result.events if e.activity == "line changed over"]
    assert changed and {e.actor for e in changed} <= {"L2", "L3", "L4"}  # L1 makes one product


def test_defects_the_end_test_cannot_see_reach_customers():
    seen = run(quality={"line_problems": 4.0, "supplier_problems": 0.0})
    hidden = run(quality={"line_problems": 4.0, "supplier_problems": 0.0, "latent_share": 1.0})
    assert count(hidden.events, "complaint received") > count(seen.events, "complaint received")


def test_unrecorded_losses_are_found_on_the_shelf_and_counted():
    result = run(stock={"loss_rate": 0.1})
    assert any(e.data["shown"] for e in result.events if e.activity == "part missing")
    assert all(q >= 0 for q in result.sim.world.plant.part_stock.values())


def test_a_count_puts_the_records_right():
    result = run(stock={"loss_rate": 0.1}, policy={"count_every_days": 1})
    books, plant = result.sim.books, result.sim.world.plant
    books.count(list(plant.part_stock))
    assert books.procurement().stock == pytest.approx(plant.part_stock)


def test_a_supplier_owed_money_holds_its_deliveries():
    result = run(supply={"credit_hold": True}, finance={"opening_cash": 100_000, "overdraft_limit": 0})
    assert count(result.events, "supplier payment postponed") and count(result.events, "delivery held")


def test_a_line_does_not_start_what_the_racks_have_no_room_for():
    full = run(production={"warehouse_days": 1})
    assert count(full.events, "production started") < count(run().events, "production started")


def test_work_orders_do_not_all_take_their_nominal_time():
    steady, varying = run(production={"pace_spread": 0}), run(production={"pace_spread": 0.1})
    times = [[e.time for e in r.events if e.activity == "production finished"][:50] for r in (steady, varying)]
    assert times[0] != times[1]
