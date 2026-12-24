"""People as capacity: absences, turnover, overtime."""

from datetime import date

from opslab.profile import load
from opslab.sim.run import simulate
from opslab.sim.scenario import load_scenario
from opslab.sim.world.staff import opening_staff

UNTIL = date(2026, 11, 30)


def run(scenario: str = "baseline", **policy):
    chosen = load_scenario(scenario)
    chosen = chosen.model_copy(update={"policy": chosen.policy.model_copy(update=policy)})
    return simulate(load(), UNTIL, 1, chosen, runs=None).events


def of(events, activity: str) -> list:
    return [e for e in events if e.activity == activity]


def test_everyone_on_the_first_day_has_a_name_of_their_own():
    enterprise = load()
    people = opening_staff(enterprise)
    assert len(people) == len({name for name, _ in people}) == sum(d.headcount for d in enterprise.departments)


def test_without_absences_or_resignations_all_work_gets_done():
    weeks = of(run("calm"), "staffing")
    assert weeks and all(set(e.data["cover"].values()) == {1.0} and not e.data["overtime_eur"] for e in weeks)


def test_those_who_leave_are_replaced_later():
    events = run("labour-shortage")
    left, hired = of(events, "employee left"), of(events, "employee hired")
    assert left and hired and len(hired) <= len(left)
    # Everyone is hired once, under a name nobody had, and nobody leaves who is not there.
    employed = {name for name, _ in opening_staff(load())}
    for event in events:
        name = event.data.get("name")
        if event.activity == "employee hired":
            assert name not in employed
            employed.add(name)
        elif event.activity == "employee left":
            assert name in employed
    assert hired[0].time > left[0].time


def test_overtime_makes_up_for_part_of_the_absences_and_costs_money():
    with_it, without = of(run(), "staffing"), of(run(overtime_limit=0), "staffing")
    assert sum(e.data["overtime_eur"] for e in with_it) > 0 == sum(e.data["overtime_eur"] for e in without)
    lines = "manufacturing"
    assert sum(e.data["cover"][lines] for e in with_it) > sum(e.data["cover"][lines] for e in without)


def test_the_same_people_resign_whatever_the_company_does():
    def names(events):
        return [e.data["name"] for e in of(events, "employee left")][:10]

    assert names(run()) == names(run(overtime_limit=0))
