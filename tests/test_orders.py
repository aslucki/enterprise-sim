"""Customer orders typed in wrong, and what comes of it."""

from collections import Counter
from datetime import date

import pytest

from opslab.profile import load
from opslab.sim.run import simulate
from opslab.sim.scenario import load_scenario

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
