"""The company's mail: what passes between purchasing and suppliers, delivered at the simulated moment."""

import email
import imaplib
import os
import random
import re
import time
from datetime import date, datetime, timedelta
from email import policy
from email.message import EmailMessage
from email.utils import format_datetime, formataddr
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

from opslab.documents import Document, Line, format_date, format_number, render
from opslab.profile import Enterprise
from opslab.sim.interface import po_number

ENV_FILE = Path(__file__).resolve().parents[2] / "infra" / "mail" / ".env"
TEXTS = Path(__file__).with_name("texts.yaml")
ZONE = ZoneInfo("Europe/Warsaw")
ORDER_NUMBER = re.compile(r"PUR-ORD-\d{4}-\d{5}(?:-\d+)?")  # the suffix marks an amended order
CUSTOMER_NUMBER = re.compile(r"(?<![\w-])\d{4}-\d{5}(?![\w-])")  # sim.interface.po_number


class MailError(RuntimeError):
    pass


def _settings() -> tuple[str, int, str]:
    env = {}
    if ENV_FILE.exists():
        env = dict(line.split("=", 1) for line in ENV_FILE.read_text().splitlines() if "=" in line and line[0] != "#")
    password = os.environ.get("MAIL_PASSWORD") or env.get("MAIL_PASSWORD")
    if not password:
        raise MailError(f"no password: set MAIL_PASSWORD, here or in {ENV_FILE}")
    return os.environ.get("MAIL_HOST", "127.0.0.1"), int(env.get("MAIL_PORT", "1143")), password


def smtp_port() -> int:
    """Where mail to anyone on this machine is handed in."""
    lines = ENV_FILE.read_text().splitlines() if ENV_FILE.exists() else []
    return int(next((line.split("=", 1)[1] for line in lines if line.startswith("SMTP_PORT=")), "1025"))


class Correspondence:
    """Turns the facts of a message into the message itself, in the supplier's own words and layout."""

    def __init__(self, enterprise: Enterprise):
        self.firm = enterprise.company
        self.suppliers = {s.id: s for s in enterprise.suppliers}
        self.customers = {c.id: c for c in enterprise.customers}
        self.products = {p.id: p for p in enterprise.products}
        self.parts = {p.id: p for p in enterprise.parts}
        self.voices = yaml.safe_load(TEXTS.read_text())

    def _lines(self, quantities: dict[str, float], numbers: str) -> str:
        return "\n".join(
            f"  {self.parts[p].name}: {format_number(q, numbers)} {self.parts[p].unit}" for p, q in quantities.items()
        )

    def _message(self, sender: tuple[str, str], to: str, subject: str, body: str, at: datetime) -> EmailMessage:
        message = EmailMessage()
        message["From"], message["To"] = formataddr(sender), to
        message["Subject"], message["Date"] = subject, format_datetime(at.replace(tzinfo=ZONE))
        message.set_content(body)
        return message

    def _attach(self, message: EmailMessage, supplier: str, document: Document) -> None:
        voice = self.voices[supplier]
        content = render(document, voice["layout"], voice["numbers"], voice["dates"])
        name = f"{document.kind} {document.number}.pdf".replace(" ", "_").replace("/", "-")
        message.add_attachment(content, maintype="application", subtype="pdf", filename=name)

    def _document(self, supplier: str, kind: str, number: str, order: str, at: datetime, lines: list, **rest):
        party = self.suppliers[supplier]
        return Document(kind, number, at.date(), party.name, party.country, self.firm.name, order, lines, **rest)

    def _priced(self, quantities: dict[str, float], factor: float) -> list[Line]:
        lines = []
        for part, qty in quantities.items():
            price = round(self.parts[part].price * factor, 4)
            line = Line(part, self.parts[part].name, qty, self.parts[part].unit, price, round(qty * price, 2))
            lines.append(line)
        return lines

    def _compose(self, supplier: str, kind: str, facts: dict[str, str], order: str, at: datetime, to: str):
        """One of the supplier's messages of this kind that needs no fact we lack; the same event gets the same one."""
        party, voice = self.suppliers[supplier], self.voices[supplier]
        domain = party.email.split("@")[1]
        identity = f"<{order}.{kind.replace(' ', '-')}.{at:%Y%m%d%H%M%S}@{domain}>"
        fitting = []
        for variant in voice[kind]:
            try:
                fitting.append((variant["subject"].format(**facts), variant["body"].format(**facts)))
            except KeyError:
                continue
        subject, body = random.Random(identity).choice(fitting)
        message = self._message((party.name, party.email), to, subject, body, at)
        message["Message-ID"] = identity
        return message

    def supplier(self, data: dict, order: str, at: datetime) -> EmailMessage:
        """`order` is our number for the purchase order, which is what a supplier quotes."""
        supplier, kind = data["supplier"], data["kind"]
        voice = self.voices[supplier]
        days = {name: _as_date(data[key]) for name, key in (("date", "expected"), ("was", "was")) if data.get(key)}
        if kind == "new date" and days.get("was") == days["date"]:
            kind = "same date"
            del days["was"]
        facts = {"order": order} | {name: format_date(day, voice["dates"]) for name, day in days.items()}
        for name, key in (("lines", "quantities"), ("delivered", "delivered"), ("outstanding", "outstanding")):
            if data.get(key):
                facts[name] = self._lines(data[key], voice["numbers"])
        message = self._compose(supplier, kind, facts, order, at, self.firm.purchasing_email)
        if kind == "confirmation":
            lines = self._priced(data["quantities"], data.get("price_factor", 1.0))
            total = format_number(sum(line.amount for line in lines), voice["numbers"], 2)
            document = self._document(supplier, "Order confirmation", f"OC-{order[-5:]}", order, at, lines,
                                      facts=[("Delivery date", facts["date"])],
                                      totals=[("Total net EUR", total)])  # fmt: skip
            self._attach(message, supplier, document)
        return message

    def customer(self, data: dict, case: str, at: datetime) -> EmailMessage:
        """An order, an enquiry or a reminder about either, in the customer's words. `case` is our number for it, which
        the customer does not know: it quotes its own."""
        customer = self.customers[data["customer"]]
        enquiry = data.get("enquiry") or "wanted_days" in data
        complaint = "defective" in data
        stem = "enquiry" if enquiry else "complaint" if complaint else "order"
        kind = f"{stem} reminder" if data.get("reminder") else stem
        if stem == "order" and data.get("reminder"):
            kind = "reminder"  # the plain order has had this name from the start
        kind = data.get("dispute", kind)
        voice = self.voices[customer.id]
        product = self.products[data["product"]]
        po = data.get("po") or ("RFQ" if enquiry else "") + self.po(customer.id, case, at)
        wanted = _as_date(data["due"]) if "due" in data else at.date() + timedelta(days=data.get("wanted_days", 0))
        facts = {
            "po": po,
            "product": product.name,
            "qty": format_number(data.get("qty", 0), voice["numbers"]),
            "defective": format_number(data.get("defective", 0), voice["numbers"]),
            "date": format_date(wanted, voice["dates"]),
        }
        facts["lines"] = f"  {product.name}: {facts['qty']} pcs"
        identity = f"<{po}.{kind.replace(' ', '-')}.{at:%Y%m%d%H%M%S}@{customer.email.split('@')[1]}>"
        subject, body = random.Random(identity).choice(
            [(v["subject"].format(**facts), v["body"].format(**facts)) for v in voice[kind]]
        )
        to = self.firm.quality_email if complaint else self.firm.sales_email
        message = self._message((customer.name, customer.email), to, subject, body, at)
        message["Message-ID"] = identity
        if kind == "order":
            line = Line(
                product.id, product.name, data["qty"], "pcs", data["price"], round(data["qty"] * data["price"], 2)
            )
            document = Document("Purchase order", po, at.date(), customer.name, customer.country, self.firm.name, po,
                                [line], facts=[("Delivery date", facts["date"])], department="Sales")  # fmt: skip
            content = render(document, voice["layout"], voice["numbers"], voice["dates"])
            message.add_attachment(content, maintype="application", subtype="pdf", filename=f"PO_{po}.pdf")
        return message

    def complaint_opened(self, data: dict, number: str, at: datetime) -> EmailMessage:
        """Quality's first answer to a complaint: it is taken up, under our number for it."""
        customer = self.customers[data["customer"]]
        voice = self.voices[customer.id]
        body = (
            f"Dear {voice['contact']},\n\nWe are sorry about the problem with your order {data['po']}. Your complaint "
            f"is registered as {number}; our quality engineer is looking into it and will tell you the cause.\n\n"
            f"Kind regards,\nQuality\n{self.firm.name}\n"
        )
        message = self._message(("Quality", self.firm.quality_email), customer.email,
                                f"Complaint {number} (your order {data['po']})", body, at)  # fmt: skip
        message["Message-ID"] = f"<{number}.opened.{at:%Y%m%d%H%M%S}@{self.firm.quality_email.split('@')[1]}>"
        return message

    def complaint_closed(self, data: dict, number: str, cause: str, at: datetime) -> EmailMessage:
        customer = self.customers[data["customer"]]
        voice = self.voices[customer.id]
        body = (
            f"Dear {voice['contact']},\n\nComplaint {number} about order {data['po']} is closed. Cause: {cause}. "
            f"Credit or replacement for the defective units ({data['defective']}) is being arranged.\n\n"
            f"Kind regards,\nQuality\n{self.firm.name}\n"
        )
        message = self._message(("Quality", self.firm.quality_email), customer.email,
                                f"Complaint {number} closed (your order {data['po']})", body, at)  # fmt: skip
        message["Message-ID"] = f"<{number}.closed.{at:%Y%m%d%H%M%S}@{self.firm.quality_email.split('@')[1]}>"
        return message

    def quotation(self, data: dict, number: str, at: datetime) -> EmailMessage:
        """The answer to an enquiry: our quotation number and the lead time, with the quotation as ERPNext prints it."""
        customer, product = self.customers[data["customer"]], self.products[data["product"]]
        voice = self.voices[customer.id]
        body = (
            f"Dear {voice['contact']},\n\nThank you for your enquiry. Our quotation {number} for "
            f"{format_number(data['qty'], voice['numbers'])} pieces of {product.name} is attached: "
            f"EUR {format_number(data['price'], voice['numbers'], 2)} per piece, delivery {data['lead_days']} days "
            f"after the order, valid for 30 days.\n\nKind regards,\nSales\n{self.firm.name}\n"
        )
        message = self._message(("Sales", self.firm.sales_email), customer.email, f"Quotation {number}", body, at)
        message["Message-ID"] = f"<{number}.quotation.{at:%Y%m%d%H%M%S}@{self.firm.sales_email.split('@')[1]}>"
        return message

    def invoice(self, supplier: str, order: str, at: datetime, data: dict) -> EmailMessage:
        """The invoice and the delivery note, sent to accounts.

        `data` has the quantities that came and those refused, the amount payable, the due date and the day of
        arrival. Unit prices are worked back from the amount, so that the paper agrees with what is paid.
        """
        voice, party = self.voices[supplier], self.suppliers[supplier]
        message = self._compose(supplier, "invoice", {"order": order}, order, at, self.firm.accounts_email)
        number = f"{supplier}-{at:%y}{order[-5:]}{at:%m%d%H}"
        unpriced = [Line(p, self.parts[p].name, q, self.parts[p].unit) for p, q in data["delivered"].items()]
        arrived = _as_date(data["arrived"])
        note = self._document(supplier, "Delivery note", f"DN-{number}", order, at, unpriced,
                              facts=[("Delivered on", format_date(arrived, voice["dates"]))],
                              department="Accounts")  # fmt: skip
        accepted = {p: q - data["rejected"].get(p, 0) for p, q in data["delivered"].items()}
        accepted = {p: q for p, q in accepted.items() if q > 0}
        rate = 0.23 if party.country == "PL" else 0.0
        net = round(data["amount"] / (1 + rate), 2)
        listed = sum(q * self.parts[p].price for p, q in accepted.items())
        lines = self._priced(accepted, net / listed)
        lines[-1].amount = round(lines[-1].amount + net - sum(line.amount for line in lines), 2)
        money = lambda value: format_number(value, voice["numbers"], 2)  # noqa: E731
        tax = "VAT 23%" if rate else "VAT 0% (reverse charge)" if party.country != "CN" else "VAT 0% (export)"
        remark = "Quantities refused on receipt have been credited and are not charged." if data["rejected"] else ""
        bill = self._document(supplier, "Invoice", number, order, at, lines,
                              facts=[("Payment due", format_date(_as_date(data["due"]), voice["dates"]))],
                              totals=[("Net EUR", money(net)), (tax, money(data["amount"] - net)),
                                      ("Total EUR", money(data["amount"]))],
                              note=remark, department="Accounts")  # fmt: skip
        self._attach(message, supplier, bill)
        self._attach(message, supplier, note)
        return message

    def po(self, customer: str, case: str, written: datetime | str) -> str:
        """The customer's own number for an order."""
        return po_number(customer, case, _as_date(written))

    def dispatch(self, data: dict, po: str, note: str, at: datetime) -> EmailMessage:
        """The dispatch advice, with the delivery note as ERPNext prints it attached by the caller."""
        customer, product = self.customers[data["customer"]], self.products[data["product"]]
        voice = self.voices[customer.id]
        late = f" We are sorry that it is {data['days_late']} days late." if data["days_late"] else ""
        body = (
            f"Dear {voice['contact']},\n\nYour order {po} has left our warehouse: "
            f"{format_number(data['qty'], voice['numbers'])} pieces of {product.name}, delivery note {note}, attached. "
            f"It was due {format_date(_as_date(data['due']), voice['dates'])}.{late}\n\nKind regards,\n"
            f"Logistics\n{self.firm.name}\n"
        )
        message = self._message(("Logistics", self.firm.sales_email), customer.email,
                                f"Dispatch advice {note} (your order {po})", body, at)  # fmt: skip
        message["Message-ID"] = f"<{note}.dispatch.{at:%Y%m%d%H%M%S}@{self.firm.sales_email.split('@')[1]}>"
        return message

    def sales_invoice(self, data: dict, po: str, number: str, at: datetime) -> EmailMessage:
        customer = self.customers[data["customer"]]
        voice = self.voices[customer.id]
        due = format_date(_as_date(data["due"]), voice["dates"])
        body = (
            f"Dear {voice['contact']},\n\nPlease find our invoice {number} for your order {po} attached, "
            f"EUR {format_number(data['amount'], voice['numbers'], 2)}. Payment is due {due}.\n\n"
            f"Kind regards,\nAccounts\n{self.firm.name}\n"
        )
        message = self._message(("Accounts", self.firm.accounts_email), customer.email,
                                f"Invoice {number} (your order {po})", body, at)  # fmt: skip
        message["Message-ID"] = f"<{number}.invoice.{at:%Y%m%d%H%M%S}@{self.firm.accounts_email.split('@')[1]}>"
        return message

    def confirmation(self, data: dict, number: str, delivery: date, at: datetime) -> EmailMessage:
        """What sales answers an order with: our number for it, the customer's own, and the day it will leave."""
        customer = self.customers[data["customer"]]
        voice = self.voices[customer.id]
        po = data["po"]
        day = format_date(delivery, voice["dates"])
        body = (
            f"Dear {voice['contact']},\n\nThank you for your order {po}. We have entered it as {number}; the order "
            f"confirmation is attached. Delivery: {day}.\n\nKind regards,\nSales\n{self.firm.name}\n"
        )
        message = self._message(
            ("Sales", self.firm.sales_email), customer.email, f"Order confirmation {number} (your {po})", body, at
        )
        message["Message-ID"] = f"<{number}.confirmation.{at:%Y%m%d%H%M%S}@{self.firm.sales_email.split('@')[1]}>"
        return message

    def company(self, supplier: str, order: str, kind: str, at: datetime) -> EmailMessage:
        """What the simulated buyer sends about one of the orders."""
        party = self.suppliers[supplier]
        subject, text = {
            "order": (f"Purchase order {order}", f"Please find our purchase order {order} attached."),
            "reminder": (f"Order {order}: where is it?", f"Order {order} is overdue. When can we expect it?"),
        }[kind]
        body = f"Dear {party.name},\n\n{text}\n\nKind regards,\nPurchasing\n{self.firm.name}\n"
        return self._message(("Purchasing", self.firm.purchasing_email), party.email, subject, body, at)


def _as_date(value: str | date) -> date:
    """Facts come as dates from the simulation and as text from its log."""
    if isinstance(value, datetime):
        return value.date()
    return date.fromisoformat(value[:10]) if isinstance(value, str) else value


class Mailbox:
    """One address's inbox."""

    def __init__(self, address: str):
        host, port, password = _settings()
        try:
            self.imap = imaplib.IMAP4(host, port, timeout=60)
            self.imap.login(address, password)
            self._check(self.imap.select("INBOX"))
        except (OSError, imaplib.IMAP4.error) as error:
            raise MailError(f"no mail server at {host}:{port}: {error} (see infra/mail)") from error

    def _check(self, reply: tuple) -> list:
        status, data = reply
        if status != "OK":
            raise MailError(f"the mail server answered {status}: {data}")
        return data

    def deliver(self, message: EmailMessage, at: datetime, read: bool = False) -> None:
        received = imaplib.Time2Internaldate(at.replace(tzinfo=ZONE))
        self._check(self.imap.append("INBOX", "\\Seen" if read else None, received, message.as_bytes()))

    def unread(self, until: datetime) -> list[EmailMessage]:
        """Unread messages received by `until`, which are read now."""
        self._check(self.imap.noop())  # to hear of what has arrived since the last command
        messages = []
        for number in self._check(self.imap.search(None, "UNSEEN"))[0].split():
            data = self._check(self.imap.fetch(number, "(INTERNALDATE BODY.PEEK[])"))
            header, content = data[0]
            received = datetime.fromtimestamp(time.mktime(imaplib.Internaldate2tuple(header)))
            if received <= until:
                messages.append(email.message_from_bytes(content, policy=policy.default))
                self._check(self.imap.store(number, "+FLAGS", "\\Seen"))
        return messages

    def mark_read(self, message_id: str) -> None:
        found = self._check(self.imap.search(None, "HEADER", "Message-ID", f'"{message_id}"'))[0].split()
        for number in found:
            self._check(self.imap.store(number, "+FLAGS", "\\Seen"))

    def count(self) -> int:
        return int(self._check(self.imap.select("INBOX"))[0])

    def empty(self) -> None:
        if self.count():
            self._check(self.imap.store("1:*", "+FLAGS", "\\Deleted"))
            self._check(self.imap.expunge())


class Post:
    """What a booked run hands the company's correspondents."""

    def __init__(self, enterprise: Enterprise):
        self.writer = Correspondence(enterprise)
        self.purchasing = Mailbox(enterprise.company.purchasing_email)
        self.accounts = Mailbox(enterprise.company.accounts_email)
        self.sales = Mailbox(enterprise.company.sales_email)
        self.quality = Mailbox(enterprise.company.quality_email)
        self.customers = {c.id: Mailbox(c.email) for c in enterprise.customers}
        self.suppliers = {s.id: Mailbox(s.email) for s in enterprise.suppliers}

    def supplier_wrote(self, data: dict, order: str, at: datetime) -> str:
        message = self.writer.supplier(data, order, at)
        self.purchasing.deliver(message, at)
        return message["Message-ID"]

    def customer_wrote(self, data: dict, case: str, at: datetime) -> str:
        message = self.writer.customer(data, case, at)
        (self.quality if "defective" in data else self.sales).deliver(message, at)
        return message["Message-ID"]

    def quoted(self, data: dict, number: str, at: datetime, pdf: bytes) -> None:
        message = self.writer.quotation(data, number, at)
        message.add_attachment(pdf, maintype="application", subtype="pdf", filename=f"{number}.pdf")
        self.customers[data["customer"]].deliver(message, at, read=True)

    def dispatched(self, data: dict, po: str, note: str, at: datetime, pdf: bytes) -> None:
        message = self.writer.dispatch(data, po, note, at)
        message.add_attachment(pdf, maintype="application", subtype="pdf", filename=f"{note}.pdf")
        self.customers[data["customer"]].deliver(message, at, read=True)

    def invoiced(self, data: dict, po: str, number: str, at: datetime, pdf: bytes) -> None:
        message = self.writer.sales_invoice(data, po, number, at)
        message.add_attachment(pdf, maintype="application", subtype="pdf", filename=f"{number}.pdf")
        self.customers[data["customer"]].deliver(message, at, read=True)

    def complaint_opened(self, data: dict, number: str, at: datetime) -> None:
        self.customers[data["customer"]].deliver(self.writer.complaint_opened(data, number, at), at, read=True)

    def complaint_closed(self, data: dict, number: str, cause: str, at: datetime) -> None:
        self.customers[data["customer"]].deliver(self.writer.complaint_closed(data, number, cause, at), at, read=True)

    def complaint_read(self, message_id: str) -> None:
        self.quality.mark_read(message_id)

    def order_confirmed(self, data: dict, number: str, delivery: date, at: datetime, pdf: bytes) -> None:
        """Kept in the customer's mailbox as read: the simulation's customer already knows."""
        message = self.writer.confirmation(data, number, delivery, at)
        message.add_attachment(pdf, maintype="application", subtype="pdf", filename=f"{number}.pdf")
        self.customers[data["customer"]].deliver(message, at, read=True)

    def company_wrote(self, supplier: str, order: str, kind: str, at: datetime, pdf: bytes | None = None) -> None:
        """Kept in the supplier's mailbox as read: the simulation's supplier already knows."""
        message = self.writer.company(supplier, order, kind, at)
        if pdf:
            message.add_attachment(pdf, maintype="application", subtype="pdf", filename=f"{order}.pdf")
        self.suppliers[supplier].deliver(message, at, read=True)

    def invoice_came(self, supplier: str, order: str, at: datetime, data: dict) -> None:
        self.accounts.deliver(self.writer.invoice(supplier, order, at, data), at)

    def letters(self, until: datetime) -> list[tuple[str, str]]:
        """(supplier, order number) for every order the unread mail to a supplier speaks of."""
        found = []
        for supplier, mailbox in self.suppliers.items():
            for message in mailbox.unread(until):
                body = message.get_body(("plain", "html"))
                text = f"{message['Subject']}\n{body.get_content() if body else ''}"
                found += [(supplier, order) for order in dict.fromkeys(ORDER_NUMBER.findall(text))]
        return found

    def confirmations(self, until: datetime) -> list[tuple[str, str]]:
        """(customer, their order number) for every number the unread mail to a customer speaks of."""
        found = []
        for customer, mailbox in self.customers.items():
            for message in mailbox.unread(until):
                body = message.get_body(("plain", "html"))
                text = f"{message['Subject']}\n{body.get_content() if body else ''}"
                found += [(customer, po) for po in dict.fromkeys(CUSTOMER_NUMBER.findall(text))]
        return found

    def read(self, message_id: str) -> None:
        self.purchasing.mark_read(message_id)

    def order_read(self, message_id: str) -> None:
        self.sales.mark_read(message_id)

    def empty(self) -> None:
        for mailbox in [
            self.purchasing,
            self.sales,
            self.quality,
            self.accounts,
            *self.suppliers.values(),
            *self.customers.values(),
        ]:
            mailbox.empty()
