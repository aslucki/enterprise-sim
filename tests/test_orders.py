"""Customer orders typed in wrong, and what comes of it."""

from collections import Counter
from datetime import date, datetime, timedelta

import pytest

from opslab.profile import load
from opslab.sim.interface import po_number
from opslab.sim.run import simulate
from opslab.sim.scenario import load_scenario
from opslab.sim.simulation import Simulation

UNTIL = date(2026, 6, 30)


def run(mistyped: float, noticed: float = 0.7):
    chosen = load_scenario("baseline")
    chosen = chosen.model_copy(
        update={
            "policy": chosen.policy.model_copy(update={"order_mistyped": mistyped}),
            "sales": chosen.sales.model_copy(update={"order_error_noticed": noticed}),
        }
    )
    return simulate(load(), UNTIL, 1, chosen, runs=None, log=lambda _: None).events


@pytest.fixture(scope="module")
def all_wrong():
    return run(1.0)


def totals(events):
    """By order: what was asked, what went out, what the customer kept and what came back."""
    asked, sent, kept, back = {}, Counter(), Counter(), Counter()
    for e in events:
        if e.activity == "sales order received":
            asked[e.case] = e.data["qty"]
        elif e.activity == "goods shipped":
            sent[e.case] += e.data["qty"]
            kept[e.case] += e.data.get("accepted", e.data["qty"])
        elif e.activity == "goods returned":
            back[e.case] += e.data["qty"]
    return asked, sent, kept, back


def test_a_clerk_who_makes_no_mistakes_gets_no_complaint_about_one():
    events = run(0.0)
    assert not [e for e in events if e.activity in ("customer disputed", "goods returned", "sales order corrected")]


def test_a_customer_never_keeps_more_than_it_ordered_and_the_rest_comes_back(all_wrong):
    asked, sent, kept, back = totals(all_wrong)
    last = max(e.time.date() for e in all_wrong)

    assert back
    assert all(kept[order] <= asked[order] for order in sent)
    on_the_road = {e.case for e in all_wrong if e.activity == "goods shipped" and (last - e.time.date()).days < 5}
    assert all(sent[order] - kept[order] == back[order] for order in sent if order not in on_the_road)


def test_what_is_missing_is_entered_again_and_arrives(all_wrong):
    asked, _, kept, _ = totals(all_wrong)
    short = {e.case for e in all_wrong if e.activity == "goods shipped" and not e.data.get("complete", True)}
    made_up = [order for order in short if kept[order] == asked[order]]

    assert len(made_up) > len(short) / 2


def test_an_unnoticed_mistake_shows_only_on_delivery():
    events = run(1.0, noticed=0.0)
    disputes = [e for e in events if e.activity == "customer disputed"]

    assert disputes and all(e.data["dispute"] == "shortfall" for e in disputes)


def test_a_customer_pays_no_dearer_than_it_ordered(all_wrong):
    invoiced = {
        (e.case, e.data.get("entry")): e.data["amount"] for e in all_wrong if e.activity == "sales invoice issued"
    }
    paid = [e for e in all_wrong if e.activity == "customer paid"]

    assert any("short" in e.data for e in paid)
    for e in paid:
        assert e.data["amount"] + e.data.get("short", 0) == pytest.approx(invoiced[e.case, e.data.get("entry")])


SINCE = datetime(2026, 3, 2)


class Outside:
    """The company's systems, with a solution from outside entering customers' orders into them."""

    def __init__(self, sim: Simulation, confirms: bool, drafts: bool, mistake: int):
        self.sim, self.confirms, self.drafts, self.mistake = sim, confirms, drafts, mistake
        self.orders: dict[str, list] = {}  # name: [docstatus, customer, po, product, qty, date, price]
        self.ids: dict[str, str] = {}  # the company's number for each order it has taken in, as the booking keeps them

    def _enter(self, now):
        """Whatever has arrived and is not in the company's books goes into ERPNext."""
        known = self.sim.company.sales.entries
        for order in self.sim.world.customers.orders:
            name = f"ERP-{order.id}"
            if order.sent >= SINCE and order.id not in known and name not in self.orders:
                po = po_number(order.customer, order.id, order.sent)
                day = max(order.due, now.date()).isoformat()
                line = [order.customer, po, order.product, order.qty + self.mistake, day, order.price]
                self.orders[name] = [0 if self.drafts else 1, *line]

    def sales_documents(self, now):
        self._enter(now)
        return [[self.ids.get(name, name), *line] for name, line in self.orders.items()]

    def confirmations(self, now):
        if not self.confirms:
            return []
        found = []
        for name, (docstatus, customer, po, product, qty, day, price) in self.orders.items():
            if docstatus:
                entry = self.ids.get(name, name)
                found.append({"customer": customer, "po": po, "orders": [[entry, product, qty, day, price]]})
        return found

    def sales(self, now):
        return {
            e.id: [e.due.isoformat(), e.customer, e.po, e.product, e.qty, e.price]
            for e in self.sim.company.sales.book
            if not e.shipped
        }

    def procurement(self, now):
        return self.sim.books.procurement()

    def letters(self, now):
        return []

    def finished_stock(self, now):
        return dict(self.sim.world.plant.finished)

    def being_made(self, now):
        return dict(self.sim.world.plant.in_production)

    def work_orders(self, now):
        return [[w.id, w.product, w.qty, "2026-01-01 00:00:00"] for w in self.sim.company.planning.queue]

    def open_quantities(self, now, order):
        return {line.part: line.qty for line in self.sim.books.procurement().lines if line.order == order}


def handed_over(confirms=True, drafts=False, mistake=0):
    events = []
    sim = Simulation(load(), 1, events.append, load_scenario("baseline"), cutover={"sales.orders": SINCE})
    outside = Outside(sim, confirms, drafts, mistake)
    sim.use(outside)

    def note(event):
        events.append(event)
        if event.activity == "sales order entered" and "order" in event.data:
            outside.ids[event.data["order"]] = event.data.get("entry", event.case)
        if event.activity == "sales order approved":
            line = outside.orders[event.data["order"]]
            line[0] = 1
            if "qty" in event.data:
                line[4] = event.data["qty"]

    sim.kernel.log = note
    sim.run(date(2026, 4, 30))
    return events


def after(events, activity: str, days: int = 0) -> list:
    """Events about orders that customers sent after the handover."""
    sent = {e.case for e in events if e.activity == "sales order received" and e.time >= SINCE + timedelta(days=days)}
    return [e for e in events if e.activity == activity and e.case in sent]


def test_after_the_cutover_nobody_enters_orders_unless_the_solution_does():
    events = []
    cutover = {"sales.orders": SINCE}
    sim = Simulation(load(), 1, events.append, load_scenario("baseline"), cutover=cutover)
    sim.run(date(2026, 4, 30))

    assert not after(events, "sales order entered")
    assert after(events, "customer chased")
    assert [e for e in events if e.activity == "enquiry entered" and e.time > SINCE]


def test_an_order_entered_and_confirmed_from_outside_is_shipped_and_not_chased():
    events = handed_over()

    assert after(events, "sales order entered") and after(events, "goods shipped")
    assert after(events, "confirmation received")
    # An order entered after a holiday may be chased in the hours before its confirmation is read.
    entered = {e.case: e.time for e in after(events, "sales order entered")}
    assert not [e for e in after(events, "customer chased") if not (e.case in entered and entered[e.case] < e.time)]
    assert not after(events, "customer disputed")


def test_an_order_entered_and_not_confirmed_is_chased_all_the_same():
    events = handed_over(confirms=False)

    assert after(events, "goods shipped")
    assert after(events, "customer chased")


def test_the_clerk_catches_most_mistakes_in_drafts():
    events = handed_over(drafts=True, mistake=7)
    approved = [e for e in events if e.activity == "sales order approved"]

    assert approved
    assert 0.6 < sum("qty" in e.data for e in approved) / len(approved) < 0.95
    assert after(events, "customer disputed")  # what got through
