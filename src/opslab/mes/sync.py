"""Hand a line's layout, products and open work orders from ERPNext to OpenMES. Running it again changes nothing."""

from opslab.erp.client import Client
from opslab.mes.client import Mes, MesError
from opslab.profile import Enterprise, Line
from opslab.sim.calendar import FIRST_SHIFT

OPEN = ("In Process", "Not Started")


def load_line(mes: Mes, enterprise: Enterprise, line: Line) -> dict:
    """The line with its stations, and the products made on it."""
    existing = {row["code"]: row for row in mes.get("lines")}
    stored = existing.get(line.id) or mes.create("lines", {"code": line.id, "name": line.name})
    stations = {row["code"] for row in mes.get(f"lines/{stored['id']}/workstations")}
    for station in line.stations:
        if station.id not in stations:
            mes.create(f"lines/{stored['id']}/workstations", {"code": station.id, "name": station.name})
    load_shifts(mes, stored["id"], line)
    products = [p for p in enterprise.products if p.line == line.id]
    rows = [{"code": p.id, "name": p.name, "unit_of_measure": "pcs", "external_system": "erpnext"} for p in products]
    check(mes.erp_import("products", {"products": rows}))
    # Every product goes through all the stations, so they are its route. OpenMES freezes it into each work order.
    templates = [{"product_type_code": p.id, "template_name": f"{p.id} on {line.id}", "steps": route(line)}
                 for p in products]  # fmt: skip
    return check(mes.erp_import("process-templates", {"templates": templates}))


def load_shifts(mes: Mes, line_id: int, line: Line) -> None:
    """The monitor shows one shift at a time. Every day of the week, so that a weekend session shows up too."""
    known = {row["code"] for row in mes.get("shifts")}
    for number in range(line.shifts):
        code = f"{line.id}-{number + 1}"
        if code not in known:
            start = (FIRST_SHIFT.hour + number * 8) % 24
            mes.create("shifts", {"name": f"Shift {number + 1}", "code": code, "line_id": line_id,
                                  "start_time": f"{start:02}:00", "end_time": f"{(start + 8) % 24:02}:00",
                                  "days_of_week": [1, 2, 3, 4, 5, 6, 7]})  # fmt: skip


def route(line: Line) -> list[dict]:
    steps = []
    for number, station in enumerate(line.stations, 1):
        step = {"step_number": number * 10, "name": station.name, "workstation_code": station.id, "line_code": line.id}
        if station.process_seconds:
            step["run_time_per_unit_minutes"] = round(station.process_seconds / 60, 3)
        steps.append(step)
    return steps


def check(result: dict) -> dict:
    """An import answers 200 also when rows were refused."""
    errors = result["data"].get("errors")
    if errors:
        raise MesError("; ".join(sorted({f"row {e['row']}: {e['message']}" for e in errors})))
    return result


def open_orders(work_orders: list[dict], enterprise: Enterprise, line: Line) -> list[dict]:
    """ERPNext work orders still to be made on the line, as OpenMES imports them. Started ones come first."""
    products = {p.id for p in enterprise.products if p.line == line.id}
    rows = [w for w in work_orders if w["production_item"] in products and w["status"] in OPEN]
    rows.sort(key=lambda w: (OPEN.index(w["status"]), w["name"]))
    return [
        {
            "order_no": w["name"],
            "line_code": line.id,
            "product_type_code": w["production_item"],
            "planned_qty": w["qty"] - w["produced_qty"],
            "priority": max(1, 100 - position),
            "external_system": "erpnext",
            "external_ref": w["name"],
        }
        for position, w in enumerate(rows)
        if w["qty"] > w["produced_qty"]
    ]


def send_orders(erp: Client, mes: Mes, enterprise: Enterprise, line: Line) -> tuple[list[dict], dict]:
    fields = ("name", "production_item", "qty", "produced_qty", "status")
    orders = open_orders(erp.list("Work Order", {"status": ("in", OPEN)}, fields), enterprise, line)
    if not orders:
        return [], {}
    # An order already being worked on in the MES is left as it is there.
    return orders, check(mes.erp_import("work-orders", {"strategy": "skip_existing", "orders": orders}))
