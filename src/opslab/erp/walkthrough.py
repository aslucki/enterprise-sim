"""One OEM order carried from buying the parts to getting paid."""

from datetime import date, timedelta

from opslab.erp.actions import Books

CUSTOMER, PRODUCT, QTY = "C01", "HFA", 10_000


def run(books: Books, log=print) -> None:
    customer = books.customers[CUSTOMER]
    bom = books.products[PRODUCT].bom
    if books.balances():
        raise RuntimeError("ERPNext already has postings: reset it first (see README)")

    needed: dict[str, dict[str, float]] = {}
    for part, per_unit in bom.items():
        needed.setdefault(books.parts[part].supplier, {})[part] = per_unit * QTY

    # Parts are ordered one lead time before the day they are wanted.
    received = date(2026, 9, 14)
    orders = {}
    for supplier, quantities in needed.items():
        ordered = received - timedelta(days=books.suppliers[supplier].lead_time_days)
        orders[supplier] = books.purchase_order(supplier, quantities, ordered)
        log(f"{ordered}  ordered {', '.join(quantities)} from {books.suppliers[supplier].name}")

    ordered, due = date(2026, 9, 9), date(2026, 9, 17)
    sales_order = books.sales_order(customer, PRODUCT, QTY, ordered, due)
    log(f"{ordered}  {customer.name} orders {QTY:,} {PRODUCT}")

    payments = []
    for supplier, order in orders.items():
        books.receive(order, received)
        invoice = books.purchase_invoice(order, supplier, received)
        paid = received + timedelta(days=books.suppliers[supplier].payment_days)
        payments.append((paid, "Purchase Invoice", invoice, books.suppliers[supplier].name))
    log(f"{received}  parts received and invoiced")

    produced = date(2026, 9, 15)
    books.produce(PRODUCT, QTY, produced)
    log(f"{produced}  {QTY:,} {PRODUCT} produced on line {books.products[PRODUCT].line}")

    books.deliver(sales_order, due)
    invoice = books.sales_invoice(sales_order, customer, due)
    log(f"{due}  shipped and invoiced")
    payments.append((due + timedelta(days=customer.payment_days), "Sales Invoice", invoice, customer.name))

    for day, doctype, name, party in sorted(payments):
        books.pay(doctype, name, day)
        log(f"{day}  {'received from' if doctype == 'Sales Invoice' else 'paid'} {party}")
