"""Load the enterprise definition and reject references that do not resolve."""

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

DEFAULT_PATH = Path(__file__).resolve().parents[2] / "enterprise"

EU = {"CZ", "DE", "IT", "LT", "NL", "PL", "SE", "SK"}


def tax_category(country: str) -> str:
    if country == "PL":
        return "Domestic"
    return "EU" if country in EU else "Import"


def income_account(country: str) -> str:
    """Domestic, intra-EU and export revenue are kept apart."""
    return {"Domestic": "700", "EU": "701", "Import": "702"}[tax_category(country)]


Segment = Literal["oem", "b2b", "own"]
RootType = Literal["Asset", "Liability", "Equity", "Income", "Expense"]

# Account types that only make sense under some root types.
ROOTS_BY_ACCOUNT_TYPE: dict[str, set[RootType]] = {
    "Accumulated Depreciation": {"Asset"},
    "Asset Received But Not Billed": {"Liability"},
    "Bank": {"Asset"},
    "Capital Work in Progress": {"Asset"},
    "Cash": {"Asset"},
    "Cost of Goods Sold": {"Expense"},
    "Depreciation": {"Expense"},
    "Equity": {"Equity"},
    "Expenses Included In Valuation": {"Expense"},
    "Fixed Asset": {"Asset"},
    "Income Account": {"Income"},
    "Payable": {"Liability"},
    "Receivable": {"Asset"},
    "Round Off": {"Expense"},
    "Stock": {"Asset"},
    "Stock Adjustment": {"Expense"},
    "Stock Received But Not Billed": {"Liability"},
    "Tax": {"Asset", "Liability"},
    "Temporary": {"Asset"},
}


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Targets(Record):
    annual_revenue: float
    revenue_mix: dict[Segment, float]
    headcount: int


class Company(Record):
    name: str
    country: str
    currency: str
    purchasing_email: str
    sales_email: str
    quality_email: str
    accounts_email: str
    working_days_per_year: int
    hours_per_shift: float
    targets: Targets
    other_annual_costs: float


class Department(Record):
    id: str
    name: str
    technicians: list[str] = []
    headcount: int = Field(gt=0)
    direct_operators: int = 0
    annual_cost: float
    roles: list[str]


class Station(Record):
    id: str
    name: str
    failure_share: float = Field(gt=0)
    service_every: float = Field(gt=0)  # running hours
    service_hours: float = Field(gt=0)
    process_seconds: float | None = Field(default=None, gt=0)
    process_spread: float = Field(default=0, ge=0, le=1)
    jam_share: float = Field(default=0, ge=0, le=1)
    jam_seconds: float = Field(default=0, ge=0)


class Line(Record):
    id: str
    name: str
    shifts: int = Field(ge=1, le=3)
    crew: int = Field(gt=0)
    oee: float = Field(gt=0, le=1)
    stations: list[Station] = Field(min_length=1)

    @model_validator(mode="after")
    def shares_cover_all_breakdowns(self):
        if abs(sum(s.failure_share for s in self.stations) - 1) > 1e-6:
            raise ValueError(f"line {self.id}: failure shares of its stations must add up to 1")
        return self


class Product(Record):
    id: str
    name: str
    price: float = Field(gt=0)
    line: str
    cycle_time: float = Field(gt=0)
    bom: dict[str, float]


class Supplier(Record):
    id: str
    name: str
    email: str
    country: str
    lead_time_days: int
    on_time: float = Field(ge=0, le=1)
    payment_days: int
    express_saves_days: int = 0
    express_premium: float = 0


class SecondSource(Record):
    supplier: str
    price_factor: float = Field(gt=0)


class Part(Record):
    id: str
    name: str
    unit: str
    price: float = Field(gt=0)
    supplier: str
    second: SecondSource | None = None


class Customer(Record):
    id: str
    name: str
    country: str
    email: str
    segment: Segment
    ordering: Literal["schedule", "order", "stock"]
    lead_time_days: int
    payment_days: int
    demand: dict[str, int]


class Competitor(Record):
    id: str
    name: str
    products: list[str]


class Overdraft(Record):
    limit: float
    interest: float  # a year


class Asset(Record):
    name: str
    account: str
    cost: float = Field(gt=0)
    written_off: float = Field(ge=0, le=1)
    life_years: float = Field(gt=0)


class Investment(Record):
    name: str
    account: str
    month: int = Field(ge=1, le=12)
    cost: float = Field(gt=0)
    life_years: float = Field(gt=0)


class Finances(Record):
    opening_cash: float
    overdraft: Overdraft
    holding_cost: float
    assets: list[Asset]
    investments: list[Investment]


class Account(Record):
    number: str = Field(pattern=r"^[0-8]\d\d$")
    name: str
    root: RootType
    type: str | None = None
    currency: str | None = None

    @model_validator(mode="after")
    def type_fits_root(self):
        if self.type and self.root not in ROOTS_BY_ACCOUNT_TYPE.get(self.type, set()):
            raise ValueError(f"account {self.number}: type {self.type!r} is not valid under {self.root}")
        return self


def _index(records: list, kind: str) -> dict:
    by_id = {r.id: r for r in records}
    if len(by_id) != len(records):
        raise ValueError(f"duplicate {kind} id")
    return by_id


class Enterprise(Record):
    company: Company
    departments: list[Department]
    lines: list[Line]
    products: list[Product]
    suppliers: list[Supplier]
    parts: list[Part]
    customers: list[Customer]
    competitors: list[Competitor]
    finance: Finances
    first_names: list[str]
    last_names: list[str]
    accounts: list[Account]
    account_defaults: dict[str, str]

    @model_validator(mode="after")
    def references_resolve(self):
        for records, kind in [(self.departments, "department"), (self.customers, "customer")]:
            _index(records, kind)
        lines = _index(self.lines, "line")
        products = _index(self.products, "product")
        suppliers = _index(self.suppliers, "supplier")
        parts = _index(self.parts, "part")

        for product in self.products:
            if product.line not in lines:
                raise ValueError(f"product {product.id}: unknown line {product.line}")
            if unknown := product.bom.keys() - parts.keys():
                raise ValueError(f"product {product.id}: unknown parts {sorted(unknown)}")
        for part in self.parts:
            for supplier in [part.supplier] + ([part.second.supplier] if part.second else []):
                if supplier not in suppliers:
                    raise ValueError(f"part {part.id}: unknown supplier {supplier}")
        for customer in self.customers:
            if unknown := customer.demand.keys() - products.keys():
                raise ValueError(f"customer {customer.id}: unknown products {sorted(unknown)}")
        _index(self.competitors, "competitor")
        for competitor in self.competitors:
            if unknown := set(competitor.products) - products.keys():
                raise ValueError(f"competitor {competitor.id}: unknown products {sorted(unknown)}")
        if unmatched := products.keys() - {p for c in self.competitors for p in c.products}:
            raise ValueError(f"no competitor for products {sorted(unmatched)}")
        numbers = {a.number for a in self.accounts}
        if unknown := {a.account for a in [*self.finance.assets, *self.finance.investments]} - numbers:
            raise ValueError(f"fixed assets: unknown accounts {sorted(unknown)}")
        if len(numbers) != len(self.accounts):
            raise ValueError("duplicate account number")
        if len({a.name for a in self.accounts}) != len(self.accounts):
            raise ValueError("duplicate account name")
        if unknown := set(self.account_defaults.values()) - numbers:
            raise ValueError(f"account defaults: unknown accounts {sorted(unknown)}")
        return self


def load(path: Path = DEFAULT_PATH) -> Enterprise:
    data = {}
    for file in sorted(path.glob("*.yaml")):
        content = yaml.safe_load(file.read_text())
        if file.stem == "company":
            data["company"] = content
        else:
            data.update(content)
    return Enterprise.model_validate(data)
