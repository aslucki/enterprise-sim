"""Follow one sales order through the company, from the quotation to the payment, and check the systems agree.

The chain is read from the run's event log: the order, the work orders whose output was shipped for it, the parts those
were made of, and back to the purchase orders. The documents named there are then looked up in ERPNext, and L2's work
orders in OpenMES.
"""

from collections import defaultdict
from datetime import datetime

from opslab.erp.client import Client
from opslab.mes.client import Mes
from opslab.mes.mirror import LINES
from opslab.profile import Enterprise

DOCTYPES = {
    "SAL-ORD": "Sales Order",
    "MFG-WO": "Work Order",
    "MAT-DN": "Delivery Note",
    "ACC-SINV": "Sales Invoice",
    "ACC-PAY": "Payment Entry",
    "PUR-ORD": "Purchase Order",
    "MAT-PRE": "Purchase Receipt",
    "MAT-STE": "Stock Entry",
    "MAT-QA": "Quality Inspection",
    "QA-NC": "Non Conformance",
    "SAL-QTN": "Quotation",
}
STAGES = {
    "enquiry received": "quote",
    "enquiry entered": "quote",
    "quotation sent": "quote",
    "sales order received": "order",
    "customer chased": "order",
    "order mail read": "order",
    "sales order entered": "order",
    "customer disputed": "order",
    "sales order corrected": "order",
    "sales order approved": "order",
    "confirmation received": "order",
    "sales order cancelled": "order",
    "goods returned": "ship",
    "work order released": "plan",
    "purchase order sent": "buy",
    "goods received": "parts",
    "production started": "make",
    "production reported": "make",
    "production finished": "make",
    "nonconformity opened": "quality",
    "nonconformity closed": "quality",
    "pick failed": "ship",
    "goods shipped": "ship",
    "sales invoice issued": "invoice",
    "customer paid": "payment",
    "complaint received": "quality",
    "complaint entered": "quality",
    "complaint closed": "quality",
}


def chain(events: list[dict], order: str) -> list[dict]:
    """The events behind a sales order, in time order. Stock from before the run (`OPENING`) has no history."""
    by_case = defaultdict(list)
    for event in events:
        by_case[event["case"]].append(event)
    mine = list(by_case[order])
    received = next((e for e in mine if e["activity"] == "sales order received"), None)
    if received is None:
        raise ValueError(f"no sales order {order} in the log")
    if quotation := received["data"].get("quotation"):
        mine += by_case[quotation]
    shipped = next((e for e in mine if e["activity"] == "goods shipped"), None)
    works = [lot for lot, _ in shipped["data"]["lots"] if lot.startswith("WO-")] if shipped else []
    purchases = set()
    for work in works:
        mine += by_case[work]
        for started in (e for e in by_case[work] if e["activity"] == "production started"):
            purchases |= {lot for lots in started["data"]["lots"].values() for lot, _ in lots}
        for found in (e for e in events if e["activity"] == "nonconformity opened" and e["data"]["reference"] == work):
            mine += by_case[found["case"]]
    for purchase in purchases:
        mine += [e for e in by_case[purchase] if e["activity"] in ("purchase order sent", "goods received")]
    mine += [e for e in events if e["activity"] == "complaint received" and e["data"].get("sales_order") == order]
    mine += [e for e in events if e["case"] in {c["case"] for c in mine if c["activity"] == "complaint received"}]
    unique = {id(e): e for e in mine if e["activity"] in STAGES}
    return sorted(unique.values(), key=lambda e: e["time"])


def pick(events: list[dict], enterprise: Enterprise) -> str:
    """The latest shipped order of an OEM customer, preferring one made on a line OpenMES follows."""
    oem = {c.id for c in enterprise.customers if c.segment == "oem"}
    made_on = {e["case"]: e["actor"] for e in events if e["activity"] == "production finished"}
    shipped = [e for e in events if e["activity"] == "goods shipped" and e["data"]["customer"] in oem]
    followed = [e for e in shipped if any(made_on.get(lot) in LINES for lot, _ in e["data"]["lots"])]
    if not (followed or shipped):
        raise ValueError("no order of an OEM customer has been shipped yet")
    return (followed or shipped)[-1]["case"]


def describe(event: dict) -> str:
    data = event["data"]
    match event["activity"]:
        case "sales order received" | "goods shipped":
            return f"{data['customer']} {data['product']} x{data['qty']}"
        case "work order released" | "production started" | "production finished" | "production reported":
            return f"{data['product']} x{data['qty']}" + (f", scrap {data['scrap']}" if "scrap" in data else "")
        case "purchase order sent" | "goods received":
            return f"{data['supplier']}" + (f", {data['days_late']} days late" if data.get("days_late") else "")
        case "sales invoice issued" | "customer paid":
            return f"{data['amount']:,.2f}"
        case _:
            return ""


def lines(events: list[dict]) -> list[str]:
    return [
        f"{e['time'][:16].replace('T', ' ')}  {STAGES[e['activity']]:8} {e['activity']:22} {e['case']:9} "
        f"{e['actor']:11} {describe(e)}  {' '.join(e.get('documents', []))}".rstrip()
        for e in events
    ]


def order_problems(events: list[dict]) -> list[str]:
    """What happened in the wrong order: parts used before they arrived, goods shipped before they were made, an
    invoice before the shipment, a payment before the invoice."""
    problems = []
    arrived = {e["case"]: e["data"].get("arrived", e["time"]) for e in events if e["activity"] == "goods received"}
    made = {}
    for e in events:
        if e["activity"] in ("production reported", "production finished"):
            made.setdefault(e["case"], e["time"])
        if e["activity"] == "production started":
            for lots in e["data"]["lots"].values():
                problems += [
                    f"{e['case']} used {lot} on {e['time'][:16]} before it arrived on {arrived[lot][:16]}"
                    for lot, _ in lots
                    if lot in arrived and arrived[lot] > e["time"]
                ]
    times = {e["activity"]: e["time"] for e in events if e["activity"] in ("goods shipped", "sales invoice issued")}
    for e in events:
        if e["activity"] == "goods shipped":
            problems += [
                f"shipped on {e['time'][:16]} before {lot} made anything ({made[lot][:16]})"
                for lot, _ in e["data"]["lots"]
                if lot in made and made[lot] > e["time"]
            ]
    paid = next((e for e in events if e["activity"] == "customer paid"), None)
    if (
        "sales invoice issued" in times
        and "goods shipped" in times
        and times["sales invoice issued"] < times["goods shipped"]
    ):
        problems.append("the invoice is dated before the shipment")
    if paid and "sales invoice issued" in times and paid["time"] < times["sales invoice issued"]:
        problems.append("the payment is dated before the invoice")
    return problems


def mes_notes(events: list[dict], mes: Mes) -> list[str]:
    """What OpenMES holds about the work orders made on a line it follows."""
    names = {e["case"]: e["documents"][0] for e in events if e["activity"] == "work order released"}
    notes = []
    for event in events:
        if event["activity"] != "production finished" or event["actor"] not in LINES:
            continue
        name = names[event["case"]]
        found = next((o for o in mes.get(f"work-orders?search={name}") if o["order_no"] == name), None)
        if found is None:
            notes.append(f"{name}: not in OpenMES, made before it took part")
            continue
        batches = mes.get(f"work-orders/{found['id']}/batches")
        span = [(b["started_at"], b["completed_at"]) for b in batches if b["completed_at"]]
        when = f", batch {_local(span[0][0])} to {_local(span[-1][1])}" if span else ""
        notes.append(f"{name}: {found['status']}, {float(found['produced_qty']):.0f} good units{when}")
    return notes


def _local(stamp: str) -> str:
    return datetime.fromisoformat(stamp.replace("Z", "+00:00")).astimezone().strftime("%Y-%m-%d %H:%M")


def verify(events: list[dict], erp: Client, mes: Mes | None) -> list[str]:
    """What does not agree: a document missing or not submitted in ERPNext, an L2 order not complete in OpenMES."""
    problems = []
    names = {e["case"]: e["documents"][0] for e in events if e["activity"] == "work order released"}
    for event in events:
        for name in event.get("documents", []):
            doctype = next((d for p, d in DOCTYPES.items() if name.startswith(p)), None)
            if doctype is None:
                continue
            row = erp.get(doctype, name)
            if row is None:
                problems.append(f"{doctype} {name} is not in ERPNext")
            elif row.get("docstatus") == 0 and doctype not in ("Quotation", "Non Conformance"):
                problems.append(f"{doctype} {name} was never submitted")
        if mes and event["activity"] == "production finished" and event["actor"] in LINES:
            problems += _mes_problems(names[event["case"]], event, mes)
    return problems


def _mes_problems(name: str, event: dict, mes: Mes) -> list[str]:
    found = next((o for o in mes.get(f"work-orders?search={name}") if o["order_no"] == name), None)
    if found is None:
        return []  # made before OpenMES took part
    good = event["data"]["qty"] - event["data"]["scrap"]
    if found["status"] != "DONE":
        return [f"{name} is {found['status']} in OpenMES"]
    if float(found["produced_qty"]) != good:
        return [f"{name}: {found['produced_qty']} units in OpenMES, {good} in the simulation"]
    return []
