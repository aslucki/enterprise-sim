"""Load the enterprise definition into ERPNext. Safe to run again: existing records are updated, not duplicated."""

import csv
import io
import time
from datetime import date, timedelta

from opslab import rates
from opslab.chart import erpnext_tree
from opslab.erp.client import Client, ErpError
from opslab.profile import Enterprise, tax_category
from opslab.sim.world.staff import opening_staff

ABBR = "HDS"
BOOK_CURRENCY = "PLN"
FISCAL_YEAR = 2026
VAT = 23

COUNTRIES = {
    "CN": "China",
    "CZ": "Czech Republic",
    "DE": "Germany",
    "IT": "Italy",
    "LT": "Lithuania",
    "NL": "Netherlands",
    "PL": "Poland",
    "SE": "Sweden",
    "SK": "Slovakia",
}
UNITS = {"pcs": "Nos", "kg": "Kg"}
PROCEDURES = ("Incoming inspection", "Final inspection")

LOST_REASONS = ("Price", "Lead time", "Delivery record", "Slow quotation", "Competitor preferred")


def station_name(station) -> str:
    return f"{station.id} {station.name}"


class Loader:
    def __init__(self, client: Client, enterprise: Enterprise, log=print):
        self.erp = client
        self.enterprise = enterprise
        self.log = log
        self.company = enterprise.company.name
        self.currency = enterprise.company.currency
        self.sales_prices = f"Sales {self.currency}"
        self.purchase_prices = f"Purchase {self.currency}"
        self.accounts: dict[str, str] = {}

    def run(self) -> None:
        for step in (
            self.setup_company,
            self.chart,
            self.settings,
            self.exchange_rates,
            self.taxes,
            self.cost_centres,
            self.warehouses,
            self.suppliers,
            self.customers,
            self.market,
            self.items,
            self.purchasing_master_data,
            self.lines,
            self.boms,
            self.quality_and_maintenance,
            self.staff,
        ):
            self.log(step.__name__.replace("_", " "))
            step()

    def setup_company(self) -> None:
        if self.erp.get("Company", self.company):
            return
        self.erp.call(
            "frappe.desk.page.setup_wizard.setup_wizard.setup_complete",
            args={
                "language": "English",
                "country": "Poland",
                "timezone": "Europe/Warsaw",
                "currency": BOOK_CURRENCY,
                "company_name": self.company,
                "company_abbr": ABBR,
                "chart_of_accounts": "Standard",
                "fy_start_date": f"{FISCAL_YEAR}-01-01",
                "fy_end_date": f"{FISCAL_YEAR}-12-31",
                "enable_telemetry": 0,
            },
        )

    def chart(self) -> None:
        wanted = {a.number for a in self.enterprise.accounts}
        if wanted - self._account_names().keys():
            # Replaces the chart the setup wizard created. ERPNext refuses once anything is posted.
            # The importer leaves the wizard's item tax templates behind, and they block deleting its accounts.
            for template in self.erp.list("Item Tax Template", {"company": self.company}):
                self.erp.delete("Item Tax Template", template["name"])
            url = self.erp.upload("chart_of_accounts.csv", chart_csv(self.enterprise))
            self.erp.call(
                "erpnext.accounts.doctype.chart_of_accounts_importer.chart_of_accounts_importer.import_coa",
                file_name=url,
                company=self.company,
            )
        self._remove_country_taxes()
        self.accounts = self._account_names()
        defaults = {field: self.accounts[number] for field, number in self.enterprise.account_defaults.items()}
        self.erp.ensure("Company", self.company, defaults)

    def _remove_country_taxes(self) -> None:
        """Creating a company and importing a chart both add ERPNext's own Polish VAT accounts and templates."""
        names = [f"Poland VAT {rate}% - {ABBR}" for rate in (23, 7)]
        for doctype in ("Item Tax Template", "Sales Taxes and Charges Template", "Purchase Taxes and Charges Template"):
            for name in names:
                if self.erp.get(doctype, name):
                    self.erp.delete(doctype, name)
        for account in ("VAT 23%", "VAT 7%", "Duties and Taxes"):
            if self.erp.get("Account", f"{account} - {ABBR}"):
                self.erp.delete("Account", f"{account} - {ABBR}")

    def _account_names(self) -> dict[str, str]:
        rows = self.erp.list("Account", {"company": self.company}, ("name", "account_number"))
        return {r["account_number"]: r["name"] for r in rows}

    def settings(self) -> None:
        self.erp.update("Currency", self.currency, {"enabled": 1})
        # The wizard creates the first fiscal year only; the simulation runs on into the next.
        for year in range(FISCAL_YEAR + 1, max(date.today().year, FISCAL_YEAR) + 2):
            values = {"year": str(year), "year_start_date": f"{year}-01-01", "year_end_date": f"{year}-12-31"}
            self.erp.ensure("Fiscal Year", str(year), values)
        for name, selling in ((self.sales_prices, 1), (self.purchase_prices, 0)):
            values = {"price_list_name": name, "currency": self.currency, "selling": selling, "buying": 1 - selling}
            self.erp.ensure("Price List", name, values | {"enabled": 1})
        # Orders from quotations are booked with past dates, long after the quotation has lapsed by the clock.
        selling = {"selling_price_list": self.sales_prices, "allow_sales_order_creation_for_expired_quotation": 1}
        selling["allow_against_multiple_purchase_orders"] = 1  # a clerk can type one customer order twice
        self.erp.ensure("Selling Settings", "Selling Settings", selling)
        self.erp.ensure("Buying Settings", "Buying Settings", {"buying_price_list": self.purchase_prices})
        # The simulation decides when lines work, so ERPNext must not plan capacity itself.
        manufacturing = {"enable_operations_and_job_cards": 1, "disable_capacity_planning": 1}
        self.erp.ensure("Manufacturing Settings", "Manufacturing Settings", manufacturing)
        # Goods are inspected as they come, and what inspection refuses is not paid for.
        stock = {"allow_to_make_quality_inspection_after_purchase_or_delivery": 1,
                 "action_if_quality_inspection_is_rejected": "Warn"}  # fmt: skip
        self.erp.ensure("Stock Settings", "Stock Settings", stock)
        self.erp.ensure("Buying Settings", "Buying Settings", {"bill_for_rejected_quantity_in_purchase_invoice": 0})

    def exchange_rates(self) -> None:
        # Only the rates we load may be used: no online provider, and no falling back to an older date.
        self._switch_off_rate_provider()
        self.erp.ensure("Accounts Settings", "Accounts Settings", {"allow_stale": 0, "stale_days": 1})

        published = rates.load()
        loaded = {
            r["date"]
            for r in self.erp.list("Currency Exchange", {"from_currency": self.currency}, fields=("name", "date"))
        }
        day, last = date(FISCAL_YEAR, 1, 1), rates.last_covered(published)
        while day <= last:
            if day.isoformat() not in loaded:
                self.erp.insert(
                    "Currency Exchange",
                    {
                        "date": day.isoformat(),
                        "from_currency": self.currency,
                        "to_currency": BOOK_CURRENCY,
                        "exchange_rate": rates.rate_for(day, published),
                        "for_buying": 1,
                        "for_selling": 1,
                    },
                )
            day += timedelta(days=1)

    def _switch_off_rate_provider(self, attempts: int = 4) -> None:
        """ERPNext calls the online provider while saving these settings, even to disable it, and that can time out."""
        for attempt in range(1, attempts + 1):
            try:
                self.erp.ensure("Currency Exchange Settings", "Currency Exchange Settings", {"disabled": 1})
                return
            except ErpError:
                if attempt == attempts:
                    raise
                time.sleep(5 * attempt)

    def taxes(self) -> None:
        def row(number: str, rate: float, **extra) -> dict:
            return {
                "charge_type": "On Net Total",
                "account_head": self.accounts[number],
                "rate": rate,
                "description": f"VAT {rate:g}%",
                **extra,
            }

        # Acquisitions from abroad are reverse charged: the same VAT is both added as input and owed as output.
        reverse_charge = [row("224", VAT, add_deduct_tax="Add"), row("223", VAT, add_deduct_tax="Deduct")]
        templates = {
            "Sales": {"Domestic": [row("221", VAT)], "EU": [row("221", 0)]},
            "Purchase": {"Domestic": [row("222", VAT)], "EU": reverse_charge, "Import": reverse_charge},
        }
        for category in ("Domestic", "EU", "Import"):
            self.erp.ensure("Tax Category", category, {"title": category})
        for kind, by_category in templates.items():
            doctype = f"{kind} Taxes and Charges Template"
            field = f"{kind.lower()}_tax_template"
            for category, taxes in by_category.items():
                title = f"{kind} {category}"
                values = {"title": title, "company": self.company, "tax_category": category, "taxes": taxes}
                self.erp.ensure(doctype, f"{title} - {ABBR}", values)
                rule = {"tax_type": kind, "tax_category": category, "company": self.company}
                if not self.erp.list("Tax Rule", rule):
                    self.erp.insert("Tax Rule", rule | {field: f"{title} - {ABBR}"})

    def cost_centres(self) -> None:
        names = [d.name for d in self.enterprise.departments]
        names += [f"{line.id} {line.name}" for line in self.enterprise.lines]
        for name in names:
            values = {"cost_center_name": name, "company": self.company, "is_group": 0}
            self.erp.ensure(
                "Cost Center", f"{name} - {ABBR}", values | {"parent_cost_center": f"{self.company} - {ABBR}"}
            )

    def warehouses(self) -> None:
        accounts = {"Stores": "310", "Work In Progress": "601", "Finished Goods": "600", "Goods In Transit": "310"}
        for warehouse, number in accounts.items():
            self.erp.ensure("Warehouse", f"{warehouse} - {ABBR}", {"account": self.accounts[number]})

    def quality_and_maintenance(self) -> None:
        rejected = {"warehouse_name": "Rejected", "company": self.company, "account": self.accounts["310"]}
        self.erp.ensure("Warehouse", f"Rejected - {ABBR}", rejected)
        for name in PROCEDURES:
            self.erp.ensure("Quality Procedure", name, {"quality_procedure_name": name})
        for line in self.enterprise.lines:
            for station in line.stations:
                values = {"workstation_name": station_name(station), "production_capacity": 1}
                self.erp.ensure("Workstation", station_name(station), values)

    def staff(self) -> None:
        names = {d.id: d.name for d in self.enterprise.departments}
        for name in names.values():
            values = {"department_name": name, "company": self.company}
            self.erp.ensure("Department", f"{name} - {ABBR}", values)
        known = {r["employee_name"] for r in self.erp.list("Employee", {"company": self.company}, ("employee_name",))}
        for name, department in opening_staff(self.enterprise):
            if name not in known:
                self.erp.insert("Employee", employee(self.company, name, names[department], "2020-01-01"))

    def _payment_terms(self, days: int) -> str:
        name = f"Net {days}"
        term = {"invoice_portion": 100, "due_date_based_on": "Day(s) after invoice date", "credit_days": days}
        self.erp.ensure("Payment Terms Template", name, {"template_name": name, "terms": [term]})
        return name

    def _party(self, kind: str, party, account: str, extra: dict) -> None:
        values = {
            f"{kind.lower()}_name": party.name,
            f"{kind.lower()}_type": "Company",
            "default_currency": self.currency,
            "tax_category": tax_category(party.country),
            "payment_terms": self._payment_terms(party.payment_days),
            "accounts": [{"company": self.company, "account": self.accounts[account]}],
            **extra,
        }
        self.erp.ensure(kind, party.name, values)
        # ERPNext keeps the country on the address, not on the party.
        address = {
            "address_title": party.name,
            "address_type": "Billing",
            "address_line1": "Not specified",
            "city": "Not specified",
            "country": COUNTRIES[party.country],
            "links": [{"link_doctype": kind, "link_name": party.name}],
        }
        self.erp.ensure("Address", f"{party.name}-Billing", address)

    def suppliers(self) -> None:
        for supplier in self.enterprise.suppliers:
            extra = {"country": COUNTRIES[supplier.country], "default_price_list": self.purchase_prices}
            self._party("Supplier", supplier, "203", extra)

    def customers(self) -> None:
        for customer in self.enterprise.customers:
            self._party("Customer", customer, "201", {"default_price_list": self.sales_prices})

    def market(self) -> None:
        for competitor in self.enterprise.competitors:
            self.erp.ensure("Competitor", competitor.name, {"competitor_name": competitor.name})
        for reason in LOST_REASONS:
            self.erp.ensure("Quotation Lost Reason", reason, {"order_lost_reason": reason})

    def _price(self, item: str, price_list: str, rate: float) -> None:
        found = self.erp.list("Item Price", {"item_code": item, "price_list": price_list})
        values = {"item_code": item, "price_list": price_list, "price_list_rate": rate}
        if found:
            self.erp.ensure("Item Price", found[0]["name"], values)
        else:
            self.erp.insert("Item Price", values)

    def items(self) -> None:
        for group in ("Purchased parts", "Manufactured products"):
            values = {"item_group_name": group, "parent_item_group": "All Item Groups"}
            self.erp.ensure("Item Group", group, values)

        suppliers = {s.id: s for s in self.enterprise.suppliers}
        for part in self.enterprise.parts:
            supplier = suppliers[part.supplier]
            default = {
                "company": self.company,
                "default_warehouse": f"Stores - {ABBR}",
                "default_supplier": supplier.name,
            }
            values = {
                "item_code": part.id,
                "item_name": part.name,
                "item_group": "Purchased parts",
                "stock_uom": UNITS[part.unit],
                "is_stock_item": 1,
                "is_sales_item": 0,
                "lead_time_days": supplier.lead_time_days,
                "item_defaults": [default],
            }
            self.erp.ensure("Item", part.id, values)
            self._price(part.id, self.purchase_prices, part.price)

        for product in self.enterprise.products:
            default = {"company": self.company, "default_warehouse": f"Finished Goods - {ABBR}"}
            values = {
                "item_code": product.id,
                "item_name": product.name,
                "item_group": "Manufactured products",
                "stock_uom": "Nos",
                "is_stock_item": 1,
                "is_purchase_item": 0,
                "item_defaults": [default],
            }
            self.erp.ensure("Item", product.id, values)
            self._price(product.id, self.sales_prices, product.price)

    def purchasing_master_data(self) -> None:
        """What a buyer, or a program doing the job, looks up: suppliers' addresses and who sells each part."""
        for supplier in self.enterprise.suppliers:
            if not self.erp.list("Contact", {"first_name": supplier.name}):
                self.erp.insert(
                    "Contact",
                    {
                        "first_name": supplier.name,
                        "email_ids": [{"email_id": supplier.email, "is_primary": 1}],
                        "links": [{"link_doctype": "Supplier", "link_name": supplier.name}],
                    },
                )
        names = {s.id: s.name for s in self.enterprise.suppliers}
        for part in self.enterprise.parts:
            sellers = [part.supplier] + ([part.second.supplier] if part.second else [])
            self.erp.ensure("Item", part.id, {"supplier_items": [{"supplier": names[s]} for s in sellers]})

    def lines(self) -> None:
        for line in self.enterprise.lines:
            station = f"{line.id} {line.name}"
            self.erp.ensure("Workstation", station, {"workstation_name": station, "production_capacity": 1})
            operation = f"{line.id} assembly"
            if not self.erp.get("Operation", operation):
                self.erp.insert("Operation", {"__newname": operation, "workstation": station})

    def boms(self) -> None:
        lines = {line.id: line for line in self.enterprise.lines}
        units = {p.id: UNITS[p.unit] for p in self.enterprise.parts}
        published = rates.load()
        rate = published[max(published)]
        for product in self.enterprise.products:
            line = lines[product.line]
            operation = {
                "operation": f"{line.id} assembly",
                "workstation": f"{line.id} {line.name}",
                "time_in_mins": round(product.cycle_time / 60, 4),
            }
            items = [
                {"item_code": part, "qty": qty, "uom": units[part], "stock_uom": units[part]}
                for part, qty in product.bom.items()
            ]
            current = self.erp.list("BOM", {"item": product.id, "is_default": 1, "docstatus": 1})
            if current:
                bom = self.erp.get("BOM", current[0]["name"])
                quantities = {row["item_code"]: row["qty"] for row in bom["items"]}
                times = [row["time_in_mins"] for row in bom["operations"]]
                if quantities == product.bom and times == [operation["time_in_mins"]]:
                    continue
            # A submitted BOM cannot be edited: a change becomes a new version that takes over as default.
            self.erp.insert(
                "BOM",
                {
                    "item": product.id,
                    "company": self.company,
                    "quantity": 1,
                    "currency": self.currency,
                    "conversion_rate": rate,
                    "rm_cost_as_per": "Price List",
                    "buying_price_list": self.purchase_prices,
                    "with_operations": 1,
                    "operations": [operation],
                    "items": items,
                    "is_default": 1,
                    "docstatus": 1,
                },
            )


def employee(company: str, name: str, department: str, joined: str) -> dict:
    """An employee record. Only the name and department mean anything; ERPNext insists on the rest."""
    first, last = name.split(" ", 1)
    return {
        "first_name": first,
        "last_name": last,
        "company": company,
        "department": f"{department} - {ABBR}",
        "gender": "Prefer not to say",
        "date_of_birth": "1990-01-01",
        "date_of_joining": joined,
    }


def chart_csv(enterprise: Enterprise) -> bytes:
    """The chart in the column layout of ERPNext's Chart of Accounts Importer."""
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(
        ["Account Name", "Parent Account", "Account Number", "Parent Account Number", "Is Group", "Account Type"]
        + ["Root Type", "Account Currency"]
    )
    for group_name, group in erpnext_tree(enterprise).items():
        number, root = group["account_number"], group["root_type"]
        writer.writerow([group_name, "", number, "", 1, "", root, ""])
        for name, account in group.items():
            if isinstance(account, dict):
                writer.writerow(
                    [name, group_name, account["account_number"], number, 0, account.get("account_type", "")]
                    + [root, account["account_currency"]]
                )
    return buffer.getvalue().encode()
