import re

from opslab.factory import FACTORY
from opslab.mes import live
from opslab.mes.sync import open_orders
from opslab.profile import load


def test_only_the_lines_unfinished_orders_go_to_the_mes_started_ones_first():
    enterprise = load()
    line = next(line for line in enterprise.lines if line.id == "L2")

    def order(name, item, status, produced=0.0):
        return {"name": name, "production_item": item, "status": status, "qty": 100.0, "produced_qty": produced}

    rows = [
        order("WO-1", "SAM", "Not Started"),
        order("WO-2", "HD-GM", "In Process", produced=40),
        order("WO-3", "HD-LA", "In Process"),
        order("WO-4", "SAM", "Completed", produced=100),
    ]
    sent = open_orders(rows, enterprise, line)

    assert [(o["order_no"], o["planned_qty"]) for o in sent] == [("WO-2", 60), ("WO-1", 100)]
    assert sent[0]["priority"] > sent[1]["priority"]


def test_every_station_reports_its_state_and_count_from_variables_the_program_has():
    line = next(line for line in load().lines if line.id == "L2")
    tags = live.tags(line)
    program = (FACTORY / "l2" / "plc" / "program.st").read_text()

    assert len(tags) == 2 * len(line.stations) + 1
    for tag in tags:
        _, *path = tag["address"].split(".")
        assert all(re.search(rf"\b{name}\b", program) for name in path), tag["address"]
    assert live.reading("Main.State3", 4) == {"node_id": "Main.State3", "value": "STOPPED"}


class FakeMes:
    """Remembers what it was told, answers like OpenMES with one order and a route of two steps."""

    def __init__(self):
        self.calls = []

    def get(self, path):
        self.calls.append(("get", path))
        if path.startswith("work-orders"):
            return [{"id": 7, "order_no": "WO-1", "planned_qty": "100", "produced_qty": "0", "status": "PENDING"}]
        if path.startswith("batches"):
            return {"steps": [{"id": 1}, {"id": 2}]}
        return [{"id": 3}]

    def create(self, path, values):
        self.calls.append(("create", path, values))
        return {"id": 5}

    def post(self, path, values):
        self.calls.append(("post", path, values))
        return {}


def test_a_report_runs_the_steps_in_turn_between_two_moments_and_completes_the_order_at_the_end():
    from opslab.mes.report import report

    mes, moments = FakeMes(), []
    report(mes, "WO-1", 90, 10, at=moments.append, complete=True)

    posts = [call[1] for call in mes.calls if call[0] == "post"]
    assert posts == [
        "batch-steps/1/start",
        "batch-steps/1/complete",
        "batch-steps/2/start",
        "batch-steps/2/complete",
        "work-orders/7/scrap-entries",
        "work-orders/7/complete",
    ]
    assert moments == [0, 0, 0.5, 0.5, 1, 1]


def test_only_a_mirrored_lines_production_is_repeated():
    from datetime import datetime

    from opslab.mes.mirror import Mirror
    from opslab.sim.kernel import Event

    mirror = Mirror(load())
    mirror.mes = FakeMes()  # already started
    other = Event(datetime(2026, 9, 1, 8), "production started", "W-1", "L1", {"product": "x", "qty": 1})
    mirror(other, "WO-1")
    unrelated = Event(datetime(2026, 9, 1, 8), "goods received", "P-1", "L2", {})
    mirror(unrelated, "WO-1")

    assert mirror.mes.calls == []


def test_a_mes_that_cannot_follow_is_left_behind_without_stopping_the_books():
    from datetime import datetime

    import pytest

    from opslab.mes.client import MesError
    from opslab.mes.mirror import Mirror
    from opslab.sim.kernel import Event

    mirror = Mirror(load())
    mirror.mes = FakeMes()
    mirror.mes.erp_import = lambda *args: (_ for _ in ()).throw(MesError("down"))
    event = Event(datetime(2026, 9, 1, 8), "production started", "WO-1", "L2", {"product": "SAM", "qty": 1})
    with pytest.warns(UserWarning, match="stopped following"):
        mirror(event, "MFG-WO-1")
    mirror(event, "MFG-WO-1")  # silent now

    assert mirror.failed
