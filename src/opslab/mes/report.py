"""Record finished units against a work order in OpenMES, as one batch passed through every station."""

from collections.abc import Callable

from opslab.mes.client import Mes, MesError


def report(
    mes: Mes, order_no: str, good: int, bad: int, at: Callable[[float], None] | None = None, complete: bool = False
) -> None:
    """`at` is called with how far into the batch each step starts and ends (0 to 1), for a caller that sets OpenMES's
    clock: a step cannot start before the one before it is complete."""
    orders = mes.get(f"work-orders?search={order_no}")
    order = next((row for row in orders if row["order_no"] == order_no), None)
    if order is None:
        raise MesError(f"order {order_no} is not in OpenMES")
    wanted = float(order["planned_qty"]) - float(order["produced_qty"])
    quantity = min(good + bad, int(wanted))
    if quantity > 0:
        _make(mes, order, quantity, good, bad, at)
    if complete and order["status"] != "COMPLETED":
        if at:
            at(1)
        mes.post(f"work-orders/{order['id']}/complete", {})


def _make(mes: Mes, order: dict, quantity: int, good: int, bad: int, at: Callable[[float], None] | None) -> None:
    when = at or (lambda _: None)
    when(0)
    batch = mes.create(f"work-orders/{order['id']}/batches", {"target_qty": quantity})
    steps = mes.get(f"batches/{batch['id']}")["steps"]
    for number, step in enumerate(steps):
        when(number / len(steps))
        mes.post(f"batch-steps/{step['id']}/start", {})
        when((number + 1) / len(steps))
        mes.post(f"batch-steps/{step['id']}/complete", {"produced_qty": min(good, quantity)})
    if bad:
        reason = mes.get("scrap-reasons")[0]["id"]
        mes.post(f"work-orders/{order['id']}/scrap-entries", {"scrap_reason_id": reason, "quantity": bad})
