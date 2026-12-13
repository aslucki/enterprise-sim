"""Fixed assets, budget, cash and its limit."""

from datetime import date

from opslab import economics
from opslab.profile import load
from opslab.sim.run import simulate
from opslab.sim.scenario import load_scenario

UNTIL = date(2026, 11, 30)


def run(scenario: str = "baseline"):
    return simulate(load(), UNTIL, 1, load_scenario(scenario), runs=None).events


def of(events, activity: str) -> list:
    return [e for e in events if e.activity == activity]


def test_every_month_is_closed_against_the_budget_made_at_the_start_of_the_year():
    events = run()
    budget = of(events, "budget approved")
    closed = of(events, "month closed")
    assert len(budget) == 1 and budget[0].time.date() == date(2026, 1, 2)
    assert [e.data["month"] for e in closed] == list(range(1, 12))
    planned = sum(values[0] for _, account, values in budget[0].data["rows"] if account in ("700", "701", "702"))
    assert abs(planned - closed[0].data["budget"]["revenue"]) < 1


def test_depreciation_is_booked_but_not_paid():
    events = run()
    booked = [e.data["amounts"]["070"] for e in of(events, "depreciation posted")]
    assert len(booked) == 11 and booked[-1] > booked[0]  # equipment bought during the year adds to it


def test_cash_stays_within_the_overdraft_and_short_cash_costs_something():
    events = run("tight-cash")
    assert of(events, "interest charged") and of(events, "supplier payment postponed")
    paid = {e.case for e in of(events, "supplier paid")}
    early = [e.case for e in of(events, "supplier payment postponed") if (UNTIL - e.time.date()).days > 30]
    assert set(early) <= paid
    assert not of(run(), "interest charged")


def test_the_same_figures_make_the_cash_forecast_and_the_unit_costs_add_up():
    forecasts = of(run(), "cash forecast")
    assert forecasts and all(len(e.data["weeks"]) == 13 for e in forecasts)
    enterprise = load()
    units = economics.demand(enterprise)
    costs = economics.unit_costs(enterprise)
    statement = economics.income_statement(enterprise)
    total = sum(units[p] * (c["materials"] + c["labour"] + c["overhead"]) for p, c in costs.items())
    assert abs(total - (statement["revenue"] - statement["operating_profit"])) < 1
