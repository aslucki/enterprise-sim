"""What suppliers write: every piece of news reaches the company as a message, with its papers."""

import io
from collections import Counter
from datetime import date, datetime

import pytest
from pypdf import PdfReader

from opslab.mail import Correspondence
from opslab.profile import load
from opslab.sim.run import simulate
from opslab.sim.scenario import load_scenario

AT = datetime(2026, 1, 5, 11, 30)


@pytest.fixture(scope="module")
def events():
    chosen = load_scenario("baseline")
    chosen = chosen.model_copy(update={"policy": chosen.policy.model_copy(update={"expedite": True})})
    return simulate(load(), date(2026, 11, 30), 1, chosen, runs=None).events


def papers(message) -> dict[str, str]:
    """The text of each attached PDF, by file name."""
    return {
        part.get_filename(): "\n".join(p.extract_text() for p in PdfReader(io.BytesIO(part.get_content())).pages)
        for part in message.iter_attachments()
    }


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
        message = writer.supplier(event.data, "PUR-ORD-2026-00007", event.time)
        kinds[event.data["kind"]] += 1
        body = message.get_body(("plain",)).get_content()
        assert "PUR-ORD-2026-00007" in message["Subject"] + body or "delivery" in message["Subject"]
        assert message["To"] == "purchasing@herschel-drive.example"
        assert "{" not in message["Subject"] + body
    assert set(kinds) == {"confirmation", "new date", "part delivery"}


@pytest.mark.parametrize("supplier", [f"S{n:02}" for n in range(1, 11)])
def test_every_supplier_has_words_for_every_kind_of_message(supplier):
    writer = Correspondence(load())
    facts = {"order": "O", "date": "D", "was": "W", "lines": "L", "delivered": "V", "outstanding": "U"}
    for kind in ["confirmation", "new date", "same date", "part delivery", "cancellation", "invoice"]:
        variants = writer.voices[supplier][kind]
        texts = [(v["subject"] + v["body"]).format(**facts) for v in variants]
        assert all("O" in text or kind == "new date" for text in texts)
        if kind in ("new date", "same date", "part delivery"):
            assert all("D" in v["body"].format(**facts) for v in variants)


def test_a_confirmation_carries_the_date_and_prices_on_paper():
    data = {
        "supplier": "S01",
        "kind": "confirmation",
        "quantities": {"motor-drive": 7500},
        "expected": date(2026, 3, 9),
    }
    message = Correspondence(load()).supplier(data, "PUR-ORD-2026-00007", AT)
    assert message["From"] == "Lingang Micromotor <sales@lingang-micromotor.example>"
    assert message["Date"] == "Mon, 05 Jan 2026 11:30:00 +0100"
    (text,) = papers(message).values()
    assert all(found in text for found in ["PUR-ORD-2026-00007", "2026-03-09", "DC drive motor", "7,500", "105,000.00"])


def test_the_invoice_adds_up_to_what_is_paid_and_leaves_out_what_was_refused():
    data = {"delivered": {"gears-plastic": 10000}, "rejected": {"gears-plastic": 500}, "arrived": "2026-01-05T08:00:00",
            "amount": 5258.25, "due": date(2026, 3, 6)}  # fmt: skip
    message = Correspondence(load()).invoice("S03", "PUR-ORD-2026-00007", AT, data)
    assert message["To"] == "accounts@herschel-drive.example"
    invoice, note = papers(message).values()
    assert "5 258,25" in invoice and "9 500" in invoice and "credited" in invoice
    assert "10 000" in note and "5 258" not in note
    assert "Accounts" in invoice and "Accounts" in note


def test_the_same_event_gives_the_same_message():
    data = {"supplier": "S05", "kind": "new date", "expected": date(2026, 3, 9), "was": date(2026, 2, 2)}
    first, second = (Correspondence(load()).supplier(data, "PUR-ORD-2026-00007", AT) for _ in range(2))
    assert first.get_body(("plain",)).get_content() == second.get_body(("plain",)).get_content()
