"""Load the enterprise definition and reject references that do not resolve."""

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

DEFAULT_PATH = Path(__file__).resolve().parents[2] / "enterprise"

Segment = Literal["oem", "b2b", "own"]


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
    working_days_per_year: int
    hours_per_shift: float
    targets: Targets
    other_annual_costs: float


class Department(Record):
    id: str
    name: str
    headcount: int = Field(gt=0)
    direct_operators: int = 0
    annual_cost: float
    roles: list[str]


class Line(Record):
    id: str
    name: str
    shifts: int = Field(ge=1, le=3)
    crew: int = Field(gt=0)
    oee: float = Field(gt=0, le=1)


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
    country: str
    lead_time_days: int
    on_time: float = Field(ge=0, le=1)
    payment_days: int


class Part(Record):
    id: str
    name: str
    unit: str
    price: float = Field(gt=0)
    supplier: str


class Customer(Record):
    id: str
    name: str
    segment: Segment
    ordering: Literal["schedule", "order", "stock"]
    lead_time_days: int
    payment_days: int
    demand: dict[str, int]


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
            if part.supplier not in suppliers:
                raise ValueError(f"part {part.id}: unknown supplier {part.supplier}")
        for customer in self.customers:
            if unknown := customer.demand.keys() - products.keys():
                raise ValueError(f"customer {customer.id}: unknown products {sorted(unknown)}")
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
