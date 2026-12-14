"""What suppliers write: every piece of news reaches the company as a message before it is acted on."""

from collections import Counter
from datetime import date, datetime

import pytest

from opslab.mail import Correspondence
from opslab.profile import load
from opslab.sim.run import simulate
from opslab.sim.scenario import load_scenario


@pytest.fixture(scope="module")
def events():
    chosen = load_scenario("baseline")
    chosen = chosen.model_copy(update={"policy": chosen.policy.model_copy(update={"expedite": True})})
    return simulate(load(), date(2026, 11, 30), 1, chosen, runs=None).events


def test_suppliers_confirm_orders_and_announce_delays_and_part_deliveries(events):
    written = {(e.case, e.data["kind"]) for e in events if e.activity == "supplier wrote"}
    ordered = [e for e in events if e.activity == "purchase order sent" and e.time.date() < date(2026, 11, 30)]
    assert ordered and all((e.case, "confirmation") in written for e in ordered)
    assert all((e.case, "new date") in written for e in events if e.activity == "delivery expedited")
    short = [e for e in events if e.activity == "goods received" and e.data.get("more")]
    assert short and all((e.case, "part delivery") in written for e in short)


def test_every_message_can_be_composed_and_quotes_our_order_number(events):
    writer = Correspondence(load())
    kinds = Counter()
    for event in events:
        if event.activity != "supplier wrote":
            continue
        message = writer.supplier(event.data, "PUR-ORD-7", event.time)
        kinds[event.data["kind"]] += 1
        assert "PUR-ORD-7" in message["Subject"] and "PUR-ORD-7" in message.get_content()
        assert message["To"] == "purchasing@herschel-drive.example"
    assert set(kinds) == {"confirmation", "new date", "part delivery"}


def test_a_message_says_what_and_when():
    data = {
        "supplier": "S01",
        "kind": "confirmation",
        "quantities": {"motor-drive": 7500},
        "expected": date(2026, 3, 9),
    }
    message = Correspondence(load()).supplier(data, "PUR-ORD-7", datetime(2026, 1, 5, 11, 30))
    assert message["From"] == "Lingang Micromotor <sales@lingang-micromotor.example>"
    assert message["Date"] == "Mon, 05 Jan 2026 11:30:00 +0100"
    assert "DC drive motor: 7,500 pcs" in message.get_content()
    assert "Planned delivery: 9 March 2026." in message.get_content()
