"""The company works from its systems, which others can write to, and a supplier knows only what it was sent."""

from collections import Counter
from dataclasses import replace
from datetime import date, datetime, timedelta

import pytest

from opslab.profile import load
from opslab.sim.records import Diverged, OrderLine, Procurement, Systems
from opslab.sim.scenario import load_scenario
from opslab.sim.simulation import Simulation

NOW = datetime(2026, 3, 2, 8)
RECORDS = Procurement({"a": 10.0}, {"a": 4.0}, [OrderLine("PO-1", "a", 500.0, date(2026, 3, 9))])
FROM = date(2026, 3, 2)


class Hand:
    """The systems as the company keeps them, apart from what someone does to them by hand from March on."""

    def __init__(self, sim: Simulation):
        self.sim = sim
        self.mail: list[dict] = []  # to suppliers, not yet read
        self.cancelled: set[str] = set()
        self.stock_error: dict[str, float] = {}  # what the records say beyond the goods, by product

    def procurement(self, now):
        return self.sim.books.procurement()

    def letters(self, now):
        found, self.mail = self.mail, []
        return found

    def finished_stock(self, now):
        return {p: max(0, q + self.stock_error.get(p, 0)) for p, q in self.sim.world.plant.finished.items()}

    def sales(self, now):
        return {
            o.id: [o.due.isoformat(), o.customer, o.po, o.product, o.qty, o.price]
            for o in self.sim.company.sales.book
            if not o.shipped
        }

    def work_orders(self, now):
        return [[w.id, w.product, w.qty, "2026-01-01 00:00:00"] for w in self.sim.company.planning.queue]

    def being_made(self, now):
        return dict(self.sim.world.plant.in_production)

    def open_quantities(self, now, order):
        if order in self.cancelled:
            return {}
        return {line.part: line.qty for line in self.sim.books.procurement().lines if line.order == order}


def company(by_hand=lambda hand: None, **policy):
    """Events of a run in which `by_hand` acts once, on the first morning of March."""
    events = []
    chosen = load_scenario("baseline")
    chosen = chosen.model_copy(update={"policy": chosen.policy.model_copy(update=policy)})
    sim = Simulation(load(), 1, events.append, chosen)
    hand = Hand(sim)
    sim.use(hand)
    sim.kernel.later(datetime(2026, 3, 2, 7), lambda: by_hand(hand))
    sim.run(date(2026, 6, 30))
    return events


def about(events, activity: str, case: str) -> list:
    return [e for e in events if e.activity == activity and e.case == case]


def an_order_on_its_way(hand: Hand) -> str:
    return next(d for d in hand.sim.world.suppliers.open.values() if d.supplier == "S01").order


def test_reading_records_nobody_else_wrote_to_changes_nothing():
    alone = []
    Simulation(load(), 1, alone.append, load_scenario("baseline")).run(date(2026, 6, 30))
    assert company() == alone


def test_an_order_typed_in_arrives_only_if_it_is_sent():
    lines = {"motor-micro": [5000, 1.9]}
    sent = company(
        lambda hand: hand.mail.append({"order": "HAND-1", "supplier": "S01", "state": "open", "lines": lines})
    )
    received = next(e for e in sent if e.activity == "order received")
    assert received.data["order"] == "HAND-1"
    assert about(sent, "goods received", received.case)
    assert not [e for e in company() if e.activity == "order received"]


def test_a_cancelled_order_stops_when_the_supplier_is_told_and_is_turned_away_when_not():
    chosen = {}

    def cancel(tell: bool):
        def act(hand: Hand):
            order = chosen["order"] = an_order_on_its_way(hand)
            hand.cancelled.add(order)
            if tell:
                hand.mail.append({"order": order, "supplier": "S01", "state": "cancelled", "lines": {}})

        return act

    told = company(cancel(tell=True))
    assert about(told, "order cancelled", chosen["order"])
    assert not about(told, "delivery refused", chosen["order"])
    untold = company(cancel(tell=False))
    assert about(untold, "delivery refused", chosen["order"])
    assert not about(untold, "goods received", chosen["order"])


def test_a_changed_order_is_delivered_as_changed():
    chosen = {}

    def halve(hand: Hand):
        delivery = hand.sim.world.suppliers.open[an_order_on_its_way(hand)]
        chosen["order"] = delivery.order
        chosen["quantities"] = Counter({p: round(q / 2) for p, q in delivery.quantities.items()})
        lines = {p: [q, 1.0] for p, q in chosen["quantities"].items()}
        hand.mail.append({"order": delivery.order, "supplier": "S01", "state": "open", "lines": lines})

    events = company(halve)
    received = Counter()
    for event in events:
        if event.activity == "goods received" and event.data.get("order", event.case) == chosen["order"]:
            received.update(event.data.get("delivered", chosen["quantities"]))
    assert received == chosen["quantities"]


def test_an_overdue_order_is_chased_and_the_supplier_answers():
    events = company(mail_overlooked=1.0)  # so that dates on orders go stale
    chased = [e for e in events if e.activity == "order chased"]
    assert chased
    first = chased[0]
    assert any(
        e.data["kind"] == "new date" and e.time > first.time for e in about(events, "supplier wrote", first.case)
    )


def test_a_date_changed_in_the_system_changes_what_the_company_does():
    def orders_to_second_suppliers(move_dates_by: int) -> int:
        events = []
        sim = Simulation(load(), 1, events.append, load_scenario("baseline"))
        hand = Hand(sim)
        sim.use(hand)

        def moved(now):
            own = sim.books.procurement()
            if now.date() < FROM:
                return own
            later = [replace(x, expected=x.expected + timedelta(days=move_dates_by)) for x in own.lines]
            return replace(own, lines=later)

        hand.procurement = moved
        sim.run(date(2026, 5, 15))
        return sum(e.activity == "purchase order sent" and "price_factor" in e.data for e in events)

    assert orders_to_second_suppliers(90) > orders_to_second_suppliers(0)


def test_a_line_does_not_start_on_parts_taken_while_it_was_being_serviced():
    sim = Simulation(load(), 1, lambda event: None, load_scenario("baseline"))
    plant = sim.world.plant

    def service(line):
        """Meanwhile another line takes everything."""
        yield sim.kernel.env.timeout(30)
        plant.part_stock.update(dict.fromkeys(plant.part_stock, 0.0))

    plant.service = service
    sim.run(date(2026, 2, 27))
    assert min(plant.part_stock.values()) >= 0


class Source:
    def __init__(self, records: Procurement):
        self.records = records

    def procurement(self) -> Procurement:
        return self.records


def test_a_replay_gets_back_what_was_read_and_reads_only_what_is_new(tmp_path):
    path = tmp_path / "readings.jsonl"
    assert Systems(Source(RECORDS), path).procurement(NOW) == RECORDS

    changed = replace(RECORDS, stock={"a": 0.0})
    again = Systems(Source(changed), path, resume=True)
    assert again.procurement(NOW) == RECORDS
    assert again.procurement(NOW + timedelta(days=1)) == changed


@pytest.mark.parametrize(("moment", "replaying"), [(NOW + timedelta(hours=1), True), (NOW, False)])
def test_a_replay_that_reads_at_another_time_is_refused(tmp_path, moment, replaying):
    path = tmp_path / "readings.jsonl"
    Systems(Source(RECORDS), path).procurement(NOW - timedelta(days=1))
    with pytest.raises(Diverged):
        Systems(Source(RECORDS), path, resume=True, replaying=lambda: replaying).procurement(moment)


def test_a_replay_with_a_reading_missing_is_refused(tmp_path):
    with pytest.raises(Diverged):
        Systems(Source(RECORDS), tmp_path / "none.jsonl", resume=True, replaying=lambda: True).procurement(NOW)


def shipped_after_march(events):
    return [e for e in events if e.activity == "goods shipped" and e.time >= datetime(2026, 3, 3)]


def test_records_that_promise_goods_the_shelves_lack_make_a_pick_fail_and_nothing_leaves_short():
    def overstate(hand: Hand):
        hand.stock_error = {p: 10_000_000 for p in hand.sim.world.plant.finished}

    events = company(overstate)
    failed = [e for e in events if e.activity == "pick failed"]

    assert failed
    # An order is only shipped from goods that are there, whatever the records say.
    assert all(e.data["found"] < e.data["qty"] <= e.data["recorded"] for e in failed)
    assert len(shipped_after_march(events)) <= len(shipped_after_march(company()))


def test_goods_the_records_do_not_show_stay_in_the_warehouse():
    def forget(hand: Hand):
        hand.stock_error = {p: -10_000_000 for p in hand.sim.world.plant.finished}

    assert not shipped_after_march(company(forget))
    assert shipped_after_march(company())


def test_the_warehouse_ships_what_the_order_book_says_not_what_the_customer_asked_for():
    """Somebody halves the quantity on every order in the books."""

    def mistype(hand: Hand):
        book = hand.sales
        hand.sales = lambda now: {name: [*line[:4], round(line[4] / 2), line[5]] for name, line in book(now).items()}

    ordered = {e.case: e.data["qty"] for e in company() if e.activity == "sales order received"}
    events = company(mistype)
    # What is then missing is entered again, so only each order's first entry is looked at.
    shipped = [e for e in shipped_after_march(events) if e.case in ordered and "entry" not in e.data]

    assert shipped
    assert all(e.data["qty"] == round(ordered[e.case] / 2) for e in shipped if e.data["due"] > date(2026, 3, 9))
