"""The buyer enters what suppliers write, later or not at all."""

from datetime import date

from opslab.profile import load
from opslab.sim.run import simulate
from opslab.sim.scenario import load_scenario


def run(**policy):
    chosen = load_scenario("baseline")
    chosen = chosen.model_copy(update={"policy": chosen.policy.model_copy(update=policy)})
    return simulate(load(), date(2026, 11, 30), 1, chosen, runs=None).events


def of(events, activity: str) -> list:
    return [e for e in events if e.activity == activity]


def test_a_new_date_reaches_the_order_only_after_its_message_is_read():
    events = run()
    read = {(e.case, e.data["written"]): e.time for e in of(events, "mail read")}
    written = of(events, "supplier wrote")
    assert written and all(read[e.case, e.time] > e.time for e in written if (e.case, e.time) in read)
    entered = of(events, "delivery date entered")
    assert entered
    for event in entered:
        news = [e for e in written if e.case == event.case and e.data["kind"] != "confirmation"]
        assert any(e.data["expected"] == event.data["expected"] and e.time < event.time for e in news)


def test_what_is_overlooked_is_never_entered():
    events = run(mail_overlooked=1.0)
    assert of(events, "mail read") and not of(events, "delivery date entered")


def test_a_buyer_with_more_mail_than_time_falls_behind():
    def waiting(per_day: int) -> int:
        events = run(mail_per_day=per_day)
        return len(of(events, "supplier wrote")) - len(of(events, "mail read"))

    assert waiting(1) > waiting(20) + 50
