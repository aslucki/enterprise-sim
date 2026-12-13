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
