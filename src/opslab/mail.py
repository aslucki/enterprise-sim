"""The company's mail: what suppliers write to purchasing, delivered to its mailbox at the simulated moment."""

import imaplib
import os
from datetime import date, datetime
from email.message import EmailMessage
from email.utils import format_datetime, formataddr
from pathlib import Path
from zoneinfo import ZoneInfo

from opslab.profile import Enterprise, Supplier

ENV_FILE = Path(__file__).resolve().parents[2] / "infra" / "mail" / ".env"
ZONE = ZoneInfo("Europe/Warsaw")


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


def _day(day: str | date) -> str:
    day = date.fromisoformat(day) if isinstance(day, str) else day
    return f"{day.day} {day:%B %Y}"


class Correspondence:
    """Turns the facts of a supplier's message into the message itself."""

    def __init__(self, enterprise: Enterprise):
        self.company = enterprise.company
        self.suppliers = {s.id: s for s in enterprise.suppliers}
        self.parts = {p.id: p for p in enterprise.parts}

    def _lines(self, quantities: dict[str, float]) -> str:
        return "\n".join(f"  {self.parts[p].name}: {q:,.0f} {self.parts[p].unit}" for p, q in quantities.items())

    def supplier(self, data: dict, order: str, at: datetime) -> EmailMessage:
        """`order` is our number for the purchase order, which is what a supplier quotes."""
        party: Supplier = self.suppliers[data["supplier"]]
        match data["kind"]:
            case "confirmation":
                subject = f"Order confirmation {order}"
                text = (
                    f"Thank you for your order {order}. We confirm:\n\n{self._lines(data['quantities'])}\n\n"
                    f"Planned delivery: {_day(data['expected'])}."
                )
            case "new date":
                subject = f"Order {order}: new delivery date"
                text = f"We now expect to deliver your order {order} on {_day(data['expected'])}."
            case "part delivery":
                subject = f"Order {order}: part delivery"
                text = (
                    f"Today's delivery covers only part of order {order}:\n\n{self._lines(data['delivered'])}\n\n"
                    f"Still to come:\n\n{self._lines(data['outstanding'])}\n\n"
                    f"We expect to deliver the rest on {_day(data['expected'])}."
                )
            case kind:
                raise ValueError(f"no message for {kind!r}")
        sent = at.replace(tzinfo=ZONE)
        domain = party.email.split("@")[1]
        message = EmailMessage()
        message["From"] = formataddr((party.name, party.email))
        message["To"] = self.company.purchasing_email
        message["Subject"] = subject
        message["Date"] = format_datetime(sent)
        # The same event always gives the same id, so a message can be recognised if it is ever delivered twice.
        message["Message-ID"] = f"<{order}.{data['kind'].replace(' ', '-')}.{sent:%Y%m%d%H%M%S}@{domain}>"
        message.set_content(f"Dear Purchasing team,\n\n{text}\n\nKind regards,\nSales\n{party.name}\n")
        return message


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

    def deliver(self, message: EmailMessage, at: datetime) -> None:
        received = imaplib.Time2Internaldate(at.replace(tzinfo=ZONE))
        self._check(self.imap.append("INBOX", None, received, message.as_bytes()))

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

    def supplier_wrote(self, data: dict, order: str, at: datetime) -> str:
        message = self.writer.supplier(data, order, at)
        self.purchasing.deliver(message, at)
        return message["Message-ID"]

    def read(self, message_id: str) -> None:
        self.purchasing.mark_read(message_id)

    def empty(self) -> None:
        self.purchasing.empty()
