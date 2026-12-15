from datetime import date, datetime

from opslab.mail import Correspondence
from opslab.profile import load
from opslab.sim.scenario import load_scenario
from opslab.sim.world import World


def run(**policy):
    events = []
    chosen = load_scenario("baseline")
    chosen = chosen.model_copy(update={"policy": chosen.policy.model_copy(update=policy)})
    world = World(load(), 1, events.append, chosen)
    world.run(date(2026, 3, 31))
    return world, events


def test_an_order_nobody_enters_is_asked_about_by_the_customer_and_then_entered():
    _, events = run(order_overlooked=1.0, order_late=0.0, order_chase_days=2)
    chased = {e.case for e in events if e.activity == "customer chased"}
    entered = {e.case for e in events if e.activity == "sales order entered"}

    assert chased and entered <= chased


def test_an_order_is_unknown_to_the_company_until_it_is_entered():
    _, events = run(order_late=1.0, order_late_days=(2, 2), order_overlooked=0.0)
    sent = {e.case: e.time for e in events if e.activity == "sales order received"}
    entered = {e.case: e.time for e in events if e.activity == "sales order entered"}
    shipped = {e.case: e.time for e in events if e.activity == "goods shipped"}

    assert entered
    assert all((entered[c].date() - sent[c].date()).days >= 2 for c in entered)
    assert all(shipped[c] > entered[c] for c in shipped)


def test_customers_write_in_their_own_words_and_attach_the_order():
    writer = Correspondence(load())
    due = date(2026, 3, 20)
    data = {"customer": "C01", "product": "SAM", "qty": 700, "due": due, "price": 9.5}
    at = datetime(2026, 3, 9, 7, 30)

    order = writer.customer(data, "SO-00123", at)
    chaser = writer.customer(data | {"reminder": True}, "SO-00123", at)

    assert order["To"] == load().company.sales_email and "Hayashi" in order["From"]
    assert "00123" in order["Subject"] or "00123" in order.get_body().get_content()
    assert [part.get_content_type() for part in order.iter_attachments()] == ["application/pdf"]
    assert not list(chaser.iter_attachments())
    assert writer.customer(data, "SO-00123", at)["Message-ID"] == order["Message-ID"]


def test_a_confirmation_names_both_order_numbers_and_the_delivery_day():
    writer = Correspondence(load())
    data = {"customer": "C02", "case": "SO-00123", "written": datetime(2026, 3, 9, 7, 30)}

    message = writer.confirmation(data, "SAL-ORD-2026-00123", date(2026, 3, 20), datetime(2026, 3, 9, 9, 0))
    body = message.get_content()

    assert message["To"] == "purchasing@brenner-fluid-control.example"
    assert "SAL-ORD-2026-00123" in message["Subject"] and "20.03.2026" in body


def test_no_quotation_goes_out_before_the_enquiry_is_entered():
    _, events = run(order_overlooked=0.5, order_late=0.5, order_chase_days=2)
    entered = {e.case: e.time for e in events if e.activity == "enquiry entered"}
    quoted = {e.case: e.time for e in events if e.activity == "quotation sent"}
    asked = {e.case for e in events if e.activity == "enquiry received"}

    assert quoted and len(entered) <= len(asked)
    assert all(case in entered and entered[case] < quoted[case] for case in quoted)


def test_an_enquiry_and_its_quotation_are_written_in_the_customers_and_the_companys_words():
    writer = Correspondence(load())
    at = datetime(2026, 3, 9, 7, 30)
    data = {"customer": "C02", "product": "SAM", "qty": 700, "wanted_days": 14}

    enquiry = writer.customer(data, "QT-00007", at)
    chaser = writer.customer(data | {"reminder": True}, "QT-00007", at)
    answer = writer.quotation(data | {"price": 9.5, "lead_days": 12}, "SAL-QTN-2026-00007", at)

    assert "RFQ" in enquiry["Message-ID"] and not list(enquiry.iter_attachments())
    assert enquiry["Subject"] != chaser["Subject"] and "00007" in chaser["Message-ID"]
    assert answer["To"] == "purchasing@brenner-fluid-control.example" and "12 days" in answer.get_content()


def test_dispatch_advice_and_invoice_quote_the_customers_order_number_and_the_figures():
    writer = Correspondence(load())
    po = writer.po("C02", "SO-00123", datetime(2026, 3, 9, 7, 30))
    shipped = {"customer": "C02", "product": "SAM", "qty": 700, "due": date(2026, 3, 20), "days_late": 2}
    billed = {"customer": "C02", "amount": 7000.5, "due": date(2026, 4, 19)}

    note = writer.dispatch(shipped, po, "MAT-DN-2026-00001", datetime(2026, 3, 22, 10, 0))
    bill = writer.sales_invoice(billed, po, "ACC-SINV-2026-00001", datetime(2026, 3, 22, 11, 0))

    assert po == "0226-00123"
    assert po in note["Subject"] and "2 days late" in note.get_content() and "20.03.2026" in note.get_content()
    assert po in bill["Subject"] and "7.000,50" in bill.get_content() and "19.04.2026" in bill.get_content()
    assert note["To"] == bill["To"] == "purchasing@brenner-fluid-control.example"
