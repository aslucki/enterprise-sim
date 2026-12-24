"""The example solution reads every customer's purchase orders."""

import importlib.util
from datetime import date, datetime
from pathlib import Path

from opslab.mail import Correspondence
from opslab.profile import load

PATH = Path(__file__).resolve().parents[1] / "examples" / "order-entry" / "orders.py"


def load_example():
    spec = importlib.util.spec_from_file_location("order_entry", PATH)
    example = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(example)
    return example


def test_it_knows_every_customer_by_its_address(monkeypatch):
    example, customers = load_example(), load().customers
    monkeypatch.setattr(example, "rows", lambda *args: [{"name": c.name} for c in customers])

    assert [example.customer_of(c.email) for c in customers] == [c.name for c in customers]


def test_it_reads_a_purchase_order_of_every_customer():
    example = load_example()
    enterprise = load()
    writer = Correspondence(enterprise)
    items = {p.name: p.id for p in enterprise.products}

    for customer in enterprise.customers:
        for product in enterprise.products:
            data = {"customer": customer.id, "product": product.id, "qty": 12345, "due": date(2027, 1, 8),
                    "price": 1234.5, "po": "0126-00001"}  # fmt: skip
            message = writer.customer(data, "SO-00001", datetime(2026, 12, 9, 9, 0))
            attached = next(message.iter_attachments()).get_content()

            read = example.parse_order(attached, items, date(2026, 12, 9))

            assert read == {"item_code": product.id, "qty": 12345, "rate": 1234.5, "delivery_date": date(2027, 1, 8)}
