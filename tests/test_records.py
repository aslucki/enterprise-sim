"""Procurement decides on what the systems hold, and a replay reads there nothing twice."""

from dataclasses import replace
from datetime import date, datetime, timedelta

import pytest

from opslab.profile import load
from opslab.sim.records import Diverged, OrderLine, Procurement, Readings
from opslab.sim.scenario import load_scenario
from opslab.sim.world import World

NOW = datetime(2026, 3, 2, 8)
RECORDS = Procurement({"a": 10.0}, {"a": 4.0}, [OrderLine("PO-1", "a", 500.0, date(2026, 3, 9))])


def orders_to_second_suppliers(move_dates_by: int) -> int:
    events = []
    world = World(load(), 1, events.append, load_scenario("baseline"))

    def records(now):
        """As if someone had moved the delivery dates in the system from May on."""
        own = world.own_records()
        if now.date() < date(2026, 5, 1):
            return own
        moved = [replace(line, expected=line.expected + timedelta(days=move_dates_by)) for line in own.lines]
        return replace(own, lines=moved)

    world.records = records
    world.run(date(2026, 5, 15))
    return sum(e.activity == "purchase order sent" and "price_factor" in e.data for e in events)


def test_a_date_changed_in_the_system_changes_what_the_company_does():
    assert orders_to_second_suppliers(90) > orders_to_second_suppliers(0)


def test_a_replay_gets_back_what_was_read_and_reads_only_what_is_new(tmp_path):
    path = tmp_path / "readings.jsonl"
    assert Readings(lambda: RECORDS, path)(NOW, replaying=False) == RECORDS

    changed = replace(RECORDS, stock={"a": 0.0})
    again = Readings(lambda: changed, path, resume=True)
    assert again(NOW, replaying=True) == RECORDS
    assert again(NOW + timedelta(days=1), replaying=False) == changed


@pytest.mark.parametrize(("moment", "replaying"), [(NOW + timedelta(hours=1), True), (NOW, False)])
def test_a_replay_that_reads_at_another_time_is_refused(tmp_path, moment, replaying):
    path = tmp_path / "readings.jsonl"
    Readings(lambda: RECORDS, path)(NOW - timedelta(days=1), replaying=False)
    with pytest.raises(Diverged):
        Readings(lambda: RECORDS, path, resume=True)(moment, replaying)


def test_a_replay_with_a_reading_missing_is_refused(tmp_path):
    with pytest.raises(Diverged):
        Readings(lambda: RECORDS, tmp_path / "none.jsonl", resume=True)(NOW, replaying=True)
