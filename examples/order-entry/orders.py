"""A replacement for the sales clerk's order entry, written as any outside system would be: the sales mailbox and
ERPNext's REST API.

Every time it is called it reads the unread mail, enters each purchase order found attached as a sales order and
confirms it to the customer. With `--draft` it leaves drafts for the clerk to approve and confirms an order once it has
been submitted. Any other mail naming an order it has entered is taken as asking for the confirmation again, so it
does nothing about a delivery that fell short; that is where to start improving on it. Standard library only:

    uv run opslab cutover sales.orders
    uv run opslab live --to "2026-09-30 17:00" --run "python3 examples/order-entry/orders.py"
"""

import argparse
import base64
import email
import imaplib
import json
import os
import re
import smtplib
import urllib.error
import urllib.parse
import urllib.request
import zlib
from datetime import date, datetime
from email import policy
from email.message import EmailMessage

PO_NUMBER = re.compile(r"(?<![\w-])\d{4}-\d{5}(?![\w-])")
MONTHS = "January February March April May June July August September October November December".split()


# Reading what the customer sent


def pdf_texts(content: bytes) -> list[str]:
    """The pieces of text a PDF puts on its page, in the order it puts them. Enough for the simple PDFs met here."""
    texts = []
    for stream in re.findall(rb"stream\r?\n(.*?)endstream", content, re.S):
        data = zlib.decompress(base64.a85decode(stream.strip(), adobe=True))
        for found in re.findall(rb"\(((?:\\.|[^()\\])*)\) Tj", data):
            texts.append(re.sub(rb"\\(.)", rb"\1", found).decode("latin-1"))
    return texts


def parse_date(text: str, year: int) -> date:
    """A date in whichever way the customer writes it; `year` for those who leave it out."""
    if found := re.fullmatch(r"(\d{4})-(\d\d)-(\d\d)", text):
        return date(*map(int, found.groups()))
    if found := re.fullmatch(r"(\d\d)\.(\d\d)\.(\d{4})", text):
        return date(int(found[3]), int(found[2]), int(found[1]))
    month = next(i for i, name in enumerate(MONTHS, 1) if re.search(rf"\b{name[:3]}", text))
    stated = re.search(r"\b\d{4}\b", text)
    day = re.search(r"\b\d{1,2}\b", text)
    return date(int(stated[0]) if stated else year, month, int(day[0]))


def parse_order(content: bytes, items: dict[str, str], written: date) -> dict:
    """Product, quantity, price and day wanted from a purchase order. `items` gives our item codes by name."""
    texts = pdf_texts(content)
    label = next(i for i, text in enumerate(texts) if text.startswith("Delivery date"))
    # Either "Delivery date: …" or a row of three labels with their values below it.
    day = texts[label].partition(": ")[2] or texts[label + 3]
    wanted = parse_date(day, written.year)
    if wanted < written:  # a date without a year, asked for in the next one
        wanted = wanted.replace(year=wanted.year + 1)
    return {
        "item_code": next(items[text] for text in texts if text in items),
        "qty": int(re.sub(r"\D", "", texts[texts.index("pcs") - 1])),
        "rate": int(re.sub(r"\D", "", texts[-2])) / 10_000,  # printed with four decimals
        "delivery_date": wanted,
    }


# ERPNext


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


def rows(doctype: str, fields: list[str], filters: list | None = None) -> list[dict]:
    query = {"fields": fields, "filters": filters or [], "limit_page_length": 0}
    return erp("GET", f"/api/resource/{doctype}", **query)["data"]


def customer_of(address: str) -> str | None:
    """The customer a mail address belongs to: its domain is the company's name, less any note after it."""
    domain = address.rpartition("@")[2].partition(".")[0]
    for row in rows("Customer", ["name"]):
        name = row["name"].partition(" (")[0]
        if re.sub(r"\W+", "-", name.lower()).strip("-") == domain:
            return row["name"]
    return None


def orders_under(customer: str, po: str) -> list[dict]:
    filters = [["customer", "=", customer], ["po_no", "=", po], ["docstatus", "<", 2]]
    return rows("Sales Order", ["name", "docstatus", "delivery_date"], filters)


def enter(customer: str, po: str, order: dict, today: date, draft: bool) -> None:
    company = os.environ["ERP_COMPANY"]
    warehouses = {w["warehouse_name"]: w["name"] for w in rows("Warehouse", ["name", "warehouse_name"])}
    category = erp("GET", f"/api/resource/Customer/{customer}")["data"]["tax_category"]
    templates = rows("Sales Taxes and Charges Template", ["name"], [["name", "like", f"Sales {category} - %"]])
    template = erp("GET", f"/api/resource/Sales Taxes and Charges Template/{templates[0]['name']}")["data"]
    kept = ("charge_type", "account_head", "rate", "description", "add_deduct_tax", "category")
    day = max(order["delivery_date"], today).isoformat()  # ERPNext takes none before the day of entry
    line = {
        "item_code": order["item_code"],
        "qty": order["qty"],
        "rate": order["rate"],
        "warehouse": warehouses["Finished Goods"],
        "delivery_date": day,
    }
    values = {
        "company": company,
        "customer": customer,
        "po_no": po,
        "transaction_date": today.isoformat(),
        "delivery_date": day,
        "currency": "EUR",
        "items": [line],
        "taxes_and_charges": template["name"],
        "taxes": [{k: row[k] for k in kept if k in row} for row in template["taxes"]],
    }
    name = erp("POST", "/api/resource/Sales Order", values)["data"]["name"]
    if not draft:
        erp("PUT", f"/api/resource/Sales Order/{name}", {"docstatus": 1})
    print(f"{name}: {order['qty']} x {order['item_code']} for {customer}{' (draft)' if draft else ''}")


# Mail


def confirm(address: str, po: str, orders: list[dict], now: datetime) -> None:
    message = EmailMessage()
    message["From"], message["To"] = os.environ["SALES_MAIL_ADDRESS"], address
    message["Subject"] = f"Order confirmation {', '.join(o['name'] for o in orders)} (your {po})"
    message["Date"] = now.astimezone()
    days = ", ".join(o["delivery_date"] for o in orders)
    message.set_content(f"Thank you for your order {po}. We have entered it; delivery: {days}.\n")
    with smtplib.SMTP(os.environ["SMTP_HOST"], int(os.environ["SMTP_PORT"]), timeout=60) as server:
        server.send_message(message)


def handle(message: EmailMessage, items: dict[str, str], now: datetime, draft: bool) -> bool:
    """Whether nothing more is to be done with this mail."""
    address = email.utils.parseaddr(message["From"])[1]
    customer = customer_of(address)
    attached = next((a for a in message.iter_attachments() if (a.get_filename() or "").startswith("PO_")), None)
    body = message.get_body(("plain", "html"))
    found = PO_NUMBER.search(f"{message['Subject']}\n{body.get_content() if body else ''}")
    if not customer or not found:
        return False  # an enquiry, or nothing to do with an order: left for the clerk
    po = found[0]
    orders = orders_under(customer, po)
    if attached and not orders:
        written = message["Date"].datetime.date()
        enter(customer, po, parse_order(attached.get_content(), items, written), now.date(), draft)
        orders = orders_under(customer, po)
    submitted = [o for o in orders if o["docstatus"] == 1]
    if not submitted:
        return False
    confirm(address, po, submitted, now)
    return True


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--draft", action="store_true", help="leave the sales orders for the clerk to approve")
    args = parser.parse_args()
    now = datetime.fromisoformat(os.environ["OPSLAB_NOW"])
    items = {row["item_name"]: row["item_code"] for row in rows("Item", ["item_code", "item_name"])}
    mailbox = imaplib.IMAP4(os.environ["IMAP_HOST"], int(os.environ["IMAP_PORT"]), timeout=60)
    mailbox.login(os.environ["SALES_MAIL_ADDRESS"], os.environ["MAIL_PASSWORD"])
    mailbox.select("INBOX")
    for number in mailbox.search(None, "UNSEEN")[1][0].split():
        content = mailbox.fetch(number, "(BODY.PEEK[])")[1][0][1]
        if handle(email.message_from_bytes(content, policy=policy.default), items, now, args.draft):
            mailbox.store(number, "+FLAGS", "\\Seen")
    mailbox.logout()


if __name__ == "__main__":
    main()
