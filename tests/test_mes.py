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
