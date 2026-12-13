"""Record each simulation event in ERPNext as it happens."""

from opslab.erp.actions import Books
from opslab.sim.world import Event


class Booker:
    def __init__(self, books: Books):
        self.books = books
        self.sales: dict[str, dict] = {}
        self.purchases: dict[str, dict] = {}
        self.work: dict[str, str] = {}
        self.costs: dict[str, str] = {}

    def __call__(self, event: Event) -> list[str]:
        """Book the event and return the names of the documents created."""
        books, data, at, case = self.books, event.data, event.time, event.case
        match event.activity:
            case "opening balances":
                return books.open_company(data["parts"], data["finished"], data["cash_eur"], at)

            case "sales order received":
                name = books.sales_order(data["customer"], data["product"], data["qty"], at, data["due"])
                self.sales[case] = {"order": name, "product": data["product"]}
            case "goods shipped":
                name = books.deliver(self.sales[case]["order"], data["product"], at)
            case "sales invoice issued":
                sale = self.sales[case]
                name = sale["invoice"] = books.sales_invoice(sale["order"], data["customer"], sale["product"], at)
            case "customer paid":
                name = books.pay("Sales Invoice", self.sales[case]["invoice"], at)

            case "purchase order sent":
                name = books.purchase_order(data["supplier"], data["quantities"], at)
                self.purchases[case] = {"order": name}
            case "goods received":
                name = books.receive(self.purchases[case]["order"], at)
            case "supplier invoice booked":
                purchase = self.purchases[case]
                name = purchase["invoice"] = books.purchase_invoice(purchase["order"], data["supplier"], at)
            case "supplier paid":
                name = books.pay("Purchase Invoice", self.purchases[case]["invoice"], at)

            case "work order released":
                name = self.work[case] = books.release(data["product"], data["qty"], at)
            case "production started":
                name = books.start(self.work[case], data["qty"], at)
            case "production finished":
                name = books.finish(self.work[case], data["qty"], data["scrap"], data["segments"], at)

            case "monthly costs booked":
                costs = data["costs"]
                name = books.book_costs(costs["departments"], costs["other"], costs["penalties"], at.date())
                self.costs[case] = name
            case "monthly costs paid":
                return books.pay_costs(self.costs[case], at.date())
            case "vat return filed":
                name = books.declare_vat(data["month"])
            case "vat paid":
                return books.pay_vat(at.date())

            # Shop-floor happenings an ERP has no document for; they live in the event log.
            case "line broke down" | "line repaired" | "line waited for parts":
                return []
            case _:
                raise ValueError(f"no booking for {event.activity!r}")
        return [name]
