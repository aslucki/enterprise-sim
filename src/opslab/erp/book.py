"""Record each simulation event as it happens: documents in ERPNext, and the mail that arrives."""

from datetime import datetime

from opslab import clock
from opslab.erp.actions import Books
from opslab.mail import Post
from opslab.sim.company.quality import NCR_SCRAP_SHARE
from opslab.sim.kernel import Event
from opslab.sim.records import OrderLine, Procurement


class Booker:
    def __init__(self, books: Books, post: Post, mirror=None):
        self.books = books
        self.post = post
        self.mirror = mirror  # told of what is made, so that a MES can follow
        self.sales: dict[str, dict] = {}
        self.purchases: dict[str, dict] = {}
        self.work: dict[str, str] = {}
        self.costs: dict[str, str] = {}
        self.reports: dict[str, str] = {}  # nonconformities
        self.complaints: dict[str, str] = {}
        self.complaint_facts: dict[str, dict] = {}
        self.actions: dict[str, str] = {}  # corrective actions
        self.enquiries: dict[str, dict] = {}
        self.investments: dict[str, str] = {}
        self.messages: dict[tuple, str] = {}  # mail ids, by case and the time written

    def __call__(self, event: Event) -> list[str]:
        """Book the event and return the names of the documents created."""
        documents = self._book(event)
        self.remember(event, documents)
        if self.mirror:
            self.mirror(event, self.work.get(event.case))
        return documents

    def procurement(self) -> Procurement:
        """What ERPNext holds about parts, with the orders named as the simulation knows them."""
        stock, reserved, lines = self.books.procurement()
        cases = {purchase["order"]: case for case, purchase in self.purchases.items() if not case.endswith("-B")}
        return Procurement(
            stock,
            reserved,
            [OrderLine(cases.get(order, order), part, qty, expected) for order, part, qty, expected in lines],
        )

    def letters(self, until: datetime) -> list[dict]:
        """Mail the company has sent its suppliers since they last looked, as the orders it speaks of."""
        cases = {p["order"]: case for case, p in self.purchases.items() if not case.endswith("-B")}
        letters = []
        # While ERPNext is at a simulated moment the run stands still when mail is written, so whatever is unread was
        # sent before now; the mail server's own dates are real ones.
        for supplier, name in self.post.letters(datetime.max if clock.current() else until):
            if order := self.books.order_state(name, supplier):
                state, lines = order
                letters.append({"order": cases.get(name, name), "supplier": supplier, "state": state, "lines": lines})
        return letters

    def order_book(self) -> dict[str, list]:
        """The order book: each open order's line, by the simulation's name for the order."""
        names = {sale["order"]: case for case, sale in self.sales.items()}
        return {names[name]: line for name, line in self.books.open_sales() if name in names}

    def sales_documents(self) -> list[list]:
        names = self._entry_names()
        return [[names.get(name, name), *line] for name, *line in self.books.sales_documents()]

    def confirmations(self, until: datetime) -> list[dict]:
        names = self._entry_names()
        return [
            {
                "customer": customer,
                "po": po,
                "orders": [[names.get(name, name), *line] for name, *line in self.books.sales_under(customer, po)],
            }
            for customer, po in self.post.confirmations(datetime.max if clock.current() else until)
        ]

    def _entry_names(self) -> dict[str, str]:
        return {sale["order"]: entry for entry, sale in self.sales.items()}

    def finished_stock(self) -> dict[str, float]:
        return self.books.finished_stock()

    def work_orders(self, draft: bool) -> list[list]:
        cases = {name: case for case, name in self.work.items()}
        return [[cases.get(name, name), *rest] for name, *rest in self.books.work_orders(draft)]

    def being_made(self) -> dict[str, float]:
        return self.books.being_made()

    def open_quantities(self, case: str) -> dict[str, float]:
        name = self.purchases[case]["order"]
        state, lines = self.books.order_state(name)
        return {part: qty for part, (qty, _) in lines.items()} if state == "open" else {}

    def remember(self, event: Event, documents: list[str]) -> None:
        """Keep what later events of the same case build on."""
        if event.activity == "order changed":
            self.purchases[event.case.removesuffix("-B")]["ordered"] = event.data["quantities"]
        if not documents:
            return
        first, case = documents[0], event.case
        entry = event.data.get("entry", case)  # a second entry for the same order has its own documents
        match event.activity:
            case (
                "supplier wrote"
                | "sales order received"
                | "customer chased"
                | "customer disputed"
                | "enquiry received"
                | "complaint received"
            ):
                self.messages[case, event.time] = first
            case "enquiry entered":
                self.enquiries[case] = {"opportunity": first}
            case "quotation sent":
                self.enquiries[case]["quotation"] = first
            case "investment made":
                self.investments[case] = first
            case "sales order entered" | "sales order corrected":
                po = event.data.get("po")
                self.sales[entry] = {
                    "order": first,
                    "product": event.data["product"],
                    "po": po
                    if po is not None
                    else self.post.writer.po(event.data["customer"], case, event.data["written"]),
                }
            case "goods shipped":
                self.sales[entry]["delivery"] = first
            case "sales invoice issued":
                self.sales[entry]["invoice"] = first
            case "purchase order sent" | "order received":
                self.purchases[case] = {"order": first, "supplier": event.data["supplier"]}
                self.purchases[case]["ordered"] = event.data["quantities"]
            case "goods received":
                order = self.purchases[event.data.get("order", case)]
                # An order with refused units is closed once nothing more is coming.
                order["refused"] = order.get("refused", False) or bool(event.data["rejected"])
                if "order" in event.data:
                    self.purchases[case] = {"order": order["order"], "supplier": order["supplier"]}
                came = event.data.get("delivered", order["ordered"])
                self.purchases.setdefault(case, order)["came"] = {
                    "delivered": came,
                    "rejected": event.data["rejected"],
                    "arrived": event.data["arrived"],
                }
                closes = order["refused"] and not event.data.get("more")
                self.purchases[case] |= {"receipt": first, "short": closes}
            case "supplier invoice booked":
                self.purchases[case]["invoice"] = first
            case "work order released":
                self.work[case] = first
            case "production started":
                self.work.setdefault(case, case)
            case "monthly costs booked":
                self.costs[case] = first
            case "nonconformity opened":
                self.reports[case] = first
            case "complaint entered":
                self.complaints[case] = first
                po = self.sales[event.data["sales_order"]]["po"]
                self.complaint_facts[case] = event.data | {"po": po}
            case "corrective action opened":
                self.actions[case] = first

    def _book(self, event: Event) -> list[str]:
        books, data, at, case = self.books, event.data, event.time, event.case
        entry = data.get("entry", case)
        match event.activity:
            case "opening balances":
                return books.open_company(data["parts"], data["finished"], data["cash_eur"], at)

            case "enquiry received":
                return [self.post.customer_wrote(data, case, at)]
            case "enquiry entered":
                name = books.opportunity(data["customer"], data["product"], data["qty"], at)
            case "quotation sent":
                opportunity = self.enquiries[case]["opportunity"]
                name = books.quotation(opportunity, data["customer"], data["product"], data["qty"], data["price"], at,
                                       data["lead_days"])  # fmt: skip
                self.post.quoted(data, name, at, books.quotation_pdf(name))
            case "quotation lost":
                books.lose(self.enquiries[case]["quotation"], data["reason"], data["competitor"])
                return []
            case "price review requested":
                return []
            case "price agreed":
                name = books.contract_price(data["customer"], data["product"], data["price"], at)

            case "pick failed":
                return []  # the warehouse finds the shelf short; nothing is booked
            case "sales order received" | "customer chased":
                about = data | {"reminder": event.activity == "customer chased"}
                if data.get("complaint"):
                    about["po"] = self.sales[data["sales_order"]]["po"]
                return [self.post.customer_wrote(about, case, at)]
            case "order mail read":
                if data.get("desk") == "quality":
                    self.post.complaint_read(self.messages[case, data["written"]])
                else:
                    self.post.order_read(self.messages[case, data["written"]])
                return []
            case "customer disputed":
                return [self.post.customer_wrote(data | {"po": self.sales[case]["po"]}, case, at)]
            case "sales order cancelled":
                books.cancel_sales(self.sales[entry]["order"])
                return []
            case "sales order approved":
                changed = {k: data[k] for k in ("product", "qty", "due", "price") if k in data}
                books.approve_sales(data["order"], at, **changed)
                return []
            case "confirmation received":
                return []
            case "sales order entered" | "sales order corrected":
                if "order" in data:
                    return [data["order"]]  # it is in ERPNext already
                if event.activity == "sales order corrected":
                    books.cancel_sales(self.sales[entry]["order"])
                # ERPNext takes no delivery date before the day of entry; an order entered late says today.
                due = max(data["due"], at.date())
                first = self.sales.get(case)
                po = first["po"] if first else self.post.writer.po(data["customer"], case, data["written"])
                if "quotation" in data:
                    name = books.order_from_quotation(self.enquiries[data["quotation"]]["quotation"], at, due, po)
                else:
                    name = books.sales_order(data["customer"], data["product"], data["qty"], at, due, data["price"], po)
                self.post.order_confirmed(data | {"po": po}, name, due, at, books.sales_order_pdf(name))
            case "goods shipped":
                name = books.deliver(self.sales[entry]["order"], data["product"], at)
                self.post.dispatched(data, self.sales[entry]["po"], name, at, books.delivery_note_pdf(name))
            case "goods returned":
                name = books.return_delivery(self.sales[entry]["delivery"], data["qty"], at)
                books.close_sales(self.sales[entry]["order"])  # or it would be shipped again
            case "sales invoice issued":
                sale = self.sales[entry]
                name = books.sales_invoice(sale["order"], data["customer"], sale["product"], at, data.get("qty"))
                self.post.invoiced(data, sale["po"], name, at, books.sales_invoice_pdf(name))
            case "customer paid":
                name = books.pay("Sales Invoice", self.sales[entry]["invoice"], at, data.get("short", 0))

            case "purchase order sent":
                name = books.purchase_order(data["supplier"], data["quantities"], at, data.get("price_factor", 1.0))
                self.post.company_wrote(data["supplier"], name, "order", at, books.order_pdf(name))
            case "order chased":
                order = self.purchases[case.removesuffix("-B")]["order"]
                self.post.company_wrote(data["supplier"], order, "reminder", at)
                return []
            case "order received":
                return [data["order"]]
            case "order changed" | "order cancelled" | "delivery refused":
                return []
            case "supplier wrote":
                order = self.purchases[case.removesuffix("-B")]["order"]
                return [self.post.supplier_wrote(data, order, at)]
            case "goods received":
                order = self.purchases[data.get("order", case)]["order"]
                return books.receive(order, data["rejected"], at, data.get("delivered"))
            case "mail read":
                self.post.read(self.messages[case, data["written"]])
                return []
            case "delivery date entered":
                # The rest of a short delivery ("-B") is still the same order.
                books.reschedule(self.purchases[case.removesuffix("-B")]["order"], data["expected"])
                return []
            # The supplier's side of it; the company hears by mail.
            case "delivery expedited":
                return []
            case "staffing":
                return []
            case "employee left":
                books.left(data["name"], at)
                return []
            case "employee hired":
                name = books.hired(data["name"], data["department"], at)
            case "budget approved":
                return books.budget(data["rows"], at.year, at.date())
            case "depreciation posted":
                name = books.depreciation(data["amounts"], at.date())
            case "interest charged":
                name = books.interest(data["amount"], at.date())
            case "investment made":
                name = books.investment(data["name"], data["account"], data["amount"], at.date())
            case "investment paid":
                return books.pay_investment(self.investments[case], at.date())
            case "cash forecast" | "month closed" | "investment postponed" | "supplier payment postponed":
                return []
            case "forecast issued":
                name = books.forecast(data["items"], at)
            case "supplier invoice booked":
                purchase = self.purchases[case]
                name = books.purchase_invoice(purchase["receipt"], data["supplier"], at)
                if purchase["short"]:
                    books.close_order(purchase["order"])
                invoiced = purchase["came"] | {"amount": data["amount"], "due": data["due"]}
                self.post.invoice_came(data["supplier"], purchase["order"], at, invoiced)
            case "supplier paid":
                name = books.pay("Purchase Invoice", self.purchases[case]["invoice"], at)

            case "work order released":
                name = books.release(data["product"], data["qty"], at)
            # An order released from outside goes by its name in ERPNext.
            case "work order approved":
                name = books.approve(case)
            case "production started":
                name = books.start(self.work.setdefault(case, case), data["qty"], at)
            case "production reported":
                name = books.report(self.work[case], data["qty"], data["scrap"], data["segments"], at)
            case "production finished":
                # Parts of the order may have been received already, while it was being made.
                booked = data.get("booked", {"qty": 0, "scrap": 0})
                qty, scrap = data["qty"] - booked["qty"], data["scrap"] - booked["scrap"]
                stock = books.finish(self.work[case], qty, scrap, data["segments"], at)
                refused = data["scrap"] > NCR_SCRAP_SHARE * data["qty"]
                return [stock, books.inspect("In Process", "Stock Entry", stock, data["product"], at, refused)]

            case "monthly costs booked":
                costs = data["costs"]
                charges = costs["penalties"] + costs["claims"]
                name = books.book_costs(costs["departments"], costs["other"], charges, costs["freight"], at.date())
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

            case "rejected parts returned":
                name = books.return_rejected(data["item"], data["qty"], at)
            case "nonconformity opened":
                name = books.open_nonconformity(data["source"], data["reference"], data["item"], data["qty"], at)
            case "nonconformity closed":
                books.close_nonconformity(self.reports[case], data["cause"], at)
                return []
            case "complaint received":
                po = self.sales[data["sales_order"]]["po"]
                return [self.post.customer_wrote(data | {"po": po}, case, at)]
            case "complaint entered":
                order = self.sales[data["sales_order"]]["order"]
                name = books.open_complaint(data["customer"], data["product"], data["defective"], order, at)
                self.post.complaint_opened(data | {"po": self.sales[data["sales_order"]]["po"]}, name, at)
            case "complaint closed":
                books.close_complaint(self.complaints[case], data["cause"], data["cost"], at)
                self.post.complaint_closed(self.complaint_facts[case], self.complaints[case], data["cause"], at)
                return []

            case "corrective action opened":
                reference = self.reports.get(data["reference"]) or self.complaints[data["reference"]]
                name = books.open_action(data["target"], reference, at)
            case "corrective action closed":
                books.close_action(self.actions[case], data["target"], data["station"], data["result"], at)
                return []

            case "line repaired" | "maintenance finished":
                planned = event.activity == "maintenance finished"
                name = books.downtime(data["station"], data["since"], at, planned, case)

            # Shop-floor happenings an ERP has no document for; they live in the event log.
            case "line broke down" | "line waited for parts" | "maintenance started" | "line handed back":
                return []
            case _:
                raise ValueError(f"no booking for {event.activity!r}")
        return [name]
