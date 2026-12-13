from opslab.session import Counts, order_on_line


def test_counters_that_start_again_are_added_up():
    counts = Counts()
    counts.read(5, 1)
    counts.read(9, 1)
    assert counts.take() == (9, 1)

    counts.read(3, 0)  # the simulation was restarted
    assert counts.take() == (3, 0)


def test_the_order_on_the_line_is_the_started_one_that_is_not_finished():
    def event(activity, case, actor="L2", documents=(), **data):
        return {"activity": activity, "case": case, "actor": actor, "documents": list(documents), "data": data}

    events = [
        event("work order released", "WO-1", "planning", ["MFG-1"]),
        event("production started", "WO-1", qty=100),
        event("production reported", "WO-1", qty=30, scrap=1),
    ]

    assert order_on_line(events, "L2") == ("MFG-1", 70)
    assert order_on_line([*events, event("production finished", "WO-1")], "L2") is None
