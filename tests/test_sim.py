import json
from collections import Counter
from datetime import date, datetime, timedelta

import pytest

from opslab.profile import load
from opslab.sim.calendar import easter, is_working_day, schedule
from opslab.sim.measures import measure
from opslab.sim.run import Diverged, simulate
from opslab.sim.scenario import load_scenario
from opslab.sim.simulation import Simulation
from opslab.sim.taxes import payroll

UNTIL = date(2026, 3, 31)


@pytest.fixture(scope="module")
def run():
    events = []
    sim = Simulation(load(), seed=1, emit=events.append)
    sim.run(UNTIL)
    return sim, events


def test_work_skips_nights_and_weekends():
    # Friday afternoon of a two-shift line: the rest goes to Monday.
    segments = schedule(datetime(2026, 3, 6, 19, 0), 180, shifts=2, hours_per_shift=7.5)
    assert segments == [
        (datetime(2026, 3, 6, 19, 0), datetime(2026, 3, 6, 21, 30)),
        (datetime(2026, 3, 9, 6, 0), datetime(2026, 3, 9, 6, 30)),
    ]


def test_events_are_in_time_order_and_each_case_follows_its_process(run):
    _, events = run
    assert [e.time for e in events] == sorted(e.time for e in events)

    steps: dict[str, list[str]] = {}
    for event in events:
        # News about a delivery on its way can come at any point before it arrives, or not at all.
        news = (
            "delivery expedited",
            "supplier wrote",
            "mail read",
            "delivery date entered",
            "order chased",
            "customer chased",
            "order mail read",
        )
        if event.activity not in news:
            steps.setdefault(event.case, []).append(event.activity)
    processes = {
        "SO": ["sales order received", "sales order entered", "goods shipped", "sales invoice issued", "customer paid"],
        "PO": ["purchase order sent", "goods received", "supplier invoice booked", "supplier paid"],
        "WO": ["work order released", "production started", "production finished"],
    }
    # An order typed wrong takes more steps than one typed right (tests/test_orders.py).
    disputed = {
        e.case for e in events if e.activity in ("customer disputed", "sales order corrected") or "entry" in e.data
    }
    for case, activities in steps.items():
        if case not in disputed and (expected := processes.get(case.split("-")[0])):
            assert activities == expected[: len(activities)], case


def test_no_step_of_a_case_is_instantaneous(run):
    _, events = run
    previous: dict[str, datetime] = {}
    for event in events:
        if event.case in previous and event.activity != "production started":
            assert event.time > previous[event.case], (event.case, event.activity)
        previous[event.case] = event.time


def test_finished_production_lies_between_start_and_report(run):
    _, events = run
    started = {e.case: e.time for e in events if e.activity == "production started"}
    finished = [e for e in events if e.activity == "production finished"]
    assert finished
    for event in finished:
        segments = event.data["segments"]
        assert started[event.case] <= segments[0][0]
        assert segments[-1][1] == event.time
        assert all(begin < end for begin, end in segments)


def test_one_line_never_works_on_two_orders_at_once(run):
    _, events = run
    busy: dict[str, list] = {}
    for event in events:
        if event.activity == "production finished":
            busy.setdefault(event.actor, []).extend(event.data["segments"])
    for line, segments in busy.items():
        ordered = sorted(segments)
        assert all(a[1] <= b[0] for a, b in zip(ordered, ordered[1:], strict=False)), line


def test_stock_never_goes_negative_and_orders_are_on_time(run):
    sim, _ = run
    assert min(sim.world.plant.part_stock.values()) >= -1e-6
    assert min(sim.world.plant.finished.values()) >= 0
    # An order left in the clerk's mailbox for days starts late and may ship late; the others are on time.
    due = [o for o in sim.world.customers.orders if o.due <= UNTIL and o.entered and (o.entered - o.sent).days < 1]
    assert due and all(o.shipped and o.shipped.date() <= o.due for o in due)


def test_customer_orders_arrive_on_working_days(run):
    _, events = run
    assert all(is_working_day(e.time.date()) for e in events if e.activity == "sales order received")


def test_same_seed_gives_the_same_run_and_another_seed_does_not(tmp_path):
    def log(seed: int, folder: str) -> str:
        scenario = load_scenario("baseline")
        return simulate(load(), date(2026, 2, 27), seed, scenario, runs=tmp_path / folder).log.read_text()

    assert log(1, "a") == log(1, "b")
    assert log(1, "a") != log(2, "c")
    assert Counter(json.loads(line)["activity"] for line in log(1, "a").splitlines())["opening balances"] == 1


YEAR_END = date(2026, 11, 30)


def run_year(name: str):
    return simulate(load(), YEAR_END, 1, load_scenario(name), runs=None)


@pytest.fixture(scope="module")
def years():
    return {name: run_year(name) for name in ["calm", "baseline", "motor-crisis"]}


def test_disruptions_happen_and_cost_something(years):
    results = {name: measure(load(), run.events, YEAR_END, date(2026, 3, 1)) for name, run in years.items()}
    calm, baseline, crisis = results["calm"], results["baseline"], results["motor-crisis"]
    assert calm["breakdown_hours"] == calm["scrapped"] == calm["late_deliveries"] == calm["penalties"] == 0
    assert baseline["breakdown_hours"] > 0 and baseline["scrapped"] > 0 and baseline["late_deliveries"] > 0
    assert crisis["on_time_oem"] < baseline["on_time_oem"] <= calm["on_time_oem"]
    assert crisis["profit"] < baseline["profit"] < calm["profit"]


def test_disrupted_run_keeps_stock_and_line_time_consistent(years):
    run = years["motor-crisis"]
    assert min(run.sim.world.plant.part_stock.values()) >= -1e-6
    assert min(run.sim.world.plant.finished.values()) >= 0
    busy: dict[str, list] = {}
    for event in run.events:
        if event.activity == "production finished":
            assert 0 <= event.data["scrap"] < event.data["qty"]
            busy.setdefault(event.actor, []).extend(event.data["segments"])
    for line, segments in busy.items():
        ordered = sorted(segments)
        assert all(a[1] <= b[0] for a, b in zip(ordered, ordered[1:], strict=False)), line


def test_same_chances_under_different_policies():
    """A scenario that changes only the company's rules must face the same customers."""

    def orders(name: str):
        # Won quotations are left out: whether an offer is taken depends on how the company performs.
        events = run_year(name).events
        return [e.data for e in events if e.activity == "sales order received" and "quotation" not in e.data]

    assert orders("motor-crisis") == orders("motor-crisis-buffered")


def test_each_months_vat_is_paid_the_following_month(years):
    run = years["baseline"]
    filed = {e.case: e for e in run.events if e.activity == "vat return filed"}
    paid = {e.case: e for e in run.events if e.activity == "vat paid"}
    assert len(filed) == 10  # January to October; November is due after the end of the run
    for event in filed.values():
        assert event.time.month == event.data["month"] + 1 and event.time.day >= 25
        assert event.data["output"] > 0
    assert paid and all(paid[case].time > filed[case].time for case in paid)


def test_payroll_parts_add_up():
    pay = payroll(100_000, 40, 4.3)
    assert pay["gross"] + pay["employer"] == pytest.approx(100_000)
    assert pay["net"] + pay["pit"] + pay["zus"] == pytest.approx(100_000)
    assert 0 < pay["pit"] < pay["zus"] < pay["net"]


def test_income_tax_advances_follow_the_profit_so_far(years):
    events = years["baseline"].events
    declared = [e for e in events if e.activity == "income tax advance declared"]
    assert len(declared) == 10
    assert all(e.time.day >= 20 and e.time.month == e.data["month"] + 1 for e in declared)
    profit = years["baseline"].sim.company.finance.profit
    so_far = sum(profit[m] for m in range(1, 11))
    assert sum(e.data["amount"] for e in declared) >= 0.19 * so_far - 1


class FakeBooks:
    def __init__(self):
        self.booked, self.remembered = [], []

    def __call__(self, event):
        self.booked.append(event.case)
        return [f"DOC-{event.case}"]

    def remember(self, event, documents):
        assert documents == [f"DOC-{event.case}"]
        self.remembered.append(event.case)


def test_advancing_books_only_what_is_new(tmp_path):
    scenario = load_scenario("baseline")

    def go(until: date, resume: bool = False, folder: str = "a"):
        books = FakeBooks()
        run = simulate(
            load(), until, 1, scenario, book=books, log=lambda _: None, runs=tmp_path / folder, resume=resume
        )
        return books, run.log.read_text()

    first, _ = go(date(2026, 2, 27))
    second, continued = go(date(2026, 3, 31), resume=True)
    at_once, direct = go(date(2026, 3, 31), folder="b")
    assert second.remembered == first.booked
    assert first.booked + second.booked == at_once.booked
    assert continued == direct


def test_advancing_refuses_a_changed_history(tmp_path):
    def go(seed: int, resume: bool):
        simulate(load(), date(2026, 2, 27), seed, book=FakeBooks(), log=lambda _: None, runs=tmp_path, resume=resume)

    go(1, False)
    with pytest.raises(Diverged):
        go(2, True)


@pytest.mark.parametrize(("year", "day"), [(2026, date(2026, 4, 5)), (2027, date(2027, 3, 28))])
def test_easter(year, day):
    assert easter(year) == day


def test_the_company_runs_on_into_the_next_year(monkeypatch):
    days = (date(2025, 12, 1) + timedelta(days=i) for i in range(600))
    monkeypatch.setattr("opslab.rates.load", lambda *paths: {d: 4.3 for d in days if d.weekday() < 5})
    events = []
    Simulation(load(), seed=1, emit=events.append).run(date(2027, 2, 26))
    cases = {e.case for e in events}
    assert {"MONTH-2027-01", "VAT-2026-12", "CIT-2026-12", "VAT-2027-01"} <= cases
    assert all(is_working_day(e.time.date()) for e in events if e.activity == "sales order received")


def test_stations_are_serviced_and_postponing_it_brings_more_breakdowns():
    def year(factor: float):
        scenario = load_scenario("baseline")
        policy = scenario.policy.model_copy(update={"service_interval_factor": factor})
        run = simulate(load(), YEAR_END, 1, scenario.model_copy(update={"policy": policy}), runs=None)
        return measure(load(), run.events, YEAR_END, date(2026, 3, 1))

    on_time, neglected = year(1.0), year(3.0)
    assert on_time["maintenance_hours"] > neglected["maintenance_hours"] > 0
    assert neglected["breakdown_hours"] > on_time["breakdown_hours"]


def test_a_complaint_can_be_traced_to_what_went_into_the_goods(years):
    events = years["baseline"].events
    shipped = {e.case: e.data for e in events if e.activity == "goods shipped"}
    consumed = {e.case: e.data["lots"] for e in events if e.activity == "production started"}
    purchases = {e.case for e in events if e.activity == "goods received"}
    complaints = [e for e in events if e.activity == "complaint received"]
    assert complaints
    for event in complaints:
        lots = {lot for lot, _ in shipped[event.data["sales_order"]]["lots"]}
        assert event.data["work_orders"] and set(event.data["work_orders"]) <= lots
        for work_order in event.data["work_orders"]:
            for taken in consumed[work_order].values():
                assert all(lot == "OPENING" or lot in purchases for lot, _ in taken)


def test_rejected_parts_are_not_paid_for(years):
    events = years["baseline"].events
    rejected = [e for e in events if e.activity == "goods received" and e.data["rejected"]]
    assert rejected
    returned = {e.data["purchase"] for e in events if e.activity == "rejected parts returned"}
    assert rejected[0].case in returned


def test_looser_inspection_lets_more_reach_the_customer():
    def year(detection: float):
        scenario = load_scenario("baseline")
        policy = scenario.policy.model_copy(update={"final_detection": detection})
        run = simulate(load(), YEAR_END, 1, scenario.model_copy(update={"policy": policy}), runs=None)
        return measure(load(), run.events, YEAR_END, date(2026, 3, 1))

    assert year(0.98)["complaints"] > year(0.999)["complaints"]


def test_stock_held_beyond_the_usual_is_paid_for_and_costs_money_to_hold():
    def start(name):
        events = []
        Simulation(load(), seed=1, emit=events.append, scenario=load_scenario(name)).run(UNTIL)
        return events[0].data, measure(load(), events, UNTIL)

    (usual, held), (more, held_more) = start("baseline"), start("motor-crisis-buffered")
    assert usual["cash_eur"] == load().finance.opening_cash
    assert usual["cash_eur"] - more["cash_eur"] == pytest.approx(more["stock_eur"] - usual["stock_eur"])
    assert held_more["holding"] > held["holding"]
