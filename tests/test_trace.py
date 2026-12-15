import pytest

from opslab import trace


def event(time, activity, case, actor="x", documents=(), **data):
    return {
        "time": time,
        "activity": activity,
        "case": case,
        "actor": actor,
        "data": data,
        "documents": list(documents),
    }


def log():
    return [
        event("2026-03-01T09:00:00", "purchase order sent", "PO-1", supplier="S1"),
        event("2026-03-04T10:00:00", "goods received", "PO-1", supplier="S1", arrived="2026-03-04T09:30:00"),
        event("2026-03-06T08:00:00", "work order released", "WO-1", product="P", qty=10, documents=["MFG-WO-1"]),
        event(
            "2026-03-06T09:00:00", "production started", "WO-1", "L2", product="P", qty=10, lots={"a": [["PO-1", 10]]}
        ),
        event("2026-03-06T15:00:00", "production finished", "WO-1", "L2", product="P", qty=10, scrap=1),
        event("2026-03-05T08:00:00", "sales order received", "SO-1", customer="C1", product="P", qty=9),
        event("2026-03-08T08:00:00", "goods shipped", "SO-1", customer="C1", product="P", qty=9, lots=[["WO-1", 9]]),
        event("2026-03-08T09:00:00", "sales invoice issued", "SO-1", amount=90.0),
        event("2026-03-20T09:00:00", "customer paid", "SO-1", amount=90.0),
        event("2026-03-07T09:00:00", "sales order received", "SO-2", customer="C1", product="P", qty=1),
        event("2026-03-07T11:00:00", "goods shipped", "SO-2", customer="C1", product="P", qty=1, lots=[["WO-2", 1]]),
    ]


def test_an_order_is_followed_back_to_the_work_order_and_the_purchase_that_supplied_it():
    steps = trace.chain(log(), "SO-1")

    assert [e["case"] for e in steps] == ["PO-1", "PO-1", "SO-1", "WO-1", "WO-1", "WO-1", "SO-1", "SO-1", "SO-1"]
    assert [e["time"] for e in steps] == sorted(e["time"] for e in steps)
    assert trace.order_problems(steps) == []


def test_an_order_not_in_the_log_is_refused():
    with pytest.raises(ValueError):
        trace.chain(log(), "SO-9")


def test_things_dated_in_the_wrong_order_are_found():
    events = log()
    events[1]["data"]["arrived"] = "2026-03-06T10:00:00"  # after production began
    events[6]["time"] = "2026-03-06T10:00:00"  # shipped before anything was made
    events[7]["time"] = "2026-03-06T09:00:00"  # invoiced before shipping
    problems = trace.order_problems(trace.chain(events, "SO-1"))

    assert len(problems) == 3
    assert any("before it arrived" in p for p in problems)
    assert any("before WO-1 made" in p for p in problems)
    assert any("invoice is dated before" in p for p in problems)
