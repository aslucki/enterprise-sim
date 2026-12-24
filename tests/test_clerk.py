from datetime import date, datetime

from opslab.mail import Correspondence
from opslab.profile import load
from opslab.sim.scenario import load_scenario
from opslab.sim.simulation import Simulation


def run(chase_days: int | None = None, **policy):
    """`chase_days` is the customers' patience; the rest are the company's rules."""
    events = []
    chosen = load_scenario("baseline")
    update = {"policy": chosen.policy.model_copy(update=policy)}
    if chase_days:
        update["sales"] = chosen.sales.model_copy(update={"order_chase_days": chase_days})
    sim = Simulation(load(), 1, events.append, chosen.model_copy(update=update))
    sim.run(date(2026, 3, 31))
    return sim, events


def test_an_order_nobody_enters_is_asked_about_by_the_customer_and_then_entered():
    _, events = run(order_overlooked=1.0, order_late=0.0, chase_days=2)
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
    data = {"customer": "C02", "case": "SO-00123", "po": "0226-00123"}

    message = writer.confirmation(data, "SAL-ORD-2026-00123", date(2026, 3, 20), datetime(2026, 3, 9, 9, 0))
    body = message.get_content()

    assert message["To"] == "purchasing@brenner-fluid-control.example"
    assert "SAL-ORD-2026-00123" in message["Subject"] and "20.03.2026" in body


def test_no_quotation_goes_out_before_the_enquiry_is_entered():
    _, events = run(order_overlooked=0.5, order_late=0.5, chase_days=2)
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


def test_a_complaint_is_unknown_to_quality_until_it_is_opened_and_only_then_investigated():
    _, events = run(order_late=1.0, order_late_days=(2, 2), order_overlooked=0.0)
    received = {e.case: e.time for e in events if e.activity == "complaint received"}
    opened = {e.case: e.time for e in events if e.activity == "complaint entered"}
    closed = {e.case: e.time for e in events if e.activity == "complaint closed"}

    assert received and opened
    assert all(opened[c] > received[c] for c in opened)
    assert all(c in opened and closed[c] > opened[c] for c in closed)


def test_a_complaint_nobody_opens_is_chased_by_the_customer():
    _, events = run(order_overlooked=1.0, order_late=0.0, chase_days=2)

    assert any(e.activity == "customer chased" and "defective" in e.data for e in events)


def test_a_complaint_mail_goes_to_quality_with_the_customers_order_number_and_a_closure_answers_it():
    writer = Correspondence(load())
    at = datetime(2026, 3, 9, 7, 30)
    data = {"customer": "C01", "sales_order": "SO-00123", "product": "SAM", "defective": 12, "po": "010326-00123"}

    mail = writer.customer(data, "CC-00004", at)
    chaser = writer.customer(data | {"reminder": True}, "CC-00004", at)
    opened = writer.complaint_opened(data, "ISS-2026-00004", at)
    closed = writer.complaint_closed(data, "ISS-2026-00004", "line process", at)

    assert mail["To"] == load().company.quality_email and "010326-00123" in mail.get_content()
    assert chaser["Subject"] != mail["Subject"] and not list(mail.iter_attachments())
    assert "ISS-2026-00004" in opened["Subject"] and "line process" in closed.get_content()


def test_every_customer_has_words_for_whatever_it_writes_about_an_order():
    writer, at = Correspondence(load()), datetime(2026, 3, 9, 9, 0)
    for customer in load().customers:
        data = {"customer": customer.id, "product": next(iter(customer.demand)), "qty": 100, "due": date(2026, 3, 20),
                "price": 1.0, "po": "0126-00001"}  # fmt: skip
        for extra in [{}, {"reminder": True}, {"dispute": "correction"}, {"dispute": "shortfall"}]:
            assert writer.customer(data | extra, "SO-00001", at)["Subject"]
