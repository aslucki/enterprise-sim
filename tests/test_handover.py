from datetime import datetime, timedelta
from pathlib import Path

import pytest

from opslab.erp import book
from opslab.profile import load
from opslab.sim import handover
from opslab.sim.handover import Handover
from opslab.sim.simulation import Simulation

LAST = datetime(2026, 2, 27).date()


def run(handovers=()):
    events = []
    Simulation(load(), seed=1, emit=events.append, handovers=handovers).run(LAST)
    return events


def on_line_two(events, moment):
    """The work order L2 is on at a moment."""
    started = [e for e in events if e.activity == "production started" and e.actor == "L2" and e.time <= moment]
    return started[-1].case


@pytest.mark.parametrize("start", [datetime(2026, 2, 10, 10), datetime(2026, 2, 15, 12)], ids=["weekday", "sunday"])
def test_a_handed_over_line_makes_only_what_it_is_reported_to_have_made(start):
    alone = run()
    taken = Handover("L2", start, start + timedelta(hours=2), good=90, bad=4)
    events = run([taken])

    assert [e for e in events if e.time < start] == [e for e in alone if e.time < start]
    (back,) = [e for e in events if e.activity == "line handed back"]
    assert (back.time, back.data["good"], back.data["bad"]) == (taken.end, 90, 4)
    assert back.case == on_line_two(alone, start)

    part = next(e for e in events if e.activity == "production reported")
    assert (part.time, part.data["qty"], part.data["scrap"]) == (taken.end, 94, 4)
    assert part.data["segments"] == [(taken.start, taken.end)]

    finished = next(e for e in events if e.activity == "production finished" and e.case == back.case)
    assert finished.time > taken.end and finished.data["scrap"] >= 4
    assert finished.data["booked"] == {"qty": 94, "scrap": 4}
    # The job card times of the two bookings do not overlap.
    assert not [(a, b) for a, b in finished.data["segments"] if a < taken.end and b > taken.start]


def test_a_handover_that_completes_the_order_books_it_whole():
    start = datetime(2026, 2, 10, 10)
    events = run([Handover("L2", start, start + timedelta(hours=2), good=100_000, bad=0)])

    back = next(e for e in events if e.activity == "line handed back")
    finished = next(e for e in events if e.activity == "production finished" and e.case == back.case)
    assert back.data["beyond"] > 0 and finished.time == back.time
    assert "booked" not in finished.data and finished.data["segments"][-1] == (start, back.time)


def test_handovers_are_stored_in_order(tmp_path):
    path = tmp_path / "handover.json"
    first = Handover("L2", datetime(2026, 2, 10, 10), datetime(2026, 2, 10, 11), 5, 0)
    handover.record(path, first)

    assert handover.read(path) == [first]
    with pytest.raises(ValueError):
        handover.record(path, first)


def test_a_run_can_end_within_a_day():
    events = []
    Simulation(load(), seed=1, emit=events.append).run(LAST, stop=datetime(2026, 2, 27, 9))

    assert max(e.time for e in events) < datetime(2026, 2, 27, 9)


def test_erpnext_knows_what_to_do_with_every_event_of_a_handover():
    booker = Path(book.__file__).read_text()
    events = run([Handover("L2", datetime(2026, 2, 10, 10), datetime(2026, 2, 10, 12), good=90, bad=4)])

    assert not {e.activity for e in events if f'"{e.activity}"' not in booker}
