"""Quotations, competitors and yearly price reviews."""

from datetime import date

from opslab.profile import load
from opslab.sim.run import simulate
from opslab.sim.scenario import load_scenario
from opslab.sim.world import market as sales

UNTIL = date(2026, 7, 31)


def run(scenario: str = "baseline", **policy):
    chosen = load_scenario(scenario)
    chosen = chosen.model_copy(update={"policy": chosen.policy.model_copy(update=policy)})
    return simulate(load(), UNTIL, 1, chosen, runs=None).events


def of(events, activity: str) -> dict:
    return {e.case: e.data for e in events if e.activity == activity}


def test_an_offer_is_less_likely_won_when_dearer_late_or_from_an_unreliable_supplier():
    assert sales.chances(1.0, 0, 1.0, 3) == {"price": 1, "lead time": 1, "delivery record": 1, "slow quotation": 1}
    for worse in [(1.05, 0, 1.0, 3), (1.0, 5, 1.0, 3), (1.0, 0, 0.7, 3), (1.0, 0, 1.0, 12)]:
        assert min(sales.chances(*worse).values()) < 1
    assert sales.outcome(sales.chances(1.0, 0, 1.0, 3), 0.3) == ""
    assert sales.outcome(sales.chances(1.1, 0, 1.0, 3), 0.3) == "price"


def test_every_quotation_is_won_or_lost_once_its_customer_has_answered():
    events = run()
    quoted = of(events, "quotation sent")
    won = {d["quotation"] for d in of(events, "sales order received").values() if "quotation" in d}
    lost = set(of(events, "quotation lost"))
    assert won and lost and not won & lost
    assert won | lost <= quoted.keys() <= of(events, "enquiry received").keys()
    # Only those sent in the last weeks may still be open.
    open_ones = [e.time.date() for e in events if e.activity == "quotation sent" and e.case not in won | lost]
    assert all((UNTIL - day).days <= 30 for day in open_ones)


def test_quoting_higher_meets_the_same_enquiries_and_wins_fewer():
    usual, dearer = run(), run(quote_price=1.08)
    assert of(usual, "enquiry received") == of(dearer, "enquiry received")
    assert len(of(dearer, "quotation lost")) > len(of(usual, "quotation lost"))


def test_an_order_is_invoiced_at_the_price_agreed_for_it():
    events = run(order_mistyped=0.0)  # a mistyped order is shipped and priced as typed
    prices = {case: d["price"] * d["qty"] for case, d in of(events, "sales order received").items()}
    shipped = of(events, "goods shipped")
    assert all(abs(d["value"] - prices[case]) < 1e-6 for case, d in shipped.items())


def test_refusing_a_price_reduction_keeps_the_price_and_costs_volume():
    asked = of(run(), "price review requested")
    held = of(run(price_concession=0.0), "price agreed")
    listed = {p.id: p.price for p in load().products}
    assert asked and held.keys() == asked.keys()
    assert all(d["price"] == listed[d["product"]] for d in held.values())
    assert any(d["volume_share"] < 1 for d in held.values())
