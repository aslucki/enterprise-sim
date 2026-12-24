"""A replacement for the weekly purchasing run, written as any outside system would be: ERPNext's REST API and mail.

Every time it is called it reviews all parts against the latest sales forecast, places what is short with the usual
supplier, and mails the order. It does not read the suppliers' answers, chase late orders or use second suppliers, so
it is a starting point to improve on, not a match for the buyer. Standard library only:

    uv run opslab live --to "2026-10-30 17:00" --run "python3 examples/reorder-point/purchasing.py"
"""

import json
import math
import os
import smtplib
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from datetime import date, datetime, timedelta
from email.message import EmailMessage

SAFETY_DAYS = 10
REVIEW_DAYS = 5
LOT = 500
FORECAST_WEEKS = 8
STORES = "Stores"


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


def daily_use() -> Counter:
    """Parts used per working day, from the latest sales forecast through the bills of materials."""
    latest = rows("Sales Forecast", ["name"], order_by="creation desc")
    if not latest:
        return Counter()
    forecast = document("Sales Forecast", latest[0]["name"])["items"]
    weeks = sorted({row["delivery_date"] for row in forecast})[:FORECAST_WEEKS]
    wanted = Counter()
    for row in forecast:
        if row["delivery_date"] in weeks:
            wanted[row["item_code"]] += row["demand_qty"]
    use = Counter()
    for bom in rows("BOM", ["name", "item"], [["is_default", "=", 1], ["docstatus", "=", 1]]):
        for part in document("BOM", bom["name"])["items"]:
            use[part["item_code"]] += part["qty"] * wanted[bom["item"]] / (len(weeks) * 5)
    return use


def position() -> Counter:
    """Stock, less what open work orders need, plus what purchase orders still owe."""
    held = Counter()
    for row in rows("Bin", ["item_code", "warehouse", "actual_qty", "reserved_qty_for_production"]):
        if row["warehouse"].startswith(STORES):
            held[row["item_code"]] += row["actual_qty"] - row["reserved_qty_for_production"]
    fields = ["items.item_code", "items.qty", "items.received_qty"]
    query = {
        "doctype": "Purchase Order",
        "fields": fields,
        "filters": {"docstatus": 1, "status": ["not in", ["Closed", "Completed"]]},
        "limit_page_length": 0,
    }
    for row in erp("GET", "/api/method/frappe.client.get_list", **query)["message"]:
        held[row["item_code"]] += max(0, row["qty"] - row["received_qty"])
    return held


def needed() -> dict[str, list[dict]]:
    """What to order now, by supplier, as purchase order rows."""
    today = date.fromisoformat(os.environ["OPSLAB_NOW"][:10])
    use, held, orders = daily_use(), position(), {}
    for name in [row["name"] for row in rows("Item", ["name"], [["item_group", "=", "Purchased parts"]])]:
        item = document("Item", name)
        lead = item["lead_time_days"]
        short = use[name] * (lead * 5 / 7 + REVIEW_DAYS + SAFETY_DAYS) - held[name]
        if not use[name] or short <= 0:
            continue
        price = rows("Item Price", ["price_list_rate"], [["item_code", "=", name], ["buying", "=", 1]])[0]
        supplier = item["item_defaults"][0]["default_supplier"]
        orders.setdefault(supplier, []).append(
            {
                "item_code": name,
                "qty": math.ceil(short / LOT) * LOT,
                "rate": price["price_list_rate"],
                "schedule_date": (today + timedelta(days=lead)).isoformat(),
            }
        )
    return orders


def place(supplier: str, items: list[dict]) -> str:
    party = document("Supplier", supplier)
    template = rows("Purchase Taxes and Charges Template", ["name"], [["tax_category", "=", party["tax_category"]]])[0][
        "name"
    ]
    fields = ("charge_type", "account_head", "rate", "description", "add_deduct_tax", "category")
    taxes = [{k: row[k] for k in fields} for row in document("Purchase Taxes and Charges Template", template)["taxes"]]
    order = {
        "company": os.environ["ERP_COMPANY"],
        "supplier": supplier,
        "transaction_date": os.environ["OPSLAB_NOW"][:10],
        "schedule_date": max(item["schedule_date"] for item in items),
        "currency": party["default_currency"],
        "set_warehouse": next(r["name"] for r in rows("Warehouse", ["name"]) if r["name"].startswith(STORES)),
        "taxes_and_charges": template,
        "taxes": taxes,
        "items": items,
    }
    name = erp("POST", "/api/resource/Purchase Order", order)["data"]["name"]
    erp("PUT", f"/api/resource/Purchase Order/{name}", {"docstatus": 1})
    return name


def send(supplier: str, order: str) -> None:
    contact = rows("Contact", ["email_id"], [["first_name", "=", supplier]])[0]["email_id"]
    message = EmailMessage()
    message["From"], message["To"] = os.environ["MAIL_ADDRESS"], contact
    message["Subject"] = f"Purchase order {order}"
    message["Date"] = datetime.fromisoformat(os.environ["OPSLAB_NOW"]).astimezone()
    message.set_content(f"Please supply our purchase order {order} as entered.\n")
    with smtplib.SMTP(os.environ["SMTP_HOST"], int(os.environ["SMTP_PORT"]), timeout=60) as server:
        server.send_message(message)


if __name__ == "__main__":
    for supplier, items in needed().items():
        order = place(supplier, items)
        send(supplier, order)
        print(f"{os.environ['OPSLAB_NOW']}  {order}  {supplier}: {len(items)} parts")
