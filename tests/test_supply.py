"""The OEM's schedule, planning from it, short deliveries and reactions to shortages."""

from collections import Counter
from datetime import date

from opslab.profile import load
from opslab.sim.run import simulate
from opslab.sim.scenario import load_scenario

UNTIL = date(2026, 11, 30)


def run(scenario: str = "baseline", **policy):
    chosen = load_scenario(scenario)
    chosen = chosen.model_copy(update={"policy": chosen.policy.model_copy(update=policy)})
    return simulate(load(), UNTIL, 1, chosen, runs=None).events


def of(events, activity: str) -> list:
    return [e for e in events if e.activity == activity]


def test_a_forecast_is_issued_every_month_for_the_weeks_ahead():
    issued = of(run(), "forecast issued")
    assert [e.time.month for e in issued] == list(range(1, 12))
    for event in issued:
        weeks = {day for _, day, _ in event.data["items"]}
        assert len(weeks) == 12 and min(weeks) >= event.time.date().replace(day=1)


def test_what_is_ordered_arrives_once_even_when_part_of_it_follows_later():
    events = run(expedite=True)
    ordered, received = {}, Counter()
    for event in of(events, "purchase order sent"):
        ordered[event.case] = event.data["quantities"]
    for event in of(events, "goods received"):
        order = event.data.get("order", event.case)
        for part, qty in event.data.get("delivered", ordered[order]).items():
            received[order, part] += qty
    short = [e for e in of(events, "goods received") if e.data.get("more")]
    assert short and all(received[case, p] <= q for case, parts in ordered.items() for p, q in parts.items())
    complete = [e.data["order"] for e in of(events, "goods received") if "order" in e.data]
    assert all(received[case, p] == q for case in complete for p, q in ordered[case].items())


def test_a_second_supplier_keeps_lines_working_when_the_first_stops():
    alone, helped = run("motor-crisis", second_source=False), run("motor-crisis")

    def waited(events):
        return sum(e.data["hours"] for e in of(events, "line waited for parts"))

    assert any(e.data.get("price_factor") for e in of(helped, "purchase order sent"))
    assert waited(helped) < waited(alone)


def test_express_transport_brings_goods_sooner_and_is_paid_for():
    events = run("motor-crisis", expedite=True)
    moved = of(events, "delivery expedited")
    arrived = {e.case: e.time.date() for e in of(events, "goods received")}
    assert moved and all(arrived[e.case] == e.data["expected"] for e in moved if e.case in arrived)
    booked = sum(e.data["costs"]["freight"] for e in of(events, "monthly costs booked"))
    assert booked > 0 and booked <= sum(e.data["cost"] for e in moved) + 0.01
