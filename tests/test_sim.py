import json
from collections import Counter
from datetime import date, datetime

import pytest

from opslab.profile import load
from opslab.sim.calendar import is_working_day, schedule
from opslab.sim.run import simulate
from opslab.sim.world import World

UNTIL = date(2026, 3, 31)


@pytest.fixture(scope="module")
def run():
    events = []
    world = World(load(), seed=1, emit=events.append)
    world.run(UNTIL)
    return world, events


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
        steps.setdefault(event.case, []).append(event.activity)
    processes = {
        "SO": ["sales order received", "goods shipped", "sales invoice issued", "customer paid"],
        "PO": ["purchase order sent", "goods received", "supplier invoice booked", "supplier paid"],
        "WO": ["work order released", "production started", "production finished"],
    }
    for case, activities in steps.items():
        if expected := processes.get(case.split("-")[0]):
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
    world, _ = run
    assert min(world.part_stock.values()) >= -1e-6
    assert min(world.finished.values()) >= 0
    due = [o for o in world.sales_orders if o.due <= UNTIL]
    assert due and all(o.shipped and o.shipped.date() <= o.due for o in due)


def test_customer_orders_arrive_on_working_days(run):
    _, events = run
    assert all(is_working_day(e.time.date()) for e in events if e.activity == "sales order received")


def test_same_seed_gives_the_same_run_and_another_seed_does_not(tmp_path):
    def log(seed: int, folder: str) -> str:
        _, path = simulate(load(), date(2026, 2, 27), seed, log=lambda _: None, runs=tmp_path / folder)
        return path.read_text()

    assert log(1, "a") == log(1, "b")
    assert log(1, "a") != log(2, "c")
    assert Counter(json.loads(line)["activity"] for line in log(1, "a").splitlines())["opening balances"] == 1
