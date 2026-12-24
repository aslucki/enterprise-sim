"""A replacement for the daily production release, written as any outside system would be: ERPNext's REST API.

Every time it is called it sets open sales orders and a safety stock against what is finished and already planned, and
writes a draft work order per product that is short, for the planner to approve. With `--release` it releases the
orders itself. With `--sequence` it also dates the orders nothing has been made of, those with the earliest promises
first. It does not look at parts or at line capacity, so it is a starting point to improve on. Standard library only:

    uv run opslab cutover planning.release
    uv run opslab live --to "2026-09-30 17:00" --run "python3 examples/make-to-stock/planning.py"
"""

import argparse
import json
import math
import os
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from datetime import datetime, timedelta

SAFETY_DAYS = 5  # of the forecast, kept finished
FORECAST_WEEKS = 4
LOT = 100


def erp(method: str, path: str, body: dict | None = None, **query) -> dict:
    url = os.environ["ERP_URL"].rstrip("/") + urllib.parse.quote(path)
    if query:
        url += "?" + urllib.parse.urlencode({k: v if isinstance(v, str) else json.dumps(v) for k, v in query.items()})
    token = f"token {os.environ['ERP_API_KEY']}:{os.environ['ERP_API_SECRET']}"
    request = urllib.request.Request(
        url,
        json.dumps(body).encode() if body else None,
        {"Authorization": token, "Content-Type": "application/json"},
        method=method,
    )
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        # ERPNext says why in the body, not in the status line.
        raise SystemExit(f"{method} {path}: {error.code} {error.read().decode()[-600:]}") from error


def rows(doctype: str, fields: list[str], filters: list | None = None, order_by: str = "") -> list[dict]:
    query = {"fields": fields, "filters": filters or [], "limit_page_length": 0}
    if order_by:
        query["order_by"] = order_by
    return erp("GET", f"/api/resource/{doctype}", **query)["data"]


def document(doctype: str, name: str) -> dict:
    return erp("GET", f"/api/resource/{doctype}/{name}")["data"]


def warehouses() -> dict[str, str]:
    found = rows("Warehouse", ["name", "warehouse_name"], [["company", "=", os.environ["ERP_COMPANY"]]])
    return {w["warehouse_name"]: w["name"] for w in found}


def wanted() -> tuple[Counter, dict[str, str]]:
    """What customers wait for, by product, and the earliest day any of it is promised."""
    open_orders = rows(
        "Sales Order",
        ["name", "delivery_date"],
        [["docstatus", "=", 1], ["per_delivered", "<", 100], ["status", "not in", ["Closed", "Cancelled", "On Hold"]]],
    )
    units, first = Counter(), {}
    for order in open_orders:
        for item in document("Sales Order", order["name"])["items"]:
            product = item["item_code"]
            units[product] += item["qty"] - item["delivered_qty"]
            first[product] = min(first.get(product, order["delivery_date"]), order["delivery_date"])
    return units, first


def safety() -> Counter:
    latest = rows("Sales Forecast", ["name"], order_by="creation desc")
    if not latest:
        return Counter()
    items = document("Sales Forecast", latest[0]["name"])["items"]
    weeks = sorted({item["delivery_date"] for item in items})[:FORECAST_WEEKS]
    units = Counter()
    for item in items:
        if item["delivery_date"] in weeks:
            units[item["item_code"]] += item["demand_qty"]
    return Counter({p: round(q / (len(weeks) * 5) * SAFETY_DAYS) for p, q in units.items()})


def unfinished() -> list[dict]:
    """Work orders not yet finished, drafts included."""
    return rows(
        "Work Order",
        ["name", "production_item", "qty", "produced_qty", "process_loss_qty", "docstatus", "status",
         "material_transferred_for_manufacturing"],
        [["docstatus", "<", 2], ["status", "not in", ["Completed", "Closed", "Cancelled", "Stopped"]]],
    )  # fmt: skip


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--release", action="store_true", help="submit the orders instead of leaving drafts")
    parser.add_argument("--sequence", action="store_true", help="date the orders not yet started")
    args = parser.parse_args()
    now = datetime.fromisoformat(os.environ["OPSLAB_NOW"])
    stores = warehouses()
    finished = Counter()
    for row in rows("Bin", ["item_code", "actual_qty"], [["warehouse", "=", stores["Finished Goods"]]]):
        finished[row["item_code"]] += row["actual_qty"]
    planned = Counter()
    for order in unfinished():
        planned[order["production_item"]] += order["qty"] - order["produced_qty"] - order["process_loss_qty"]
    units, promised = wanted()
    kept = safety()

    for product in sorted(set(units) | set(kept)):
        short = units[product] + kept[product] - finished[product] - planned[product]
        if short <= 0:
            continue
        boms = rows("BOM", ["name"], [["item", "=", product], ["is_default", "=", 1], ["docstatus", "=", 1]])
        values = {
            "company": os.environ["ERP_COMPANY"],
            "production_item": product,
            "bom_no": boms[0]["name"],
            "qty": math.ceil(short / LOT) * LOT,
            "source_warehouse": stores["Stores"],
            "wip_warehouse": stores["Work In Progress"],
            "fg_warehouse": stores["Finished Goods"],
            "planned_start_date": f"{now:%Y-%m-%d %H:%M:%S}",
            "docstatus": int(args.release),
        }
        name = erp("POST", "/api/resource/Work Order", values)["data"]["name"]
        print(f"{name}: {values['qty']} x {product}{'' if args.release else ' (draft)'}")

    if args.sequence:
        waiting = [o for o in unfinished() if not o["material_transferred_for_manufacturing"] and not o["produced_qty"]]
        waiting.sort(key=lambda o: (promised.get(o["production_item"], "9999"), o["name"]))
        start = now - timedelta(minutes=len(waiting))
        for position, order in enumerate(waiting):
            moment = f"{start + timedelta(minutes=position):%Y-%m-%d %H:%M:%S}"
            erp("PUT", f"/api/resource/Work Order/{order['name']}", {"planned_start_date": moment})


if __name__ == "__main__":
    main()
