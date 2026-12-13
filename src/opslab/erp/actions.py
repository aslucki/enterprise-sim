"""Business events booked in ERPNext, each on an explicit date.

ERPNext would otherwise stamp documents with the wall clock and carry the order's exchange rate onto the invoice.
"""

from datetime import date, datetime, time, timedelta

from opslab import rates
from opslab.erp.client import Client
from opslab.erp.load import ABBR, UNITS, tax_category
from opslab.profile import Customer, Enterprise

SELLING = "erpnext.selling.doctype.sales_order.sales_order"
BUYING = "erpnext.buying.doctype.purchase_order.purchase_order"
STORES = f"Stores - {ABBR}"
WIP = f"Work In Progress - {ABBR}"
FINISHED = f"Finished Goods - {ABBR}"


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
        rows = client.list("Account", {"company": self.company}, ("name", "account_number"))
        self.accounts = {r["account_number"]: r["name"] for r in rows}

    def rate(self, day: date) -> float:
        return rates.rate_for(day, self.published)

    def _submit(self, doctype: str, values: dict) -> dict:
        return self.erp.insert(doctype, values | {"docstatus": 1})

    def _taxes(self, kind: str, country: str) -> dict:
        """ERPNext applies tax rules in its forms, not to documents created through the API."""
        name = f"{kind} {tax_category(country)} - {ABBR}"
        template = self.erp.get(f"{kind} Taxes and Charges Template", name)
        fields = ("charge_type", "account_head", "rate", "description", "add_deduct_tax", "category")
        return {
            "taxes_and_charges": name,
            "taxes": [{k: row[k] for k in fields if k in row} for row in template["taxes"]],
        }

    def _map(self, method: str, source: str, day: date, **changes) -> dict:
        """Start a follow-on document from its predecessor, then date it and give it that day's rate."""
        doc = self.erp.call(method, source_name=source)
        doc.update(posting_date=day.isoformat(), set_posting_time=1, conversion_rate=self.rate(day), **changes)
        return doc

    # Sales

    def sales_order(self, customer: Customer, product: str, qty: int, day: date, due: date) -> str:
        values = {
            "company": self.company,
            "customer": customer.name,
            "transaction_date": day.isoformat(),
            "delivery_date": due.isoformat(),
            "currency": self.currency,
            "conversion_rate": self.rate(day),
            "items": [{"item_code": product, "qty": qty, "rate": self.products[product].price, "warehouse": FINISHED}],
            **self._taxes("Sales", customer.country),
        }
        return self._submit("Sales Order", values)["name"]

    def deliver(self, sales_order: str, day: date) -> str:
        doc = self._map(f"{SELLING}.make_delivery_note", sales_order, day)
        return self._submit("Delivery Note", doc)["name"]

    def sales_invoice(self, sales_order: str, customer: Customer, day: date) -> str:
        doc = self._map(f"{SELLING}.make_sales_invoice", sales_order, day)
        # Domestic, intra-EU and export revenue are kept apart, which ERPNext's single default cannot do.
        income = self.accounts[{"Domestic": "700", "EU": "701", "Import": "702"}[tax_category(customer.country)]]
        for item in doc["items"]:
            item["income_account"] = income
        doc["due_date"] = (day + timedelta(days=customer.payment_days)).isoformat()
        doc.pop("payment_schedule", None)
        return self._submit("Sales Invoice", doc)["name"]

    # Procurement

    def purchase_order(self, supplier: str, quantities: dict[str, float], day: date) -> str:
        party = self.suppliers[supplier]
        due = day + timedelta(days=party.lead_time_days)
        items = [
            {
                "item_code": part,
                "qty": qty,
                "rate": self.parts[part].price,
                "uom": UNITS[self.parts[part].unit],
                "warehouse": STORES,
                "schedule_date": due.isoformat(),
            }
            for part, qty in quantities.items()
        ]
        values = {
            "company": self.company,
            "supplier": party.name,
            "transaction_date": day.isoformat(),
            "schedule_date": due.isoformat(),
            "currency": self.currency,
            "conversion_rate": self.rate(day),
            "items": items,
            **self._taxes("Purchase", party.country),
        }
        return self._submit("Purchase Order", values)["name"]

    def receive(self, purchase_order: str, day: date) -> str:
        doc = self._map(f"{BUYING}.make_purchase_receipt", purchase_order, day)
        return self._submit("Purchase Receipt", doc)["name"]

    def purchase_invoice(self, purchase_order: str, supplier: str, day: date) -> str:
        doc = self._map(f"{BUYING}.make_purchase_invoice", purchase_order, day)
        terms = self.suppliers[supplier].payment_days
        doc.update(bill_no=f"{supplier}-{purchase_order}", bill_date=day.isoformat())
        doc["due_date"] = (day + timedelta(days=terms)).isoformat()
        doc.pop("payment_schedule", None)
        return self._submit("Purchase Invoice", doc)["name"]

    # Money

    def pay(self, doctype: str, invoice: str, day: date) -> str:
        """Settle an invoice in full into, or from, the EUR bank account.

        Built here because ERPNext's get_payment_entry looks up the rate for today, not for the payment date.
        """
        doc = self.erp.get(doctype, invoice)
        incoming = doctype == "Sales Invoice"
        party_type = "Customer" if incoming else "Supplier"
        party_account = doc["debit_to" if incoming else "credit_to"]
        bank, amount, rate = self.accounts["131"], doc["outstanding_amount"], self.rate(day)
        values = {
            "company": self.company,
            "payment_type": "Receive" if incoming else "Pay",
            "posting_date": day.isoformat(),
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
            "reference_date": day.isoformat(),
            "references": [{"reference_doctype": doctype, "reference_name": invoice, "allocated_amount": amount}],
        }
        return self._submit("Payment Entry", values)["name"]

    # Production

    def produce(self, product: str, qty: int, day: date) -> str:
        """One work order, run without interruption from 06:00 at the line's ideal speed."""
        bom = self.erp.list("BOM", {"item": product, "is_default": 1, "docstatus": 1})[0]["name"]
        start = datetime.combine(day, time(6))
        order = self._submit(
            "Work Order",
            {
                "company": self.company,
                "production_item": product,
                "bom_no": bom,
                "qty": qty,
                "wip_warehouse": WIP,
                "fg_warehouse": FINISHED,
                "source_warehouse": STORES,
                "planned_start_date": str(start),
            },
        )["name"]
        self._stock_entry(order, "Material Transfer for Manufacture", qty, day, "06:00:00")
        minutes = qty * self.products[product].cycle_time / 60
        for row in self.erp.list("Job Card", {"work_order": order}):
            card = self.erp.get("Job Card", row["name"])
            end = start + timedelta(minutes=minutes)
            card["time_logs"] = [{"from_time": str(start), "to_time": str(end), "completed_qty": qty}]
            card["posting_date"] = day.isoformat()
            self.erp.update("Job Card", row["name"], card | {"docstatus": 1})
        self._stock_entry(order, "Manufacture", qty, day, "23:00:00")
        return order

    def _stock_entry(self, work_order: str, purpose: str, qty: int, day: date, time: str) -> str:
        doc = self.erp.call(
            "erpnext.manufacturing.doctype.work_order.work_order.make_stock_entry",
            work_order_id=work_order,
            purpose=purpose,
            qty=qty,
        )
        doc.update(posting_date=day.isoformat(), posting_time=time, set_posting_time=1)
        return self._submit("Stock Entry", doc)["name"]

    def balances(self) -> dict[str, float]:
        """Debit minus credit per account number, in PLN."""
        names = {name: number for number, name in self.accounts.items()}
        result: dict[str, float] = {}
        for row in self.erp.list(
            "GL Entry", {"company": self.company, "is_cancelled": 0}, ("account", "debit", "credit")
        ):
            number = names[row["account"]]
            result[number] = result.get(number, 0) + row["debit"] - row["credit"]
        return dict(sorted(result.items()))
