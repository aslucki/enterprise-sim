"""Record finished units against a work order in OpenMES, as one batch passed through every station."""

from opslab.mes.client import Mes, MesError


def report(mes: Mes, order_no: str, good: int, bad: int) -> None:
    orders = mes.get("work-orders?per_page=100")
    order = next((row for row in orders if row["order_no"] == order_no), None)
    if order is None:
        raise MesError(f"order {order_no} is not in OpenMES")
    wanted = float(order["planned_qty"]) - float(order["produced_qty"])
    quantity = min(good + bad, int(wanted))
    if quantity <= 0:
        return
    batch = mes.create(f"work-orders/{order['id']}/batches", {"target_qty": quantity})
    for step in mes.get(f"batches/{batch['id']}")["steps"]:
        mes.post(f"batch-steps/{step['id']}/start", {})
        mes.post(f"batch-steps/{step['id']}/complete", {"produced_qty": min(good, quantity)})
    if bad:
        reason = mes.get("scrap-reasons")[0]["id"]
        mes.post(f"work-orders/{order['id']}/scrap-entries", {"scrap_reason_id": reason, "quantity": bad})
