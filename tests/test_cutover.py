"""A process handed to a solution from outside (docs/integration.md)."""

from datetime import date, datetime

from opslab import integration
from opslab.profile import load
from opslab.sim.run import simulate
from opslab.sim.scenario import load_scenario
from opslab.sim.simulation import Simulation

SINCE = datetime(2026, 3, 1)
BUYERS = ("purchase order sent", "mail read", "delivery date entered", "order chased", "delivery expedited")


def events(**settings):
    found = []
    Simulation(load(), 1, found.append, load_scenario("motor-crisis"), **settings).run(date(2026, 10, 30))
    return found


def test_after_the_cutover_the_companys_people_leave_purchasing_alone():
    alone, handed = events(), events(cutover={"purchasing": SINCE})

    assert [e for e in handed if e.time < SINCE] == [e for e in alone if e.time < SINCE]
    assert not [e for e in handed if e.time >= SINCE and e.activity in BUYERS]

    # Nobody buys, so the lines run dry: the job is real and someone has to do it.
    def made(found):
        return sum(e.data["qty"] for e in found if e.activity == "production finished")

    assert made(handed) < 0.8 * made(alone)


def test_a_replay_keeps_the_cutover(tmp_path):
    enterprise = load()
    until = date(2026, 3, 31)
    first = simulate(enterprise, until, 1, runs=tmp_path, cutover={"purchasing": SINCE})
    again = simulate(enterprise, until, 1, cutover={"purchasing": SINCE}, runs=None)

    assert first.events == again.events


def test_a_supplier_delivers_only_what_it_sells():
    found = []
    sim = Simulation(load(), 1, found.append)
    lines = {"motor-micro": [500, 1.9], "seal-kit": [500, 0.6]}
    sim.kernel.later(
        datetime(2026, 3, 2, 7), lambda: sim.world.suppliers.receive_letter("HAND-1", "S01", "open", lines)
    )
    sim.run(date(2026, 3, 31))

    (received,) = [e for e in found if e.activity == "order received"]
    assert received.data["quantities"] == {"motor-micro": 500}


def test_the_company_stops_again_the_next_working_morning():
    friday_afternoon = datetime(2026, 9, 4, 16)

    assert integration.next_moment(datetime(2026, 9, 4, 8), 4) == datetime(2026, 9, 4, 12)
    assert integration.next_moment(friday_afternoon, 4) == datetime(2026, 9, 7, 8)
    assert integration.next_moment(datetime(2026, 9, 1), 4) == datetime(2026, 9, 1, 8)
