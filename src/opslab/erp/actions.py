"""Business events booked in ERPNext, each at an explicit moment.

ERPNext would otherwise stamp documents with the wall clock and carry the order's exchange rate onto the invoice.
"""

import json
from datetime import date, datetime, timedelta

from opslab import economics, rates
from opslab.erp.client import Client
from opslab.erp.load import ABBR, UNITS, employee, station_name
from opslab.profile import Enterprise, income_account, tax_category
from opslab.sim.calendar import working_day_from
from opslab.sim.taxes import CIT_RATE

SELLING = "erpnext.selling.doctype.sales_order.sales_order"
BUYING = "erpnext.buying.doctype.purchase_order.purchase_order"
RECEIVING = "erpnext.stock.doctype.purchase_receipt.purchase_receipt"
STORES = f"Stores - {ABBR}"
WIP = f"Work In Progress - {ABBR}"
FINISHED = f"Finished Goods - {ABBR}"
REJECTED = f"Rejected - {ABBR}"
INSPECTOR = "Administrator"


def _month(year: int, month: int) -> tuple[date, date]:
    following = date(year + month // 12, month % 12 + 1, 1)
    return date(year, month, 1), following - timedelta(days=1)


def _posted(at: datetime) -> dict:
    return {"posting_date": at.date().isoformat(), "posting_time": f"{at:%H:%M:%S}", "set_posting_time": 1}


class Books:
    def __init__(self, client: Client, enterprise: Enterprise):
        self.erp = client
        self.enterprise = enterprise
        self.company = enterprise.company.name
        self.currency = enterprise.company.currency
        self.published = rates.load()
        self.products = {p.id: p for p in enterprise.products}
        self.parts = {p.id: p for p in enterprise.parts}
        self.suppliers = {s.id: s for s in enterprise.suppliers}
        self.customers = {c.id: c for c in enterprise.customers}
        self.cost_centres = {line.id: f"{line.id} {line.name} - {ABBR}" for line in enterprise.lines}
        self.main_cost_centre = f"Main - {ABBR}"
        self.stations = {s.id: station_name(s) for line in enterprise.lines for s in line.stations}
        self._technicians: list[str] = []
        rows = client.list("Account", {"company": self.company}, ("name", "account_number"))
        self.accounts = {r["account_number"]: r["name"] for r in rows}
        self._templates: dict[str, dict] = {}

    def rate(self, day: date) -> float:
        return rates.rate_for(day, self.published)

    def _submit(self, doctype: str, values: dict) -> dict:
        return self.erp.insert(doctype, values | {"docstatus": 1})

    def _place(self, doctype: str, values: dict) -> str:
        """Save, then submit. ERPNext leaves the status of an order inserted as submitted at Draft."""
        name = self.erp.insert(doctype, values)["name"]
        self.erp.update(doctype, name, {"docstatus": 1})
        return name

    def _taxes(self, kind: str, country: str) -> dict:
        """ERPNext applies tax rules in its forms, not to documents created through the API."""
        name = f"{kind} {tax_category(country)} - {ABBR}"
        if name not in self._templates:
            rows = self.erp.get(f"{kind} Taxes and Charges Template", name)["taxes"]
            fields = ("charge_type", "account_head", "rate", "description", "add_deduct_tax", "category")
            taxes = [{k: row[k] for k in fields if k in row} for row in rows]
            self._templates[name] = {"taxes_and_charges": name, "taxes": taxes}
        return self._templates[name]

    def _map(self, method: str, source: str, at: datetime) -> dict:
        """Start a follow-on document from its predecessor, then date it and give it that day's rate."""
        doc = self.erp.call(method, source_name=source)
        doc.update(**_posted(at), conversion_rate=self.rate(at.date()))
        return doc

    # Opening state

    def has_postings(self) -> bool:
        return bool(self.erp.call("frappe.client.get_count", doctype="GL Entry"))

    def open_company(self, parts: dict[str, float], finished: dict[str, int], cash: float, at: datetime) -> list[str]:
        rate = self.rate(at.date())
        stock = [(item, STORES, qty, self.parts[item].price) for item, qty in parts.items()]
        stock += [
            (item, FINISHED, qty, economics.material_cost(self.enterprise, self.products[item]))
            for item, qty in finished.items()
        ]
        items = [
            {"item_code": item, "warehouse": store, "qty": qty, "valuation_rate": round(price * rate, 4)}
            for item, store, qty, price in stock
        ]
        counted = self._submit(
            "Stock Reconciliation",
            {
                "company": self.company,
                "purpose": "Opening Stock",
                **_posted(at),
                "expense_account": self.accounts["890"],
                "cost_center": self.main_cost_centre,
                "items": items,
            },
        )["name"]
        value = -self.balances().get("890", 0)
        money = self.journal(
            at.date(),
            "Opening cash and stock",
            [("131", cash, {"exchange_rate": rate}), ("890", value, {}), ("800", -cash * rate - value, {})],
        )
        return [counted, money, self.open_assets(at.date())]

    def open_assets(self, day: date) -> str:
        """Fixed assets and what has been written off them, against share capital."""
        rate = self.rate(day)
        rows, net = [], 0.0
        for asset in self.enterprise.finance.assets:
            cost, written_off = round(asset.cost * rate, 2), round(asset.cost * asset.written_off * rate, 2)
            rows += [(asset.account, cost, {}), ("070", -written_off, {})]
            net += cost - written_off
        return self.journal(day, "Opening fixed assets", [*rows, ("800", -round(net, 2), {})])

    def depreciation(self, amounts: dict[str, float], day: date) -> str:
        rate = self.rate(day)
        total = round(sum(amounts.values()) * rate, 2)
        rows = [("400", total, {}), ("070", -total, {})]
        return self.journal(day, "Monthly depreciation", rows, "Depreciation Entry")

    def investment(self, name: str, account: str, amount: float, day: date) -> str:
        value = round(amount * self.rate(day), 2)
        return self.journal(day, f"Bought: {name}", [(account, value, {}), ("240", -value, {})])

    def pay_investment(self, purchase: str, day: date) -> list[str]:
        return self.pay_accrued(purchase, ("240",), day, "Equipment")

    def interest(self, amount: float, day: date) -> str:
        rate = self.rate(day)
        value = round(amount * rate, 2)
        rows = [("755", value, {}), ("131", -amount, {"exchange_rate": rate})]
        return self.journal(day, "Overdraft interest", rows)

    def budget(self, rows: list, year: int, day: date) -> list[str]:
        """An ERPNext budget for each account of each cost centre, at the planning rate of the day."""
        rate = self.rate(day)
        departments = {d.id: f"{d.name} - {ABBR}" for d in self.enterprise.departments}
        centres = departments | self.cost_centres | {"main": self.main_cost_centre}
        names = []
        for centre, account, values in rows:
            monthly = [round(v * rate, 2) for v in values]
            total = round(sum(monthly), 2)
            if not total:
                continue
            values = {
                "company": self.company,
                "budget_against": "Cost Center",
                "cost_center": centres[centre],
                "account": self.accounts[account],
                "from_fiscal_year": str(year),
                "to_fiscal_year": str(year),
                "distribution_frequency": "Monthly",
                "distribute_equally": 0,
                "budget_amount": total,
                "budget_distribution": [
                    {
                        "start_date": f"{year}-{m:02d}-01",
                        "end_date": _month(year, m)[1].isoformat(),
                        "amount": amount,
                        "percent": round(amount / total * 100, 6),
                    }
                    for m, amount in enumerate(monthly, start=1)
                ],  # fmt: skip
            }
            names.append(self._submit("Budget", values)["name"])
        return names

    # Sales

    def opportunity(self, customer: str, product: str, qty: int, at: datetime) -> str:
        values = {
            "company": self.company,
            "opportunity_from": "Customer",
            "party_name": self.customers[customer].name,
            "transaction_date": at.date().isoformat(),
            "currency": self.currency,
            "conversion_rate": self.rate(at.date()),
            "items": [{"item_code": product, "qty": qty, "rate": self.products[product].price}],
        }
        return self.erp.insert("Opportunity", values)["name"]

    def quotation(self, opportunity: str, customer: str, product: str, qty: int, price: float, at: datetime,
                  lead_days: int) -> str:  # fmt: skip
        day = at.date()
        item = {
            "item_code": product,
            "qty": qty,
            "rate": price,
            "warehouse": FINISHED,
            "prevdoc_doctype": "Opportunity",
            "prevdoc_docname": opportunity,
        }
        values = {
            "company": self.company,
            "quotation_to": "Customer",
            "party_name": self.customers[customer].name,
            "opportunity": opportunity,
            "transaction_date": day.isoformat(),
            "valid_till": (day + timedelta(days=30)).isoformat(),
            "currency": self.currency,
            "conversion_rate": self.rate(day),
            "terms": f"Delivery {lead_days} days after order.",
            "items": [item],
            **self._taxes("Sales", self.customers[customer].country),
        }
        return self._place("Quotation", values)

    def order_from_quotation(self, quotation: str, at: datetime, due: date, po: str) -> str:
        doc = self.erp.call("erpnext.selling.doctype.quotation.quotation.make_sales_order", source_name=quotation)
        doc.update(transaction_date=at.date().isoformat(), delivery_date=due.isoformat(), po_no=po)
        doc.update(conversion_rate=self.rate(at.date()))
        doc.pop("payment_schedule", None)
        for item in doc["items"]:
            item.update(delivery_date=due.isoformat(), warehouse=FINISHED)
        return self._place("Sales Order", doc)

    def lose(self, quotation: str, reason: str, competitor: str) -> None:
        self.erp.call(
            "run_doc_method",
            dt="Quotation",
            dn=quotation,
            method="declare_enquiry_lost",
            args={
                "lost_reasons_list": [{"lost_reason": reason.capitalize()}],
                "competitors": [{"competitor": competitor}],
            },
        )

    def contract_price(self, customer: str, product: str, price: float, at: datetime) -> str:
        values = {
            "item_code": product,
            "price_list": f"Sales {self.currency}",
            "customer": self.customers[customer].name,
            "price_list_rate": price,
            "valid_from": at.date().isoformat(),
        }
        return self.erp.insert("Item Price", values)["name"]

    def hired(self, name: str, department: str, at: datetime) -> str:
        names = {d.id: d.name for d in self.enterprise.departments}
        values = employee(self.company, name, names[department], at.date().isoformat())
        return self.erp.insert("Employee", values)["name"]

    def left(self, name: str, at: datetime) -> None:
        found = self.erp.list("Employee", {"company": self.company, "employee_name": name})
        values = {"status": "Left", "relieving_date": at.date().isoformat()}
        self.erp.update("Employee", found[0]["name"], values)

    def forecast(self, items: list, at: datetime) -> str:
        """The demand planning expects, week by week."""
        rows = [{"item_code": p, "delivery_date": day.isoformat(), "demand_qty": qty, "warehouse": FINISHED}
                for p, day, qty in items]  # fmt: skip
        values = {
            "company": self.company,
            "posting_date": at.date().isoformat(),
            "from_date": rows[0]["delivery_date"],
            "frequency": "Weekly",
            "demand_number": len({day for _, day, _ in items}),
            "parent_warehouse": f"All Warehouses - {ABBR}",
            "selected_items": [{"item_code": p} for p in sorted({p for p, _, _ in items})],
            "items": rows,
        }
        return self.erp.insert("Sales Forecast", values)["name"]

    def sales_order(self, customer: str, product: str, qty: int, at: datetime, due: date, price: float, po: str) -> str:
        values = {
            "company": self.company,
            "customer": self.customers[customer].name,
            "transaction_date": at.date().isoformat(),
            "delivery_date": due.isoformat(),
            "po_no": po,
            "currency": self.currency,
            "conversion_rate": self.rate(at.date()),
            "items": [{"item_code": product, "qty": qty, "rate": price, "warehouse": FINISHED}],
            **self._taxes("Sales", self.customers[customer].country),
        }
        return self._place("Sales Order", values)

    def deliver(self, sales_order: str, product: str, at: datetime) -> str:
        doc = self._map(f"{SELLING}.make_delivery_note", sales_order, at)
        for item in doc["items"]:
            item["cost_center"] = self.cost_centres[self.products[product].line]
        return self._submit("Delivery Note", doc)["name"]

    def cancel_sales(self, sales_order: str) -> None:
        self.erp.update("Sales Order", sales_order, {"docstatus": 2})

    def close_sales(self, sales_order: str) -> None:
        method = "erpnext.selling.doctype.sales_order.sales_order.update_status"
        self.erp.call(method, status="Closed", name=sales_order)

    def return_delivery(self, delivery_note: str, qty: float, at: datetime) -> str:
        """The customer sent this much of a delivery back."""
        method = "erpnext.stock.doctype.delivery_note.delivery_note.make_sales_return"
        doc = self.erp.call(method, source_name=delivery_note)
        doc.update(**_posted(at))  # a return keeps the rate of the delivery it undoes
        for item in doc["items"]:
            item["qty"] = -qty
        return self._submit("Delivery Note", doc)["name"]

    def sales_invoice(
        self, sales_order: str, customer: str, product: str, at: datetime, qty: float | None = None
    ) -> str:
        """`qty` when the customer accepted less than the order says."""
        party = self.customers[customer]
        doc = self._map(f"{SELLING}.make_sales_invoice", sales_order, at)
        # ERPNext's single default income account cannot keep the three kinds of revenue apart.
        income = self.accounts[income_account(party.country)]
        for item in doc["items"]:
            if qty is not None:
                item["qty"] = qty
            item["income_account"] = income
            item["cost_center"] = self.cost_centres[self.products[product].line]
        doc["due_date"] = (at.date() + timedelta(days=party.payment_days)).isoformat()
        doc.pop("payment_schedule", None)
        return self._submit("Sales Invoice", doc)["name"]

    # Procurement

    def purchase_order(self, supplier: str, quantities: dict[str, float], at: datetime, factor: float = 1.0) -> str:
        party = self.suppliers[supplier]
        due = working_day_from(at.date() + timedelta(days=party.lead_time_days)).isoformat()
        items = [
            {
                "item_code": part,
                "qty": qty,
                "rate": round(self.parts[part].price * factor, 4),
                "uom": UNITS[self.parts[part].unit],
                "warehouse": STORES,
                "schedule_date": due,
            }
            for part, qty in quantities.items()
        ]
        values = {
            "company": self.company,
            "supplier": party.name,
            "transaction_date": at.date().isoformat(),
            "schedule_date": due,
            "currency": self.currency,
            "conversion_rate": self.rate(at.date()),
            "items": items,
            **self._taxes("Purchase", party.country),
        }
        return self._place("Purchase Order", values)

    def receive(
        self, purchase_order: str, rejected: dict[str, float], at: datetime, delivered: dict[str, float] | None = None
    ) -> list[str]:
        """Receipt and the incoming inspection of each part on it. Refused units go to their own warehouse."""
        doc = self._map(f"{BUYING}.make_purchase_receipt", purchase_order, at)
        if delivered is not None:
            # A short delivery, or the rest of one: receive what came, not all that is still open.
            doc["items"] = [row for row in doc["items"] if delivered.get(row["item_code"])]
            for row in doc["items"]:
                qty = delivered[row["item_code"]]
                row.update(qty=qty, received_qty=qty, stock_qty=qty)
        for row in doc["items"]:
            if refused := rejected.get(row["item_code"]):
                row.update(received_qty=row["qty"], rejected_qty=refused, rejected_warehouse=REJECTED)
                row["qty"] -= refused
                row["stock_qty"] = row["qty"]
        receipt = self._submit("Purchase Receipt", doc)["name"]
        inspections = [
            self.inspect("Incoming", "Purchase Receipt", receipt, row["item_code"], at, row["item_code"] in rejected)
            for row in doc["items"]
        ]
        return [receipt, *inspections]

    def purchase_invoice(self, receipt: str, supplier: str, at: datetime) -> str:
        """Made from the receipt, so that only accepted units are billed."""
        doc = self._map(f"{RECEIVING}.make_purchase_invoice", receipt, at)
        day = at.date()
        doc.update(bill_no=f"{supplier}-{receipt}", bill_date=day.isoformat())
        doc["due_date"] = (day + timedelta(days=self.suppliers[supplier].payment_days)).isoformat()
        doc.pop("payment_schedule", None)
        return self._submit("Purchase Invoice", doc)["name"]

    def reschedule(self, purchase_order: str, expected: date) -> None:
        """Put a new delivery date on what an order still has to bring."""
        order = self.erp.get("Purchase Order", purchase_order)
        fields = ("item_code", "qty", "rate", "uom", "conversion_factor", "schedule_date")
        rows = [{"docname": row["name"]} | {f: row[f] for f in fields} for row in order["items"]]
        for row, item in zip(rows, order["items"], strict=True):
            if item["received_qty"] < item["qty"]:
                row["schedule_date"] = expected.isoformat()
        self.erp.call(
            "erpnext.controllers.accounts_controller.update_child_qty_rate",
            parent_doctype="Purchase Order",
            parent_doctype_name=purchase_order,
            child_docname="items",
            trans_items=json.dumps(rows),
        )

    def procurement(self) -> tuple[dict[str, float], dict[str, float], list[tuple[str, str, float, date]]]:
        """Parts in stores, what open work orders still need of them, and what purchase orders still owe."""
        bins = self.erp.list("Bin", {"warehouse": STORES}, ("item_code", "actual_qty", "reserved_qty_for_production"))
        parts = [b for b in bins if b["item_code"] in self.parts]
        rows = self.erp.call(
            "frappe.client.get_list",
            doctype="Purchase Order",
            filters={"docstatus": 1, "status": ["not in", ["Closed", "Completed"]]},
            fields=["name", "items.item_code", "items.qty", "items.received_qty", "items.schedule_date"],
            limit_page_length=0,
        )
        lines = [
            (r["name"], r["item_code"], round(r["qty"] - r["received_qty"], 6), date.fromisoformat(r["schedule_date"]))
            for r in rows
            if r["item_code"] in self.parts and r["qty"] - r["received_qty"] > 1e-6
        ]
        return (
            {b["item_code"]: round(b["actual_qty"], 6) for b in parts},
            {b["item_code"]: round(b["reserved_qty_for_production"], 6) for b in parts},
            sorted(lines),
        )

    def work_orders(self, draft: bool) -> list[list]:
        """Work orders nothing has been made of: drafts, or released ones. [name, product, qty, planned start].

        The shop floor works from complete orders only: from stores, through work in progress, into finished goods.
        """
        filters = {"company": self.company, "docstatus": 0 if draft else 1, "source_warehouse": STORES,
                   "wip_warehouse": WIP, "fg_warehouse": FINISHED, "produced_qty": 0,
                   "material_transferred_for_manufacturing": 0,
                   "status": ["not in", ["Stopped", "Closed", "Cancelled"]]}  # fmt: skip
        fields = ("name", "production_item", "qty", "planned_start_date")
        return sorted(
            [r["name"], r["production_item"], round(r["qty"]), r["planned_start_date"]]
            for r in self.erp.list("Work Order", filters, fields)
            if r["production_item"] in self.products
        )

    def being_made(self) -> dict[str, float]:
        """Units still to come from work orders already started, by product."""
        filters = {"company": self.company, "docstatus": 1, "status": ["not in", ["Stopped", "Closed", "Cancelled"]]}
        fields = ("production_item", "qty", "produced_qty", "process_loss_qty",
                  "material_transferred_for_manufacturing")  # fmt: skip
        result: dict[str, float] = {}
        for r in self.erp.list("Work Order", filters, fields):
            started = r["material_transferred_for_manufacturing"] or r["produced_qty"]
            rest = r["qty"] - r["produced_qty"] - r["process_loss_qty"]
            if started and rest > 1e-6 and r["production_item"] in self.products:
                result[r["production_item"]] = result.get(r["production_item"], 0) + round(rest)
        return dict(sorted(result.items()))

    def approve(self, work_order: str) -> str:
        self.erp.update("Work Order", work_order, {"docstatus": 1})
        return work_order

    def finished_stock(self) -> dict[str, float]:
        """Finished goods in the warehouse, by product."""
        bins = self.erp.list("Bin", {"warehouse": FINISHED}, ("item_code", "actual_qty"))
        return {b["item_code"]: round(b["actual_qty"], 6) for b in bins if b["item_code"] in self.products}

    def open_sales(self) -> list[tuple[str, list]]:
        """Sales orders still to leave: [delivery date, customer, their number, product, quantity left, price]."""
        found = self._sales({"docstatus": 1, "per_delivered": ["<", 100]})
        return [(name, [day, who, po, product, qty, price]) for name, _, who, po, product, qty, day, price in found]

    def sales_documents(self) -> list[list]:
        """The same with drafts: [order, docstatus, customer, their number, product, quantity, date, price]."""
        return self._sales({"docstatus": ["<", 2], "per_delivered": ["<", 100]})

    def sales_under(self, customer: str, po: str) -> list[list]:
        """What is on order, delivered or not, under one of a customer's numbers: [order, product, quantity, delivery
        date, price]."""
        found = self._sales({"docstatus": 1, "po_no": po, "customer": self.customers[customer].name}, closed=True)
        return [[name, product, qty, day, price] for name, _, _, _, product, qty, day, price in found]

    def _sales(self, filters: dict, closed: bool = False) -> list[list]:
        """`closed` counts whole quantities and takes in orders nothing more will happen to."""
        ignored = ["Cancelled"] if closed else ["Closed", "Cancelled", "On Hold", "Completed"]
        rows = self.erp.list(
            "Sales Order",
            filters | {"status": ["not in", ignored]},
            (
                "name",
                "docstatus",
                "delivery_date",
                "customer",
                "po_no",
                "items.item_code",
                "items.qty",
                "items.delivered_qty",
                "items.rate",
            ),  # fmt: skip
        )
        customers = {party.name: key for key, party in self.customers.items()}
        found = {}
        for r in rows:  # one row for each line; an order of the company's own has one
            qty = round(r["qty"] if closed else r["qty"] - r["delivered_qty"], 6)
            if qty > 0 and r["customer"] in customers and r["item_code"] in self.products:
                line = [r["docstatus"], customers[r["customer"]], r["po_no"] or "", r["item_code"], qty,
                        r["delivery_date"], r["rate"]]  # fmt: skip
                found.setdefault(r["name"], line)
        return [[name, *line] for name, line in sorted(found.items())]

    def approve_sales(
        self, name: str, at: datetime, product: str = "", qty: int = 0, due: date | None = None, price: float = 0
    ) -> None:
        """Submit a draft, corrected first where values are given."""
        if product:
            line = {"item_code": product, "qty": qty, "rate": price, "warehouse": FINISHED,
                    "delivery_date": due.isoformat()}  # fmt: skip
            self.erp.update("Sales Order", name, {"delivery_date": due.isoformat(), "items": [line]})
        self.erp.update("Sales Order", name, {"docstatus": 1})

    def delivery_note_pdf(self, name: str) -> bytes:
        return self.erp.pdf("Delivery Note", name)

    def sales_invoice_pdf(self, name: str) -> bytes:
        return self.erp.pdf("Sales Invoice", name)

    def quotation_pdf(self, name: str) -> bytes:
        return self.erp.pdf("Quotation", name)

    def sales_order_pdf(self, name: str) -> bytes:
        """The order as ERPNext prints it, to send as a confirmation."""
        return self.erp.pdf("Sales Order", name)

    def order_pdf(self, name: str) -> bytes:
        """The order as ERPNext prints it."""
        return self.erp.pdf("Purchase Order", name)

    def order_state(self, name: str, supplier: str | None = None) -> tuple[str, dict[str, list[float]]] | None:
        """Whether an order is open, done or cancelled, and what it still asks for; None if there is no such order.

        A draft is not an order yet. With `supplier`, another supplier's order counts as none.
        """
        order = self.erp.get("Purchase Order", name)
        if not order or order["docstatus"] == 0:
            return None
        if supplier and order["supplier"] != self.suppliers[supplier].name:
            return None
        if order["docstatus"] == 2 or order["status"] == "Closed":
            return "cancelled", {}
        lines: dict[str, list[float]] = {}
        for row in order["items"]:
            open_qty = round(row["qty"] - row["received_qty"], 6)
            if row["item_code"] in self.parts and open_qty > 0:
                qty = lines.get(row["item_code"], [0])[0]
                lines[row["item_code"]] = [qty + open_qty, row["rate"]]
        return "open" if lines else "done", lines

    def close_order(self, purchase_order: str) -> None:
        """Refused units will never be billed, so the order would wait for that invoice for ever."""
        self.erp.call(f"{BUYING}.update_status", status="Closed", name=purchase_order)

    # Money

    def pay(self, doctype: str, invoice: str, at: datetime, short: float = 0) -> str:
        """Settle an invoice, less what is disputed, into or from the EUR bank account.

        Built here because ERPNext's get_payment_entry looks up the rate for today, not for the payment date.
        """
        doc = self.erp.get(doctype, invoice)
        incoming = doctype == "Sales Invoice"
        party_type = "Customer" if incoming else "Supplier"
        party_account = doc["debit_to" if incoming else "credit_to"]
        bank, rate = self.accounts["131"], self.rate(at.date())
        amount = round(doc["outstanding_amount"] - short, 2)
        values = {
            "company": self.company,
            "payment_type": "Receive" if incoming else "Pay",
            "posting_date": at.date().isoformat(),
            "party_type": party_type,
            "party": doc[party_type.lower()],
            "paid_from": party_account if incoming else bank,
            "paid_to": bank if incoming else party_account,
            "paid_from_account_currency": self.currency,
            "paid_to_account_currency": self.currency,
            "paid_amount": amount,
            "received_amount": amount,
            "source_exchange_rate": rate,
            "target_exchange_rate": rate,
            "reference_no": invoice,
            "reference_date": at.date().isoformat(),
            "references": [{"reference_doctype": doctype, "reference_name": invoice, "allocated_amount": amount}],
        }
        return self._submit("Payment Entry", values)["name"]

    def journal(self, day: date, remark: str, rows: list[tuple[str, float, dict]], kind: str = "Journal Entry") -> str:
        """Rows are (account number, amount, extra fields); positive is a debit, in the account's currency."""
        accounts = []
        for number, amount, extra in rows:
            side = "debit_in_account_currency" if amount > 0 else "credit_in_account_currency"
            row = {"account": self.accounts[number], side: round(abs(amount), 2), "cost_center": self.main_cost_centre}
            accounts.append(row | extra)
        values = {
            "company": self.company,
            "voucher_type": kind,
            "posting_date": day.isoformat(),
            "user_remark": remark,
            "multi_currency": 1,
            "accounts": accounts,
        }
        return self._submit("Journal Entry", values)["name"]

    def book_costs(
        self, departments: dict[str, dict], other: float, penalties: float, freight: float, day: date
    ) -> str:
        """The month's payroll and overheads, given in EUR, booked as PLN liabilities."""
        rate = self.rate(day)
        rows = []
        net_total = zus_total = pit_total = 0.0
        for name, pay in departments.items():
            centre = {"cost_center": f"{name} - {ABBR}"}
            gross, employer, pit, zus = (round(pay[k] * rate, 2) for k in ("gross", "employer", "pit", "zus"))
            rows += [("405", gross, centre), ("406", employer, centre)]
            # Net pay is what is left, so that the entry balances to the grosz.
            net_total += gross + employer - zus - pit
            zus_total, pit_total = zus_total + zus, pit_total + pit
        other_pln, penalties_pln = round(other * rate, 2), round(penalties * rate, 2)
        rows += [("403", other_pln, {}), ("231", -round(net_total, 2), {}), ("229", -round(zus_total, 2), {})]
        freight_pln = round(freight * rate, 2)
        rows.append(("228", -round(pit_total, 2), {}))
        rows.append(("240", -round(other_pln + penalties_pln + freight_pln, 2), {}))
        if freight_pln:
            rows.append(("407", freight_pln, {}))
        if penalties_pln:
            rows.append(("762", penalties_pln, {}))
        return self.journal(day, "Monthly payroll and overheads", rows)

    def pay_accrued(self, accrual: str, numbers: tuple[str, ...], day: date, remark: str) -> list[str]:
        """Settle what one month's accrual put on the given liability accounts."""
        by_name = {self.accounts[number]: number for number in numbers}
        owed = {
            by_name[row["account"]]: row["credit"]
            for row in self.erp.get("Journal Entry", accrual)["accounts"]
            if row["account"] in by_name and row["credit"]
        }
        return self._pay_in_pln(owed, day, remark)

    # Income tax

    def declare_income_tax(self, year: int, month: int) -> str | None:
        """Advance on the year's profit as booked so far. Taxable profit is taken to equal accounting profit."""
        last = _month(year, month)[1]
        balances = self.balances(date(year, 1, 1), last)
        result_accounts = [a.number for a in self.enterprise.accounts if a.root in ("Income", "Expense")]
        profit = -sum(balances.get(n, 0) for n in result_accounts if n != "870")
        # Tax is rounded to whole zloty.
        due = round(max(0.0, profit) * CIT_RATE - balances.get("870", 0))
        if due <= 0:
            return None
        return self.journal(last, f"CIT advance {year}-{month:02d}", [("870", due, {}), ("227", -due, {})])

    def pay_income_tax(self, day: date) -> list[str]:
        owed = round(-self.balances().get("227", 0), 2)
        return self._pay_in_pln({"227": owed}, day, "CIT advance payment") if owed > 0 else []

    def _pay_in_pln(self, owed: dict[str, float], day: date, remark: str) -> list[str]:
        """Change enough EUR into PLN, then pay. `owed` maps a liability account to a PLN amount."""
        total, rate = round(sum(owed.values()), 2), self.rate(day)
        eur = round(total / rate, 2)
        # A one grosz rounding difference from the conversion goes to the rounding account.
        rounding = round(eur * rate - total, 2)
        exchange = [("130", total, {}), ("131", -eur, {"exchange_rate": rate})]
        if rounding:
            exchange.append(("769", rounding, {}))
        rows = [(number, amount, {}) for number, amount in owed.items()] + [("130", -total, {})]
        return [self.journal(day, "Currency exchange", exchange), self.journal(day, remark, rows)]

    # VAT

    def declare_vat(self, year: int, month: int) -> str:
        """Move the month's VAT from the input and output accounts to the settlement account, from the ledger."""
        first, last = _month(year, month)
        balances = self.balances(first, last)
        rows = [(n, -balances[n], {}) for n in ("221", "222", "223", "224") if abs(balances.get(n, 0)) >= 0.005]
        net = round(sum(amount for _, amount, _ in rows), 2)
        if net:
            rows.append(("225", -net, {}))
        # Dated at the end of the period it belongs to, although it is prepared the following month.
        return self.journal(last, f"VAT return {first:%Y-%m}", rows)

    def pay_vat(self, day: date) -> list[str]:
        """Pay whatever the settlement account owes; an excess of input VAT is netted there by itself."""
        owed = round(-self.balances().get("225", 0), 2)
        return self._pay_in_pln({"225": owed}, day, "VAT payment") if owed > 0 else []

    # Quality and maintenance

    def inspect(self, kind: str, doctype: str, name: str, item: str, at: datetime, refused: bool) -> str:
        values = {
            "company": self.company,
            "report_date": at.date().isoformat(),
            "inspection_type": kind,
            "reference_type": doctype,
            "reference_name": name,
            "item_code": item,
            "sample_size": 80,
            "inspected_by": INSPECTOR,
            "manual_inspection": 1,
            "status": "Rejected" if refused else "Accepted",
        }
        return self._submit("Quality Inspection", values)["name"]

    def return_rejected(self, item: str, qty: float, at: datetime) -> str:
        values = {
            "company": self.company,
            "stock_entry_type": "Material Issue",
            **_posted(at),
            "remarks": "Rejected parts returned to the supplier",
            "items": [{"item_code": item, "qty": qty, "s_warehouse": REJECTED, "allow_zero_valuation_rate": 1}],
        }
        return self._submit("Stock Entry", values)["name"]

    def open_nonconformity(self, source: str, reference: str, item: str, qty: int, at: datetime) -> str:
        values = {
            "subject": f"{at:%Y-%m-%d} {source}: {qty} x {item} ({reference})",
            "procedure": source.capitalize(),
            "status": "Open",
            "details": f"Found {at:%Y-%m-%d %H:%M} at {source}. {qty} units of {item}.",
        }
        return self.erp.insert("Non Conformance", values)["name"]

    def close_nonconformity(self, name: str, cause: str, at: datetime) -> None:
        values = {"status": "Resolved", "corrective_action": f"Closed {at:%Y-%m-%d}. Cause: {cause}."}
        self.erp.update("Non Conformance", name, values)

    def open_complaint(self, customer: str, product: str, defective: int, sales_order: str, at: datetime) -> str:
        values = {
            "company": self.company,
            "subject": f"{defective} defective {product} in order {sales_order}",
            "customer": self.customers[customer].name,
            "opening_date": at.date().isoformat(),
            "opening_time": f"{at:%H:%M:%S}",
            "status": "Open",
        }
        return self.erp.insert("Issue", values)["name"]

    def close_complaint(self, name: str, cause: str, cost: float, at: datetime) -> None:
        details = f"Closed {at:%Y-%m-%d}. Cause: {cause}. Cost {cost:.0f} {self.currency}."
        self.erp.update("Issue", name, {"status": "Closed", "resolution_details": details})

    def _cause_of(self, target: str) -> str:
        return f"supplier {self.suppliers[target].name}" if target in self.suppliers else f"line {target}"

    def open_action(self, target: str, reference: str, at: datetime) -> str:
        problem = f"{reference}: find why {self._cause_of(target)} produces defects."
        values = {
            "corrective_preventive": "Corrective",
            "date": at.date().isoformat(),
            "status": "Open",
            "resolutions": [{"problem": problem, "status": "Open"}],
        }
        return self.erp.insert("Quality Action", values)["name"]

    def close_action(self, name: str, target: str, station: str, result: str, at: datetime) -> None:
        row = self.erp.get("Quality Action", name)["resolutions"][0]
        where = f" at {self.stations[station]}" if station else ""
        resolution = f"Closed {at:%Y-%m-%d}: {result}{where}."
        row |= {"resolution": resolution, "status": "Completed", "completion_by": at.date().isoformat()}
        self.erp.update("Quality Action", name, {"status": "Completed", "resolutions": [row]})

    def downtime(self, station: str, since: datetime, until: datetime, planned: bool, case: str) -> str:
        if not self._technicians:
            names = [n for d in self.enterprise.departments for n in d.technicians]
            found = self.erp.list("Employee", {"company": self.company, "employee_name": ["in", names]})
            self._technicians = sorted(row["name"] for row in found)
        values = {
            "company": self.company,
            "workstation": self.stations[station],
            "operator": self._technicians[int(case.split("-")[1]) % len(self._technicians)],
            "from_time": f"{since:%Y-%m-%d %H:%M:%S}",
            "to_time": f"{until:%Y-%m-%d %H:%M:%S}",
            "stop_reason": "Other" if planned else "Machine malfunction",
            "remarks": f"{case} {'preventive maintenance' if planned else 'breakdown repair'}",
        }
        return self.erp.insert("Downtime Entry", values)["name"]

    # Production

    def release(self, product: str, qty: int, at: datetime) -> str:
        bom = self.erp.list("BOM", {"item": product, "is_default": 1, "docstatus": 1})[0]["name"]
        values = {
            "company": self.company,
            "production_item": product,
            "bom_no": bom,
            "qty": qty,
            "wip_warehouse": WIP,
            "fg_warehouse": FINISHED,
            "source_warehouse": STORES,
            "planned_start_date": f"{at:%Y-%m-%d %H:%M:%S}",
        }
        return self._submit("Work Order", values)["name"]

    def start(self, work_order: str, qty: int, at: datetime) -> str:
        return self._stock_entry(work_order, "Material Transfer for Manufacture", qty, at)

    def report(
        self, work_order: str, qty: int, scrap: int, segments: list[tuple[datetime, datetime]], at: datetime
    ) -> str:
        """Receive part of an order: close the open job cards for that part and open new ones for the rest.

        ERPNext only takes finished units that every operation has recorded on a submitted job card.
        """
        self._close_job_cards(work_order, qty, scrap, segments, at)
        order = self.erp.get("Work Order", work_order)
        done = order["produced_qty"] + order["process_loss_qty"]
        rest = order["qty"] - done - qty
        operations = [
            {"name": row["name"], "operation": row["operation"], "qty": rest, "pending_qty": rest}
            for row in order["operations"]
        ]
        self.erp.call(
            "erpnext.manufacturing.doctype.work_order.work_order.make_job_card",
            work_order=work_order,
            operations=operations,
        )
        return self._stock_entry(work_order, "Manufacture", qty, at, scrap)

    def finish(
        self, work_order: str, qty: int, scrap: int, segments: list[tuple[datetime, datetime]], at: datetime
    ) -> str:
        """Record the hours worked, one time log per stretch within a shift, then receive the good units."""
        self._close_job_cards(work_order, qty, scrap, segments, at)
        return self._stock_entry(work_order, "Manufacture", qty, at, scrap)

    def _close_job_cards(
        self, work_order: str, qty: int, scrap: int, segments: list[tuple[datetime, datetime]], at: datetime
    ) -> None:
        for row in self.erp.list("Job Card", {"work_order": work_order, "docstatus": 0}):
            card = self.erp.get("Job Card", row["name"])
            card["for_quantity"] = qty
            card["time_logs"] = [
                {
                    "from_time": str(begin),
                    "to_time": str(end),
                    "completed_qty": qty - scrap if i == len(segments) - 1 else 0,
                }
                for i, (begin, end) in enumerate(segments)
            ]
            card["posting_date"] = at.date().isoformat()
            card["process_loss_qty"] = scrap
            self.erp.update("Job Card", row["name"], card | {"docstatus": 1})

    def _stock_entry(self, work_order: str, purpose: str, qty: int, at: datetime, scrap: int = 0) -> str:
        doc = self.erp.call(
            "erpnext.manufacturing.doctype.work_order.work_order.make_stock_entry",
            work_order_id=work_order,
            purpose=purpose,
            qty=qty,
        )
        doc.update(_posted(at))
        if scrap:
            # All materials are consumed; only the good units go into stock and carry their cost.
            doc["process_loss_qty"] = scrap
            for item in doc["items"]:
                if item.get("is_finished_item"):
                    item["qty"] = item["transfer_qty"] = qty - scrap
        return self._submit("Stock Entry", doc)["name"]

    def balances(self, first: date | None = None, last: date | None = None) -> dict[str, float]:
        """Debit minus credit per account number, in PLN, optionally for entries posted in a period."""
        names = {name: number for number, name in self.accounts.items()}
        result: dict[str, float] = {}
        filters = {"company": self.company, "is_cancelled": 0}
        if first and last:
            filters["posting_date"] = ["between", [first.isoformat(), last.isoformat()]]
        for row in self.erp.list("GL Entry", filters, ("account", "debit", "credit")):
            number = names[row["account"]]
            result[number] = result.get(number, 0) + row["debit"] - row["credit"]
        return dict(sorted(result.items()))
