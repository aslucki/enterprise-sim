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
        documents = self._book(event)
        self.remember(event, documents)
        return documents

    def remember(self, event: Event, documents: list[str]) -> None:
        """Keep the document names that later events of the same case build on."""
        if not documents:
            return
        first, case = documents[0], event.case
        match event.activity:
            case "sales order received":
                self.sales[case] = {"order": first, "product": event.data["product"]}
            case "sales invoice issued":
                self.sales[case]["invoice"] = first
            case "purchase order sent":
                self.purchases[case] = {"order": first}
            case "supplier invoice booked":
                self.purchases[case]["invoice"] = first
            case "work order released":
                self.work[case] = first
            case "monthly costs booked":
                self.costs[case] = first

    def _book(self, event: Event) -> list[str]:
        books, data, at, case = self.books, event.data, event.time, event.case
        match event.activity:
            case "opening balances":
                return books.open_company(data["parts"], data["finished"], data["cash_eur"], at)

            case "sales order received":
                name = books.sales_order(data["customer"], data["product"], data["qty"], at, data["due"])
            case "goods shipped":
                name = books.deliver(self.sales[case]["order"], data["product"], at)
            case "sales invoice issued":
                sale = self.sales[case]
                name = books.sales_invoice(sale["order"], data["customer"], sale["product"], at)
            case "customer paid":
                name = books.pay("Sales Invoice", self.sales[case]["invoice"], at)

            case "purchase order sent":
                name = books.purchase_order(data["supplier"], data["quantities"], at)
            case "goods received":
                name = books.receive(self.purchases[case]["order"], at)
            case "supplier invoice booked":
                purchase = self.purchases[case]
                name = books.purchase_invoice(purchase["order"], data["supplier"], at)
            case "supplier paid":
                name = books.pay("Purchase Invoice", self.purchases[case]["invoice"], at)

            case "work order released":
                name = books.release(data["product"], data["qty"], at)
            case "production started":
                name = books.start(self.work[case], data["qty"], at)
            case "production finished":
                name = books.finish(self.work[case], data["qty"], data["scrap"], data["segments"], at)

            case "monthly costs booked":
                costs = data["costs"]
                charges = costs["penalties"] + costs["claims"]
                name = books.book_costs(costs["departments"], costs["other"], charges, at.date())
            case "salaries and overheads paid":
                return books.pay_accrued(self.costs[case], ("231", "240"), at.date(), "Salaries and overheads")
            case "social insurance paid":
                return books.pay_accrued(self.costs[case], ("229",), at.date(), "Social insurance")
            case "payroll tax paid":
                return books.pay_accrued(self.costs[case], ("228",), at.date(), "Payroll income tax")

            case "income tax advance declared":
                name = books.declare_income_tax(data["year"], data["month"])
                return [name] if name else []
            case "income tax paid":
                return books.pay_income_tax(at.date())

            case "vat return filed":
                name = books.declare_vat(data["year"], data["month"])
            case "vat paid":
                return books.pay_vat(at.date())

            # Shop-floor happenings an ERP has no document for; they live in the event log.
            case (
                "line broke down"
                | "line repaired"
                | "line waited for parts"
                | "maintenance started"
                | "maintenance finished"
            ):
                return []
            case _:
                raise ValueError(f"no booking for {event.activity!r}")
        return [name]
